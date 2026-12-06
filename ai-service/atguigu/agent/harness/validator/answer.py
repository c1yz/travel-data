import re

from atguigu.agent.harness.validator.errors import ValidatedAgentOutputError
from atguigu.app.models.models import AgentToolCall


RESOURCE_ID_RE = re.compile(
    r"\b(?:ORD|RFDQ)\d{10}\b",
    re.IGNORECASE,
)  #编码正则表达式

NUMBER_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:元|块)")   #数值正则表达式

STATUS_CODE_MAP = {
    "待支付": {"pending_payment"},
    "已支付": {"paid"},
    "进行中": {"in_progress"},
    "已结束": {"finished"},
    "已完成": {"finished", "success"},
    "已取消": {"cancelled"},
    "待处理": {"pending"},
    "审核通过": {"approved", "success"},
    "已通过": {"approved", "success"},
    "已驳回": {"rejected"},
    "已拒绝": {"rejected"},
    "退款完成": {"success"},
    "已退款": {"success"},
} #状态码映射表



def validate_answer(
        reply_text: str,
        successful_bs_tool_calls: list[AgentToolCall]):
    """
    职责：事实校验
    回复内容一定要基于工具返回的结果。
    优点：比较速度快，在内存直接比较
    缺点：1.误判 2.漏判
    语义: 语义校验。
    缺点：速度不够快、关键字匹配漏掉，order_001
    优点：不关心字符是否完全一样，只关心的是意思相近。
    """

    # 1. 存放三类指标没有找到的可信事实
    unsupported_facts = []

    # 2. 收集证据
    evidence_text, evidence_number = _collect_evidence(successful_bs_tool_calls)

    # 3. 利用正则处理资源编号
    for resource_id in set(re.findall(RESOURCE_ID_RE, reply_text)):
        normalized_id = resource_id.upper()
        if normalized_id in evidence_text:
            continue
        if normalized_id.startswith("ORD"):
            digits = normalized_id[3:]
            if digits.isdigit() and float(int(digits)) in evidence_number:
                continue
        unsupported_facts.append(resource_id)

    # 4. 利用正则处理数值
    for number in set(re.findall(NUMBER_RE, reply_text)):
        if float(number) not in evidence_number:
            unsupported_facts.append(number)

    # 5. 处理状态
    for label, status_codes in STATUS_CODE_MAP.items():
        if label in reply_text and not (status_codes & evidence_text):
            unsupported_facts.append(label)
        for status_code in status_codes:
            if status_code in reply_text and status_code not in evidence_text:
                unsupported_facts.append(status_code)

    if unsupported_facts:
        values = "、".join(unsupported_facts)
        raise ValidatedAgentOutputError(
            f"回复中的业务事实缺少工具支持：{values}，请仅根据工具返回结果回答"
        )


def _collect_evidence(successful_bs_tool_calls: list[AgentToolCall]) -> tuple[set[str], set[float]]:
    """
    职责：收集工具调用结果的证据
    """

    # 1. 定义两个set集合的容器
    evidence_text: set[str] = set()
    evidence_number: set[float] = set()

    def collect(value: object):
        """
        负责递归提取参数部分或者记录数据部分的值，如果发现是字符串，放到evidence_text容器中，如果是数值 放到evidence_number容器中
        """

        if isinstance(value, dict):
            for value in value.values():    # 遍历value值
                collect(value)

        if isinstance(value, list):
            evidence_number.add(len(value))
            for val in value:
                collect(val)
        if isinstance(value, str):
            evidence_text.add(value)

        if isinstance(value, int | float):
            evidence_number.add(float(value))

    # 2. 遍历工具调用记录列表
    for tool_call_record in successful_bs_tool_calls:
        # 2.1 获取记录的参数
        collect(tool_call_record.arguments)  # dict[str,Any]

        # 2.2 获取记录的数据
        collect(tool_call_record.result.get('data'))  # dict[str,Any] list[dict[str,Any]]

    # 3.返回两个set集合
    return evidence_text, evidence_number
