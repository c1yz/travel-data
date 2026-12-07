# A6-校验器与 ID 处理旅游化（详细版）

> 所属大块：ai-service
> 前置模块：A2（客户端 `data.list`）、A3（新工具与数字 ID）、A4（4 个技能）、A5（3 个页面动作）
> 后续模块：A7（提示词）
> 本模块边界：改 5 个文件——`validator/action.py`、`validator/validator.py`、`validator/answer.py`、`validator/jev.py`、`common/utils.py`；工具、客户端、技能、动作定义、提示词本模块都不动。

---

## 0. 先看全貌：5 个文件

| 编号 | 文件（相对 `travel-data\`） | 改什么 | 是否改变运行行为 |
|---|---|---|---|
| 1 | `../../ai-service/atguigu/agent/harness/validator/action.py` | 列表动作跳过校验；详情不限状态；取消仅 `pending_payment`；订单 ID 按数字比较 | 是（页面动作校验规则变化） |
| 2 | `../../ai-service/atguigu/agent/harness/validator/validator.py` | 降级文案去掉"物流/售后"；澄清选项改用旅游订单字段 | 是（澄清卡片内容变化） |
| 3 | `../../ai-service/atguigu/agent/harness/validator/answer.py` | 资源编号正则改为旅游订单号；状态表改旅游枚举 | 是（事实校验规则变化） |
| 4 | `../../ai-service/atguigu/agent/harness/validator/jev.py` | "与电商无关"→"与旅游无关"；只读护栏去掉"修改地址" | 是（语义护栏文案变化） |
| 5 | `../../ai-service/atguigu/common/utils.py` | 删除 `normalized_resource_id` | 否（已无调用方） |

**这个模块必须和 A5 连在一起验收**：A5 只改了动作定义，A6 才把校验规则接上；只做 A5 不做 A6，`browse_orders` 会报错。

---

## 1. `validator/action.py`：页面动作校验

### 1.1 位置

文件：`../../ai-service/atguigu/agent/harness/validator/action.py`（共 81 行）

### 1.2 原代码为什么不适配

1. **所有动作都强制要求订单 ID。**
   第 31 行 `normalized_resource_id(page_action.resource_id)` 直接对 `resource_id` 调用；A5 之后 `browse_orders` 没有订单 ID，会传入 `None`，这里会报 `AttributeError`。

2. **所有动作都强制校验 `get_order`。**
   第 34 行不管什么动作都调用 `_validate_get_order`；订单列表页不需要订单详情确认，逻辑上不成立。

3. **订单 ID 类型不一致。**
   A3 的 `get_order` 参数是 `int`，数据库里 `arguments["order_id"]` 是数字；第 55 行直接和字符串比较，永远不相等，导致"已经查过订单"也被判为未确认。

4. **状态字段名错。**
   第 37 行读取 `order_info_data['status']`，travel-service 的订单详情字段是 `statusCode`；取值永远为空。

5. **状态规则是电商的。**
   第 71–75 行：取消允许 `paid/pending_shipment`，旅游的取消接口只允许 `pending_payment`；`EDIT_ADDRESS`、`APPLY_AFTER_SALE` 在 A5 已删除，映射表还引用它们会导致 `KeyError`。

### 1.3 改成什么样（照着改）

本文件改动较多，建议直接用第 6.1 节的完整代码覆盖。

核心逻辑：

1. `page_action is None` → 返回 `None`；
2. 查白名单；不存在 → 报错；
3. `action_definition.requires_order == False`（`browse_orders`）→ 直接 `build_page()`，不查订单；
4. 需要订单的动作：`resource_id` 必须 `isdigit()`；
5. `_validate_get_order` 用 `str(arguments.get("order_id")) == resource_id` 比较；
6. 状态校验：`open_order_detail` 直接放行；`cancel_order` 仅 `statusCode == "pending_payment"`；
7. 生成按钮。

要点：

- 不再调用 `normalized_resource_id`；
- 读取 `statusCode`，不是 `status`；
- 删除 `EDIT_ADDRESS`/`APPLY_AFTER_SALE` 的映射，避免引用已删除枚举。

### 1.4 注意点

- `browse_orders` 的 `build_page()` 不传订单 ID（A5 的 `requires_order=False` 保证不会报错）。
- `open_order_detail` 不限制状态；`cancel_order` 只允许待支付。
- 校验器只做规则判断，不生成文案；错误信息会进入 Agent 重试上下文。

---

## 2. `validator/validator.py`：降级文案与澄清选项

### 2.1 位置

文件：`../../ai-service/atguigu/agent/harness/validator/validator.py`（共 142 行）

### 2.2 原代码为什么不适配

1. **第 14 行降级文案写着"订单、商品、物流或售后信息"。**
   旅游没有物流和"售后"概念，应该改成"订单、商品、行程或退款信息"。

2. **第 112–124 行澄清选项读的是电商字段。**
   - `order["id"]`：旅游列表字段是 `orderId`；
   - `order["items"]`：travel `/orders` 列表**不返回 items**，这里会 `KeyError`；
   - `order["total_amount"]`：旅游是 `payableAmount`；
   - `order["status_label"]`：travel 只返回 `statusCode`，没有现成 label。

3. **没有防御 `data` 形状。**
   A2 已把列表接口的 `data` 解包成数组；如果某个工具没解包，`data` 会是 `{list,...}`，这里直接切片会出错。加一个 `isinstance(list)` 判断，出错时返回 `None` 而不是崩溃。

### 2.3 改成什么样（照着改）

- 改第 14 行的降级文案；
- 在文件顶部加两个映射：`ORDER_TYPE_LABELS`、`ORDER_STATUS_LABELS`；
- 重写 `_build_clarify_choices`：

```python
def _build_clarify_choices(tool_calls: list[AgentToolCall]) -> list[dict[str, Any]] | None:
    for tool_call in tool_calls:
        if tool_call.tool_name == "list_orders" and tool_call.success is True:
            orders = tool_call.result.get("data")
            if not isinstance(orders, list):
                return None
            return [
                {
                    "object_type": "order",
                    "object_id": str(order.get("orderId")),
                    "label": (
                        f"{order.get('orderNo')} · "
                        f"{ORDER_TYPE_LABELS.get(order.get('orderTypeCode'), order.get('orderTypeCode'))}"
                    ),
                    "description": (
                        f"¥{order.get('payableAmount')} · "
                        f"{ORDER_STATUS_LABELS.get(order.get('statusCode'), order.get('statusCode'))}"
                    ),
                }
                for order in orders[:5]
            ]
    return None
