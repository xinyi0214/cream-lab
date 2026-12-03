# 奶油研究所 · 智能点单

一个会用大白话点甜品的 AI 点单助手。顾客说一句「来份提拉米苏，少糖」，它就把东西加进购物车。

面向 AI 应用方向面试的作品集项目，重点不在界面多复杂，而在**怎么把大模型的不确定性关进笼子里**。

## 现状

M0 工程骨架已完成。前后端能互通，界面跑通手绘手账风。

| 模块 | 状态 |
|---|---|
| M0 工程骨架 | 已完成 |
| M1 菜单服务 | 未开始 |
| M2 动作协议与购物车 | 未开始 |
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

打开 `http://localhost:5173`，页面上的状态条显示「后端在线」就说明链路通了。

## 配置

后端读 `backend\.env`，从 `.env.example` 复制一份：

```bash
cd backend
copy .env.example .env
```

大模型相关配置 M3 才会用到，现在留空也能跑。

## 测试

```bash
cd backend
python -m pytest -q
```

## 设计说明

界面是手绘手账风：米黄纸底、深红线条、淡蓝点缀，全部图标手写 SVG，禁用渐变和投影。角色形象自绘，不搬用商业 IP。

为什么这么定，见 `ADR\0005-视觉改为手绘手账风.md`。

## 待办

- M1 菜单页
- 大模型接入，M3
