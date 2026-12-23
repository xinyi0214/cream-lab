"""M5 多轮改单测试。模型全打桩，测的是「上下文有没有喂对、状态有没有算对」。

指代消解本身是模型的事，单测证明不了它聪明；但能证明它拿到手的锚点是准的，
以及指代不明时系统不会替顾客做决定。
"""

from fastapi.testclient import TestClient

from app.ai import fallback, prompts
from app.ai.llm import LLMError, LLMReply
from app.main import app
from app.schemas import CartLine, Focus

client = TestClient(app)

TIRAMISU = {"item_id": "c01", "qty": 1, "spec": {"sweet": ["标准"], "addon": []}}
AMERICANO = {"item_id": "d01", "qty": 1, "spec": {"temp": ["冰"], "size": ["中杯"]}}
TIRAMISU_KEY = "c01|-|addon:|sweet:标准"


def fake_reply(content="", tool_calls=None):
    return LLMReply(content=content, tool_calls=tool_calls or [], usage={"total_tokens": 100}, model="deepseek-chat")


def call(message, cart=None, history=None, focus=None):
    body = {"message": message, "cart": cart or [], "history": history or []}
    if focus is not None:
        body["focus"] = focus
    return client.post("/api/chat", json=body)


def spy_prompt(monkeypatch):
    """截获发给模型的 messages，把 system 掏出来。"""
    captured = {}

    def spy(messages, tools_=None, **kwargs):
        captured["messages"] = messages
        return fake_reply("嗯。", [])

    monkeypatch.setattr("app.ai.llm.chat", spy)
    return captured


# ---------- 焦点注入 ----------


def test_focus_is_injected_with_name_and_key(monkeypatch) -> None:
    captured = spy_prompt(monkeypatch)
    call("再来一个", cart=[TIRAMISU], focus={"item_id": "c01", "key": TIRAMISU_KEY, "qty": 1})
    system = captured["messages"][0]["content"]
    assert "【上一轮焦点】" in system
    assert "提拉米苏" in system
    assert TIRAMISU_KEY in system


def test_focus_empty_tells_model_not_to_guess(monkeypatch) -> None:
    captured = spy_prompt(monkeypatch)
    call("那个不要了", cart=[])
    system = captured["messages"][0]["content"]
    assert "【上一轮焦点】" in system
    assert "不要猜" in system


def test_focus_on_removed_line_is_flagged(monkeypatch) -> None:
    """焦点指向的行已经被删掉了，提示词必须说明，否则模型会拿旧指纹去删。"""
    captured = spy_prompt(monkeypatch)
    call("那个呢", cart=[AMERICANO], focus={"item_id": "c01", "key": TIRAMISU_KEY})
    system = captured["messages"][0]["content"]
    assert "已经不在购物车里" in system


# ---------- 焦点计算 ----------


def test_add_item_sets_focus(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply("提拉米苏加了一份。", [{"function": {"name": "add_item", "arguments": '{"item_id": "c01", "qty": 1}'}}]),
    )
    data = call("来个提拉米苏").json()["data"]
    assert data["focus"]["item_id"] == "c01"
    assert data["focus"]["key"] == TIRAMISU_KEY


def test_focus_survives_turn_without_actions(monkeypatch) -> None:
    """聊一句闲话不能把锚点冲掉，否则连着聊两句下一个人就不知道「那个」是谁了。"""
    monkeypatch.setattr("app.ai.llm.chat", lambda *a, **k: fake_reply("好呀，慢慢挑。", []))
    data = call("嗯我再看看", cart=[TIRAMISU], focus={"item_id": "c01", "key": TIRAMISU_KEY, "qty": 1}).json()["data"]
    assert data["focus"]["key"] == TIRAMISU_KEY


def test_remove_moves_focus_to_removed_item(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply("提拉米苏去掉了。", [{"function": {"name": "remove_item", "arguments": f'{{"key": "{TIRAMISU_KEY}"}}'}}]),
    )
    data = call("提拉米苏不要了", cart=[TIRAMISU, AMERICANO]).json()["data"]
    assert data["cart"][0]["item_id"] == "d01"
    assert data["focus"]["item_id"] == "c01"
    assert data["focus"]["key"] == TIRAMISU_KEY


