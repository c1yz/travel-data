# 三个服务测试

测试文件统一放在本目录，按服务分别用各自的虚拟环境执行。

## 文件说明

| 文件 | 测试内容 | 依赖 |
|---|---|---|
| `test_travel_service.py` | 40×2 路由、统一信封、401/404、地区接口、订单接口 | 订单/地区用例需要 VM MySQL，连不上自动 skip |
| `test_customer_service.py` | dev-token 三种角色、非法入参 422、JWT 签发/解析、Redis 配置 | 不需要启动服务和数据库 |
| `test_ai_service.py` | 18 个工具、4 个技能、3 个页面动作、校验器规则、澄清卡片、提示词、客户端 | 不需要 LLM 和数据库 |
| `test_integration_live.py` | travel/customer/ai 三个服务是否在运行、标题和 dev-token | 服务未启动自动 skip |
| `test_e2e_chat.py` | 真实对话链路：customer → ai → travel（单场景） | 默认 skip；需三个服务 + LLM + Jev 额度，设置 `RUN_E2E=1` |
| `e2e_scenarios.py` | 多场景：订单列表/详情、退款、酒店、景点、取消页面动作、转人工、规则 | 默认 skip；同样需要 `RUN_E2E=1` |
| `e2e_scenarios_20.py` | 20 个独立场景（每场景独立用户）：订单、退款、6 类商品、详情价格、政策、澄清、转人工 | 默认 skip；需要 `RUN_E2E=1` |

## 一键运行

```powershell
cd "C:\Users\18705\Desktop\尚硅谷大模型项目实战之电商小二\travel-data\test"
.\run_tests.ps1
```

## 手动运行

每个服务必须用自己的虚拟环境，并且工作目录切到服务目录（这样 `app` / `atguigu` 才能被导入）：

```powershell
# travel-service
cd ..\travel-service
uv run python -m pytest ..\test\test_travel_service.py -q

# customer-service
cd ..\customer-service
uv run python -m pytest ..\test\test_customer_service.py -q

# ai-service（pytest 不在项目依赖里，用 --with 临时安装）
cd ..\ai-service
uv run --with pytest python -m pytest ..\test\test_ai_service.py -q

# 联调连通性（服务未启动会自动 skip）
cd ..\travel-service
uv run python -m pytest ..\test\test_integration_live.py -q

# 端到端对话（可选，消耗 LLM/Jev 额度）
$env:RUN_E2E="1"
uv run python -m pytest ..\test\test_e2e_chat.py -q
uv run python -m pytest ..\test\e2e_scenarios.py -q
uv run python -m pytest ..\test\e2e_scenarios_20.py -q
```

## 前置条件

- 虚拟机开启（MySQL / Postgres / Redis 可用）时，依赖数据库的用例才会真正执行；否则显示 skip，不算失败。
- `test_integration_live.py` 需要先启动三个服务：
  - travel-service：`cd travel-service && uv run -m app.main`（8010）
  - customer-service：`cd customer-service && uv run -m atguigu.main`（8000）
  - ai-service：`cd ai-service && uv run -m atguigu.main`（8002）
- 测试不会调用大模型，也不会写入业务数据；只有读取接口和签发 token。
