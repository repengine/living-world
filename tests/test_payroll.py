"""Reconcile private receipts against cash, held redemptions, estates and actual output."""

from pathlib import Path

import pytest
from community_audit import panel
from settlements import district

from living_world.application.journal import Ledger
from living_world.domain import Invalid, accounts
from living_world.domain.resources import Payable
from living_world.domain.state import DAY, Command, Event, H, Task, World
from living_world.settings.coast import opening
from living_world.simulation import activities, clock, kin, livelihoods, mandates, payroll


def defund(w: World) -> str:
    market = w.towns[0] + " market"
    accounts.transfer(w, market, w.towns[0], "coins", accounts.cash(w, market))
    return market


def test_distinct_work_review_follows_market_delivery_separately_from_town_pay(
    tmp_path: Path,
) -> None:
    w = district()
    shop = defund(w)
    # Keep the missing export income explicit, even though the landing is now reachable.
    clock.block(w, "outside", 8)
    db = Ledger(tmp_path)
    db.start("credit", w)
    n = "Ewan"

    def shifts(line: str = "credit") -> list[dict[str, object]]:
        return [
            row
            for row in panel(Ledger(tmp_path), line, 1000, "all-choices")
            if row["mode"] == "work decision" and row["actor"] == n and row["choice"] == "fish"
        ]

    _, delivery = db.run("credit", Command(kind="advance", until=647 * 60))
    [order] = shifts()
    assert order["performance"] == "completed" and not delivery.economy.wages.get(n)
    before = order["settlements"]
    assert isinstance(before, list)
    assert [(s["stage"], s["balance"], s["coins"]) for s in before] == [
        ("awaiting delivery", 6, 0),
        ("due", 6, 0),
    ]
    [source] = delivery.economy.payables[shop][n].keys()
    assert {s["performance"] for s in before} == {source}
    # A different employer can pay for a new performance while these three
    # bills are still outstanding. No payment from them goes to the first job.
    _, prior = db.run("credit", Command(kind="advance", until=6 * DAY))
    assert prior.economy.owed(shop, n) == 6 + 4 + 4 and prior.economy.wages[n] == 3
    assert any(e.actor == n and e.choice == "service" for e in prior.events)
    paid = [
        s for e in prior.events if e.actor == n and e.kind == "wage" for s in e.settlements if s.coins
    ]
    pension = [s for e in prior.events if e.actor == n and e.kind == "allowance" for s in e.settlements]
    assert [s.coins for s in pension] == [2] * 6
    assert not ({s.performance for s in pension} & set(prior.economy.payables[shop][n]))
    assert [(s.payer, s.coins, s.balance) for s in paid] == [(w.towns[0], 3, 0)]
    assert paid[0].performance not in prior.economy.payables[shop][n]
    assert list(prior.economy.payables[shop][n])[0] == source
    # A sale settled just before this delivery changes which bills can be met.
    # A sibling without that sale must not leak into the reconstructed history.
    _, morning = db.run("credit", Command(kind="advance", until=6 * DAY + 570 * 60))
    rev, ordinary = db.run("credit", Command(kind="advance", until=7 * DAY))
    completion = 6 * DAY + 647 * 60
    assert ordinary.economy.wages[n] == 3 + 6 + 4 + 4 + 4 and not ordinary.economy.owed(shop, n)
    assert db.replay("credit") == rev
    # Preserve the actual prior shifts. Determine the bill for the other
    # workers ahead of Ewan from a solvent copy of this morning. It depends
    # on the jobs those people decided to take, even in preceding days.
    morning.events = db.history("credit", limit=ordinary.serial, before=morning.serial + 1)
    assert len(morning.events) == morning.serial
    cash = accounts.cash(morning, shop)
    rich = morning.model_copy(deep=True)
    accounts.transfer(rich, rich.towns[0], shop, "coins", 100)
    db.start("solvent", rich)
    _, funded = db.run("solvent", Command(kind="advance", until=completion))
    arrears, wage = [e for e in funded.events if e.actor == n and e.kind in {"wage", "paid arrears"}]
    assert (arrears.kind, arrears.at, arrears.changes["coins"]) == ("paid arrears", completion, 14)
    assert (wage.kind, wage.at, wage.changes["coins"]) == ("wage", completion, 4)
    assert funded.economy.wages[n] == 3 + 6 + 4 + 4 + 4 and not funded.economy.owed(shop, n)
    other = [
        (e.at, s.coins)
        for e in funded.events
        if e.number < arrears.number
        for s in e.settlements
        if s.payer == shop and s.coins
    ]
    ahead = sum(coins for _, coins in other)
    assert ahead > 1
    expected = min(18, max(0, cash - ahead))
    actual = [
        (e.at, e.kind, e.changes["coins"])
        for e in ordinary.events
        if e.actor == n and e.kind in {"wage", "paid arrears"}
    ]
    assert actual == [
        *([(completion, "paid arrears", min(expected, 14))] if expected else []),
        (completion, "wage", max(0, expected - 14)),
        *([(7 * DAY, "paid arrears", 18 - expected)] if expected < 18 else []),
    ]
    # Set the opening till one coin short of reaching Ewan at all.
    delta = cash - (ahead - 1)
    if delta:
        a, b = (shop, w.towns[0]) if delta > 0 else (w.towns[0], shop)
        accounts.transfer(morning, a, b, "coins", abs(delta))
    db.start("restricted", morning)

    def purchase(line: str, quantity: int) -> World:
        db.enter("restricted", line, visitor="Gwyn")
        db.run(line, Command(kind="action", text="walk to Market"))
        _, customer = db.run(line, Command(kind="action", text=f"buy {quantity} grain"))
        assert customer.people["Gwyn"].inventory["grain"] == quantity
        previous = sum(coins for at, coins in other if at <= customer.at)
        assert customer.economy.cash[shop] == ahead - 1 - previous + quantity
        while customer.at < 7 * DAY:
            last_time = customer.at
            _, customer = db.run(line, Command(kind="wait", until=7 * DAY))
            assert last_time < customer.at
        customer.check()
        return customer

    # Ewan is behind other suppliers in the queue. A small purchase covers
    # part of his first catch. A larger one reaches the last catch instead.
    small = purchase("small", 3)
    [partial, residue] = [
        (e.at, s.coins, s.balance)
        for e in db.history("small", limit=small.serial)
        if e.actor == n and e.kind == "paid arrears"
        for s in e.settlements
        if s.performance == source
    ]
    assert partial == (6 * DAY + 647 * 60, 2, 4) and residue == (7 * DAY, 4, 0)
    assert small.economy.wages[n] == 3 + 6 + 4 + 4 + 4
    after = purchase("customer", 16)
    rev, alone = db.run("restricted", Command(kind="advance", until=7 * DAY))
    assert alone.economy.wages[n] == 3 + 6 + 4 + 4 + 4
    [weekly] = [e for e in alone.events if e.actor == n and e.kind == "paid arrears"]
    assert weekly.at == 7 * DAY and weekly.settlements[0].performance == source
    assert [(s.coins, s.balance) for s in weekly.settlements] == [(6, 0), (4, 0), (4, 0), (4, 0)]
    assert all(s.payer == shop for s in weekly.settlements)
    assert "Gwyn" not in alone.people and Ledger(tmp_path).replay("restricted") == rev
    assert not after.economy.owed(shop, n) and after.economy.wages[n] == 3 + 6 + 4 + 4 + 4
    reports = shifts("customer")
    assert reports[0]["id"] == order["id"] and reports[0]["activities"] == order["activities"]
    assert reports[0]["results"] == order["results"]
    records = []
    for r in reports:
        rows = r["settlements"]
        assert isinstance(rows, list)
        assert r["benefit"] is None and r["performance"] == "completed"
        assert len({s["performance"] for s in rows}) == 1
        assert rows[0]["balance"] == sum(s["coins"] for s in rows)
        assert rows[-1]["balance"] == 0
        changes = r["changes"]
        assert isinstance(changes, list)
        assert not any(item["kind"] == "paid arrears" for item in changes)
        assert [item["changes"]["coins"] for item in changes if item["kind"] == "wage"] == [
            rows[1]["coins"]
        ]
        records.append(rows)
    assert [sum(s["coins"] for s in r) for r in records] == [6, 4, 4, 4]
    assert len({r[-1]["event"] for r in records[:3]}) == 1
    assert [(s["coins"], s["balance"]) for s in records[-1]] == [(0, 4), (1, 3), (3, 0)]
    assert records[-1][-1]["event"] > records[-1][1]["event"] > records[0][-1]["event"]
    assert all(s["payer"] == shop for rows in records for s in rows)
    assert len({r[-1]["performance"] for r in records}) == 4
    assert db.replay("customer") > 0 and db.replay("small") > 0
    after.check()


