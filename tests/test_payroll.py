"""Reconcile private receipts against cash, held redemptions, estates and actual output."""

from pathlib import Path

import pytest
from community_audit import panel
from settlements import district

from living_world.application.journal import Ledger
from living_world.domain import Invalid, accounts
from living_world.domain.state import DAY, Command, H, Task, World
from living_world.settings.coast import opening
from living_world.simulation import activities, clock, kin, payroll


def defund(w: World) -> str:
    market = w.towns[0] + " market"
    accounts.transfer(w, market, w.towns[0], "coins", accounts.cash(w, market))
    return market


def test_distinct_work_review_follows_delivery_then_its_own_cash_through_the_weekly_run(
    tmp_path: Path,
) -> None:
    w = district()
    shop = defund(w)
    db = Ledger(tmp_path)
    db.start("credit", w)
    n = "Ewan"

    def shifts() -> list[dict[str, object]]:
        return [
            row
            for row in panel(Ledger(tmp_path), "credit", 1000, "all-choices")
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
    # A further five days produce a single payment covering three older
    # jobs and part of a fourth. Weekly settlement clears the remainder.
    _, prior = db.run("credit", Command(kind="advance", until=6 * DAY))
    assert prior.economy.owed(shop, n) == 3
    assert prior.economy.wages[n] == 6 + 4 + 4 + 1 + 3  # also one service for another payer
    _, after = db.run("credit", Command(kind="advance", until=7 * DAY))
    assert not after.economy.owed(shop, n) and after.economy.wages[n] == prior.economy.wages[n] + 3
    reports = shifts()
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
    assert [r[-1]["coins"] for r in records] == [6, 4, 4, 3]
    assert len({r[-1]["event"] for r in records[:3]}) == 1
    assert records[-1][1]["coins"] == 1 and records[-1][1]["balance"] == 3
    assert records[-1][-1]["event"] > records[0][-1]["event"]
    assert len({r[-1]["performance"] for r in records}) == 4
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
