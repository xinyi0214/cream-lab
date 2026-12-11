# 奶油研究所 · 智能点单

一个会用大白话点甜品的 AI 点单助手。顾客说一句「来份提拉米苏，少糖」，它就把东西加进购物车。

面向 AI 应用方向面试的作品集项目，重点不在界面多复杂，而在**怎么把大模型的不确定性关进笼子里**。

## 现状

三个能力层都已落地，M7 效果评估完成，M8 收尾进行中，前端单测已补。
一句话点单、多轮改单、按人数预算配一桌，三层各有 15 条真模型评测用例，
准确率对比表在 `docs\20-评测报告.md`。前端 39 条单测，后端 125 条。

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
backend\scripts\  评测集与 runner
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
- 跟小奶油说：直接打字，「来一份提拉米苏，两杯冰美式」「把提拉米苏改成三份」「有什么不太甜的」，
  也能说「三个人一百块配一桌」，它会翻成动作并同步购物车。
- 结算：点购物车条右侧的结算按钮，选自取或堂食、填备注，确认后落库并给出单号与出餐时长。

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

## 接口

| 接口 | 用途 |
|---|---|
| `GET /api/health` | 健康检查 |
| `GET /api/menu` | 分类与商品 |
| `POST /api/cart` | 五个动作的统一执行入口，返回全量购物车 |
| `POST /api/chat` | 一句话翻成动作，返回话术、摘要、全量购物车，L3 时另带配餐结果 |
| `POST /api/order` | 结算下单，金额重算，失效行拒单，返回单号与出餐时长 |

## 测试

后端单测：

```bash
cd backend
python -m pytest -q
```

前端单测，只盖逻辑层，不引 jsdom：

```bash
cd frontend
npm test          # 跑一次
npm run test:watch   # 改代码时盯着
```

真模型评测，走的是真实 DeepSeek，不是打桩：

```bash
cd backend
python -m scripts.eval_suite --tag v14          # 三层各 15 条
python -m scripts.eval_suite --layer L1 --limit 3   # 只跑三条，调试用
```

结果写到 `backend\scripts\results\<tag>.json`，含逐条动作、拒绝原因、购物车与话术。
三个历史版本的对比做法见 `docs\20-评测报告.md` 第 1.3 节。

## 设计说明

界面是手绘手账风：米黄纸底、深红线条、淡蓝点缀，全部图标手写 SVG，禁用渐变和投影。

开发过程中遇到的问题、定位步骤与取舍，单独记在 `docs\10-开发过程与取舍.md`，按问题组织，不按时间。
三层准确率与失败归因见 `docs\20-评测报告.md`。

商品图暂时留空，卡片按分类画线稿图标。后期有实拍图时，把图片放进 `frontend\public\`，在 `backend\app\data\menu.json` 对应商品里填 `image` 字段，比如 `"/images/c01.jpg"`，卡片会自动换成实拍图，组件不用改。

为什么这么定，见 `ADR\0005-视觉改为手绘手账风.md` 与 `ADR\0006-角色形象.md`。

## 大规模改动前的注意事项

- 菜单目前全量注入提示词，二十来道菜没问题，上百道要换检索
- 对话历史由前端全量持有，服务端只保留最后 50 条防超窗
- 模型故障时降级到本地规则引擎，只覆盖单轮，`degraded` 会标出来

## 待办

- 商品实拍图，等后期提供
- 录屏脚本与面试讲稿，M8 剩下部分
- 模型自报数量与动作不符的校验，见评测报告 4.2
- 降级路径的规则引擎还不认 L3 说法，断网时配餐不可用
