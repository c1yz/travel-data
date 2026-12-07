# C4-新增 dev-token 接口（详细版）

> 所属大块：customer-service
> 前置模块：C1（配置基线）、C2（Redis 客户端）、C3（JWT 签发支持角色）
> 后续模块：C5（包名改旅游语义）
> 本模块边界：新增 `../../customer-service/atguigu/app/routers/auth.py`，并在 `customer-service/atguigu/app/app.py` 注册；`services/auth.py`（C3 已改）、`schemas.py`、`dependecies.py`、`settings.py`、`.env` 本模块都不动。

---

## 0. 先看全貌：本模块改 2 处

| 编号 | 文件（相对 `travel-data\`） | 改什么 | 是否改变运行行为 |
|---|---|---|---|
| 1 | `../../customer-service/atguigu/app/routers/auth.py` | 新建：`POST /api/v1/auth/dev-token`，按 `user_id` + `role` 签发 JWT | 是（新增一个开发接口） |
| 2 | `../../customer-service/atguigu/app/app.py` | 导入并注册新路由 | 是（新接口才可访问） |

本模块不校验用户是否存在于旅游库（customer-service 没有连接 travel MySQL），用户不存在的校验由 travel-service 在使用 token 时完成。

---

## 1. 改动一：新建 `routers/auth.py`

### 1.1 位置

新文件：`../../customer-service/atguigu/app/routers/auth.py`

当前 `../../customer-service/atguigu/app/routers` 目录下只有三个路由文件（没有 `__init__.py`，Python 按命名空间包处理）：

```
customer-service/atguigu/app/routers/
├─ admin.py      # 前缀 /api/v1，工单与指标
├─ chat.py       # 前缀 /api/v1/chat，聊天与历史
└─ realtime.py   # WebSocket /api/v1/realtime
```

### 1.2 原项目的这处代码是什么样

**没有签发 token 的 HTTP 接口。** 现状是：

- `customer-service/atguigu/app/services/auth.py:39-50`（C3 完成后）只有 `encode_access_token(user_id, role="user")`，它是**内部函数**，只被 `worker/ai.py:81` 在服务内部调用，用于向 ai-service 发起 Agent 请求。
- 所有对外路由（`chat.py`、`admin.py`、`realtime.py`）都只做**校验**，不签发。
- 原来的 token 来自 VM 里的 ecommerce-service：前端调用 `POST /api/v1/auth/demo-token` 获取，再拿给 customer-service。

### 1.3 为什么原代码不适配现在的项目

1. **旅游项目没有可用的登录/token 来源。**
   travel-service 只认 `X-User-Id` 或 JWT，本身不提供登录接口；原来签发 token 的 ecommerce-service 已经不在链路上。没有这个接口，前端和联调脚本都拿不到 token，customer-service 的接口全部 401。

2. **旧 ecommerce token 不能直接复用。**
   ecommerce 的用户 ID 是 `user_001` 这类字符串，而 travel-service 的 JWT 校验要求 `user_id` 是 **数字**（`../../travel-service/app/dependencies.py` 的 `_decode_user_id`）。直接把旧 token 拿来用会被拒绝，所以必须按旅游用户 ID 重新签发。

3. **C3 只解决了"能签什么角色"，还没有"从哪里触发签发"。**
   C3 把 `encode_access_token` 扩展成支持 `user/staff/admin`，但它仍是内部函数；没有路由，外部无法使用这个能力，C3 的改动等于悬空。

4. **customer-service 的鉴权是全链路的入口。**
   所有对外接口都依赖 `Authorization` 头（`dependecies.py:27-41` 的 `required_user_role` / `required_staff_role` / `required_admin_role`）。缺一个 token 获取入口，聊天、工单、指标都无法联调。

5. **角色边界需要显式入口来区分。**
   客服工作台需要 `staff`、监控页需要 `admin`、普通用户需要 `user`。如果只靠脚本手动签，无法把不同角色分发给不同前端账号；一个统一的 dev-token 接口能把这件事固定下来。

### 1.4 改成什么样

新建 `routers/auth.py`，内容结构如下（示意）：

```python
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field

