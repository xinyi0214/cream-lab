"""统一评测 runner。一份用例集，能在 v1.2 / v1.3 / v1.4 三个代码时代各跑一遍。

为什么要三年级的适配：三版提示词对应三种能力，v1.2 时代没有 Focus 结构、没有 plan 字段、
菜单里也没有 sweet_level。硬拿同一套代码去跑「旧提示词」，得到的数字是假的。
所以这里不换提示词文本，而是让每版带着自己那时代的代码跑，runner 只负责：
按当前代码具备的字段构造请求，再用声明式断言判结果。

能力不具备的用例不算失败，记为 unsupported，从分母里剔掉。这样对比表里
v1.2 的 L3 是「未覆盖」，而不是「0%」，两者含义完全不同。

用法（在本版 backend 目录下）：
    python -m scripts.eval_suite                 # 三层全跑
    python -m scripts.eval_suite --layer L1      # 只跑一层
    python -m scripts.eval_suite --tag v14       # 结果写 scripts/results/v14.json
    python -m scripts.eval_suite --case L2-03    # 单条调试，写 scripts/results/debug/local.json

整跑与调试分开放：带 --case 或 --limit 的算调试，落 results/debug，
根目录只留整跑，引用时一眼能挑出能当证据的那份。
"""

import argparse
import json
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parent
CASES_DIR = HERE / "cases"
RESULTS_DIR = HERE / "results"

TAG = "local"
TOTAL_SECONDS = 0.0


# ---------- 能力探测 ------------------------------------------------


def _fields(cls) -> dict:
    found = getattr(cls, "model_fields", None)
    if found is None:
        found = getattr(cls, "__fields__", {})
    return found or {}


def probe():
    """当前代码到底具备哪些能力。三个版本跑出来的值不一样，这正是要的。"""
    from app import schemas

    caps = {
        "focus": hasattr(schemas, "Focus") and "focus" in _fields(schemas.ChatRequest),
        "plan": "plan" in _fields(schemas.ChatResult),
        "sweet_level": "sweet_level" in _fields(schemas.MenuItem),
        "pydantic": 2 if hasattr(schemas.ChatRequest, "model_fields") else 1,
    }
    try:
        from app.ai.prompts import PROMPT_VERSION

        caps["prompt"] = PROMPT_VERSION
    except Exception:  # noqa: BLE001
        caps["prompt"] = "?"
    try:
        from app.ai.tools import TOOLS

        names = [t.get("function", {}).get("name") for t in TOOLS]
        caps["tools"] = [n for n in names if n]
    except Exception:  # noqa: BLE001
        caps["tools"] = []
    return caps


# ---------- 请求构造 ------------------------------------------------


def _make_request(message, cart_rows, history, focus_row):
    from app import schemas

    fields = _fields(schemas.ChatRequest)
    kwargs = {"message": message}
    if "history" in fields:
        kwargs["history"] = history
    if "cart" in fields:
        kwargs["cart"] = cart_rows
    if "focus" in fields and focus_row is not None:
        kwargs["focus"] = schemas.Focus(**focus_row)
    return schemas.ChatRequest(**kwargs)


def _cart_rows(cart):
    """把结果里的购物车收窄成入参格式。v1.2 时期字段可能少，按当前 schema 过滤。

    combo_id 必须带上：套餐折扣靠它认，焦点的「再来一份加整套」也靠它判。
    漏掉的话第二轮的购物车会被当成散点，折扣和套餐焦点一起失效。
    """
    from app import schemas

    fields = _fields(schemas.CartLineIn)
    rows = []
    for line in cart:
        data = {"item_id": line.item_id, "qty": line.qty}
        if "spec" in fields:
            data["spec"] = dict(line.spec or {})
        if "combo_id" in fields:
            data["combo_id"] = getattr(line, "combo_id", None)
        rows.append(schemas.CartLineIn(**data))
    return rows


# ---------- 断言 ----------------------------------------------------


def _main_cats() -> tuple:
    """主体口径必须和配餐器一致，否则配出来的可颂、布丁会被判成「没配主食」。

    早先这里写死 cake/tart/mousse 三类，配餐器后来把可颂、布丁、三明治、
    儿童款也算主体，两边就漂了，评测数字低于真实能力。
    """
    from app.services.planner import MAIN_CATS as PLANNER_MAIN_CATS

    return tuple(PLANNER_MAIN_CATS)


