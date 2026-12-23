# 奶油研究所 · 智能点单

一个会用自然语言点甜品的 AI 点单助手。顾客说一句「来份提拉米苏，少糖」，它就把东西加进购物车。

## 现状

四个能力层都已落地，M7 效果评估完成，M8 收尾进行中，前端单测已补。
一句话点单、多轮改单、按人数预算配一桌、知识问答，四层各有真模型评测用例，
四层共 89 条，v28 起连续两轮 89/89，分层见 `docs\20-评测报告.md`。前端 134 条测试，后端 415 条，
两侧都进了 CI。

菜单 12 类 45 道，带 5 个套餐、13 个过敏原标签与原料说明。
顾客问菜单以外的事也有答案：35 条知识库覆盖保存与保质期、过敏原、孕妇儿童、咖啡因、退换与开票，
答不上的统一说帮你问店里，不自行编造。
商品支持最多 5 张详情图，管理员在后台随时增删和设主图，顾客点开能横滑看、点开看大图。
点商品图或名字看大图详情，下滑能按人数看推荐搭配，再往下是这个商品的评价。
下单成功可以凭单号评价，星级必选、文字选填、最多带 3 张图，管理员在后台能回复和删除。
菜单顶部有购买榜和好评榜，好评榜满 3 条评价才上榜。

| 模块 | 状态 |
|---|---|
| M0 工程骨架 | 已完成 |
| M1 菜单服务 | 已完成 |
| M2 动作协议与购物车 | 已完成 |
| M3 对话理解 L1 | 已完成 |
| M4 结算下单 | 已完成 |
| M5 L2 多轮改单 | 已完成 |
| M6 L3 模糊需求配餐 | 已完成 |
| M7 效果评估 | 已完成 |
| M8 收尾 | 进行中 |

## 目录

```
frontend\   Vue 3 + Vite，起在 5173
backend\    FastAPI，起在 8000
backend\app\data\menu.json      菜单与套餐，含原料、过敏原、热量、甜度
backend\app\data\knowledge.json 知识库，顾客常见问题的口径，每条带依据
backend\app\data\uploads\   管理员上传的商品图
backend\app\data\uploads\reviews\   顾客评价图，和商品图分开存
backend\scripts\  评测集与 runner，用例在 scripts\cases 的 l1 到 l4
docs\       项目框架、开发过程与取舍、评测报告
ADR\        关键决策记录
PROJECT_RULES.md   开发规范，动手前必读
```

## 怎么跑

需要 Python 3.11 以上、Node 18 以上。

**第一步，装依赖**

```bash
cd backend
python -m pip install -r requirements.txt
```

```bash
cd frontend
npm install
```

**第二步，起后端**

```bash
cd backend
python -m uvicorn app.main:app --reload --port 8000
```

看到 `Uvicorn running on http://127.0.0.1:8000` 就是起来了。
顺带一提，FastAPI 自带接口文档，浏览器打开 `http://127.0.0.1:8000/docs` 能直接调试。

**第三步，起前端**

另开一个终端：

```bash
cd frontend
npm run dev
```

打开 `http://localhost:5173`，能看到甜品菜单就说明链路通了。

顶部可以切「看菜单」和「跟小奶油说」：

- 看菜单：点加号选规格加购，底部出现购物车条，点开能加减与清空。
  顶上是 12 个分类，往下有 5 个套餐，套餐点一下就展开成具体商品进车，可以单独改也可以单独删。
  再往下是商品卡片，支持搜索名字和标签，卖完自动排到最后。
- 看详情：点商品图或名字，主图可以横滑看多张，点开看大图。下滑是评价区和按人数的推荐搭配。
- 评价：下单成功页点「给它打个分」，订单里每样商品一行，打星、写字、最多带 3 张图，想评哪样评哪样。
- 跟小奶油说：直接打字，「来一份提拉米苏，两杯冰美式」「把提拉米苏改成三份」「有什么不太甜的」，
  也能说「三个人一百块配一桌」「来一份单人下午茶」，它会翻成动作并同步购物车。