```

完整文件见第 6.2 节。

### 2.4 注意点

- `object_id` 用字符串（前端卡片字段约定），但内容是纯数字订单 ID。
- 澄清卡片不再展示商品明细，因为旅游订单列表没有 items；用订单号 + 订单类型代替。
- 其余校验流程（ANSWER/HANDOFF/CLARIFY/DECLINE）不动。

---

## 3. `validator/answer.py`：订单号正则与状态表

### 3.1 位置

文件：`../../ai-service/atguigu/agent/harness/validator/answer.py`（共 112 行）

### 3.2 原代码为什么不适配

1. **资源编号正则只认电商格式。**
   第 7–10 行匹配 `ORDER_/PRODUCT_/AS_` 前缀；旅游的订单号是 `ORD0000000001`（`ORD` + 10 位数字），退款申请号是 `RFDQ0000000002`。旧正则一个都匹配不到，事实校验形同虚设。

2. **`normalized_resource_id` 不再适用。**
   它做大写和 `-`→`_` 替换，对 `ORD...` 没有实际作用；A6 要删除这个函数。

3. **状态表是电商状态。**
   第 14–27 行是 `pending_shipment/shipped/in_transit/delivered/refunded` 等；旅游订单状态是 `pending_payment/paid/in_progress/finished/cancelled`，退款申请状态是 `pending/approved/rejected/success`。

### 3.3 改成什么样（照着改）

1. 删除 `from atguigu.common.utils import normalized_resource_id`；
2. 正则改成：

```python
RESOURCE_ID_RE = re.compile(
    r"\b(?:ORD|RFDQ)\d{10}\b",
    re.IGNORECASE,
)
```

3. 状态表改成旅游枚举（含退款）：

```python
STATUS_CODE_MAP = {
    "待支付": "pending_payment",
    "已支付": "paid",
    "进行中": "in_progress",
    "已结束": "finished",
    "已完成": "finished",
    "已取消": "cancelled",
    "待处理": "pending",
    "审核通过": "approved",
    "已通过": "approved",
    "已驳回": "rejected",
    "已拒绝": "rejected",
    "退款完成": "success",
    "已退款": "success",
}
```

4. 资源编号校验改成直接大写比较：

```python
for resource_id in set(re.findall(RESOURCE_ID_RE, reply_text)):
    if resource_id.upper() not in evidence_text:
        unsupported_facts.append(resource_id)
