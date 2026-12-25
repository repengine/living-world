"""Physical and financial counterfactuals in fresh E-series worlds, entirely offline."""

import pytest
from market_records import local_decisions
from operations import complete_activity

from living_world.domain import accounts
from living_world.domain.invariants import check_economy
from living_world.domain.participation import Tender
from living_world.domain.state import DAY, TOWNS, H, Invalid, Task, World
from living_world.settings.coast import opening
from living_world.simulation import (
    activities,
    arrivals,
    clock,
    economy,
    exchange,
    freight,
    kin,
    livelihoods,
    maintenance,
    payments,
    payroll,
    play,
    production,
)

COAST, TOWN = TOWNS
SHOP = COAST + " market"
HALL = TOWN + " market"


def do(w: World, n: str, verb: str, item: str = "", target: str = "", units: int = 1) -> None:
    complete_activity(w, n, verb, item, target, units)


def test_controls_use_the_same_calendar_and_do_not_duplicate_day() -> None:
    w = opening()
    assert {"Giles plot", "old pasture"} <= w.economy.fields.keys()
    first = accounts.totals(w)
    with pytest.raises(Invalid):
        economy.initialize(w)
    with pytest.raises(Invalid):
        economy.transfer(w, "Jon", "Vera", "food", 500)
    with pytest.raises(Invalid):
        economy.endow(w, "Jon", -1, {})
    with pytest.raises(Invalid):
        accounts.cash(w, "missing")
    with pytest.raises(Invalid):
        accounts.inventory(w, "missing")
    with pytest.raises(Invalid):
        accounts.make(w, "Jon", "coins", 1)
    with pytest.raises(Invalid):
        accounts.consume(w, "Jon", "coins", 500)
    with pytest.raises(Invalid):
        accounts.transfer(w, "Jon", "Jon", "food", 1)
    assert accounts.totals(w) == first
    clock.advance(w, 15 * DAY)
    restored = World.model_validate_json(w.model_dump_json())
    economy.daily(restored, submit=clock.begin)
    assert restored.model_dump() == w.model_dump()
    clock.advance(w, 33 * DAY)
    clock.advance(restored, 33 * DAY)
    assert w.model_dump() == restored.model_dump()
    assert w.economy.opening == first
    assert w.economy.produced["food"] and w.economy.consumed["food"] and w.economy.spoiled["food"]
    assert economy.report(w)["totals"] == accounts.totals(w)
    w.check()


def first_postings(w: World, parts: bool, flour: bool) -> None:
    issues = {e.actor: e for e in w.events if e.kind == "trade posting" and e.at == 4 * DAY}
    assert set(issues) == {"Mira", "Odo"}
    # Which outside shipments could each merchant count before the first arrivals?
    for n, posting in issues.items():
        shipments = [lot for lot in w.economy.freight if lot.agent == n]
        prior = [lot for lot in shipments if lot.sender == "outside"]
        exports = [lot for lot in shipments if lot.buyer == "outside"]
        assert bool(exports) == flour
        assert all(lot.source not in posting.causes for lot in exports)
        assert posting.causes == [lot.source for lot in prior]
        assert all(lot.due > posting.at for lot in prior)
        assert all(lot.buyer == posting.town + " market" for lot in prior)
        if not flour:
            assert [(lot.item, lot.units) for lot in prior] == [("flour", 72 if n == "Mira" else 48)]
        elif not parts and n == "Mira":
            assert [(lot.item, lot.units) for lot in prior] == [("parts", 7)]
        else:
            assert not prior
    assert issues["Mira"].changes["demand flour"] == (36 if flour else 0)
    assert issues["Mira"].changes["demand parts"] == (0 if flour and not parts else 6)
    assert issues["Odo"].changes["demand flour"] == 36


