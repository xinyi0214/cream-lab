"""菜单服务。进程内缓存，只读，不碰 HTTP 细节。"""

import json
from functools import lru_cache
from pathlib import Path

from app.schemas import Menu, MenuItem

MENU_PATH = Path(__file__).resolve().parent.parent / "data" / "menu.json"


@lru_cache(maxsize=1)
def get_menu() -> Menu:
    """读取菜单并校验。文件缺失或结构不合规时直接抛错，不允许带着坏菜单启动。"""
    raw = json.loads(MENU_PATH.read_text(encoding="utf-8"))
    return Menu.model_validate(raw)


def get_items(cat: str | None = None) -> list[MenuItem]:
    items = get_menu().items
    if cat is None:
        return items
    return [item for item in items if item.cat == cat]


def get_item(item_id: str) -> MenuItem | None:
    for item in get_menu().items:
        if item.id == item_id:
            return item
    return None


def default_spec(item: MenuItem) -> dict[str, list[str]]:
    """取该商品的默认规格。单选组取 default，没写就取第一项；多选组取空数组。"""
    spec: dict[str, list[str]] = {}
    for group in item.specs:
        if group.type == "single":
            chosen = group.default if group.default else group.options[0].label
            spec[group.key] = [chosen]
        else:
            spec[group.key] = []
    return spec


def category_ids() -> set[str]:
    return {c.id for c in get_menu().categories}
