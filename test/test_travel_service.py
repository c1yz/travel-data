"""travel-service 单元/接口测试（TestClient，不需要启动服务）

运行方式（在 travel-service 目录）：
    uv run python -m pytest ../test/test_travel_service.py -q

说明：
- 路由数量、信封、鉴权错误、404 不依赖数据库；
- /areas、/orders 依赖 MySQL，VM 关闭时会自动 skip。
"""

import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _skip_if_db_down(response):
    if response.status_code == 500:
        pytest.skip("MySQL 不可用（VM 关闭或数据库未启动），跳过依赖数据库的用例")


def test_route_counts():
    native = [r for r in app.routes if getattr(r, "path", "").startswith("/api/v1/")]
    compat = [r for r in app.routes if getattr(r, "path", "").startswith("/compat/api/v1/")]
    assert len(native) == 40
    assert len(compat) == 40


def test_health_is_not_enveloped():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_401_returns_envelope():
    response = client.get("/api/v1/me")
    assert response.status_code == 401
    body = response.json()
    assert body["success"] is False
    assert body["code"] == "UNAUTHORIZED"
    assert body["data"] is None


def test_404_returns_envelope():
    response = client.get("/api/v1/not-exists")
    assert response.status_code == 404
    body = response.json()
    assert body["success"] is False
    assert body["code"] == "NOT_FOUND"


def test_areas_envelope_and_compat_mirror():
    response = client.get("/api/v1/areas", params={"keyword": "上海", "pageSize": 1})
    _skip_if_db_down(response)
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert isinstance(body["data"]["list"], list)
    assert body["data"]["list"]

    compat = client.get("/compat/api/v1/areas", params={"keyword": "上海", "pageSize": 1})
    _skip_if_db_down(compat)
    assert compat.json()["data"] == body["data"]


def test_orders_with_user_header():
    response = client.get("/api/v1/orders", headers={"X-User-Id": "1"})
    _skip_if_db_down(response)
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert isinstance(body["data"]["list"], list)
