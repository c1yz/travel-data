"""三个服务的联调连通性测试（服务未启动时自动 skip）

运行方式（在 travel-service 目录，只依赖标准库）：
    uv run python -m pytest ../test/test_integration_live.py -q

被测地址（默认本机）：
- travel-service   http://127.0.0.1:8010
- customer-service http://127.0.0.1:8000
- ai-service       http://127.0.0.1:8002
"""

import json
import urllib.error
import urllib.request

import pytest


def request_json(url: str, payload: dict | None = None, headers: dict | None = None, timeout: float = 3.0):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    request_headers = {"Content-Type": "application/json"} if payload is not None else {}
    if headers:
        request_headers.update(headers)
    request = urllib.request.Request(url, data=data, headers=request_headers, method="POST" if data else "GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
        pytest.skip(f"服务未启动或不可达: {url} ({exc})")


def test_travel_service_health():
    status, body = request_json("http://127.0.0.1:8010/health")
    assert status == 200
    assert body == {"status": "ok"}


def test_ai_service_openapi_title():
    status, body = request_json("http://127.0.0.1:8002/openapi.json")
    assert status == 200
    assert body["info"]["title"] == "Travel AI Service"


def test_customer_service_dev_token_over_http():
    status, body = request_json(
        "http://127.0.0.1:8000/api/v1/auth/dev-token",
        payload={"user_id": "1", "role": "user"},
    )
    assert status == 200
    assert body["user_id"] == "1"
    assert body["role"] == "user"
    assert body["access_token"]
