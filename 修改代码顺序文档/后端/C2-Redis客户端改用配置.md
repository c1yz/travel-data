# C2 Redis 客户端改用配置（详细版）

> 所属大块：customer-service
> 前置模块：C1（已完成 `settings.redis_url` 与 `.env` 的 `REDIS_URL`）
> 后续模块：C3（JWT 签发支持 role）
> 本模块边界：只改 `../../customer-service/atguigu/infrastructure/redis_client.py`；`settings.py`（C1 已改）、`routers/realtime.py`、`worker/realtime.py`、`db.py` 本模块都不动。

---

## 0. 先看全貌：本模块只改 1 个文件

| 文件（相对 `travel-data\`） | 改什么 | 是否改变运行行为 |
|---|---|---|
| `../../customer-service/atguigu/infrastructure/redis_client.py` | Redis 地址由硬编码改为从 `settings.redis_url` 读取 | 否（地址值不变，只是来源变了） |

改完后对外仍然导出同名的 `redis_client` 单例，两个使用方（`app/routers/realtime.py:7`、`app/worker/realtime.py:14`）不需要任何改动。

---

## 1. 改动：`redis_client.py` 从配置读取地址

### 1.1 位置

文件：`../../customer-service/atguigu/infrastructure/redis_client.py`

当前全文（5 行有效代码）：

```python
from redis.asyncio.client import Redis

# # 定义Redis客户端
redis_client = Redis.from_url(url="redis://192.168.100.100:6379/0", decode_responses=True)
```

### 1.2 原项目的这处代码是什么样

- Redis 连接串 `redis://192.168.100.100:6379/0` 直接写在 `Redis.from_url(...)` 的参数里。
- 该模块被两处 import，拿到的是同一个模块级客户端实例：
  - `customer-service/atguigu/app/routers/realtime.py:7`（WebSocket 订阅）
  - `customer-service/atguigu/app/worker/realtime.py:14`（后台发布实时事件）

### 1.3 为什么原代码不适配现在的项目

1. **环境相关值写死在代码里，和 C1 的配置改造脱节。**
   C1 已经在 `Settings` 里新增了 `redis_url`、在 `.env` 里加了 `REDIS_URL`，如果这里继续写死，C1 的配置就是"死配置"——配了但没人读，改 `.env` 不会生效，维护者会被误导。

2. **与项目其它基础设施的写法不一致。**
   同目录的 `../../customer-service/atguigu/infrastructure/db.py` 是标准做法：

   ```python
   engine = create_async_engine(url=get_settings().database_url, echo=False)
   ```

   数据库走配置，Redis 却写死；同一个 `infrastructure` 包里两套风格，后续排查会漏掉 Redis。

3. **换环境必须改代码。**
   当前 Redis 是 VM 上的 `192.168.100.100:6379`；如果以后把 Redis 部署到别的机器、换库号（`/0` → `/1`）、或在容器里用服务名访问，C1 已经可以只改 `.env`，而这段代码会强制你改 `.py` 并重新发布。

4. **这个地址确实容易写错，项目里已经有反例。**
   `../../customer-service/atguigu/test/redis_test.py` 里还留着另一个硬编码地址 `192.168.200.158`（旧环境）。同一个项目里出现多个写死的 Redis 主机，正是"地址不集中"带来的问题。C2 只处理生产代码里的这个写死点，测试脚本不在本模块范围。

5. **可测试性差。**
   如果想把测试或本地调试指向另一个 Redis，只能改代码；走配置后，换一个 `.env` 或环境变量即可。

6. **连接是懒建立的，写错时不容易第一时间发现。**
   `Redis.from_url(...)` 在 import 时**不会真正连接**，第一次执行命令（例如 WebSocket 订阅、实时事件发布）才会连接。硬编码地址写错时，服务启动看起来正常，直到前端连 WS 才报错，定位成本高。集中到配置后，地址来源单一，更容易在启动前核对。

### 1.4 改成什么样

