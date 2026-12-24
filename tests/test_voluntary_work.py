"""What a person can still do for someone else after working for the day."""

from pathlib import Path

import pytest
from operations import complete_activity

from living_world.application.journal import Ledger
from living_world.domain import accounts
from living_world.domain.state import Command, H, World
from living_world.settings.coast import opening
from living_world.simulation import clock, livelihoods


def shortage(minutes: int, interested: bool, *, unfilled: int = 5) -> World:
    w = opening(42, False)
    town = w.towns[0]
    w.services[town]["work:build"] = "Yard"
    w.ways[town]["Yard"].minutes = minutes
    p = w.people["Bess"]
    p.traits.update(empathy=96 if interested else 12, diligence=98)
    p.customs["sharing"] = 80 if interested else 15
    clock.advance(w, 15 * H)
    assert p.routine.choice == "build" and p.site == "Square"
    assert p.labor == 4 and w.economy.days_worked[p.name] == w.day
    # A real partial purchase, not an assigned appeal or a job for Bess.
    accounts.endow(w, "Alys", 100, {})
    on_sale = accounts.available(w, town + " market", "boards")
    complete_activity(w, "Alys", "buy", "boards", units=on_sale + unfilled)
    assert w.economy.markets[town].unfilled.get("boards", 0) == unfilled
    assert not accounts.available(w, town + " market", "boards")
    return w


@pytest.mark.parametrize(
    "minutes,interested,unfilled", [(14, True, 5), (15, True, 5), (14, False, 5), (14, True, 0)]
)
def test_extra_work_depends_on_discovery_time_and_choice(
    tmp_path: Path, minutes: int, interested: bool, unfilled: int
) -> None:
    w = shortage(minutes, interested, unfilled=unfilled)
    n = "Bess"
    town = w.towns[0]
    market = town + " market"
    paid = w.economy.wages[n]
    assert any("5 boards" in line for line in livelihoods.postings(w, n)) == bool(unfilled)
    db = Ledger(tmp_path)
    db.start("stall", w)
    _, at = db.run("stall", Command(kind="advance", until=17 * H))
    decisions = [e for e in at.events if e.kind == "volunteer decision" and e.actor == n]
    want = bool(unfilled) and minutes == 14 and interested
    if not unfilled:
        assert not decisions
    else:
        [d] = decisions
        [notice] = [e for e in at.events if e.kind == "market request" and e.actor == n]
        assert (
            notice.changes == {"boards": 5} and notice.number in d.causes and "Alys" not in notice.text
        )
        assert d.comparison and not d.for_viewer("Alys")
        option = d.comparison.options["build"]
        assert notice.number in option.basis
        if minutes == 15:
            assert (
                option.excluded
                and "walk" in option.excluded
                and d.comparison.outcome == "no alternative"
            )
        else:
            assert not option.excluded and option.action == "work"
            assert d.comparison.outcome == (
                "chose an alternative" if interested else "preferred routine"
            )
            assert "drinking water" in option.reason
        assert (d.choice == "build") == want
        if want:
            assert at.tasks[n].verb == "collect supplies" and at.journeys[n].decision == d.number
            assert not at.economy.stock[market]["boards"]
    rev, after = Ledger(tmp_path).run("stall", Command(kind="advance", until=22 * H))
    events = [e for e in after.events if e.actor == n]
    orders = [e for e in events if e.kind == "work order"]
    assert len(orders) == int(want)
    if want:
        [work] = [e for e in events if e.kind == "work"]
        [delivery] = [e for e in events if e.kind == "load delivered"]
        [receipt] = [e for e in events if e.kind == "market contribution"]
        assert work.site == "Yard" and work.at == orders[0].at + 14 * 60 + 4 * H
        assert work.changes == {"hours": -4, "wood": -2, "boards": 3}
        assert receipt.at == delivery.at == work.at + 16 * 60 and delivery.site == "Square"
        assert {work.number, delivery.number} <= set(receipt.causes)
        assert after.economy.markets[town].fallback["second shift"] == 1
    assert accounts.available(after, market, "boards") == 3 * int(want)
    assert after.economy.wages[n] == paid and not after.economy.owed(market, n)
    assert db.replay("stall") == rev


def test_an_accepted_contribution_can_lose_access_before_the_worker_leaves() -> None:
    w = shortage(14, True)
    n = "Bess"
    town = w.towns[0]
    shop = town + " market"
    wood = accounts.available(w, shop, "wood")
    clock.advance(w, 17 * H)
    assert w.tasks[n].verb == "collect supplies"
    assert accounts.available(w, shop, "wood") == wood - 2
    complete_activity(w, "Mira", "reserve", "freeze payroll", units=1)
    clock.advance(w, 17 * H + 60)
    assert n not in w.economy.loads and n not in w.journeys
    assert accounts.available(w, shop, "wood") == wood and not accounts.available(w, shop, "boards")
    assert any(e.kind == "journey impeded" and e.actor == n and e.at == w.at for e in w.events)
    assert not w.economy.markets[town].fallback.get("second shift")
    w.check()