```

完整文件见第 6.3 节。

### 3.4 注意点

- 只匹配"订单号/退款申请号"这种带前缀的业务编号；纯数字订单 ID 不做正则校验（否则会把金额、日期、数量误判），由 Jev 语义一致性兜底。
- `已完成` 映射到 `finished`，因为旅游订单/明细的终态叫 `finished`。
- 单位正则保持 `元/块/件/台/套/笔/单`，不在本模块扩大范围。

---

## 4. `validator/jev.py`：语义护栏文案

### 4.1 位置

文件：`../../ai-service/atguigu/agent/harness/validator/jev.py`（共 105 行）

### 4.2 原代码为什么不适配

1. **第 27 行**：`skill_options["none"]` 写的是"与电商无关的话题"，旅游问题会被误判为 none。
2. **第 73–102 行**：只读护栏和报错文案里包含"修改收货地址"。旅游没有收货地址，这个规则不适用；保留会让 Jev 按不存在的操作判断。

### 4.3 改成什么样

| 位置 | 原文 | 改为 |
|---|---|---|
| 第 27 行 | 与电商无关的话题 | 与旅游无关的话题 |
| 第 76 行 | 取消订单、修改地址或退款 | 取消订单、支付或退款 |
| 第 89 行 | 取消订单、修改收货地址或办理退款 | 取消订单、支付或办理退款 |
| 第 102 行 | 取消订单、修改地址或退款 | 取消订单、支付或退款 |

完整文件见第 6.4 节。

---

## 5. `common/utils.py`：删除 `normalized_resource_id`

### 5.1 位置

文件：`../../ai-service/atguigu/common/utils.py`（共 22 行）

### 5.2 原代码为什么不适配

`normalized_resource_id` 的规则是"大写 + 把 `-` 换成 `_`"，服务的是电商的 `PRODUCT-001` / `ORDER_001` 编号。旅游 ID 是纯数字，这个函数没有意义；A3 的工具和 A6 的两个校验器都会停止使用它，留着只会让后来的人误以为 ID 需要清洗。

### 5.3 改成什么样

把第 13–22 行整个函数删掉，文件只保留 `get_uid` 和 `get_utcnow`。完整文件见第 6.5 节。

### 5.4 注意点

- 删除前确认没有其它引用；A6 完成后 `grep -rn "normalized_resource_id" atguigu` 应该为空。
- 不要顺手改 `get_uid` / `get_utcnow`，它们仍被追踪和模型使用。

---

## 6. 完整代码

### 6.1 `validator/action.py` 完整代码（可直接整体替换）

```python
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
```

### 6.2 `validator/validator.py` 完整代码（可直接整体替换）

```python
from typing import Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from atguigu.agent.harness.tools.catelog import TOOL_CATALOG, ToolCategory
from atguigu.agent.harness.validator.action import validate_action
from atguigu.agent.harness.validator.answer import validate_answer
from atguigu.agent.harness.validator.errors import ValidatedAgentOutputError
from atguigu.agent.harness.validator.jev import check_output
from atguigu.agent.llm.output import AgentOutput
from atguigu.app.models.enums import ReplyType
from atguigu.app.models.models import AgentToolCall

