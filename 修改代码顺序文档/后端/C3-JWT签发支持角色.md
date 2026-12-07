# C3-JWT 签发支持角色（详细版）

> 所属大块：customer-service
> 前置模块：C1（配置基线）、C2（Redis 客户端改用配置）
> 后续模块：C4（新增 dev-token 接口）
> 本模块边界：只改 `../../customer-service/atguigu/app/services/auth.py`；`worker/ai.py`、`schemas.py`、`app.py`、路由文件本模块都不动（dev-token 路由属于 C4）。

---

## 0. 先看全貌：本模块只改 1 处

| 编号 | 文件（相对 `travel-data\`） | 改什么 | 是否改变运行行为 |
|---|---|---|---|
| 1 | `../../customer-service/atguigu/app/services/auth.py` | `encode_access_token` 增加 `role` 参数并校验取值，默认仍是 `user` | 否（现有唯一调用方不传 role，行为不变） |

改完后，customer-service 能分别签出 `user`、`staff`、`admin` 三种 token；现有 worker 给 ai-service 签 token 的逻辑保持原样。

---

## 1. 改动：`encode_access_token` 支持角色参数

### 1.1 位置

文件：`../../customer-service/atguigu/app/services/auth.py`

当前第 51–69 行：

- 第 51 行：`def encode_access_token(user_id: str) -> str:`
- 第 62–65 行：构造载荷，`role` 被写死为字符串 `"user"`
- 第 67 行：用 `get_settings()` 里的密钥和算法签名

### 1.2 原项目的这处代码是什么样

```python
def encode_access_token(user_id: str) -> str:
    # 1. 构建载荷
    payload = {
        "user_id": user_id,
        "role": "user"
    }

    access_token = jwt.encode(payload, key=get_settings().jwt_secret, algorithm=get_settings().jwt_algorithm)

    return access_token
```

调用方只有一处：`customer-service/atguigu/app/worker/ai.py:81`，`access_token = encode_access_token(user_id)`，用于 customer-service 调 ai-service 的 Agent 接口。

### 1.3 为什么原代码不适配现在的项目

1. **C4 要签不同角色，但函数把 `role` 写死了。**
   C4 会新增 `POST /api/v1/auth/dev-token`，入参包含 `role`。如果这个函数永远输出 `role="user"`，管理端（客服工作台 / 监控页）就拿不到 `staff` 或 `admin` 身份的 token，C4 的 `role` 入参等于无效。

2. **customer-service 本身已经按三种角色鉴权。**
   `customer-service/atguigu/app/schemas.py:15-17` 的 `CurrentUser.role` 是 `Literal["user", "staff", "admin"]`；工单接口要求 `staff`、指标接口要求 `admin`（`app/dependencies.py` 与 `app/routers/admin.py`）。没有对应角色的 token，这些接口一律 403。

3. **角色边界在两个服务之间并不相同，必须显式控制。**
   ai-service 的 `CurrentUser.role` 只接受 `user` / `admin`（`ai-service/atguigu/app/schemas.py:8`）。也就是说：
   - `staff` token 只能用于 customer-service 的工单相关接口；
   - 给 ai-service 的管理接口必须用 `admin`。
   如果签发函数允许任意字符串，很容易签出一个两边都不认的 token，直到调用时才报错。

4. **在 C4 里另写一份签名逻辑会重复且容易分叉。**
   如果不改这个函数，C4 只能在路由里再拼一次 payload、再调一次 `jwt.encode`；密钥、算法、字段名会变成两处维护，后续任何一处漏改都会造成 token 不兼容。

5. **需要保留现有调用方的兼容性。**
   `worker/ai.py:81` 只传一个参数。扩大签名时必须给 `role` 默认值，否则这个调用会直接 `TypeError`，聊天链路整体不可用。

6. **`role` 是安全相关字段，不能只靠调用方自觉。**
   JWT 一旦签发，服务端只按载荷里的 `role` 鉴权；如果签发端接受任意角色字符串，等于把"角色随便填"的口子留在了开发接口上。因此校验必须放在签发函数内部。

### 1.4 改成什么样

```python
def encode_access_token(user_id: str, role: str = "user") -> str:
    if role not in ("user", "staff", "admin"):
        raise ValueError(f"不支持的角色: {role}")

    payload = {
        "user_id": user_id,
        "role": role
    }

    access_token = jwt.encode(payload, key=get_settings().jwt_secret, algorithm=get_settings().jwt_algorithm)

    return access_token