def test_claim_on_two_bills_holds_only_these_shares_and_cannot_substitute_new_earnings() -> None:
    w = opening()
    shop = defund(w)
    n = "Alys"
    payroll.claim(w, shop, n, 1)
    payroll.claim(w, shop, n, 4)
    first, second = w.economy.payables[shop][n]
    clock.begin(w, Task(actor=n, verb="redeem", item="food", units=3))
    parcel = w.tasks[n].parcel
    assert parcel and parcel.claims == {first: 1, second: 2}
    accounts.transfer(w, w.towns[0], shop, "coins", 5)
    assert payroll.collect(w, shop, n) == 2
    [part] = w.events[-1].settlements
    assert part.performance == second and part.coins == part.balance == 2
    clone = w.model_copy(deep=True)
    activities.stop(clone, n, suspend=True)
    assert payroll.collect(clone, shop, n) == 3
    payroll.claim(clone, shop, n, 5)
    with pytest.raises(Invalid, match="unpaid wage"):
        activities.resume(clone, n)
    assert clone.people[n].arrears == 5 and n not in clone.economy.in_kind
    clock.advance(w, H)
    credits = next(e.settlements for e in w.events if e.kind == "payment in kind")
    assert [(s.performance, s.redeemed, s.coins, s.balance) for s in credits] == [
        (first, 1, 0, 0),
        (second, 2, 0, 0),
    ]
    assert not w.people[n].arrears and not w.economy.wages.get(n)
    w.check()
    clone.check()


