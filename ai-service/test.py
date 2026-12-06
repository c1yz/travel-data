"""travel-service 接口联调测试脚本

默认请求 /compat/api/v1 前缀，覆盖 README 里的只读接口；
写接口默认跳过，设置 ENABLE_WRITE=1 才测试领取优惠券和取消待支付订单。
所有接口返回统一信封：{success, code, message, data}，列表数据在 data.list。

用法（在 ai-service 目录下）：
    uv run --no-project python test.py

可选环境变量：
    TRAVEL_BASE_URL   默认 http://127.0.0.1:8010/compat/api/v1
    TRAVEL_USER_ID    默认 1（smoke 数据里有订单的用户）
    TRAVEL_TOKEN      传入则用 Authorization: Bearer，否则用 X-User-Id
    ENABLE_WRITE      设为 1 才测试写接口
    REFUND_USER_ID    默认 40（smoke 数据里有退款申请的用户）
    PENDING_ORDER_ID  默认 234（待支付订单，取消测试用）
    HOTEL_AREA_ID / SCENIC_AREA_ID / FLIGHT_DEP_AREA_ID / ... 可覆盖示例参数

注意：示例 ID 来自 `generate --profile smoke`；如果数据重新生成，可能需要在
环境变量里换成本地实际存在的 areaId / 用户 ID。
"""

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, timedelta

BASE_URL = os.environ.get("TRAVEL_BASE_URL", "http://127.0.0.1:8010/compat/api/v1").rstrip("/")
USER_ID = os.environ.get("TRAVEL_USER_ID", "1")
TOKEN = os.environ.get("TRAVEL_TOKEN", "").strip()
ENABLE_WRITE = os.environ.get("ENABLE_WRITE", "0") == "1"

D1 = (date.today() + timedelta(days=1)).isoformat()
D2 = (date.today() + timedelta(days=2)).isoformat()

HOTEL_AREA_ID = int(os.environ.get("HOTEL_AREA_ID", "2802"))
SCENIC_AREA_ID = int(os.environ.get("SCENIC_AREA_ID", "1785"))
FLIGHT_DEP_AREA_ID = int(os.environ.get("FLIGHT_DEP_AREA_ID", "2"))
FLIGHT_ARR_AREA_ID = int(os.environ.get("FLIGHT_ARR_AREA_ID", "786"))
TRAIN_DEP_AREA_ID = int(os.environ.get("TRAIN_DEP_AREA_ID", "2802"))
TRAIN_ARR_AREA_ID = int(os.environ.get("TRAIN_ARR_AREA_ID", "2278"))
BUS_DEP_AREA_ID = int(os.environ.get("BUS_DEP_AREA_ID", "2"))
BUS_ARR_AREA_ID = int(os.environ.get("BUS_ARR_AREA_ID", "20"))
TRANSFER_AREA_ID = int(os.environ.get("TRANSFER_AREA_ID", "2"))
REFUND_USER_ID = os.environ.get("REFUND_USER_ID", "40")
PENDING_ORDER_ID = os.environ.get("PENDING_ORDER_ID", "234")
COUPON_TEMPLATE_ID = int(os.environ.get("COUPON_TEMPLATE_ID", "1"))

RESULTS: list[tuple[str, int, bool]] = []


def request(method, path, params=None, body=None, user_id=USER_ID, timeout=10):
    url = BASE_URL + path
    if params:
        query = urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
        url = f"{url}?{query}"
    headers = {"Accept": "application/json"}
    if body is not None:
        headers["Content-Type"] = "application/json"
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    elif user_id is not None:
        headers["X-User-Id"] = str(user_id)
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, json.loads(raw) if raw else None
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8")
        try:
            payload = json.loads(raw) if raw else None
        except json.JSONDecodeError:
            payload = raw
        return exc.code, payload
    except urllib.error.URLError as exc:
        print(f"\n[连接失败] {url}\n原因: {exc.reason}")
        print("请先启动 travel-service：cd travel-service && uv run -m app.main")
        sys.exit(1)