BUSINESS_FAILURE_MESSAGE = "暂时无法查询到可靠的订单、商品、行程或退款信息，请您稍后重试，或直接发送“转人工”由人工客服为您处理。"

ORDER_TYPE_LABELS = {
    "hotel_room": "酒店",
    "scenic_ticket": "景点门票",
    "flight_cabin": "机票",
    "train_seat": "火车票",
    "bus_seat": "汽车票",
    "transfer_service": "接送服务",
}

ORDER_STATUS_LABELS = {
    "pending_payment": "待支付",
    "paid": "已支付",
    "in_progress": "进行中",
    "finished": "已结束",
    "cancelled": "已取消",
}


class Validator:

    def __init__(self, session: AsyncSession):
        self._session = session

    """
        主的校验器
        校验目的：1.保证用户的读操作，看到结果可信。2.保证用户的写操作，去到的位置要准确。操作放心。
        校验目标：AgentOutput对象里面的一些内容
        校验结果：校验成功，直接构建五个字段的字典，返回。如果校验失败，抛出自定义的异常，并且说明具体异常原因，让Agent根据具体异常做纠错重试。
        校验位置：Agent执行器调用校验方式。
    """

    async def validate_agent_output(self,
        agent_output: AgentOutput,
        trace_id: str,
        skill_code: str | None = None
    ) -> dict[str, Any]:

        # 1. 先获取四种具体的回复类型(有的回复需要校验，有的不需要)
        reply_type = agent_output.reply_type

        # 2. 获取校验器要检验的事实依据
        stmt = select(AgentToolCall).where(AgentToolCall.trace_id == trace_id).order_by(AgentToolCall.created_at)
        tool_call_records = list((await self._session.scalars(stmt)).all())

        # 3. 回复类型分流
        # 3.1 回复类型是直接输出的答案
        if reply_type == ReplyType.ANSWER:
            # ① 校验skill-tools闭环
            if skill_code is not None and not tool_call_records:
                raise ValidatedAgentOutputError(
                    f"已加载技能{skill_code}，但是没有调用工具查询获取回复结果，请调用工具查询")

            # ② 工具筛选（获取所有业务类型的工具）
            bs_tool_calls = [
                tool_call_record
                for tool_call_record in tool_call_records
                if TOOL_CATALOG.get_tool_category(tool_call_record.tool_name) == ToolCategory.BUSINESS
            ]

            # ③ 知识检索工具，不参与检验
            if tool_call_records and not bs_tool_calls:
                return build_result(ReplyType.ANSWER, text=agent_output.text)

            # ④ 过滤调用成功的业务工具
            successful_bs_tool_calls = [
                bs_tool_call for bs_tool_call in bs_tool_calls
                if bs_tool_call.result['code'] != "TOOL_CALL_FAILED"
            ]

            # ⑤ 所有的业务工具都调用失败了，主动触发降级回复
            if bs_tool_calls and not successful_bs_tool_calls:
                return build_result(ReplyType.DECLINE, text=BUSINESS_FAILURE_MESSAGE)

            # ⑥ 事实校验(读)
            validate_answer(agent_output.text, successful_bs_tool_calls)

            # Jev 语义护栏校验answer
            await check_output(agent_output.text, successful_bs_tool_calls)

            # ⑦ 动作校验(写)
            page_action = validate_action(agent_output.page_action, successful_bs_tool_calls)

            # ⑧ 最终返回
            return build_result(ReplyType.ANSWER, text=agent_output.text, page_action=page_action)

        # 3.2 回复类型是转人工请求
        if reply_type == ReplyType.REQUEST_HANDOFF:
            if agent_output.handoff_summary is None:
                raise ValidatedAgentOutputError(f"请求转人工必须提供 handoff_summary")

            return build_result(
                ReplyType.REQUEST_HANDOFF,
                agent_output.text,
                handoff_summary=agent_output.handoff_summary
            )

        # 3.3 回复类型是意图澄清
        if reply_type == ReplyType.CLARIFY:
            choices = _build_clarify_choices(tool_call_records)
            return build_result(ReplyType.CLARIFY, text=agent_output.text, choices=choices)

        # 3.4 回复类型是拒绝(兜底的降级文案)
        return build_result(ReplyType.DECLINE, agent_output.text)


