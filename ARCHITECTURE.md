# ARCHITECTURE.md · 智能点餐

> 描述架构现状。每完成一个模块更新一次。设计意图见 `docs/00-项目框架.md`，规范见 `PROJECT_RULES.md`。

版本 v0.4 · 2026-12-03 · 当前状态：M2 已完成

---

## 1. 整体结构

四层，自上而下单向依赖：

```
┌─────────────────────────────────────────────┐
│  Vue 3 前端                                  │
│  菜单浏览 / 对话窗口 / 购物车 / 结算弹层        │
│  状态：Pinia  cart store、chat store          │
└───────────────────┬─────────────────────────┘
                    │ HTTP + JSON
┌───────────────────▼─────────────────────────┐
│  FastAPI 接口层                              │
│  routers/menu.py  routers/cart.py            │
│  routers/chat.py  routers/order.py           │
└───────────────────┬─────────────────────────┘
                    │ 函数调用
┌───────────────────▼─────────────────────────┐
│  业务与 AI 层                                │
│  services/cart.py  金额计算与购物车执行        │
│  services/guard.py 动作校验，三道闸前两道      │
│  services/order.py 订单生成                   │
│  ai/prompts.py     提示词                     │
│  ai/tools.py       动作定义与模型调用          │
│  ai/guard.py       三道闸校验                  │
└───────────────────┬─────────────────────────┘
                    │
┌───────────────────▼─────────────────────────┐
│  数据层                                      │
│  data/menu.json   菜单                       │
│  data/orders.db   订单                       │
└─────────────────────────────────────────────┘
```

依赖只允许向下。routers 不写业务，ai 不碰数据库，前端不直读 json。

## 2. 模块依赖

| 模块 | 依赖 | 被谁依赖 |
|---|---|---|
| menu 服务 | menu.json | chat、order、前端菜单页 |
| cart 服务 | menu 服务、guard | chat、order、前端购物车 |
| guard | menu 服务 | cart、ai |
| ai 层 | menu 服务、cart 服务只读 | chat |
| order 服务 | cart 服务、orders.db | 结算接口 |
| 前端 cart store | 无 | 菜单页、购物车、对话页 |

关键约束：ai 层对 cart 只读，产出动作列表交给 cart 服务执行。ai 层永远不直接改购物车。

## 3. 一次对话点单的数据流

```
用户输入「来个香辣鸡腿堡，两杯可乐」
  → 前端 chat store 打包 message、cart、history
  → POST /api/chat
  → routers/chat.py 校验入参
  → ai/tools.py 拼系统提示，含菜单全文与购物车快照
  → 调用 DeepSeek，拿回 reply 与 actions
  → ai/guard.py 三道闸校验 actions
  → services/cart.py 执行动作，重算金额
  → 返回 reply、actions、全量 cart
  → 前端用返回的 cart 覆盖本地 store
```

金额只在 services/cart.py 出现一次。前端不参与计算，模型不参与计算。

## 4. 接口契约

统一响应：`{ "code": 0, "data": {}, "message": "" }`

### GET /api/menu

返回 `categories` 与 `items`。items 每项含 id、分类、名称、价格、单位、描述、图片、标签、规格定义。

`image` 字段可为空。为空时前端按分类画线稿图标，填了图片地址就自动换成实拍图，不需要改组件。

### POST /api/cart

手动加购与 AI 加购共用的唯一执行入口，见 ADR-0007。

入参：

```json
{
  "cart": [{ "item_id": "c01", "qty": 2, "spec": { "sweet": ["少糖"] } }],
  "actions": [{ "type": "add_item", "item_id": "c01", "qty": 1, "spec": { "addon": ["奶油"] } }]
}
```

出参：

