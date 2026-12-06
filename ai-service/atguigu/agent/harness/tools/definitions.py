from langchain_core.tools import tool
from langchain.tools import ToolRuntime
from langchain.messages import ToolMessage
from typing import Annotated

from langgraph.types import Command

from atguigu.agent.harness.rule.skill import SKILL_CATALOG
from atguigu.agent.harness.run.context import AgentRunContext
from atguigu.app.services.admin import search_kb
from atguigu.infrastructure.client import EcommerceClient
from atguigu.agent.harness.tools.executor import tool_executor


def _client(runtime: ToolRuntime[AgentRunContext]) -> EcommerceClient:
    return EcommerceClient(access_token=runtime.context.access_token)


@tool
async def search_areas(
        keyword: Annotated[str, "用户提到的城市名称或全称，例如：上海、杭州、北京"],
        runtime: ToolRuntime[AgentRunContext]
) -> str:
    """
    查询城市地区，把城市名称解析为 areaId。
    用户只说了城市名（例如“上海有什么酒店”），还没有 areaId 时，先调用本工具。
    返回地区 ID、名称、全称和层级；后续酒店、景点、机票、火车票、汽车票、接送服务搜索都要用 areaId。
    """
    client = _client(runtime)
    request_params = {"keyword": keyword, "level": 2, "pageSize": 10}
    tool_params = {"keyword": keyword}
    return await tool_executor.execute_tool(
        runtime,
        "search_areas",
        tool_params,
        lambda: client.get_json("/areas", query_params=request_params, unwrap_list=True)
    )


@tool
async def search_hotels(
        area_id: Annotated[int, "城市地区 ID，来自 search_areas 返回的 areaId"],
        check_in_date: Annotated[str, "入住日期，格式 YYYY-MM-DD"],
        check_out_date: Annotated[str, "离店日期，格式 YYYY-MM-DD"],
        runtime: ToolRuntime[AgentRunContext],
        keyword: Annotated[str | None, "酒店名称关键字，可选"] = None
) -> str:
    """
    按城市和入住日期区间搜索酒店。
    用户询问某个城市的酒店、房价或可订房间时调用。
    返回酒店名称、类型、星级、地址、最低价和可售间数；只读，不会下单。
    """
    client = _client(runtime)
    request_params = {
        "areaId": area_id,
        "checkInDate": check_in_date,
        "checkOutDate": check_out_date,
        "pageSize": 10,
    }
    if keyword:
        request_params["keyword"] = keyword
    tool_params = {
        "area_id": area_id,
        "check_in_date": check_in_date,
        "check_out_date": check_out_date,
        "keyword": keyword,
    }
    return await tool_executor.execute_tool(
        runtime,
        "search_hotels",
        tool_params,
        lambda: client.get_json("/hotels", query_params=request_params, unwrap_list=True)
    )


@tool
async def search_scenic_spots(
        area_id: Annotated[int, "城市地区 ID，来自 search_areas 返回的 areaId"],
        travel_date: Annotated[str, "游玩日期，格式 YYYY-MM-DD"],
        runtime: ToolRuntime[AgentRunContext],
        keyword: Annotated[str | None, "景点名称关键字，可选"] = None
) -> str:
    """
    按城市和游玩日期搜索景点。
    用户询问某个城市的景点、门票或票价时调用。
    返回景点名称、类型、等级、地址、最低票价和可售数量；只读，不会下单。
    """
    client = _client(runtime)
    request_params = {
        "areaId": area_id,
        "travelDate": travel_date,
        "pageSize": 10,
    }
    if keyword:
        request_params["keyword"] = keyword
    tool_params = {
        "area_id": area_id,
        "travel_date": travel_date,
        "keyword": keyword,
    }
    return await tool_executor.execute_tool(
        runtime,
        "search_scenic_spots",
        tool_params,
        lambda: client.get_json("/scenic-spots", query_params=request_params, unwrap_list=True)
    )


