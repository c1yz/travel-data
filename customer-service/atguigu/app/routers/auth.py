import secrets
import time
from typing import Literal

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

from atguigu.app.services.auth import encode_access_token, encode_teacher_token
from atguigu.common.settings import get_settings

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


class TeacherTokenRequest(BaseModel):
    password: str = Field(description="教师模式密码")


class TeacherTokenResponse(BaseModel):
    access_token: str
    token_type: str = "teacher"
    expires_in: int


@router.post("/teacher-token", description="校验教师密码并签发教师模式令牌")
def issue_teacher_token(payload: TeacherTokenRequest) -> TeacherTokenResponse:
    settings = get_settings()
    if not secrets.compare_digest(payload.password, settings.teacher_password):
        time.sleep(0.6)
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="教师密码不正确")
    return TeacherTokenResponse(
        access_token=encode_teacher_token(),
        expires_in=settings.teacher_token_expire_minutes * 60,
    )