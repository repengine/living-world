"""Shared meals, competing claims and changes in authority."""

import pytest

from living_world.domain import Invalid, accounts
from living_world.domain.state import H, Task, World
from living_world.settings.coast import opening
from living_world.simulation import activities, clock, households, housing, needs, procurement, water


def leave(w: World, owner: str, item: str, amount: int = 0) -> None:
    surplus = accounts.available(w, owner, item) - amount
    if surplus:
        accounts.transfer(w, owner, "outside", item, surplus)


@pytest.mark.parametrize("first,second", [("Jon", "Vera"), ("Ewan", "Iona")])
def test_budget_includes_absent_members_but_they_cannot_collect_a_share(
    first: str, second: str
) -> None:
    w = opening()
    home = w.people[first].home
    pool = home + " pantry"
    leave(w, pool, "food", 3)
    for k in households.members(w, home):
        leave(w, k, "food")
    assert needs.need_to_travel(w, first, "food") and needs.need_to_travel(w, second, "food")
    before = households.prospect(w, second)
    w.people[first].site = "Inn"
    assert households.prospect(w, first) == 0 and not households.account(w, first)
    assert households.prospect(w, second) == before == 1
    assert households.meal_shares(w, {first: 3, second: 3}) == {second: 3}
    assert accounts.available(w, pool, "food") == 3
    w.check()


@pytest.mark.parametrize("problem", ["new home", "withdrawal", "permission"])
def test_resuming_a_withdrawal_needs_the_same_entitlement_and_free_stock(problem: str) -> None:
    w = opening()
    n = "Vera"
    h = w.people[n].home
    store = h + " pantry"
    leave(w, store, "food", 3)
    before = accounts.totals(w)
    clock.begin(w, Task(actor=n, verb="retrieve", item="food"))
    assert not households.pantry_food(w, n)
    assert sum(households.meal_shares(w, {"Jon": 3, "Pip": 3}).values()) == 2
    activities.stop(w, n, suspend=True)
    assert households.pantry_food(w, n) == 1
    if problem == "withdrawal":
        clock.begin(w, Task(actor="Jon", verb="retrieve", item="food"))
    elif problem == "permission":
        w.economy.homes[h].pooled = False
    else:
        housing.change_home(w, n, "Slip house")
        assert households.pantry_food(w, n)
    with pytest.raises(Invalid, match="authority|changed|shared"):
        activities.resume(w, n)
    assert n in w.suspended and n not in w.tasks and accounts.totals(w) == before
    w.check()


def test_common_money_is_for_a_residents_shortfall_and_stays_in_the_house_on_revocation() -> None:
    w = opening()
    n = "Vera"
    p = w.people[n]
    pool = households.account(w, n)
    leave(w, n, "coins")
    leave(w, n, "food", 2)
    t = procurement.personal(w, n, 1, True)
    assert t and t.proof == p.home
    amount = accounts.available(w, pool, "coins")
    t.units = 4
    clock.begin(w, t)
    assert t.quote and t.quote.amount == 1 and accounts.available(w, pool, "coins") == amount - 1
    w.economy.homes[p.home].pooled = False
    clock.advance(w, H)
    assert p.labor == 7 and p.inventory["food"] == 2 and not p.coins
    assert accounts.available(w, pool, "coins") == amount
    assert any(e.actor == n and e.kind == "blocked" and "Permission" in e.text for e in w.events)
    w.check()


def test_residence_alone_does_not_grant_access_to_a_drink() -> None:
    w = opening()
    n = "Alys"
    home = w.people[n].home
    water.collect(w, w.people[n].town, 1)
    w.economy.cisterns[home] = 1
    assert not water.stored(w, n) and home not in water.water_view(w, n)
    with pytest.raises(Invalid, match="Collect a drink"):
        clock.begin(w, Task(actor=n, verb="drink"))
    w.economy.homes[home].pooled = True
    clock.begin(w, Task(actor=n, verb="drink"))
    w.economy.homes[home].pooled = False
    clock.advance(w, 60)
    assert not w.economy.drink_credit.get(n) and w.economy.cisterns[home] == 1
    w.check()
