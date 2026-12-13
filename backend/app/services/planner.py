"""L3 配餐器：把人数、预算、口味偏好翻译成一桌具体的甜品。

职责划分很清楚：模型负责听懂顾客说了什么，这里负责算。分开的理由有两条，
一是预算必须绝对不超，而模型算数不可靠；二是配餐结果要能复现、能单测，
顾客问「上次那套挺好的，再配一遍」时得配出同一桌。

见 ADR-0011。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from itertools import combinations_with_replacement
from math import ceil

from app.schemas import Menu, MenuItem

# 能当「每人一份」的主体。可颂、布丁、三明治、儿童款都算，
# 只是 9 元的蛋挞和 16 元的小熊布丁会在打分时被压价，不会因为便宜就占满一桌。
MAIN_CATS = ("cake", "tart", "mousse", "bake", "pudding", "savory", "kids")
ICE_CAT = "ice"
DRINK_CATS = ("drink", "tea")
# 整模蛋糕单价远超人均预算且要预订；饼干是伴手礼，按盒卖，不适合配一桌
EXCLUDED_CATS = ("whole", "cookie")

# 枚举规模上限，超过这个人数改用贪心，避免组合爆炸
ENUM_MAX_PEOPLE = 5
# 单个商品最多几份，防止三个人配六份同一款
MAX_SAME_ITEM = 3
# 每个数量档位保留几个候选，太多了白算
OPTION_KEEP = 3
# 主体候选上限。菜单扩到 45 个之后主体有 27 个，五人的组合数从 3003 涨到 16 万，
# 一次配餐要跑两分多钟，只能先抽样再做组合
MAIN_KEEP = 12

SWEET_TARGET = {"low": 1, "normal": 2, "high": 3}

# 甜度偏离的代价。往甜偏比往淡偏更难接受，所以惩罚更重
SWEET_PENALTY = {
    1: {1: 0.0, 2: 1.4, 3: 4.2},
    2: {1: 0.8, 2: 0.0, 3: 0.8},
    3: {1: 1.6, 2: 0.4, 3: 0.0},
}


@dataclass
class PlanRequest:
    people: int = 1
    budget: float | None = None
    sweetness: str = "any"
    avoid_tags: tuple[str, ...] = ()
    note: str = ""


@dataclass
class PlanLine:
    item_id: str
    name: str
    unit: str
    cat: str
    qty: int
    unit_price: float
    line_total: float
    sweet_level: int
    spec: dict[str, list[str]] = field(default_factory=dict)


@dataclass
class PlanResult:
    lines: list[PlanLine] = field(default_factory=list)
    total: float = 0.0
    count: int = 0
    remaining: float | None = None
    feasible: bool = True
    reason: str = ""
    breakdown: dict[str, int] = field(default_factory=dict)
    # 设了硬预算却配不出来时，还差多少
    shortfall: float = 0.0
    # 配餐器是否用了贪心降级
    greedy: bool = False
    # 顾客说了不太甜，但预算太紧只好放宽
    relaxed_sweetness: bool = False


# ---------- 对外入口 ----------

# 同一句话连说两次、或者演示时反复点同一组参数，没必要重算。
# 键里带菜单版本与条目数，菜单一改缓存自动失效。
_CACHE: dict[tuple, PlanResult] = {}
_CACHE_LIMIT = 64


def plan(request: PlanRequest, menu: Menu) -> PlanResult:
    # 下架商品不参与配餐。缓存键带在架 id，否则只改上下架、条目数不变时会命中旧结果。
    live = tuple(item.id for item in menu.items if item.active)
    key = (
        request.people,
        request.budget,
        request.sweetness,
        tuple(request.avoid_tags or ()),
        menu.version,
        live,
    )
    hit = _CACHE.get(key)
    if hit is not None:
        return hit

    available = menu.model_copy(update={"items": [item for item in menu.items if item.active]})
    result = _compute(request, available)
    if len(_CACHE) >= _CACHE_LIMIT:
        _CACHE.clear()
    _CACHE[key] = result
    return result


def _compute(request: PlanRequest, menu: Menu) -> PlanResult:
    req = _normalize(request)

    strict = _candidates(req, menu, strict_sweet=True)
    found = _search(req, strict)
    relaxed = False

    # 严格按甜度配不出来时放宽一档。与其说「配不出来」，不如给一桌偏甜的
    # 并讲清楚，顾客还能自己删掉换别的。
    if found is None:
        loose = _candidates(req, menu, strict_sweet=False)
        if len(loose) > len(strict):
            found = _search(req, loose)
            relaxed = found is not None

    if found is None:
        return _infeasible(req, _candidates(req, menu, strict_sweet=False))

    items, greedy = found
    return _build(items, req, greedy=greedy, relaxed=relaxed)


def cheapest_possible(request: PlanRequest, menu: Menu) -> float:
    """满足人数要求的最低花费，用来在配不出来时说清差多少。"""
    req = _normalize(request)
    pool = _candidates(req, menu, strict_sweet=False)
    mains = [item for item in pool if item.cat in MAIN_CATS]
    if not mains:
        return 0.0
    return round(min(item.price for item in mains) * req.people, 2)


# ---------- 候选与枚举 ----------


def _normalize(request: PlanRequest) -> PlanRequest:
    people = request.people if request.people and request.people > 0 else 1
    people = min(people, 20)
    budget = request.budget if request.budget and request.budget > 0 else None
    sweetness = request.sweetness if request.sweetness in SWEET_TARGET else "any"
    avoid = tuple(tag for tag in (request.avoid_tags or ()) if tag)
    return PlanRequest(
        people=people,
        budget=budget,
        sweetness=sweetness,
        avoid_tags=avoid,
        note=request.note or "",
    )


def _avoided(item: MenuItem, avoid: tuple[str, ...]) -> bool:
    """这一样能不能吃。tags 与 allergens 都看，带不带「含」字都认。

    模型可能照旧说法填「含坚果」，也可能直接填「坚果」，
    两种都得命中，否则避让会静默失效，而这是最不该失效的一处。
    """
    for raw in avoid:
        tag = raw.strip()
        if not tag:
            continue
        bare = tag[1:] if tag.startswith("含") else tag
        if tag in item.tags or tag in item.allergens or bare in item.allergens:
            return True
    return False


def _candidates(req: PlanRequest, menu: Menu, strict_sweet: bool) -> list[MenuItem]:
    out = []
    for item in menu.items:
        if item.cat in EXCLUDED_CATS:
            continue
        if _avoided(item, req.avoid_tags):
            continue
        if strict_sweet and req.sweetness == "low" and item.sweet_level >= 3:
            continue
        out.append(item)
    return out


def _sample_mains(mains: list[MenuItem]) -> list[MenuItem]:
    """主体候选太多时按价格等距抽一部分出来做组合。

    为什么不直接截断取便宜的：四人两百块那种单子，主体就得配贵一点的，
    只留便宜货会让整桌显得寒酸。等距抽样保留从低到高的完整价格跨度，
    每个价位都有代表，预算档次不同的单子都能配得出来。
    """
    if len(mains) <= MAIN_KEEP:
        return mains
    rows = sorted(mains, key=lambda item: item.price)
    step = len(rows) / MAIN_KEEP
    return [rows[int(index * step)] for index in range(MAIN_KEEP)]


def _search(req: PlanRequest, pool: list[MenuItem]) -> tuple[tuple[MenuItem, ...], bool] | None:
    mains = _sample_mains([item for item in pool if item.cat in MAIN_CATS])
    ices = [item for item in pool if item.cat == ICE_CAT]
    drinks = [item for item in pool if item.cat in DRINK_CATS]

    if not mains:
        return None

    if req.people > ENUM_MAX_PEOPLE:
        greedy = _greedy(mains, ices, drinks, req)
        return (greedy[1], True) if greedy else None

    # 饮品与冰淇淋先按数量档位预选，主体循环里只做组合，不再全枚举。
    # 联合枚举能多拿几分，但慢十倍，不值。
    max_cups = max(1, ceil(req.people / 2)) + 1
    drink_opts = _options(drinks, max_cups, req)
    ice_opts = _options(ices, 2, req)

    best: tuple[float, tuple[MenuItem, ...]] | None = None
    for main_combo in _combos(mains, req.people):
        base = sum(item.price for item in main_combo)
        if req.budget is not None and base > req.budget:
            continue
        for extra in _extra_combos(drink_opts, ice_opts):
            total = base + sum(item.price for item in extra)
            if req.budget is not None and total > req.budget:
                continue
            items = main_combo + extra
            score = _score(items, req, total)
            if best is None or score > best[0]:
                best = (score, items)

    return (best[1], False) if best else None


def _combos(pool: list[MenuItem], count: int):
    """允许同一款点多份，但每款不超过 MAX_SAME_ITEM。"""
    if count <= 0:
        yield ()
        return
    for combo in combinations_with_replacement(pool, count):
        if _max_repeat(combo) > MAX_SAME_ITEM:
            continue
        yield combo


def _max_repeat(combo: tuple[MenuItem, ...]) -> int:
    seen: dict[str, int] = {}
    top = 0
    for item in combo:
        seen[item.id] = seen.get(item.id, 0) + 1
        top = max(top, seen[item.id])
    return top


def _options(
    pool: list[MenuItem],
    max_count: int,
    req: PlanRequest,
) -> dict[int, list[tuple[MenuItem, ...]]]:
    """对每个数量档位挑出综合代价最低的几组。"""
    target = SWEET_TARGET.get(req.sweetness)
    out: dict[int, list[tuple[MenuItem, ...]]] = {}
    for count in range(0, max_count + 1):
        if not pool:
            out[count] = [()]
            continue
        ranked = []
        for combo in _combos(pool, count):
            cost = sum(item.price for item in combo)
            pen = sum(SWEET_PENALTY[target].get(item.sweet_level, 0) for item in combo) if target else 0.0
            ranked.append((cost + pen * 6, cost, combo))
        ranked.sort(key=lambda row: row[0])
        out[count] = [row[2] for row in ranked[:OPTION_KEEP]]
    return out


def _extra_combos(
    drink_opts: dict[int, list[tuple[MenuItem, ...]]],
    ice_opts: dict[int, list[tuple[MenuItem, ...]]],
):
    for drinks in drink_opts.values():
        for ices in ice_opts.values():
            for drink_combo in drinks:
                for ice_combo in ices:
                    yield drink_combo + ice_combo


def _greedy(
    mains: list[MenuItem],
    ices: list[MenuItem],
    drinks: list[MenuItem],
    req: PlanRequest,
) -> tuple[float, tuple[MenuItem, ...]] | None:
    """人数超过枚举上限时的兜底。

    这里不追求最优，只求配得出来且不超预算。关键是最后一轮要把余量花掉，
    否则六个人两百块只配一百五，顾客会觉得系统没尽力。
    """
    target = SWEET_TARGET.get(req.sweetness)

    def pref(item: MenuItem) -> float:
        pen = SWEET_PENALTY[target].get(item.sweet_level, 0) if target else 0.0
        return item.price * (1 + pen * 0.3)

    budget = req.budget
    chosen: list[MenuItem] = []
    total = 0.0

    def take(item: MenuItem) -> bool:
        nonlocal total
        if budget is not None and total + item.price > budget:
            return False
        chosen.append(item)
        total += item.price
        return True

    # 一、主体，每人一份，尽量挑不同的
    for item in sorted(mains, key=pref):
        if len(chosen) >= req.people:
            break
        take(item)
    if len(chosen) < req.people:
        return None

    # 二、饮品补到人数的一半
    need_cups = max(1, ceil(req.people / 2))
    for item in sorted(drinks, key=pref):
        if need_cups <= 0:
            break
        if take(item):
            need_cups -= 1

    # 三、冰淇淋最多两份
    for item in sorted(ices, key=pref):
        if sum(1 for i in chosen if i.cat == ICE_CAT) >= 2:
            break
        take(item)

    # 四、余量继续花，从贵的往下加，加到加不动为止
    for pool, cats, cap in ((drinks, DRINK_CATS, req.people), (ices, (ICE_CAT,), 3)):
        if not pool:
            continue
        have = sum(1 for i in chosen if i.cat in cats)
        for item in sorted(pool, key=lambda i: -i.price):
            if have >= cap:
                break
            if take(item):
                have += 1

    return (_score(tuple(chosen), req, total), tuple(chosen))


# ---------- 打分 ----------


def _score(items: tuple[MenuItem, ...], req: PlanRequest, total: float) -> float:
    score = 0.0

    # 商品越丰富越好，同款多份不算多样性还要倒扣。
    # 三个人三份一样的挞，账面上满足了人数，实际上不像给人配的一桌。
    uniq = len({item.id for item in items})
    dup = len(items) - uniq
    score += uniq * 2.2
    score -= dup * 2.0

    # 主体全是薄点心时扣分。9 元的蛋挞当三人主餐，撑不住场面，
    # 但预算真紧的时候也只能这样，所以这里只扣分不禁止。
    mains = [item for item in items if item.cat in MAIN_CATS]
    if mains and sum(item.price for item in mains) / len(mains) < 15:
        score -= 3.0

    # 甜度契合
    target = SWEET_TARGET.get(req.sweetness)
    if target:
        for item in items:
            score -= SWEET_PENALTY[target].get(item.sweet_level, 0)

    # 饮品覆盖面：几个人至少要有几个人一半的杯子，共用着喝
    cups = sum(1 for item in items if item.cat in DRINK_CATS)
    want = max(1, ceil(req.people / 2))
    if cups < want:
        score -= (want - cups) * 2.6
    elif cups > req.people:
        score -= (cups - req.people) * 1.4

    # 冰淇淋是加分项，最多算两份
    scoops = sum(1 for item in items if item.cat == ICE_CAT)
    score += min(scoops, 2) * 1.1

    # 件数克制。没给预算时尤其要管住，否则两个人能配出一百五，
    # 看着丰盛，实际吃不完。人均两件出头是上限。
    soft_cap = req.people * 1.8
    if len(items) > soft_cap:
        score -= (len(items) - soft_cap) * 2.2

    # 预算利用率：花太少显得寒酸，贴太紧没有余量。
    # 顾客没给预算时用内部参考价兜底，人均 45，不硬限但超太多要扣分。
    if req.budget:
        ratio = total / req.budget
        if ratio < 0.45:
            score -= (0.45 - ratio) * 8
        elif ratio > 0.97:
            score -= (ratio - 0.97) * 6
    else:
        ratio = total / (req.people * 45)
        if ratio > 1.1:
            score -= (ratio - 1.1) * 8

    return score


# ---------- 结果组装 ----------


def _build(
    items: tuple[MenuItem, ...],
    req: PlanRequest,
    greedy: bool,
    relaxed: bool,
) -> PlanResult:
    counts: dict[str, int] = {}
    by_id: dict[str, MenuItem] = {}
    for item in items:
        counts[item.id] = counts.get(item.id, 0) + 1
        by_id[item.id] = item

    # 按品类排序，主食在前甜品在后，输出稳定
    order = {cat: idx for idx, cat in enumerate(MAIN_CATS + (ICE_CAT,) + DRINK_CATS)}
    ordered_ids = sorted(counts, key=lambda i: (order.get(by_id[i].cat, 9), by_id[i].price))

    lines = []
    for item_id in ordered_ids:
        item = by_id[item_id]
        qty = counts[item_id]
        lines.append(
            PlanLine(
                item_id=item.id,
                name=item.name,
                unit=item.unit,
                cat=item.cat,
                qty=qty,
                unit_price=item.price,
                line_total=round(item.price * qty, 2),
                sweet_level=item.sweet_level,
                spec=_default_spec(item),
            )
        )

    total = round(sum(line.line_total for line in lines), 2)
    count = sum(line.qty for line in lines)
    remaining = round(req.budget - total, 2) if req.budget is not None else None

    breakdown = {
        "主体": sum(line.qty for line in lines if line.cat in MAIN_CATS),
        "冰淇淋": sum(line.qty for line in lines if line.cat == ICE_CAT),
        "饮品": sum(line.qty for line in lines if line.cat in DRINK_CATS),
    }

    return PlanResult(
        lines=lines,
        total=total,
        count=count,
        remaining=remaining,
        feasible=True,
        reason=_reason(req, breakdown, total, remaining, relaxed),
        breakdown=breakdown,
        greedy=greedy,
        relaxed_sweetness=relaxed,
    )


def _default_spec(item: MenuItem) -> dict[str, list[str]]:
    spec: dict[str, list[str]] = {}
    for group in item.specs:
        if group.type == "single" and group.default:
            spec[group.key] = [group.default]
        elif group.type == "multi":
            spec[group.key] = []
    return spec


def _reason(
    req: PlanRequest,
    breakdown: dict[str, int],
    total: float,
    remaining: float | None,
    relaxed: bool,
) -> str:
    parts = [f"按 {req.people} 人配了 {breakdown['主体']} 份主体"]
    if breakdown["饮品"]:
        parts.append(f"{breakdown['饮品']} 杯饮品")
    if breakdown["冰淇淋"]:
        parts.append(f"{breakdown['冰淇淋']} 份冰淇淋")
    tail = f"，一共 {total:g} 元"
    if remaining is not None:
        tail += f"，预算还剩 {remaining:g} 元"
    sentence = "，".join(parts) + tail + "。"
    if relaxed:
        sentence += "预算紧，甜度上放宽了一点，个别几样偏甜，可以换。"
    return sentence


def _infeasible(req: PlanRequest, pool: list[MenuItem]) -> PlanResult:
    if req.budget is None:
        return PlanResult(
            feasible=False,
            reason="没给预算也没说清要什么，先问一句。",
        )

    mains = [item for item in pool if item.cat in MAIN_CATS]
    if not mains:
        return PlanResult(
            feasible=False,
            reason="按现在的忌口筛完，没有能当主食的甜点了。",
        )

    floor = min(item.price for item in mains) * req.people
    shortfall = round(max(0.0, floor - req.budget), 2)
    if shortfall <= 0:
        return PlanResult(
            feasible=False,
            reason="预算够，但凑不出一桌像样的搭配，建议放宽口味限制。",
        )
    return PlanResult(
        feasible=False,
        reason=(
            f"{req.people} 个人只给 {req.budget:g} 元有点紧，"
            f"最省也要 {floor:g} 元，还差 {shortfall:g} 元。"
        ),
        shortfall=shortfall,
    )
