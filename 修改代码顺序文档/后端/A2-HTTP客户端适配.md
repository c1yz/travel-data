# A2-HTTP 客户端适配信封与列表（详细版）

> 所属大块：ai-service
> 前置模块：A1（配置字段改名，`settings.travel_base_url` 已就绪）
> 后续模块：A3（工具定义与注册表）
> 本模块边界：只改 `../../ai-service/atguigu/infrastructure/client.py`；`tools/executor.py`、`tools/definitions.py`、校验器、提示词本模块都不动。

---

## 0. 先看全貌：本模块改 1 个文件、2 处行为

| 编号 | 文件（相对 `travel-data\`） | 改什么 | 是否改变运行行为 |
|---|---|---|---|
| 1 | `../../ai-service/atguigu/infrastructure/client.py` | `get_json` 增加 `unwrap_list` 参数：列表接口把 `data` 取成 `data.list` | 是（列表工具拿到的 `data` 从对象变成数组） |
| 2 | `../../ai-service/atguigu/infrastructure/client.py` | HTTP 4xx/5xx 时解析响应体，把后端 `message` 带进异常 | 是（失败原因从状态码变成可读文案） |

**不需要做的事**：不要给响应再包一层信封。travel-service 已经原生返回 `{success, code, message, data}`，与 `tools/executor.py:14-21` 的 `ToolResult` 字段完全一致，直接返回即可。

---

## 1. 改动一：`get_json` 支持列表数据提取

### 1.1 位置

文件：`../../ai-service/atguigu/infrastructure/client.py`

当前第 14–18 行：

```python
    async def get_json(
        self,
        resource_path: str,
        query_params: dict[str, Any] | None = None
    ) -> dict[str, Any]:
```

当前第 42–43 行：

```python
            # 3.2 返回接口数据
            return response.json()
```

### 1.2 原项目的这处代码是什么样

客户端只做三件事：拼 URL、带 Bearer 头、返回 `response.json()`。它假定后端返回的 `data` 就是"工具想要的结构"。

在电商服务里，列表接口的 `data` 直接是数组（`data: [ {...}, {...} ]`），所以客户端原样返回没问题。

### 1.3 为什么原代码不适配现在的项目

1. **travel-service 的列表数据多了一层 `list`。**
   所有列表类接口都是：

   ```json
   {"success": true, "code": "OK", "message": "OK",
    "data": {"list": [ ... ], "pageNo": 1, "pageSize": 20, "total": 2}}
   ```

   而 `ToolResult.data` 会被后续校验器直接当列表用：`validator/validator.py:114-117` 的 `_build_clarify_choices` 会对 `result["data"]` 做切片 `[:5]` 并读取订单字段。如果 `data` 是 `{list,...}`，会变成 `dict[:5]`，直接 `TypeError`。

2. **不是所有接口都要拆 `list`。**
   详情类接口（`/orders/{id}`、`/hotels/{id}`、`/flights/{id}` 等）的 `data` 本来就是对象；如果客户端无条件拆 `list`，详情数据会变成空数组。因此需要一个**按调用选择**的开关，而不是全局改写。

3. **A3 的工具会同时用到两种形态。**
   搜索/订单列表/地区/房型/票种/支付记录/退款记录都用 `data.list`；详情/价格详情用对象。客户端提供参数，A3 在每个工具里按需要传，职责清晰。

4. **不要在校验器里做这件事。**
   把 `data.list` 的处理散落到每个校验器，会让"数据形状"依赖具体校验逻辑；放在客户端边界统一处理，只改一处。

### 1.4 改成什么样

在签名里增加 `unwrap_list: bool = False`，并在返回前按需提取：

```python
    async def get_json(
        self,
        resource_path: str,
        query_params: dict[str, Any] | None = None,
        unwrap_list: bool = False,
    ) -> dict[str, Any]:
        ...
        body = response.json()
        if unwrap_list:
            data = body.get("data")
            if isinstance(data, dict):
                body["data"] = data.get("list") or []
        return body
```

### 1.5 为什么这样写

- **默认 `False`**：不改变详情接口和现有调用方的行为；A3 只给列表工具传 `True`，改动可控。
- **保留信封的其它字段**：只替换 `body["data"]`，`success/code/message` 不动，`ToolResult.model_validate` 继续正常工作。
- **`isinstance(data, dict)` 保护**：万一后端某个接口的 `data` 已经是数组（或为 `null`），不会被错误处理成 `[]` 或报错；`data.get("list") or []` 让空列表也能正常返回。
- **不在客户端拼 message**：成功消息仍用后端给的 `"OK"`，避免客户端编造业务文案。

### 1.6 不改会怎样

- 列表工具交给校验器的 `data` 是 `{list,...}`，订单澄清选项构建时报 `TypeError`；
- 模型看到的是分页包装而不是直接的商品/订单数组，输出里容易出现"`{'list': [...]}`"这种结构，回答质量下降；
- 如果为了绕过而在校验器里逐个判断，会把数据形状问题扩散到多个文件。

### 1.7 注意点

- 只作用于列表接口；详情接口保持 `unwrap_list=False`（默认）。
- 已经拆过的数据不要重复拆：如果 `data` 不是 dict，保持原样。
- A2 **不修改工具定义**；现有 6 个旧工具仍调用电商路径，改造它们属于 A3。A2 完成后，用"直接调用客户端"的方式验证，不要用 Agent 端到端验证。
- 不要改请求头、URL 拼接方式、超时配置。

---

## 2. 改动二：HTTP 错误时保留后端文案

### 2.1 位置

文件：`../../ai-service/atguigu/infrastructure/client.py`

当前第 40 行：

```python
            response.raise_for_status() # 若请求失，败则抛出异常
