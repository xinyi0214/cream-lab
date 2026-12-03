"""L2 多轮改单实测。真调模型，不是打桩。

为什么要有这个脚本：单测只能证明「上下文喂对了」，证明不了模型能不能用对。
L2 的通过率只能真跑出来，这也是 M7 评测的第一个数字来源。

用法（在 backend 目录下）：
    python -m scripts.eval_l2

输出每条用例的通过与否、实际购物车、模型原话，最后给总通过率。
"""

import sys
import time

from app.ai import agent
from app.schemas import CartLineIn, ChatRequest, ChatTurn, Focus


def qty_of(cart, item_id: str) -> int:
    return sum(line.qty for line in cart if line.item_id == item_id)


def total_lines(cart) -> int:
    return len(cart)


def spec_of(cart, item_id: str) -> dict:
    for line in cart:
        if line.item_id == item_id:
            return line.spec
    return {}


def has(cart, item_id: str) -> bool:
    return any(line.item_id == item_id for line in cart)


# 每条用例是一串回合。除最后一回合外不校验，最后一回合给 expect。
CASES = [
    {
        "name": "同款再来一个",
        "turns": [
            {"say": "来一份提拉米苏"},
            {"say": "再来一个", "expect": lambda c: qty_of(c, "c01") == 2, "why": "提拉米苏应变成 2 份"},
        ],
    },
    {
        "name": "指代改量",
        "turns": [
            {"say": "一份提拉米苏"},
            {"say": "那个改成两份", "expect": lambda c: qty_of(c, "c01") == 2, "why": "提拉米苏应为 2 份"},
        ],
    },
    {
        "name": "焦点跟着最后一单走",
        "turns": [
            {"say": "一份提拉米苏"},
            {"say": "再来一杯冰美式"},
            {"say": "再来一个", "expect": lambda c: qty_of(c, "d01") == 2 and qty_of(c, "c01") == 1, "why": "应该复制冰美式"},
        ],
    },
    {
        "name": "指代删单",
        "turns": [
            {"say": "一份提拉米苏，一杯冰美式"},
            {"say": "冰美式不要了", "expect": lambda c: not has(c, "d01") and has(c, "c01"), "why": "只剩提拉米苏"},
        ],
    },
    {
        "name": "指代不明必须追问",
        # 顾客从菜单页手加了两件再切到对话，没有对话焦点，这才叫真歧义
        "initial_cart": [
            {"item_id": "c01", "qty": 1, "spec": {"sweet": ["标准"], "addon": []}},
            {"item_id": "d01", "qty": 1, "spec": {"temp": ["冰"], "size": ["中杯"]}},
        ],
        "turns": [
            {"say": "那个不要了", "expect": lambda c: total_lines(c) == 2, "why": "没有焦点时不许自己删，两行都要在"},
        ],
    },
    {
        "name": "同款复制保留规格",
        "turns": [
            {"say": "一份提拉米苏，少糖"},
            {"say": "再来一个", "expect": lambda c: qty_of(c, "c01") == 2 and "少糖" in spec_of(c, "c01").get("sweet", []), "why": "应该还是少糖"},
        ],
    },
    {
        "name": "推荐后指代",
        "turns": [
            {"say": "有什么不甜的吗"},
            {"say": "就要你说的第一个", "expect": lambda c: total_lines(c) == 1, "why": "应加入刚才推荐里的一个"},
        ],
    },
    {
        "name": "改量到一",
        "turns": [
            {"say": "两杯拿铁"},
            {"say": "改成一杯", "expect": lambda c: qty_of(c, "d02") == 1, "why": "拿铁应为 1 杯"},
        ],
    },
    {
        "name": "空车说再来一个",
        "turns": [
            {"say": "再来一个", "expect": lambda c: total_lines(c) == 0, "why": "不该凭空加东西"},
        ],
    },
    {
        "name": "整车清空",
        "turns": [
            {"say": "一份提拉米苏，一杯冰美式"},
            {"say": "都删了吧", "expect": lambda c: total_lines(c) == 0, "why": "应该清空"},
        ],
    },
    {
        "name": "话术要带商品名",
        "turns": [
            {
                "say": "一份提拉米苏",
                "expect": lambda c: True,
                "expect_reply": lambda text: "提拉米苏" in text,
                "why": "动了购物车就必须把商品名说出来，下一句指代全靠它",
            }
        ],
    },
]


def run_case(case) -> dict:
    cart: list[CartLineIn] = [CartLineIn(**row) for row in case.get("initial_cart", [])]
    history: list[ChatTurn] = []
    focus: Focus | None = Focus(**case["initial_focus"]) if case.get("initial_focus") else None
    last = None
    turns_log = []
    started = time.time()

    for turn in case["turns"]:
        result = agent.handle(ChatRequest(message=turn["say"], history=list(history), cart=list(cart), focus=focus))
        cart = [CartLineIn(item_id=line.item_id, qty=line.qty, spec=line.spec) for line in result.cart]
        focus = result.focus
        history.append(ChatTurn(role="user", content=turn["say"]))
        history.append(ChatTurn(role="assistant", content=result.reply))
        last = result
        turns_log.append(
            {
                "say": turn["say"],
                "reply": result.reply,
                "actions": [a.model_dump() for a in result.actions],
                "degraded": result.degraded,
            }
        )

    last_turn = case["turns"][-1]
    ok = bool(last and last_turn.get("expect") and last_turn["expect"](last.cart))
    if ok and last_turn.get("expect_reply"):
        ok = bool(last_turn["expect_reply"](last.reply))
    return {
        "name": case["name"],
        "ok": ok,
        "why": case["turns"][-1].get("why", ""),
        "cart": [f"{line.name}×{line.qty}" for line in last.cart] if last else [],
        "turns": turns_log,
        "degraded": any(t["degraded"] for t in turns_log),
        "seconds": round(time.time() - started, 2),
    }


def main() -> int:
    results = []
    for case in CASES:
        print(f"跑：{case['name']} ...", flush=True)
        results.append(run_case(case))

    print("\n" + "=" * 72)
    passed = 0
    for row in results:
        mark = "PASS" if row["ok"] else "FAIL"
        if row["ok"]:
            passed += 1
        flag = " [降级]" if row["degraded"] else ""
        print(f"{mark}  {row['name']}{flag}  {row['seconds']}s")
        if not row["ok"]:
            print(f"      期望：{row['why']}")
            print(f"      实际购物车：{'、'.join(row['cart']) or '（空）'}")
            for turn in row["turns"]:
                print(f"      顾客：{turn['say']}")
                print(f"      小奶油：{turn['reply']}")
                if turn["actions"]:
                    print(f"      动作：{turn['actions']}")

    total = len(results)
    print("=" * 72)
    print(f"L2 通过率：{passed}/{total} = {passed / total * 100:.1f}%")
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