from atguigu.app.services.auth import encode_access_token

router = APIRouter(prefix="/api/v1/auth", tags=["开发用认证接口"])


class DevTokenRequest(BaseModel):
    user_id: str = Field(pattern=r"^\d+$", description="旅游用户 ID，必须是数字字符串")
    role: Literal["user", "staff", "admin"] = "user"


class DevTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: str
    role: str


@router.post("/dev-token", description="开发环境按 user_id 和 role 签发 JWT")
def issue_dev_token(payload: DevTokenRequest) -> DevTokenResponse:
    token = encode_access_token(payload.user_id, payload.role)
    return DevTokenResponse(
        access_token=token,
        user_id=payload.user_id,
        role=payload.role,
    )
```

### 1.5 为什么这样写

- **前缀用 `/api/v1/auth`**：与现有路由的 `/api/v1` 约定一致，最终路径是 `POST /api/v1/auth/dev-token`，前端和脚本容易拼。
- **`user_id` 用 `str` + 数字正则**：customer-service 和 travel-service 的 `CurrentUser.user_id` 都是 `str`，但又要求是数字；用 `Field(pattern=r"^\d+$")` 在请求进入函数前就把 `user_001` 这类值挡成 422，而不是等 travel-service 再报错。
- **`role` 用 `Literal["user","staff","admin"]`**：与 C3 的校验白名单、customer-service 的 `CurrentUser.role` 完全一致。非法角色在请求校验阶段就是 422，`encode_access_token` 里的 `ValueError` 只作为第二道防线，不会变成 500。
- **不查数据库**：customer-service 连的是自己的 Postgres（会话/工单），没有 travel MySQL，无法校验用户是否存在；签发只保证"格式正确、角色合法"。用户不存在时，travel-service 的相关接口会返回 404，属于预期行为。
- **模型定义在路由文件内，不动 `schemas.py`**：这是开发专用接口，模型也只服务这一条路由；放在本地可以让 C4 的范围保持两个文件，不污染共享契约文件。若你更希望统一风格，也可以把两个模型挪到 `schemas.py`，功能等价。
- **返回 `token_type`**：与旧 ecommerce 接口的返回习惯一致，前端拿 token 时不需要额外约定。
- **不加鉴权依赖**：这个接口本身就是"没有 token 时用来换 token"的入口，不能要求先有 token；否则形成死循环。

### 1.6 不改会怎样

- 前端/联调脚本无法获取 token，customer-service 所有需要身份的接口都是 401；
- 只能临时写脚本手动 `jwt.encode`，无法把 `staff` / `admin` 分发给对应前端；
- C3 的角色能力没有出口，等于没完成整条链路。

### 1.7 注意点

- **仅限开发环境**：这个接口无鉴权，任何人都能给任意数字 user_id 签 token。课程/演示可以接受，但不要带到生产；如需加固，可加一个环境开关或内部令牌校验（本模块未要求）。
- **不要记录 token 到日志**：响应体里包含完整 JWT，日志打印会泄露。
- **角色大小写敏感**：只接受小写 `user/staff/admin`。
- **`staff` token 只能用于 customer-service**：ai-service 的 `CurrentUser.role` 只接受 `user/admin`，拿 staff token 调 ai-service 管理接口会校验失败。
- **与 `services/auth.py` 的命名区分**：`routers/auth.py` 是 HTTP 路由，`services/auth.py` 是签发/校验实现；import 时用完整路径，不要混用模块名。

---

## 2. 改动二：在 `app.py` 注册路由

### 2.1 位置

文件：`../../customer-service/atguigu/app/app.py`

当前第 5 行：

```python
from atguigu.app.routers import chat, admin, realtime
```

当前第 30–32 行：

```python
app.include_router(chat.router)
app.include_router(admin.router)
app.include_router(realtime.router)
```

### 2.2 原代码为什么不适配

FastAPI 只有 `include_router` 过的路由才会挂到应用上。新建 `routers/auth.py` 后如果不注册，访问 `/api/v1/auth/dev-token` 会返回 404——文件存在但应用根本不知道它的存在。

### 2.3 改成什么样

导入行加上 `auth`：

```python
from atguigu.app.routers import chat, admin, realtime, auth
```

在现有 include 之后追加：

```python
app.include_router(auth.router)
```

### 2.4 为什么这样写

- 与现有三个路由的注册方式完全一致，不引入新的组织方式。
- `routers/` 目录没有 `__init__.py`，但当前 `from atguigu.app.routers import chat, admin, realtime` 能正常工作（命名空间包），新增 `auth.py` 后用同样方式导入即可，**不需要**额外创建 `__init__.py`。
- 注册顺序不影响结果，放在最后便于阅读。

### 2.5 不改会怎样

新接口不可访问，`POST /api/v1/auth/dev-token` 返回 404；服务其余部分不受影响。

### 2.6 注意点

- 只加 import 和 include，不改 `lifespan`、CORS、其它路由。
- 如果 import 报 `cannot import name 'auth'`，先确认文件路径是 `../../customer-service/atguigu/app/routers/auth.py`（不是 `services/auth.py`）。

---

## 3. 本模块明确不改的项（以及原因）

| 文件/配置 | 为什么本模块不动 |
|---|---|
| `../../customer-service/atguigu/app/services/auth.py` | C3 已完成签发函数；C4 只调用 |
| `../../customer-service/atguigu/app/schemas.py` | 开发接口的模型放在 `routers/auth.py` 内，避免改共享契约 |
| `../../customer-service/atguigu/app/dependecies.py` | 现有 `UserRoleDep/StaffRoleDep/AdminRoleDep` 不变 |
| `../../customer-service/atguigu/app/routers/chat.py`、`admin.py`、`realtime.py` | 业务路由不动 |
| `../../customer-service/atguigu/common/settings.py`、`.env` | C1 已完成；本模块不需要新配置 |
| 前端 | 本轮不改；前端后续把登录请求指向这个接口即可 |

---

## 4. 修改顺序（本模块内部）

1. 先确认 C3 已完成并验证通过（`encode_access_token` 只有一个定义，且支持 role）。
2. 新建 `routers/auth.py`。
3. 在 `app.py` 导入并注册。
4. 重启 customer-service。
5. 按第 5 节验证。

原因：如果 C3 还有重复定义或没加默认参数，C4 调 `encode_access_token(user_id, role)` 会直接失败；先验证 C3 可以避免把两个问题混在一起。

---

## 5. 验证

> 前提：VM 已启动，customer-service 依赖的 Postgres 和 Redis 可连（应用启动时会拉起 AIWorker / RealtimeWorker，连不上会导致启动失败）。

### 5.1 启动服务

在 `customer-service` 目录：

```powershell
uv run -m atguigu.main
```

默认监听 `0.0.0.0:8000`（`.env` 的 `API_PORT`）。

### 5.2 获取 user token

PowerShell：

```powershell
$body = @{ user_id = "1"; role = "user" } | ConvertTo-Json
$resp = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/auth/dev-token -ContentType "application/json" -Body $body
$resp
$token = $resp.access_token
```

期望：返回 `access_token`、`token_type=bearer`、`user_id=1`、`role=user`。

### 5.3 用 token 访问需要身份的接口

```powershell
Invoke-RestMethod -Uri http://127.0.0.1:8000/api/v1/chat/history -Headers @{ Authorization = "Bearer $token" }
```

期望：返回当前用户的历史会话结构，而不是 401。

### 5.4 解码 token 核对载荷（不打印密钥）

```powershell
uv run python -c "import jwt, sys; from atguigu.common.settings import get_settings; s = get_settings(); print(jwt.decode(sys.argv[1], s.jwt_secret, algorithms=[s.jwt_algorithm]))" $token
```

期望：

```
{'user_id': '1', 'role': 'user'}
```

### 5.5 staff / admin 角色

```powershell
$staff = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/auth/dev-token -ContentType "application/json" -Body (@{ user_id = "1"; role = "staff" } | ConvertTo-Json)
Invoke-RestMethod -Uri http://127.0.0.1:8000/api/v1/handoffs -Headers @{ Authorization = "Bearer $($staff.access_token)" }
```

期望：`staff` token 能访问工单列表（200）；用 `user` token 访问同一接口应为 403。

### 5.6 非法输入

```powershell
# user_id 不是数字 → 422
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/auth/dev-token -ContentType "application/json" -Body (@{ user_id = "user_001"; role = "user" } | ConvertTo-Json)

