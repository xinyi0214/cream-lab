# ARCHITECTURE.md · 智能点餐

> 描述架构现状。每完成一个模块更新一次。设计意图见 `docs/00-项目框架.md`，规范见 `PROJECT_RULES.md`。

版本 v1.0 · 2026-12-11 · 当前状态：M8 进行中，菜单 12 类 45 道并带套餐，商品详情弹层与只读配餐已落地

---

## 1. 整体结构

四层，自上而下单向依赖：

```
┌─────────────────────────────────────────────┐
│  Vue 3 前端                                  │
│  菜单浏览 / 对话窗口 / 购物车 / 结算弹层        │
│  管理员换图（口令进管理模式）                   │
│  状态：Pinia  cart store、chat store、admin    │
└───────────────────┬─────────────────────────┘
                    │ HTTP + JSON
┌───────────────────▼─────────────────────────┐
│  FastAPI 接口层                              │
│  routers/menu.py  routers/cart.py            │
│  routers/chat.py  routers/order.py           │
│  routers/admin.py 图片上传与重置               │
└───────────────────┬─────────────────────────┘
                    │ 函数调用
┌───────────────────▼─────────────────────────┐
│  业务与 AI 层                                │
│  services/cart.py    金额计算与购物车执行      │
│  services/pricing.py 单价、取整、套餐折扣      │
│  services/guard.py   动作校验，三道闸前两道     │
│  services/planner.py 配餐器                   │
│  services/gallery.py 图片落盘与映射表          │
│  services/order.py   订单生成                 │
│  ai/agent.py         对话编排，动作归一与守门   │
│  ai/prompts.py       提示词，含菜单与购物车快照  │
│  ai/tools.py         六个工具定义与动作解析     │
│  ai/llm.py           模型调用，超时重试        │
│  ai/fallback.py      本地规则兜底与评测基线     │
└───────────────────┬─────────────────────────┘
                    │
┌───────────────────▼─────────────────────────┐
│  数据层                                      │
│  data/menu.json     菜单与套餐                │
│  data/orders.db     订单                     │
│  data/uploads/      上传的商品图               │
│  data/images.json   图片映射表                │
└─────────────────────────────────────────────┘
```

依赖只允许向下。routers 不写业务，ai 不碰数据库，前端不直读 json。

## 2. 模块依赖

| 模块 | 依赖 | 被谁依赖 |
|---|---|---|
| menu 服务 | menu.json、images.json | chat、order、前端菜单页 |
| pricing | menu 服务 | cart、planner |
| cart 服务 | menu 服务、pricing、guard | chat、order、前端购物车 |
| guard | menu 服务 | cart、ai |
| planner | menu 服务、pricing | ai/agent |
| gallery | 无 | admin 路由、menu 服务 |
| ai 层 | menu 服务、cart 服务只读、llm | chat |
| llm | 无 | ai/agent |
| fallback | menu 服务 | ai/agent |
| order 服务 | cart 服务、orders.db | 结算接口 |
| 前端 cart store | 无 | 菜单页、购物车、对话页 |
| 前端 admin store | 无 | 菜单页 |

关键约束：ai 层对 cart 只读，产出动作列表交给 cart 服务执行。ai 层永远不直接改购物车。
校验不在 ai 层另写一份，`services/guard.py` 是唯一实现，ai 层只是调用方。
金额也不在 cart 里散落，单价与折扣取整统一收在 `services/pricing.py`，cart 只做行的合并与动作执行。

## 3. 一次对话点单的数据流

