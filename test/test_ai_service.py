"""ai-service 单元测试（不调用 LLM、不连数据库）

运行方式（在 ai-service 目录）：
    uv run --with pytest python -m pytest ../test/test_ai_service.py -q
"""

import inspect

import pytest

from atguigu.agent.harness.rule.action import ACTION_CATALOG, ActionCode
from atguigu.agent.harness.rule.skill import SKILL_CATALOG
from atguigu.agent.harness.tools.catelog import TOOL_CATALOG
from atguigu.agent.harness.validator.action import validate_action
from atguigu.agent.harness.validator.answer import validate_answer
from atguigu.agent.harness.validator.errors import ValidatedAgentOutputError
from atguigu.agent.harness.validator.validator import _build_clarify_choices
from atguigu.agent.llm.output import PageAction
from atguigu.agent.llm.prompt import get_system_prompt
from atguigu.app.models.models import AgentToolCall
from atguigu.common import utils
from atguigu.common.settings import get_settings
from atguigu.infrastructure.client import EcommerceClient

EXPECTED_TOOLS = {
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
    "list_orders",
    "get_order",
    "list_refund_requests",
    "load_skill",
    "search_knowledge",
}


def make_call(tool_name: str, arguments: dict, data, success: bool = True, call_id: str = "c1") -> AgentToolCall:
    return AgentToolCall(
        trace_id="test-trace",
        tool_call_id=call_id,
        tool_name=tool_name,
        arguments=arguments,
        result={
            "success": success,
            "code": "OK" if success else "TOOL_CALL_FAILED",
            "message": "OK" if success else "failed",
            "data": data,
        },
        success=success,
        latency_ms=1,
    )


def order_data(status_code: str = "pending_payment") -> dict:
    return {
        "orderId": 301,
        "orderNo": "ORD0000000001",
        "orderTypeCode": "flight_cabin",
        "statusCode": status_code,
        "payableAmount": 880.0,
    }


def test_settings_use_travel_fields():
    settings = get_settings()
    assert settings.travel_base_url.endswith("/compat/api/v1")
    assert not hasattr(settings, "ecommerce_base_url")


def test_client_supports_unwrap_list_and_error_message():
    signature = inspect.signature(EcommerceClient.get_json)
    source = inspect.getsource(EcommerceClient.get_json)
    assert "unwrap_list" in signature.parameters
    assert 'get("list")' in source
    assert "HTTPStatusError" in source


def test_tool_catalog_has_18_travel_tools():
    names = {tool.name for tool in TOOL_CATALOG.get_agent_tools()}
    assert names == EXPECTED_TOOLS
    assert all(name not in names for name in ("search_products", "get_product", "get_logistics", "list_after_sales"))


def test_skill_catalog_has_4_skills_and_valid_tools():
    skill_codes = {skill.skill_code.value for skill in SKILL_CATALOG.get_skill_definitions()}
    assert skill_codes == {"product_service", "order_service", "refund_service", "policy_service"}

    tool_names = {tool.name for tool in TOOL_CATALOG.get_agent_tools()}
    for skill in SKILL_CATALOG.get_skill_definitions():
        assert set(skill.tools) <= tool_names, f"{skill.skill_code} 引用了不存在的工具"


def test_action_catalog_and_build_page():
    definitions = ACTION_CATALOG.action_definitions
    assert set(definitions) == {ActionCode.BROWSE_ORDERS, ActionCode.OPEN_ORDER_DETAIL, ActionCode.CANCEL_ORDER}
    assert definitions[ActionCode.BROWSE_ORDERS].requires_order is False
    assert definitions[ActionCode.BROWSE_ORDERS].build_page()["href"] == "/me/orders"
    assert definitions[ActionCode.OPEN_ORDER_DETAIL].build_page("301")["href"] == "/me/orders/301"

    with pytest.raises(ValueError):
        definitions[ActionCode.CANCEL_ORDER].build_page()


def test_page_action_resource_id_is_optional():
    assert PageAction(action_code="browse_orders").resource_id is None
    assert PageAction(action_code="open_order_detail", resource_id="301").resource_id == "301"


def test_validate_action_rules():
    assert validate_action(PageAction(action_code="browse_orders"), [])["href"] == "/me/orders"

    pending_call = make_call("get_order", {"order_id": 301}, order_data("pending_payment"))
    assert validate_action(PageAction(action_code="cancel_order", resource_id="301"), [pending_call])["href"] == \
        "/me/orders/301/cancel"

    finished_call = make_call("get_order", {"order_id": 301}, order_data("finished"), call_id="c2")
    assert validate_action(PageAction(action_code="open_order_detail", resource_id="301"), [finished_call])["href"] == \
        "/me/orders/301"

    paid_call = make_call("get_order", {"order_id": 301}, order_data("paid"), call_id="c3")
    with pytest.raises(ValidatedAgentOutputError):
        validate_action(PageAction(action_code="cancel_order", resource_id="301"), [paid_call])


def test_clarify_choices_use_travel_fields():
    list_call = make_call("list_orders", {}, [order_data("paid")])
    choices = _build_clarify_choices([list_call])
    assert choices is not None
    assert choices[0]["object_id"] == "301"
    assert "ORD0000000001" in choices[0]["label"]
    assert "机票" in choices[0]["label"]
    assert "已支付" in choices[0]["description"]


def test_answer_validation():
    list_call = make_call("list_orders", {}, [order_data("pending_payment")])
    validate_answer("订单 ORD0000000001 待支付，金额 880 元", [list_call])

    with pytest.raises(ValidatedAgentOutputError):
        validate_answer("订单 ORD9999999999 已支付", [list_call])


def test_prompt_is_travel_oriented_and_has_date():
    prompt = get_system_prompt()
    assert "旅游平台" in prompt
    assert "【今天日期】" in prompt
    assert [word for word in ("电商", "物流", "发货", "售后") if word in prompt] == []


def test_normalized_resource_id_removed():
    assert not hasattr(utils, "normalized_resource_id")


def test_app_title():
    from atguigu.app.app import app
    assert app.title == "Travel AI Service"