def test_clear_resets_focus(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply("清空了。", [{"function": {"name": "clear_cart", "arguments": "{}"}}]),
    )
    data = call("都删了", cart=[TIRAMISU], focus={"item_id": "c01", "key": TIRAMISU_KEY}).json()["data"]
    assert data["cart"] == []
    assert data["focus"]["item_id"] is None


def test_mentioned_item_becomes_focus(monkeypatch) -> None:
    """推荐场景：手上没动作，锚点在嘴上。顾客说「就要那个」时靠它。"""
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply("不甜的话，提拉米苏和柚子慕斯都合适。", []),
    )
    data = call("有什么不甜的").json()["data"]
    assert data["focus"]["item_id"] == "m03"


# ---------- 指代不明 ----------


def test_ambiguous_reference_asks_and_touches_nothing(monkeypatch) -> None:
    """模型判断指代不明时只说话不调工具，系统必须原样返回，不能把车弄乱。"""
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply("你是指提拉米苏还是冰美式？", []),
    )
    data = call("那个去掉吧", cart=[TIRAMISU, AMERICANO]).json()["data"]
    assert data["actions"] == []
    assert len(data["cart"]) == 2
    assert data["totals"]["count"] == 2
    assert "提拉米苏还是冰美式" in data["reply"]


# ---------- 降级时的指代 ----------


def test_fallback_repeat_with_focus(monkeypatch) -> None:
    def boom(*a, **k):
        raise LLMError("超时")

    monkeypatch.setattr("app.ai.llm.chat", boom)
    data = call("再来一个", cart=[TIRAMISU], focus={"item_id": "c01", "key": TIRAMISU_KEY, "qty": 1}).json()["data"]
    assert data["degraded"] is True
    assert data["cart"][0]["qty"] == 2
    assert "提拉米苏" in data["reply"]


def test_fallback_repeat_without_focus_single_line(monkeypatch) -> None:
    """没焦点但车里只有一行，不算歧义，直接认。"""
    def boom(*a, **k):
        raise LLMError("超时")

    monkeypatch.setattr("app.ai.llm.chat", boom)
    data = call("再来一个", cart=[TIRAMISU]).json()["data"]
    assert data["cart"][0]["qty"] == 2


def test_fallback_repeat_keeps_spec(monkeypatch) -> None:
    """按原规格复制，不能把少糖的变成标准甜。"""
    def boom(*a, **k):
        raise LLMError("超时")

    monkeypatch.setattr("app.ai.llm.chat", boom)
    cart = [{"item_id": "c01", "qty": 1, "spec": {"sweet": ["少糖"], "addon": []}}]
    data = call("一样的再来一份", cart=cart).json()["data"]
    assert data["cart"][0]["spec"]["sweet"] == ["少糖"]
    assert data["cart"][0]["qty"] == 2


def test_fallback_ambiguous_asks(monkeypatch) -> None:
    def boom(*a, **k):
        raise LLMError("超时")

    monkeypatch.setattr("app.ai.llm.chat", boom)
    data = call("那个去掉", cart=[TIRAMISU, AMERICANO]).json()["data"]
    assert data["actions"] == []
    assert len(data["cart"]) == 2
    assert "哪一样" in data["reply"]


def test_fallback_remove_with_focus(monkeypatch) -> None:
    def boom(*a, **k):
        raise LLMError("超时")

    monkeypatch.setattr("app.ai.llm.chat", boom)
    data = call(
        "那个不要了",
        cart=[TIRAMISU, AMERICANO],
        focus={"item_id": "d01", "key": "d01|-|size:中杯|temp:冰"},
    ).json()["data"]
    assert [line["item_id"] for line in data["cart"]] == ["c01"]


def test_fallback_empty_cart_repeat(monkeypatch) -> None:
    def boom(*a, **k):
        raise LLMError("超时")

    monkeypatch.setattr("app.ai.llm.chat", boom)
    data = call("再来一个", cart=[]).json()["data"]
    assert data["actions"] == []
    assert "空" in data["reply"]


# ---------- 话术兜底 ----------


