
import os
from pathlib import Path

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage


# 1. 加载项目目录下的 .env
BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env", override=True)

API_KEY = os.getenv("MODEL_PROXY_API_KEY")
BASE_URL = os.getenv("MODEL_PROXY_URL")

if not API_KEY:
    raise RuntimeError("缺少 MODEL_PROXY_API_KEY")

if not BASE_URL:
    raise RuntimeError("缺少 MODEL_PROXY_URL")

# 2. 处理 API 地址
BASE_URL = BASE_URL.rstrip("/")

if BASE_URL.endswith("/models"):
    BASE_URL += "/openapi"

# 3. 创建模型
llm = ChatOpenAI(
    model="gemini-3.6-flash",
    api_key=API_KEY,
    base_url=BASE_URL,
    temperature=0.3,
    max_tokens=2048,
    timeout=120,
    max_retries=1,
)

# 4. 普通问答
messages = [
    SystemMessage(content="你是一个专业、友好的 AI 助手。"),
    HumanMessage(content="请用简单的语言解释什么是 RAG。"),
]

# 5. 调用模型
print("正在请求模型...")

try:
    response = llm.invoke(messages)

    print("\n========== 模型回答 ==========")
    print(response.content)

    print("\n========== Token 使用情况 ==========")
    print(response.usage_metadata)

except Exception as e:
    print("\n模型调用失败：")
    print(type(e).__name__)
    print(str(e))
