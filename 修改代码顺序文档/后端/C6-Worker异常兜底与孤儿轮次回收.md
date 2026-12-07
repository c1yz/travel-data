# C6-Worker异常兜底与孤儿轮次回收（详细版）

> 所属大块：customer-service
> 前置模块：C1（settings，worker 的轮询/重试配置已存在）、C3（`encode_access_token` 签名，Worker 调用 AI 服务时使用）
> 后续模块：无；建议在联调回归前完成
> 本模块边界： **只改** `../../customer-service/atguigu/app/worker/ai.py`。`chat.py`、`models.py`、`app.py`、`settings.py` 一律不动，原因见第 5 节。
> 行号说明：文中行号以 **当前文件**（改动前）为准，替换后会整体位移，定位时请按方法名/代码片段核对。

---

## 0. 先看全貌：本模块改 1 个文件、4 处

| 编号 | 文件（相对 `travel-data\`） | 改什么 | 是否改变运行行为 |
|---|---|---|---|
| 1 | `../../customer-service/atguigu/app/worker/ai.py` | 补 import：`timedelta`、`select`、`AsyncSession`、`TurnStatus`、`get_utcnow` | 否 |
| 2 | 同上 | `start()`：启动时先回收遗留轮次；循环体包 `try/except`，单次异常不再打死 Worker | 是（异常后 Worker 继续工作） |
| 3 | 同上 | 新增 3 个方法：`_recover_orphan_turns`、`_reset_turn_after_error`、`_recover_running_turn` | 是（重启自动回收、异常后自动重新排队） |
| 4 | 同上 | `_claim_process_turn()`：领取成功后，调用 AI/结算阶段的异常先回滚再把轮次放回可领取状态 | 是（不再留下孤儿 RUNNING） |

**这不是业务改造，而是修复一个已经复现过的稳定性故障**：

- 2026-12-06 的运行日志（`travel-data/logs/customer-service.log`）出现过：
  `Task exception was never retrieved ... UniqueViolation ... uq_executing_turn_per_conversation`；
- 之后数据库里 25 条轮次全部停在 `COLLECTING`、`attempts=0`，AI 客服对所有人都变成兜底转人工；
- 直接原因是：一条 11:22 进程中断留下的孤儿 `RUNNING` 轮次，让同会话的下一条 `COLLECTING` 轮次在领取时撞唯一索引；`AIWorker.start()` 的 `while True` 没有异常保护，整个 Worker task 当场退出，且没有任何代码把它拉起来。

---

## 1. 改动一：`start()` 加启动回收与循环兜底

### 1.1 位置

文件：`../../customer-service/atguigu/app/worker/ai.py`，当前第 27–38 行：

```python
    async def start(self):
        """
        职责：主轮询方法的入口
        :return:
        """
        logger.info("AI Worker已启动")

        while True:
            claimed_turn = await self._claim_process_turn()
            # 没有领取到，休眠一会，为了防止cpu空转
            if not claimed_turn:
                await asyncio.sleep(self._settings.ai_worker_poll_interval_ms / 1000)  # 100ms
