"""菜单服务。进程内缓存，只读，不碰 HTTP 细节。"""

import json
from functools import lru_cache
from pathlib import Path

from app.schemas import Combo, Menu, MenuItem
from app.services import gallery, pricing

MENU_PATH = Path(__file__).resolve().parent.parent / "data" / "menu.json"


@lru_cache(maxsize=1)
def get_menu() -> Menu:
    """读取菜单并校验。文件缺失或结构不合规时直接抛错，不允许带着坏菜单启动。"""
    raw = json.loads(MENU_PATH.read_text(encoding="utf-8"))
    return _fill_images(_fill_combo_prices(Menu.model_validate(raw)))


def _fill_images(menu: Menu) -> Menu:
    """把管理员传过的图合并进菜单。图片映射单独存，见 gallery 模块。

    menu.json 里本来就写了 image 的，映射没覆盖就保留原值。
    """
    items: list[MenuItem] = []
    for item in menu.items:
        url = gallery.image_url(item.id)
        items.append(item.model_copy(update={"image": url}) if url else item)

    combos: list[Combo] = []
    for combo in menu.combos:
        url = gallery.image_url(combo.id)
        combos.append(combo.model_copy(update={"image": url}) if url else combo)

    return menu.model_copy(update={"items": items, "combos": combos})


def reload() -> None:
    """换完图后清缓存，下次请求重建。加锁没必要，重建是幂等的。"""
    get_menu.cache_clear()


def _fill_combo_prices(menu: Menu) -> Menu:
    """套餐的原价与折后价在加载时算一次，不写进 JSON。

    价钱是算出来的，不是配出来的。写进文件就会和商品价脱钩，
    改一次商品价要记得改九个套餐价，迟早漏。
    """
    index = {item.id: item for item in menu.items}
    specs = {item.id: default_spec(item) for item in menu.items}
    combos: list[Combo] = []
    for combo in menu.combos:
        for pick in combo.items:
            if pick.item_id not in index:
                raise ValueError(f"套餐 {combo.id} 引用了不存在的商品 {pick.item_id}")
        list_price = pricing.combo_list_price(combo, index, specs)
        final_price = pricing.combo_final(list_price, menu.combo_discount)
        combos.append(combo.model_copy(update={
            "list_price": list_price,
            "final_price": final_price,
            "saving": round(list_price - final_price, 2),
        }))
    return menu.model_copy(update={"combos": combos})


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


def get_combo(combo_id: str) -> Combo | None:
    for combo in get_menu().combos:
        if combo.id == combo_id:
            return combo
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
