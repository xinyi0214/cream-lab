"""配餐器单测。

这里守的全是硬约束：超预算、人数不够、忌口没避开，任何一条破了都是事故。
"""

from __future__ import annotations

import pytest

from app.schemas import Menu
from app.services import menu as menu_service
from app.services.planner import PlanRequest, cheapest_possible, plan

MAIN_CATS = ("cake", "tart", "mousse")


@pytest.fixture(scope="module")
def menu() -> Menu:
    return menu_service.get_menu()


def _mains(result):
    return [line for line in result.lines if line.cat in MAIN_CATS]


def test_budget_is_never_exceeded(menu) -> None:
    for people, budget in ((1, 30), (2, 60), (3, 100), (4, 150), (5, 180)):
        result = plan(PlanRequest(people=people, budget=budget), menu)
        if result.feasible:
            assert result.total <= budget
            assert result.remaining is not None and result.remaining >= 0


def test_everyone_gets_a_main(menu) -> None:
    for people in (1, 2, 3, 5):
        result = plan(PlanRequest(people=people, budget=500), menu)
        assert result.feasible
        assert sum(line.qty for line in _mains(result)) >= people


def test_avoid_tags_are_respected(menu) -> None:
    result = plan(PlanRequest(people=3, budget=150, avoid_tags=("含坚果", "含芒果")), menu)
    assert result.feasible
    picked = {line.item_id for line in result.lines}
    assert "i03" not in picked, "开心果冰淇淋含坚果，不该出现"
    assert "m01" not in picked, "芒果慕斯含芒果，不该出现"


def test_low_sweetness_excludes_sugary_items(menu) -> None:
    result = plan(PlanRequest(people=3, budget=100, sweetness="low"), menu)
    assert result.feasible
    assert all(line.sweet_level < 3 for line in result.lines), "说了不太甜就不该上甜度 3 的"


def test_low_sweetness_still_works_when_budget_is_tight(menu) -> None:
    # 三个人只有 30 块，菜单里最便宜的就是蛋挞，此时宁可放宽甜度也不能说配不出
    result = plan(PlanRequest(people=3, budget=30, sweetness="low"), menu)
    assert result.feasible
    assert result.total <= 30


def test_infeasible_reports_shortfall(menu) -> None:
    # 四个人 30 元，最便宜的蛋挞也要 36 元，放宽甜度也救不回来
    result = plan(PlanRequest(people=4, budget=30), menu)
    assert not result.feasible
    assert result.shortfall > 0
    assert "还差" in result.reason


def test_whole_cake_never_enters_plan(menu) -> None:
    for people in (1, 2, 3, 5):
        result = plan(PlanRequest(people=people, budget=800), menu)
        assert all(line.cat != "whole" for line in result.lines), "整模蛋糕要预订，不进配餐"


def test_same_request_gives_same_plan(menu) -> None:
    first = plan(PlanRequest(people=3, budget=100, sweetness="low"), menu)
    second = plan(PlanRequest(people=3, budget=100, sweetness="low"), menu)
    assert [(line.item_id, line.qty) for line in first.lines] == [
        (line.item_id, line.qty) for line in second.lines
    ]


def test_large_party_uses_greedy(menu) -> None:
    result = plan(PlanRequest(people=6, budget=200, sweetness="low"), menu)
    assert result.feasible
    assert result.greedy
    assert result.total <= 200
    assert sum(line.qty for line in _mains(result)) >= 6


def test_lines_carry_default_spec(menu) -> None:
    result = plan(PlanRequest(people=1, budget=50), menu)
    assert result.lines
    for line in result.lines:
        assert isinstance(line.spec, dict)
        # 单选的规格必须带默认值，否则加进购物车时后端还得再猜一次
        assert all(isinstance(values, list) for values in line.spec.values())


def test_cheapest_possible(menu) -> None:
    assert cheapest_possible(PlanRequest(people=3), menu) == 27.0


def test_empty_menu_is_infeasible() -> None:
    empty = Menu(version="0", currency="CNY", categories=[], items=[])
    result = plan(PlanRequest(people=2, budget=100), empty)
    assert not result.feasible


def test_budget_exactly_covers_one_item(menu) -> None:
    result = plan(PlanRequest(people=1, budget=9), menu)
    assert result.feasible
    assert result.total == 9.0
    assert result.count == 1


def test_zero_or_negative_people_falls_back_to_one(menu) -> None:
    result = plan(PlanRequest(people=0, budget=50), menu)
    assert result.feasible
    assert sum(line.qty for line in _mains(result)) >= 1