```
用户输入「来一份提拉米苏，两杯冰美式」
  → 前端 chat store 打包 message、cart、history
  → POST /api/chat
  → ai/agent.py 先把 cart 过一遍 cart 服务，得到带指纹的购物车快照
  → ai/prompts.py 拼系统提示，含菜单全文与购物车快照
  → ai/llm.py 调 DeepSeek，拿回 tool_calls 或正文 JSON
  → ai/tools.py 两种路径都解析成动作列表
  → ai/agent.py 白名单过滤 + 商品存在性校验，不合规的转成 rejected
  → ai/grounding.py 原话对照：加购的那一样必须在顾客原话里点得到；顾客在问就只答不加
  → ai/focus.py 指代对齐：纯指代句的加购落到焦点那一行，商品、规格、话术一起换；
    焦点是套餐时改成加整套，原话点名别的套餐则按原话
  → ai/addon.py 去掉：单选组回默认值、多选组按标签认组减掉；模型拿并集动作说去掉时翻成减法、话术一起换
  → ai/wipe.py 整车清空核对：原话没说清空或重新配，整批动作丢弃并改问留不留
  → services/cart.py 执行动作，重算金额
  → 返回 reply、summary、actions、全量 cart
  → 前端用返回的 cart 覆盖本地 store
```

金额只在 services/cart.py 出现一次。前端不参与计算，模型不参与计算。
`summary` 由服务端按执行结果生成，界面上所有数字都来自它，不取自模型的话术。

模型不可用时，`ai/llm.py` 抛 `LLMError`，`ai/agent.py` 转 `ai/fallback.py` 的规则引擎，
结果标 `degraded: true`。见 ADR-0008。

## 4. 接口契约

统一响应：`{ "code": 0, "data": {}, "message": "" }`

### GET /api/menu

返回 `categories`、`items`、`combos` 与 `combo_discount`。
items 每项含 id、分类、名称、价格、单位、描述、图片、标签、规格定义、过敏原标签、原料文本。

`image` 字段可为空。为空时前端按分类画线稿图标，填了图片地址就自动换成实拍图，不需要改组件。
图片地址由 `services/menu.py` 在加载时合并 `data/images.json` 得到，上传的文件放在 `data/uploads/`，
由 FastAPI 挂到 `/uploads` 静态目录。

`combos` 每项含 id、名称、描述、标签、成员与三个价格字段：

```json
{
  "id": "cb1", "name": "单人下午茶",
  "items": [{ "item_id": "c01", "name": "提拉米苏", "qty": 1, "unit": "份", "unit_price": 32 }],
  "list_price": 56, "final_price": 50, "saving": 6
}
```

`list_price` 是成员原价相加，`final_price` 是按 `combo_discount` 折后向下取整到元的结果。
两者只用于展示，真正算钱在 `services/cart.py` 按组现算，见第 5 节购物车行。

### POST /api/cart

手动加购与 AI 加购共用的唯一执行入口，见 ADR-0007。

入参：

```json
{
  "cart": [{ "item_id": "c01", "qty": 2, "spec": { "sweet": ["少糖"] } }],
  "actions": [
    { "type": "add_item", "item_id": "c01", "qty": 1, "spec": { "addon": ["奶油"] } },
    { "type": "add_combo", "combo_id": "cb1" }
  ]
}
```

出参：

```json
{
  "cart": [{ "key": "c01|-|addon:奶油|sweet:少糖", "item_id": "c01", "name": "提拉米苏", "unit": "份",
             "qty": 3, "unit_price": 35, "line_total": 105,
             "spec": { "sweet": ["少糖"], "addon": ["奶油"] }, "combo_id": null }],
  "totals": { "count": 3, "subtotal": 105, "discount": 0, "total": 105 },
  "rejected": [{ "index": 0, "type": "add_item", "message": "菜单里没有 龙虾堡" }],
  "warnings": [{ "index": 0, "type": "add_item", "message": "甜度 需选且只选一项，已改为 标准" }],
  "checkout": false
}
```

客户端只传 item_id、qty、spec、combo_id 四样，其余字段即使传了也不读。非法动作进 `rejected` 并丢弃，规格被修正的进 `warnings`，两者都不影响其它动作执行。

