"""A person's physical role determines the interval occupied on the shared clock."""

from pathlib import Path

import pytest
from operations import complete_activity

from living_world.application.journal import Ledger
from living_world.domain import Invalid, accounts
from living_world.domain.state import Command, H, Task
from living_world.settings.coast import opening
from living_world.simulation import activities, appeals, attendance, clock, kin, play, water


def test_food_handoffs_share_permission_time_participation_and_effects(tmp_path: Path) -> None:
    db = Ledger(tmp_path)
    n, k = "Iona", "Effie"
    w = opening()
    db.start("before", w)
    effects = []
    for method in ("give", "aid", "provide"):
        for later in (False, True):
            line = method + str(int(later))
            db.enter("before", line, actor=n)
            words = f"{method} 1 food {k}"
            if later:
                db.run(line, Command(kind="order", text="in 1m, " + words))
                _, start = db.run(line, Command(kind="wait", until=119))
                assert start.tasks[k].target == n and start.tasks[k].due == 120
                assert start.tasks[n].holds == {n: {"food": 1}}
                assert start.people[k].inventory == w.people[k].inventory
                cmd = Command(kind="wait", until=120)
            else:
                cmd = Command(kind="action", text=words)
            rev, done = Ledger(tmp_path).run(line, cmd)
            e = next(e for e in db.history(line) if e.movement)
            r = e.resolution
            assert r and r.completed and r.elapsed == 60 and r.attended == {k: 60}
            assert done.people[k].labor == done.people[n].labor == 8
            assert done.economy.access[k].guardian == 1
            b = done.people[k].bonds[n]
            effects.append((e.movement, b.gratitude, b.obligation, b.trust, done.people[k].inventory))
            assert db.replay(line) == rev
    assert all(row == effects[0] for row in effects)
    for method in ("give", "aid", "provide"):
        for obstacle in ("absent", "occupied", "refuses", "player"):
            z = opening()
            if obstacle == "absent":
                z.people[k].site = "Mill"
            if obstacle == "occupied":
                clock.begin(z, Task(actor=k, verb="rest", units=1))
            if obstacle == "player":
                z.player = k
            t = Task(actor=n, verb=method, item="food", target=k)
            if obstacle == "refuses":
                z.people[k].reputation[n] = -40
                clock.begin(z, t)
                assert z.events[-1].kind == "declined"
            else:
                with pytest.raises(Invalid):
                    clock.begin(z, t)
            assert n not in z.tasks and not any(e.movement for e in z.events)
            assert z.people[n].inventory == w.people[n].inventory
            z.check()


def test_the_receiver_attends_only_the_end_of_a_collection(tmp_path: Path) -> None:
    w = opening()
    n, k = "Iona", "Effie"
    accounts.consume(w, n, "food", w.people[n].inventory["food"])
    price = w.economy.markets[w.people[n].town].prices["food"]
    money = w.people[n].coins
    clock.begin(w, Task(actor=n, verb="provide", target=k, item="food", units=1))
    assert k not in w.tasks
    db = Ledger(tmp_path)
    db.start("start", w)
    _, before = db.run("start", Command(kind="advance", until=H - 61))
    assert k not in before.tasks and before.people[n].coins == money - price
    _, ready = db.run("start", Command(kind="advance", until=H - 60))
    assert ready.tasks[k].due == H and ready.tasks[k].elapsed == 0
    assert ready.tasks[n].elapsed == H - 60 and not ready.tasks[k].effort
    broken = ready.model_copy(deep=True)
    broken.tasks[k].elapsed += 1
    with pytest.raises(Invalid, match="participant"):
        broken.check()
    for line in ("leave", "accept"):
        db.enter("start", line, actor=k)
        if line == "leave":
            db.run(line, Command(kind="action", text="cancel"))
        rev, done = Ledger(tmp_path).run(line, Command(kind="wait", until=H))
        assert done.people[k].labor == 8 and done.people[n].labor == 7
        assert done.people[k].inventory["food"] - w.people[k].inventory["food"] == int(line == "accept")
        assert money - done.people[n].coins == price * int(line == "accept")
        if line == "accept":
            r = next(e.resolution for e in db.history(line) if e.movement)
            assert r and r.attended == {k: 60} and r.elapsed == H
        assert db.replay(line) == rev


def test_an_earlier_commitment_can_prevent_the_terminal_handoff() -> None:
    w = opening()
    n, k = "Iona", "Effie"
    clock.begin(w, Task(actor=n, verb="pack", target=k, item="food", units=1))
    clock.begin(w, Task(actor=k, verb="rest", units=2))
    clock.advance(w, 2 * H - 60)
    assert n not in w.tasks and w.tasks[k].verb == "rest"
    loss = next(e for e in w.events if e.kind == "interruption" and e.actor == n)
    assert loss.resolution and loss.resolution.elapsed == 2 * H - 60 and not loss.resolution.attended
    assert not any(e.actor == n and e.kind == "packing" for e in w.events)
    w.check()


