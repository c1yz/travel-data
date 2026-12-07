"""
创建Agent组件

"""

import logging

from langchain.agents import create_agent
from langchain.agents.middleware import ModelFallbackMiddleware

from atguigu.agent.harness.middleware.scope import SkillScopeMiddleware
from atguigu.agent.harness.run.context import AgentRunContext, AgentRunState
from atguigu.agent.harness.tools.catelog import TOOL_CATALOG
from atguigu.agent.llm.adapter import (
    get_deepseek_model_client,
    get_kaggle_model_client,
    get_qwen_model_client,
)
from atguigu.agent.llm.output import AgentOutput
from atguigu.agent.llm.prompt import BASE_PROMPT, get_system_prompt
from atguigu.common.settings import get_settings

logger = logging.getLogger(__name__)


def _build_fallback_models():
    """
    职责：按顺序构建备用模型
    顺序：DeepSeek 1 次 -> Qwen 2 次；加上主模型 Kaggle，共 4 次调用机会。
    未配置 DEEPSEEK_API_KEY 时跳过 DeepSeek，避免必然失败的调用。
    """
    models = []
    if get_settings().deepseek_api_key:
        models.append(get_deepseek_model_client())
    else:
        logger.warning("DEEPSEEK_API_KEY 未配置，跳过 DeepSeek 备用模型")
    models.append(get_qwen_model_client())
    models.append(get_qwen_model_client())
    return models


def create_ai_agent():
    """
    职责：创建Agent对象.至上挂上LLM模型客户端,不是调用Agent.实例化Agent出来
    """

    return create_agent(  # type: ignore
        system_prompt=get_system_prompt(),
        model=get_kaggle_model_client(),  # 初始化的时候给Agent指定的是主模型。
        tools=TOOL_CATALOG.get_agent_tools(),
        middleware=[SkillScopeMiddleware(), ModelFallbackMiddleware(*_build_fallback_models())],
        context_schema=AgentRunContext,
        state_schema=AgentRunState,
        response_format=AgentOutput

    )