`add_combo` 是唯一一个不吃规格的动作，它把套餐展开成若干条真实商品行，
每行带同一个 `combo_id`。展开后就是普通行，可以单独改数量、单独删。
一套里少了一样，这套自动不成立，那几行按原价计，`warnings` 里追加一句“XX 已经拆开了”。
套餐已经被拆散时再 `add_combo`，不会只叠一套：现有行先按定义归位成整套（缺失按默认规格补、
多出削掉），再按“旧散行算 1 套 + 新 1 套”的目标套数重建，整套重新成立、折扣随之恢复。

`remove_item` 和 `set_qty` 也收 `combo_id`：只给 `combo_id`、不带 `key` 或 `item_id` 时，才分别删掉整套、
或把整套改成 N 套（每行数量按菜单里该套餐的 `pick.qty × 套数` 重算，不是全改成 N）；`set_qty` 传 0 等同整套删。
同时带 `key` 或 `item_id` 时归一化会去掉 `combo_id`，按单行办。
改整套份数按套餐定义凑齐整套：之前被拆散时缺失的商品按默认规格补回来，同商品超出目标的份数减掉，
套餐重新成立，折扣自动恢复。不传 `combo_id` 仍只动由 `key` 或 `item_id` 指定的单行；
只删/只改套餐里某一样时就走单行。

`set_spec` 和 `remove_addon` 也收 `combo_id`，但只作为行定位条件：只在指定套餐展开的行里找，仍只改那一行，
不是给整套每一样都改规格或减料。只带 `combo_id`、没点商品名时，套餐里恰好一行支持这个规格或带这个加料才落它，
多行都有会拒绝并反问；同时给 `key` 或 `item_id` 时也只在同套餐行里找，不串到相邻的单点同名商品。

### POST /api/chat

入参：

```json
{
  "message": "再来一个",
  "cart": [{ "item_id": "c01", "qty": 1, "spec": { "sweet": ["标准"] } }],
  "history": [{ "role": "user", "content": "你好" }, { "role": "assistant", "content": "想吃点什么？" }],
  "focus": { "item_id": "c01", "key": "c01|-|addon:|sweet:标准", "qty": 1 }
}
```

`history` 是之前所有轮次，前端持有全部历史，服务端只保留最后 50 条防超窗。见 ADR-0008。

`focus` 是上一轮结束时对话注意力所在，前端持有并每轮回传，首轮传 null。它只用来解指代，不参与算钱。见 ADR-0009。
上一轮加的是套餐时多带一个 `combo_id`，焦点记的是整套；item_id 与 key 仍指第一行供单行改单用。
顾客说「再来一份」时加的是整套；删单与改量按 `combo_id` 操作后焦点仍记着这个套餐，整套删光也保留 id。
套餐被拆散后「再来一份」仍发 `add_combo`，由服务端把旧散行一并并入整套比例。
只点套餐里的某一样（例如「拿铁不要了」）时按那一行的指纹办，焦点回到单行；
改这一样的规格或减它的加料也一样，按套餐行定位后焦点仍记那一单行，不记整套。

出参：

```json
{
  "reply": "提拉米苏加了一份。",
  "summary": "提拉米苏×2、冰美式×2，共 4 件 ¥100.00",
  "actions": [{ "type": "add_item", "item_id": "c01", "qty": 1, "spec": null }],
  "cart": [{ "key": "c01|-|addon:|sweet:标准", "item_id": "c01", "name": "提拉米苏", "unit": "份",
             "qty": 2, "unit_price": 32, "line_total": 64, "spec": { "sweet": ["标准"], "addon": [] },
             "combo_id": null }],
  "totals": { "count": 2, "subtotal": 64, "discount": 0, "total": 64 },
  "rejected": [{ "index": 0, "type": "add_item", "message": "菜单里没有 龙虾堡" }],
  "warnings": [],
  "checkout": false,
  "degraded": false,
  "model": "deepseek-chat",
  "focus": { "item_id": "c01", "key": "c01|-|addon:|sweet:标准", "qty": 1 }
}
```

