"""

职责：裁剪工具
"""
from typing import Callable, Awaitable

from langchain.agents.middleware import AgentMiddleware, ModelRequest, ModelResponse

from atguigu.agent.harness.rule.skill import SKILL_CATALOG
from atguigu.agent.harness.run.context import AgentRunContext
from atguigu.agent.llm.output import AgentOutput


class SkillScopeMiddleware(AgentMiddleware[AgentRunContext, AgentOutput]):

    async def awrap_model_call(
        self,
        request: ModelRequest[AgentRunContext],
        handler: Callable[[ModelRequest[AgentRunContext]], Awaitable[ModelResponse[AgentOutput]]],
    ) -> ModelResponse[AgentOutput]:

        # 1. 白名单起点：永远保留 load_skill
        allow_tool_name = ["load_skill"]
        # 2. 从 Agent 状态里取出当前已加载的技能码
        skill_code = request.state.get('skill_code')

        # 3. 有技能 → 把这个领域包里的工具名加进白名单
        if skill_code is not None:
            skill_definition = SKILL_CATALOG.get_skill_definition(skill_code)
            allow_tool_name.extend(skill_definition.tools)

        # 4. 从 Agent 持有的全部工具中，只留下白名单里的
        allow_tool = [agent_tool for agent_tool in request.tools if agent_tool.name in allow_tool_name]

        # 5. 用修改后的请求继续调用模型
        return await handler(
            request.override(tools=allow_tool, model_settings={"parallel_tool_calls": False})
        )  # Agent调用LLM的一次请求
