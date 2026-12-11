"""L3 配餐接口测试。模型一律打桩，验的是校验与兜底。

这一层最怕的不是配得不够漂亮，而是模型自己排的那一桌超了预算还照单全收。
所以每条用例都在问同一个问题：模型说错的时候，系统有没有把它挡下来。
"""

import json

from fastapi.testclient import TestClient

from app.ai.llm import LLMReply
from app.main import app

client = TestClient(app)


def fake_reply(content="", tool_calls=None):
    return LLMReply(
        content=content,
        tool_calls=tool_calls or [],
        usage={"total_tokens": 100},
        model="deepseek-chat",
    )


def plan_calls(args: dict):
    return [
        {
            "function": {
                "name": "plan_meal",
                "arguments": json.dumps(args, ensure_ascii=False),
            }
        }
    ]


def call(message, cart=None):
    return client.post("/api/chat", json={"message": message, "cart": cart or [], "history": []}).json()["data"]


def names(data) -> set[str]:
    return {line["name"] for line in data["cart"]}


# ---------- 交给配餐器 ----------


def test_planner_takes_over_without_picks(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply(
            "三个人一百块，我配了一桌。",
            plan_calls({"people": 3, "budget": 100, "sweetness": "low"}),
        ),
    )
    data = call("三个人，一百块以内，不太甜")

    assert data["plan"] is not None
    assert data["plan"]["source"] == "planner"
    assert data["plan"]["total"] <= 100
    assert data["plan"]["people"] == 3
    assert len(data["plan"]["lines"]) >= 3
    assert data["cart"], "配好的东西要真的进购物车"
    assert data["plan"]["total"] == data["totals"]["total"]


def test_avoid_tags_are_respected(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply(
            "避开了坚果。",
            plan_calls({"people": 3, "budget": 150, "avoid_tags": ["含坚果", "含芒果"]}),
        ),
    )
    data = call("三个人一百五，不要坚果和芒果")
    assert "开心果冰淇淋" not in names(data)
    assert "芒果慕斯" not in names(data)


def test_low_sweetness_marks_relaxed_when_budget_is_tight(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply(
            "预算有点紧。",
            plan_calls({"people": 3, "budget": 30, "sweetness": "low"}),
        ),
    )
    data = call("三个人三十块，不太甜")
    assert data["plan"]["relaxed"] is True
    assert data["plan"]["total"] <= 30


# ---------- 模型自己排的一桌 ----------


def test_valid_picks_are_used(monkeypatch) -> None:
    picks = [
        {"item_id": "c01", "qty": 1},
        {"item_id": "c03", "qty": 1},
        {"item_id": "t02", "qty": 1},
    ]
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply(
            "提拉米苏、抹茶卷、柠檬挞，三个人刚好。",
            plan_calls({"people": 3, "budget": 100, "picks": picks}),
        ),
    )
    data = call("三个人一百块")
    assert data["plan"]["source"] == "model"
    assert data["plan"]["total"] == 32 + 28 + 22
    assert names(data) == {"提拉米苏", "抹茶卷", "柠檬挞"}


def test_over_budget_picks_are_discarded(monkeypatch) -> None:
    picks = [{"item_id": "c02", "qty": 3}]  # 38 × 3 = 114，超一百
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply(
            "给你配了三份草莓千层。",
            plan_calls({"people": 3, "budget": 100, "picks": picks}),
        ),
    )
    data = call("三个人一百块")
    assert data["plan"]["source"] == "planner"
    assert data["plan"]["total"] <= 100


def test_too_few_picks_are_discarded(monkeypatch) -> None:
    picks = [{"item_id": "c01", "qty": 1}]  # 三个人只有一份
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply(
            "来一份提拉米苏。",
            plan_calls({"people": 3, "budget": 100, "picks": picks}),
        ),
    )
    data = call("三个人一百块")
    assert data["plan"]["source"] == "planner"
    assert len(data["cart"]) >= 3 or data["plan"]["count"] >= 3


def test_picks_with_unknown_item_fall_back(monkeypatch) -> None:
    picks = [{"item_id": "zz99", "qty": 3}]
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply(
            "配好了。",
            plan_calls({"people": 3, "budget": 100, "picks": picks}),
        ),
    )
    data = call("三个人一百块")
    assert data["plan"]["source"] == "planner"


def test_sugary_picks_rejected_for_low_sweetness(monkeypatch) -> None:
    picks = [
        {"item_id": "c02", "qty": 1},  # 草莓千层，甜度 3
        {"item_id": "t01", "qty": 1},
        {"item_id": "i01", "qty": 1},
    ]
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply(
            "这些都挺甜的。",
            plan_calls({"people": 3, "budget": 100, "sweetness": "low", "picks": picks}),
        ),
    )
    data = call("三个人一百块，不太甜")
    assert data["plan"]["source"] == "planner"
    assert all(line["cat"] for line in data["plan"]["lines"])


# ---------- 车里有东西 ----------


def test_asks_before_replacing_existing_cart(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply(
            "配好了。",
            plan_calls({"people": 3, "budget": 100}),
        ),
    )
    cart = [{"item_id": "c01", "qty": 1}]
    data = call("三个人一百块", cart=cart)

    assert data["plan"] is None
    assert "重新配" in data["reply"]
    assert len(data["cart"]) == 1, "问清楚之前不许动车"


def test_replace_existing_clears_then_plans(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply(
            "那我把之前那份挪走，重新配一桌。",
            plan_calls({"people": 3, "budget": 100, "replace_existing": True}),
        ),
    )
    cart = [{"item_id": "c01", "qty": 5}]  # 原来五份提拉米苏，明显要被换掉
    data = call("重新配一桌，三个人一百块", cart=cart)

    assert data["plan"] is not None
    assert data["plan"]["total"] <= 100
    assert sum(line["qty"] for line in data["cart"]) == data["plan"]["count"]
    assert not any(line["qty"] == 5 for line in data["cart"]), "旧的五份必须被清掉"


# ---------- 配不出来 ----------


def test_infeasible_does_not_touch_cart(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.ai.llm.chat",
        lambda *a, **k: fake_reply(
            "我看看。",
            plan_calls({"people": 4, "budget": 30}),
        ),
    )
    data = call("四个人三十块")
    assert data["plan"] is None
    assert "还差" in data["reply"]
    assert data["cart"] == []


# ---------- 混着给动作 ----------


def test_extra_add_item_is_ignored(monkeypatch) -> None:
    calls = plan_calls({"people": 3, "budget": 100})
    calls.append(
        {
            "function": {
                "name": "add_item",
                "arguments": '{"item_id": "w01", "qty": 3}',
            }
        }
    )
    monkeypatch.setattr("app.ai.llm.chat", lambda *a, **k: fake_reply("配好了。", calls))
    data = call("三个人一百块")

    assert data["plan"] is not None
    assert "六寸草莓奶油蛋糕" not in names(data), "配餐之外的加购不许混进来"
    assert data["totals"]["total"] == data["plan"]["total"]