@tool
async def search_flights(
        departure_area_id: Annotated[int, "出发城市地区 ID，来自 search_areas"],
        arrival_area_id: Annotated[int, "到达城市地区 ID，来自 search_areas"],
        departure_date: Annotated[str, "出发日期，格式 YYYY-MM-DD"],
        runtime: ToolRuntime[AgentRunContext]
) -> str:
    """
    搜索指定日期、指定出发和到达城市的航班。
    用户询问机票、航班时刻或票价时调用。
    返回航班号、航司、起降时间、时长、最低价和可售舱位；只读，不会下单。
    """
    client = _client(runtime)
    request_params = {
        "departureAreaId": departure_area_id,
        "arrivalAreaId": arrival_area_id,
        "departureDate": departure_date,
        "pageSize": 10,
    }
    tool_params = {
        "departure_area_id": departure_area_id,
        "arrival_area_id": arrival_area_id,
        "departure_date": departure_date,
    }
    return await tool_executor.execute_tool(
        runtime,
        "search_flights",
        tool_params,
        lambda: client.get_json("/flights/search", query_params=request_params, unwrap_list=True)
    )


@tool
async def search_trains(
        departure_area_id: Annotated[int, "出发城市地区 ID，来自 search_areas"],
        arrival_area_id: Annotated[int, "到达城市地区 ID，来自 search_areas"],
        departure_date: Annotated[str, "出发日期，格式 YYYY-MM-DD"],
        runtime: ToolRuntime[AgentRunContext]
) -> str:
    """
    搜索指定日期、指定出发和到达城市的火车票。
    用户询问车次、席别或票价时调用。
    返回车次号、起降站、时间、时长、最低价和可售席别；只读，不会下单。
    """
    client = _client(runtime)
    request_params = {
        "departureAreaId": departure_area_id,
        "arrivalAreaId": arrival_area_id,
        "departureDate": departure_date,
        "pageSize": 10,
    }
    tool_params = {
        "departure_area_id": departure_area_id,
        "arrival_area_id": arrival_area_id,
        "departure_date": departure_date,
    }
    return await tool_executor.execute_tool(
        runtime,
        "search_trains",
        tool_params,
        lambda: client.get_json("/trains/search", query_params=request_params, unwrap_list=True)
    )


@tool
async def search_buses(
        departure_area_id: Annotated[int, "出发城市地区 ID，来自 search_areas"],
        arrival_area_id: Annotated[int, "到达城市地区 ID，来自 search_areas"],
        departure_date: Annotated[str, "出发日期，格式 YYYY-MM-DD"],
        runtime: ToolRuntime[AgentRunContext]
) -> str:
    """
    搜索指定日期、指定出发和到达城市的汽车票。
    用户询问班次、票价时调用。
    返回班线名称、起止站、时间、时长、票价和可售数量；只读，不会下单。
    """
    client = _client(runtime)
    request_params = {
        "departureAreaId": departure_area_id,
        "arrivalAreaId": arrival_area_id,
        "departureDate": departure_date,
        "pageSize": 10,
    }
    tool_params = {
        "departure_area_id": departure_area_id,
        "arrival_area_id": arrival_area_id,
        "departure_date": departure_date,
    }
    return await tool_executor.execute_tool(
        runtime,
        "search_buses",
        tool_params,
        lambda: client.get_json("/buses/search", query_params=request_params, unwrap_list=True)
    )


@tool
async def list_transfers(
        area_id: Annotated[int, "服务城市地区 ID，来自 search_areas"],
        business_date: Annotated[str, "服务日期，格式 YYYY-MM-DD"],
        runtime: ToolRuntime[AgentRunContext]
) -> str:
    """
    查询指定城市的接送服务（机场接送、车站接送、包车）。
    用户询问接送机、包车或接送价格时调用。
    返回服务名称、类型、车型、载客人数和可售运力；只读，不会下单。
    """
    client = _client(runtime)
    request_params = {
        "areaId": area_id,
        "businessDate": business_date,
        "pageSize": 10,
    }
    tool_params = {
        "area_id": area_id,
        "business_date": business_date,
    }
    return await tool_executor.execute_tool(
        runtime,
        "list_transfers",
        tool_params,
        lambda: client.get_json("/transfers", query_params=request_params, unwrap_list=True)
    )


@tool
async def get_hotel(
        hotel_id: Annotated[int, "酒店 ID，来自酒店搜索结果返回的 hotelId"],
        check_in_date: Annotated[str, "入住日期，格式 YYYY-MM-DD"],
        check_out_date: Annotated[str, "离店日期，格式 YYYY-MM-DD"],
        runtime: ToolRuntime[AgentRunContext]
) -> str:
    """
    查询一家酒店的详情、房型、价格和库存。
    用户已经明确酒店，询问房型、房间价格或可订数量时调用。
    返回酒店基础信息和房型列表（含首晚价格、可售间数和每日房态）。
    """
    client = _client(runtime)

    async def _operate() -> dict:
        detail = await client.get_json(f"/hotels/{hotel_id}")
        rooms = await client.get_json(
            f"/hotels/{hotel_id}/room-types",
            query_params={"checkInDate": check_in_date, "checkOutDate": check_out_date},
            unwrap_list=True
        )
        return {
            **detail,
            "data": {
                "hotel": detail.get("data"),
                "roomTypes": rooms.get("data") or [],
            }
        }

    return await tool_executor.execute_tool(
        runtime,
        "get_hotel",
        {
            "hotel_id": hotel_id,
            "check_in_date": check_in_date,
            "check_out_date": check_out_date,
        },
        _operate
    )


