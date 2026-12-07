# 途遇旅行 · AI 智能客服系统

**在线体验：<https://cyzai.cc/>**  
**管理后台：<https://cyzai.cc/admin/>**

把课程里的电商客服项目改造成旅游业务：用户在网页里和 AI 客服对话，查询酒店、景点门票、机票、火车票、汽车票、接送服务，以及订单和退款；AI 处理不了或用户要求时转人工，客服在管理后台接单、回复、结束服务。

## 功能

**用户端**

- 6 类旅游商品入口：酒店、景点、机票、火车票、汽车票、接送
- AI 对话：自然语言查商品、查订单、查退款、问规则
- 订单 / 退款结果以卡片展示，可直接看到金额、状态、时间
- 退款为只读查询，不在对话里直接发起退款
- 支持转人工；客服回复通过 WebSocket 实时推到页面
- 展示模式默认只读，发送消息前需要教师密码解锁

**管理端**

- 运营指标、会话工单列表
- 接单、回复、结束服务
- AI 运行轨迹（trace）与工具调用记录
- 知识库上传与切片查看
- 接单 / 回复 / 结束 / 上传知识库均校验教师令牌

**AI 能力**

- 4 个技能：商品服务、订单服务、退款服务、政策服务
- 18 个工具：地区、酒店、景点、机票、火车票、汽车票、接送、订单、退款、知识检索、技能加载
- 结构化输出 + 输出校验；校验失败会带着错误重新调用 Agent
- 输入 / 输出语义检查（Jev，阿里百炼 `decision-model`）
- 模型失败自动切换，共 4 次调用机会：Kaggle → DeepSeek → Qwen → Qwen

## 系统架构

```text
浏览器
  │ HTTPS
Caddy :443
  │
travel-web (nginx :80)
  ├─ /            → user-frontend        用户端
  ├─ /admin/      → admin-frontend       管理端
  ├─ /api/        → customer-service :8000   对话、工单、WebSocket
  ├─ /travel/     → travel-service   :8010   旅游业务数据
  └─ /ai/         → ai-service       :8002   LangChain Agent

customer-service 的 AIWorker 轮询待处理轮次 → 调 ai-service
ai-service 的工具 → 调 travel-service 查询真实业务数据
```

| 服务 | 端口 | 数据库 | 职责 |
|---|---|---|---|
| `travel-service` | 8010 | MySQL 8 | 酒店/景点/交通/订单/支付/退款/地区/会员，共 43 张业务表 |

`travel-service` 同时提供 `/api/v1` 和 `/compat/api/v1` 两套前缀，后者给 AI 工具和旧前端兼容使用。
| `customer-service` | 8000 | PostgreSQL + Redis | 对话、工单、人工转接、教师令牌、WebSocket 实时消息 |
| `ai-service` | 8002 | PostgreSQL | LangChain Agent、工具调用、知识库、AI 轨迹与校验 |
| `user-frontend` | 5173 | - | Vue 3 用户端 |
| `admin-frontend` | 5174 | - | Vue 3 管理端（构建时 base 为 `/admin/`） |

## 技术栈

| 层 | 技术 |
|---|---|
| 前端 | Vue 3、Vite、原生 CSS、marked + DOMPurify |
| 后端 | Python 3.12、FastAPI、SQLAlchemy Async、Pydantic Settings |
| AI | LangChain `create_agent`、`ModelFallbackMiddleware`、结构化输出 |
| 数据 | MySQL 8、PostgreSQL 16、Redis 7 |
| 部署 | Docker Compose、Nginx、Caddy（自动 HTTPS）、Let's Encrypt |

## 目录结构

```text
travel-data/
├─ user-frontend/          用户端 Vue
├─ admin-frontend/         管理端 Vue
├─ customer-service/       对话 / 工单 / 实时消息
├─ ai-service/             AI Agent / 工具 / 知识库 / 校验
├─ travel-service/         旅游业务 API + 数据库定义
├─ deploy/                 Docker Compose、Nginx、Caddy、部署脚本
├─ test/                   单元测试、连通性测试、E2E 场景
└─ 修改代码顺序文档/        改造过程与逐模块说明
```

## 本地运行

### 前置条件