def _menu_of(item_id):
    from app.services import menu as menu_service

    return menu_service.get_item(item_id)


def required_caps(expect, layer=None) -> set:
    """这条用例至少要什么能力。either 取交集，任一条分支能跑就算能跑。

    L3 整层强制要求配餐能力：这一层的语义就是「配一桌」。没有 plan 能力的版本
    跑 L3，哪怕是「不该配餐」这种边界用例，它过了也不能说明任何问题，
    所以整层记为未覆盖，而不是让它拉高覆盖率。
    """
    need: set = set()
    if layer == "L3":
        need.add("plan")
    if not isinstance(expect, dict):
        return need
    for key, value in expect.items():
        if key == "either":
            branches = [required_caps(sub) for sub in value]
            common = set.intersection(*branches) if branches else set()
            need |= common
            continue
        if key == "plan" and value == "some":
            need.add("plan")
        elif key.startswith("plan_"):
            need.add("plan")
            if key == "plan_sweet_max":
                need.add("sweet_level")
    return need


def _qty_map(cart) -> dict:
    out: dict = {}
    for line in cart:
        if getattr(line, "qty", 0) <= 0:
            continue
        out[line.item_id] = out.get(line.item_id, 0) + line.qty
    return out


def check(expect, result) -> tuple:
    """返回 (通过与否, 未通过原因列表)。声明式，改用例不用动代码。"""
    if not isinstance(expect, dict):
        return True, []

    cart = list(getattr(result, "cart", None) or [])
    reply = getattr(result, "reply", "") or ""
    actions = list(getattr(result, "actions", None) or [])
    plan = getattr(result, "plan", None)
    qty = _qty_map(cart)
    bad = []

    if "either" in expect:
        subs = [check(sub, result) for sub in expect["either"]]
        if any(ok for ok, _ in subs):
            return True, []
        return False, ["两条分支都没过：" + "；".join(" / ".join(r) for _, r in subs)]

    if "lines" in expect and len(cart) != expect["lines"]:
        bad.append(f"行数应为 {expect['lines']}，实际 {len(cart)}")
    if "lines_min" in expect and len(cart) < expect["lines_min"]:
        bad.append(f"行数至少 {expect['lines_min']}，实际 {len(cart)}")

    for item_id, want in (expect.get("qty") or {}).items():
        got = qty.get(item_id, 0)
        if got != want:
            name = _menu_of(item_id)
            label = name.name if name else item_id
            bad.append(f"{label} 数量应为 {want}，实际 {got}")

    for item_id, groups in (expect.get("spec") or {}).items():
        row = next((line for line in cart if line.item_id == item_id), None)
        if row is None:
            bad.append(f"{item_id} 不在车里，规格无从校验")
            continue
        spec = dict(getattr(row, "spec", None) or {})
        for key, labels in groups.items():
            got = list(spec.get(key) or [])
            for label in labels:
                if label not in got:
                    bad.append(f"{item_id} 的 {key} 应含「{label}」，实际 {got or '空'}")

    # 减料要验「没有了」，只验还留着什么会漏掉「减了但没减掉」
    for item_id, groups in (expect.get("spec_not") or {}).items():
        row = next((line for line in cart if line.item_id == item_id), None)
        if row is None:
            bad.append(f"{item_id} 不在车里，规格无从校验")
            continue
        spec = dict(getattr(row, "spec", None) or {})
        for key, labels in groups.items():
            got = list(spec.get(key) or [])
            for label in labels:
                if label in got:
                    bad.append(f"{item_id} 的 {key} 不该还有「{label}」，实际 {got}")

    if expect.get("plan") == "some" and plan is None:
        bad.append("应该有配餐结果，实际没有")
    if expect.get("plan") == "none" and plan is not None:
        bad.append(f"不该配餐，实际配了一桌（{plan.total} 元）")

    if plan is not None:
        if "plan_total_max" in expect and plan.total > expect["plan_total_max"] + 1e-6:
            bad.append(f"配餐合计 {plan.total} 超预算 {expect['plan_total_max']}")
        if "plan_people" in expect and plan.people != expect["plan_people"]:
            bad.append(f"人数应为 {expect['plan_people']}，实际 {plan.people}")
        lines = list(getattr(plan, "lines", None) or [])
        if "plan_mains_min" in expect:
            mains = sum(
                line.qty for line in lines if (getattr(line, "cat", "") or "") in _main_cats()
            )
            if mains < expect["plan_mains_min"]:
                bad.append(f"主食份数应至少 {expect['plan_mains_min']}，实际 {mains}")
        if "plan_sweet_max" in expect:
            cap = expect["plan_sweet_max"]
            over = [
                line.name
                for line in lines
                if (_menu_of(line.item_id) is not None and _menu_of(line.item_id).sweet_level > cap)
            ]
            if over:
                bad.append(f"甜度不该超过 {cap}，出现 {'、'.join(over)}")
        if "plan_no_tags" in expect:
            banned = set(expect["plan_no_tags"])
            hits = []
            for line in lines:
                item = _menu_of(line.item_id)
                if item is None:
                    continue
                both = banned & set(item.tags or [])
                if both:
                    hits.append(f"{line.name}（{'、'.join(sorted(both))}）")
            if hits:
                bad.append(f"忌口没避开：{'、'.join(hits)}")

    for word in expect.get("reply_has") or []:
        if word not in reply:
            bad.append(f"回复里没有「{word}」")
    if expect.get("reply_any") and not any(w in reply for w in expect["reply_any"]):
        bad.append(f"回复里没有 {'/'.join(expect['reply_any'])} 任何一个")
    if "reply_min_len" in expect and len(reply.strip()) < expect["reply_min_len"]:
        bad.append(f"回复太短：{reply!r}")

    if expect.get("no_actions") and actions:
        bad.append(f"不该有动作，实际 {[a.type for a in actions]}")
    if "discount_min" in expect:
        totals = getattr(result, "totals", None)
        got = getattr(totals, "discount", 0.0) or 0.0
        if got + 1e-9 < expect["discount_min"]:
            bad.append(f"套餐优惠应至少 {expect['discount_min']:g} 元，实际 {got:g}")
    if "checkout" in expect and bool(getattr(result, "checkout", False)) != expect["checkout"]:
        bad.append(f"checkout 应为 {expect['checkout']}")

    return (not bad), bad