def test_four_matched_33_day_blockades_shift_real_labor() -> None:
    worlds = {}
    stocks: dict[tuple[bool, bool], list[int]] = {}
    available: dict[tuple[bool, bool], list[int]] = {}
    retained: dict[tuple[bool, bool], list[int]] = {}
    for parts in (False, True):
        for flour in (False, True):
            w = opening()
            w.blocked = {k: 34 for k, cut in (("parts", parts), ("flour", flour)) if cut}
            series = stocks[parts, flour] = []
            supply = available[parts, flour] = []
            net = retained[parts, flour] = []
            e = w.economy
            opening_stock = sum(e.stock[t + " market"]["parts"] for t in w.towns)
            for day in range(1, 34):
                clock.advance(w, day * DAY)
                if day == 4:
                    first_postings(w, parts, flour)
                series.append(sum(w.economy.stock[t + " market"]["parts"] for t in w.towns))
                # Count only receipts from outside. Shipping between towns cannot
                # create a part, and a sale to an outside buyer removes one.
                flows = e.shipments
                flows.check(e.freight, e.outside_routes)
                imports = flows.imports.received.get("parts", 0)
                exported = flows.exports.sent.get("parts", 0)
                within = sum(x.units for x in e.freight if x.item == "parts" and x.route == "road")
                supply.append(opening_stock + e.produced.get("parts", 0) + imports)
                on_hand = sum(accounts.possessed(w, t + " market").get("parts", 0) for t in w.towns)
                assert on_hand >= series[-1]
                net.append(on_hand + e.consumed.get("parts", 0))
                assert supply[-1] == net[-1] + exported + within
                assert accounts.possessed(w, "outside")["parts"] == e.opening[
                    "parts"
                ] - opening_stock - flows.imports.sent.get("parts", 0) + flows.exports.received.get(
                    "parts", 0
                )
            w.check()
            e = w.economy
            choices = local_decisions(w)
            offers = [x for x in choices if x.at == 5 * DAY and x.actor == "Odo" and "parts" in x.text]
            if parts or flour:
                assert not offers
            else:
                [refusal] = offers
                assert refusal.choice == "retain our parts"
                assert "6 parts" in refusal.text and "0 above the reserve" in refusal.text
                assert any(
                    x.actor == "Mira"
                    and x.at == 6 * DAY
                    and "parts" in x.text
                    and x.choice == "leave this exchange unfilled"
                    for x in choices
                )
            worlds[parts, flour] = e
            assert e.hunger_deaths == 0
            for k, cut in (("parts", parts), ("flour", flour)):
                assert bool(e.deliveries.get(k, 0)) != cut
                assert bool(e.outside_sold.get(k, 0)) != cut
                assert bool(e.shipments.imports.received.get(k, 0)) != cut
                if cut:
                    assert not any(lot.item == k for lot in e.freight)
    for blocked in (False, True):
        assert worlds[blocked, True].work["grind"] > worlds[blocked, False].work["grind"]
        # Check actual output, labor and the material shortage separately.
        for cut in (False, True):
            e = worlds[cut, blocked]
            assert e.work["forge"] and e.work["repair"]
            assert e.produced["parts"] > 0 and e.consumed["parts"] > 0
        open_market, isolated = worlds[False, blocked], worlds[True, blocked]
        assert isolated.produced["parts"] > open_market.produced["parts"]
        assert isolated.work["forge"] > open_market.work["forge"]
        assert isolated.work["repair"] > open_market.work["repair"]
        assert sum(available[True, blocked]) < sum(available[False, blocked])
        assert sum(retained[True, blocked]) < sum(retained[False, blocked])
        # Count the inventory available across the whole interval. A final
        # balance by itself cannot show how much stock was used in the meantime.
        restricted, open_days = stocks[True, blocked], stocks[False, blocked]
        assert sum(restricted) < sum(open_days)
        imported = open_market.shipments.imports.received["parts"]
        assert not isolated.shipments.exports.sent.get("parts")
        # In both comparisons, extra work falls short of replacing imports.
        # Explain the size of that deficit through goods actually kept here,
        # including every dispatch that is still aboard at the cutoff.
        assert isolated.produced["parts"] < open_market.produced["parts"] + imported
        assert (
            restricted[-1] + isolated.consumed["parts"] < open_days[-1] + open_market.consumed["parts"]
        )
        missing = available[False, blocked][-1] - available[True, blocked][-1]
        gap = retained[False, blocked][-1] - retained[True, blocked][-1]
        exports = open_market.shipments.exports
        sold = exports.sent.get("parts", 0)
        assert missing == open_market.produced["parts"] + imported - isolated.produced["parts"]
        assert gap == missing - sold > 0
        pending = [lot for lot in open_market.freight if lot.buyer == "outside" and lot.item == "parts"]
        assert all(lot.due > 33 * DAY for lot in pending)
        assert sold == exports.received.get("parts", 0) + sum(x.units for x in pending)
        # Either market may use more parts. Every unit in the retention gap
        # must be accounted for by actual use or by stock still held locally.
        used = open_market.consumed["parts"] - isolated.consumed["parts"]
        assert gap - used == open_days[-1] - restricted[-1] > 0
        assert sum(isolated.stock[t + " market"]["parts"] for t in (COAST, TOWN)) < sum(
            open_market.stock[t + " market"]["parts"] for t in (COAST, TOWN)
        )


