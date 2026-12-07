#!/usr/bin/env bash
# 服务器端一键部署：数据库启动 -> 导入 travel -> 建 customer/ai 表 -> 启动全部服务
# 用法：在 deploy/ 目录执行  bash deploy.sh
set -euo pipefail

cd "$(dirname "$0")"

if [ ! -f .env ]; then
  echo "[!] 缺少 .env，请先执行: cp .env.example .env && vi .env"
  exit 1
fi

echo "[1/6] 构建镜像（首次较慢；单台 1.6G 内存按顺序构建）"
for svc in travel-service ai-service customer-service web; do
  echo "      build ${svc} ..."
  docker compose build "${svc}"
done

echo "[2/6] 启动数据库"
docker compose up -d mysql postgres redis

echo "      等待 MySQL / PostgreSQL 就绪..."
for i in $(seq 1 60); do
  if docker compose exec -T mysql sh -c 'mysqladmin ping -h 127.0.0.1 -uroot -p"$MYSQL_ROOT_PASSWORD" --silent' >/dev/null 2>&1 \
     && docker compose exec -T postgres pg_isready -U app -d customer_service >/dev/null 2>&1; then
    break
  fi
  sleep 2
done

echo "[3/6] 导入 travel 数据（仅当 travel 库为空）"
TRAVEL_TABLES=$(docker compose exec -T mysql sh -c \
  'mysql -uroot -p"$MYSQL_ROOT_PASSWORD" -N -e "SHOW TABLES FROM travel"' \
  2>/dev/null | wc -l | tr -d ' ')
if [ "${TRAVEL_TABLES:-0}" = "0" ]; then
  if [ -f dumps/travel_dump.sql ]; then
    echo "      导入 dumps/travel_dump.sql ..."
    docker compose exec -T mysql sh -c \
      'exec mysql -uroot -p"$MYSQL_ROOT_PASSWORD" travel' < dumps/travel_dump.sql
  else
    echo "      [!] 未找到 dumps/travel_dump.sql，travel 库将为空"
  fi
else
  echo "      travel 库已有 ${TRAVEL_TABLES} 张表，跳过导入"
fi

echo "[4/6] 初始化 customer-service / ai-service 表结构（只建表，不删数据）"
docker compose run --rm -T --no-deps customer-service python - <<'PY'
import asyncio
from atguigu.infrastructure.db import engine
from atguigu.app.models.models import Base

async def main():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

asyncio.run(main())
print("customer-service schema ready")
PY

docker compose run --rm -T --no-deps ai-service python - <<'PY'
import asyncio
from atguigu.infrastructure.db import async_engine
from atguigu.app.models.models import Base

async def main():
    async with async_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

asyncio.run(main())
print("ai-service schema ready")
PY

echo "[5/6] 启动全部服务"
docker compose up -d

echo "[6/6] 状态"
docker compose ps
echo
echo "用户端: http://<服务器IP>/"
echo "管理端: http://<服务器IP>/admin/"
echo "健康检查: http://<服务器IP>/health"
echo
echo "提示：首次部署后知识库为空，请在管理端「知识库」重新上传 旅游平台退款与取消规则.pdf"
