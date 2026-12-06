import json

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response

API_PREFIXES = ("/api/v1/", "/compat/api/v1/")

ERROR_CODES = {
    400: "BAD_REQUEST",
    401: "UNAUTHORIZED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    409: "CONFLICT",
    422: "VALIDATION_ERROR",
    500: "INTERNAL_ERROR",
}


def _error_message(detail) -> str:
    if detail is None:
        return "请求失败"
    if isinstance(detail, str):
        return detail
    return json.dumps(detail, ensure_ascii=False)


class EnvelopeMiddleware(BaseHTTPMiddleware):
    """把 /api/v1 与 /compat/api/v1 的响应统一包成 {success, code, message, data}"""

    async def dispatch(self, request, call_next):
        response = await call_next(request)
        if not request.url.path.startswith(API_PREFIXES):
            return response

        body = b""
        async for chunk in response.body_iterator:
            body += chunk

        try:
            payload = json.loads(body) if body else None
        except json.JSONDecodeError:
            payload = body.decode("utf-8", errors="replace")

        if response.status_code < 400:
            envelope = {"success": True, "code": "OK", "message": "OK", "data": payload}
        else:
            detail = payload.get("detail") if isinstance(payload, dict) else payload
            envelope = {
                "success": False,
                "code": ERROR_CODES.get(response.status_code, "ERROR"),
                "message": _error_message(detail),
                "data": None,
            }

        headers = {
            key: value
            for key, value in response.headers.items()
            if key.lower() not in ("content-length", "content-type")
        }
        return Response(
            content=json.dumps(envelope, ensure_ascii=False).encode("utf-8"),
            status_code=response.status_code,
            headers=headers,
            media_type="application/json",
        )
