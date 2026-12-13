"""给菜单补基础热量、规格热量增减和库存种子。

一次性迁移脚本，跑完写在 menu.json 里。按商品 id 与规格 label 查表，
不按分类猜：同一分类里整模蛋糕和切件的热量差一个量级，猜必错。
重复跑是幂等的，已经填过的字段不会被覆盖，方便以后补新商品时重跑。
"""

import json
from pathlib import Path

MENU = Path(__file__).resolve().parents[1] / "app" / "data" / "menu.json"

# 基础热量，单位 kcal，按一份标准规格估。整模按整只算。
KCAL = {
    "c01": 480, "c02": 510, "c03": 430, "c04": 460, "c05": 390,
    "t01": 210, "t02": 330, "t03": 380,
    "i01": 200, "i02": 210, "i03": 240,
    "m01": 320, "m02": 360, "m03": 300,
    "d01": 5, "d02": 150, "d03": 170, "d04": 60, "d05": 220,
    "w01": 2400, "w02": 3600,
    "b01": 270, "b02": 330, "b03": 320, "b04": 310,
    "p01": 190, "p02": 180, "p03": 210, "p04": 250,
    "s01": 350, "s02": 320, "s03": 340, "s04": 390,
    "e01": 110, "e02": 120, "e03": 100, "e04": 130,
    "g01": 120, "g02": 110, "g03": 130, "g04": 150,
    "n01": 140, "n02": 150, "n03": 170, "n04": 160,
}

# 规格热量增减。键是规格 key 加 label，值为 kcal。
# 甜度按糖量递减，全糖是基准 0；加料按热量密度给正值；温度与切法不改热量。
SPEC_KCAL = {
    ("sweet", "全糖"): 0, ("sweet", "标准"): 0,
    ("sweet", "半糖"): -35, ("sweet", "少糖"): -60,
    ("sweet", "无糖"): -90, ("sweet", "不加糖"): -90,
    ("sweet", "不另外加糖"): -90,
    ("addon", "奶油"): 90, ("addon", "巧克力酱"): 80,
    ("addon", "焦糖酱"): 70, ("addon", "果酱"): 45,
    ("addon", "红豆"): 60, ("addon", "坚果碎"): 55,
    ("addon", "巧克力碎"): 60, ("addon", "可可粉"): 20,
    ("addon", "棉花糖"): 45, ("addon", "肉桂粉"): 5,
    ("addon", "草莓"): 25, ("addon", "蛋白霜"): 40,
    ("addon", "黄油"): 70,
    ("size", "大杯"): 80, ("size", "中杯"): 0,
    ("size", "单球"): 0, ("size", "双球"): 100,
    ("pack", "装筒"): 30, ("pack", "装杯"): 0,
    ("milk", "全脂奶"): 0, ("milk", "脱脂奶"): -35,
    ("milk", "燕麦奶"): 25,
    ("flavor", "青提"): 10, ("flavor", "柠檬"): 0,
    # 温度、切法、装饰不改配方，显式写 0，漏配的规格会被上面的检查拦下
    ("temp", "冰"): 0, ("temp", "热"): 0, ("temp", "去冰"): 0,
    ("temp", "加热"): 0, ("temp", "常温"): 0,
    ("temp", "冷藏"): 0, ("temp", "现烤"): 0,
    ("cut", "不切"): 0, ("cut", "对半切"): 0,
    ("deco", "生日牌"): 0, ("deco", "蜡烛"): 0,
}

# 库存种子。按品类给保守值，整模与曲奇罐少，饮品与冰淇淋多。
STOCK_BY_CAT = {
    "cake": 8, "tart": 12, "ice": 20, "mousse": 8,
    "drink": 30, "whole": 3, "bake": 15, "pudding": 12,
    "savory": 10, "tea": 24, "cookie": 18, "kids": 12,
}


def main() -> None:
    data = json.loads(MENU.read_text(encoding="utf-8"))
    missing_kcal: list[str] = []
    missing_spec: list[tuple[str, str, str]] = []

    for item in data["items"]:
        item_id = item["id"]
        if not item.get("base_kcal"):
            if item_id not in KCAL:
                missing_kcal.append(item_id)
                continue
            item["base_kcal"] = KCAL[item_id]
        item.setdefault("active", True)
        item.setdefault("stock", STOCK_BY_CAT.get(item["cat"], 10))

        for group in item.get("specs", []):
            for option in group["options"]:
                if "kcal_delta" in option:
                    continue
                key = (group["key"], option["label"])
                if key not in SPEC_KCAL:
                    missing_spec.append((item_id, *key))
                    continue
                option["kcal_delta"] = SPEC_KCAL[key]

    for combo in data.get("combos", []):
        combo.setdefault("active", True)

    if missing_kcal or missing_spec:
        print("有规格没配热量，先补齐再跑：")
        for item_id in missing_kcal:
            print("  商品", item_id)
        for row in missing_spec:
            print("  规格", row)
        raise SystemExit(1)

    MENU.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"补完 {len(data['items'])} 个商品与 {len(data.get('combos', []))} 个套餐")


if __name__ == "__main__":
    main()
