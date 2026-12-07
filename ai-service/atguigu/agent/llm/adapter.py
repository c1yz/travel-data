"""
适配不用提供商的模型：
要求模型返回的都不是纯文本，都是结构化对象。（必选）
"""
from pathlib import Path

from langchain_deepseek import ChatDeepSeek
from langchain_openai import ChatOpenAI
from typesafe_sdk import AsyncTypeSafeClient

from atguigu.common.settings import get_settings


def _read_model_proxy_credentials() -> tuple[str, str] | None:
    """读取刷新容器写出的 MODEL_PROXY_* 文件；不存在时返回 None，回退到环境变量。"""
    path = get_settings().model_proxy_credentials_file
    if not path:
        return None
    try:
        lines = Path(path).read_text(encoding="utf-8").splitlines()
    except OSError:
        return None

    values = {}
    for line in lines:
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip()
    url = values.get("MODEL_PROXY_URL", "")
    key = values.get("MODEL_PROXY_API_KEY", "")
    return (url, key) if url and key else None


def _kaggle_base_url(raw_base_url: str) -> str:
    """Kaggle Model Proxy 的 OpenAI 兼容地址：/models 后面要补 /openapi。"""
    base_url = (raw_base_url or "").strip().rstrip("/")
    if not base_url:
        raise RuntimeError("MODEL_PROXY_URL 未配置，请先执行 kaggle benchmarks auth 生成凭证")
    if base_url.endswith("/models"):
        base_url += "/openapi"
    return base_url


def get_kaggle_model_client():
    """
    职责：返回 Kaggle Model Proxy 的 Gemini 客户端（主模型）
    凭证优先读动态文件，其次读环境变量；底层走 OpenAI 兼容接口。
    """
    settings = get_settings()
    credentials = _read_model_proxy_credentials()
    if credentials:
        base_url, api_key = credentials
    else:
        base_url, api_key = settings.llm_base_url, settings.llm_api_key
    if not api_key:
        raise RuntimeError("MODEL_PROXY_API_KEY 未配置，请先执行 kaggle benchmarks auth 生成凭证")

    return ChatOpenAI(
        model=settings.llm_model,
        api_key=api_key,  # type:ignore
        base_url=_kaggle_base_url(base_url),
        temperature=0.3,
        timeout=settings.llm_timeout_seconds,
        max_retries=settings.llm_max_retries,
    )


def get_deepseek_model_client():
    """
    职责：返回 DeepSeek 客户端（第 1 个备用模型）
    关闭思考模式，否则结构化输出强制 tool_choice 会触发 400。
    """
    settings = get_settings()
    if not settings.deepseek_api_key:
        raise RuntimeError("DEEPSEEK_API_KEY 未配置，无法启用 DeepSeek 备用模型")
    return ChatDeepSeek(
        model=settings.deepseek_model,
        api_key=settings.deepseek_api_key,  # type:ignore
        base_url=settings.deepseek_base_url,
        timeout=settings.llm_timeout_seconds,
        max_retries=settings.deepseek_max_retries,
        extra_body={
            "thinking": {
                "type": "disabled"
            }
        }
    )


def get_qwen_model_client():
    """
    职责：返回ChatOpen模型客户端[model="qwen3.8-max-0902"](备用模型)
    下游直接处理结构化数据最方便。
    不要单独关闭思考模式:qwen3.8-max-0902

    """
    return ChatOpenAI(
        model=get_settings().llm_fallback_model,
        api_key=get_settings().llm_fallback_api_key,  # type:ignore
        base_url=get_settings().llm_fallback_base_url,
        timeout=get_settings().llm_timeout_seconds,
        max_retries=get_settings().llm_fallback_max_retries
    )


def get_jev_client() -> AsyncTypeSafeClient:
    """获取 TypeSafe Jev 模型客户端实例"""
    settings = get_settings()
    return AsyncTypeSafeClient(
        api_key=settings.typesafe_api_key,
        base_url=settings.typesafe_base_url,
        model=settings.typesafe_model,
    )
