from typing import Any

from atguigu.agent.harness.rule.action import ACTION_CATALOG, ActionCode
from atguigu.agent.harness.validator.errors import ValidatedAgentOutputError
from atguigu.agent.llm.output import PageAction
from atguigu.app.models.models import AgentToolCall


def validate_action(
    page_action: PageAction | None,
    successful_bs_tool_calls: list[AgentToolCall]
) -> dict[str, Any] | None:

    """
    职责：校验页面动作（只读客服只允许生成页面跳转，不执行写操作）
    """

    # 1. 没有页面动作直接放行
    if page_action is None:
        return None

    # 2. 校验 action_code 是否在白名单内
    action_code = page_action.action_code
    action_definition = ACTION_CATALOG.get_action_definition(action_code)
    if action_definition is None:
        raise ValidatedAgentOutputError(f"生成的行动码{action_code}，不在可用的页面动作允许范围之内")

    # 3. 不需要订单 ID 的动作（订单列表）直接生成按钮
    if not action_definition.requires_order:
        return action_definition.build_page()

    # 4. 需要订单 ID 的动作：必须是纯数字，并且经过 get_order 成功确认
    resource_id = (page_action.resource_id or "").strip()
    if not resource_id.isdigit():
        raise ValidatedAgentOutputError(f"页面动作 {action_code} 必须提供纯数字订单 ID")

    order_info_data = _validate_get_order(resource_id, successful_bs_tool_calls)

    # 5. 校验动作对应的订单状态
    _validate_action_code_order_status(action_code, order_info_data.get("statusCode", ""), resource_id)

    # 6. 生成按钮信息
    return action_definition.build_page(resource_id)


def _validate_get_order(
    resource_id: str,
    successful_bs_tool_calls: list[AgentToolCall]
) -> dict[str, Any]:
    """
    职责：确认工具调用记录中存在 get_order，且查询的正是该订单
    """

    for successful_bs_tool_call in successful_bs_tool_calls:

        if (successful_bs_tool_call.tool_name == "get_order"
            and str(successful_bs_tool_call.arguments.get("order_id")) == resource_id
            and successful_bs_tool_call.success is True
        ):
            return successful_bs_tool_call.result["data"]

    raise ValidatedAgentOutputError(
        f"页面动作引用的订单未经 get_order 工具成功确认：{resource_id}"
    )


def _validate_action_code_order_status(
    action_code: ActionCode,
    order_status: str,
    resource_id: str
):
    """
    职责：校验动作与订单状态是否匹配
    - open_order_detail：任何状态都可以查看
    - cancel_order：仅待支付订单可以取消
    """

    if action_code == ActionCode.OPEN_ORDER_DETAIL:
        return

    if action_code == ActionCode.CANCEL_ORDER and order_status != "pending_payment":
        raise ValidatedAgentOutputError(
            f"订单 {resource_id} 当前状态为 {order_status}，只有 pending_payment（待支付）订单可以取消"
        )