`reply` 是模型说的话，`summary` 是服务端按执行结果生成的动作摘要。
客户端不得从 `reply` 里解析金额，所有数字以 `summary` 与 `cart` 为准。

`reply` 由服务端做两道把关，不再原样透传模型输出：

- 动了购物车就必须点出商品名，模型不说则服务端按动作生成一句替换，理由是这句话是下一轮指代的锚点；
- 动作列表为空却在声称已完成，视为幻觉动作，先用规则引擎补一次，补不出来就换成诚实的追问。

### L3 配餐

顾客只给条件不给商品时，模型调用 `plan_meal`，只填条件：

```json
{ "people": 3, "budget": 100, "sweetness": "low",
  "avoid_tags": ["含坚果"], "replace_existing": false,
  "picks": [{ "item_id": "c03", "qty": 1 }] }
```

`picks` 可选，是模型自己想的方案。服务端拿它跑一遍购物车服务算真实总价，再查四条：
商品有效、不超预算、人均至少一份主体、忌口与甜度没破。全过才采用，否则 `services/planner.py` 重配。

配餐时出参多一个 `plan`：

```json
{
  "plan": {
    "people": 3, "budget": 100, "total": 94, "count": 4, "remaining": 6,
    "reason": "按 3 人配了 3 份主体，1 杯饮品，一共 94 元，预算还剩 6 元。",
    "relaxed": false, "source": "planner",
    "lines": [{ "item_id": "c03", "name": "抹茶卷", "qty": 1, "unit": "份", "cat": "cake", "line_total": 28 }]
  }
}
```

`source` 为 `model` 表示模型给的方案被采用，`planner` 表示代码配的或重配的。
两条安全规则：车里有东西且未传 `replace_existing=true` 时不动车，回一句问话；
严格甜度配不出来时放宽一档并置 `relaxed=true`，但忌口从不放宽。见 ADR-0011。

### POST /api/order

入参：

```json
{
  "cart": [{ "item_id": "c01", "qty": 2, "spec": { "sweet": ["少糖"], "addon": [] } }],
  "dining": "自取",
  "remark": "多给一张纸巾"
}
```

`dining` 只认堂食与自取，缺省自取。和加购一样只收商品、数量、规格，价格一概不收。

出参：

```json
{
  "order_no": "CY202612030001",
  "created_at": "2026-12-03T16:45:00",
  "dining": "自取",
  "remark": "多给一张纸巾",
  "count": 2,
  "subtotal": 64,
  "discount": 0,
  "total": 64,
  "items": [{ "item_id": "c01", "name": "提拉米苏", "unit": "份", "qty": 2,
              "unit_price": 32, "line_total": 64, "spec": { "sweet": ["少糖"], "addon": [] },
              "combo_id": null }],
  "eta_minutes": 6
}
```

三条硬规矩：

- 金额由 cart 服务重算，订单服务只收结果，算价仍然只有一处；
- 购物车里有失效商品时返回 1001 并拒单，不像加购那样丢掉脏行继续；
- 订单存商品快照，不存菜单引用，菜单改价下架不影响历史订单。

单号格式 `CY` 加八位日期加四位当日流水，等宽所以字典序即时间序。
撞号靠主键唯一约束兜，上层重试三次。出餐时长按件数算，一件三分钟，五到四十分钟封顶。

订单表加 `subtotal` 与 `discount` 两列，老库靠 `_migrate()` 补列，
历史上 `subtotal` 为 0 的行在启动时回填成 `total`，不丢老单。

### 管理接口

三个端点，全部走同一道口令校验，口令来自环境变量 `ADMIN_TOKEN`：

