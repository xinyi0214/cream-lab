"""接口数据模型。请求与响应分开定义，见 PROJECT_RULES.md 6.2。"""

from typing import Literal

from pydantic import BaseModel, Field


class SpecOption(BaseModel):
    """规格选项。delta 是相对基础价的加价，单位元。"""

    label: str
    delta: float = 0.0


class SpecGroup(BaseModel):
    """一个规格维度。single 必须恰好选一个，multi 可以选零到 max 个。"""

    key: str
    label: str
    type: Literal["single", "multi"]
    options: list[SpecOption]
    default: str | None = None
    max: int | None = None


class MenuItem(BaseModel):
    id: str
    cat: str
    name: str
    price: float
    unit: str
    desc: str = ""
    image: str | None = None
    tags: list[str] = Field(default_factory=list)
    specs: list[SpecGroup] = Field(default_factory=list)
    # 配方本身的甜感，1 轻 2 中 3 重。与规格里的「甜度」不同：
    # 规格调的是这一份放多少糖，sweet_level 说的是这道甜品天生多甜。
    sweet_level: int = 2


class Category(BaseModel):
    id: str
    name: str
    icon: str
    intro: str = ""


class Menu(BaseModel):
    version: str
    currency: str
    categories: list[Category]
    items: list[MenuItem]


# ---------- 购物车 ----------


class CartLineIn(BaseModel):
    """客户端传来的购物车行。只保留商品、数量、规格，价格一律不收。"""

    item_id: str
    qty: int = 1
    spec: dict[str, list[str]] = Field(default_factory=dict)


class CartAction(BaseModel):
    """五种动作，白名单外的类型在解析阶段就会被拒。"""

    type: Literal["add_item", "set_qty", "remove_item", "clear_cart", "checkout"]
    item_id: str | None = None
    key: str | None = None
    qty: int | None = None
    spec: dict[str, list[str]] | None = None


class CartLine(BaseModel):
    key: str
    item_id: str
    name: str
    unit: str
    qty: int
    unit_price: float
    line_total: float
    spec: dict[str, list[str]]


class CartTotals(BaseModel):
    count: int
    total: float


class CartRequest(BaseModel):
    cart: list[CartLineIn] = Field(default_factory=list)
    actions: list[CartAction] = Field(default_factory=list)


class CartIssue(BaseModel):
    """被丢弃或被修正的动作。index 指在 actions 里的位置，来路不明的记为 -1。"""

    index: int
    type: str
    message: str


class CartResult(BaseModel):
    cart: list[CartLine]
    totals: CartTotals
    rejected: list[CartIssue]
    warnings: list[CartIssue]
    checkout: bool


# ---------- 订单 ----------


class OrderIn(BaseModel):
    """下单入参。和加购一样只收商品、数量、规格，价格一概不收。"""

    cart: list[CartLineIn] = Field(default_factory=list)
    dining: Literal["堂食", "自取"] = "自取"
    remark: str = ""


class OrderLine(BaseModel):
    """下单那一刻的商品快照。菜单改价或下架都不影响已生成的订单。"""

    item_id: str
    name: str
    unit: str
    qty: int
    unit_price: float
    line_total: float
    spec: dict[str, list[str]] = Field(default_factory=dict)


class Order(BaseModel):
    order_no: str
    created_at: str
    dining: str
    remark: str = ""
    count: int
    total: float
    items: list[OrderLine]
    eta_minutes: int = 0


# ---------- 对话 ----------


class ChatTurn(BaseModel):
    """一轮历史。只存文字，不存工具调用，上下文靠购物车快照补足。"""

    role: Literal["user", "assistant"]
    content: str


class Focus(BaseModel):
    """对话焦点：上一轮结束时，注意力停在哪。

    为什么需要它：助手随口一句「好，给你加上了」，下一句「再来一个」就没有锚点了。
    购物车能提供候选集合，但提供不了「刚才在说哪个」，所以把这件事显式存下来。
    前端持有，下轮回传，服务端仍然无状态。见 ADR-0009。
    """

    item_id: str | None = None
    key: str | None = None
    qty: int | None = None


class ChatRequest(BaseModel):
    message: str
    history: list[ChatTurn] = Field(default_factory=list)
    cart: list[CartLineIn] = Field(default_factory=list)
    focus: Focus | None = None


class PlanLineOut(BaseModel):
    """配餐结果里的一行，够前端画卡片就行，不必带上完整规格。"""

    item_id: str
    name: str
    qty: int
    unit: str
    cat: str
    line_total: float


class PlanOut(BaseModel):
    """L3 配餐的结构化结果。

    和 cart 的区别：cart 是「车现在有什么」，plan 是「这一桌是按什么条件配的、
    为什么这么配、还剩多少钱」。前端要展示理由和预算条，光看 cart 不够。
    """

    people: int = 1
    budget: float | None = None
    total: float = 0.0
    count: int = 0
    remaining: float | None = None
    reason: str = ""
    relaxed: bool = False
    # model 表示模型自己挑了合格的一套，planner 表示代码重配过
    source: str = "planner"
    lines: list[PlanLineOut] = Field(default_factory=list)


class ChatResult(BaseModel):
    """reply 是模型说的话，summary 是服务端按执行结果生成的动作摘要。

    价格一律出现在 summary 与 cart 里，不取自模型。
    """

    reply: str
    summary: str = ""
    actions: list[CartAction] = Field(default_factory=list)
    cart: list[CartLine]
    totals: CartTotals
    rejected: list[CartIssue] = Field(default_factory=list)
    warnings: list[CartIssue] = Field(default_factory=list)
    checkout: bool = False
    degraded: bool = False
    model: str = ""
    focus: Focus | None = None
    # 这一轮是 L3 配餐时有值，普通加购改单为 null
    plan: PlanOut | None = None