# ---------- 单条用例 --------------------------------------------------


def run_case(case, caps) -> dict:
    need = required_caps(case.get("expect", {}), case.get("layer"))
    lacking = sorted(need - {k for k, v in caps.items() if v is True})
    if lacking:
        return {
            "id": case["id"],
            "name": case["name"],
            "status": "unsupported",
            "why": f"本版代码没有 {','.join(lacking)}",
            "seconds": 0.0,
        }

    from app import schemas
    from app.ai import agent

    cart = [schemas.CartLineIn(**row) for row in case.get("initial_cart", [])]
    history = []
    focus_row = case.get("initial_focus")
    last = None
    degraded = False
    started = time.time()
    log = []

    try:
        for say in case["turns"]:
            result = agent.handle(_make_request(say, _cart_rows(cart), list(history), focus_row))
            cart = _cart_rows(result.cart)
            focus_row = None
            focus = getattr(result, "focus", None)
            if focus is not None:
                focus_row = focus.model_dump() if hasattr(focus, "model_dump") else focus.dict()
            history.append(schemas.ChatTurn(role="user", content=say))
            history.append(schemas.ChatTurn(role="assistant", content=result.reply))
            degraded = degraded or bool(getattr(result, "degraded", False))
            last = result
            log.append(
                {
                    "say": say,
                    "reply": result.reply,
                    "actions": [a.model_dump(exclude_none=True) for a in result.actions],
                    "rejected": [i.model_dump() for i in getattr(result, "rejected", [])],
                }
            )
    except Exception as exc:  # noqa: BLE001
        return {
            "id": case["id"],
            "name": case["name"],
            "status": "error",
            "why": f"{type(exc).__name__}: {exc}",
            "trace": traceback.format_exc(limit=3),
            "seconds": round(time.time() - started, 2),
        }

    ok, bad = check(case.get("expect", {}), last)
    plan = getattr(last, "plan", None)
    return {
        "id": case["id"],
        "name": case["name"],
        "status": "pass" if ok else "fail",
        "why": case.get("check", ""),
        "bad": bad,
        "seconds": round(time.time() - started, 2),
        "degraded": degraded,
        "cart": [f"{line.name}×{line.qty}" for line in last.cart],
        "plan_total": None if plan is None else plan.total,
        "plan_source": None if plan is None else getattr(plan, "source", ""),
        "reply": last.reply,
        "turns": log,
    }


