# 部署说明（112.74.35.201 / x86_64 / 80 端口）

> 目标：一台服务器上用 Docker Compose 跑 3 个后端 + 2 个前端 + MySQL/PostgreSQL/Redis。
> 前端与后端同源（80 端口），不需要 CORS；`dev-token` 按你的决定保留。

## 0. 目录结构

```
travel-data/
├─ deploy/
│  ├─ docker-compose.yml
│  ├─ Dockerfile.web          # 两个前端多阶段构建
│  ├─ nginx/default.conf      # 80 端口反代 + 静态托管
│  ├─ init/postgres/01-databases.sql
│  ├─ init/mysql/             # 可选：放 travel_dump.sql 自动导入
│  ├─ dumps/                  # 手动导入时放三个 dump
│  └─ .env.example
├─ travel-service/Dockerfile
├─ ai-service/Dockerfile
├─ customer-service/Dockerfile
├─ user-frontend/
└─ admin-frontend/
```

访问地址：

- 用户端：`https://cyzai.cc/`
- 管理端：`https://cyzai.cc/admin/`
- 健康检查：`https://cyzai.cc/health`
- 80 端口自动 308 跳转到 HTTPS

HTTPS 由 `deploy/caddy/` 里的 Caddy 容器负责：

- Caddy 监听 80/443，反代到内部 `travel-web:80`（nginx）
- 证书自动申请与续期，保存在 Docker 卷 `caddy-data`
- 只有域名 A 记录指向本机且 80 可达时才能签发成功
- 如需 `www.cyzai.cc`，先给 www 加 A 记录，再把它加进 `Caddyfile`

```nginx
# deploy/caddy/Caddyfile
cyzai.cc {
    encode zstd gzip
    reverse_proxy travel-web:80
}
```

## 1. 从本地 VM 导出数据

在本地 VM（192.168.100.100）里执行，先确认容器名：

```bash
docker ps --format '{{.Names}}'
```

MySQL（旅游库）：

```bash
docker exec mysql-server mysqldump -uroot -p123321 \
  --single-transaction --routines --triggers --no-tablespaces travel > travel_dump.sql
```

PostgreSQL（两个库）：

```bash
docker exec <pg容器名> pg_dump -U postgres --no-owner --no-privileges -d customer_service > customer_service.sql
docker exec <pg容器名> pg_dump -U postgres --no-owner --no-privileges -d ai_customer_service > ai_customer_service.sql
```

说明：

- `--no-owner --no-privileges` 很重要，服务器上的数据库用户是 `app`，不是 VM 里的 `customer_service/postgres`。
- Redis 不需要导出（会话缓存可丢）。
- `ai_customer_service` 里有知识库切片；如果不导，部署后需要在管理端重新上传 `travel-data/旅游平台退款与取消规则.pdf`。

## 2. 上传代码与 dump

Windows 没有 rsync 时可以用 scp，先排除 `node_modules`、`.venv`、`logs`：

```bash
scp -r travel-data root@112.74.35.201:/opt/
# 或者用 git clone
```

把三个 dump 放到服务器：

```bash
scp travel_dump.sql customer_service.sql ai_customer_service.sql \
  root@112.74.35.201:/opt/travel-data/deploy/dumps/
```

## 3. 配置 .env

```bash
cd /opt/travel-data/deploy
cp .env.example .env
vi .env
```

必须填/改：

- `MYSQL_ROOT_PASSWORD`、`POSTGRES_PASSWORD`（新密码）
- `JWT_SECRET`（三个服务共用，换成 32 位以上随机串）
- `INTERNAL_SERVICE_TOKEN`（customer 与 ai 共用）
- `PUBLIC_BASE_URL=http://112.74.35.201`
- `LLM_*`、`TYPESAFE_*`（从本地 `.env` 拷贝真实值）

## 4. 启动数据库并导入

```bash
cd /opt/travel-data/deploy
docker compose up -d mysql postgres redis
```

等两个库 healthy 后导入：

```bash
docker compose exec -T mysql sh -c 'exec mysql -uroot -p"$MYSQL_ROOT_PASSWORD" travel' < dumps/travel_dump.sql
docker compose exec -T postgres psql -U app -d customer_service < dumps/customer_service.sql
docker compose exec -T postgres psql -U app -d ai_customer_service < dumps/ai_customer_service.sql
```

> 也可以把 `travel_dump.sql` 放到 `init/mysql/` 让 MySQL 首次初始化时自动导入；两种方式不要同时用。