| 端点 | 用途 |
|---|---|
| `GET /api/admin/status` | 查入口是否开启、已上传几张图。前端用它决定显不显示管理按钮 |
| `POST /api/admin/image/{item_id}` | 上传或替换商品图，multipart，字段名 `file` |
| `DELETE /api/admin/image/{item_id}` | 删掉已上传的图，退回线稿图标 |

口令留空时三个端点一律返回 4001“管理员入口未开启”，入口等于不存在。
这是默认安全：开发机不配环境变量，写接口就不在外部可见的面上。
口令错误返回 4002，文件不合规返回 4003，`item_id` 既不是商品也不是套餐返回 1001。

上传走的处理链：校验后缀与像素数、转 webp quality 82、长边缩到 1000、
按 `{item_id}-{毫秒时间戳}.webp` 落盘、写 `images.json`、清菜单服务缓存。
最后一步不能漏，否则接口返回 200、文件在磁盘上、界面就是不变。

落盘位置是 `app/data/uploads/`，跟 `menu.json` 同一个目录，因为映射表是菜单的覆盖层，
两者必须同源读到。订单库在另一处 `backend/data/orders.db`，它是运行期数据库，
不该混进代码包目录。两处都不进 git。

## 5. 数据模型

### 菜单项

```
id        商品唯一标识，前端与模型都用它
cat       所属分类，12 类之一
name      名称
price     基础价，规格与加料加价在此基础上叠加
unit      计价单位
desc      描述，也用于回答顾客提问
image     图片地址，可为空，空则用分类线稿图标；有上传图时由 images.json 合并进来
tags      标签，招牌、当季之类，也参与忌口匹配
allergens 过敏原标签数组，只能取 ALLERGENS 里 13 个固定值之一，pydantic 启动时校验
ingredients 原料文本，给顾客看的一段话
specs     规格定义数组，可为空；含单选组与多选组
sweet_level 配方本身的甜感，1 轻 2 中 3 重，默认 2；配餐按它筛「不太甜」
```

`allergens` 与 `ingredients` 并存，回答的不是同一个问题：标签回答“我能不能吃”，
要能参与集合计算；文本回答“里面到底有什么”，要能解释。合成一个字段两头都不好用。
45 道里有 3 道气泡水类没标，界面显示“未标注过敏原”而不是“无过敏原”，
这两句话在顾客眼里的分量完全不同。

`sweet_level` 和规格里的「甜度」是两件事。规格调的是这一份放多少糖，
`sweet_level` 说的是这道甜品天生多甜，是配餐器唯一可比较的甜感依据。见 ADR-0011。

### 套餐

```
id, name, desc, tags, items[{ item_id, qty }]
list_price   成员原价相加，服务端算
final_price  按 combo_discount 折后向下取整到元
saving       list_price 减 final_price
```

套餐不是购物车实体，只是菜单视图。`POST /api/cart` 的 `add_combo` 把它展开成真实行，
每行带 `combo_id`。三个价格字段只用于展示，真正算钱在 `services/cart.py` 按组现算。

### 购物车行

```
key          规格指纹，三段 item_id|combo_id|spec，同款合并的依据
item_id      商品 id
combo_id     这条行来自哪个套餐，单点行是 null；删整套/改整套份数/拆散后再来一份按它定位，set_spec/remove_addon 用它把操作限定在套餐行
name         名称，服务端填
unit         计价单位
qty          数量，1 到 99
unit_price   单价，含规格与加料加价，只在 services/pricing.py 算
line_total   行小计，等于 unit_price 乘 qty，同样在服务端算
spec         规格对象
```

spec 是对象，不是字符串。键为规格名，值为选中的选项数组，加料可以多选。
key 由三段拼接：商品 id、套餐 id 或 `-`、规格名与选项名排序后的字符串。
中间段不能省，否则顾客单点的拿铁和套餐里的拿铁会合并成一行，删的时候分不开。

合计分三个数：`subtotal` 是原价合计，`discount` 是套餐优惠，`total` 是应收。
折扣每次现算，不落状态：