```

（只示意这一处，其余函数体保持原样。）

### 1.5 为什么这样写

- **`role: str = "user"` 默认值**：`worker/ai.py` 的单参数调用不需要改，行为与现在完全一致；C4 需要别的角色时显式传入即可。
- **在函数内校验角色**：C3 只负责"能签哪些角色"，把约束放在签发入口，C4 的路由就不用重复判断；非法值在签发阶段立刻失败，而不是等到请求业务接口时 403。
- **载荷字段名不变**：仍是 `user_id` + `role`，customer-service 和 ai-service 现有的 `decode_access_token` / `decode_token` 不需要任何修改。
- **不改密钥和算法**：继续使用 `get_settings().jwt_secret` / `jwt_algorithm`，这样 token 在 customer-service、ai-service、travel-service 三处都能验证（三处密钥已确认一致）。
- **`user_id` 仍按字符串处理**：旅游系统的用户 ID 是数字，但两个服务的 `CurrentUser.user_id` 都是 `str`，调用方应传 `"1"` 而不是 `1`，避免 Pydantic 校验/序列化差异。

### 1.6 不改会怎样

- C4 的 `role` 入参形同虚设，只能签出 `user`，管理端无法登录；
- 或者在 C4 里复制一份签名逻辑，后续密钥/算法/字段改动需要改两处；
- 若为了"支持角色"直接删掉写死的值但不做校验，`role` 可能传入 `root`、`Admin` 等值，签发成功但所有业务接口都 403，问题被推迟到调用时才发现。

### 1.7 注意点

- **不要改 `decode_access_token`**：它只负责验证和反序列化，与签发角色无关。
- **不要改 `worker/ai.py` 的调用**：默认参数已经兼容；C3 不需要动它。
- **角色是大小写敏感的**：只接受小写 `user` / `staff` / `admin`，`Admin`、`STAFF` 都视为非法。
- **`staff` token 的使用范围**：只能用于 customer-service 的工单接口；ai-service 的 `CurrentUser` 没有 `staff`，拿它去调 ai-service 管理接口会校验失败。
- **不要顺手改 `jwt_secret` / `jwt_algorithm`**：三处必须保持一致，否则签出来的 token 在别的服务验证失败（401）。
- **本模块不新增路由**：`POST /api/v1/auth/dev-token` 属于 C4，C3 只改函数。

---

## 2. 本模块明确不改的项（以及原因）

| 文件/函数 | 为什么本模块不动 |
|---|---|
| `../../customer-service/atguigu/app/services/auth.py` 的 `decode_access_token` | 只做验证与反序列化，与签发角色无关 |
| `../../customer-service/atguigu/app/services/auth.py` 的 `authorized_user` | 按 `require_role` 鉴权，逻辑不变 |
| `../../customer-service/atguigu/app/worker/ai.py` | 单参数调用仍能工作，默认角色就是 `user` |
| `../../customer-service/atguigu/app/schemas.py` | `CurrentUser.role` 已经是 `user/staff/admin`，无需改 |
| `../../customer-service/atguigu/app/app.py`、`app/routers/*` | dev-token 路由与注册属于 C4 |
| `../../customer-service/.env`、`common/settings.py` | C1 已完成；JWT 密钥/算法本模块不改 |

---

## 3. 修改顺序（本模块内部）

1. 确认 C1、C2 已完成（不影响本模块逻辑，但保持顺序一致）。
2. 修改 `services/auth.py` 的函数签名、校验和载荷。
3. 用下面的验证命令检查三种角色和非法角色。
4. 确认 `worker/ai.py` 的单参数调用仍正常（默认 `user`）。
5. 完成后进入 C4（新增 dev-token 接口）。

---

## 4. 验证

### 4.1 静态检查：三种角色都能签出，且载荷正确

在 `customer-service` 目录执行：

```bash
uv run python -c "import jwt; from atguigu.app.services.auth import encode_access_token; from atguigu.common.settings import get_settings; s = get_settings(); [print(role, jwt.decode(encode_access_token('1', role), s.jwt_secret, algorithms=[s.jwt_algorithm])) for role in ('user', 'staff', 'admin')]"
```

期望输出（顺序固定）：

```
user {'user_id': '1', 'role': 'user'}
staff {'user_id': '1', 'role': 'staff'}
admin {'user_id': '1', 'role': 'admin'}
```

### 4.2 静态检查：非法角色必须被拒绝

```bash
uv run python -c "from atguigu.app.services.auth import encode_access_token; encode_access_token('1', 'root')"
```

期望结果：抛出 `ValueError`，提示不支持的角色，而不是签出一个 `role=root` 的 token。

### 4.3 兼容性检查：单参数调用仍签出 user

```bash
uv run python -c "import jwt; from atguigu.app.services.auth import encode_access_token; from atguigu.common.settings import get_settings; s = get_settings(); print(jwt.decode(encode_access_token('1'), s.jwt_secret, algorithms=[s.jwt_algorithm]))"
```

期望输出：

```
{'user_id': '1', 'role': 'user'}
```

### 4.4 运行检查（可选）

启动 customer-service 后，用 4.1 里签出的 token 手动请求工作台接口（带 `Authorization: Bearer <staff token>`），确认：

- `staff` token 访问 `GET /api/v1/handoffs` 返回 200；
- `user` token 访问同一接口返回 403（角色不足）。

这一步只验证角色生效；正式的 token 获取入口在 C4 完成后才可用。

---

## 5. 完成标志

- [x] `encode_access_token` 签名变为 `(user_id: str, role: str = "user")`
- [x] 函数内校验 `role ∈ {user, staff, admin}`，非法值抛 `ValueError`
- [x] 载荷仍是 `{"user_id": ..., "role": ...}`
- [x] 三种角色的验证命令输出正确
- [x] 单参数调用仍输出 `role=user`
- [x] `worker/ai.py`、`decode_access_token`、`schemas.py`、`app.py` 未被改动

---

## 6. 回滚方式

1. 把函数恢复为原来的单参数签名，载荷里的 `role` 改回写死的 `"user"`；
2. 删除角色校验；
3. 重启 customer-service。

回滚后 C4 无法支持 `staff/admin`，但现有聊天链路不受影响。

---

## 7. 常见错误对照

| 现象 | 原因 | 处理 |
|---|---|---|
| `TypeError: encode_access_token() takes 1 positional argument but 2 were given` | 只加了调用方传参，函数没加 `role` 参数 | 改函数签名 |
| `worker/ai.py` 调用报 `TypeError: missing 1 required positional argument: 'role'` | 加参数时忘了默认值 | 设为 `role: str = "user"` |
| 管理端拿到的 token 仍是 `user` 角色 | 函数改了但 C4 路由还在调单参数版本 | C4 里显式传 role |
| 传 `Admin` / `STAFF` 报错 | 角色大小写敏感 | 统一用小写 |
| `staff` token 调 ai-service 管理接口报错 | ai-service 的 `CurrentUser.role` 只接受 `user/admin` | staff 只用于 customer-service 工单；ai-service 用 admin |
| 签出的 token 在 travel-service 报 401 | 三处 `JWT_SECRET` / `JWT_ALGORITHM` 不一致 | 核对 customer-service、ai-service、travel-service 的 `.env` |
| `user_id` 传了整数导致反序列化异常 | 两个服务的 `user_id` 都是 `str` | 调用时传字符串，如 `"1"` |
| 任意角色都能签出 | 没有做角色校验 | 在函数内加白名单校验 |

---

## 8. 一句话总结

C3 不是改鉴权规则，而是把"签发 token 时写死的 user 角色"变成"受控的三选一参数"，为 C4 的 dev-token 接口提供按角色签发的能力，同时保证现有 worker 调用完全不变。