@pytest.mark.parametrize("both", [False, True])
def test_winter_store_and_yearly_harvest_use_finite_land(both: bool) -> None:
    w = opening(both=both)
    clock.advance(w, 170 * DAY)
    assert all(f.sown for f in w.economy.fields.values() if f.owner in {"Jon", "Vera"})
    assert not w.economy.last_harvest
    held = World.model_validate_json(w.model_dump_json())
    held.blocked["harvest"] = 365
    clock.advance(w, 365 * DAY)
    clock.advance(held, 365 * DAY)
    assert w.economy.last_harvest["Jon plot"] > 0
    assert w.economy.produced["straw"] > 0
    assert not held.economy.last_harvest and held.economy.lost_crops
    assert w.economy.produced["grain"] > held.economy.produced.get("grain", 0)
    for t in w.towns:
        resources = w.economy.land[t].resources
        assert resources["water"].recovered and resources["wood"].recovered
        assert resources["ore"].recovered == 0
    w.check()
    held.check()


def test_specialists_complete_more_work_per_unit_and_others_can_substitute() -> None:
    w = opening()
    a, b = "Dain", "Mira"
    for name in a, b:
        economy.endow(w, name, 0, {"fuel": 2, "flour": 30})
    before = {k: w.people[k].inventory["food"] for k in (a, b)}
    for name in a, b:
        assert production.produce(w, name, "bake", name)
    assert w.people[a].inventory["food"] - before[a] > w.people[b].inventory["food"] - before[b]
    assert w.people[a].labor > w.people[b].labor
    assert not production.produce(w, b, "bake", b)
    w.people[b].labor = 8
    assert not production.produce(w, b, "forge", b)
    assert not production.produce(w, b, "bogus", b)
    w.player = b
    for task, good in [("mine", "ore"), ("chop", "wood"), ("gather", "food")]:
        w.people[b].labor = 8
        qty = accounts.available(w, b, good)
        do(w, b, "work", task)
        assert accounts.available(w, b, good) > qty
    w.weather[COAST] = "storm"
    w.people[b].labor = 8
    with pytest.raises(Invalid):
        do(w, b, "work", "fish")
    assert production.produce(w, b, "fish", b) == 0
    w.check()


def test_tool_salvage_requires_owner_and_damages_donor_capacity() -> None:
    w = opening()
    e = w.economy
    name = "Jon plough"
    second = "Dain tools"
    e.assets[second].condition = 0
    w.player = "Dain"
    with pytest.raises(Invalid):
        do(w, "Jon", "salvage", name, second)
    w.player = "Jon"
    with pytest.raises(Invalid):
        do(w, "Vera", "salvage", name, second)
    do(w, "Jon", "salvage", name, second)
    assert not e.assets[name].condition and e.assets[second].condition > 0
    assert e.assets[second].maker == "Jon" and e.assets[second].source == e.assets[name].source
    with pytest.raises(Invalid):
        do(w, "Jon", "salvage", name, second)
    w.player = "Vera"
    do(w, "Jon", "work", "till")
    assert e.markets[COAST].fallback["till"]
    tool = e.assets["Vera plough"]
    tool.condition = 0
    with pytest.raises(Invalid):
        do(w, "Vera", "repair", "Vera plough")
    economy.endow(w, "Vera", 0, {"wood": 2})
    do(w, "Vera", "repair", "Vera plough")
    rough = tool.condition
    tool.condition = 0
    economy.endow(w, "Vera", 0, {"parts": 1})
    do(w, "Vera", "repair", "Vera plough")
    assert tool.condition > rough and w.people["Vera"].inventory["scrap"] == 1
    with pytest.raises(Invalid):
        do(w, "Vera", "repair", "Vera plough")
    w.check()


