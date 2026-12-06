from pydantic import BaseModel, Field

from atguigu.agent.harness.rule.action import ActionCode
from atguigu.app.models.enums import ReplyType


class PageAction(BaseModel):
    """
    定义 Agent 建议用户前往页面完成的操作
    """
    action_code: ActionCode = Field(description="服务端允许的页面动作编码")
    resource_id: str | None = Field(
        default=None,
        description=(
            "订单 ID（纯数字字符串）。browse_orders 不需要；"
            "open_order_detail / cancel_order 必须是 get_order 成功确认过的订单 ID"
        ),
    )

class AgentOutput(BaseModel):
    """
    Agent的结构化输出
    """
    reply_type: ReplyType = Field(description="本轮客服回复的业务类型")

    text: str = Field(description="可以直接展示给用户的完整回复内容")

    handoff_summary: str | None = Field(
        default=None,
        description="仅当 reply_type 为 REQUEST_HANDOFF 时提供面向人工客服的问题摘要"
    )

    page_action: PageAction | None = Field(
        default=None,
        description="仅当用户要求查看订单列表、查看订单详情或取消订单时提供；仅查询信息时不提供"
    )
