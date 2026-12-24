"""A private decision can change on a visit. A change elsewhere is insufficient."""

import pytest

from living_world.domain import Invalid, accounts
from living_world.domain.resources import Waterworks
from living_world.domain.state import World
from living_world.settings.coast import opening
from living_world.simulation import directions, plans, production, surveys

TOWN = "Greyhaven"
SHOP = TOWN + " market"


def shortage(w: World) -> None:
    accounts.consume(w, SHOP, "food", accounts.available(w, SHOP, "food"))
    pool = w.economy.land[TOWN].resources["water"]
    production.withdraw(pool, pool.stock)


def test_unseen_changes_at_the_stalls_and_the_spring_cannot_prompt_a_request() -> None:
    w = opening(layout="districts")
    n = "Ruan"
    p = w.people[n]
    p.site = "Market"
    p.hunger = 4
    directions.observe(w, n, 0)
    p.site = "Inn"
    dark = w.model_copy(deep=True)
    shortage(dark)
    expected = plans.relief_options(w, n)
    assert expected == plans.relief_options(dark, n) and "petition for relief" in expected
    q = dark.people[n]
    q.site = "Market"
    directions.observe(dark, n, 0)
    q.site = "Inn"
    revised = plans.relief_options(dark, n)
    assert "order six grain" in revised and "petition for relief" not in revised
    assert "petition for water" not in revised
    q.site = "Ford"
    directions.observe(dark, n, 0)
    q.site = "Inn"
    assert "petition for water" in plans.relief_options(dark, n)
    dark.check()
    board = q.directions[TOWN].board
    assert board and (source := dark.current_event(board.source))
    assert source.actor == n and source.site == "Market" and source.audience == [n]
    board.source = dark.serial
    with pytest.raises(Invalid, match="directions"):
        dark.check()


def test_a_repair_observation_survives_a_walk_and_can_be_wrong() -> None:
    w = opening(layout="districts")
    n = "Bess"
    p = w.people[n]
    p.thirst = 1
    p.site = "Market"
    w.economy.projects[TOWN + " well"] = Waterworks(
        town=TOWN, owner=n, site="field", flow=6, remaining=0, source=0, condition=3
    )
    label = "buy parts and repair well"
    directions.observe(w, n, 0)
    assert label not in plans.relief_options(w, n)
    p.site = "Ford"
    directions.observe(w, n, 0)
    report = surveys.report(w, n, "water")
    assert report and report.work["well"].method == "repair"
    p.site = "Market"
    assert label in plans.relief_options(w, n)
    w.economy.projects[TOWN + " well"].condition = 38
    assert label in plans.relief_options(w, n)
    p.site = "Ford"
    directions.observe(w, n, 0)
    p.site = "Market"
    assert label not in plans.relief_options(w, n)
    w.check()