- 结算：点购物车条右侧的结算按钮，选自取或堂食、填备注，确认后落库并给出单号与出餐时长。
- 后台：浏览器打开 `/admin`，输入 `ADMIN_TOKEN` 进入。
  商品 tab 能新增、编辑、上下架、改热量，点「图片」管理该商品最多 5 张图，能追加、删单张、设主图、全撤。
  套餐 tab 能新增、编辑、上下架和换图，库存 tab 能改默认库存和每个规格的库存，
  评价 tab 能按商品筛选、看评价内容和图、回复和删除。顾客端不带任何管理入口。

规格弹层里的单价也是后端算的：前端不参与任何金额计算，每次动作都把当前购物车与动作发给 `POST /api/cart`，拿回重算后的全量结果。

## 配置

后端读 `backend\.env`，从 `.env.example` 复制一份：

```bash
cd backend
copy .env.example .env
```

**对话功能要填 Key。** 把 `.env` 里的 `LLM_API_KEY` 填上，默认指向 DeepSeek：

```
LLM_BASE_URL=https://api.deepseek.com/v1
LLM_API_KEY=你的 Key
LLM_MODEL=deepseek-chat
```

`.env` 已在 `.gitignore` 里，不会进仓库。不填也能启动，只是对话会走本地兜底规则引擎，结果显示为降级。

**换商品图要填口令。** 同一个 `.env` 里加一行：

```
ADMIN_TOKEN=你自己定的一串
```

留空就是关闭这个入口，后台接口统一返回 4001。口令是共享的，没有按人员区分的权限，
所有写操作都带口令交给服务端再验一次，前端的登录态只决定显不显示界面，不算权限。

图片存 `backend\app\data\uploads\`，映射存 `backend\app\data\images.json`，不进 git。
上传时一律转 webp、长边缩到 1000 像素，几十 KB 的原图通常能压到 10 KB 以内。

## 接口

| 接口 | 用途 |
|---|---|
| `GET /api/health` | 健康检查 |
| `GET /api/menu` | 分类、商品、套餐与折扣率 |
| `POST /api/cart` | 八个动作的统一执行入口，返回全量购物车与优惠 |
| `POST /api/chat` | 一句话翻成动作，返回话术、摘要、全量购物车，L3 时另带配餐结果 |
| `POST /api/plan` | 只读配餐，返回按人数配好的几道菜，不改购物车 |
| `POST /api/order` | 结算下单，金额重算，失效行拒单，返回单号与出餐时长 |
| `GET /api/ranking/purchases` | 购买次数榜，按订单行数统计，只含在架商品 |
| `GET /api/ranking/ratings` | 好评榜，满 3 条评价才上榜，返回平均分与门槛 |
| `GET /api/reviews?item_id=` | 某商品的评价列表，带条数与平均分 |
| `POST /api/reviews` | 凭订单号写评价，星级必选、文字选填 |
| `POST /api/reviews/{review_id}/image` | 给评价加图，最多 3 张 |
| `GET /api/admin/status` | 管理入口是否开启、已上传几张图 |
| `GET /api/admin/menu` | 后台读全量菜单，含下架商品，需口令 |
| `POST /api/admin/item` | 新增商品，需口令 |
| `PUT /api/admin/item/{item_id}` | 编辑商品，图片不受影响，需口令 |
| `PUT /api/admin/item/{item_id}/active` | 商品上下架，下架会连带下架含它的套餐，需口令 |
| `GET /api/admin/stock` | 全部库存行，需口令 |
| `PUT /api/admin/stock/{item_id}` | 改默认库存或指定规格库存，需口令 |
| `POST /api/admin/combo` | 新增套餐，需口令 |
| `PUT /api/admin/combo/{combo_id}` | 编辑套餐，需口令 |
| `PUT /api/admin/combo/{combo_id}/active` | 套餐上下架，需口令 |
| `POST /api/admin/image/{item_id}` | 给商品追加一张图，上限 5 张，需口令 |
| `DELETE /api/admin/image/{item_id}/one` | 删图里的某一张，body 给 url，需口令 |
| `PUT /api/admin/image/{item_id}/primary` | 把某张设成主图，需口令 |
| `DELETE /api/admin/image/{item_id}` | 清空该商品全部图，退回占位图，需口令 |
| `GET /api/admin/reviews` | 后台评价列表，可按 item_id 筛，需口令 |
| `POST /api/admin/reviews/{review_id}/reply` | 回复评价，空串表示撤掉回复，需口令 |
| `DELETE /api/admin/reviews/{review_id}` | 删评价，连带删掉它用过的图，需口令 |

## 测试

后端静态检查与单测：

```bash
cd backend
pip install -r requirements-dev.txt   # 比运行期多一个 ruff
ruff check .                          # 静态检查，配置在 backend/ruff.toml
python -m pytest -q
```

`requirements.txt` 只管运行期，ruff 钉在 `requirements-dev.txt`，部署不用装。

前端静态检查与测试。逻辑测试跑在 node 里，组件渲染测试按文件切换 jsdom：

```bash
cd frontend
npm ci               # 首次，按锁文件装
npm run lint         # eslint，配置在 frontend/eslint.config.js
npm test             # 跑一次，18 个文件 134 条
npm run test:watch   # 改代码时盯着
```

组件测试放在组件旁边，文件头写 `// @vitest-environment jsdom` 单独切环境，
不把全局环境改成 jsdom，免得纯逻辑测试平白变慢。断的是行为：点了按钮抛什么事件、
该显示的字出来没有。快照不做，改一句文案就红一片的测试最后只会被无脑更新。

