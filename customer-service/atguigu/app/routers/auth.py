from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field

from atguigu.app.services.auth import encode_access_token

router = APIRouter(prefix="/api/v1/auth", tags=["开发用认证接口"])


class DevTokenRequest(BaseModel):
    user_id: str = Field(pattern=r"^\d+$", description="旅游用户 ID，必须是数字字符串")
    role: Literal["user", "staff", "admin"] = "user"


class DevTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: str
    role: str


@router.post("/dev-token", description="开发环境按 user_id 和 role 签发 JWT")
def issue_dev_token(payload: DevTokenRequest) -> DevTokenResponse:
    token = encode_access_token(payload.user_id, payload.role)
    return DevTokenResponse(
        access_token=token,
        user_id=payload.user_id,
        role=payload.role,
    )