@tool
async def get_scenic_spot(
        scenic_spot_id: Annotated[int, "景点 ID，来自景点搜索结果返回的 scenicSpotId"],
        travel_date: Annotated[str, "游玩日期，格式 YYYY-MM-DD"],
        runtime: ToolRuntime[AgentRunContext]
) -> str:
    """
    查询一个景点的详情、票种、价格和库存。
    用户已经明确景点，询问票种、门票价格或库存时调用。
    返回景点基础信息和票种列表（含票价、可售数量）。
    """
    client = _client(runtime)

    async def _operate() -> dict:
        detail = await client.get_json(f"/scenic-spots/{scenic_spot_id}")
        tickets = await client.get_json(
            f"/scenic-spots/{scenic_spot_id}/ticket-types",
            query_params={"travelDate": travel_date},
            unwrap_list=True
        )
        return {
            **detail,
            "data": {
                "scenicSpot": detail.get("data"),
                "ticketTypes": tickets.get("data") or [],
            }
        }

    return await tool_executor.execute_tool(
        runtime,
        "get_scenic_spot",
        {
            "scenic_spot_id": scenic_spot_id,
            "travel_date": travel_date,
        },
        _operate
    )


@tool
async def get_flight(
        departure_id: Annotated[int, "航班实例 ID，来自航班搜索结果返回的 departureId"],
        runtime: ToolRuntime[AgentRunContext]
) -> str:
    """
    查询一个航班的详情和舱位价格、库存。
    用户已明确航班，询问舱位、价格或余票时调用。
    返回航班基础信息和舱位商品列表；只读。
    """
    client = _client(runtime)
    tool_params = {"departure_id": departure_id}
    return await tool_executor.execute_tool(
        runtime,
        "get_flight",
        tool_params,
        lambda: client.get_json(f"/flights/{departure_id}")
    )


@tool
async def get_train(
        departure_id: Annotated[int, "车次实例 ID，来自火车票搜索结果返回的 departureId"],
        runtime: ToolRuntime[AgentRunContext]
) -> str:
    """
    查询一个车次的详情和席别价格、库存。
    用户已明确车次，询问席别、价格或余票时调用。
    返回车次基础信息和席位商品列表；只读。
    """
    client = _client(runtime)
    tool_params = {"departure_id": departure_id}
    return await tool_executor.execute_tool(
        runtime,
        "get_train",
        tool_params,
        lambda: client.get_json(f"/trains/{departure_id}")
    )


@tool
async def get_bus(
        departure_id: Annotated[int, "班次实例 ID，来自汽车票搜索结果返回的 departureId"],
        runtime: ToolRuntime[AgentRunContext]
) -> str:
    """
    查询一个汽车班次的详情和票价、库存。
    用户已明确班次，询问票价或余票时调用。
    返回班次基础信息和席位商品列表；只读。
    """
    client = _client(runtime)
    tool_params = {"departure_id": departure_id}
    return await tool_executor.execute_tool(
        runtime,
        "get_bus",
        tool_params,
        lambda: client.get_json(f"/buses/{departure_id}")
    )