def test_reply_without_item_name_is_replaced(monkeypatch) -> None:
    """模型稳定输出「好，给你加上了」，这句话不承担信息，服务端换成带商品名的。"""
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply("好，给你加上了。", [{"function": {"name": "add_item", "arguments": '{"item_id": "c01", "qty": 1}'}}]),
    )
    data = call("来份提拉米苏").json()["data"]
    assert "提拉米苏" in data["reply"]
    assert "加了1份" in data["reply"]


def test_reply_with_item_name_is_kept(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply("提拉米苏加了一份，少糖的。", [{"function": {"name": "add_item", "arguments": '{"item_id": "c01", "qty": 1, "spec": {"sweet": ["少糖"]}}'}}]),
    )
    data = call("少糖提拉米苏").json()["data"]
    assert data["reply"] == "提拉米苏加了一份，少糖的。"


def test_clarifying_reply_is_never_rewritten(monkeypatch) -> None:
    """纯追问没有动作，兜底不能插手，否则「你是指哪个」会被改成一句假的确认。"""
    monkeypatch.setattr("app.ai.llm.chat", lambda *a, **k: fake_reply("你是指提拉米苏还是冰美式？", []))
    data = call("那个", cart=[TIRAMISU, AMERICANO]).json()["data"]
    assert data["reply"] == "你是指提拉米苏还是冰美式？"


# ---------- 直接测规则函数 ----------


def test_focus_text_mentions_qty_and_unit() -> None:
    line = CartLine(
        key=TIRAMISU_KEY, item_id="c01", name="提拉米苏", unit="份",
        qty=2, unit_price=32, line_total=64, spec={"sweet": ["标准"]},
    )
    text = prompts.focus_text(Focus(item_id="c01", key=TIRAMISU_KEY, qty=2), [line])
    assert "提拉米苏" in text
    assert "2份" in text


def test_anaphora_prefers_focus_over_last_line() -> None:
    lines = [
        CartLine(key=TIRAMISU_KEY, item_id="c01", name="提拉米苏", unit="份", qty=1, unit_price=32, line_total=32, spec={}),
        CartLine(key="d01|-|size:中杯|temp:冰", item_id="d01", name="冰美式", unit="杯", qty=1, unit_price=18, line_total=18, spec={}),
    ]
    actions, _ = fallback.parse("再来一个", lines, Focus(item_id="c01", key=TIRAMISU_KEY))
    assert actions[0]["item_id"] == "c01"


# ---------- 指代不明的硬拦截 ----------
#
# 提示词在 M5 能压住这条，M6 加了配餐规则后压不住了：真机连续三轮都把「那个不要了」
# 当成删提拉米苏。所以改成代码守，四个条件同时成立就拦，避免误伤正常场景。
# 原来看动作没带行指纹才拦，2026-12-23 起带指纹也拦：无锚点时模型给的指纹同样是猜的。


def test_ambiguous_remove_without_focus_is_blocked(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply(
            "提拉米苏去掉了。",
            [{"function": {"name": "remove_item", "arguments": '{"item_id": "c01"}'}}],
        ),
    )
    data = call("那个不要了", cart=[TIRAMISU, AMERICANO]).json()["data"]

    assert len(data["cart"]) == 2, "不许替顾客猜，两行都要在"
    assert "哪一个" in data["reply"]
    assert data["actions"] == []


def test_ambiguous_remove_with_made_up_key_is_blocked(monkeypatch) -> None:
    """模型没锚点还自己塞了个行指纹，那不叫依据，照样拦下。"""
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply(
            "提拉米苏去掉了。",
            [{"function": {"name": "remove_item", "arguments": f'{{"key": "{TIRAMISU_KEY}"}}'}}],
        ),
    )
    data = call("那个不要了", cart=[TIRAMISU, AMERICANO]).json()["data"]

    assert len(data["cart"]) == 2
    assert "哪一个" in data["reply"]
    assert data["actions"] == []


def test_ambiguous_set_qty_without_focus_is_blocked(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply(
            "改成两份。",
            [{"function": {"name": "set_qty", "arguments": '{"item_id": "c01", "qty": 2}'}}],
        ),
    )
    data = call("那个改成两份", cart=[TIRAMISU, AMERICANO]).json()["data"]

    assert all(line["qty"] == 1 for line in data["cart"])
    assert "哪一个" in data["reply"]