```

### 1.2 原代码为什么不适配现在的项目

1. **`while True` 里没有任何异常保护。**
   `_claim_process_turn()` 里任何一行抛出异常（SQLAlchemy `IntegrityError`、`build_request_payload` 的 `IndexError`、`finish_turn` 的 `KeyError` 等），异常会直接冲出 `start()`，协程结束，`asyncio` 只打印一行 `Task exception was never retrieved`，Worker 就永久停了。
2. **Worker 是"一次性"启动的，没有看护。**
   `../../customer-service/atguigu/app/app.py` 第 13–14 行只是 `asyncio.create_task(AIWorker().start())`，没有保存 task 引用、没有 `add_done_callback`、没有重启逻辑。Worker 一死，Web 接口仍然正常（所以现象是"聊天能发、永远没有 AI 回复"）。
3. **崩溃不是偶发，是必然复发。**
   只要进程在某轮 AI 调用期间被重启/关闭，数据库就会留下 `RUNNING` 轮次；下次启动时 `claim_turn_build_payload()` 把同会话的新轮次改成 `RUNNING` 时会撞上 `models.py` 第 51–52 行的部分唯一索引 `uq_executing_turn_per_conversation`，于是每次启动都在同一个地方崩。
4. **启动时没有"善后"。**
   原代码默认"数据库里不会有执行中的轮次"，但重启场景下这个假设不成立。

### 1.3 改成什么样（照着改）

```python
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
```

只加/改了 3 处：

1. `logger.info("AI Worker已启动")` 后面插入启动回收的 `try` 块；
2. `claimed_turn = await self._claim_process_turn()` 包进 `try`；
3. `except` 里记录日志、睡 1 秒、`continue`（不退出循环）。

### 1.4 为什么这样写

- **回收放在循环之前、单独 try**：回收失败（例如数据库暂时连不上）不能阻止 Worker 启动，否则故障从"轮次卡住"扩大成"服务不可用"。
- **`except Exception` 而不是裸 `except:`**：`asyncio.CancelledError` 在 Python 3.8+ 继承自 `BaseException`，用 `Exception` 不会吞掉服务关闭信号；裸 `except` 会让 `Ctrl+C` 关不掉 Worker。
- **异常后 `sleep(1)` 再 `continue`**：如果故障是持续性的（比如数据库挂了），避免 100ms 一次疯狂刷日志、打满 CPU/IO。
- **`continue` 不 `break`**：这正是"Worker 不死"的关键——单轮失败只影响当轮，下一轮继续。

### 1.5 不改会怎样

- 任何一次未捕获异常都会让 AI 客服整体停摆，直到人工重启；
- 对外表现是"回复永远是兜底转人工"，但接口、WebSocket、工单全都正常，非常难定位；
- 每次重启还可能因为孤儿 `RUNNING` 在同一行代码再次崩溃，形成"重启也救不回来"的假象。

### 1.6 注意点

- 不要在 `except` 里 `return`，那等于换一种方式杀死 Worker；
- 不要捕获 `BaseException`；
- 这段只在"异常被抛出到这里"时生效；如果异常发生在领取成功之后，靠第 3、4 处改动收尾（见 2.3、2.4）。

---

## 2. 改动二：新增 3 个回收方法

### 2.1 位置

文件：`../../customer-service/atguigu/app/worker/ai.py`，插在 `start()`（第 38 行结束）与 `_claim_process_turn()`（第 40 行开始）之间。

### 2.2 原代码为什么不适配现在的项目

1. **没有"回收"概念。**
   `conversation_turns` 的 5 个状态里（`enums.py` 第 23–31 行），`RUNNING` 是中间态，只有 `finish_turn()` 会把它改成终态。进程如果没走到 `finish_turn()`，这条记录就永远停在 `RUNNING`。
2. **唯一索引让孤儿轮次"有毒"。**
   `models.py` 第 49–52 行：

   ```python
   Index("uq_collecting_turn_per_conversation", "conversation_id", unique=True,
         postgresql_where=text("status = 'COLLECTING'")),
   Index("uq_executing_turn_per_conversation", "conversation_id", unique=True,
         postgresql_where=text("status = 'RUNNING'"))
   ```

   同一会话同一时刻只允许一条 `RUNNING`。孤儿不清掉，该会话后续所有轮次都领取失败。

3. **不能简单地把 `RUNNING` 全改回 `COLLECTING`。**
   进程死掉后 Web 接口可能还活着，用户可能已经又发了消息，此时同会话**已经有一条 `COLLECTING` 轮次**；把孤儿改回 `COLLECTING` 会撞另一个唯一索引 `uq_collecting_turn_per_conversation`。
4. **`attempts` 的重试语义已经存在。**
   `finish_turn()` 在 `chat.py` 第 318–335 行已经按 `ai_worker_max_attempts` 决定"重试还是转人工"。回收时应该沿用同一套阈值，不能无限回炉。

### 2.3 改成什么样（照着改）

在 `start()` 之后新增以下 3 个方法（逐字照抄）：

```python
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
```

### 2.4 为什么这样写

- **先查"同会话是否已有 COLLECTING"，再决定去向**：这是为了避免撞 `uq_collecting_turn_per_conversation`。有更新的 `COLLECTING` 轮次时，孤儿轮次的用户消息不会丢——`build_request_payload()` 用"上一条非用户消息 ID ~ 最新用户消息 ID"的区间取消息，新区间天然覆盖旧消息。
- **`SUPERSEDED` 表示"这一轮被更新的轮次取代"**：语义和 `finish_turn()` 里"用户插话"的分支一致（`chat.py` 第 305–312 行），前端不需要新状态。
- **沿用 `ai_worker_max_attempts`**：与 `finish_turn()` 保持同一套重试上限，避免两条路径各用各的阈值。
- **`collect_until = now + ai_worker_retry_delay_seconds`**：与 `finish_turn()` 的重试分支（`chat.py` 第 333–335 行）一致，避免同一轮次瞬间被反复领取。
- **`_recover_running_turn` 接收 session，不自己开**：启动回收要在一个事务里批量处理，异常恢复要单独一个事务；抽成一个只改对象、不提交的方法，两边复用。
- **`_reset_turn_after_error` 先 `session.get` 再判断**：异常发生时传入的只是 `turn_id` 字符串，必须在新的 session 里重新取对象才能持久化。

### 2.5 不改会怎样

- 重启后孤儿 `RUNNING` 永远存在，该用户的新消息永远得不到回复；
- 即使加了第 1 处的循环兜底，领取阶段会一直撞唯一索引，Worker 卡在"报错→重试→再报错"的循环里，其他会话也被饿死；
- 用户侧只能通过"转人工"绕过，AI 客服形同虚设。

### 2.6 注意点

- `_recover_orphan_turns` 只在**启动时**跑一次，不要在循环里每轮都全表扫 `RUNNING`；
- 回收逻辑假设**单实例部署**（当前就是单个 `python -m atguigu.main`）。如果以后起多个实例共享同一个 Postgres，启动回收会误伤另一实例正在执行的轮次，需要额外加"租约/心跳"字段，本模块不做；
- 不要把 `FAILED` 分支改成"顺手转人工"：转人工会写工单、改会话模式，属于 `finish_turn()` 的职责，这里只做状态回收，保持边界清晰。

---

## 3. 改动三：`_claim_process_turn()` 的异常收尾

### 3.1 位置

文件：`../../customer-service/atguigu/app/worker/ai.py`，当前第 40–64 行：

```python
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

            # 4. 调用AI Service
            ai_result, error = await self._call_ai_service(payload, user_id)

            # 5. 处理AI Service结果、以及修改轮次的终态
            await chat_service.finish_turn(claimed_turn, ai_result, error)

            return True
