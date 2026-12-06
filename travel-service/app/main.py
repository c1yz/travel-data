from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse




from app.config import APP_PORT
from app.envelope import EnvelopeMiddleware
from app.routers.areas import router as areas_router
from app.routers.marketing import router as marketing_router
from app.routers.orders import router as orders_router
from app.routers.products import router as products_router
from app.routers.refunds import router as refunds_router
from app.routers.users import router as users_router

OPENAPI_TAGS = [
    {"name": "areas", "description": "0. 地区查询（城市名解析为 areaId）"},
    {"name": "users", "description": "1. 用户中心与会员信息"},
    {"name": "products", "description": "2. 商品搜索、详情与价格查询"},
    {"name": "marketing", "description": "3. 营销与优惠券"},
    {"name": "orders", "description": "4. 交易、订单与支付"},
    {"name": "refunds", "description": "5. 售后与退款"},
]

app = FastAPI(title="Travel Data API", version="0.1.0", openapi_tags=OPENAPI_TAGS)

app.add_middleware(EnvelopeMiddleware)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:5173",
        "http://localhost:5173",
        "http://127.0.0.1:5174",
        "http://localhost:5174",
    ],
    allow_methods=["*"],
    allow_headers=["*"],
)

ROUTERS = (
    areas_router,
    users_router,
    products_router,
    marketing_router,
    orders_router,
    refunds_router,
)

for router in ROUTERS:
    app.include_router(router)
    app.include_router(router, prefix="/compat")


@app.exception_handler(ValueError)
async def handle_value_error(_, exc: ValueError):
    return JSONResponse(status_code=400, content={"detail": str(exc)})


@app.exception_handler(Exception)
async def handle_unexpected_error(_, exc: Exception):
    return JSONResponse(status_code=500, content={"detail": "服务器内部错误"})


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host="0.0.0.0", port=APP_PORT, reload=False)