def show(label, method, path, params=None, body=None, user_id=USER_ID, limit=3000, expect=None):
    req_url = BASE_URL + path
    print(f"\n{'=' * 72}\n{label}\n{method} {req_url}")
    status, payload = request(method, path, params=params, body=body, user_id=user_id)
    ok = status == expect if expect is not None else 200 <= status < 300
    RESULTS.append((label, status, ok))
    print(f"HTTP {status} {'OK' if ok else 'FAILED'}"
          + (f"（预期 {expect}）" if expect is not None else ""))
    if isinstance(payload, str):
        text = payload
    else:
        text = json.dumps(payload, ensure_ascii=False, indent=2)
    if len(text) > limit:
        text = text[:limit] + "\n... (输出已截断)"
    print(text)
    return payload if ok else None


def first_item(payload):
    items = ((payload or {}).get("data") or {}).get("list") or []
    return items[0] if items else {}


print("travel-service 接口测试")
print(f"基础地址: {BASE_URL}")
print(f"认证方式: {'Bearer Token' if TOKEN else f'X-User-Id={USER_ID}'}")
print(f"测试日期: {D1} / {D2}")
print("响应格式: {success, code, message, data}，列表数据在 data.list")

print(f"\n{'#' * 72}\n# 一、商品搜索与详情（公开接口）\n{'#' * 72}")

hotels = show(
    "1.1 酒店搜索",
    "GET",
    "/hotels",
    {"areaId": HOTEL_AREA_ID, "checkInDate": D1, "checkOutDate": D2, "pageSize": 2},
)
hotel_id = first_item(hotels).get("hotelId")
if hotel_id:
    show("1.2 酒店详情", "GET", f"/hotels/{hotel_id}")
    show(
        "1.3 酒店房型",
        "GET",
        f"/hotels/{hotel_id}/room-types",
        {"checkInDate": D1, "checkOutDate": D2},
    )

scenic = show(
    "2.1 景点搜索",
    "GET",
    "/scenic-spots",
    {"areaId": SCENIC_AREA_ID, "travelDate": D1, "pageSize": 2},
)
scenic_id = first_item(scenic).get("scenicSpotId")
if scenic_id:
    show("2.2 景点详情", "GET", f"/scenic-spots/{scenic_id}")
    show(
        "2.3 景点票种",
        "GET",
        f"/scenic-spots/{scenic_id}/ticket-types",
        {"travelDate": D1},
    )

flights = show(
    "3.1 航班搜索",
    "GET",
    "/flights/search",
    {
        "departureAreaId": FLIGHT_DEP_AREA_ID,
        "arrivalAreaId": FLIGHT_ARR_AREA_ID,
        "departureDate": D1,
        "pageSize": 2,
    },
)
flight_departure_id = first_item(flights).get("departureId")
if flight_departure_id:
    show("3.2 航班详情", "GET", f"/flights/{flight_departure_id}")

trains = show(
    "4.1 火车票搜索",
    "GET",
    "/trains/search",
    {
        "departureAreaId": TRAIN_DEP_AREA_ID,
        "arrivalAreaId": TRAIN_ARR_AREA_ID,
        "departureDate": D1,
        "pageSize": 2,
    },
)
train_departure_id = first_item(trains).get("departureId")
if train_departure_id:
    show("4.2 车次详情", "GET", f"/trains/{train_departure_id}")

buses = show(
    "5.1 汽车票搜索",
    "GET",
    "/buses/search",
    {
        "departureAreaId": BUS_DEP_AREA_ID,
        "arrivalAreaId": BUS_ARR_AREA_ID,
        "departureDate": D1,
        "pageSize": 2,
    },
)
bus_departure_id = first_item(buses).get("departureId")
if bus_departure_id:
    show("5.2 班次详情", "GET", f"/buses/{bus_departure_id}")

