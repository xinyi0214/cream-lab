"""M0 接口测试：健康检查要能通，响应结构要符合约定。"""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_returns_ok() -> None:
    resp = client.get("/api/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["code"] == 0
    assert body["data"]["status"] == "ok"
    assert body["data"]["module"] == "M0"
    assert "server_time" in body["data"]


def test_health_envelope_shape() -> None:
    body = client.get("/api/health").json()
    assert set(body.keys()) == {"code", "data", "message"}


def test_unknown_path_returns_404() -> None:
    resp = client.get("/api/not-exist")
    assert resp.status_code == 404
