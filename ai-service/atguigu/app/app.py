import asyncio
import logging
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from atguigu.agent.agent import create_ai_agent
from atguigu.app.routers import run, admin
from atguigu.common.settings import get_settings

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def _credentials_stamp(path: str):
    try:
        stat = Path(path).stat()
        return stat.st_mtime_ns, stat.st_size
    except OSError:
        return None


async def _watch_model_credentials(app: FastAPI):
    """监听 Kaggle 凭证文件，刷新后重建 Agent，无需重启服务。"""
    path = get_settings().model_proxy_credentials_file
    if not path:
        return
    last_stamp = _credentials_stamp(path)
    while True:
        await asyncio.sleep(60)
        current = _credentials_stamp(path)
        if current is None or current == last_stamp:
            continue
        try:
            app.state.agent = create_ai_agent()  # type:ignore
            last_stamp = current
            logger.info("检测到 Kaggle 凭证文件更新，已重建 Agent")
        except Exception:
            logger.exception("Kaggle 凭证更新后重建 Agent 失败，下一轮重试")


async def lifespan(app: FastAPI):
    # 基于应用级别初始化了一个Agent对象，各个路由请求都能够使用到。
    app.state.agent = create_ai_agent()  # type:ignore
    watcher = asyncio.create_task(_watch_model_credentials(app))
    app.state.credential_watcher = watcher
    try:
        yield  # 处理路由请求
    finally:
        watcher.cancel()
        try:
            await watcher
        except asyncio.CancelledError:
            pass


app = FastAPI(title="Travel AI Service", lifespan=lifespan)
app.include_router(run.router)
app.include_router(admin.router)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5174",
        "http://127.0.0.1:5174"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)