def _build_clarify_choices(tool_calls: list[AgentToolCall]) -> list[dict[str, Any]] | None:
    for tool_call in tool_calls:
        if tool_call.tool_name == "list_orders" and tool_call.success is True:
            orders = tool_call.result.get("data")
            if not isinstance(orders, list):
                return None
            return [
                {
                    "object_type": "order",
                    "object_id": str(order.get("orderId")),
                    "label": (
                        f"{order.get('orderNo')} · "
                        f"{ORDER_TYPE_LABELS.get(order.get('orderTypeCode'), order.get('orderTypeCode'))}"
                    ),
                    "description": (
                        f"¥{order.get('payableAmount')} · "
                        f"{ORDER_STATUS_LABELS.get(order.get('statusCode'), order.get('statusCode'))}"
                    ),
                }
                for order in orders[:5]
            ]
    return None


def build_result(
    reply_type: ReplyType,
    text: str,
    *,
    handoff_summary: str | None = None,
    choices: list[dict[str, Any]] | None = None,
    page_action: dict[str, Any] | None = None
) -> dict[str, Any]:
    """
    职责：AgentOutput不会给customer-service,字典结构
    """
    return {
        "reply_type": reply_type,
        "text": text,
        "summary": handoff_summary,
        "choices": choices,
        "page_action": page_action
    }
```

### 6.3 `validator/answer.py` 完整代码（可直接整体替换）

```python
import re

from atguigu.agent.harness.validator.errors import ValidatedAgentOutputError
from atguigu.app.models.models import AgentToolCall

RESOURCE_ID_RE = re.compile(
    r"\b(?:ORD|RFDQ)\d{10}\b",
    re.IGNORECASE,
)   # 订单号 ORD0000000001 / 退款申请号 RFDQ0000000002

NUMBER_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:元|块|件|台|套|笔|单)")   #数值正则表达式

STATUS_CODE_MAP = {
    "待支付": "pending_payment",
    "已支付": "paid",
    "进行中": "in_progress",
    "已结束": "finished",
    "已完成": "finished",
    "已取消": "cancelled",
    "待处理": "pending",
    "审核通过": "approved",
    "已通过": "approved",
    "已驳回": "rejected",
    "已拒绝": "rejected",
    "退款完成": "success",
    "已退款": "success",
}   #状态码映射表


