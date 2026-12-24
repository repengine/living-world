"""Water can be carried for later use or served to a person who is present now."""

from pathlib import Path

import pytest
from operations import complete_activity

from living_world.application.journal import Ledger
from living_world.domain import Invalid, accounts
from living_world.domain.state import DAY, Command, H, Task
from living_world.settings.coast import opening
from living_world.simulation import activities, clock, water


@pytest.mark.parametrize("words", ["fetch water", "fetch water Jon", "carry water Jon"])
@pytest.mark.parametrize("order", [True, False])
def test_direct_and_delayed_service_need_the_same_final_minute(
    tmp_path: Path, words: str, order: bool
) -> None:
    w = opening()
    actor = "Vera"
    target = "Jon" if words.endswith("Jon") else actor
    db = Ledger(tmp_path)
    db.start("town", w)
    db.enter("town", "drink", actor)
    if order:
        db.run("drink", Command(kind="order", text="in 1 minute, " + words))
        _, early = db.run("drink", Command(kind="wait", until=H - 1))
        claim = early.tasks[actor].water
        assert claim and claim.draw == 1
        assert not early.economy.drink_credit.get(target) and not early.economy.jar.get(target)
        if target != actor:
            assert target not in early.tasks
        _, serving = db.run("drink", Command(kind="wait", until=H))
        if target != actor:
            assert serving.tasks[target].verb == "attend"
        rev, after = db.run("drink", Command(kind="wait", until=H + 60))
    else:
        rev, after = db.run("drink", Command(kind="action", text=words))
    assert after.at == H + 60 * order
    assert after.economy.trips[actor] == 1 and after.people[actor].labor == 7
    assert after.economy.collected == 1
    immediate = words.startswith("fetch")
    assert after.economy.drink_credit.get(target, 0) == after.economy.consumed_water == int(immediate)
    assert after.economy.jar.get(target, 0) == int(not immediate)
    if target != actor:
        assert not after.economy.drink_credit.get(actor) and after.people[target].labor == 8
    [receipt] = [
        e.resolution
        for e in db.history("drink", viewer=actor)
        if e.actor == actor and e.resolution and e.resolution.operation == words.split()[0]
    ]
    assert (
        receipt
        and receipt.elapsed == H
        and receipt.attended == ({target: 60} if target != actor else {})
    )
    assert Ledger(tmp_path).replay("drink") == rev


def test_one_carried_measure_can_be_served_but_cannot_be_used_twice() -> None:
    w = opening()
    n, k = "Vera", "Jon"
    complete_activity(w, n, "carry", "water")
    w.people[n].labor = 0
    t = Task(actor=n, verb="fetch", target=k, item="water")
    clock.begin(w, t)
    assert t.due == H + 60 and not accounts.free_jar(w, n)
    assert w.tasks[k].attending == "fetch"
    clock.advance(w, t.due - 1)
    saved = w.model_copy(deep=True)
    activities.stop(saved, k)
    assert accounts.free_jar(saved, n) == 1 and not saved.economy.drink_credit.get(k)
    clock.advance(w, t.due)
    assert w.economy.drink_credit[k] == w.economy.trips[n] == w.economy.consumed_water == 1
    assert not w.economy.jar[n] and not w.economy.jar.get(k)
    with pytest.raises(Invalid, match="already|has had"):
        clock.begin(w, Task(actor=n, verb="fetch", target=k, item="water"))
    saved.check()
    w.check()


@pytest.mark.parametrize("refused", [False, True])
def test_unavailable_and_declined_are_different_when_another_participant_drinks(refused: bool) -> None:
    w = opening()
    n, k = "Vera", "Pip"
    event = w.emit(n, "round", "Consider a shared trip.")
    clock.begin(w, Task(actor=n, verb="fetch", cause=event, routine=True, clients={n: 1, k: 2}))
    if refused:
        w.people[k].reputation[n] = -10
    else:
        clock.begin(w, Task(actor=k, verb="rest", units=2))
    clock.advance(w, H - 1)
    role = w.tasks[n].roles[k]
    assert role.state == "missed" and role.declined == refused
    w.check()
    clock.advance(w, H)
    assert w.economy.drink_credit == {n: 1} and w.economy.collected == 1
    assert w.economy.water_limits[k] == ("drink declined" if refused else "delivery unavailable")
    w.check()


def test_a_reserved_order_cannot_be_readdressed_or_completed_without_the_clock() -> None:
    w = opening()
    n, k = "Vera", "Pip"
    t = Task(actor=n, verb="fetch", item="water", target=k)
    clock.begin(w, t)
    with pytest.raises(Invalid, match="clock"):
        water.fetch(w, t)
    t.clients = {"Jon": 1}
    with pytest.raises(Invalid):
        w.check()
    clock.advance(w, t.due)
    assert not w.economy.collected and not w.economy.drink_credit
    assert any(e.kind == "blocked" and e.actor == n for e in w.events)
    w.check()


def test_a_nonexistent_return_is_not_authority_to_draw_for_others() -> None:
    w = opening()
    n, k = "Vera", "Pip"
    e = w.emit(n, "round", "A possible trip.")
    with pytest.raises(Invalid, match="return"):
        clock.begin(
            w,
            Task(
                actor=n,
                verb="fetch",
                item="water",
                cause=e,
                proof="bring",
                clients={k: 1},
                routine=True,
            ),
        )
    with pytest.raises(Invalid, match="offer"):
        clock.begin(w, Task(actor=n, verb="fetch", item="water", clients={k: 1}))
    assert not w.economy.collected
    w.check()


def test_an_early_drink_keeps_its_donor_until_the_day_is_settled() -> None:
    w = opening()
    complete_activity(w, "Vera", "fetch", "water", "Jon")
    clock.advance(w, 5 * H)
    assert w.economy.delivered_by["Jon"] == "Vera"
    assert w.economy.drink_credit["Jon"] == 1
    clock.advance(w, DAY)
    assert w.economy.exposures["Jon"].drank and w.economy.exposures["Jon"].delivered_by == "Vera"
    assert "Jon" not in w.economy.delivered_by and "Jon" not in w.economy.drink_credit
    w.check()