```

### 3.2 原代码为什么不适配现在的项目

1. **`claim_turn_build_payload()` 已经提交过事务。**
   `chat.py` 第 210–211 行在领取后立即 `commit()`，此时数据库里的轮次已经是 `RUNNING`、`attempts` 已加 1。
2. **第 4、5 步一旦抛异常，这条 `RUNNING` 就没人管了。**
   异常向上抛出后，第 1 处的 `try/except` 能让 Worker 活着，但这条轮次仍停在 `RUNNING`；同会话的下一条 `COLLECTING` 轮次从此领取必失败，形成"Worker 活着但永远处理不了这个用户"的局部瘫痪。
3. **只靠"下次重启回收"代价太高。**
   运维不可能为了一条坏轮次反复重启服务；运行期就应该把它放回队列（或按尝试次数判失败）。

### 3.3 改成什么样（照着改）

```python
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
```

只加/改了 3 处：

1. 解包后加一行 `turn_id = claimed_turn.id`；
2. 第 4、5 步包进 `try`；
3. `except` 里 `rollback` → `_reset_turn_after_error` → `return True`（把当轮视为"已处理"，不是"没领到"）。

### 3.4 为什么这样写

- **必须先 `session.rollback()`**：异常多半发生在事务中途，session 处于"失败事务"状态；不先回滚，后续任何 SQL（包括新的 session 之外的操作）都会报 `InFailedSqlTransaction`。
- **先存 `turn_id`**：`rollback()` 会让 session 里的对象过期，之后再访问 `claimed_turn.id` 会触发一次隐式刷新；把 ID 提前取出来最稳。
- **用新 session 恢复**：原 session 刚回滚，状态不干净；`_reset_turn_after_error` 内部新开 session，能在原 `async with` 还没退出时独立提交。
- **恢复失败不再向上抛**：否则会走到 `start()` 的 `except`，睡 1 秒后重试——但问题不会因为重试消失，而且会掩盖原始异常的日志。这里记录后继续，轮到下次重启由启动回收兜底。
- **`return True` 而不是 `False`**：返回 `True` 表示"这次循环处理过事情"，避免外层误以为空闲而去额外睡眠；下一轮会照常继续领取。

### 3.5 不改会怎样

- 运行期每出现一次处理异常，就留下一条永久 `RUNNING`，该会话的 AI 回复永久中断；
- Worker 外表"活着"，但会卡在唯一索引冲突上反复报错，其他用户的轮次也拿不到（最老轮次始终领取失败）；
- 只能靠重启 + 启动回收救场，故障半径从一个会话扩大到整个服务。

### 3.6 注意点

- 不要在这里直接改状态而不 `rollback`：`finish_turn()` 可能已往 session 里 add 了消息/工单，提交会把半成品写进库；
- 不要把 `_call_ai_service` 的异常再包一层：它内部已经捕获 `httpx` 异常并以 `error` 返回，会走 `finish_turn()` 的正常重试/转人工；这里捕获的是"它没预料到的异常"（例如返回体结构不对导致的 `KeyError`）；
- 恢复逻辑不创建工单、不改会话模式，只动轮次状态；转人工仍由 `finish_turn()` 负责。

---

## 4. 完整文件代码（可直接整体替换）

文件超过 100 行且改动 4 处，**建议直接整体替换**。完整内容如下：

```python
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
```

---

### 4.1 改完立刻检查

在 `customer-service` 目录执行：

```powershell
uv run python -m compileall -q atguigu/app/worker/ai.py
uv run python -c "from atguigu.app.worker.ai import AIWorker; print([m for m in dir(AIWorker) if m.startswith('_recover') or m == 'start'])"
```

期望输出：

```
['_recover_orphan_turns', '_recover_running_turn', '_reset_turn_after_error', 'start']
```

报错对照：

| 报错 | 说明哪一段没改 |
|---|---|
| `NameError: name 'TurnStatus' is not defined` | 第 4 节 import 段未替换（改动一） |
| `NameError: name 'select' is not defined` | import 段缺少 `from sqlalchemy import select` |
| `NameError: name 'timedelta' is not defined` | import 段缺少 `from datetime import timedelta` |
| `AttributeError: 'AIWorker' object has no attribute '_recover_orphan_turns'` | 改动二的新增方法没粘贴 |
| 导入成功但启动日志没有 `已回收` | 改动一的 `start()` 没有调用回收（或库里本来就没有 RUNNING） |

---

## 5. 本模块明确不改的项（以及原因）

| 文件/内容 | 为什么本模块不动 |
|---|---|
| `../../customer-service/atguigu/app/services/chat.py` | `claim_turn_build_payload()`、`finish_turn()` 的领取/重试/转人工语义保持不变；本模块只在 Worker 层做异常收尾 |
| `../../customer-service/atguigu/app/models/models.py` | 两个部分唯一索引正是安全网，不删不改；回收逻辑刻意绕开冲突 |
| `../../customer-service/atguigu/app/models/enums.py` | `TurnStatus` 5 个状态足够用，不新增状态 |
| `../../customer-service/atguigu/app/app.py` | `asyncio.create_task` 的 task 引用问题属于另一个隐患（GC 风险），本次故障与它无关，暂不动 |
| `../../customer-service/atguigu/common/settings.py` | 不需要新配置；异常后的 1 秒退避先写常量，避免 `.env` 扩散 |
| `../../customer-service/atguigu/app/worker/realtime.py` | 实时推送 Worker 的异常模型与 AI Worker 不同，不在本次复现范围内 |

---

## 6. 修改顺序（本模块内部）

1. 备份当前文件（见第 8 节回滚）。
2. 用第 4 节的完整代码整体替换 `../../customer-service/atguigu/app/worker/ai.py`。
3. 在 `customer-service` 目录做第 7.1 节的导入/编译检查。
4. 重启 customer-service，观察启动日志。
5. 做第 7.3、7.4 节的状态检查（可选做 7.5 的孤儿模拟）。

原因：4 处改动集中在同一个文件，整文件替换比"从下往上改 4 段"更不容易漏；导入检查必须先做，避免带着 `NameError` 重启。

---

## 7. 验证

### 7.1 编译与导入

在 `customer-service` 目录执行：

```powershell
uv run python -m compileall -q atguigu/app/worker/ai.py
uv run python -c "from atguigu.app.worker.ai import AIWorker; print([m for m in dir(AIWorker) if m.startswith('_recover') or m == 'start'])"
```

期望输出：

```
['_recover_orphan_turns', '_recover_running_turn', '_reset_turn_after_error', 'start']
```

如果报 `NameError: TurnStatus` / `select` 未定义，说明第 4 节的 import 段没替换完整。

### 7.2 启动日志

重启服务（注意先停掉占用 8000 的旧进程）：

```powershell
uv run -m atguigu.main
```

期望看到（顺序固定）：

```
INFO:atguigu.app.worker.ai:AI Worker已启动
```

如果数据库里存在遗留的 `RUNNING` 轮次，会再多一行：

```
WARNING:atguigu.app.worker.ai:已回收 N 条上次异常退出遗留的 RUNNING 轮次
```

启动后不应再出现 `Task exception was never retrieved`。

### 7.3 轮次状态只读检查

在 `customer-service` 目录执行（只查询，不修改）：

```powershell
@'
import asyncio
from sqlalchemy import text
from atguigu.infrastructure.db import engine