## 5. 构建并启动

```bash
docker compose up -d --build
docker compose ps
curl http://127.0.0.1/health
```

首次构建会拉取 python/node/nginx/mysql/postgres/redis 镜像，耗时取决于服务器网络。

## 6. 验证

```bash
# 服务日志
docker compose logs -f travel-service
docker compose logs -f ai-service
docker compose logs -f customer-service

# 数据量
docker compose exec mysql sh -c 'mysql -uroot -p"$MYSQL_ROOT_PASSWORD" -e "select count(*) from travel.orders"'
docker compose exec postgres psql -U app -d customer_service -c "select count(*) from handoffs"
docker compose exec postgres psql -U app -d ai_customer_service -c "select file_name from knowledge_chunks"
```

浏览器：

1. `http://112.74.35.201/`：切账号、聊天、订单、取消、退款记录。
2. `http://112.74.35.201/admin/`：admin 看指标/Runs/知识库；staff 接入、回复、结束工单。

## 7. 修改对外地址后重建前端

前端 API 地址是**构建时**写进产物里的。改了 IP/域名后：

```bash
vi .env            # 改 PUBLIC_BASE_URL
docker compose build web
docker compose up -d web
```

## 8. 安全与运维

- 安全组只放行 **22、80、443**；3306/5432/6379/8000/8002/8010 不要开放。
- **教师模式（后端校验）**：
  - 两个前端默认「展示模式」，只读；点发送/接单时弹教师密码框。
  - 密码校验在 customer-service：`POST /api/v1/auth/teacher-token`，返回 `access_token`。
  - 发消息 `POST /api/v1/chat/messages`、接单 `accept`、回复 `POST /handoffs/{id}/messages`、结束 `resolve` 必须带 `X-Teacher-Token`，否则 403。
  - 管理端知识库上传 `POST /ai/api/v1/knowledge/upload` 也要求 `X-Teacher-Token`（由 ai-service 用同一 JWT 密钥校验）。
  - 配置：`TEACHER_PASSWORD`（默认 `cyz0214`）、`TEACHER_TOKEN_EXPIRE_MINUTES`（默认 720）。
  - 改密码只需改 `.env` 并 `docker compose up -d customer-service`，前端不用重建。
- `dev-token` 保留意味着任何能访问 80 的人都能签 admin token。若不想完全公开，可在 `deploy/nginx/default.conf` 里给该路径加 IP 白名单：

  ```nginx
  location = /api/v1/auth/dev-token {
      allow <你的公网IP>;
      deny all;
      proxy_pass http://customer-service:8000;
      proxy_set_header Host $host;
  }
  ```

- 千万不要对已有数据的库执行 `customer-service` 的 `init_db()`（会 `drop_all`）。
- 服务器需能访问 Kaggle Model Proxy 与阿里百炼的 workspace 域名，先测：
  ```bash
  curl -I https://mp-staging.kaggle.net
  curl -I https://<workspaceId>.cn-beijing.maas.aliyuncs.com
  ```
- 决策模型（原 Typesafe Jev）已切到阿里百炼 `decision-model`，复用百炼 Key 与 workspace 网关：
  ```ini
  TYPESAFE_BASE_URL=https://<workspaceId>.cn-beijing.maas.aliyuncs.com/compatible-mode
  TYPESAFE_API_KEY=<百炼 API Key>
  TYPESAFE_MODEL=decision-model
  JEV_ENABLED=true
  ```
  如果百炼不可达，才设置 `JEV_ENABLED=false`；关闭后不再做技能预选、转人工判断和后置语义护栏。
- 备份：
  ```bash
  docker compose exec -T mysql mysqldump -uroot -p"$MYSQL_ROOT_PASSWORD" --single-transaction travel > backup_travel.sql
  docker compose exec -T postgres pg_dump -U app -d customer_service > backup_customer.sql
  ```

## 主模型：Kaggle Model Proxy（Gemini 3.6 Flash）

ai-service 的主模型已从 DeepSeek 换成 Kaggle Model Proxy 的 Gemini 3.6 Flash：

- 走 OpenAI 兼容接口（`ChatOpenAI`）；`MODEL_PROXY_URL` 以 `/models` 结尾时，代码会自动补 `/openapi`
- `.env` 配置：

  ```ini
  LLM_PROVIDER=kaggle
  KAGGLE_MODEL=gemini-3.6-flash
  MODEL_PROXY_URL=https://mp-staging.kaggle.net/models
  MODEL_PROXY_API_KEY=<kaggle benchmarks auth 生成>
  MODEL_PROXY_EXPIRY_TIME=<过期时间>
  LLM_TIMEOUT_SECONDS=120
  LLM_MAX_RETRIES=1
  ```

