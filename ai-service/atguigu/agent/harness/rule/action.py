from enum import StrEnum
from dataclasses import dataclass
from typing import Any


class ActionCode(StrEnum):
    BROWSE_ORDERS = "browse_orders"          # 查看订单列表
    OPEN_ORDER_DETAIL = "open_order_detail"  # 查看订单详情
    CANCEL_ORDER = "cancel_order"            # 前往取消订单


@dataclass(slots=True, frozen=True)
class ActionDefinition:
    """
    定义按钮信息
    """
    action_code: ActionCode
    label: str
    description: str
    path_template: str
    requires_order: bool = True

    def build_page(self, resource_id: str | None = None) -> dict[str, Any]:
        if self.requires_order and not resource_id:
            raise ValueError(f"页面动作 {self.action_code} 需要订单 ID")
        return {
            "label": self.label,
            "description": self.description,
            "href": self.path_template.format(resource_id=resource_id)
        }


class ActionCatalog:
    # catalog 目录
    """
    集中管理按钮信息
    """

    def __init__(self, action_definitions: list[ActionDefinition]):
        self.action_definitions = {
            action_definition.action_code: action_definition
            for action_definition in action_definitions
        }

    def get_action_definition(self, action_code: ActionCode) -> ActionDefinition | None:

        return self.action_definitions.get(action_code)  # 返回 action_code 对应的 action_definition

    def get_action_index(self) -> str:
        """
        职责：返回给LLM根据任务确定按钮的上下文信息
        """
        return "\n".join(f"{action_definition.action_code}: {action_definition.description}"
                         for action_definition in self.action_definitions.values())


ACTION_CATALOG = ActionCatalog(
    action_definitions=[
        ActionDefinition(
            action_code=ActionCode.BROWSE_ORDERS,
            label="查看我的订单",
            description="进入订单列表页查看全部订单",
            path_template="/me/orders",
            requires_order=False,
        ),
        ActionDefinition(
            action_code=ActionCode.OPEN_ORDER_DETAIL,
            label="查看订单详情",
            description="进入订单详情页核对状态、金额和明细",
            path_template="/me/orders/{resource_id}",
        ),
        ActionDefinition(
            action_code=ActionCode.CANCEL_ORDER,
            label="前往取消订单",
            description="进入订单取消页；仅待支付订单可以取消",
            path_template="/me/orders/{resource_id}/cancel",
        ),
    ]
)