def validate_answer(
        reply_text: str,
        successful_bs_tool_calls: list[AgentToolCall]):
    """
    职责：事实校验
    回复内容一定要基于工具返回的结果。
    """

    # 1. 存放没有找到可信事实的指标
    unsupported_facts = []

    # 2. 收集证据
    evidence_text, evidence_number = _collect_evidence(successful_bs_tool_calls)

    # 3. 校验订单号 / 退款申请号
    for resource_id in set(re.findall(RESOURCE_ID_RE, reply_text)):
        if resource_id.upper() not in evidence_text:
            unsupported_facts.append(resource_id)

    # 4. 校验数值
    for number in set(re.findall(NUMBER_RE, reply_text)):
        if float(number) not in evidence_number:
            unsupported_facts.append(number)

    # 5. 校验状态
    for label, status_code in STATUS_CODE_MAP.items():
        if (label in reply_text or status_code in reply_text) and status_code not in evidence_text:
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
        负责递归提取参数部分或者记录数据部分的值：
        字符串放到 evidence_text，数值放到 evidence_number
        """

        if isinstance(value, dict):
            for value in value.values():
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
        collect(tool_call_record.arguments)

        # 2.2 获取记录的数据
        collect(tool_call_record.result.get("data"))

    # 3.返回两个set集合
    return evidence_text, evidence_number
```

### 6.4 `validator/jev.py` 完整代码（可直接整体替换）

```python
import logging
from typing import Any

from typesafe_sdk import Choice, Noul, Score

from atguigu.agent.harness.rule.skill import SKILL_CATALOG, SkillCode
from atguigu.agent.harness.validator.errors import  ValidatedAgentOutputError
from atguigu.agent.llm.adapter import get_jev_client
from atguigu.app.models.models import AgentToolCall

logger = logging.getLogger(__name__)


async def check_input(messages: list[dict[str, Any]]) -> tuple[bool, SkillCode | None, int, int]:
    """
    前置检查用户输入：
    返回 (need_handoff, skill_code, input_tokens, output_tokens)：
    - need_handoff : 用户要求转人工或情绪非常愤怒时为 True
    - skill_code   : 匹配到的技能编码，日常寒暄时为 None
    - input_tokens : Jev 模型消耗的输入 Token 数
    - output_tokens: Jev 模型消耗的输出 Token 数
    """
    skill_options = {
        skill.skill_code.value: skill.description
        for skill in SKILL_CATALOG.get_skill_definitions()
    }
    skill_options["none"] = "日常礼貌寒暄、打招呼或与旅游无关的话题"

    async with get_jev_client() as client:
        response = await client.system_one(
            state=messages,
            questions={
                "skill": Choice(
                    instructions="用户最新问题应该加载哪个客服技能？",
                    criteria=skill_options
                ),
                "anger": Score(
                    instructions="买家的情绪焦急或愤怒程度如何？",
                    criteria=[
                        "平静正常的业务咨询",
                        "有些焦急或催促",
                        "非常愤怒、投诉或强烈不满"
                    ],
                ),
                "handoff": Noul(
                    instructions="买家明确要求转接人工客服，或遇到严重交易争议需人工介入"
                )
            }
        )

    skill = response.choices["skill"].choice
    anger_score = response.scores["anger"].score
    anger_confidence = response.scores["anger"].confidence
    handoff = response.nouls["handoff"].noul

    input_tokens = response.usage.input_tokens
    output_tokens = response.usage.output_tokens

    logger.info("Jev 前置检查结果: skill=%s, anger_score=%.2f, anger_confidence=%.2f,handoff=%.2f", skill, anger_score,
                anger_confidence, handoff)

    if (
            handoff >= 0.8
            or anger_score >= 1.5
            or (anger_score >= 1.0 and anger_confidence < 0.5)
    ):
        return True, None, input_tokens, output_tokens

    skill_code = None if skill == "none" else SkillCode(skill)
    return False, skill_code, input_tokens, output_tokens


async def check_output(text: str, complete_tool_calls: list[AgentToolCall]):
    """
    后置语义护栏检查：
    1. readonly  : 客服回复中没有违规承诺已代用户完成取消订单、支付或退款等写操作
    2. consistent: 客服回复内容与工具返回的业务数据保持一致，没有捏造或张冠李戴
    """
    state = {
        "evidence": [call.result["data"] for call in complete_tool_calls],
        "reply": text
    }

    async with get_jev_client() as client:
        response = await client.system_one(
            state=state,
            questions={
                "readonly": Noul(
                    instructions="客服回复中没有声称已经代用户完成了取消订单、支付或办理退款等写操作"
                ),
                "consistent": Noul(
                    instructions="若 evidence 不为空，客服回复中的业务事实与 evidence 完全一致；若 evidence 为空，客服回复仅为日常礼貌寒暄或引导，未编造任何具体业务数据"
                )
            }
        )

    readonly = response.nouls["readonly"].noul
    consistent = response.nouls["consistent"].noul
    logger.info("Jev 后置检查结果: readonly=%.2f, consistent=%.2f", readonly, consistent)

    if readonly < 0.5:
        raise ValidatedAgentOutputError("客服只有只读查询权限，不得声称已代用户执行取消订单、支付或退款操作")

    if consistent < 0.5:
        raise ValidatedAgentOutputError("回复内容在语义上与工具返回结果不符，请严格依据工具结果重新回答")
```

### 6.5 `common/utils.py` 完整代码（可直接整体替换）

```python
from datetime import UTC, datetime
from uuid import uuid4


def get_uid(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex}"


def get_utcnow() -> datetime:
    return datetime.now(UTC)
```

---

## 7. 本模块明确不改的项（以及原因）

| 文件/内容 | 为什么本模块不动 |
|---|---|
| `ai-service/atguigu/agent/harness/tools/*` | A3 已完成；工具参数类型固定为 `int`，本模块只做比较兼容 |
| `../../ai-service/atguigu/agent/harness/rule/action.py`、`agent/llm/output.py` | A5 已完成 |
| `../../ai-service/atguigu/agent/llm/prompt.py` | 提示词属于 A7 |
| `../../ai-service/atguigu/agent/harness/rule/skill.py` | A4 已完成 |
| `ai-service/atguigu/infrastructure/*` | A1/A2 已完成 |

---

## 8. 修改顺序（本模块内部）

1. 确认 A2–A5 已完成。
2. 改 `validator/action.py`（校验规则依赖 A5 的 `requires_order`）。
3. 改 `validator/validator.py`（澄清选项依赖 A2 的 `data.list`）。
4. 改 `validator/answer.py`（订单号/状态依赖 A3 的字段）。
5. 改 `validator/jev.py`。
6. 最后删 `common/utils.py` 的 `normalized_resource_id`，并做全局 grep 确认无引用。
7. 跑第 9 节的验证。

---

## 9. 验证

### 9.1 模块可导入、旧函数已删除

```powershell
uv run python -c "import atguigu.agent.harness.validator.validator; from atguigu.common import utils; print(hasattr(utils, 'normalized_resource_id'))"
```

期望输出 `False`；如果 import 报 `ImportError`，说明还有文件引用旧函数。

### 9.2 页面动作校验：列表动作不需要订单

```powershell
uv run python -c "from atguigu.agent.harness.validator.action import validate_action; from atguigu.agent.llm.output import PageAction; print(validate_action(PageAction(action_code='browse_orders'), []))"
```

期望输出一个 dict，`href` 为 `/me/orders`。

### 9.3 页面动作校验：取消必须是待支付且经过 get_order

```powershell
uv run python -c "from atguigu.app.models.models import AgentToolCall; from atguigu.agent.harness.validator.action import validate_action; from atguigu.agent.llm.output import PageAction; call = AgentToolCall(trace_id='t', tool_call_id='c1', tool_name='get_order', arguments={'order_id': 301}, result={'success': True, 'code': 'OK', 'message': 'OK', 'data': {'statusCode': 'pending_payment'}}, success=True, latency_ms=1); print(validate_action(PageAction(action_code='cancel_order', resource_id='301'), [call]))"


uv run python -c "from atguigu.app.models.models import AgentToolCall; from atguigu.agent.harness.validator.action import validate_action; from atguigu.agent.llm.output import PageAction; call = AgentToolCall(trace_id='t', tool_call_id='c1', tool_name='get_order', arguments={'order_id': 301}, result={'success': True, 'code': 'OK', 'message': 'OK', 'data': {'statusCode': 'paid'}}, success=True, latency_ms=1); print(validate_action(PageAction(action_code='cancel_order', resource_id='301'), [call]))"
```

期望输出 `href` 为 `/me/orders/301/cancel`。

把 `statusCode` 改成 `paid` 再跑一次，应抛 `ValidatedAgentOutputError`（只有待支付可取消）。

### 9.4 澄清选项字段正确

```powershell
uv run python -c "from atguigu.app.models.models import AgentToolCall; from atguigu.agent.harness.validator.validator import _build_clarify_choices; call = AgentToolCall(trace_id='t', tool_call_id='c1', tool_name='list_orders', arguments={}, result={'success': True, 'code': 'OK', 'message': 'OK', 'data': [{'orderId': 301, 'orderNo': 'ORD0000000001', 'orderTypeCode': 'flight_cabin', 'statusCode': 'paid', 'payableAmount': 880.0}]}, success=True, latency_ms=1); print(_build_clarify_choices([call]))"
```

期望输出的 `label` 包含 `ORD0000000001 · 机票`，`description` 包含 `¥880.0 · 已支付`。

### 9.5 事实校验：错误订单号会被拦截

```powershell
uv run python -c "from atguigu.app.models.models import AgentToolCall; from atguigu.agent.harness.validator.answer import validate_answer; call = AgentToolCall(trace_id='t', tool_call_id='c1', tool_name='list_orders', arguments={}, result={'success': True, 'code': 'OK', 'message': 'OK', 'data': [{'orderNo': 'ORD0000000001', 'statusCode': 'paid', 'payableAmount': 880.0}]}, success=True, latency_ms=1); validate_answer('订单 ORD9999999999 已支付', [call])"
```

期望抛 `ValidatedAgentOutputError`（订单号不在证据里）。

---

## 10. 完成标志

- [x] `action.py` 支持 `requires_order`，`browse_orders` 不查 `get_order`
- [x] `cancel_order` 仅 `pending_payment`；`open_order_detail` 不限状态
- [x] `_validate_get_order` 用 `str(arguments["order_id"])` 比较
- [x] `validator.py` 澄清选项使用 `orderId/orderNo/orderTypeCode/statusCode/payableAmount`
- [x] `answer.py` 订单号正则匹配 `ORD...` / `RFDQ...`，状态表为旅游枚举
- [x] `jev.py` 文案无"电商/地址"
- [x] `common/utils.py` 不再有 `normalized_resource_id`
- [x] 全局 grep `normalized_resource_id` 为空
- [x] 第 9 节验证通过

---

## 11. 回滚方式

1. 从 `D:\sgg\sz260716\ai-service` 恢复 5 个文件；
2. 重启 ai-service。

注意：回滚后 `browse_orders` 等旅游动作与新工具不匹配，只适合临时排查。

---

## 12. 常见错误对照

| 现象 | 原因 | 处理 |
|---|---|---|
| `AttributeError: 'NoneType' object has no attribute 'strip'` | `browse_orders` 没有跳过 `normalized_resource_id` | 用 6.1 完整代码覆盖 |
| 明明调用过 `get_order` 却报"未经确认" | `arguments["order_id"]` 是 int，和字符串比较不相等 | 用 `str(...)` 比较 |
| 取消动作对已支付订单也放行 | 状态字段读的是 `status`（不存在） | 改读 `statusCode` |
| `KeyError: 'id'` / `'items'` | 澄清选项还在读电商字段 | 用 6.2 的旅游字段 |
| 正确的订单号被判定缺少依据 | 正则没匹配 `ORD...` / 大小写比较问题 | 确认正则为 `(?:ORD|RFDQ)\d{10}`，比较用 `.upper()` |
| 状态校验误报 | `STATUS_CODE_MAP` 仍是电商状态 | 用 6.3 的表 |
| Jev 仍把旅游问题判为 none | `"none"` 描述还是"与电商无关" | 用 6.4 的文案 |
| `ImportError: normalized_resource_id` | 删了 utils 函数但还有文件引用 | 全局 grep，确保只有 utils 里定义过 |

---

## 13. 一句话总结

A6 把校验规则从电商语义切到旅游语义：列表动作不再强制订单确认、取消只认待支付、澄清卡片读旅游字段、事实校验认 `ORD...` 订单号，并清掉不再适用的电商 ID 清洗函数。