def test_succession_preserves_the_worker_and_never_pays_the_heir_twice() -> None:
    w = district()
    clock.advance(w, 631 * 60)
    shop = w.towns[0] + " market"
    n = "Ewan"
    source = w.economy.loads[n].performance
    kin.death(w, n, "accident")
    heir = w.society.estates[n]
    claim = w.economy.payables[shop][heir][source]
    assert claim.worker == n and claim.amount == 7
    before = w.people[heir].coins
    income = w.economy.wages.get(heir)
    assert payroll.collect(w, shop, heir) == 7 and not payroll.collect(w, shop, heir)
    assert w.people[heir].coins == before + 7 and w.economy.wages.get(heir) == income
    changes = [s for e in w.events for s in e.settlements if s.performance == source]
    assert [r.stage for r in changes] == ["awaiting delivery", "due", "succession", "cash"]
    assert changes[-1].coins == 7 and changes[-1].recipient == heir
    w.check()


def test_even_balanced_totals_cannot_duplicate_a_specific_unpaid_performance() -> None:
    w = opening()
    shop = defund(w)
    payroll.claim(w, shop, "Alys", 3)
    w.economy.payables[shop]["Fara"] = w.economy.payables[shop]["Alys"].copy()
    w.people["Fara"].arrears += 3
    with pytest.raises(Invalid, match="duplicate unpaid"):
        w.check()