def test_low_quality_growth_requires_different_problems_and_a_willing_student() -> None:
    w = opening()
    n = "Bran"
    skill = "build"
    p = w.people[n]
    p.skills[skill] = 0
    p.aptitude[skill] = 82
    for _ in range(4):
        src = w.emit(n, "work", "Bran fitted a joint.", skill=skill)
        with pytest.raises(Invalid, match="learner and skill"):
            production.learn(w, n, "mine", "same joint", 2, cause=src)
        production.learn(w, n, skill, "same joint", 2, cause=src)
        known = w.economy.experience[n].copy()
        production.learn(w, n, skill, "another technique", 3, cause=src)
        assert w.economy.experience[n] == known
    assert p.skills[skill] == 1 and w.economy.experience[n][skill + "/same joint"] == 2
    w.player = n
    with pytest.raises(Invalid):
        do(w, "Bess", "teach", skill, n)
    w.player = "Bess"
    from living_world.domain.state import Task

    clock.begin(w, Task(actor="Bess", verb="teach", item=skill, target=n))
    clock.advance(w, w.at + H)
    assert p.labor == 7 and w.people["Bess"].labor == 7
    assert p.bonds["Bess"].respect > 0
    with pytest.raises(Invalid):
        do(w, n, "teach", skill, "Bess")
    with pytest.raises(Invalid):
        do(w, n, "teach", skill, "Hugh")
    with pytest.raises(Invalid):
        do(w, "Bess", "experiment", "bogus")
    economy.endow(w, "Bess", 0, {"wood": 16})
    for _ in range(16):
        w.people["Bess"].labor = 8
        do(w, "Bess", "experiment", skill)
        assert w.events[-1].check or w.events[-2].check
        if skill in w.economy.methods.get("Bess", []):
            break
    assert skill in w.economy.methods["Bess"]
    with pytest.raises(Invalid):
        do(w, "Bess", "experiment", skill)
    # The learner accepted a morning shift during the teacher's trials.
    assert w.tasks[n].verb == "work"
    with pytest.raises(Invalid):
        do(w, "Bess", "teach", skill, n)
    clock.advance(w, w.tasks[n].due)
    p.skills[skill] = 2

    clock.begin(w, Task(actor="Bess", verb="teach", item=skill, target=n))
    clock.advance(w, w.at + H)
    assert skill in w.economy.methods[n]
    w.check()


def test_bilateral_terms_defaults_gifts_and_repayment() -> None:
    w = opening()
    a, b = "Jon", "Vera"
    w.player = b
    with pytest.raises(Invalid):
        do(w, a, "give", "coins", b)
    w.player = a
    do(w, a, "give", "coins", b)
    assert w.people[b].bonds[a].gratitude
    with pytest.raises(Invalid):
        do(w, a, "barter", "wood", b)
    with pytest.raises(Invalid):
        complete_activity(w, a, "barter", "grain", b, in_return=Tender(item="flour"))
    economy.endow(w, a, 0, {"grain": 8})
    economy.endow(w, b, 0, {"wool": 4})
    complete_activity(w, a, "barter", "grain", b, 4, in_return=Tender(item="wool"))
    assert w.people[a].inventory["wool"] == 2 and w.people[b].inventory["grain"] == 4
    with pytest.raises(Invalid):
        do(w, a, "lend", target=b)
    economy.transfer(w, b, "outside", "coins", w.people[b].coins)
    do(w, a, "lend", target=b, units=4)
    assert w.people[b].debts[a] == 4
    due = w.economy.loan_due[b][a]
    assert due == w.at + 7 * DAY
    w.at = due - 1
    payments.review(w)
    assert not w.economy.defaulted.get(b, {}).get(a)
    w.at = due
    payments.review(w)
    assert w.economy.defaulted[b][a]
    w.player = b
    with pytest.raises(Invalid):
        do(w, b, "repay", target=a, units=5)
    do(w, b, "repay", target=a, units=4)
    assert not w.people[b].debts and not w.economy.defaulted[b]
    w.check()


def test_hiring_wages_and_unfilled_contract() -> None:
    w = opening()
    a, b = "Hugh", "Odo"
    economy.endow(w, a, 20, {})
    do(w, a, "hire", "mine", b, 6)
    with pytest.raises(Invalid):
        do(w, a, "hire", "mine", b, 6)
    economy.transfer(w, a, "outside", "coins", w.people[a].coins)
    exchange.contracts(w, submit=clock.begin)
    assert not w.people[b].arrears
    w.at += DAY
    exchange.contracts(w, submit=clock.begin)
    assert w.tasks[b].verb == "employment" and not w.people[a].inventory.get("ore")
    clock.advance(w, w.tasks[b].due)
    assert w.people[a].inventory["ore"] and w.people[b].arrears == 6
    economy.transfer(w, "outside", a, "coins", 15)
    payroll.pay_old_claims(w)
    assert not w.people[b].arrears
    assert w.people[a].coins == 9
    # Odo is collecting water and Hugh then has a shift of his own.
    while a in w.tasks or b in w.tasks:
        clock.advance(w, min(w.tasks[k].due for k in [a, b] if k in w.tasks))
    do(w, a, "hire", "bake", b, 6)
    order = w.economy.contracts[0]
    assert not w.people[a].inventory.get("flour")
    clock.advance(w, order.due * DAY + 6 * H)
    result = [e for e in w.events if order.source in e.causes and e.actor == b]
    assert any(e.kind == "lapsed contract" for e in result)
    assert not any(e.kind == "service" for e in result) and not w.economy.contracts
    assert not w.people[b].arrears
    w.check()


