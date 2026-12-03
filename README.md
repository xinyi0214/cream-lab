# 奶油研究所 · 智能点单

一个会用大白话点甜品的 AI 点单助手。顾客说一句「来份提拉米苏，少糖」，它就把东西加进购物车。

面向 AI 应用方向面试的作品集项目，重点不在界面多复杂，而在**怎么把大模型的不确定性关进笼子里**。

## 现状

M2 动作协议与购物车已完成。菜单能取、能选规格、能加购改数量，所有金额由后端算。

| 模块 | 状态 |
|---|---|
| M0 工程骨架 | 已完成 |
| M1 菜单服务 | 已完成 |
| M2 动作协议与购物车 | 已完成 |
| M3 L1 单轮对话点餐 | 未开始 |
| M4 结算下单 | 未开始 |
| M5 L2 多轮改单 | 未开始 |
| M6 L3 模糊需求配餐 | 未开始 |
| M7 效果评估 | 未开始 |
| M8 收尾 | 未开始 |

## 目录

```
frontend\   Vue 3 + Vite，起在 5173
backend\    FastAPI，起在 8000
docs\       项目框架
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

菜单页可以直接点加号，选好规格后加入购物车，底部会出现购物车条，点开能加减与清空。结算按钮是灰的，M4 才做。

规格弹层里的单价也是后端算的：前端不参与任何金额计算，每次动作都把当前购物车与动作发给 `POST /api/cart`，拿回重算后的全量结果。

## 配置

后端读 `backend\.env`，从 `.env.example` 复制一份：

```bash
cd backend
copy .env.example .env
```

大模型相关配置 M3 才会用到，现在留空也能跑。

## 接口

| 接口 | 用途 |
|---|---|
| `GET /api/health` | 健康检查 |
| `GET /api/menu` | 分类与商品 |
| `POST /api/cart` | 五个动作的统一执行入口，返回全量购物车 |

## 测试

```bash
cd backend
python -m pytest -q
```

## 设计说明

界面是手绘手账风：米黄纸底、深红线条、淡蓝点缀，全部图标手写 SVG，禁用渐变和投影。

开发过程中遇到的问题、定位步骤与取舍，单独记在 `docs\10-开发过程与取舍.md`，按问题组织，不按时间。

商品图暂时留空，卡片按分类画线稿图标。后期有实拍图时，把图片放进 `frontend\public\`，在 `backend\app\data\menu.json` 对应商品里填 `image` 字段，比如 `"/images/c01.jpg"`，卡片会自动换成实拍图，组件不用改。

为什么这么定，见 `ADR\0005-视觉改为手绘手账风.md` 与 `ADR\0006-角色形象.md`。

## 待办

- 商品实拍图，等后期提供
- 大模型接入与 L1 单轮点餐，M3
