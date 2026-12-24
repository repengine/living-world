"""Shared meals, competing claims and changes in authority."""

import pytest

from living_world.domain import Invalid, accounts
from living_world.domain.state import DAY, Command, H, Task, World
from living_world.settings.coast import opening
from living_world.simulation import (
    activities,
    clock,
    custody,
    households,
    housing,
    kin,
    needs,
    play,
    procurement,
    water,
)
from living_world.simulation.decisions import disabled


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


@pytest.mark.parametrize("available", [0, 2, 5])
def test_absence_does_not_change_the_tenant_move_the_rent_or_spend_a_private_purse(
    available: int,
) -> None:
    w = opening()
    n, housemate = "Jon", "Vera"
    home = w.people[n].home
    h = w.economy.homes[home]
    owner = h.owner
    assert h.tenant == n and h.rent == 5
    leave(w, h.rent_fund, "coins", available)
    w.people[n].site = "Mill"
    w.people[owner].site = "Inn"
    w.at = 7 * DAY
    wallets = {k: p.coins for k, p in w.people.items()}
    before = accounts.totals(w)
    households.rents(w)
    assert {k: p.coins for k, p in w.people.items()} == wallets
    assert h.tenant == h.delegate == n and owner not in w.people[housemate].debts
    assert w.people[n].debts.get(owner, 0) == 5 - available
    if available < 5:
        number = w.economy.loan_source[n][owner]
        event = next(e for e in w.events if e.number == number)
        assert event.site == h.site and owner not in event.audience and n not in event.audience
        assert w.economy.loan_due[n][owner] == 14 * DAY
    # A second settlement cannot charge or disperse money twice.
    after = w.model_dump_json()
    households.rents(w)
    assert w.model_dump_json() == after
    assert not custody.ready(w, owner)
    if available:
        w.people[owner].site = h.site
        key = custody.ready(w, owner)
        assert accounts.cash(w, key) == available
        clock.begin(w, Task(actor=owner, verb="collect"))
        assert w.people[owner].coins == wallets[owner]
        clock.advance(w, w.tasks[owner].due)
        assert w.people[owner].coins == wallets[owner] + available
    assert accounts.totals(w) == before
    w.check()


@pytest.mark.parametrize("action", ["keep", "cancel", "move", "deposit"])
def test_a_tenant_can_earmark_money_without_opening_the_purse_to_a_housemate(action: str) -> None:
    w = opening()
    w.at = 6 * DAY + 2 * H
    play.enter(w, "Ruan", "")
    n = w.player
    p = w.people[n]
    h = w.economy.homes[p.home]
    owner = h.owner
    assert not h.pooled and h.tenant == n and h.rent == 4
    assert any("4 coins every week" in text for text in play.notebook(w)["Commitments"])
    with pytest.raises(Invalid, match="shared"):
        clock.begin(w, Task(actor="Alys", verb="store", item="coins", units=4))
    old = p.coins
    if action != "keep":
        if action == "cancel":
            clock.begin(w, Task(actor=n, verb="store", item="coins", units=4))
            activities.stop(w, n)
        else:
            play.step(w, Command(kind="action", text="store 4 coins"), disabled)
            assert w.at == 6 * DAY + 3 * H and accounts.cash(w, h.rent_fund) == 4
        assert not households.account(w, "Alys")
    if action == "move":
        housing.change_home(w, n, "Slip house")
        assert h.tenant == h.delegate == n and not households.rent_fund(w, n)
        assert any(
            "Rent on Salt steps" in text and "You see" not in text
            for text in play.notebook(w)["Commitments"]
        )
    while w.at < 7 * DAY:
        play.step(w, Command(kind="wait", until=7 * DAY), disabled)
    assert h.next_rent == 14
    paid = action in {"deposit", "move"}
    # Both obligations mature this week. A funded deposit leaves a smaller tax base.
    tax = sum(e.changes.get("coins", 0) for e in w.events if e.actor == n and e.kind == "tax")
    assert tax == (0 if paid else -4)
    assert p.coins == old + tax - (4 if paid else 0)
    assert p.debts.get(owner, 0) == (0 if paid else 4)
    assert owner not in w.people["Alys"].debts
    w.check()


def test_an_heir_can_collect_a_private_deposit_without_inheriting_a_post_or_future_rent() -> None:
    w = opening()
    n, k = "Ruan", "Alys"
    h = w.economy.homes[w.people[n].home]
    kin.bequeath(w, n, k)
    clock.begin(w, Task(actor=n, verb="store", item="coins", units=3))
    clock.advance(w, H)
    assert accounts.cash(w, h.rent_fund) == 3
    w.people[n].site = "Mill"
    before = accounts.totals(w)
    kin.death(w, n, "illness")
    assert not h.tenant and not h.delegate and not h.next_rent
    assert accounts.cash(w, custody.ready(w, k)) == 3
    assert accounts.totals(w) == before and not households.rent_fund(w, k)
    w.check()