def test_worker_can_accept_meals_against_arrears_without_duplicate_pay() -> None:
    w = opening()
    n = "Alys"
    economy.transfer(w, SHOP, "outside", "coins", accounts.cash(w, SHOP))
    assert not payroll.claim(w, SHOP, n, 5)
    from living_world.domain.state import Task

    clock.begin(w, Task(actor=n, verb="redeem", item="food", units=2))
    assert n not in w.economy.in_kind
    clock.advance(w, H)
    assert w.economy.in_kind[n] == 2
    assert w.people[n].arrears == 3
    before = w.people[n].coins
    economy.transfer(w, "outside", SHOP, "coins", 10)
    payroll.pay_old_claims(w)
    assert w.people[n].coins == before + 3
    w.check()


def test_spot_trades_household_rights_prices_and_failed_orders() -> None:
    w = opening()
    n = "Vera"
    w.player = n
    p = w.people[n]
    p.labor = 16
    do(w, n, "buy", "parts", units=5)
    assert p.inventory["parts"] == 3
    assert w.economy.markets[COAST].unfilled["parts"] == 2
    with pytest.raises(Invalid):
        do(w, n, "buy", "parts")
    with pytest.raises(Invalid):
        do(w, n, "buy", "imaginary")
    do(w, n, "store", "parts")
    with pytest.raises(Invalid):
        do(w, n, "retrieve", "parts")
    do(w, "Jon", "retrieve", "parts")
    do(w, "Jon", "sell", "parts")
    do(w, n, "retrieve", "food")
    with pytest.raises(Invalid):
        do(w, "Ruan", "store", "food")
    w.civic.issued += 600
    freight.post(w, COAST, 30)
    assert w.economy.markets[COAST].prices["food"] == 2
    assert "other" not in economy.VERBS
    with pytest.raises(Invalid):
        complete_activity(w, n, "other", "food")
    with pytest.raises(Invalid):
        do(w, n, "work", units=0)
    with pytest.raises(Invalid):
        do(w, n, "work", "unknown")
    with pytest.raises(Invalid):
        do(w, n, "work", "guard")
    clock.travel(w, n, TOWN)
    with pytest.raises(Invalid):
        do(w, n, "work", "grind")
    w.check()


def test_road_tolls_delays_finite_external_bids_and_spoilage() -> None:
    w = opening()
    e = w.economy
    n = "Bess"
    w.civic.toll[COAST] = 2
    w.weather[COAST] = "storm"
    w.at = 8 * H
    initial = w.treasury[COAST]
    economy.endow(w, n, 0, {"boards": 42})
    with pytest.raises(Invalid):
        do(w, n, "ship", "boards", COAST)
    with pytest.raises(Invalid):
        do(w, n, "ship", "boards", TOWN, 37)
    do(w, n, "ship", "boards", TOWN, 32)
    assert w.treasury[COAST] == initial + 2 and e.freight[0].due == w.at + 3 * DAY
    w.blocked["road"] = 5
    w.at += 3 * DAY
    arrivals.receive(w)
    assert w.events[-1].kind == "cargo held" and e.freight[0].units == 32
    w.at += 2 * DAY
    arrivals.receive(w)
    assert e.deliveries["boards"] == 32
    assert e.shipments.internal.received["boards"] == 32 and not e.shipments.imports.received
    e.demand["boards"] = 1
    with pytest.raises(Invalid):
        do(w, n, "ship", "boards", "outside", 2)
    do(w, n, "ship", "boards", "outside", 1)
    with pytest.raises(Invalid):
        do(w, n, "ship", "boards", "outside", 1)
    economy.endow(w, n, 0, {"fish": 4})
    do(w, n, "ship", "fish", "outside", 4)
    assert e.freight[-1].dates == {w.day + 5: {0: 4}}
    assert e.shipments.exports.sent == {"boards": 1, "fish": 4}
    w.at += 5 * DAY
    arrivals.receive(w)
    assert e.spoiled["fish"] == 4 and not e.freight
    assert e.shipments.exports.received == {"boards": 1}
    assert e.shipments.exports.spoiled == {"fish": 4}
    w.check()


