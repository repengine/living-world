"""A request can change beyond the hearing of an earlier witness."""

from pathlib import Path

import pytest
from operations import complete_activity
from test_volunteers import visit

from living_world.application.journal import Ledger
from living_world.domain import Invalid, accounts
from living_world.domain.state import DAY, Command, H, Task, World
from living_world.settings.coast import opening
from living_world.simulation import appeals, attendance, clock, decisions, play


def separated(delivered: int) -> World:
    """Witnesses leave together. One promised help, the other simply listened."""
    w = opening(42, False, layout="districts")
    for person in ("Alys", "Jon", "Bess", "Vera"):
        w.people[person].site = "Fields"
    play.enter(w, "Jon", "")
    appeals.open_request(w, "Alys", "food", 3, addressed=True, submit=clock.begin)
    complete_activity(w, "Jon", "volunteer", target="Alys")
    for person in ("Jon", "Vera"):
        clock.begin(w, Task(actor=person, verb="move", item="Mill"))
    w.stopping = 0
    clock.advance(w, w.tasks["Jon"].due)
    if delivered:
        complete_activity(w, "Bess", "answer", "food", "Alys", delivered)
    else:
        clock.advance(w, w.at + 60)
    w.check()
    return w


def test_neither_recall_nor_a_calendar_follows_an_unseen_delivery(tmp_path: Path) -> None:
    db = Ledger(tmp_path)
    question = "What was requested?"
    snapshots = []
    for amount in (0, 1, 3):
        w = separated(amount)
        n, k, peer = "Alys", "Jon", "Vera"
        actual = w.people[n].requests[n]
        assert actual.amount == 3 - amount
        assert w.people["Bess"].requests[n].amount == actual.amount
        assert w.people[k].site == w.people[peer].site != w.people[n].site
        db.start(str(amount), w)
        _, restored = Ledger(tmp_path).load(str(amount))
        book = play.notebook(restored)["Open requests"]
        choices = decisions.recollections(restored, peer, k, question)
        notes = decisions.conversation(restored, k, peer, question)
        assert "3 food" in choices[0] and "3 food" in book[0] and "3 food" in notes[0]
        assert not any(s.startswith("answer") and n in s for s in play.suggestions(restored))
        assert attendance.free_until(restored, k, DAY) == 17 * H
        assert attendance.free_until(restored, peer, DAY) == DAY
        snapshots.append((book, choices, notes))
    assert snapshots[0] == snapshots[1] == snapshots[2]


def test_only_listener_and_requester_hear_a_later_invitation() -> None:
    w = separated(1)
    n, k, other = "Alys", "Jon", "Ruan"
    w.people[other].site = "Fields"
    complete_activity(w, n, "request", "food", other, 2)
    a = w.appeals[n]
    last = w.people[other].requests[n]
    assert last.statements[0].event > a.source and last.amount == 2 and not last.shared(k)
    assert w.people[n].requests[n].shared(other) == "2 food"
    assert w.people[n].requests[n].shared(k) == "3 food"
    complete_activity(w, k, "move", "Fields")
    assert not any("food" in line for line in decisions.recollections(w, k, other, "Who asked?"))
    assert "3 food" in decisions.recollections(w, k, n, "What did I request?")[0]
    assert "3" in decisions.shared_record(w, k, n, {"promise"})
    w.check()


def test_an_extension_changes_only_the_plans_of_those_who_hear_it() -> None:
    w = separated(0)
    n, k, helper = "Alys", "Jon", "Bess"
    complete_activity(w, helper, "volunteer", target=n)
    accounts.consume(w, helper, "food", w.people[helper].inventory["food"])
    complete_activity(w, helper, "explain", target=n)
    complete_activity(w, n, "delay", target=helper)
    assert w.appeals[n].due == 30 * H
    assert w.people[k].requests[n].due == 18 * H
    assert attendance.free_until(w, k, 2 * DAY) == 17 * H
    assert attendance.free_until(w, helper, 2 * DAY) == 29 * H
    assert attendance.free_until(w, n, 2 * DAY) == 29 * H
    assert "18:00" in play.notebook(w)["Open requests"][0]
    w.check()