eslint 只引 js 推荐集加 vue 的 essential，不管属性顺序与缩进那类格式规则，
理由写进 `frontend/eslint.config.js` 顶部：格式统一该交给 Prettier，这里只管会不会出错。

真模型评测，走的是真实 DeepSeek，不是打桩：

```bash
cd backend
python -m scripts.eval_suite --tag v28          # 四层共 89 条
python -m scripts.eval_suite --layer L4         # 只跑知识问答那一层
python -m scripts.eval_suite --layer L1 --limit 3   # 只跑三条，调试用
python -m scripts.eval_suite --layer L2 --case L2-16 # 只跑指定的一条
```

结果写到 `backend\scripts\results\<tag>.json`，含逐条动作、拒绝原因、购物车与话术。
每条结果带 `degraded` 标记，模型连接中断走本地规则引擎的条目要单独统计，
不然接口抖动会被误读成模型退化，见 `docs\20-评测报告.md` 第 8.4 节。
三个历史版本的对比做法见第 1.3 节。

根目录只放整跑，带 `--case` 或 `--limit` 的调试跑自动落到 `results\debug\`，
理由是一条用例常要连跑七八次，全堆在根目录就把整跑淹了。已有的历史调试结果用
`python -m scripts.archive_results` 查看、加 `--apply` 归位，判定看用例数不看文件名。

## CI

push 到 `main` 和提 PR 都跑两条工作流，互不牵连：

| 工作流 | 文件 | 跑什么 |
|---|---|---|
| 测试 | `.github\workflows\tests.yml` | 后端 ruff 与 pytest、前端 eslint 与 vitest，前端顺带 `npm run build` |
| 密钥扫描 | `.github\workflows\secret-scan.yml` | trufflehog 扫全仓库历史，只报验证过的真密钥 |

单测门不读 `.env`、不连 DeepSeek，空配置即可跑通，所以不需要配任何 Secret。
真模型评测故意不进 CI：它要 Key、要花钱，而且接口抖动会让结果在红绿之间跳，
那种抖动只能同版本多跑几轮看分布，不适合当合并门。评测仍是本地手动跑，命令见上一节。

## 设计说明

界面是手绘手账风：米黄纸底、深红线条、淡蓝点缀，全部图标手写 SVG，禁用渐变和投影。

开发过程中遇到的问题、定位步骤与取舍，单独记在 `docs\10-开发过程与取舍.md`，按问题组织，不按时间。
三层准确率与失败归因见 `docs\20-评测报告.md`。

商品图有两种来源。没有实拍图的商品按分类画线稿图标；有图的商品直接显示照片。
一个商品最多 5 张图，第一张是主图，列表卡片用它，详情页用整组做横滑画廊。
图从 `/admin` 后台传，也可以手工把文件放进 `backend\app\data\uploads\`，再在 `images.json` 里
写一条 `"c01": ["/uploads/a.webp", "/uploads/b.webp"]`。老格式的单个字符串也认，读的时候
自动当成长度为 1 的数组，不用手工迁移。菜单加载时把整组合并进 `images`，第一张同时填进
`image`，只用 `image` 的老组件不用改。

评价图单独放在 `backend\app\data\uploads\reviews\`，不进 `images.json`。顾客随手拍的照片
和门店精修图混在一个画廊里，商品的展示效果就废了，所以两者从存储上就分开。

知识库在 `backend\app\data\knowledge.json`，35 条，分门店、保存、人群、配料、售后五组。
每条写「顾客可能怎么问」和「该怎么说」，另带一条 `basis` 说明依据，`basis` 不注入提示词。
改完文件调一次 `knowledge.reload()`，或重启后端即可生效，没有管理界面。
地址、电话、营业时间三条刻意写成以店内公告为准，测试会拦住往答案里塞数字的改动。
知识段拼在菜单之前注入，一次对话固定多花约 1160 token；条目涨到几百条时要换检索，
和菜单过百道换检索是同一笔账。

套餐不是购物车里的一个整体商品，而是展开成真实商品行，每行带 `combo_id`，
所以顾客可以把套餐里的美式单独删掉。删掉之后这套就不成立，那几行按原价算并给一句提示。
要把整套删掉或改份数时动作带 `combo_id`：删单删整套，改量按套数乘每样定义份数改所有行；
只点套餐里的某一样才按那一行办。改套餐里某一样规格或减它的加料用 `set_spec`、`remove_addon`
带 `combo_id` 定位那一行，仍只动那一行；只带 `combo_id` 不点商品名时，套餐里恰好一行支持该规格
或带该加料才落，多行会反问。套餐被拆散后再说「再来一份」，旧的散行也并入整套比例，
缺项补回、多出的削掉，不是另叠一套让比例失衡。

为什么这么定，见 `ADR\0005-视觉改为手绘手账风.md` 与 `ADR\0006-角色形象.md`。

## 大规模改动前的注意事项

- 菜单目前全量注入提示词，45 道已经接近上限，过百道要换检索
- 知识库同样全量注入，35 条约 1160 token，和菜单一起构成 5.8k token 的固定开销；
  条目过百或回答开始变慢时，同样要换检索
- 对话历史由前端全量持有，服务端只保留最后 50 条防超窗
- 模型故障时降级到本地规则引擎，只覆盖单轮，`degraded` 会标出来
- 菜单扩品类会让配餐器的组合数指数上去。主体候选按价格等距抽 12 个，
  所以配餐给的是近似最优解，不是精确解
- 套餐折扣不落状态，每次算合计时按组现算；改动它只要保证“一套里少一样就不成立”这条还成立

## 待办

- 演示录屏脚本与讲解稿，M8 剩下部分
- 模型自报数量与动作不符的校验，见评测报告 4.2
- 降级路径的规则引擎还不认 L3 说法，断网时配餐不可用
- 车里已有东西时，顾客说 直接配、不用问了 仍会先问一句留不留：授权词只认清空与重新配，这一条宁可多问
- 上传的图没有过期清理，删单张和删评价会删对应文件，但磁盘上仍可能留孤儿文件
- 可颂、布丁、三明治等六个新品类的线稿图标只到第二版，还没定稿
- 详情弹层改人数没有防抖，连点会发多次配餐请求
- 套餐还没有多图，只有主图；套餐详情是就地展开成员，没有独立详情页，暂时用不上
- 顾客丢了单号就没法补评，评估过不值得为此加一套账号体系
- 好评榜新店开张期会是空榜，这是门槛机制的正常表现
- 知识库没有管理界面，改完文件要调 reload 或重启
- 门店地址、电话、营业时间以店内公告为准，真实值待补