def test_player_nourishment_routines_and_warning_before_death() -> None:
    w = opening()
    n = "Luz"
    w.player = n
    kin.bequeath(w, n, "Sol")
    do(w, n, "ration", units=2)
    with pytest.raises(Invalid):
        do(w, n, "ration", units=5)
    do(w, n, "eat", units=3)
    do(w, n, "carry", "water", units=3)
    do(w, n, "drink")
    with pytest.raises(Invalid):
        do(w, n, "eat", units=2)
    clock.advance(w, DAY)
    assert not w.people[n].hunger and n not in w.economy.days_worked
    do(w, n, "drink")
    while w.at < 2 * DAY:
        w.stopping = 0
        clock.advance(w, 2 * DAY)
    assert w.economy.danger[n] and w.people[n].health == 100
    w.routines = True
    do(w, n, "ration", units=3)
    w.stopping = 0
    clock.advance(w, w.at + 6 * H)
    assert n in w.tasks and n not in w.economy.days_worked
    clock.advance(w, w.tasks[n].due)
    assert w.economy.days_worked[n] == w.day
    clock.advance(w, 3 * DAY)
    assert w.people[n].hunger < 3
    w.routines = False
    for _ in range(20):
        deadline = (w.day + 1) * DAY
        while w.at < deadline and w.people[n].alive:
            w.stopping = 0
            clock.advance(w, deadline)
        if not w.people[n].alive:
            break
    assert w.economy.hunger_deaths and not w.people[n].alive
    assert w.society.estates[n] == "Sol"
    assert w.economy.assets["Luz millstone"].owner == w.society.estates[n]
    w.check()


def test_check_rejects_impossible_checkpoints_and_balances() -> None:
    w = opening()
    w.people["Jon"].inventory["food"] += 1
    with pytest.raises(Invalid, match="Unbalanced"):
        check_economy(w)
    w.people["Jon"].inventory["food"] -= 1
    w.people["Jon"].arrears += 1
    with pytest.raises(Invalid, match="outstanding wages"):
        check_economy(w)
    w.people["Jon"].arrears -= 1
    w.economy.land[COAST].resources["water"].stock += 1
    with pytest.raises(Invalid, match="reserve"):
        check_economy(w)
    w.economy.land[COAST].resources["water"].stock -= 1
    w.economy.fields["Jon plot"].strips += 100
    with pytest.raises(Invalid, match="Land"):
        check_economy(w)
    w.economy.fields["Jon plot"].strips -= 100
    w.economy.assets["Jon plough"].condition = 100
    with pytest.raises(Invalid, match="tool"):
        check_economy(w)


@pytest.mark.parametrize("fresh", [True, False])
def test_short_kitchen_recruits_leftover_hours_and_household_relief(fresh: bool) -> None:
    w = opening()
    e = w.economy
    n = "Mira"
    for item in ("food", "flour"):
        economy.consume(w, SHOP, item, e.stock[SHOP][item])
    grain = e.stock[SHOP]["grain"]
    residents = [n, "Ruan", "Jon"]
    w.at = 6 * H
    livelihoods.workday(w, COAST, residents, submit=clock.begin)
    clock.advance(w, max(t.due for t in w.tasks.values()))
    assert not e.stock[SHOP]["food"]
    # The morning's harvest can hide both a change in grain and the
    # choice of cooking method. Measure the new inputs after those shifts.
    remaining = e.stock[SHOP]["grain"]
    fish = e.stock[SHOP]["fish"]
    assert fish > 0
    if not fresh:
        accounts.transfer(w, SHOP, "outside", "fish", fish)
    w.at = 17 * H
    livelihoods.workday(w, COAST, residents, submit=clock.begin)
    [offer] = [a for a in w.events if a.actor == n and a.kind == "volunteer decision"]
    choice = "roast" if fresh else "hearth"
    task = w.tasks[n]
    assert offer.choice == task.item == choice and task.decision == offer.number
    assert offer.comparison and offer.comparison.outcome == "chose an alternative"
    roast = offer.comparison.options["roast"]
    assert bool(roast.excluded) != fresh
    if fresh:
        assert offer.changes["roast"] > offer.changes["hearth"]
        assert e.stock[SHOP]["fish"] < fish
    else:
        assert e.stock[SHOP]["grain"] < remaining
    assert task.due == 19 * H and not e.stock[SHOP]["food"]
    child = "Dain"
    p = w.people[child]
    p.home = ""
    p.age = 8
    p.labor = 0
    p.guardian = ""
    treasury = w.treasury[COAST]
    if p.inventory.get("food"):
        accounts.consume(w, child, "food", p.inventory["food"])
    clock.advance(w, 19 * H + 15 * 60)
    [receipt] = [a for a in w.events if a.actor == n and a.kind == "market contribution"]
    assert receipt.at == task.due and receipt.changes["food"] > 0
    assert e.markets[COAST].fallback["second shift"]
    assert e.stock[SHOP]["grain"] < grain
    assert e.stock[SHOP]["food"] and w.people[n].labor < 8
    assert w.tasks[child].verb == "rest"
    activities.stop(w, child)
    do(w, child, "claim", "food", units=2)
    assert w.treasury[COAST] < treasury
    economy.transfer(w, COAST, "outside", "coins", w.treasury[COAST])
    p.hunger = 4
    e.markets[COAST].throughput = 1
    do(w, child, "claim", "food", units=1)
    assert e.markets[COAST].fallback["surplus relief"]
    assert not e.markets[COAST].throughput
    economy.endow(w, child, 0, {"grain": 1})
    with pytest.raises(Invalid, match="collect"):
        clock.begin(w, Task(actor=child, verb="swap", item="food"))
    assert not e.markets[COAST].fallback.get("grain barter")
    economy.endow(w, n, 0, {"grain": 1})
    clock.begin(w, Task(actor=n, verb="swap", item="food"))
    assert not e.markets[COAST].fallback.get("grain barter")
    clock.advance(w, w.at + H)
    assert e.markets[COAST].fallback["grain barter"] == 1
    check_economy(w)