def test_named_remove_is_not_blocked(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply(
            "冰美式去掉了。",
            [{"function": {"name": "remove_item", "arguments": '{"item_id": "d01"}'}}],
        ),
    )
    data = call("冰美式不要了", cart=[TIRAMISU, AMERICANO]).json()["data"]

    assert len(data["cart"]) == 1
    assert data["cart"][0]["item_id"] == "c01"


def test_remove_with_live_focus_is_not_blocked(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply(
            "提拉米苏去掉了。",
            [{"function": {"name": "remove_item", "arguments": '{"key": "c01|-|addon:|sweet:标准"}'}}],
        ),
    )
    data = call(
        "那个不要了",
        cart=[TIRAMISU, AMERICANO],
        focus={"item_id": "c01", "key": TIRAMISU_KEY, "qty": 1},
    ).json()["data"]

    assert len(data["cart"]) == 1, "焦点明确时按焦点办，不该再问"
    assert data["cart"][0]["item_id"] == "d01"


def test_claims_done_skips_hedged_recommendation() -> None:
    """「要哪个我再给你加」是推荐，不是完成态。按完成态改口会把整段推荐废掉。"""
    from app.ai.agent import _claims_done

    assert _claims_done("不甜的有抹茶卷、黑森林、柠檬挞，要哪个我再给你加") is False
    assert _claims_done("好，给你加了1份提拉米苏") is True
    assert _claims_done("提拉米苏再加1份") is True


def test_add_combo_sets_combo_focus(monkeypatch) -> None:
    """加了套餐，焦点记的是整套，同时留着展开第一行的指纹。"""
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply(
            "单人下午茶加上了。",
            [{"function": {"name": "add_combo", "arguments": '{"combo_id": "cb1"}'}}],
        ),
    )
    data = call("来一份单人下午茶").json()["data"]
    assert [(row["item_id"], row["qty"], row["combo_id"]) for row in data["cart"]] == [
        ("c01", 1, "cb1"),
        ("d02", 1, "cb1"),
    ]
    assert data["focus"]["combo_id"] == "cb1"
    assert data["focus"]["item_id"] == "c01"
    assert data["focus"]["key"]


def test_focus_prompt_for_combo_mentions_add_combo(monkeypatch) -> None:
    captured = spy_prompt(monkeypatch)
    combo_line = {**TIRAMISU, "combo_id": "cb1"}
    call(
        "再来一份",
        cart=[combo_line],
        focus={"item_id": "c01", "key": TIRAMISU_KEY, "qty": 1, "combo_id": "cb1"},
    )
    system = captured["messages"][0]["content"]
    assert "单人下午茶" in system
    assert "add_combo" in system and "cb1" in system
    assert "一整套" in system


def test_combo_remove_by_combo_id_is_not_blocked_as_ambiguous(monkeypatch) -> None:
    """点名套餐删整套：车里有别的行、话里有指代词，也不该被指代不明拦掉。"""
    combo_row = {**TIRAMISU, "combo_id": "cb1"}
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply(
            "好，给你去掉了。",
            [{"function": {"name": "remove_item", "arguments": '{"combo_id": "cb1"}'}}],
        ),
    )
    data = call("单人下午茶不要了", cart=[combo_row, AMERICANO]).json()["data"]
    assert [row["item_id"] for row in data["cart"]] == ["d01"]
    assert "单人下午茶" in data["reply"]


def test_combo_qty_accepts_combo_name_from_model(monkeypatch) -> None:
    """模型把套餐名塞进 combo_id 时，归一化层认得出就换回 id，不和第一次加购打架。"""
    combo_row = {**TIRAMISU, "combo_id": "cb1"}
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply(
            "好，改好了。",
            [{"function": {"name": "set_qty", "arguments": '{"combo_id": "单人下午茶", "qty": 2}'}}],
        ),
    )
    data = call(
        "改成两份",
        cart=[combo_row],
        focus={"item_id": "c01", "key": TIRAMISU_KEY, "qty": 1, "combo_id": "cb1"},
    ).json()["data"]
    assert data["cart"][0]["qty"] == 2
    assert data["focus"]["combo_id"] == "cb1"
    assert "单人下午茶" in data["reply"]