def test_single_cash_receipt_can_span_four_claims_and_only_the_residue_reaches_weekly_settlement() -> (
    None
):
    w = opening()
    w.at = 7 * DAY - 1
    shop = defund(w)
    n = "Mira"
    for qty in (6, 4, 4, 4):
        assert not payroll.claim(w, shop, n, qty)
    ids = list(w.economy.payables[shop][n])
    before = w.people[n].coins
    accounts.transfer(w, w.towns[0], shop, "coins", 15)
    assert payroll.collect(w, shop, n) == 15
    partial = w.events[-1]
    assert partial.kind == "paid arrears"
    assert [(s.performance, s.coins, s.balance) for s in partial.settlements] == list(
        zip(ids, [6, 4, 4, 1], [0, 0, 0, 3], strict=True)
    )
    assert w.economy.owed(shop, n) == w.people[n].arrears == 3
    assert w.people[n].coins == before + 15
    accounts.transfer(w, w.towns[0], shop, "coins", 3)
    clock.advance(w, 7 * DAY)
    [later] = [
        e for e in w.events if e.number > partial.number and e.kind == "paid arrears" and e.actor == n
    ]
    [last] = later.settlements
    assert (last.performance, last.coins, last.balance) == (ids[-1], 3, 0)
    assert not w.economy.owed(shop, n) and not payroll.collect(w, shop, n)
    assert not w.economy.wages.get(n)  # These were allowances, never shifts.
    w.check()


@pytest.mark.parametrize("extra", [0, 1])
def test_distinct_work_review_follows_delivery_then_its_own_cash_even_after_private_work(
    tmp_path: Path,
    extra: int,
) -> None:
    w = district()
    if extra:
        accounts.endow(w, "Ewan", 0, {"food": extra})
    shop = defund(w)
    # Keep the missing export income explicit, even though the landing is now reachable.
    clock.block(w, "outside", 8)
    town = w.towns[0]
    w.economy.hiring[town].revoked = True
    db = Ledger(tmp_path)
    db.start("private", w)
    n = "Ewan"
    _, prior = db.run("private", Command(kind="advance", until=6 * DAY))
    amount = 14 if extra else 12
    assert prior.economy.owed(shop, n) == amount and not prior.economy.wages.get(n)
    claims = prior.economy.payables[shop][n]
    assert [d.amount for d in claims.values()] == [amount - 8, 4, 4]
    earlier = [e for e in prior.events if e.actor == n and e.kind == "payment in kind"]
    assert len(earlier) == int(not extra)
    if earlier:
        [part] = earlier[0].settlements
        assert (part.performance, part.redeemed, part.balance) == (min(claims), 2, 4)
        assert earlier[0].changes["food"] == 1
    private = next(e for e in prior.events if e.actor == n and e.choice == "own fish")
    work = next(
        e for e in prior.events if e.actor == n and e.kind == "work" and e.number > private.number
    )
    assert work.skill == "fish" and work.beneficiary == n and work.changes["fish"] > 0
    assert work.number not in claims and private.number > max(claims)
    choices = [
        r
        for r in panel(Ledger(tmp_path), "private", 1000, "all-choices")
        if r["actor"] == n and r["mode"] == "work decision"
    ]
    [own] = [r for r in choices if r["choice"] == "own fish"]
    assert own["performance"] == "completed" and not own["settlements"]
    # The first six days are autonomous. Now enter as the worker and test
    # the exact fully paid delivery independently of the choice of shift.
    db.enter("private", "delivery", n)
    revision, after = db.run("delivery", Command(kind="action", text="travel for work paid fish"))
    assert accounts.cash(prior, shop) == (61 if extra else 122)
    wage = 4 if extra else 5
    assert not after.economy.owed(shop, n) and after.economy.wages[n] == amount + wage
    events = [e for e in after.events if e.actor == n]
    [arrears] = [e for e in events if e.kind == "paid arrears"]
    [payment] = [e for e in events if e.kind == "wage"]
    assert [(s.performance, s.coins, s.balance) for s in arrears.settlements] == [
        (k, b.amount, 0) for k, b in claims.items()
    ]
    [bill] = payment.settlements
    assert bill.coins == wage and not bill.balance and bill.payer == shop
    assert bill.performance > work.number and payment.number > arrears.number
    assert len({*claims, bill.performance}) == 4 and payment.changes["coins"] == wage
    assert db.load("private")[1].economy.owed(shop, n) == amount
    if not extra:
        rev, autonomous = db.run("private", Command(kind="advance", until=7 * DAY))
        check_redemptions(autonomous, shop, n, list(claims))
        assert db.replay("private") == rev
    assert Ledger(tmp_path).replay("delivery") == revision
    after.check()


