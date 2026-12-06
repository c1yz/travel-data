from enum import StrEnum
from dataclasses import dataclass


class SkillCode(StrEnum):
    """
    领域分组(四个领域，四个组)
    """

    PRODUCT_SERVICE = "product_service"
    ORDER_SERVICE = "order_service"
    REFUND_SERVICE = "refund_service"
    POLICY_SERVICE = "policy_service"


@dataclass(slots=True, frozen=True)
class SkillDefinition:
    """定义技能包"""
    skill_code: SkillCode  # 技能属于哪个领域下
    description: str  # 技能包的描述
    tools: list[str]  # 技能包下的干活工具的名字
    guidance: list[str]  # 技能包的指导规则


class SkillCatalog:
    """
    职责：集中管理技能包
    """

    def __init__(self, skill_definitions: list[SkillDefinition]):
        self.skill_definitions = skill_definitions
        self.code_mapping = {skill.skill_code: skill for skill in skill_definitions}  # 技能码和技能包的映射关系

    def get_skill_definitions(self) -> list[SkillDefinition]:
        return self.skill_definitions

    def get_skill_definition(self, skill_code: SkillCode) -> SkillDefinition:
        # 根据技能码获取技能包
        return self.code_mapping[skill_code]

    def get_skill_index(self) -> str:
        """
        职责：提供给LLM 推理当前任务属于哪个领域的必要信息
        """

        return "\n".join(
            f"{skill_definition.skill_code} : {skill_definition.description}"
            for skill_definition in self.skill_definitions
        )


SKILL_CATALOG = SkillCatalog(
    skill_definitions=[
        SkillDefinition(
            skill_code=SkillCode.PRODUCT_SERVICE,
            description="酒店、景点、机票、火车票、汽车票、接送服务的搜索与详情（价格、库存）",
            tools=[
                "search_areas",
                "search_hotels",
                "search_scenic_spots",
                "search_flights",
                "search_trains",
                "search_buses",
                "list_transfers",
                "get_hotel",
                "get_scenic_spot",
                "get_flight",
                "get_train",
                "get_bus",
                "get_transfer",
            ],
            guidance=[
                "用户只给出城市名、还没有 areaId 时，先使用 search_areas 解析出 areaId。",
                "酒店、景点、机票、火车票、汽车票、接送服务的搜索都需要城市 areaId 和日期；缺少时先向用户确认。",
                "用户没有明确具体商品时，使用对应品类的 search_* 工具；已明确 ID 时使用 get_* 工具查询详情。",
                "酒店、景点详情工具会同时返回房型/票种价格与库存；只读，不承诺下单或改价。",
            ]
        ),
        SkillDefinition(
            skill_code=SkillCode.ORDER_SERVICE,
            description="订单列表、订单详情、订单状态、金额及取消订单页面跳转",
            tools=["list_orders", "get_order"],
            guidance=[
                "用户未提供订单 ID 时，先使用 list_orders 查询订单列表。",
                "已知订单 ID 查询状态、金额、明细或出行人时，使用 get_order。",
                "用户要求取消订单时，必须先调用 get_order 确认订单；仅 pending_payment 状态才生成 cancel_order 页面动作，仅查询订单信息时不生成页面动作。",
                "订单只读，客服不能替用户执行取消、支付或修改操作。",
            ]
        ),
        SkillDefinition(
            skill_code=SkillCode.REFUND_SERVICE,
            description="用户实际退款申请记录、审核状态与退款进度",
            tools=["list_refund_requests"],
            guidance=[
                "用户询问自己实际的退款进度、退款金额或审核结果时，使用 list_refund_requests。",
                "已知订单 ID 时可在调用时传入 order_id，只查看该订单的退款记录。",
                "平台退款规则的解释使用 policy_service，不用于判断用户实际退款进度。",
                "只读，不发起退款；旅游订单没有退货、换货和物流概念。",
            ]
        ),
        SkillDefinition(
            skill_code=SkillCode.POLICY_SERVICE,
            description="平台退款规则、服务政策与帮助说明",
            tools=["search_knowledge"],
            guidance=[
                "用户询问平台退款规则、服务政策或帮助说明时，使用 search_knowledge 查询知识库。",
                "知识库内容仅用于解释平台通用规则，不用于查询订单、商品或实际退款进度。",
                "回答规则时以知识库返回内容为准，不要套用电商的物流、七天无理由等话术。",
            ]
        ),
    ]
)