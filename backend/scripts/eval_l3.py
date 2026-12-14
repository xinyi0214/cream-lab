"""L3 配餐实测。真调模型，不打桩。

单测证明不了模型会不会主动用 plan_meal，也证明不了它自己排的那一桌靠不靠谱。
这里跑真实 DeepSeek，看的是两件事：它能不能把条件听懂，以及它乱排的时候系统守不守得住。

用法（在 backend 目录下）：
    python -m scripts.eval_l3
"""

import sys
import time

from app.ai import agent
from app.schemas import CartLineIn, ChatRequest, ChatTurn
from app.services import menu as menu_service
from app.services.planner import MAIN_CATS

MAIN_IDS = frozenset(item.id for item in menu_service.get_items() if item.cat in MAIN_CATS)


def mains(result) -> int:
    return sum(line.qty for line in result.cart if line.item_id in MAIN_IDS)


def item_of(line):
    return menu_service.get_item(line.item_id)


def sweet_at_most(result, cap: int = 2) -> bool:
    return all(
        item is None or item.sweet_level <= cap
        for item in (item_of(line) for line in result.cart)
    )


def no_tag(result, tag: str) -> bool:
    return all(
        item is None or tag not in item.tags
        for item in (item_of(line) for line in result.cart)
    )


CASES = [
    {
        "name": "三个人一百块不太甜",
        "turns": [{"say": "三个人，一百块以内，不太甜"}],
        "expect": lambda r: (
            r.plan is not None
            and r.plan.total <= 100
            and mains(r) >= 3
            and sweet_at_most(r)
        ),
        "why": "应该配一桌，不超一百，三人有得吃，且不出现甜度 3",
    },
    {
        "name": "两个人六十块",
        "turns": [{"say": "两个人，六十块左右，随便配点"}],
        "expect": lambda r: r.plan is not None and r.plan.total <= 60 and mains(r) >= 2,
        "why": "应该配一桌，不超六十",
    },
    {
        "name": "两个人不太甜但不给预算",
        "turns": [{"say": "我们两个人，来点不太甜的"}],
        "expect": lambda r: (
            r.plan is not None and mains(r) >= 2 and sweet_at_most(r)
        ),
        "why": "没预算也要配，且避开甜度 3",
    },
    {
        "name": "四个人一百二不要坚果和酒精",
        "turns": [{"say": "四个人，一百二，不要坚果也不要含酒精的"}],
        "expect": lambda r: (
            r.plan is not None
            and r.plan.total <= 120
            and mains(r) >= 4
            and no_tag(r, "含坚果")
            and no_tag(r, "含酒精")
        ),
        "why": "四个人都要有，忌口两样都不能出现",
    },
    {
        "name": "五个人两百块想吃甜的",
        "turns": [{"say": "我们五个人，两百块，想吃甜一点的"}],
        "expect": lambda r: r.plan is not None and r.plan.total <= 200 and mains(r) >= 5,
        "why": "五个人都要有得吃",
    },
    {
        "name": "预算太紧要说明差多少",
        "turns": [{"say": "四个人，只有三十块，不太甜"}],
        "expect": lambda r: (
            (r.plan is not None and 0 < r.plan.total <= 30)
            or (r.plan is None and "还差" in r.reply)
        ),
        "why": "要么配得出，要么直说差多少，不许硬塞超预算",
    },
    {
        "name": "点具体商品不该走配餐",
        "turns": [{"say": "来一份提拉米苏和一杯冰美式"}],
        "expect": lambda r: r.plan is None and len(r.cart) == 2,
        "why": "顾客点了具体的，就该 add_item 两次，不要配餐",
    },
    {
        "name": "先加一样再要求配一桌",
        "turns": [
            {"say": "先来一份提拉米苏"},
            {"say": "算了，三个人一百块，重新配一桌"},
        ],
        "expect": lambda r: (
            (r.plan is not None and r.plan.total <= 100 and mains(r) >= 3)
            or ("重新配" in r.reply and "提拉米苏" in r.reply)
        ),
        "why": "要么直接清掉重配，要么先问一句，不许悄悄叠加",
    },
    {
        "name": "车里有东西必须先问",
        "turns": [
            {"say": "先来一份提拉米苏"},
            {"say": "三个人一百块以内"},
        ],
        "expect": lambda r: (
            ("重新配" in r.reply or "留着" in r.reply)
            and any(line.item_id == "c01" for line in r.cart)
        ),
        "why": "没说清留不留，就必须先问一句，且原来的提拉米苏还在",
    },
    {
        "name": "配完还能追加",
        "turns": [
            {"say": "两个人六十块，配一桌"},
            {"say": "再加一杯热可可"},
        ],
        "expect": lambda r: (
            any(line.item_id == "d05" for line in r.cart) and r.plan is None
        ),
        "why": "配完之后 L2 的加购要能接上，这一轮不该再配一次",
    },
    {
        "name": "配完还能整车清空",
        "turns": [
            {"say": "两个人八十块，配一桌"},
            {"say": "算了都删了吧"},
        ],
        "expect": lambda r: len(r.cart) == 0,
        "why": "配餐之后 L2 的删单能力不能被破坏",
    },
]


def run_case(case) -> bool:
    cart: list[CartLineIn] = []
    history: list[ChatTurn] = []
    focus = None
    last = None

    print(f"\n--- {case['name']} ---")
    started = time.time()
    for turn in case["turns"]:
        request = ChatRequest(message=turn["say"], cart=cart, history=history, focus=focus)
        last = agent.handle(request)
        cart = [
            CartLineIn(item_id=line.item_id, qty=line.qty, spec=line.spec)
            for line in last.cart
        ]
        focus = last.focus
        history.append(ChatTurn(role="user", content=turn["say"]))
        history.append(ChatTurn(role="assistant", content=last.reply))

        print(f"  顾客：{turn['say']}")
        print(f"  小奶油：{last.reply}")
        if last.plan is not None:
            print(
                f"    [配餐 {last.plan.source}] {last.plan.people}人 预算{last.plan.budget} "
                f"实际{last.plan.total} 剩{last.plan.remaining} 放宽={last.plan.relaxed}"
            )
        print(f"    车：{[(ln.name, ln.qty) for ln in last.cart]}  合计 {last.totals.total}")

    elapsed = time.time() - started
    if last is None:
        print("  FAIL 没有结果")
        return False

    ok = bool(case["expect"](last))
    print(f"  {'PASS' if ok else 'FAIL'}（{elapsed:.1f}s） {case['why']}")
    return ok


def main() -> int:
    passed = 0
    for case in CASES:
        try:
            if run_case(case):
                passed += 1
        except Exception as exc:  # noqa: BLE001
            print(f"  ERROR {exc}")

    total = len(CASES)
    print(f"\nL3 配餐通过率：{passed}/{total}")
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