def test_the_time_of_a_distant_pickup_is_communicated_to_the_requester() -> None:
    n, k = "Alys", "Jon"
    w = visit(n, k, "water")
    clock.advance(w, 3 * H + 300)
    a = w.appeals[n]
    [meeting] = [e for e in w.events if e.kind == "delivery plan" and e.actor == k]
    assert set(meeting.audience) == {k, n} and a.promises[k] in meeting.causes
    assert meeting.until == a.dispatch_at < a.due - H
    for person in n, k:
        assert w.people[person].requests[n].latest == meeting.number
        assert attendance.free_until(w, person, DAY) == meeting.until
    w.check()


@pytest.mark.parametrize("corruption", ["witness", "quantity", "last", "reply"])
def test_remembering_a_request_requires_the_original_personal_receipt(corruption: str) -> None:
    w = separated(1)
    heard = w.people["Jon"].requests["Alys"]
    if corruption == "witness":
        heard.statements[0].listeners.append("Ruan")
    elif corruption == "quantity":
        heard.statements[0].amount += 1
    elif corruption == "last":
        heard.latest = w.people["Alys"].requests["Alys"].latest
    else:
        heard.promised = heard.source
    with pytest.raises(Invalid, match="request|reply"):
        w.check()


@pytest.mark.parametrize("delivered", [0, 1, 3])
@pytest.mark.parametrize("returning", [False, True])
def test_the_same_standing_instruction_can_meet_three_different_balances(
    tmp_path: Path, delivered: int, returning: bool
) -> None:
    w = separated(delivered)
    k, n = "Jon", "Alys"
    initial = w.people[k].inventory["food"]
    source = w.people[k].requests[n].source
    db = Ledger(tmp_path)
    db.start("order", w)
    _, scheduled = db.run("order", Command(kind="order", text="in 30 minutes, answer 3 food Alys"))
    [order] = scheduled.orders
    assert order.agreement == source and order.units == 3
    if returning:
        _, close = db.run("order", Command(kind="action", text="move Fields"))
        before = close.model_dump_json()
        assert "answer 3 food Alys" in play.suggestions(close)
        assert close.model_dump_json() == before
    rev, due = db.run("order", Command(kind="wait", until=order.due))
    assert due.at == order.due and not due.orders
    view = due.people[k].requests[n]
    if returning:
        assert view.amount == 3 - delivered
        if delivered:
            notice = next(e for e in due.events if e.number == view.latest)
            assert source in notice.causes and notice.at == order.due and notice.site == "Fields"
            assert notice.kind == ("request closed" if delivered == 3 else "request balance")
        if delivered < 3:
            assert due.tasks[k].holds == {k: {"food": 3 - delivered}}
            assert due.tasks[n].attending == "answer"
            rev, due = db.run("order", Command(kind="wait", until=order.due + 60))
        assert n not in due.appeals and not due.people[k].requests[n].amount
        assert due.people[k].inventory["food"] == initial - (3 - delivered)
        assert due.people[n].inventory["food"] == w.people[n].inventory["food"] + (3 - delivered)
    else:
        assert k not in due.tasks and due.people[k].inventory["food"] == initial and view.amount == 3
        assert due.events[-1].kind == "missed order" and "unavailable" in due.events[-1].text
        assert not any(e.kind in {"request closed", "request balance"} for e in due.events)
    assert Ledger(tmp_path).replay("order") == rev


def test_an_exact_shopping_instruction_cannot_spend_after_the_need_shrinks() -> None:
    w = separated(1)
    k, n = "Jon", "Alys"
    complete_activity(w, k, "move", "Fields")
    quotes = play.parse(w, "answer by buying 3 food for Alys up to 3 coins", "", decisions.disabled)
    assert quotes.delivery and not quotes.delivery.partial
    before = w.people[k].coins
    clock.begin(w, quotes)
    assert w.people[k].coins == before and k not in w.tasks and k not in w.journeys
    assert w.people[k].requests[n].amount == 2 and w.events[-1].kind == "request balance"
    assert "answer 2 food Alys" in play.suggestions(w)
    w.check()
