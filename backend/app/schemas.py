"""接口数据模型。请求与响应分开定义，见 PROJECT_RULES.md 6.2。"""

from typing import Literal

from pydantic import BaseModel, Field, field_validator

# 过敏原枚举。菜单数据里只允许出现这些词，写错一个在启动校验时就会报错，
# 不做「未知过敏原当成没有」的宽容处理，因为那一边是食品安全。
ALLERGENS = (
    "乳制品",
    "蛋",
    "麸质",
    "坚果",
    "花生",
    "大豆",
    "芒果",
    "酒精",
    "肉桂",
    "咖啡因",
    "芝麻",
    "鱼",
    "甲壳类",
)


class SpecOption(BaseModel):
    """规格选项。delta 是相对基础价的加价，单位元。

    kcal_delta 是相对商品基础热量的增减，单位 kcal。单选组里少糖是负数，
    多选组里每一份加料都是正数。一份商品的热量是基础值加所有选中项之和，
    这样规格组合不用逐个枚举，改一个选项的配方只动一处。
    """

    label: str
    delta: float = 0.0
    kcal_delta: float = 0.0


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
    # 英文名只用于展示，参考菜单式的写法，不参与对话与算钱
    name_en: str = ""
    price: float
    unit: str
    desc: str = ""
    image: str | None = None
    # 详情页画廊用的多图，第一张就是 image。没传过多图的商品这里只有一张。
    images: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    specs: list[SpecGroup] = Field(default_factory=list)
    # 配方本身的甜感，1 轻 2 中 3 重。与规格里的「甜度」不同：
    # 规格调的是这一份放多少糖，sweet_level 说的是这道甜品天生多甜。
    sweet_level: int = 2
    # 过敏原是硬约束，用来做服务端过滤，不交给模型判断。
    allergens: list[str] = Field(default_factory=list)
    # 原料文本给人看，不参与任何计算。
    ingredients: str = ""
    # 基础热量，单位 kcal，按一份标准规格算。选中规格的 kcal_delta 另加。
    base_kcal: float = 0.0
    # 上下架。下架的商品不出现在菜单、配餐与可下单列表里，老订单不受影响。
    active: bool = True
    # 默认库存种子，服务首次启动时灌进 stock 表，之后以表为准。
    stock: int = 0

    @field_validator("base_kcal", "stock")
    @classmethod
    def _non_negative(cls, value):
        if value < 0:
            raise ValueError("热量与库存不能是负数")
        return value

    @field_validator("allergens")
    @classmethod
    def _known_allergens(cls, value: list[str]) -> list[str]:
        unknown = [tag for tag in value if tag not in ALLERGENS]
        if unknown:
            raise ValueError(f"未知过敏原 {unknown}，只允许 {list(ALLERGENS)}")
        return value


class MenuItemIn(BaseModel):
    """管理员新增或编辑商品。id 由路径或服务端生成，不从这里收。"""

    cat: str
    name: str
    name_en: str = ""
    price: float = Field(gt=0)
    unit: str = "份"
    desc: str = ""
    tags: list[str] = Field(default_factory=list)
    specs: list[SpecGroup] = Field(default_factory=list)
    sweet_level: int = Field(default=2, ge=1, le=3)
    allergens: list[str] = Field(default_factory=list)
    ingredients: str = ""
    base_kcal: float = Field(default=0.0, ge=0)
    active: bool = True
    stock: int = Field(default=0, ge=0)

    @field_validator("allergens")
    @classmethod
    def _known_allergens(cls, value: list[str]) -> list[str]:
        unknown = [tag for tag in value if tag not in ALLERGENS]
        if unknown:
            raise ValueError(f"未知过敏原 {unknown}")
        return value


class ComboPickIn(BaseModel):
    item_id: str
    qty: int = Field(default=1, ge=1)


class ComboIn(BaseModel):
    """管理员新增或编辑套餐。id 由路径或服务端生成。"""

    name: str
    name_en: str = ""
    desc: str = ""
    tags: list[str] = Field(default_factory=list)
    items: list[ComboPickIn] = Field(default_factory=list)
    image: str | None = None
    active: bool = True


class StockIn(BaseModel):
    """管理员改库存。spec_key 为空改默认行，非空改具体规格行。"""

    qty: int = Field(ge=0)
    spec_key: str = ""


class Category(BaseModel):
    id: str
    name: str
    icon: str
    intro: str = ""


class ComboPick(BaseModel):
    """套餐里的一样东西。qty 是这套餐含几份，顾客另加的份数不算在套餐里。"""

    item_id: str
    qty: int = 1