def mixed_meal(meal: Event, bought: Event, redeemed: Event) -> None:
    assert {redeemed.number, bought.number} <= set(meal.causes)
    assert all(not line.store and line.item == "food" for line in meal.stock)
    assert sum(line.units for line in meal.stock if line.source == bought.number) == 1
    assert sum(line.units for line in meal.stock if line.source == redeemed.number) == 2
    assert sum(line.units for line in meal.stock) == 3


def check_redemptions(w: World, shop: str, n: str, claims: list[int]) -> None:
    # The same amounts cannot be credited to a diner, another person and cash.
    events = [e for e in w.events if e.actor == n]
    first_food, later_food = [e for e in events if e.kind == "payment in kind"]
    [helped] = [e for e in events if e.kind == "assistance"]
    assert helped.counterparty == "Iona" and helped.changes == {"food": 2}
    assert first_food.number < helped.number < later_food.number
    assert any(
        e.kind == "attempt" and first_food.number in e.causes and e.number in helped.causes
        for e in events
    )
    assert sum(line.units for line in helped.stock if line.source == first_food.number) == 2
    assert all(line.store == "Iona" for line in helped.stock)
    for food, key in zip((first_food, later_food), claims[:2], strict=True):
        [part] = food.settlements
        assert food.changes["food"] == 2 and part.stage == "redemption" and not part.coins
        assert (part.payer, part.performance, part.redeemed, part.balance) == (shop, key, 4, 0)
    [meal] = [e for e in events if e.kind == "meal"]
    [bought] = [e for e in events if e.kind == "food collection"]
    assert first_food.number not in meal.causes
    mixed_meal(meal, bought, later_food)
    assert w.economy.exposures[n].eaten == 3
    [paid] = [e for e in events if e.kind == "paid arrears"]
    assert [(s.payer, s.performance, s.coins, s.balance) for s in paid.settlements] == [
        (shop, claims[2], 4, 0)
    ]
    assert w.economy.wages[n] == 4 and not w.economy.owed(shop, n)
    w.check()


def test_a_past_shortfall_changes_only_the_offers_from_the_same_employer() -> None:
    w = opening(42, False)
    n = "Ewan"
    p = w.people[n]
    town = p.town
    shop = defund(w)
    clock.begin(w, Task(actor=n, verb="work", work_for="paid", item="fish"))
    clock.advance(w, w.tasks[n].due)
    assert p.arrears and p.development.inclination("pay from " + shop, w.day) < 0
    private = w.model_copy(deep=True)
    accounts.transfer(private, town, "outside", "coins", private.treasury[town])
    for z, employer in ((w, town), (private, shop)):
        assert mandates.wage(z, n, "service")[0] == employer
        options = livelihoods.alternatives(z, n, [], livelihoods.forecast(z, town))
        assert ("trouble getting paid" in options["service"][1]) == (employer == shop)
        assert "trouble getting paid" in options["fish"][1]
        z.check()