async def main():
    async with engine.connect() as conn:
        rows = (await conn.execute(text("select status, count(*) from conversation_turns group by status order by status"))).all()
        for status, count in rows:
            print(status, count)

asyncio.run(main())
'@ | uv run python -
```

期望：正常情况下 `RUNNING` 为 0（或只是正在处理的那 1 条）；`COLLECTING` 不会长时间堆积。

### 7.4 端到端回归

三个服务都启动后，在 `travel-service` 目录执行：

```powershell
$env:RUN_E2E="1"
uv run --with pytest python -m pytest ../test/e2e_scenarios.py -q
```

期望：`9 passed`（含单场景与 8 场景）。

### 7.5 孤儿轮次模拟（可选，会写测试库）

想亲眼验证"重启自动回收"，可以手动制造一条孤儿（**只对测试环境做**）：

```powershell
@'
import asyncio
from sqlalchemy import text
from atguigu.infrastructure.db import engine

async def main():
    async with engine.begin() as conn:
        row = (await conn.execute(text("select id, conversation_id from conversation_turns order by created_at desc limit 1"))).first()
        await conn.execute(text("update conversation_turns set status='RUNNING' where id=:id"), {"id": row[0]})
        print("marked RUNNING:", row[0], row[1])

asyncio.run(main())
'@ | uv run python -
```

然后重启服务，预期日志出现 `已回收 1 条...`，再用 7.3 检查该轮次已变成 `COLLECTING`/`SUPERSEDED`/`FAILED` 之一，且不再有 `RUNNING`。

---

## 8. 完成标志

- [ ] `worker/ai.py` 的 `start()` 里，领取调用被 `try/except` 包住，异常后 `sleep` + `continue`
- [ ] `start()` 在进入循环前调用 `_recover_orphan_turns()`
- [ ] 存在 `_recover_orphan_turns`、`_reset_turn_after_error`、`_recover_running_turn` 三个方法
- [ ] `_claim_process_turn()` 在领取成功后先保存 `turn_id`，异常时 `rollback` 并调用 `_reset_turn_after_error`
- [ ] 7.1–7.2 的检查输出符合期望
- [ ] `chat.py`、`models.py`、`app.py`、`settings.py`、`realtime.py` 未被改动

---

## 9. 回滚方式

1. 从备份恢复 `../../customer-service/atguigu/app/worker/ai.py`（或从 `D:\sgg\sz260716\customer-service` 复制同名文件）；
2. 重启 customer-service。

回滚后行为回到"单次异常即可打死 Worker + 重启不清孤儿"，只适合临时排查，不建议长期保留。

---

## 10. 常见错误对照

| 现象 | 原因 | 处理 |
|---|---|---|
| 启动即报 `NameError: TurnStatus` / `select` / `AsyncSession` | import 段没替换完整 | 核对第 4 节顶部 import |
| 日志反复刷 `AI Worker 本轮处理异常` | 某条轮次持续失败，或数据库不可用 | 看 traceback；用 7.3 查该会话轮次状态；确认 VM 上的 Postgres 可用 |
| 有 `RUNNING` 但启动日志没有"已回收" | `start()` 没有调用回收，或状态字符串大小写不一致 | 确认 `TurnStatus.RUNNING == "RUNNING"`，确认回收调用在 `while` 之前 |
| `InFailedSqlTransaction` | 异常后没有先 `session.rollback()` | 确认 3.3 节 `except` 第一行是 `await session.rollback()` |
| 回收时撞 `uq_collecting_turn_per_conversation` | 同会话已有 `COLLECTING`，却把孤儿改回 `COLLECTING` | 确认 `_recover_running_turn` 先查 `has_collecting` 并置 `SUPERSEDED` |
| 回收时撞 `uq_executing_turn_per_conversation` | 旧代码残留或手改了状态 | 确认替换的是完整文件，索引本身不要动 |
| `Ctrl+C` 关不掉服务 | 用了裸 `except:` 把 `CancelledError` 吞了 | 只捕获 `Exception` |
| 多实例部署时互相"回收"对方的轮次 | 回收逻辑按单实例设计 | 保持单实例；多实例需要租约字段，另做模块 |
| 重启后老轮次被重新回答、用户收到迟到的回复 | 回收把孤儿改回 `COLLECTING`，这是预期行为 | 属正常语义；不想重答可改为直接置 `FAILED`，但用户会收不到回复 |

---

## 11. 一句话总结

C6 不涉及任何旅游业务逻辑：它让 AI Worker 在异常后继续存活，并在启动/异常时把卡在 `RUNNING` 的孤儿轮次安全地放回队列，避免"一次崩溃、全站客服停摆"。