class Combo(BaseModel):
    """套餐只是菜单上的一个视图，展开后进购物车的仍然是真实商品行。

    套餐本身不进购物车，所以没有价格与规格，只有「哪几样各几份」。
    售价由服务端按 combo_discount 现算，list_price 与 final_price 只用于展示。
    """

    id: str
    name: str
    name_en: str = ""
    desc: str = ""
    tags: list[str] = Field(default_factory=list)
    items: list[ComboPick]
    # 套餐自己的主图，与成员商品图分开。没图时前端显示占位
    image: str | None = None
    # 套餐上下架。下架后不能加购，老订单不受影响。
    active: bool = True
    # 下面三个由 menu 服务在加载时算好，写在 JSON 里也会被覆盖
    list_price: float = 0.0
    final_price: float = 0.0
    saving: float = 0.0


class Menu(BaseModel):
    version: str
    currency: str
    categories: list[Category]
    items: list[MenuItem]
    combos: list[Combo] = Field(default_factory=list)
    # 统一折扣率，所有套餐共用。改这里就是改全部套餐，不给单个套餐开口子。
    combo_discount: float = 0.9


# ---------- 购物车 ----------


class CartLineIn(BaseModel):
    """客户端传来的购物车行。只保留商品、数量、规格，价格一律不收。

    combo_id 表示这一行是某个套餐展开出来的，散套判断要靠它。
    """

    item_id: str
    qty: int = 1
    spec: dict[str, list[str]] = Field(default_factory=dict)
    combo_id: str | None = None


class CartAction(BaseModel):
    """八种动作，白名单外的类型在解析阶段就会被拒。

    add_combo 只收一个套餐 id，展开成哪些商品行由服务端决定，
    避免前端和模型各自展开一遍造成双份真相。
    set_spec 只收要改的那几项，没提到的规格沿用行里现有的值。
    """

    type: Literal[
        "add_item", "set_qty", "remove_item", "clear_cart", "checkout", "add_combo",
        "set_spec", "remove_addon",
    ]
    item_id: str | None = None
    combo_id: str | None = None
    key: str | None = None
    qty: int | None = None
    spec: dict[str, list[str]] | None = None
    # 只给 remove_addon 用。减料要单独一个动作，不能并进 set_spec：
    # 加料在 set_spec 里是并集语义，塞一个「不要可可粉」进去只会被并成还要。
    addons: list[str] | None = None


class CartLine(BaseModel):
    key: str
    item_id: str
    name: str
    unit: str
    qty: int
    unit_price: float
    line_total: float
    spec: dict[str, list[str]]
    combo_id: str | None = None


class CartTotals(BaseModel):
    """subtotal 是原价合计，discount 是套餐优惠，total 是应收。"""

    count: int
    subtotal: float = 0.0
    discount: float = 0.0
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
    combo_id: str | None = None


class Order(BaseModel):
    order_no: str
    created_at: str
    dining: str
    remark: str = ""
    count: int
    subtotal: float = 0.0
    discount: float = 0.0
    total: float
    items: list[OrderLine]
    eta_minutes: int = 0


# ---------- 评价 ----------


class ReviewIn(BaseModel):
    """顾客写评价。凭订单号证明买过，星星必给，文字选填。

    不引入账号体系，理由同后台口令：这是点餐前台，为评价建一套注册登录
    比整个评价功能还重，而 order_no 已经能证明这单确实存在。
    """

    order_no: str
    item_id: str
    rating: int = Field(ge=1, le=5)
    content: str = ""

    @field_validator("content")
    @classmethod
    def _trim_content(cls, value: str) -> str:
        # 前端 maxlength 拦一道，服务端再截一次，防止绕过前端塞长文进库
        return value.strip()[:200]


class ReviewReplyIn(BaseModel):
    """管理员回复。空串表示撤掉回复。"""

    reply: str = ""

    @field_validator("reply")
    @classmethod
    def _trim_reply(cls, value: str) -> str:
        return value.strip()[:200]


class Review(BaseModel):
    """一条评价。images 是评价图，和商品图库分开存，不会混进详情画廊。"""

    id: int
    order_no: str
    item_id: str
    rating: int
    content: str = ""
    images: list[str] = Field(default_factory=list)
    reply: str = ""
    replied_at: str = ""
    created_at: str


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

    combo_id 表示上一轮加的是套餐，焦点是整个套餐而不是展开后的某一行。
    item_id、key 仍然指向展开的第一行，只供删除、改量这类落到单行的话使用。
    """

    item_id: str | None = None
    key: str | None = None
    qty: int | None = None
    combo_id: str | None = None


class ChatRequest(BaseModel):
    message: str
    history: list[ChatTurn] = Field(default_factory=list)
    cart: list[CartLineIn] = Field(default_factory=list)
    focus: Focus | None = None


class PlanRequestIn(BaseModel):
    """只读配餐请求。人数与甜度都会由配餐器再归一化一次，这里只拦明显的坏值。"""

    people: int = Field(default=2, ge=1, le=20)
    budget: float | None = Field(default=None, gt=0)
    sweetness: str = "any"
    avoid_tags: list[str] = Field(default_factory=list)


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
