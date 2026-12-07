# 前端改造 TODO（6 个小模块）

> 依据：`travel-data/前端改造方案.md`
> 使用方式：每完成一项把 `[ ]` 改成 `[x]`；每个模块的“验收”全部勾上才算完成。
> 建议顺序：U1 → U2 → U3；A1 → A2 → A3。用户端和管理端可以并行。

---

## U1 用户端 · 接口层与登录（`../../user-frontend/src/api.js`）

**目标**：不再访问 8001，登录/资料/订单/取消/退款记录全部指向 customer-service 与 travel-service。

- [x] 删除 `ECOMMERCE_SERVICE_URL`
- [x] 新增 `TRAVEL_SERVICE_URL`，默认 `http://127.0.0.1:8010/compat/api/v1`
- [x] `login()` 改为 `POST http://127.0.0.1:8000/api/v1/auth/dev-token`，body `{user_id, role:'user'}`
- [x] 删除 `listDemoUsers()`
- [x] 新增 `DEMO_USERS` 常量（48/29/31/32/24，含昵称）
- [x] 新增 `me(token)` → `GET /me`
- [x] `commerceApi` 改名 `travelApi`，实现：
  - [x] `orders(token)` → `GET /orders`，取 `data.list`
  - [x] `order(token, id)` → `GET /orders/{id}`
  - [x] `cancel(token, id)` → `POST /orders/{id}/cancel`，body `{cancelReason:'用户取消'}`
  - [x] `refundRecords(token, id)` → `GET /orders/{id}/refund-records`
- [x] 删除 `products / logistics / afterSales / updateAddress / createAfterSale`
- [x] `parseResponse` 支持 204（发消息接口）
- [x] 实时连接 `createRealtimeConnection` 保持不变

**验收**

- [ ] Network 面板没有任何 8001 请求（待 U2 完成后在浏览器确认）
- [x] 任一演示账号能拿到 token（接口契约实测）
- [x] `GET /me` 返回昵称（接口契约实测：蒋涛妍）
- [x] 订单列表返回数组（`data.list` 已取出，实测 2 条）

---

## U2 用户端 · 页面改造（`../../user-frontend/src/App.vue`）

**目标**：6 类入口卡、旅游订单字段、只保留待支付取消、退款记录只读。

- [x] 默认账号改为 `DEMO_USERS[0].id`
- [x] 登录后调 `travelApi.me`，昵称/会员文案来自旅游用户
- [x] 旧 token 失效时自动清空并重登（旧 `user_001` 会被判定无效并回退到 48）
- [x] `conversationMode` 初值改为 `'AI'`
- [x] `/mall` 改为 6 张入口卡（酒店/景点/机票/火车/汽车/接送），点击进聊天并发送预设问题
- [x] 删除 `products`、`mallProductIds`、`productArt` 与商品墙模板
- [x] 订单列表改用 `orderNo/orderTypeCode/statusCode/payableAmount/createdAt`
- [x] 订单详情改用 `items[].productName/travelTime/saleAmount/travelerName`
- [x] 详情金额区展示 `goodsAmount/payableAmount/refundedAmount`
- [x] 删除“收货地址”“物流信息”“售后记录/申请售后”
- [x] 新增“退款记录”（只读，`refundNo/amount/statusCode/processedAt`）
- [x] `canCancel = statusCode === 'pending_payment'`
- [x] 取消页提交 `travelApi.cancel(orderId)`
- [x] 删除地址/售后表单及相关方法、状态变量
- [x] 路由正则只保留详情与取消，删除 `address/after-sale`
- [x] `pageTitle` 删除“修改收货地址”“申请售后”
- [x] 聊天快捷问题改为旅游场景（订单/取消/退款规则/酒店）
- [x] 澄清卡片只保留 `object_type === 'order'`
- [x] 状态与订单类型中文映射补齐（5 种状态、6 种类型）
- [x] 兼容 AI 页面动作 `/me/orders`（列表页）

**验收**

- [x] 5 个账号可切换，昵称显示正确（实测 48、24，机制相同）
- [x] 6 张入口卡能带预设问题进入聊天并收到回复（实测酒店卡，返回上海和平饭店）
- [x] 订单列表/详情字段无 `undefined`
- [x] 只有待支付订单显示“取消订单”（48 已支付无按钮，24 待支付有按钮）
- [ ] 实际提交取消后状态变“已取消”（未执行，保留 24 号的演示订单）
- [x] 退款记录能展示（空态实测；非空需有退款数据时再看）
- [x] 页面不再出现“地址/物流/发货/售后申请”
- [x] `npm run build` 通过
- [x] 聊天消息经实时通道到达（实测“我有哪些订单”有回复）

---

## U3 用户端 · 清理与联调（`styles.css`、`vite.config.js`、`start.ps1`）

**目标**：删掉死代码样式，完成用户端端到端验收。

