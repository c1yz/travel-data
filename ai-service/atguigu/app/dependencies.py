from typing import Annotated

import jwt
from fastapi import Depends, Header, HTTPException, status, Request
from sqlalchemy.ext.asyncio import AsyncSession

from atguigu.agent.agent import create_ai_agent
from atguigu.agent.harness.run.execute import AgentExecute
from atguigu.app.schemas import CurrentUser
from atguigu.app.services.admin import AdminService
from atguigu.common.settings import get_settings
from atguigu.infrastructure.db import get_async_session
from atguigu.app.services.auth import get_authorized_user

SessionDep = Annotated[AsyncSession, Depends(get_async_session)]


def require_user(authorization: Annotated[str | None, Header()] = None) -> CurrentUser:
    return get_authorized_user(authorization, "user")


def require_admin(authorization: Annotated[str | None, Header()] = None) -> CurrentUser:
    return get_authorized_user(authorization, "admin")


def require_internal_service(token: Annotated[str | None, Header(alias="X-Internal-Service-Token")] = None):
    """只允许 Customer Service 调用内部接口"""
    if token != get_settings().internal_service_token:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无效的内部访问令牌")


def require_teacher(token: Annotated[str | None, Header(alias="X-Teacher-Token")] = None) -> None:
    """教师模式令牌，由 customer-service 签发，与 AI 服务共享 JWT 密钥。"""
    if not token:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="需要教师模式授权")
    try:
        payload = jwt.decode(
            token,
            key=get_settings().jwt_secret,
            algorithms=[get_settings().jwt_algorithm],
        )
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="教师模式已失效，请重新登录",
        ) from exc
    if payload.get("scope") != "teacher":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="需要教师模式授权")


def get_agent_executor(session: SessionDep, request: Request) -> AgentExecute:
    return AgentExecute(session, agent=request.app.state.agent)  # 从共享的fastapi实例对象的state容器获取到的。


def get_admin_service(session: SessionDep) -> AdminService:
    return AdminService(session)


UserDep = Annotated[CurrentUser, Depends(require_user)]
AdminDep = Annotated[CurrentUser, Depends(require_admin)]
TeacherDep = Annotated[None, Depends(require_teacher)]

AgentExecuteDep = Annotated[AgentExecute, Depends(get_agent_executor)]  # AgentExecuteDep是由fastapi依赖注入的

AdminServiceDep = Annotated[AdminService, Depends(get_admin_service)]
