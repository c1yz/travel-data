
import os
from pathlib import Path

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage


# ============================================================
# 1. 加载环境变量
# ============================================================

BASE_DIR = Path(__file__).resolve().parent
ENV_PATH = BASE_DIR / ".env"

load_dotenv(ENV_PATH, override=True)

API_KEY = os.getenv("MODEL_PROXY_API_KEY")
BASE_URL = os.getenv("MODEL_PROXY_URL")

if not API_KEY:
    raise ValueError("MODEL_PROXY_API_KEY 未配置，请检查 .env 文件")

if not BASE_URL:
    raise ValueError("MODEL_PROXY_URL 未配置，请检查 .env 文件")


# ============================================================
# 2. 处理 API 地址
# ============================================================

BASE_URL = BASE_URL.rstrip("/")

# Kaggle Model Proxy 当前已验证的 OpenAI 兼容接口地址
if BASE_URL.endswith("/models"):
    BASE_URL += "/openapi"


# ============================================================
# 3. 初始化大语言模型
# ============================================================

llm = ChatOpenAI(
    model="gemini-3.6-flash",
    api_key=API_KEY,
    base_url=BASE_URL,
    temperature=0.3,
    max_tokens=2048,
    timeout=120,
    max_retries=1,
)


# ============================================================
# 4. 普通问答
# ============================================================

messages = [
    SystemMessage(
        content="你是一名专业的 Python 和大模型开发助手。"
                "请使用简洁、准确、自然的中文回答问题。"
    ),
    HumanMessage(
        content="请解释一下什么是 RAG，并介绍它的基本工作流程。"
    ),
]

response = llm.invoke(messages)


# ============================================================
# 5. 输出结果
# ============================================================

print("=" * 60)
print("模型回答")
print("=" * 60)

print(response.content)

print("\n" + "=" * 60)
print("Token 使用情况")
print("=" * 60)

usage = response.response_metadata.get("token_usage", {})

print(f"输入 Token：{usage.get('prompt_tokens')}")
print(f"输出 Token：{usage.get('completion_tokens')}")
print(f"总 Token：{usage.get('total_tokens')}")

print("\n结束原因：")
print(response.response_metadata.get("finish_reason"))
