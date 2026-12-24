"""The cost of a journey includes time to eat the packed meal and use one's jar."""

from pathlib import Path

import pytest
from community_branches import intervention
from operations import complete_activity

from living_world.application.journal import Ledger
from living_world.domain import Invalid, accounts
from living_world.domain.state import DAY, Command, H, Task, World
from living_world.research.evidence import attempts_at
from living_world.settings.coast import opening
from living_world.simulation import clock, households, play, water


def packed() -> World:
    w = opening(42)
    complete_activity(w, "Jon", "carry", "water")
    assert w.economy.jar["Jon"] == 1
    return w


@pytest.mark.parametrize("elapsed", [0, 899, 900, 959, 960])
def test_retracing_the_road_only_spends_the_finished_intervals(elapsed: int) -> None:
    w = packed()
    n = "Jon"
    start = w.at
    total = accounts.totals(w)
    portions = accounts.available(w, n, "food")
    trip = clock.travel(w, n, w.towns[1])
    assert accounts.possessed(w, n)["food"] == portions
    assert accounts.available(w, n, "food") == portions - 1
    assert not w.economy.eaten.get(n)
    if elapsed:
        clock.advance(w, start + elapsed)
    ate = int(elapsed >= 900)
    drank = int(elapsed >= 960)
    assert w.economy.eaten.get(n, 0) == ate and w.economy.drink_credit.get(n, 0) == drank
    assert accounts.free_jar(w, n) == 1 - ate
    w.check()
    clock.turn_back(w, n)
    assert accounts.available(w, n, "food") == portions - ate
    assert accounts.free_jar(w, n) == 1 - drank
    if elapsed:
        clock.advance(w, start + 2 * elapsed)
    assert n not in w.travel and n not in w.tasks
    assert accounts.totals(w)["food"] == total["food"] - ate
    result = next(e.resolution for e in w.events if e.resolution and e.resolution.attempt == trip.cause)
    assert result and result.elapsed == 2 * elapsed and result.interrupted
    assert result.completed is False and w.people[n].town == w.towns[0]
    w.check()


@pytest.mark.parametrize("late", [False, True])
def test_the_midnight_boundary_consumes_only_a_complete_meal(late: bool) -> None:
    w = opening(42)
    n = "Vera"
    home = households.table(w, n)
    water.collect(w, w.people[n].town, 1)
    w.economy.cisterns[home] = 1
    w.at = DAY - 900 + int(late)
    clock.travel(w, n, w.towns[1])
    clock.advance(w, DAY)
    prior = w.economy.exposures[n]
    assert prior.traveler and prior.eaten == int(not late) and prior.missed == 2 + int(late)
    assert not prior.drank and not w.economy.eaten.get(n)
    clock.advance(w, DAY + 120)
    assert w.economy.eaten.get(n, 0) == int(late)
    assert not w.economy.drink_credit.get(n) and w.economy.cisterns[home] == 1
    w.check()


def test_a_saved_break_is_occupied_and_can_be_cancelled_without_turning_back(tmp_path: Path) -> None:
    w = packed()
    n = "Jon"
    db = Ledger(tmp_path)
    db.start("base", w)
    db.enter("base", "road", n)
    db.run("road", Command(kind="order", text="in 1 minute, travel Alderwick"))
    rev, meal = db.run("road", Command(kind="wait", until=H + 61))
    assert "packed portion" in play.scene(meal)
    assert db.replay("road") == rev
    with pytest.raises(Invalid):
        clock.begin(meal, Task(actor=n, verb="work", item="fish"))
    leg = meal.travel[n]
    assert leg.stopover and leg.stopover.holds
    leg.stopover.verb = "work"
    with pytest.raises(Invalid):
        meal.check()
    _, drink = Ledger(tmp_path).run("road", Command(kind="wait", until=H + 961))
    assert "drinking from your jar" in play.scene(drink)
    assert not accounts.free_jar(drink, n)
    assert drink.economy.eaten[n] == 1 and not drink.economy.drink_credit.get(n)
    drink.check()
    db.run("road", Command(kind="action", text="cancel"))
    rev, done = db.run("road", Command(kind="wait", until=leg.due))
    assert done.people[n].town == w.towns[1] and accounts.free_jar(done, n) == 1
    assert not done.economy.drink_credit.get(n) and done.economy.eaten[n] == 1
    history = db.history("road", limit=done.serial)
    assert intervention(history, n, H + 60) == (leg.cause, "executed")
    assert any(
        e.resolution
        and e.resolution.operation == "drink"
        and e.resolution.interrupted
        and e.resolution.elapsed == 1
        for e in history
    )
    assert db.replay("road") == rev
    done.check()


def test_simultaneous_attempts_need_a_real_trigger_to_establish_a_single_intervention() -> None:
    w = opening()
    n = "Jon"
    leg = clock.travel(w, n, w.towns[1])
    assert leg.stopover
    assert [e.number for e in attempts_at(w.events, n, 0)] == [leg.cause]
    start = next(e for e in w.events if e.number == leg.stopover.cause)
    assert start.engagement and start.engagement.trigger == leg.cause and leg.cause in start.causes
    start.engagement.trigger = 0
    with pytest.raises(Invalid, match="one intervention"):
        intervention(w.events, n, 0)
    start.engagement.trigger = leg.cause
    start.causes.remove(leg.cause)
    with pytest.raises(Invalid, match="one intervention"):
        intervention(w.events, n, 0)