def test_protected_seed_stocks_and_private_crops() -> None:
    w = opening()
    e = w.economy
    f = e.fields["Vera plot"]
    f.sown = 3
    w.at = 190 * DAY
    assert production.produce(w, "Jon", "till", "Jon", requested="Vera plot") == 0
    assert production.produce(w, "Vera", "till", SHOP, requested="Vera plot") > 0
    saved = e.stock[COAST + " seed"]["grain"]
    assert saved == 9
    economy.consume(w, SHOP, "grain", e.stock[SHOP]["grain"])
    w.at = 366 * DAY
    assert production.produce(w, "Vera", "till", SHOP, requested="Vera plot")
    assert f.sown and e.stock[COAST + " seed"]["grain"] < saved
    check_economy(w)


def test_estate_transfers_unpaid_work_and_cancels_self_claims() -> None:
    w = opening()
    e = w.economy
    for source in (SHOP, "Jon", "Vera"):
        economy.transfer(w, source, "outside", "coins", accounts.cash(w, source))
    payroll.claim(w, SHOP, "Jon", 4)
    payroll.claim(w, "Jon", "Vera", 1)
    payroll.claim(w, "Jon", "Ruan", 2)
    payroll.claim(w, "Vera", "Jon", 3)
    kin.inherit(w, "Jon", "Vera")
    assert e.arrears[SHOP] == {"Vera": 4}
    assert e.arrears["Vera"] == {"Ruan": 2}
    assert e.lapsed == {"Jon": 3, "Vera": 1}
    kin.inherit(w, "Vera", "")
    assert not w.people["Vera"].arrears and not w.people["Ruan"].arrears
    check_economy(w)


@pytest.mark.parametrize("early_relief", [0, 2])
def test_worker_may_feed_dependent_on_wages_but_never_spends_players_claim(early_relief: int) -> None:
    w = opening()
    e = w.economy
    economy.transfer(w, SHOP, "outside", "coins", accounts.cash(w, SHOP))
    guardian, child = "Vera", "Ruan"
    p = w.people[child]
    p.home = ""
    p.guardian = guardian
    p.age = 8
    p.labor = 0
    economy.transfer(w, guardian, "outside", "coins", w.people[guardian].coins)
    assert not payroll.claim(w, SHOP, guardian, 8)
    from living_world.simulation import dependents
    from living_world.simulation.decisions import disabled

    for n in (child, guardian):
        if w.people[n].coins:
            economy.transfer(w, n, "outside", "coins", w.people[n].coins)
        if qty := w.people[n].inventory.get("food", 0):
            accounts.consume(w, n, "food", qty)
    if early_relief:
        do(w, child, "claim", "food", units=early_relief)
    assert guardian not in e.in_kind and p.inventory["food"] == early_relief
    expected = 3 - early_relief
    controlled = w.model_copy(deep=True)
    controlled.player = guardian
    dependents.review(controlled, disabled, submit=clock.begin)
    assert guardian not in controlled.tasks and controlled.people[guardian].arrears == 8
    assert not controlled.care_plans[child].decision
    w.people[guardian].traits["pride"] = 100
    dependents.review(w, disabled, submit=clock.begin)
    assert w.care_plans[child].choice == "redeem earnings" and guardian not in e.in_kind
    assert w.tasks[guardian].verb == "redeem"
    assert w.tasks[guardian].holds == {SHOP: {"food": expected}}
    due = w.at + H
    assert w.tasks[guardian].due == due
    clock.advance(w, due - 1)
    assert w.people[guardian].arrears == 8 and p.inventory["food"] == early_relief
    # Cash arrives while the creditor is collecting. It can only pay the unclaimed balance.
    economy.transfer(w, "outside", SHOP, "coins", 8)
    payroll.collect(w, SHOP, guardian)
    assert w.people[guardian].coins == 8 - expected and w.people[guardian].arrears == expected
    clock.advance(w, due)
    assert w.care_plans[child].delivered == e.in_kind[guardian] == expected
    assert p.inventory["food"] == 3 and not w.people[guardian].arrears
    payroll.pay_old_claims(w)
    assert w.people[guardian].coins == 8 - expected and w.people[guardian].labor == 7
    check_economy(w)