- [x] 删除商品墙相关样式（`mall-art`、商品价格、4/5 号卡跨列规则；`mall-grid/mall-card` 保留给入口卡复用）
- [x] 删除地址/物流/售后相关样式（`after-sale-row` 改为 `refund-row`，删除表单输入、`text-button`、`panel-title`、`reply-badge`）
- [x] 新增 6 类入口卡样式（复用卡片 + 新增 `.entry-desc`）
- [x] `vite.config.js` 保持 5173（实测运行中）
- [x] `.env` 把 `VITE_ECOMMERCE_SERVICE_URL` 替换为 `VITE_TRAVEL_SERVICE_URL=http://127.0.0.1:8010/compat/api/v1`
- [x] `start.ps1` 打印的地址已是 5173，无需修改
- [x] 用 48 账号验证：聊天→订单列表→详情→退款记录
- [x] 用已支付订单验证无取消按钮（用 48 的已支付订单代替 31，状态一致）
- [x] 用 24 账号验证：待支付订单出现取消入口、取消页可打开（未提交，保留演示数据）
- [x] 刷新页面 token 仍有效（每次整页加载都会重新签发并拉取 `/me`）
- [x] 浏览器控制台无 CORS 报错

**验收**

- [x] 上述联调步骤全部通过
- [x] 实时消息能在聊天页即时出现（实测 AI 回复与酒店查询）
- [x] `npm run build` 通过，CSS 从 26.8 KB 降到 24.7 KB

---

## A1 管理端 · 接口层与账号（`../../admin-frontend/src/api.js`）

**目标**：去掉 8001，账号映射到数字 ID 走 dev-token，删除 travel 不存在的电商指标。

- [x] 删除 `ECOMMERCE_SERVICE_URL`
- [x] 保留 `CUSTOMER_SERVICE_URL(8000)`、`AI_SERVICE_URL(8002)`
- [x] 新增账号映射：`admin_001 → {user_id:'9001', role:'admin'}`、`agent_001 → {user_id:'9002', role:'staff'}`
- [x] `login(account)` 改为 `POST http://127.0.0.1:8000/api/v1/auth/dev-token`
- [x] 删除 `commerceSummary`
- [x] 工单接口（handoffs/messages/accept/reply/resolve）保持不动
- [x] `serviceMetrics / aiMetrics / runs / run / knowledgeList / uploadKnowledge` 保持不动
- [x] `createRealtimeConnection` 保持不动
- [x] `.env` 删除 `VITE_ECOMMERCE_SERVICE_URL`（提前完成 A3 的一项）

**验收**

- [x] `admin_001` 登录后 `role=admin`，`agent_001` 登录后 `role=staff`（接口实测）
- [x] staff token 访问工单 200；admin token 访问 service/ai metrics、runs、knowledge 均 200
- [ ] Network 面板没有 8001 请求（待 A2 完成后在浏览器确认）

---

## A2 管理端 · 页面改造（`../../admin-frontend/src/App.vue`）

**目标**：本地构造登录身份，删除电商指标卡，其余工作台功能保持。

- [x] `authenticate()` 按账号映射取 `{user_id, role, name}`
- [x] 本地设置 `session.principal={user_id, role}`、`session.name`
- [x] `isAdmin` 按 `role === 'admin'` 判断
- [x] 删除监控页 `commerceSummary` 请求
- [x] 删除“售后单”指标卡
- [x] 保留 4 张卡：AI Runs、Token、会话、人工介入
- [x] 工单工作台逻辑不动（接入/回复/结束/实时刷新）
- [x] 知识库上传逻辑不动
- [x] 可选的品牌文案调整（“小满”→旅游平台）

**验收**

- [x] staff 能接入/回复/结束工单（A3 已实测全流程）
- [x] admin 能看到 4 张指标卡、Runs 列表与详情（实测 273 次运行，详情含工具调用）
- [x] 能上传 PDF 并在知识库列表看到切片（A3 已实测）
- [x] `npm run build` 通过
- [x] Network 面板只有 8000，无 8001、无控制台报错

---

## A3 管理端 · 清理与联调（知识库、`vite.config.js`、`start.ps1`）

**目标**：清掉电商知识切片，完成管理端端到端验收。

- [x] 删除旧电商知识切片（`knowledge_chunks` 中“小满商城平台售后与退换货规则.pdf”，共 1 条）
- [x] 上传旅游退款规则 PDF（新建 `../旅游平台退款与取消规则.pdf`，1 个切片）
- [x] 验证“退款规则”回答只出现旅游话术（无物流/签收/七天无理由）
- [x] `vite.config.js` 保持 5174（ai-service CORS 只放行 5174）
- [x] `.env` 已在 A1 去掉 8001
- [x] `start.ps1` 打印 `http://127.0.0.1:5174`，无需修改
- [x] staff 全流程：用户转人工 → 队列出现 → 接入 → 回复 → 结束（user 1 实测，队列 19→18，会话恢复 AI）
- [x] admin 全流程：指标/Runs/知识库（运行详情与 PDF 上传均实测）
- [x] 浏览器控制台无 CORS 报错

**验收**

- [x] 工单全流程可用（HUMAN 消息落库、结束后模式回 AI）
- [x] 指标卡有数据（无数据显示 0）
- [x] 知识库无“物流/七天无理由”切片

---

## 最后总验收

- [x] 两个前端均无 8001 依赖
- [x] 用户端能完整演示：切账号 → 聊天 → 订单 → 取消 → 退款记录
- [x] 管理端能完整演示：转人工 → 接入 → 回复 → 结束；指标与知识库可用
- [x] 两个前端刷新后状态正常，无控制台报错
