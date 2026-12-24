"""Personal work can conflict with a meeting even before the other party arrives."""

from pathlib import Path

import pytest
from test_work_deliveries import boards

from living_world.application.journal import Ledger
from living_world.domain import Invalid, accounts
from living_world.domain.state import DAY, Command, H, Task
from living_world.domain.ties import bond
from living_world.settings.coast import opening
from living_world.simulation import agenda, clock, itineraries, timing


@pytest.mark.parametrize("confidence", [80, -75])
def test_an_expected_meeting_can_be_worth_more_than_the_usual_shift(
    confidence: int, tmp_path: Path
) -> None:
    worker, carrier = "Bran", "Bess"
    w = boards(resident=True, recipient=worker, trust=confidence, remaining=0)
    request = w.appeals[worker]
    clock.advance(w, request.dispatch_at)
    notice = w.people[worker].deliveries[carrier]
    assert notice.agreement == request.source
    assert notice.at > DAY + 6 * H and w.journeys[carrier].due == request.due
    invalid = w.model_copy(deep=True)
    invalid.people[worker].deliveries[carrier].agreement = request.promises[carrier]
    with pytest.raises(Invalid):
        invalid.check()
    db = Ledger(tmp_path)
    db.start("schedule", w)
    _, start = db.run("schedule", Command(kind="advance", until=DAY + 6 * H))
    r = start.people[worker].routine
    decision = start.current_event(r.source)
    assert decision and decision.comparison and not decision.for_viewer(carrier)
    choices = decision.comparison.options
    assert {"lease", "build"} <= set(r.eligible)
    assert r.conflicts["build"] == ["meeting Bess about boards"] and "lease" not in r.conflicts
    assert notice.source in choices["build"].basis and notice.source in decision.causes
    assert notice.source not in choices["lease"].basis
    assert carrier in start.tasks and start.tasks[carrier].item == "build"
    if confidence > 0:
        assert r.choice == "lease" and start.tasks[worker].due == DAY + 7 * H
    else:
        assert r.choice == "build" and start.tasks[worker].verb == "collect supplies"
        assert start.journeys[worker].stops[1].destination == "work:build"
    rev, finish = db.run("schedule", Command(kind="advance", until=notice.at + 60))
    assert (worker in finish.appeals) == (confidence < 0)
    if confidence < 0:
        assert finish.tasks[worker].item == "build" and finish.people[worker].site == "Mill"
    assert finish.people[worker].inventory.get("boards", 0) == (2 if confidence > 0 else 0)
    assert finish.people[carrier].inventory["boards"] == (1 if confidence > 0 else 3)
    assert db.replay("schedule") == rev


@pytest.mark.parametrize("careful", [False, True])
def test_a_carrier_can_protect_a_promised_delivery_or_choose_to_risk_it(careful: bool) -> None:
    n, k = "Iona", "Orla"
    w = opening(42, False)
    w.at = 14 * H
    p = w.people[n]
    accounts.endow(w, n, 0, {"cloth": 2})
    p.traits.update(honesty=95 if careful else 8, empathy=85 if careful else 20)
    bond(p, k).trust = 85
    bond(w.people[k], n).trust = 75
    t = Task(actor=k, verb="request", item="cloth", units=2, target=n)
    clock.begin(w, t)
    clock.advance(w, t.due)
    a = w.appeals[k]
    assert a.pledged == [n]
    clock.advance(w, DAY + 6 * H)
    choice = w.current_event(p.routine.source)
    assert choice and choice.comparison
    comparison = choice.comparison.options
    assert a.promises[n] in comparison["repair"].basis and "lease" in choice.changes
    assert a.promises[n] not in comparison["lease"].basis
    assert choice.choice == ("lease" if careful else "repair")
    clock.advance(w, a.dispatch_at + 60)
    assert w.people[k].inventory.get("cloth", 0) == (2 if careful else 0)
    assert a.amount == p.inventory["cloth"] == (0 if careful else 2)
    if not careful:
        assert w.tasks[n].verb == "work"
    w.check()


def test_the_known_return_walk_matters_even_when_the_work_alone_would_fit() -> None:
    w = boards(resident=True, recipient="Bran", remaining=0)
    n = "Bran"
    clock.advance(w, w.appeals[n].dispatch_at)
    appointment = w.people[n].deliveries["Bess"]
    calendar = agenda.Agenda(w, n)
    # A nearby job and the return fit. A longer return would miss the handoff.
    start = appointment.at - 2 * H - 15 * 60
    for extra in (0, 1):
        finish = itineraries.estimate(
            w, n, [timing.labor("site:Mill", 2)], earliest=start - 15 * 60 + extra
        )
        assert w.at + finish.duration < appointment.at
        assert (appointment.source in calendar.displaced(finish).sources) == bool(extra)
    w.check()