@pytest.mark.parametrize("method", ["answer", "repay", "fulfill", "carry"])
def test_a_promised_delivery_still_needs_a_free_recipient(method: str) -> None:
    n, k = "Ewan", "Mira"
    w = opening()
    item = "coins"
    if method == "fulfill":
        complete_activity(w, n, "pledge", item, k, 1)
        complete_activity(w, k, "accept", "", n, 1)
    elif method == "answer":
        appeals.open_request(w, k, item, 1, n, submit=clock.begin)
    elif method == "carry":
        item = "water"
        water.collect(w, w.people[n].town, 1)
        w.economy.jar[n] = 1
    t = Task(actor=n, target=k, verb=method, item=item)
    clock.begin(w, t)
    assert w.tasks[k].target == n and t.due == w.at + 60
    activities.stop(w, k)
    clock.begin(w, Task(actor=k, verb="rest"))
    with pytest.raises(Invalid):
        clock.begin(w, Task(actor=n, target=k, verb=method, item=item))
    assert n not in w.tasks and w.tasks[k].verb == "rest"
    w.check()


def test_competing_collections_only_occupy_the_first_open_handoff() -> None:
    w = opening()
    receiver = "Effie"
    clock.begin(w, Task(actor="Ruan", verb="carry", item="water", target=receiver))
    n = "Iona"
    accounts.consume(w, n, "food", w.people[n].inventory["food"])
    prior = w.people[n].coins
    t = Task(actor=n, verb="provide", item="food", target=receiver)
    clock.begin(w, t)
    assert receiver not in w.tasks
    clock.advance(w, H - 60)
    assert w.tasks[receiver].target == "Ruan" and n not in w.tasks
    assert w.people[n].coins == prior and w.people[n].labor == 7
    clock.advance(w, H)
    assert w.economy.jar[receiver] == 1
    assert not any(e.movement and e.movement.sender == n for e in w.events)
    w.check()


def test_a_recipient_can_leave_a_round_without_canceling_other_deliveries() -> None:
    w = opening()
    n = "Iona"
    src = w.emit(n, "collection plan", "I will bring water to the household.")
    clock.begin(
        w, Task(actor=n, verb="fetch", cause=src, routine=True, clients={n: 1, "Effie": 2, "Ewan": 3})
    )
    clock.begin(w, Task(actor="Ewan", verb="rest", units=2))
    clock.advance(w, H - 30)
    assert w.tasks["Effie"].target == n and w.tasks["Ewan"].verb == "rest"
    activities.stop(w, "Effie")
    assert n in w.tasks
    w.check()
    clock.advance(w, H)
    assert w.economy.drink_credit == {n: 1} and w.economy.consumed_water == 1
    assert w.people[n].labor == 7 and "Effie" not in w.tasks
    w.check()


def test_taking_control_preserves_an_accepted_drink_without_authorizing_a_second() -> None:
    w = opening()
    n, k = "Ruan", "Effie"
    clock.begin(w, Task(actor=n, verb="carry", item="water", target=k))
    clock.advance(w, H - 20)
    assert w.tasks[k].target == n
    play.enter(w, k, "")
    clock.advance(w, H)
    assert w.economy.jar[k] == 1
    with pytest.raises(Invalid, match="agree"):
        clock.begin(w, Task(actor=n, verb="carry", item="water", target=k))
    w.check()


def test_loss_of_optional_recipient_does_not_destroy_another_persons_delivery() -> None:
    w = opening()
    n, k = "Ruan", "Ewan"
    source = w.emit(n, "collection plan", "I intend to bring water.")
    clock.begin(w, Task(actor=n, verb="fetch", routine=True, cause=source, clients={n: 1, k: 2}))
    clock.advance(w, H - 20)
    assert w.tasks[k].target == n
    kin.death(w, k, "illness")
    assert k not in w.tasks and n in w.tasks and w.tasks[n].roles[k].state == "missed"
    clock.advance(w, H)
    assert w.economy.drink_credit == {n: 1} and w.economy.consumed_water == 1
    w.check()


@pytest.mark.parametrize("item", ["food", "water"])
def test_request_and_late_recipient_obey_one_interval_through_resume(
    monkeypatch: pytest.MonkeyPatch, item: str
) -> None:
    monkeypatch.setattr(attendance, "HANDOFF", 90)
    n, k = "Ewan", "Mira"
    w = opening()
    appeals.open_request(w, k, item, 1, n, submit=clock.begin)
    t = Task(actor=n, verb="answer", item=item, target=k)
    clock.begin(w, t)
    assert t.handoff == 90
    if item == "water":
        assert t.due == H and k not in w.tasks
        clock.advance(w, H - 91)
        assert k not in w.tasks
        clock.advance(w, H - 90)
    assert w.tasks[k].due - w.at == 90
    clock.advance(w, w.at + 30)
    activities.stop(w, n, suspend=True)
    assert not w.tasks and k in w.appeals
    clock.advance(w, w.at + 100)
    activities.resume(w, n)
    assert w.tasks[k].due - w.at == 60
    w.check()
    clock.advance(w, w.tasks[n].due)
    assert k not in w.appeals
    assert any(
        e.resolution and e.resolution.completed and e.resolution.attended == {k: 90} for e in w.events
    )
    w.check()
