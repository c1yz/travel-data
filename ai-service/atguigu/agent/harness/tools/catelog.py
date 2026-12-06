from enum import StrEnum
from langchain.tools import BaseTool

from atguigu.agent.harness.tools.definitions import (
    search_areas,
    search_hotels,
    search_scenic_spots,
    search_flights,
    search_trains,
    search_buses,
    list_transfers,
    get_hotel,
    get_scenic_spot,
    get_flight,
    get_train,
    get_bus,
    get_transfer,
    list_orders,
    get_order,
    list_refund_requests,
    load_skill,
    search_knowledge,
)


class ToolCategory(StrEnum):
    """
    工具的类别
    """

    BUSINESS = "BUSINESS"  # 业务类型的工具  business
    KNOWLEDGE = "KNOWLEDGE"  # 知识检索类型的工具  knowledge
    GUIDANCE = "GUIDANCE"  # 加载技能的工具  guidance


class ToolCatalog:
    """
    职责：管理工具
    """

    def __init__(self, tools: list[tuple[BaseTool, ToolCategory]]):
        self.tools = [tool for tool, _ in tools]  # 获取到所有的工具对象
        self.tool_category = {tool.name: category for tool, category in tools}  # 映射表存储工具名和工具的类别

    def get_agent_tools(self):
        """
        职责： 获取所有的工具对象，交给Agent使用
        """

        return self.tools

    def get_tool_category(self, tool_name: str) -> ToolCategory:
        """
        职责： 根据工具名获取工具的类别
        """
        return self.tool_category[tool_name]


# 实例化工具目录对象(就是上面定义的工具目录类)
TOOL_CATALOG = ToolCatalog(
    tools=[
        (search_areas, ToolCategory.BUSINESS),
        (search_hotels, ToolCategory.BUSINESS),
        (search_scenic_spots, ToolCategory.BUSINESS),
        (search_flights, ToolCategory.BUSINESS),
        (search_trains, ToolCategory.BUSINESS),
        (search_buses, ToolCategory.BUSINESS),
        (list_transfers, ToolCategory.BUSINESS),
        (get_hotel, ToolCategory.BUSINESS),
        (get_scenic_spot, ToolCategory.BUSINESS),
        (get_flight, ToolCategory.BUSINESS),
        (get_train, ToolCategory.BUSINESS),
        (get_bus, ToolCategory.BUSINESS),
        (get_transfer, ToolCategory.BUSINESS),
        (list_orders, ToolCategory.BUSINESS),
        (get_order, ToolCategory.BUSINESS),
        (list_refund_requests, ToolCategory.BUSINESS),
        (load_skill, ToolCategory.GUIDANCE),
        (search_knowledge, ToolCategory.KNOWLEDGE),
    ]
)