"""知识库服务。顾客常见问题的事实底稿，只读，进程内缓存。

设计取舍见 docs/10-开发过程与取舍.md：条目只有三十几条，压成紧凑文本直接
注入系统提示词，不走检索，也不做成工具。等条目上百条再换检索。
"""

import json
from functools import lru_cache
from pathlib import Path

KB_PATH = Path(__file__).resolve().parent.parent / "data" / "knowledge.json"

# 提示词里不写这些，它们是给人看的审计信息，白占 token
_HIDDEN_KEYS = {"basis"}


class KnowledgeError(ValueError):
    """知识库文件不合规。宁可启动失败，也不要带着错条目去答顾客。"""


@lru_cache(maxsize=1)
def get_all() -> dict:
    """读取并校验整份知识库。缺字段、id 重复、答案为空都直接抛错。"""
    raw = json.loads(KB_PATH.read_text(encoding="utf-8"))
    entries = raw.get("entries")
    if not isinstance(entries, list) or not entries:
        raise KnowledgeError("知识库没有条目")

    seen: set[str] = set()
    for pos, entry in enumerate(entries, start=1):
        for key in ("id", "group", "q", "a"):
            if not entry.get(key):
                raise KnowledgeError(f"第 {pos} 条缺 {key}")
        if entry["id"] in seen:
            raise KnowledgeError(f"id 重复：{entry['id']}")
        seen.add(entry["id"])
        if not isinstance(entry["q"], list):
            raise KnowledgeError(f"{entry['id']} 的 q 必须是列表")
    return raw


def entries() -> list[dict]:
    return list(get_all()["entries"])


def groups() -> list[str]:
    """按出现顺序去重，保持 JSON 里的编排，不重新排序。"""
    out: list[str] = []
    for entry in entries():
        if entry["group"] not in out:
            out.append(entry["group"])
    return out


def find_by_id(entry_id: str) -> dict | None:
    return next((e for e in entries() if e["id"] == entry_id), None)


def match(text: str) -> dict | None:
    """按问法和关键词做子串匹配，取命中词最长的那条。给降级路径用，不进正常链路。

    正常链路靠模型理解，这里只在模型不可用时兜一句固定口径。
    q 是问法，考的是模型能不能认领；k 是关键词，考的是这里能不能命中。
    两者分开是因为真实问法太散，「你们几点关门」里根本没有「几点开门」这种问法。
    """
    body = (text or "").strip()
    if not body:
        return None
    best: dict | None = None
    best_score = (0, 0)
    for entry in entries():
        # 人工挑的关键词比自然问法更可信，同长度时权重翻倍；
        # 否则「明天还能吃吗」这种通用问法会盖过「提拉米苏」这个主语。
        tokens = [(token, 2) for token in entry.get("k") or []]
        tokens += [(token, 1) for token in entry["q"]]
        for token, weight in tokens:
            pos = body.find(token)
            if pos < 0:
                continue
            score = (len(token) * weight, -pos)
            if score > best_score:
                best, best_score = entry, score
    return best


@lru_cache(maxsize=1)
def text() -> str:
    """压成提示词用的紧凑文本。一行一条：问法 / 问法 -> 答案。

    答句前面的「问法」不是给顾客看的，是给模型认领问题用的：
    只写答案，模型常常认不出顾客这句问的是哪一条。
    """
    lines: list[str] = []
    for group in groups():
        lines.append(f"## {group}")
        for entry in entries():
            if entry["group"] != group:
                continue
            asks = " / ".join(entry["q"])
            lines.append(f"- {asks} → {entry['a']}")
    return "\n".join(lines)


def reload() -> None:
    """改完知识库文件后调一次。缓存挂在两个函数上，一起清。"""
    get_all.cache_clear()
    text.cache_clear()