def check_new_wage(w: World, n: str, shop: str, bills: dict[int, Payable], wage: int) -> Event:
    assert not w.economy.owed(shop, n)
    [decision] = [e for e in w.events if e.actor == n and e.kind == "work decision" and e.at >= 6 * DAY]
    assert decision.choice == "fish" and decision.comparison
    expected = decision.comparison.expectation
    assert expected and expected.wanted == {"coins": wage}
    [offer] = [
        e
        for e in w.events
        if e.kind == "shift quote" and e.number in decision.comparison.options["fish"].basis
    ]
    assert offer.changes["fish"] == wage
    [latest] = [e for e in w.events if e.actor == n and e.kind == "wage" and e.at >= 6 * DAY]
    [fresh] = latest.settlements
    assert fresh.payer == shop and fresh.performance not in bills and fresh.coins == wage
    assert latest.changes == {"earned": wage, "coins": wage} and not fresh.balance
    performed = w.current_event(fresh.performance)
    assert performed and performed.skill == "fish" and performed.beneficiary == shop
    assert any(
        e.kind == "load delivered" and performed.number in e.causes and e.number < latest.number
        for e in w.events
    )
    assert w.economy.wages[n] == 3 + 6 + 4 + 4 + wage
    [settled] = [e for e in w.events if e.actor == n and e.kind == "paid arrears"]
    assert settled.number < latest.number
    assert [(s.performance, s.coins) for s in settled.settlements] == [
        (k, b.amount) for k, b in bills.items()
    ]
    w.check()
    return latest


@pytest.mark.parametrize("town_hiring", [False, True])
def test_a_defunded_shop_with_live_trade_and_real_private_alternatives(town_hiring: bool) -> None:
    w = district()
    shop = defund(w)
    n = "Ewan"
    town = w.towns[0]
    w.economy.hiring[town].revoked = not town_hiring
    clock.advance(w, 2 * DAY)
    claims = {k: b.model_copy() for k, b in w.economy.payables[shop][n].items()}
    assert [charge.amount for charge in claims.values()] == [6, 4]
    exports = [x for x in w.economy.freight if x.sender == shop and x.buyer == "outside"]
    assert sum(x.paid for x in exports) == 26 and {x.agent for x in exports} == {"Mira"}
    assert not w.economy.wages.get(n)
    clock.advance(w, 5 * DAY)
    bills = {k: b.model_copy() for k, b in w.economy.payables[shop][n].items()}
    assert {k: bills[k] for k in claims} == claims
    [third] = [k for k in bills if k not in claims]
    assert bills[third].amount == 4
    prior = w.current_event(third)
    assert prior and prior.actor == n and prior.skill == "fish" and prior.beneficiary == shop
    [receipt] = [e for e in w.events if e.kind == "wage" and third in e.causes]
    assert receipt.changes == {"coins": 0, "earned": 4}
    assert any(
        e.kind == "load delivered" and third in e.causes and e.number < receipt.number for e in w.events
    )
    [decision] = [
        e for e in w.events if e.actor == n and e.at // DAY == 2 and e.kind == "work decision"
    ]
    assert decision.comparison
    if town_hiring:
        assert decision.choice == "service" and w.economy.wages[n] == 3
        assert w.people[n].development.aims["independence"].stage == "deferred"
        [town_payment] = [
            e for e in w.events if e.actor == n and e.kind == "wage" and e.changes["coins"]
        ]
        assert town_payment.settlements[0].payer == town
        assert town_payment.settlements[0].performance not in bills
    else:
        assert decision.comparison.options["service"].excluded and not w.economy.wages.get(n)
        [own] = [x for x in w.events if x.actor == n and x.choice == "own fish"]
        assert "fish" in own.changes and own.changes["fish"] < own.changes["own fish"]
        [catch] = [e for e in w.events if e.kind == "work" and e.actor == n and e.number > own.number]
        assert catch.beneficiary == n and catch.changes["fish"] > 0 and catch.number not in bills
    clock.advance(w, 6 * DAY)
    assert w.economy.payables[shop][n] == bills
    if town_hiring:
        # Yesterday's trade affects the till. Change only the cash on hand
        # immediately before this worker gets to the counter. Earlier bills
        # must be identical on both sides of the wage threshold.
        clock.advance(w, 6 * DAY + 374 * 60)
        assert w.tasks[n].verb == "move" and w.tasks[n].due == w.at + 60
        opening_cash = accounts.cash(w, shop)
        for budget, wage in ((99, 4), (100, 5)):
            adjacent = w.model_copy(deep=True)
            if delta := opening_cash - budget:
                sender, recipient = (shop, town) if delta > 0 else (town, shop)
                accounts.transfer(adjacent, sender, recipient, "coins", abs(delta))
            assert accounts.cash(adjacent, shop) == budget
            clock.advance(adjacent, 7 * DAY - 1)
            check_new_wage(adjacent, n, shop, bills, wage)
    clock.advance(w, 7 * DAY - 1)
    first = min(bills)
    if town_hiring:
        latest = check_new_wage(w, n, shop, bills, 5 if opening_cash >= 100 else 4)
    else:
        assert not w.economy.wages.get(n) and w.economy.owed(shop, n) == 10
        [food] = [e for e in w.events if e.actor == n and e.kind == "payment in kind"]
        [part] = food.settlements
        assert part.stage == "redemption" and not part.coins and food.changes["food"] == 2
        assert (part.payer, part.performance, part.redeemed, part.balance) == (shop, first, 4, 2)
        [meal] = [e for e in w.events if e.actor == n and e.kind == "meal" and e.at > food.at]
        [bought] = [
            e for e in w.events if e.actor == n and e.kind == "food collection" and e.at > 6 * DAY
        ]
        mixed_meal(meal, bought, food)
        assert w.economy.exposures[n].eaten == 2  # The previous completed day.
    clock.advance(w, 7 * DAY)
    if not town_hiring:
        assert w.economy.exposures[n].eaten == 3
    [paid] = [x for x in w.events if x.actor == n and x.kind == "paid arrears"]
    assert [(s.payer, s.performance, s.coins, s.balance) for s in paid.settlements] == [
        (shop, k, b.amount if town_hiring or k != first else 2, 0) for k, b in bills.items()
    ]
    if town_hiring:
        assert paid.number < latest.number
    else:
        assert paid.at == 7 * DAY and w.economy.wages[n] == 10
    assert not w.economy.owed(shop, n)
    w.check()