```python
from redis.asyncio.client import Redis

from atguigu.common.settings import get_settings

redis_client = Redis.from_url(
    url=get_settings().redis_url,
    decode_responses=True,
)
```

（示意写法，变量名、导出方式保持不变。）

### 1.5 为什么这样写

- **用 `get_settings().redis_url`**：C1 已定义该字段，pydantic-settings 会从 `.env` 的 `REDIS_URL` 读取；`get_settings` 带 `lru_cache`，整个进程只创建一个配置实例，不会每次 import 都重新解析 `.env`。
- **导入路径用绝对导入**：与项目现有风格一致（`db.py` 用的是 `from atguigu.common.settings import get_settings`），避免相对导入在不同启动方式下出错。
- **仍然用 `Redis.from_url`**：保持原来"一条 URL 包含主机、端口、库号"的写法，不拆成 host/port/db 三个参数，减少行为差异。
- **保留 `decode_responses=True`**：非常重要。现有实时链路发布的是 JSON 字符串（`worker/realtime.py` 里 `json.dumps` 后 publish），WebSocket 路由把收到的数据原样转发给前端；如果这里变成默认的 `False`，订阅方拿到的是 `bytes`，转发到 WS 文本帧时会出错或前端显示 `b'...'`。
- **仍然是模块级单例**：两个使用方都是 `from ... import redis_client`，改成函数/每次新建会改调用方，也会带来连接泄漏风险。保持单例，本模块对调用方零影响。
- **不引入连接池参数/超时配置**：当前需求只是把地址挪到配置，不要顺手做优化（例如加 `socket_timeout`、连接池大小），避免扩大改动面。

### 1.6 不改会怎样

- C1 的 `REDIS_URL` 不会被读取，配置形同虚设；
- 换 Redis 地址必须改 `.py`，容易和 `.env` 的其它配置脱节；
- 与 `db.py` 的配置风格不一致；
- 测试/联调时无法仅通过环境变量切换 Redis。

### 1.7 注意点

- `get_settings` 是函数，必须**调用**：`get_settings().redis_url`。写成 `get_settings.redis_url` 会报 `AttributeError`。
- 新增的 import 放在 `redis.asyncio.client` 之后、模块级代码之前。
- 不要改模块变量名 `redis_client`，否则两个使用方要跟着改。
- 不要删 `decode_responses=True`（原因见 1.5）。
- 不要在这里 `await redis_client.ping()` 做启动检查：模块导入阶段不能 await，且 Redis 暂时不可用时会导致服务起不来。连通性放到验证步骤里单独做。
- `.env` 改了要重启进程，`lru_cache` 会缓存旧配置（C1 文档已说明）。

---

## 2. 本模块明确不改的项（以及原因）

| 文件 | 为什么不动 |
|---|---|
| `../../customer-service/atguigu/common/settings.py` | C1 已加 `redis_url`，本模块只消费 |
| `../../customer-service/.env` | C1 已加 `REDIS_URL`，本模块不改值 |
| `../../customer-service/atguigu/app/routers/realtime.py` | 只 import `redis_client`，单例名字不变，无需改 |
| `../../customer-service/atguigu/app/worker/realtime.py` | 同上 |
| `../../customer-service/atguigu/infrastructure/db.py` | 数据库配置不在 C2 范围 |
| `../../customer-service/atguigu/test/redis_test.py` | 测试脚本里的旧地址（192.168.200.158）不在本模块处理，避免扩大范围 |

---

## 3. 修改顺序（本模块内部）

1. 先确认 C1 已完成：`settings.py` 有 `redis_url`，`.env` 有 `REDIS_URL`。
2. 再改 `redis_client.py`（import + 地址来源）。
3. 重启 customer-service 进程，做下面的验证。

原因：如果 C2 先改、C1 没改，`get_settings()` 没有 `redis_url` 字段，会在 import 时直接 `AttributeError`，服务起不来。

---

## 4. 验证

### 4.1 静态检查：确认客户端实际用的地址