- 本地获取凭证（Windows，需要已登录 Kaggle）：

  ```powershell
  kaggle auth login
  kaggle benchmarks auth -y --env-file .env
  ```

- **自动刷新（已部署）**：
  - 服务器 `deploy/kaggle/credentials.json` 保存 Kaggle OAuth 凭证（`refresh_token`），目录权限 700、文件 600，已被 `.gitignore` 忽略。
  - `kaggle-refresh` 容器每 10 分钟执行一次 `kaggle benchmarks auth`，把新凭证写到 `deploy/kaggle/model_proxy.env`。
  - ai-service 挂载该目录为只读，并每 60 秒检查文件变化；变化后自动重建 Agent，**不需要重启服务**。
  - 实测凭证有效期约 20 分钟，所以刷新间隔设为 10 分钟。
  - 若 `refresh_token` 被撤销或失效，刷新容器会持续报 `kaggle-credentials-refresh-failed`；此时需在本机重新 `kaggle auth login`，再把新的 `credentials.json` 覆盖到服务器。

- 刷新生产凭证（手工兜底）：把新的 `MODEL_PROXY_*` 写进服务器 `deploy/.env`，然后：

  ```bash
  docker compose up -d --force-recreate ai-service
  ```

- **重要限制**：Kaggle Model Proxy 凭证有效期很短（实测约 20 分钟）。自动刷新已经覆盖，但依赖 Kaggle 账号的 `refresh_token` 长期有效；如果账号风控/撤销授权，模型会失败。长期稳定生产仍建议使用长期 Key 的模型 API。

## 模型失败重试链（共 4 次）

单次模型调用失败时，`ModelFallbackMiddleware` 按以下顺序切换，共 4 次机会：

1. Kaggle Gemini 3.6 Flash（主模型）
2. DeepSeek `deepseek-flash`
3. Qwen `qwen4-35b-a3b`
4. Qwen `qwen4-35b-a3b`（同一模型再试一次）

对应 `.env`：

```ini
DEEPSEEK_MODEL=deepseek-flash
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_API_KEY=<旧 DeepSeek Key>
DEEPSEEK_MAX_RETRIES=1

LLM_FALLBACK_MODEL=qwen4-35b-a3b
LLM_FALLBACK_MAX_RETRIES=0
LLM_FALLBACK_API_KEY=<百炼 Key>
LLM_FALLBACK_BASE_URL=https://<workspaceId>.cn-beijing.maas.aliyuncs.com/compatible-mode/v1
```

`DEEPSEEK_API_KEY` 留空时，DeepSeek 这一步会被跳过，链路自动退化为 Kaggle -> Qwen -> Qwen（3 次）。
`AGENT_MAX_ATTEMPTS` 是“输出校验失败后重新调用 Agent”的次数，与上面的模型链无关，不要混淆。

## 9. 常见问题

| 现象 | 原因 | 处理 |
|---|---|---|
| 80 打开是 502 | 某个后端没起来 | `docker compose logs <服务>`，先看数据库是否 healthy |
| 管理端 `/admin/` 白屏 | 前端没按 `/admin/` base 构建 | 重新 `docker compose build web` |
| 用户端请求打到 127.0.0.1 | 构建时没传 `PUBLIC_BASE_URL` | 改 `.env` 后重建 web |
| 接口 401 | 三处 `JWT_SECRET` 不一致 | 统一 `.env` 里的值后重启三个服务 |
| AI 调用 401/500 | `INTERNAL_SERVICE_TOKEN` 不一致或 ai 连不上 travel | 检查两个 token 与 `TRAVEL_BASE_URL` |
| 聊天没有实时消息 | WebSocket 未升级 | 确认 nginx `/api/` 的 `Upgrade/Connection` 头存在 |
| MySQL 连接报 auth 错误 | 8.0 认证插件 | 在 mysql 的 `command` 加 `--default-authentication-plugin=mysql_native_password` |
| 知识库为空 | 没导 ai 库也没上传 PDF | 管理端重新上传旅游规则 PDF |
| 端口 80 被占用 | 服务器已有 nginx/apache | 停掉宿主服务，或把 `ports` 改成 `8080:80` |