@tool
async def get_transfer(
        service_id: Annotated[int, "接送服务 ID，来自接送服务搜索结果返回的 serviceId"],
        runtime: ToolRuntime[AgentRunContext],
        pickup_area_id: Annotated[int | None, "上车城市地区 ID，可选；与 dropoff_area_id、business_date 一起提供才查价格"] = None,
        dropoff_area_id: Annotated[int | None, "下车城市地区 ID，可选；与 pickup_area_id 成对使用"] = None,
        business_date: Annotated[str | None, "服务日期，格式 YYYY-MM-DD；查价格时必填"] = None
) -> str:
    """
    查询一个接送服务的详情；提供上下车城市和日期时，同时返回价格与库存。
    用户询问接送服务的车型、载客量或具体线路价格时调用。
    参数不完整时只返回服务详情，不会因为缺参报错。
    """
    client = _client(runtime)

    async def _operate() -> dict:
        detail = await client.get_json(f"/transfers/{service_id}")
        if pickup_area_id is not None and dropoff_area_id is not None and business_date:
            pricing = await client.get_json(
                f"/transfers/{service_id}/pricing",
                query_params={
                    "pickupAreaId": pickup_area_id,
                    "dropoffAreaId": dropoff_area_id,
                    "businessDate": business_date,
                }
            )
            return {
                **detail,
                "data": {
                    "service": detail.get("data"),
                    "pricing": pricing.get("data"),
                }
            }
        return detail

    return await tool_executor.execute_tool(
        runtime,
        "get_transfer",
        {
            "service_id": service_id,
            "pickup_area_id": pickup_area_id,
            "dropoff_area_id": dropoff_area_id,
            "business_date": business_date,
        },
        _operate
    )


@tool
async def list_orders(runtime: ToolRuntime[AgentRunContext]) -> str:
    """
    查询当前用户的订单列表。
    用户询问自己的订单但没有明确订单 ID 时调用。
    返回订单 ID、订单号、订单类型、状态、金额和创建时间；只读，不会取消订单或退款。
    """
    client = _client(runtime)
    return await tool_executor.execute_tool(
        runtime,
        "list_orders",
        {},
        lambda: client.get_json("/orders", query_params={"pageSize": 100}, unwrap_list=True)
    )


@tool
async def get_order(
        order_id: Annotated[int, "订单 ID（纯数字），来自订单列表返回的 orderId"],
        runtime: ToolRuntime[AgentRunContext]
) -> str:
    """
    查询当前用户的一条订单详情。
    用户已经明确订单 ID，询问订单状态、金额、明细或出行人时调用。
    返回订单基础信息、订单明细、出行人和支付记录；只读，不会取消订单或退款。
    """
    client = _client(runtime)
    tool_params = {"order_id": order_id}
    return await tool_executor.execute_tool(
        runtime,
        "get_order",
        tool_params,
        lambda: client.get_json(f"/orders/{order_id}")
    )


@tool
async def list_refund_requests(
        runtime: ToolRuntime[AgentRunContext],
        order_id: Annotated[int | None, "可选的订单 ID；提供后只返回该订单的退款申请"] = None
) -> str:
    """
    查询当前用户的退款申请记录。
    用户询问退款进度、退款金额或退款审核结果时调用。
    提供订单 ID 时只返回该订单的退款记录；只读，不会发起退款。
    """
    client = _client(runtime)

    async def _operate() -> dict:
        result = await client.get_json(
            "/refund-requests",
            query_params={"pageSize": 100},
            unwrap_list=True
        )
        if order_id is not None:
            result["data"] = [
                item for item in (result.get("data") or [])
                if item.get("orderId") == order_id
            ]
        return result

    tool_params = {"order_id": order_id}
    return await tool_executor.execute_tool(
        runtime,
        "list_refund_requests",
        tool_params,
        _operate
    )


@tool
async def load_skill(
        skill_code: Annotated[str, "用户当前问题最相关的领域码"],
        runtime: ToolRuntime[AgentRunContext],
) -> Command:
    """
    加载与用户问题对应的客服领域技能。
    用户问题属于某个领域，或用户问题切换到另一个领域时调用。
    加载后返回该领域技能的处理指引。
    """
    skill_definition = SKILL_CATALOG.get_skill_definition(skill_code)
    skill_guidance = "\n".join(
        f"{index}. {guidance}" for index, guidance in enumerate(skill_definition.guidance, start=1)
    )
    return Command(
        update={
            "skill_code": skill_code,
            "messages": [ToolMessage(
                content=f"已经加载领域技能{skill_code}下的领域码，且该领域下的领域技能规则是{skill_guidance}",
                tool_call_id=runtime.tool_call_id,
            )]
        }
    )


@tool
async def search_knowledge(
    query: Annotated[str, "需要查询的平台规则、服务政策或帮助说明"],
    runtime: ToolRuntime[AgentRunContext]
) -> str:
    """
    查询平台知识内容。
    用户询问退款规则、服务政策时调用。
    该工具不用于查询订单、商品、库存等实时业务数据。
    """
    return await tool_executor.execute_tool(
        runtime=runtime,
        tool_name="search_knowledge",
        tool_arguments={"query": query},
        operate=lambda: search_kb()
    )