def test_shelter_warns_before_losses_and_repairs_prevent_them() -> None:
    from living_world.simulation import shelter

    w = opening()
    w.player = "Jon"
    label = w.people["Jon"].home
    group = {label: ["Jon"]}
    roof = w.economy.assets[label + " roof"]
    roof.condition = 5
    w.weather[COAST] = "storm"
    with pytest.raises(Invalid):
        do(w, "Jon", "salvage", label + " roof")
    with pytest.raises(Invalid):
        do(w, "Jon", "repair", "roof")
    shelter.weather(w, group)
    assert w.events[-1].kind == "roof warning" and w.player in w.events[-1].audience
    for _ in range(4):
        w.at += DAY
        shelter.weather(w, group)
    assert w.events[-1].kind == "roof leak" and not roof.condition
    # Rain begins after this morning's household repair review.
    w.at += DAY + 6 * H
    w.weather[COAST] = "rain"
    timely = World.model_validate_json(w.model_dump_json())
    economy.endow(timely, "Jon", 0, {"boards": 1})
    do(timely, "Jon", "repair", "roof")
    with pytest.raises(Invalid):
        do(timely, "Jon", "repair", "roof")
    before = w.economy.stock[label + " pantry"]["food"]
    shelter.weather(w, group)
    shelter.weather(timely, group)
    assert w.events[-1].kind == "rain damage" and w.events[-1].changes["food"] == -1
    assert w.people["Jon"].labor == 8 and timely.people["Jon"].labor == 6
    assert timely.economy.stock[label + " pantry"]["food"] == before
    end = w.at + 6 * H
    for branch in w, timely:
        while branch.at < end:
            branch.stopping = 0
            clock.advance(branch, end)
        shelter.exposure(branch)
    assert w.people["Jon"].labor == 7 and timely.people["Jon"].labor == 6
    assert w.people["Jon"].recovery.outdoors == 6 * H
    assert timely.people["Jon"].recovery.outdoors == 2 * H
    w.player = ""
    economy.transfer(w, "Jon", "outside", "coins", w.people["Jon"].coins)
    assert not maintenance.arrange(w, "Jon", "roof", "Jon", submit=clock.begin)
    economy.transfer(w, "outside", "Jon", "coins", 20)
    assert maintenance.arrange(w, "Jon", "roof", "Jon", submit=clock.begin)
    assert w.tasks["Jon"].verb == "buy"
    w.stopping = 0
    clock.advance(w, w.at + H)
    assert not roof.condition and w.tasks["Jon"].verb == "repair"
    clock.advance(w, w.at + 2 * H)
    assert roof.condition > 0 and roof.maker == "Jon"
    assert w.economy.assets[label + " roof"].quality < timely.economy.assets[label + " roof"].quality
    timely.check()
    w.check()


def test_older_edition_omits_roofs_and_disallows_repair() -> None:

    w = opening()
    w.edition = "E1"
    w.economy.assets = {k: x for k, x in w.economy.assets.items() if x.tool != "roof"}
    from living_world.simulation import housing

    housing.build(w, "South farm", "Jon")
    with pytest.raises(Invalid):
        do(w, "Jon", "repair", "roof")
    clock.advance(w, 2 * DAY)
    assert not any(x.tool == "roof" for x in w.economy.assets.values())
    w.check()


def test_shelter_condition_and_patching_are_available_in_play() -> None:
    from living_world.domain.state import Command, H
    from living_world.simulation.decisions import disabled

    w = opening()
    play.enter(w, "Jon", "")
    roof = w.economy.assets["South farm roof"]
    roof.condition = 4
    start = w.at
    for kind, text in [("inquiry", "roof"), ("action", "buy 1 boards"), ("action", "repair roof")]:
        command = play.prepare(w, Command(kind=kind, text=text))
        play.step(w, command, disabled)
        if kind == "inquiry":
            assert "4/" in w.events[-1].text and "South farm" in w.events[-1].text
    assert roof.source and roof.condition > 4 and w.at >= start + 2 * H
    assert w.people["Jon"].inventory["boards"] == 0
    w.check()
