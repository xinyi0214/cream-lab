"""菜单服务。进程内缓存，只读，不碰 HTTP 细节。"""

import json
import os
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

    多图时第一张作主图，整组写进 images 供详情页画廊用。
    menu.json 里本来就写了 image、映射又没覆盖的，保留原值并当成长度 1 的画廊。
    """
    items: list[MenuItem] = []
    for item in menu.items:
        urls = gallery.images_of(item.id)
        if urls:
            items.append(item.model_copy(update={"image": urls[0], "images": urls}))
        elif item.image:
            items.append(item.model_copy(update={"images": [item.image]}))
        else:
            items.append(item)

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


def save(menu: Menu) -> None:
    """写回菜单文件。先写临时文件再原子替换，写一半崩掉也不会留下半份菜单。

    价格、套餐折后价这类算出来的字段会被 load 时覆盖，存进去也无妨，
    但写之前把它们清掉，文件里只留人工维护的字段，看的人不会被误导。
    """
    payload = menu.model_dump()
    for combo in payload.get("combos", []):
        for field in ("list_price", "final_price", "saving"):
            combo.pop(field, None)
    tmp = MENU_PATH.with_suffix(".json.tmp")
    tmp.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    os.replace(tmp, MENU_PATH)
    reload()