```json
{
  "cart": [{ "key": "c01|addon:奶油|sweet:少糖", "item_id": "c01", "name": "提拉米苏", "unit": "份",
             "qty": 3, "unit_price": 35, "line_total": 105, "spec": { "sweet": ["少糖"], "addon": ["奶油"] } }],
  "totals": { "count": 3, "total": 105 },
  "rejected": [{ "index": 0, "type": "add_item", "message": "菜单里没有 龙虾堡" }],
  "warnings": [{ "index": 0, "type": "add_item", "message": "甜度 需选且只选一项，已改为 标准" }],
  "checkout": false
}
```

客户端只传 item_id、qty、spec 三样，其余字段即使传了也不读。非法动作进 `rejected` 并丢弃，规格被修正的进 `warnings`，两者都不影响其它动作执行。

### POST /api/chat

入参：

```json
{ "message": "来个香辣鸡腿堡", "cart": [], "history": [], "dining": "堂食" }
```

出参：

```json
{
  "reply": "加上了，要不要配杯可乐",
  "actions": [{ "type": "add_item", "item_id": "b01", "qty": 1, "spec": "正常辣" }],
  "cart": [],
  "totals": {},
  "degraded": false
}
```

### POST /api/order

入参：cart、dining、remark。出参：order_no、totals、eta_minutes。

## 5. 数据模型

### 菜单项

```
id        商品唯一标识，前端与模型都用它
cat       所属分类
name      名称
price     基础价，规格与加料加价在此基础上叠加
unit      计价单位
desc      描述，也用于回答顾客提问
image     图片地址，可为空，空则用分类线稿图标
tags      标签，招牌、当季、含坚果之类
specs     规格定义数组，可为空；含单选组与多选组
```

### 购物车行

```
key          规格指纹，同款同规格合并的依据
item_id      商品 id
name         名称，服务端填
unit         计价单位
qty          数量，1 到 99
unit_price   单价，含规格与加料加价，只在 services/cart.py 算
line_total   行小计，等于 unit_price 乘 qty，同样在服务端算
spec         规格对象
```

spec 是对象，不是字符串。键为规格名，值为选中的选项数组，加料可以多选。key 由规格名与选项名排序后拼接，所以选项顺序不同也能合并成同一行。

### 订单

```
order_no, dining, items, totals, remark, created_at
```

## 6. 状态模型

| 状态 | 存放位置 | 生命周期 | 唯一来源 |
|---|---|---|---|
| 购物车 | Pinia cart store | 会话内 | 前端持有，每次动作由服务端返回全量覆盖 |
| 对话历史 | Pinia chat store | 会话内，保留最近 10 轮 | 前端 |
| 菜单 | 前端 menu store + 服务端内存缓存 | 会话内 / 进程级 | menu.json |
| 订单 | SQLite | 持久 | 服务端 |

原则：同一份数据只允许一个真相源。购物车的真相在前端，服务端每轮算完返回全量覆盖，不做增量合并。

## 7. 当前实现状态

| 模块 | 状态 |
|---|---|
| M0 工程骨架 | 已完成 · 2026-12-03 |
| M1 菜单服务 | 已完成 · 2026-12-03 |
| M2 动作协议与购物车 | 已完成 · 2026-12-03 |
| M3 L1 对话点餐 | 未开始 |
| M4 结算下单 | 未开始 |
| M5 L2 多轮改单 | 未开始 |
| M6 L3 模糊配餐 | 未开始 |
| M7 评估 | 未开始 |
| M8 收尾 | 未开始 |

备注：M0 落地前后端骨架与 `/api/health`；M1 落地 `/api/menu`、21 道甜品菜单、菜单页与规格弹层；M2 落地 `/api/cart`、五个动作、三道闸前两道，前端算价的临时文件已删除。早期原型已于 2026-12-03 删除。

## 8. 已知待决

1. SQLite 用原生 sqlite3 还是 SQLModel，等 M4 前定
2. 整模蛋糕的取货时间字段是否进第一版，M4 前定
3. 前端暂无单测框架，M3 引 vitest 时补 spec 工具与 cart store 队列的用例
4. 每次动作一次往返，公网会有延迟，M8 若要上线再考虑乐观更新
5. `checkout` 动作目前只置标记，真正的下单在 M4
