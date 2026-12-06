import jwt
from typing import Annotated

from fastapi import Header

from .config import JWT_ALGORITHM, JWT_SECRET
from .database import fetch_one
from .errors import not_found, unauthorized


UserIdHeader = Annotated[
    str | None,
    Header(
        alias="X-User-Id",
        description=(
            "演示环境用户标识，直接传 users.id，例如 10001。"
            "与 Authorization 二选一；服务端校验为数字、用户存在且状态不是 inactive。"
        ),
    ),
]

AuthorizationHeader = Annotated[
    str | None,
    Header(
        description=(
            "演示环境 Bearer Token，载荷需包含数字 user_id，"
            "例如 Authorization: Bearer <JWT>。与 X-User-Id 二选一。"
        ),
    ),
]


def _decode_user_id(authorization: str) -> int:
    if not authorization.lower().startswith("bearer "):
        raise unauthorized("Authorization 必须使用 Bearer Token")
    token = authorization.split(" ", 1)[1].strip()
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except jwt.PyJWTError as exc:
        raise unauthorized("用户身份认证失败") from exc
    user_id = str(payload.get("user_id", "")).strip()
    if not user_id.isdigit():
        raise unauthorized("令牌中的用户标识必须为合法数字")
    return int(user_id)


def get_current_user_id(
    x_user_id: UserIdHeader = None,
    authorization: AuthorizationHeader = None,
) -> int:
    if x_user_id is not None and x_user_id.strip():
        if not x_user_id.strip().isdigit():
            raise unauthorized("X-User-Id 必须为合法数字")
        user_id = int(x_user_id.strip())
    elif authorization is not None and authorization.strip():
        user_id = _decode_user_id(authorization.strip())
    else:
        raise unauthorized("缺少请求头 X-User-Id 或 Authorization")
    user = fetch_one(
        """
        SELECT id, status_code
        FROM users
        WHERE id = %s
        """,
        (user_id,),
    )
    if user is None:
        raise not_found("当前用户不存在")
    if user["status_code"] == "inactive":
        raise unauthorized("当前用户状态不可用")
    return user_id
