"""A failed journey can lead to a new choice, never to a remote conversation."""

from pathlib import Path

import pytest
from test_dependents import CHILD, G
from test_work_deliveries import supplies

from living_world.application.journal import Ledger
from living_world.domain.state import Command, Task
from living_world.simulation import clock


@pytest.mark.parametrize("change", ["short", "already helped", "gone"])
def test_only_a_return_and_contact_can_change_the_plan(tmp_path: Path, change: str) -> None:
    w = supplies(empty=True)
    first = w.care_plans[CHILD]
    assert first.choice == "gather for food"
    if change == "already helped":
        clock.begin(w, Task(verb="give", actor="Ruan", item="food", units=3, target=CHILD))
    if change == "gone":
        clock.begin(w, Task(verb="move", actor=CHILD, item="Inn"))
    db = Ledger(tmp_path)
    db.start("errand", w)
    _, away = db.run("errand", Command(kind="advance", until=255 * 60))
    c = away.care_plans[CHILD]
    assert c.report == first.report and c.report and c.report.missing == 3
    assert away.people[G].site == "Wood" and away.tasks[G].item == "Square"
    assert away.tasks[G].due == 270 * 60 and c.decision == first.decision
    assert away.people[CHILD].deliveries[G].agreement == c.decision
    assert not away.people[G].inventory["food"] and c.obstacle
    meeting = away.journeys[G].stops[-1].meeting
    assert meeting and meeting.source == c.decision and meeting.purpose == "care"
    _, returned = db.run("errand", Command(kind="advance", until=270 * 60))
    assert returned.people[G].site == "Square" and CHILD not in returned.appeals
    assert (G in returned.people[CHILD].deliveries) == (change == "gone")
    rev, end = db.run("errand", Command(kind="advance", until=275 * 60))
    events = db.history("errand", limit=end.serial)
    [loss] = [e for e in events if e.kind == "journey impeded" and e.actor == G]
    assert CHILD not in loss.audience
    assert any(
        e.kind == "journey considered" and e.choice == "go" and loss.number in e.causes for e in events
    )
    final = end.care_plans[CHILD]
    assert final.report
    if change == "short":
        [seen] = [e for e in events if e.kind == "empty handed"]
        assert returned.tasks[G].verb == "seek meals" and end.appeals[CHILD].author == G
        assert final.choice == "ask for help" and "gather for food" not in final.options
        assert final.attempts == 2 and not final.delivered
        [choice] = [e for e in events if e.number == final.decision]
        assert {seen.number, c.decision} <= set(choice.causes)
        assert any(e.kind == "appeal" and choice.number in e.causes for e in events)
    else:
        assert final.attempts == 1 and CHILD not in end.appeals
        if change == "gone":
            assert final.report == first.report and any(
                e.kind == "missed meeting" and e.actor == G for e in events
            )
        else:
            assert final.report.received == 3 and not final.report.missing
            assert final.report.at == returned.at and final.delivered == 3
    end.check()
    assert Ledger(tmp_path).replay("errand") == rev