在 `customer-service` 目录执行：

```bash
uv run python -c "from atguigu.infrastructure.redis_client import redis_client; kw = redis_client.connection_pool.connection_kwargs; print(kw.get('host'), kw.get('port'), kw.get('db'), kw.get('decode_responses'))"
```

期望输出：

```
192.168.100.100 6379 0 True
```

- 如果主机/端口不对：说明 `.env` 的 `REDIS_URL` 没被读到（回看 C1 验证）。
- 如果最后一项是 `False`：说明 `decode_responses` 被误删/改掉了。
- 注意：这一步只检查客户端参数，**不会真正连 Redis**。

### 4.2 实际连通性（可选，需要 VM 与 Redis 在运行）

```bash
uv run python -c "import asyncio; from atguigu.infrastructure.redis_client import redis_client; print(asyncio.run(redis_client.ping()))"
```

期望输出：

```
True
```

如果报 `ConnectionError` / 超时：

1. 确认虚拟机处于运行状态；
2. 确认容器 `ecommerce-cs-redis`（端口 6379）在运行；
3. 从 Windows 测试端口：`Test-NetConnection 192.168.100.100 -Port 6379`。

### 4.3 端到端（可选）

启动 customer-service，打开前端或 WebSocket 客户端连接 `/api/v1/realtime`，发一条消息，确认：

- WS 能收到 `{"event_type":"connected"}` 握手；
- 聊天产生的实时事件能正常推送（说明订阅和发布都连到同一个 Redis 库）。

---

## 5. 完成标志

- [x] `redis_client.py` 不再出现写死的 `redis://192.168.100.100:6379/0`
- [x] 地址来自 `get_settings().redis_url`
- [x] 变量名仍是 `redis_client`，`decode_responses=True` 保留
- [x] 静态检查输出 `192.168.100.100 6379 0 True`
- [x] 实际 `ping()` 返回 `True`（VM 开启时）
- [x] `realtime.py`、`worker/realtime.py`、`db.py` 未被改动

---

## 6. 回滚方式

1. 把 `redis_client.py` 恢复为原来的 `Redis.from_url(url="redis://192.168.100.100:6379/0", decode_responses=True)`；
2. 删除新增的 `get_settings` import；
3. 重启服务。

回滚不影响 C1 的配置文件（字段多出来也不会报错）。

---

## 7. 常见错误对照

| 现象 | 原因 | 处理 |
|---|---|---|
| 启动报 `AttributeError: 'function' object has no attribute 'redis_url'` | 写成 `get_settings.redis_url`，没加括号调用 | 改成 `get_settings().redis_url` |
| 启动报 `NameError: get_settings is not defined` | 忘记新增 import | 加 `from atguigu.common.settings import get_settings` |
| 启动报 `AttributeError: 'Settings' object has no attribute 'redis_url'` | C1 没做完，`settings.py` 缺字段 | 先完成 C1 |
| 静态检查主机是别的地址 | `.env` 的 `REDIS_URL` 缺失或键名错，用了默认值 | 回看 C1 的 `.env` 检查 |
| WS 能连但前端显示异常/报编码错误 | `decode_responses` 被改成了 `False` 或删掉，消息变成 bytes | 恢复 `decode_responses=True` |
| import 正常但一发消息就 `ConnectionError` | Redis 客户端是懒连接，import 成功不代表能连上 | 检查 VM、容器和 6379 端口 |
| 其它模块报 `ImportError: cannot import name 'redis_client'` | 改掉了模块变量名或导出方式 | 恢复变量名 `redis_client` |
| 每次请求都新建 Redis 客户端导致连接数暴涨 | 把单例改成了函数内新建 | 保持模块级单例 |

---

## 8. 一句话总结

C2 不是改 Redis 的地址，而是把地址从"写死在代码里"改为"从 C1 的配置里读"，行为保持不变；目的单一——让 Redis 和数据库一样，换环境只改 `.env`，并且让 C1 新增的 `REDIS_URL` 真正生效。
