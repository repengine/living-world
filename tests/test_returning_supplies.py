"""A response elsewhere cannot cancel an independent buyer's order."""

from pathlib import Path

import pytest
from operations import through
from test_volunteers import visit

from living_world.application.journal import Ledger
from living_world.domain.state import Command, H, Task, World
from living_world.simulation import appeals, clock, decisions, play, water


def held(w: World, n: str, item: str) -> int:
    if item == "water":
        return w.economy.jar.get(n, 0)
    return w.people[n].inventory.get(item, 0)


@pytest.mark.parametrize(
    ("n", "k", "other", "item"), [("Bran", "Fara", "Sela", "food"), ("Alys", "Jon", "Vera", "water")]
)
@pytest.mark.parametrize("second", [False, True])
def test_a_carrier_can_learn_of_other_help_only_on_arrival(
    tmp_path: Path, n: str, k: str, other: str, item: str, second: bool
) -> None:
    """The player asks. Each witness chooses independently how and whether to help."""
    w = visit(n, k, item)
    w.at = 3 * H
    helper = w.people[other]
    helper.traits["empathy"] = 100
    helper.recovery.asleep, helper.recovery.observed = 2 * H, w.at
    if item == "water":
        water.collect(w, helper.town, 3)
        w.economy.jar[other] = 3
    play.enter(w, n, "")
    appeals.open_request(w, n, item, 1, k, submit=clock.begin)
    a = w.appeals[n]
    assert a.pledged == [k] and other not in a.witnesses
    db = Ledger(tmp_path)
    db.start("visit", w)
    _, left = through(db, "visit", a.dispatch_at)
    assert left.tasks[k].verb == "move" and k in left.people[n].deliveries
    eta = left.people[n].deliveries[k].at
    initial_coins = left.people[k].coins
    while left.tasks[k].verb == "move":
        _, left = through(db, "visit", left.tasks[k].due)
    t = left.tasks[k]
    assert t.delivery and t.delivery.agreement == a.source and not held(left, k, item)
    if second:
        db.run("visit", Command(kind="action", text=f"request 1 {item} {other}"))
    _, pickup = through(db, "visit", t.due)
    assert (n not in pickup.appeals) == second
    assert held(pickup, n, item) == int(second)
    assert pickup.people[k].coins == initial_coins - int(item == "food")
    assert pickup.people[k].labor < left.people[k].labor
    assert held(pickup, k, item) == 1 and pickup.tasks[k].verb == "move"
    _, before = through(db, "visit", eta - 1)
    assert not any(
        e.kind == "request closed" for e in db.history("visit", viewer=k, limit=before.serial)
    )
    rev, returned = through(db, "visit", eta)
    if second:
        assert held(returned, k, item) == 1 and n not in returned.tasks
        assert returned.tasks[k].verb == ("drink" if item == "water" else "move")
        if item == "food":
            assert "provisions" in returned.journeys[k].purpose
        else:
            rev, drank = through(db, "visit", eta + 60)
            assert not held(drank, k, item) and drank.economy.drink_credit[k] == 1
    else:
        assert returned.tasks[n].attending == "answer" and returned.tasks[k].verb == "answer"
        rev, delivered = through(db, "visit", eta + 60)
        assert not held(delivered, k, item) and held(delivered, n, item) == 1
    events = db.history("visit", limit=returned.serial + 100)
    [hand] = [e for e in events if e.kind == "assistance" and e.counterparty == n]
    assert hand.actor == (other if second else k)
    if second:
        assert hand.at < t.due and k not in hand.audience
        [news] = [e for e in events if e.actor == k and e.kind == "request closed"]
        assert news.at == eta and news.site == w.people[n].site
        assert a.source in news.causes and other not in news.text
        assert any(
            e.journey_result
            and e.journey_result.status == "superseded"
            and e.journey_result.last == news.number
            for e in events
        )
    else:
        assert hand.at == eta + 60
        [transfer] = [
            e
            for e in events
            if e.actor == k and e.at == hand.at and e.resolution and e.resolution.operation == "answer"
        ]
        assert transfer.resolution and transfer.resolution.attended == {n: 60}
        assert transfer == hand or transfer.number in hand.causes
    assert Ledger(tmp_path).replay("visit") == rev


def at_stall() -> World:
    w = visit("Alys", "Jon", "food")
    w.at = 0
    w.people["Bess"].site = w.people["Alys"].site
    play.enter(w, "Jon", "")
    appeals.open_request(w, "Alys", "food", 2, addressed=True, submit=clock.begin)
    order = next(s for s in play.suggestions(w) if s.startswith("answer by"))
    clock.begin(w, play.parse(w, order, "", decisions.disabled))
    while w.tasks["Jon"].verb == "move":
        w.stopping = 0
        clock.advance(w, w.tasks["Jon"].due)
    return w


@pytest.mark.parametrize("absent", [False, True])
def test_only_the_balance_of_the_original_request_can_change_hands(absent: bool) -> None:
    w = at_stall()
    k, n = "Jon", "Alys"
    clock.begin(w, Task(actor="Bess", verb="answer", target=n, item="food", units=1))
    clock.advance(w, w.at + 60)
    assert w.appeals[n].amount == 1
    if absent:
        clock.begin(w, Task(actor=n, verb="rest", units=3))
    clock.advance(w, w.tasks[k].due)
    assert held(w, k, "food") == 2
    while k in w.tasks and w.tasks[k].verb == "move":
        clock.advance(w, w.tasks[k].due)
    if absent:
        assert k not in w.tasks and w.appeals[n].amount == 1 and held(w, k, "food") == 2
        assert w.tasks[n].rest and not any(e.kind == "request closed" for e in w.events)
        assert any(e.kind == "journey impeded" and "unavailable" in e.text for e in w.events)
    else:
        assert w.tasks[k].units == 1 and w.tasks[k].holds == {k: {"food": 1}}
        clock.advance(w, w.at + 60)
        assert n not in w.appeals and held(w, k, "food") == 1 and held(w, n, "food") == 2
    w.check()


def test_a_changed_authorization_cannot_be_substituted_at_the_supplier() -> None:
    w = at_stall()
    k = "Jon"
    last = w.journeys[k].stops[1].task
    assert last and last.agreement
    last.agreement += 1
    w.stopping = 0
    clock.advance(w, w.tasks[k].due)
    assert not held(w, k, "food") and not w.journeys.get(k)
    assert any("delivery terms" in e.text for e in w.events)
    w.check()


def test_a_second_request_for_the_same_goods_does_not_renew_permission() -> None:
    w = at_stall()
    k, n = "Jon", "Alys"
    old = w.appeals[n].source
    clock.begin(w, Task(actor="Bess", verb="answer", target=n, item="food", units=2))
    clock.advance(w, w.at + 60)
    assert n not in w.appeals
    appeals.open_request(w, n, "food", 2, "Pip", submit=clock.begin)
    new = w.appeals[n]
    assert k not in new.witnesses
    clock.advance(w, w.tasks[k].due)
    assert held(w, k, "food") == 2
    while k in w.tasks and w.tasks[k].verb == "move":
        clock.advance(w, w.tasks[k].due)
    assert held(w, k, "food") == 2 and w.appeals[n].amount == 2
    [update] = [e for e in w.events if e.kind == "request closed" and e.actor == k]
    assert old in update.causes and new.source not in update.causes
    assert "Pip" not in update.text and k not in w.tasks
    w.check()