@pytest.mark.parametrize("funded", [False, True])
def test_a_worker_can_remember_missed_pay_when_weighing_different_work(
    tmp_path: Path, funded: bool
) -> None:
    w = district()
    shop = w.towns[0] + " market"
    if not funded:
        defund(w)
    clock.block(w, "outside", 8)
    db = Ledger(tmp_path)
    db.start("work", w)
    rev, end = db.run("work", Command(kind="advance", until=5 * DAY))
    n = "Kit"
    records = {e.number: e for e in end.events if e.actor == n}
    today = [e for e in records.values() if 4 * DAY <= e.at < 5 * DAY]
    [review] = [e for e in today if e.kind == "work decision"]
    [shift] = [e for e in today if e.kind == "work"]
    assert not review.audience and review.for_viewer("Iona") is None
    assert "hearth" in review.changes
    if funded:
        assert "hearth" not in review.influences and review.choice == shift.skill == "hearth"
        assert shift.beneficiary == shop and shift.changes["food"] > 0
        [hand] = [e for e in today if e.kind == "load delivered"]
        assert (
            shift.number in hand.causes
            and hand.resolution
            and hand.resolution.decision == review.number
        )
        [wage] = [e for e in today if e.kind == "wage"]
        assert shift.number in wage.causes and wage.changes["coins"] == wage.changes["earned"] > 0
    else:
        [prior] = review.influences["hearth"]
        assert prior.issue == "pay from " + shop and prior.immediate < 0 and prior.lasting < 0
        assert set(prior.sources) <= set(review.causes)
        earlier = [records[event] for event in prior.sources]
        assert len({e.at // DAY for e in earlier}) == 4
        assert all(
            e.kind == "wage" and not e.changes["coins"] and e.changes["earned"] > 0 for e in earlier
        )
        assert review.choice == "own fish" and "own fish" not in review.influences
        # A local score comparison. The funded history also changes cash and available work.
        assert (
            review.changes["hearth"]
            < review.changes["own fish"]
            < review.changes["hearth"] - prior.lasting
        )
        assert shift.beneficiary == n and shift.skill == "fish" and shift.changes["fish"] > 0
        assert shift.resolution and shift.resolution.decision == review.number
        assert end.people[n].arrears > 0
    assert Ledger(tmp_path).replay("work") == rev
