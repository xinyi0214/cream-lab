"""知识库的加载、校验与提示词接入。

这几条守的是「宁可启动失败也不要带着错条目答顾客」这条底线，
以及知识段必须在菜单之前，模型才先看到口径再看商品。
"""

import json

import pytest

from app.ai import prompts
from app.services import knowledge


@pytest.fixture(autouse=True)
def fresh_cache():
    knowledge.reload()
    yield
    knowledge.reload()


def test_entries_are_complete_and_unique() -> None:
    rows = knowledge.entries()
    assert len(rows) >= 30

    ids = [row["id"] for row in rows]
    assert len(ids) == len(set(ids))
    for row in rows:
        assert row["group"] and row["a"].strip()
        assert row["q"] and all(q.strip() for q in row["q"])
        # 依据是给人看的审计信息，不许漏
        assert row.get("basis")


def test_groups_keep_file_order() -> None:
    groups = knowledge.groups()
    assert groups == ["门店", "保存", "人群", "配料", "售后"]


def test_text_has_group_heading_and_arrow() -> None:
    body = knowledge.text()
    assert body.startswith("## 门店")
    assert "→" in body
    # 问法要保留，模型靠它认领问题
    assert "几点开门" in body


def test_store_facts_point_to_notice_not_numbers() -> None:
    """门店专属三件事写死了具体值就是事故，这条防回归。"""
    for entry_id in ("store-hours", "store-addr", "store-phone"):
        row = knowledge.find_by_id(entry_id)
        assert row is not None
        assert "公告" in row["a"]
        assert not any(ch.isdigit() for ch in row["a"])


def test_missing_field_raises(tmp_path, monkeypatch) -> None:
    path = tmp_path / "kb.json"
    path.write_text(
        json.dumps({"entries": [{"id": "x", "group": "门店", "q": ["问"], "a": ""}]},
                   ensure_ascii=False),
        encoding="utf-8",
    )
    monkeypatch.setattr(knowledge, "KB_PATH", path)
    knowledge.reload()
    with pytest.raises(knowledge.KnowledgeError):
        knowledge.entries()


def test_duplicate_id_raises(tmp_path, monkeypatch) -> None:
    row = {"id": "dup", "group": "门店", "q": ["问"], "a": "答"}
    path = tmp_path / "kb.json"
    path.write_text(json.dumps({"entries": [row, dict(row)]}, ensure_ascii=False),
                    encoding="utf-8")
    monkeypatch.setattr(knowledge, "KB_PATH", path)
    knowledge.reload()
    with pytest.raises(knowledge.KnowledgeError):
        knowledge.get_all()


def test_prompt_puts_knowledge_before_menu() -> None:
    body = prompts.build_system_prompt([])
    assert "【知识库】" in body
    assert body.index("【知识库】") < body.index("【菜单】")
    # 口径要真的进来了，不只是一个空标题
    assert "以店内公告为准" in body


def test_prompt_version_bumped_for_kb() -> None:
    assert prompts.PROMPT_VERSION >= "1.6"


def test_match_picks_longest_question() -> None:
    """宽泛短语不能压过具体问法，否则「能退吗」会盖住更贴切的那条。"""
    hit = knowledge.match("买多了能退货吗，七天无理由那种")
    assert hit is not None
    assert hit["id"] == "after-return"


def test_match_prefers_subject_over_generic_phrasing() -> None:
    """同一句里「提拉米苏」和「明天还能吃吗」都在，要落到提拉米苏那条。"""
    hit = knowledge.match("提拉米苏放到明天还能吃吗")
    assert hit is not None
    assert hit["id"] == "keep-tiramisu"


def test_match_covers_generic_storage_question() -> None:
    hit = knowledge.match("蛋糕拿回去要怎么放")
    assert hit is not None
    assert hit["id"] == "keep-temp"


def test_fallback_answers_from_kb() -> None:
    """模型不可用时也要能答固定口径，不能只说网卡。"""
    from app.ai import fallback

    actions, reply = fallback.parse("你们几点关门", [], None)
    assert actions == []
    assert "公告" in reply


def test_fallback_does_not_hijack_ordering() -> None:
    """带商品的句子该走点单，不能被知识库抢走。"""
    from app.ai import fallback

    actions, _ = fallback.parse("打包一份提拉米苏", [], None)
    assert any(a["type"] == "add_item" for a in actions)


def test_fallback_does_not_add_item_for_knowledge_question() -> None:
    """断网时问「提拉米苏放到明天还能吃吗」不能真给顾客加一份。"""
    from app.ai import fallback

    actions, reply = fallback.parse("提拉米苏放到明天还能吃吗", [], None)
    assert actions == []
    assert "冷藏" in reply or "当天" in reply


def test_fallback_removes_by_alias_not_full_name() -> None:
    """「蛋挞不要了」要删掉葡式蛋挞，不能反过来再加一份。"""
    from app.ai import fallback
    from app.schemas import CartRequest
    from app.services import cart as cart_service

    lines = cart_service.execute(
        CartRequest(cart=[], actions=[{"type": "add_item", "item_id": "t01", "qty": 1}])
    ).cart
    actions, _ = fallback.parse("蛋挞不要了", lines, None)
    assert [a["type"] for a in actions] == ["remove_item"]


def test_fallback_keeps_item_when_only_spec_is_negated() -> None:
    """「拿铁不要糖」是改规格，不是删掉整行。"""
    from app.ai import fallback
    from app.schemas import CartRequest
    from app.services import cart as cart_service

    lines = cart_service.execute(
        CartRequest(cart=[], actions=[{"type": "add_item", "item_id": "d02", "qty": 1}])
    ).cart
    actions, _ = fallback.parse("拿铁不要糖", lines, None)
    assert not any(a["type"] == "remove_item" for a in actions)
