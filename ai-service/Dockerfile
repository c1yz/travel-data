FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PATH="/app/.venv/bin:$PATH"

RUN pip install --no-cache-dir -i https://mirrors.aliyun.com/pypi/simple/ uv

WORKDIR /app

COPY pyproject.toml uv.lock ./
RUN sed -i 's#pypi.tuna.tsinghua.edu.cn#mirrors.aliyun.com/pypi#g' uv.lock \
 && uv sync --frozen --no-dev

COPY . .

EXPOSE 8002

CMD ["python", "-m", "atguigu.main"]
