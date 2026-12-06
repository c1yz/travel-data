"""
负责处理消息
"""
import asyncio
import logging
from datetime import timedelta
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from atguigu.app.models.enums import TurnStatus
from atguigu.app.models.models import ConversationTurn
from atguigu.app.services.auth import encode_access_token
from atguigu.app.services.chat import ChatService
from atguigu.common.settings import get_settings
from atguigu.common.utils import get_utcnow
from atguigu.infrastructure.db import AsyncSessionFactory

logging.basicConfig(level=logging.INFO)

logger = logging.getLogger(__name__)


class AIWorker:

    def __init__(self):

        self._settings = get_settings()
        self._session_factory = AsyncSessionFactory

    async def start(self):
        """
        职责：主轮询方法的入口
        :return:
        """
        logger.info("AI Worker已启动")

        try:
            recovered = await self._recover_orphan_turns()
            if recovered:
                logger.warning("已回收 %s 条上次异常退出遗留的 RUNNING 轮次", recovered)
        except Exception:
            logger.exception("回收遗留 RUNNING 轮次失败，Worker 继续启动")

        while True:
            try:
                claimed_turn = await self._claim_process_turn()
            except Exception:
                logger.exception("AI Worker 本轮处理异常，1 秒后继续")
                await asyncio.sleep(1)
                continue
            # 没有领取到，休眠一会，为了防止cpu空转
            if not claimed_turn:
                await asyncio.sleep(self._settings.ai_worker_poll_interval_ms / 1000)  # 100ms

    async def _recover_orphan_turns(self) -> int:
        """
        职责：回收上次进程异常退出时遗留的 RUNNING 轮次
        1. 同会话已有 COLLECTING 轮次：把 RUNNING 置为 SUPERSEDED（消息会并入新的 COLLECTING 轮次）
        2. 重试次数已达上限：置为 FAILED
        3. 其余：退回 COLLECTING 并立即到期，让 Worker 重新领取
        """
        async with self._session_factory() as session:
            turns = (await session.scalars(
                select(ConversationTurn).where(ConversationTurn.status == TurnStatus.RUNNING)
            )).all()
            for turn in turns:
                await self._recover_running_turn(session, turn)
            await session.commit()
            return len(turns)

    async def _reset_turn_after_error(self, turn_id: str) -> None:
        """职责：本轮处理抛异常后，把已领取的 RUNNING 轮次放回可领取状态，避免该会话被永久阻塞"""
        async with self._session_factory() as session:
            turn = await session.get(ConversationTurn, turn_id)
            if turn is None or turn.status != TurnStatus.RUNNING:
                return
            await self._recover_running_turn(session, turn)
            await session.commit()

    async def _recover_running_turn(self, session: AsyncSession, turn: ConversationTurn) -> None:
        """职责：按会话现状决定一条 RUNNING 轮次的去向（启动回收与异常恢复共用）"""
        has_collecting = await session.scalar(
            select(ConversationTurn.id).where(
                ConversationTurn.conversation_id == turn.conversation_id,
                ConversationTurn.status == TurnStatus.COLLECTING,
            ).limit(1)
        )
        if has_collecting:
            turn.status = TurnStatus.SUPERSEDED
        elif turn.attempts >= self._settings.ai_worker_max_attempts:
            turn.status = TurnStatus.FAILED
        else:
            turn.status = TurnStatus.COLLECTING
            turn.collect_until = get_utcnow() + timedelta(seconds=self._settings.ai_worker_retry_delay_seconds)

    async def _claim_process_turn(self) -> bool:
        """
        职责：领取轮次并且处理领到的轮次
        :return:
        """

        async  with  self._session_factory() as session:
            # 1. 实例化ChatService
            chat_service = ChatService(session)

            # 2. 领取轮次并且组装AI Service请求的载荷数据
            claimed_turn_payload = await chat_service.claim_turn_build_payload()
            if claimed_turn_payload is None:
                return False

            # 3. 解包claimed_turn_payload--->tuple[claimed_turn,payload]
            claimed_turn, payload, user_id = claimed_turn_payload
            turn_id = claimed_turn.id  # 回滚会清掉对象状态，先把 ID 存下来

            # 4. 调用AI Service，处理结果并结算轮次
            try:
                ai_result, error = await self._call_ai_service(payload, user_id)
                await chat_service.finish_turn(claimed_turn, ai_result, error)
            except Exception:
                logger.exception("轮次 %s 处理异常，回滚后重新排队", turn_id)
                await session.rollback()
                try:
                    await self._reset_turn_after_error(turn_id)
                except Exception:
                    logger.exception("轮次 %s 恢复失败，将在下次重启时回收", turn_id)
                return True

            return True

    async def _call_ai_service(self,
                               payload: dict[str, Any],
                               user_id: str
                               ) -> tuple[dict[str, Any] | None, Exception | None]:
        """
        职责：调用AI Service
        携带两部分的认证信息：
        1. 用户身份的令牌，确保AI Service推理任务的时候，锁定用户
        2. 服务之间调用认证令牌。确保服务调用可信
        :param payload:
        :param user_id:
        :return:
        """

        # 1. 构建访问令牌
        access_token = encode_access_token(user_id)

        # 2. 构建请求头数据
        headers = {
            "Authorization": f"Bearer {access_token}",
            "X-Internal-Service-Token": self._settings.internal_service_token,
        }

        # 3. 获取http客户端，发送请求 获取响应(粘贴)

        # c) 构建超时
        timeout = httpx.Timeout(self._settings.ai_timeout_seconds, connect=3)

        # d) 发送请求
        try:
            async with httpx.AsyncClient(timeout=timeout, trust_env=False) as client:
                response = await client.post(
                    f"{self._settings.ai_service_url}/internal/v1/agent/runs",
                    headers=headers,
                    json=payload,
                )
                response.raise_for_status()
                return response.json(), None
        except httpx.HTTPStatusError as exc:
            logger.exception(
                "会话 %s 调用 AI Service 失败: %s, 响应体: %s",
                payload["conversation_id"],
                exc,
                exc.response.text,
            )
            return None, exc
        except Exception as exc:
            logger.exception("会话 %s 调用 AI Service 失败: %s", payload["conversation_id"], exc)
            return None, exc