```

### 2.2 原代码为什么不适配

1. **电商服务的业务失败通常返回 HTTP 200 + `success=false`**，`raise_for_status()` 不会触发，`ToolExecutor` 能从信封里拿到 `message`。
2. **travel-service 的业务失败用 HTTP 4xx**（400/401/403/404/409/422），`raise_for_status()` 会抛 `httpx.HTTPStatusError`，而这个异常默认只带状态码和 URL，**响应体里的 `message` 丢失**。
3. `tools/executor.py:43-47` 会把异常转成：

   ```
   工具调用失败，暂时无法获取到可信的业务事实数据，异常原因Client error '404 Not Found' for url ...
   ```

   模型只能看到 404，看不到"订单不存在"，无法向用户解释原因，也容易误判为服务故障。

### 2.3 改成什么样

捕获 `HTTPStatusError`，优先取响应体里的 `message`（travel 信封），其次取 `detail`（FastAPI 校验错误），最后退回原始文本：

```python
            try:
                response.raise_for_status()
            except httpx.HTTPStatusError as exc:
                detail = exc.response.text
                try:
                    body = exc.response.json()
                    detail = body.get("message") or body.get("detail") or detail
                except ValueError:
                    pass
                raise RuntimeError(
                    f"travel-service 返回 {exc.response.status_code}: {detail}"
                ) from exc