# role 不在白名单 → 422
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/auth/dev-token -ContentType "application/json" -Body (@{ user_id = "1"; role = "root" } | ConvertTo-Json)
```

PowerShell 遇到 4xx 会抛异常，这是预期的；也可以加 `-SkipHttpErrorCheck`（PowerShell 7+）查看 422 响应体。

---

## 6. 完成标志

- [x] 新增 `../../customer-service/atguigu/app/routers/auth.py`
- [x] `POST /api/v1/auth/dev-token` 能返回 `access_token/token_type/user_id/role`
- [x] `app.py` 已 import 并 `include_router(auth.router)`
- [x] user / staff / admin 三种 token 都能签出
- [x] `user_001` 和 `root` 返回 422
- [x] token 能访问 customer-service 对应角色接口
- [x] `services/auth.py`、`schemas.py`、`dependecies.py`、`settings.py`、`.env` 未被改动

---

## 7. 回滚方式

1. 删除 `app.py` 里的 `include_router(auth.router)` 和 import 中的 `auth`；
2. 删除 `../../customer-service/atguigu/app/routers/auth.py`；
3. 重启服务。

回滚后 C1–C3 不受影响，只是又回到"没有 token 获取入口"的状态。

---

## 8. 常见错误对照

| 现象 | 原因 | 处理 |
|---|---|---|
| `POST /api/v1/auth/dev-token` 返回 404 | 路由文件建了但没 `include_router` | 在 `app.py` 注册 |
| `ImportError: cannot import name 'auth'` | 文件路径不对，或建到了 `services/` 下 | 确认是 `atguigu/app/routers/auth.py` |
| 合法输入返回 422 | `user_id` 传了整数，或 `role` 用了大写 | `user_id` 传字符串 `"1"`；角色用小写 |
| 非法 role 返回 500 而不是 422 | 没有用 `Literal`，直接调用 C3 函数触发 ValueError | 请求模型用 `Literal` 校验 |
| 拿到 token 后访问接口仍 401 | token 被截断、服务未重启、或三处 JWT 密钥/算法不一致 | 重新获取完整 token；重启；核对 `.env` |
| 用 staff token 调 ai-service 报错 | ai-service 只接受 `user/admin` | staff 仅用于 customer-service 工单；ai-service 用 admin |
| customer-service 启动失败 | VM 未启动，Postgres/Redis 连不上，worker 启动报错 | 先启动 VM 和依赖服务 |
| 任意数字 user_id 都能签出，但 travel 接口 404 | customer-service 不校验旅游用户是否存在，属预期 | 联调时使用真实存在的 travel 用户 ID |

---

## 9. 一句话总结

C4 是把 C3 的"内部签发能力"暴露成一个开发用 HTTP 入口：按数字 `user_id` 和合法 `role` 换 JWT，让前端和联调脚本能拿到 token，从而打通 customer-service → ai-service → travel-service 的整条鉴权链路。
