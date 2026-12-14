"""模型调用层。只负责发请求、重试、取回原始结构，不做任何业务判断。

纪律见 PROJECT_RULES.md 12.5：超时 30 秒，失败重试一次，仍失败由上层降级。
Key 只从环境变量读，不写进代码，也不打进日志。
"""

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field

from app.core.config import settings


class LLMError(Exception):
    """模型不可用。上层收到它就切本地兜底，不要让异常穿透到接口。"""


@dataclass
class LLMReply:
    content: str = ""
    tool_calls: list[dict] = field(default_factory=list)
    usage: dict = field(default_factory=dict)
    model: str = ""


def _request(payload: dict) -> dict:
    url = settings.llm_base_url.rstrip("/") + "/chat/completions"
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {settings.llm_api_key}",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=settings.llm_timeout) as resp:
        return json.load(resp)


def chat(messages: list[dict], tools: list[dict] | None = None, temperature: float = 0.2) -> LLMReply:
    if not settings.llm_api_key:
        raise LLMError("没有配置 LLM_API_KEY")

    payload: dict = {
        "model": settings.llm_model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": 800,
    }
    if tools:
        payload["tools"] = tools
        payload["tool_choice"] = "auto"

    last: Exception | None = None
    for attempt in (1, 2):
        try:
            data = _request(payload)
            choice = (data.get("choices") or [{}])[0]
            message = choice.get("message") or {}
            return LLMReply(
                content=message.get("content") or "",
                tool_calls=message.get("tool_calls") or [],
                usage=data.get("usage") or {},
                model=data.get("model") or settings.llm_model,
            )
        except urllib.error.HTTPError as exc:
            last = exc
            detail = exc.read().decode("utf-8", "ignore")[:200]
            if exc.code in (401, 403):
                raise LLMError(f"鉴权失败 {exc.code}：{detail}") from exc
            if attempt == 1:
                time.sleep(0.4)
        except Exception as exc:  # noqa: BLE001  超时、连接中断、返回不是 json，都按可重试处理
            last = exc
            if attempt == 1:
                time.sleep(0.4)

    raise LLMError(f"模型调用失败：{type(last).__name__} {last}")