- 按 `item_id` 匹配，不看规格，选了燕麦奶还是这套里的拿铁；
- 只给单价最低的那几份打折，一套里 1 杯拿铁点 3 杯，多出来的按原价；
- 同套餐点两份都打折，先算最多几套再取份数；
- 折后 `floor(value + 1e-9)` 向下取整到元，防浮点尾巴。

一套里少一样就不成立，那几行按原价计，`warnings` 追加一句提示。
所以散套不需要撤销逻辑，输入就是全部真相。

### 订单

```
order_no, dining, items, count, subtotal, discount, total, remark, created_at
```

## 6. 状态模型

| 状态 | 存放位置 | 生命周期 | 唯一来源 |
|---|---|---|---|
| 购物车 | Pinia cart store | 会话内 | 前端持有，每次动作由服务端返回全量覆盖 |
| 对话历史 | Pinia chat store | 会话内，全部保留；服务端只取最后 50 条 | 前端 |
| 菜单 | 前端 menu store + 服务端内存缓存 | 会话内 / 进程级 | menu.json 加 images.json |
| 管理态 | Pinia admin store，令牌在 sessionStorage | 会话内，刷新页面用令牌自动恢复 | 前端 |
| 订单 | SQLite | 持久 | 服务端 |

原则：同一份数据只允许一个真相源。购物车的真相在前端，服务端每轮算完返回全量覆盖，不做增量合并。
管理口令只存在前端 sessionStorage，服务端每次请求现场比对，不签发会话。

## 7. 当前实现状态

| 模块 | 状态 |
|---|---|
| M0 工程骨架 | 已完成 · 2026-12-03 |
| M1 菜单服务 | 已完成 · 2026-12-03 |
| M2 动作协议与购物车 | 已完成 · 2026-12-03 |
| M3 对话理解 L1 | 已完成 · 2026-12-03 |
| M4 结算下单 | 已完成 · 2026-12-03 |
| M5 L2 多轮改单 | 已完成 · 2026-12-03 |
| M6 L3 模糊配餐 | 已完成 · 2026-12-11 |
| M7 效果评估 | 已完成 · 2026-12-11 |
| M8 收尾 | 进行中 · 2026-12-11 |

备注：M0 落地前后端骨架与 `/api/health`；M1 落地 `/api/menu`、21 道甜品菜单、菜单页与规格弹层；M2 落地 `/api/cart`、五个动作、三道闸前两道，前端算价的临时文件已删除；M3 落地 `/api/chat`、提示词、五个工具、双通道解析、本地兜底与对话面板；M4 落地 orders 服务、SQLite 落库、单号规则、`POST /api/order` 与前端结算层；M5 落地焦点状态、提示词 1.3、话术与动作一致性兜底、规则引擎指代，以及 `scripts/eval_l2.py` 真模型评测，11 条用例连续三轮全过；M6 落地 `services/planner.py` 配餐器、菜单 `sweet_level`、`plan_meal` 工具、picks 四道校验、`PlanCard` 配餐卡与 `scripts/eval_l3.py`，11 条用例连续两轮全过。M7 把三层评测集重建成 15 + 15 + 15 条，判定改声明式 JSON，新增 `scripts/eval_suite.py` 统一 runner，用 git worktree 隔离 v1.2 / v1.3 / v1.4 三个提交分别实跑，缺能力的版本记未覆盖而非 0%，结果与失败归因写在 `docs/20-评测报告.md`。M8 已补前端 vitest 44 条与管理员图片上传入口（前端测试此后扩到 18 个文件 134 条，见第 8 节第 3 条）。菜单在 M8 期间从 6 类 21 道扩到 12 类 45 道，新增 5 个套餐、13 个过敏原枚举与原料文本，套餐折扣落在 `services/pricing.py`，图片落在 `data/uploads` 与 `data/images.json`。早期原型已于 2026-12-03 删除。

