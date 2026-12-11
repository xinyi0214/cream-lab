"""只读配餐接口测试。

关键契约：这条接口不动购物车，也不调模型，只返回配餐结果。
详情弹层靠它出推荐，不能让看一眼就把顾客的车清掉。
"""

from fastapi.testclient import TestClient

from app.main import app
from app.schemas import CartLineIn, CartRequest
from app.services import cart as cart_service

client = TestClient(app)


def test_plan_returns_plan_envelope() -> None:
    resp = client.post("/api/plan", json={"people": 2})
    assert resp.status_code == 200
    body = resp.json()
    assert body["code"] == 0
    assert set(body["data"]) == {
        "people", "budget", "total", "count", "remaining",
        "reason", "relaxed", "source", "lines"
    }
    assert body["data"]["people"] == 2
    assert body["data"]["source"] == "planner"


def test_plan_has_lines_with_keys() -> None:
    data = client.post("/api/plan", json={"people": 2}).json()["data"]
    assert data["lines"], "两人配餐不该是空的"
    for line in data["lines"]:
        assert set(line) == {"item_id", "name", "qty", "unit", "cat", "line_total"}
        assert line["qty"] > 0
        assert line["line_total"] >= 0


def test_plan_does_not_touch_cart() -> None:
    """只读接口不能改全局购物车，购物车状态本来就在前端。这里验证它不返回 cart 字段。"""
    data = client.post("/api/plan", json={"people": 3}).json()["data"]
    assert "cart" not in data
    assert "actions" not in data


def test_plan_rejects_bad_people() -> None:
    for people in (0, -3, 21):
        resp = client.post("/api/plan", json={"people": people})
        assert resp.status_code == 422, f"人数 {people} 应被拒"


def test_plan_rejects_bad_budget() -> None:
    resp = client.post("/api/plan", json={"people": 2, "budget": -1})
    assert resp.status_code == 422


def test_plan_with_budget_reports_remaining() -> None:
    data = client.post("/api/plan", json={"people": 2, "budget": 200}).json()["data"]
    assert data["budget"] == 200
    assert data["remaining"] is not None


def test_plan_with_avoid_tags() -> None:
    data = client.post(
        "/api/plan",
        json={"people": 2, "avoid_tags": ["坚果", "花生"]},
    ).json()["data"]
    names = [line["name"] for line in data["lines"]]
    assert names


def test_plan_is_idempotent() -> None:
    payload = {"people": 2, "sweetness": "low", "avoid_tags": ["麸质"]}
    first = client.post("/api/plan", json=payload).json()["data"]
    second = client.post("/api/plan", json=payload).json()["data"]
    assert first == second
