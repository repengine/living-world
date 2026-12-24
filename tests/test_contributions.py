"""Autonomous and directed contributions, with local information and a real deadline."""

from pathlib import Path

import pytest

from living_world.application.journal import Ledger
from living_world.domain import accounts
from living_world.domain.state import DAY, Command, H, World
from living_world.settings.coast import opening
from living_world.simulation import activities, clock, housing, play
from living_world.simulation.decisions import disabled

REVIEW = 6 * DAY + 18 * H


def member(w: World, n: str) -> str:
    return w.economy.homes[w.people[n].home].rent_fund


@pytest.mark.parametrize("condition", ["short", "covered", "hungry", "too late"])
def test_an_absent_tenant_must_visit_before_learning_the_balance(
    tmp_path: Path, condition: str
) -> None:
    w = opening(layout="districts")
    w.at = REVIEW - 1
    n = "Bran"
    p = w.people[n]
    home = w.economy.homes[p.home]
    fund = member(w, n)
    p.site = "Square"
    if condition == "covered":
        accounts.transfer(w, n, fund, "coins", home.rent)
    elif condition == "hungry":
        p.hunger = 8
    elif condition == "too late":
        p.on_foot = H - 1
        p.labor = 1
    purse = p.coins
    db = Ledger(tmp_path)
    db.start("due", w)
    _, start = db.run("due", Command(kind="advance", until=REVIEW))
    assert start.people[n].coins == purse
    if condition == "too late":
        assert n not in start.tasks
        assert any(
            e.actor == n and e.kind == "route unavailable"
            for e in db.history("due", limit=start.serial)
        )
        return
    walk = start.tasks[n]
    assert walk.verb == "move" and walk.item == home.site and walk.due > start.at
    _, arrived = db.run("due", Command(kind="advance", until=walk.due))
    events = [e for e in db.history("due", limit=arrived.serial) if e.actor == n]
    assert arrived.people[n].site == home.site
    assert all(e.at >= walk.due for e in events if e.kind in {"household review", "household plan"})
    decisions = [e for e in events if e.kind == "household plan"]
    if condition == "covered":
        assert not decisions and any(e.kind == "household review" for e in events)
    else:
        assert len(decisions) == 1 and set(decisions[0].changes) == {"cover rent", "keep supplies"}
        assert decisions[0].choice == ("cover rent" if condition == "short" else "keep supplies")
    if condition == "short":
        t = arrived.tasks[n]
        assert t.verb == "store" and t.decision == decisions[0].number
        assert t.due == walk.due + H and t.holds == {n: {"coins": home.rent}}
        assert not accounts.cash(arrived, fund)
    else:
        assert n not in arrived.tasks
    rev, after = db.run("due", Command(kind="advance", until=walk.due + H))
    assert accounts.cash(after, fund) == (0 if condition == "hungry" else home.rent)
    assert after.people[n].coins == purse - (home.rent if condition == "short" else 0)
    assert Ledger(tmp_path).replay("due") == rev
    after.check()


@pytest.mark.parametrize("outcome", ["complete", "interrupted", "refuse", "no labor"])
def test_a_second_member_compares_an_expected_deposit_to_what_actually_arrived(outcome: str) -> None:
    w = opening(layout="districts")
    w.at = REVIEW - 1
    n, k = "Jon", "Vera"
    fund = member(w, n)
    accounts.transfer(w, fund, "outside", "coins", accounts.cash(w, fund) - 3)
    second = w.people[k]
    if outcome == "refuse":
        second.hunger = 8
    if outcome == "no labor":
        second.labor = 0
    before = second.coins
    clock.advance(w, REVIEW)
    assert w.tasks[n].holds == {n: {"coins": 2}}
    if outcome == "no labor":
        assert not any(e.kind == "household plan" and e.actor == k for e in w.events)
    elif outcome == "refuse":
        decision = next(e for e in w.events if e.actor == k and e.kind == "household plan")
        assert decision.choice == "keep supplies" and "share coins" in decision.changes
    else:
        assert w.tasks[k].holds == {k: {"coins": 3}}
    if outcome == "interrupted":
        activities.stop(w, n)
    clock.advance(w, REVIEW + H)
    if outcome == "interrupted":
        assert accounts.cash(w, fund) == 6 and w.tasks[k].holds == {k: {"coins": 2}}
        review = next(e for e in w.events if e.actor == k and e.kind == "reconsidered")
        again = next(e for e in w.events if e.number == w.tasks[k].decision)
        assert review.number in again.causes
        clock.advance(w, REVIEW + 2 * H)
    spent = {"complete": 3, "interrupted": 5, "refuse": 0, "no labor": 0}[outcome]
    assert accounts.cash(w, fund) == (8 if spent else 5)
    assert second.coins == before - spent and second.labor == (
        0 if outcome == "no labor" else 8 - (2 if outcome == "interrupted" else int(bool(spent)))
    )
    w.check()


def test_a_standing_deposit_cannot_change_its_destination_after_a_move() -> None:
    w = opening()
    play.enter(w, "Vera", "")
    n = w.player
    p = w.people[n]
    before = accounts.totals(w)
    play.step(w, Command(kind="order", text="in 1 minute, store 3 coins"), disabled)
    assert w.orders[0].proof == p.home + " pantry"
    housing.change_home(w, n, "Slip house")
    play.step(w, Command(kind="wait", until=60), disabled)
    assert n not in w.tasks and not w.orders
    assert any(e.kind == "missed order" and "household" in e.text for e in w.events)
    assert accounts.totals(w) == before
    w.check()
