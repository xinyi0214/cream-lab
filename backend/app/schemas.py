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
