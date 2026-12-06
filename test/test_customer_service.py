"""customer-service 单元/接口测试（TestClient，不需要启动服务和数据库）

运行方式（在 customer-service 目录）：
    uv run python -m pytest ../test/test_customer_service.py -q
"""

import inspect
from urllib.parse import urlparse

import jwt
import pytest
from fastapi.testclient import TestClient

import atguigu.app.services.auth as auth
from atguigu.app.app import app
from atguigu.common.settings import get_settings
from atguigu.infrastructure.redis_client import redis_client

client = TestClient(app)
settings = get_settings()


@pytest.mark.parametrize("role", ["user", "staff", "admin"])
def test_dev_token_issues_requested_role(role):
    response = client.post("/api/v1/auth/dev-token", json={"user_id": "1", "role": role})
    assert response.status_code == 200
    body = response.json()

    assert body["token_type"] == "bearer"
    assert body["user_id"] == "1"
    assert body["role"] == role

    payload = jwt.decode(body["access_token"], settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    assert payload == {"user_id": "1", "role": role}


@pytest.mark.parametrize(
    "request_body",
    [
        {"user_id": "user_001", "role": "user"},
        {"user_id": "1", "role": "root"},
    ],
)
def test_dev_token_rejects_invalid_input(request_body):
    response = client.post("/api/v1/auth/dev-token", json=request_body)
    assert response.status_code == 422


def test_encode_access_token_signature_and_decode():
    signature = inspect.signature(auth.encode_access_token)
    assert list(signature.parameters) == ["user_id", "role"]
    assert signature.parameters["role"].default == "user"
    assert hasattr(auth, "decode_access_token")
    assert inspect.getsource(auth).count("def encode_access_token") == 1

    token = auth.encode_access_token("1")
    current_user = auth.decode_access_token(token)
    assert current_user.user_id == "1"
    assert current_user.role == "user"


def test_redis_client_reads_settings_url():
    kwargs = redis_client.connection_pool.connection_kwargs
    url = urlparse(settings.redis_url)
    assert kwargs["host"] == url.hostname
    assert kwargs["port"] == url.port
    assert kwargs["db"] == int((url.path or "/0").strip("/"))
    assert kwargs.get("decode_responses") is True