- Python 3.12 + [uv](https://docs.astral.sh/uv/)
- Node.js 20+（Docker 构建使用 22）
- MySQL 8、PostgreSQL 16、Redis 7
- 课程虚拟机地址为 `192.168.100.100`，其中 MySQL 映射在 `3307`

各服务目录下都有自己的 `.env`，连接地址、端口、模型 Key 都在里面；`.env` 已被 `.gitignore` 忽略，不要提交。

### 启动顺序

先起业务后端，再起 AI，最后起客服（客服启动时会拉起 AIWorker）：

```bash
# 1. 旅游业务
cd travel-service
uv sync
uv run -m app.main              # http://127.0.0.1:8010

# 2. AI 服务
cd ai-service
uv sync
uv run -m atguigu.main          # http://127.0.0.1:8002

# 3. 客服服务
cd customer-service
uv sync
uv run -m atguigu.main          # http://127.0.0.1:8000
```

前端：

```bash
cd user-frontend
npm install
npm run dev                     # http://127.0.0.1:5173

cd admin-frontend
npm install
npm run dev                     # http://127.0.0.1:5174
```

### 关键配置

| 变量 | 所在服务 | 说明 |
|---|---|---|
| `DB_HOST` / `DB_PORT` / `DB_NAME` | travel-service | MySQL 连接 |
| `APP_PORT` | travel-service | 默认 8010 |
| `DATABASE_URL` | customer-service / ai-service | PostgreSQL 连接 |
| `REDIS_URL` | customer-service | Redis 连接 |
| `INTERNAL_SERVICE_TOKEN` | customer-service / ai-service | 内部调用共享令牌，两边必须一致 |
| `JWT_SECRET` | 三个后端 | 必须一致，否则 401 |
| `TRAVEL_BASE_URL` | ai-service | 指向 travel-service 的兼容接口 |
| `DEEPSEEK_*` / `LLM_FALLBACK_*` | ai-service | 备用模型配置 |
| `MODEL_PROXY_*` | ai-service | Kaggle Model Proxy 主模型凭证 |
| `TYPESAFE_*` | ai-service | 百炼决策模型（Jev） |
| `TEACHER_PASSWORD` | customer-service / ai-service | 教师模式密码 |

### 数据库

- 旅游业务库：MySQL `travel`，可用 `travel-service/sql/travel.sql` 或部署 dump 导入。
- 客服 / AI 库：PostgreSQL `customer_service`、`ai_customer_service`。
- `init_db()` / `init_database()` 会先 `drop_all` 再建表，**已有数据的库不要执行**。
- 全新库只建表、不删数据的做法见 `deploy/deploy.sh` 第 4 步。

## 模型配置

主模型是 Kaggle Model Proxy 上的 Gemini 3.6 Flash，走 OpenAI 兼容接口。单次调用失败时按顺序切换：

1. Kaggle Gemini 3.6 Flash
2. DeepSeek `deepseek-flash`
3. Qwen `qwen4-35b-a3b`
4. Qwen `qwen4-35b-a3b`（再试一次）

`DEEPSEEK_API_KEY` 未配置时会跳过第 2 步，链路退化为 Kaggle → Qwen → Qwen。  
`AGENT_MAX_ATTEMPTS` 是“输出校验失败后重新调用 Agent”的次数，和模型切换链不是一回事。

Kaggle 凭证有效期约 20 分钟，服务器上由 `kaggle-refresh` 容器定时刷新，ai-service 检测到文件变化后自动重建 Agent，不需要重启服务。

(因jev模型的使用需要翻墙，连接不稳定，本项目改用阿里巴巴的decision-model模型,部分变量名未做修改)
决策模型使用阿里百炼 `decision-model`，负责输入转人工判断与输出语义护栏；百炼不可达时可设 `JEV_ENABLED=false` 关闭。

详细配置见 [deploy/README.md](deploy/README.md)。

## 教师模式

两个前端默认是展示模式，只能浏览。点“发送”“接单”“回复”“结束服务”或上传知识库时，会弹出密码框：

1. 前端调 `POST /api/v1/auth/teacher-token` 换取教师令牌。
2. 后续请求带 `X-Teacher-Token`。
3. 后端校验失败返回 403。

密码和有效期由 `TEACHER_PASSWORD`、`TEACHER_TOKEN_EXPIRE_MINUTES` 控制，默认值见 `deploy/.env.example`。改密码只需重启 customer-service / ai-service，前端不用重新构建。

## 测试

四组测试统一放在 `test/`：

| 文件 | 内容 |
|---|---|
| `test_travel_service.py` | 路由、统一信封、401/404、地区、订单 |
| `test_customer_service.py` | dev-token、JWT、参数校验、Redis 配置 |
| `test_ai_service.py` | 工具、技能、页面动作、校验器、提示词 |
| `test_integration_live.py` | 三个服务连通性 |

一键运行：

```powershell
cd test
.\run_tests.ps1
```

真实对话 E2E（会消耗模型 / decision-model 额度）：

```powershell
cd ..\travel-service
$env:RUN_E2E="1"
uv run python -m pytest ..\test\e2e_scenarios_20.py -q
```

更多说明见 [test/README.md](test/README.md)。

## 部署

当前生产环境：

- 服务器：`112.74.35.201`（x86_64）
- 项目目录：`/opt/travel-data`
- 入口：Caddy → nginx → 各服务，HTTPS 自动签发与续期
- 对外只开放 `22 / 80 / 443`，数据库端口不对外开放

首次部署：

```bash
cd /opt/travel-data/deploy
cp .env.example .env
vi .env
bash deploy.sh
```

日常更新单个服务：

```bash
cd /opt/travel-data/deploy
docker compose up -d --build ai-service
docker compose logs --tail=50 ai-service
```

备份：

```bash
docker compose exec -T mysql mysqldump -uroot -p"$MYSQL_ROOT_PASSWORD" --single-transaction travel > backup_travel.sql
docker compose exec -T postgres pg_dump -U app -d customer_service > backup_customer.sql
```

完整步骤、常见问题和 Kaggle 凭证刷新见 [deploy/README.md](deploy/README.md)。

## 安全说明

- `.env`、数据库 dump、Kaggle 凭证都已加入 `.gitignore`，不要提交。
- `dev-token` 为演示保留：任何能访问站点的人都能按 user_id / role 签 token；需要收紧时在 Nginx 加 IP 白名单。
- 教师密码只在后端校验，前端只保存短期教师令牌。
- 如果 `.env` 曾进入 git 历史，相关 Key 应全部更换。
- 不要对已有数据的 PostgreSQL 库执行 `init_db()`。

## 相关文档

- [部署与运维](deploy/README.md)
- [旅游业务数据说明](travel-service/README.md)
- [测试说明](test/README.md)
- [改造过程与模块文档](修改代码顺序文档/)