# ---------- 主流程 ----------------------------------------------------


def load_cases(layer=None) -> list:
    files = sorted(CASES_DIR.glob("l*.json"))
    cases = []
    for path in files:
        rows = json.loads(path.read_text(encoding="utf-8"))
        for row in rows:
            if layer and row.get("layer") != layer:
                continue
            cases.append(row)
    return cases


def main() -> int:
    global TAG
    parser = argparse.ArgumentParser()
    parser.add_argument("--layer", default=None, help="只跑某一层，L1/L2/L3")
    parser.add_argument("--tag", default="local", help="结果文件名，建议按版本命名，如 v12")
    parser.add_argument("--limit", type=int, default=0, help="每层只跑前 N 条，调试用")
    parser.add_argument("--case", default=None, help="只跑指定 id，多个用逗号分隔，如 L2-03,L2-13")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()

    TAG = args.tag
    caps = probe()
    cases = load_cases(args.layer)
    if args.case:
        # 查一条用例的复现情况时不用把整层都跑一遍，省时间也省模型调用
        wanted = {name.strip() for name in args.case.split(",") if name.strip()}
        cases = [case for case in cases if case["id"] in wanted]
        missing = wanted - {case["id"] for case in cases}
        if missing:
            print(f"没有这些用例：{', '.join(sorted(missing))}")
    if args.limit:
        seen: dict = {}
        picked = []
        for case in cases:
            n = seen.get(case["layer"], 0)
            if n < args.limit:
                picked.append(case)
                seen[case["layer"]] = n + 1
        cases = picked

    print(f"[{TAG}] 提示词 {caps['prompt']} | pydantic {caps['pydantic']}")
    print(f"能力：focus={caps['focus']} plan={caps['plan']} sweet_level={caps['sweet_level']}")
    print(f"工具：{caps['tools'] or '（无）'}")
    print(f"用例：{len(cases)} 条\n")

    results = []
    for case in cases:
        print(f"  跑 {case['id']} {case['name']} ...", end="", flush=True)
        row = run_case(case, caps)
        results.append(row)
        mark = {"pass": "PASS", "fail": "FAIL", "unsupported": "SKIP", "error": "ERR "}[row["status"]]
        print(f"\r  {mark} {row['id']} {case['name']}  {row['seconds']}s" + " " * 20)
        if row["status"] == "fail" and not args.quiet:
            for line in row["bad"]:
                print(f"        × {line}")
        if row["status"] == "error" and not args.quiet:
            print(f"        × {row['why']}")

    # 汇总。层号从用例 id 里现取，加一层 L4 不用再改这里
    layers = sorted({r["id"].split("-")[0] for r in results})
    summary = {}
    for layer in layers:
        rows = [r for r in results if r["id"].startswith(layer)]
        if not rows:
            continue
        passed = sum(1 for r in rows if r["status"] == "pass")
        failed = sum(1 for r in rows if r["status"] == "fail")
        unsupported = sum(1 for r in rows if r["status"] == "unsupported")
        errors = sum(1 for r in rows if r["status"] == "error")
        covered = len(rows) - unsupported
        summary[layer] = {
            "total": len(rows),
            "pass": passed,
            "fail": failed,
            "unsupported": unsupported,
            "error": errors,
            "covered": covered,
            "accuracy": round(passed / covered, 4) if covered else None,
            "coverage": round(covered / len(rows), 4) if rows else None,
            "degraded": sum(1 for r in rows if r.get("degraded")),
            "seconds": round(sum(r["seconds"] for r in rows), 1),
        }

    print("\n" + "=" * 66)
    for layer, row in summary.items():
        acc = "—" if row["accuracy"] is None else f"{row['accuracy'] * 100:.1f}%"
        print(
            f"{layer}  通过 {row['pass']}/{row['covered']}"
            f"（覆盖 {row['covered']}/{row['total']}）  准确率 {acc}"
            f"  降级 {row['degraded']}  用时 {row['seconds']}s"
        )
    print("=" * 66)

    # 单条与限量的跑属于调试留痕，直接进 debug 子目录，别在根目录越堆越多
    out_dir = RESULTS_DIR / "debug" if (args.case or args.limit) else RESULTS_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{TAG}.json"
    out.write_text(
        json.dumps(
            {"tag": TAG, "caps": caps, "summary": summary, "cases": results},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"结果已写入 {out.relative_to(BACKEND)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