## 8. 已知待决

1. SQLite 选型已定为标准库 sqlite3，不引 ORM，见 M4。订单表只有一张，ORM 的收益抵不过多一层依赖
2. 整模蛋糕的取货时间字段仍未进模型，M4 跳过了，等真正需要预约时再加
3. 前端测试已补到 18 个文件 134 条：逻辑测试之外，6 个交互组件有 43 条渲染测试。
   渲染测试引了 jsdom 与 `@vue/test-utils`，环境不全局切，组件 spec 文件头写
   `// @vitest-environment jsdom` 单独声明，12 个纯逻辑文件仍跑 node。
   断的是行为不是快照，理由与取舍见 docs 第 32 节（第 11.1 节的旧结论已被它取代）。
   余下 9 个组件是纯展示块与后台面板，可断的行为少，按需再补；样式与间距仍靠截图核对
4. 每次动作一次往返，公网会有延迟，M8 若要上线再考虑乐观更新
5. `checkout` 动作目前只置标记并回话，真正建单走 `POST /api/order`，由前端结算层触发
6. 模型的自然语言回复里偶尔自己带价格，目前只靠提示词约束，没有做后处理过滤。
   界面上的金额一律取 `summary` 与 `cart`，话术里的数字不参与展示，但也没有被拦掉
7. 推荐克制原则（12.4）仍未实现，M7 评估后决定不做。L3 只在顾客开口时触发，不主动推荐。
   理由是主动推荐会打断顾客，而现有评测集里没有一条「顾客不说话」的用例，做了也没有验证手段，
   与其加一个测不了的功能，不如把已有的三层测透
8. 提示词目前全量注入 45 道菜的菜单，菜单再过百道要换检索。45 是这套全量注入的上限附近
9. 焦点只记一个对象，顾客一次指两个东西时仍要追问；规则引擎的指代词表是穷举的，换品类要重配
10. 下单没有幂等键，网络抖动后重复点确认会生成两张单，要补 client 请求号
11. 没有查单接口与订单历史页，单号只在结果页出现一次
12. 配餐器按价格与甜度打分，不看同品类是否扎堆。三个人都配到抹茶类时不会扣分，口味偏单一
13. 饮品默认按人数一半配，三人只配一杯时偏少；预算紧时为了保主体只能牺牲饮品，目前仅靠话术提示
14. 模型真机上几乎不填 `picks`，这条通道只有单测覆盖，还没有真实采用的记录
15. 降级路径的规则引擎不认「三个人一百块」，断网时 L3 不可用，会退化成听不懂
16. 管理员口令是共享的，无法追溯是谁换的图。要审计得上账号体系，一个人维护的菜单不值得
17. 上传的图没有过期清理，换一张旧文件不会删，`data/uploads` 会一直长。
    影响是磁盘，不是正确性，留到有部署需求时再做
18. 配餐器主体按价格等距抽 12 个以控住组合数，最优解从精确降级为近似，
    被跳过的都是价格相邻的同类项，实际影响未做对照测量


## 新增：详情弹层与只读配餐入口

`DetailSheet.vue` 看大图与全套说明，调 `POST /api/plan` 出推荐搭配。
`ProductCard.vue` 的图与标题是详情入口，加号仍走 `SpecSheet.vue` 的规格弹层。
两条路互斥，打开详情时关掉规格，打开规格时关掉详情。

`POST /api/plan` 和对话里的配餐是同一个 planner，但入口不同：
对话那条会替换购物车，因为顾客说了「配一桌」；
这条只读，只返回配餐结果，因为弹层里只是看看。
`backend/tests/test_plan.py` 里有一条专门守「不返回 cart 与 actions」。

数据层新增的 `images.json` 现在有 50 条映射，45 商品加 5 套餐。
图片来自 Pexels 的 41 张与小红书的 9 张，后者只适合本地演示，见 README 待办。