```

### 2.4 为什么这样写

- **`message` 优先**：travel 的业务错误信封是 `{success:false, code:"NOT_FOUND", message:"订单不存在", data:null}`，`message` 是给人和模型看的文案。
- **回退 `detail`**：请求参数校验失败（422）的响应体是 `{"detail": [...]}`，没有 `message`，不能只认一种。
- **再回退原文**：非 JSON 错误（代理、网关）也能保留信息。
- **用 `RuntimeError` 包装并 `from exc`**：`ToolExecutor` 捕获所有 `Exception`，`str(exc)` 会进入失败 `message`；保留异常链便于本地排查。不需要新建异常类，除非后续要按错误类型分支。
- **不在这里抛 `ToolResult`**：工具执行器负责统一失败结构，客户端只负责把"为什么失败"说清楚。

### 2.5 不改会怎样

- 失败原因只剩状态码，模型答不出"是订单不存在还是服务挂了"；
- `agent_tool_calls` 表里记录的失败信息缺少业务语义，后续排查困难。

### 2.6 注意点

- 捕获要放在请求之后、`response.json()` 之前；成功路径不受影响。
- `exc.response.json()` 可能抛 `ValueError`，必须兜住，否则异常处理本身会再报错。
- 401/403 也会走这里：travel 返回的 message 是"缺少请求头 X-User-Id 或 Authorization"等，便于确认 token 问题。
- 不要把完整 token 写进异常信息。

---

## 3. 本模块明确不改的项（以及原因）

| 文件/内容 | 为什么本模块不动 |
|---|---|
| `../../ai-service/atguigu/agent/harness/tools/executor.py` | `ToolResult` 与失败兜底逻辑已适配信封，无需改 |
| `../../ai-service/atguigu/agent/harness/tools/definitions.py` | 工具替换属于 A3；A3 调用时传 `unwrap_list` |
| `../../ai-service/atguigu/agent/harness/tools/catelog.py` | 属于 A3 |
| `ai-service/atguigu/agent/harness/validator/*` | 数据形状在 A2 已统一，校验规则修改属于 A6 |
| `../../ai-service/atguigu/common/settings.py` | A1 已完成 |
| 类名 `EcommerceClient` | 改名不在本模块范围；如后续要改，需同步所有工具定义 |
| 请求头 / Bearer 逻辑 | travel-service 已支持 JWT，保持现状 |

---

## 4. 修改顺序（本模块内部）

1. 确认 A1 已完成（`travel_base_url` 可用，`.env` 指向 8010）。
2. 改 `get_json` 签名与返回逻辑（改动一）。
3. 改 `raise_for_status` 的错误处理（改动二）。
4. 用第 5 节的直接调用方式验证，不依赖工具/Agent。
5. 完成后进入 A3，在工具里按需传 `unwrap_list=True`。

---

## 5. 验证

> 以下命令在 `ai-service` 目录执行，需要 travel-service 已启动在 8010，并且有一个有效的 JWT。

### 5.1 准备一个 token

方式一：customer-service 的 dev-token（C4 已完成时）：

```powershell
$body = @{ user_id = "1"; role = "user" } | ConvertTo-Json
$token = (Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/auth/dev-token -ContentType "application/json" -Body $body).access_token
```

方式二：在 `customer-service` 目录本地签一个（不经 HTTP）：

```powershell
uv run python -c "import jwt; from atguigu.common.settings import get_settings; s=get_settings(); print(jwt.encode({'user_id':'1','role':'user'}, s.jwt_secret, algorithm=s.jwt_algorithm))"
```

把输出的 token 替换到下面的命令里。

### 5.2 列表接口：`unwrap_list=True` 后 `data` 是数组

```powershell
uv run python -c "import asyncio; from atguigu.infrastructure.client import EcommerceClient; c=EcommerceClient('<你的token>'); r=asyncio.run(c.get_json('/areas', {'keyword':'上海','pageSize':1}, unwrap_list=True)); print(type(r['data']).__name__, r['data'])"
```

期望：

```
list [...]
```

如果输出是 `dict {'list': ...}`，说明参数没传或逻辑没生效。

### 5.3 对照：不传 `unwrap_list` 时 `data` 是对象

```powershell
uv run python -c "import asyncio; from atguigu.infrastructure.client import EcommerceClient; c=EcommerceClient('<你的token>'); r=asyncio.run(c.get_json('/areas', {'keyword':'上海','pageSize':1})); print(r['data'].keys())"
```

期望包含 `list`、`pageNo`、`pageSize`、`total`。

### 5.4 详情接口：保持对象形态

先取一个订单 ID（用户 1）：

```powershell
uv run python -c "import asyncio; from atguigu.infrastructure.client import EcommerceClient; c=EcommerceClient('<你的token>'); r=asyncio.run(c.get_json('/orders', {'pageSize':1}, unwrap_list=True)); print(r['data'][0]['orderId'] if r['data'] else 'no order')"
```

再用拿到的订单 ID 调详情（不要传 `unwrap_list`）：

```powershell
uv run python -c "import asyncio; from atguigu.infrastructure.client import EcommerceClient; c=EcommerceClient('<你的token>'); r=asyncio.run(c.get_json('/orders/<orderId>')); print(type(r['data']).__name__, r['data'].get('statusCode'))"
```

期望：`dict completed`（或其他真实状态），而不是 `list`。

### 5.5 错误信息：404 时能看到后端文案

```powershell
uv run python -c "import asyncio; from atguigu.infrastructure.client import EcommerceClient; c=EcommerceClient('<你的token>');
try:
    asyncio.run(c.get_json('/orders/999999'))
except Exception as exc:
    print(type(exc).__name__, str(exc))"
```

期望异常信息里包含：

```
travel-service 返回 404: 订单不存在
```

而不是只有 `Client error '404 Not Found' for url ...`。

---

## 6. 完成标志

- [x] `get_json` 有 `unwrap_list` 参数，默认 `False`
- [x] `unwrap_list=True` 时 `data` 是数组；默认时保持对象
- [x] HTTP 4xx/5xx 的异常信息包含 travel 返回的 `message`
- [x] 没有新增响应包装逻辑（travel 的信封原样返回）
- [x] `executor.py`、`definitions.py`、校验器未被改动
- [x] 详情接口行为与改动前一致

---

## 7. 回滚方式

1. 删除 `unwrap_list` 参数和提取逻辑，恢复 `return response.json()`；
2. 恢复原来的 `response.raise_for_status()`；
3. 重启 ai-service。

回滚不影响 A1（配置改名）和 travel-service。

---

## 8. 常见错误对照

| 现象 | 原因 | 处理 |
|---|---|---|
| 列表工具仍拿到 `{list,...}` | A3 的工具没传 `unwrap_list=True` | 在列表工具调用处补参数 |
| 详情接口的 `data` 变成 `[]` | 给详情接口误传了 `unwrap_list=True` | 详情调用保持默认 `False` |
| 校验器报 `TypeError: unhashable type` / `dict indices must be integers` | `data` 是 dict 却被当列表切片 | 确认列表工具已解包 |
| 异常里仍只有 `Client error '404 Not Found'` | 没有捕获 `HTTPStatusError`，或解析响应体失败 | 检查错误处理分支和 `response.json()` 兜底 |
| 错误处理本身抛 `JSONDecodeError` | 非 JSON 错误响应没有兜底 | `except ValueError` 回退 `response.text` |
| 401 但看不出原因 | token 缺失/失效，且异常文案没带后端 message | 检查 token；确认错误处理生效 |
| 调用 `/products` 仍 404 | A3 还没替换旧工具，仍在调电商路径 | 属预期；A3 完成后消失 |
| 重复解包后 `data` 为空 | 对已经是 list 的 data 又取 `.get("list")` | 保留 `isinstance(data, dict)` 判断 |

---

## 9. 一句话总结

A2 不负责"造信封"——travel-service 已经给了统一信封；它只做两件边界工作：**把列表接口的 `data.list` 拆成数组交给校验器**，以及**在 HTTP 失败时把后端的业务文案带出来**，让工具层看到的成败原因都是可读的。