transfers = show(
    "6.1 接送服务搜索",
    "GET",
    "/transfers",
    {"areaId": TRANSFER_AREA_ID, "businessDate": D1, "pageSize": 2},
)
transfer_service_id = first_item(transfers).get("serviceId")
if transfer_service_id:
    show("6.2 接送服务详情", "GET", f"/transfers/{transfer_service_id}")
    show(
        "6.3 接送服务价格",
        "GET",
        f"/transfers/{transfer_service_id}/pricing",
        {
            "pickupAreaId": TRANSFER_AREA_ID,
            "dropoffAreaId": TRANSFER_AREA_ID,
            "businessDate": D1,
        },
    )

print(f"\n{'#' * 72}\n# 二、用户中心与订单（需要用户身份）\n{'#' * 72}")

show("7.1 当前用户信息", "GET", "/me")
show("7.2 常用出行人", "GET", "/me/travelers")
show("7.3 会员账户", "GET", "/me/member-account")
show("7.4 积分流水", "GET", "/me/point-ledger", {"pageSize": 2})

orders = show("8.1 订单列表", "GET", "/orders", {"pageSize": 2})
order_id = first_item(orders).get("orderId")
if order_id:
    show("8.2 订单详情", "GET", f"/orders/{order_id}")
    show("8.3 订单支付记录", "GET", f"/orders/{order_id}/payments")
    show("8.4 订单退款记录", "GET", f"/orders/{order_id}/refund-records")

refunds = show(
    "9.1 退款申请列表（用户 {0}）".format(REFUND_USER_ID),
    "GET",
    "/refund-requests",
    {"pageSize": 2},
    user_id=REFUND_USER_ID,
)
refund_request_id = first_item(refunds).get("refundRequestId")
if refund_request_id:
    show(
        "9.2 退款申请详情",
        "GET",
        f"/refund-requests/{refund_request_id}",
        user_id=REFUND_USER_ID,
    )

print(f"\n{'#' * 72}\n# 三、营销与优惠\n{'#' * 72}")

show("10.1 可领取优惠券模板", "GET", "/coupon-templates/available", {"pageSize": 2})
show("10.2 我的优惠券", "GET", "/coupons", {"pageSize": 2})

print(f"\n{'#' * 72}\n# 四、写接口\n{'#' * 72}")

if ENABLE_WRITE:
    show(
        "11.1 领取优惠券",
        "POST",
        "/coupons/receive",
        body={"templateId": COUPON_TEMPLATE_ID},
    )
    show(
        "11.2 取消待支付订单",
        "POST",
        f"/orders/{PENDING_ORDER_ID}/cancel",
        body={"cancelReason": "接口测试取消"},
        user_id=PENDING_ORDER_ID,
    )
else:
    print("默认跳过写接口（设置环境变量 ENABLE_WRITE=1 可测试）：")
    print("  POST /coupons/receive")
    print(f"  POST /orders/{PENDING_ORDER_ID}/cancel")
    print("  POST /orders                       （创建订单，参数复杂，未内置）")
    print("  POST /orders/{orderId}/payments    （发起支付，未内置）")
    print("  POST /payments/callback            （支付回调，未内置）")
    print("  POST /payments/{paymentId}/close   （关闭支付，未内置）")
    print("  POST /orders/{orderId}/items/{itemId}/refund-requests（申请退款，未内置）")
    print("  POST/PUT/DELETE /me/travelers      （出行人增删改，未内置）")

if not TOKEN:
    show(
        "12. 无认证访问 /me（预期 401）",
        "GET",
        "/me",
        user_id=None,
        limit=500,
        expect=401,
    )

failed = [(label, status) for label, status, ok in RESULTS if not ok]
print(f"\n{'=' * 72}\n共 {len(RESULTS)} 个请求：成功 {len(RESULTS) - len(failed)}，失败 {len(failed)}")
for label, status in failed:
    print(f"  - {label}: HTTP {status}")
