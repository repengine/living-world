"""A successful leg is not necessarily a successful undertaking."""

from pathlib import Path

import pytest
from community_branches import intervention

from living_world.application.journal import Ledger
from living_world.domain import Invalid
from living_world.domain.state import Command, H, Task, World
from living_world.research.evidence import execution
from living_world.research.interventions import readiness, submit
from living_world.settings.coast import opening
from living_world.simulation import activities, clock, kin


def separated() -> World:
    w = opening()
    w.services["Greyhaven"].update({"crossing": "Fields", "market": "Market", "work:build": "Yard"})
    w.services["Alderwick"]["crossing"] = "Inn"
    w.ways["Greyhaven"]["Fields"].origins = ["Market"]
    w.check()
    return w


@pytest.mark.parametrize("ordered", [True, False])
def test_approach_crossing_and_arrival_share_a_purpose_across_frames(
    tmp_path: Path, ordered: bool
) -> None:
    w = separated()
    n = "Ada"
    with pytest.raises(Invalid, match="road entrance"):
        clock.travel(w, n, "Alderwick")
    assert not w.travel and n not in w.economy.eaten
    db = Ledger(tmp_path)
    db.start("origin", w)
    db.enter("origin", "attempt", actor=n)
    action = "travel Alderwick"
    assert readiness(w, n, action) == ("ready", "")
    start = 300 if ordered else 0
    if ordered:
        db.run("attempt", Command(kind="order", text="in 5 minutes, " + action))
        rev, road = db.run("attempt", Command(kind="wait", until=start + 1900))
        assert n in road.travel and road.people[n].site == "Fields"
        meal = road.travel[n].stopover
        assert meal and meal.holds == {n: {"food": 1}} and meal.due == start + 2700
        assert not road.economy.eaten.get(n) and road.travel[n].started == start + 1800
        assert db.replay("attempt") == rev
        number, state = intervention(db.history("attempt", limit=1000), n, start)
        assert number == road.journeys[n].source and state == "pending"
        rev, done = db.run("attempt", Command(kind="wait", until=road.travel[n].due))
    else:
        rev, done = db.run("attempt", Command(kind="action", text=action))
    assert done.economy.eaten[n] == 1
    assert done.at == start + 1800 + 6 * H and n not in done.journeys
    assert any(other != n and trip.started < done.at for other, trip in done.journeys.items())
    assert (done.people[n].town, done.people[n].site) == ("Alderwick", "Inn")
    events = db.history("attempt", limit=10000)
    number, state = intervention(events, n, start)
    assert state == "executed" and db.replay("attempt") == rev
    legs = [e.resolution for e in events if e.resolution and e.resolution.journey == number]
    assert [(r.operation, r.elapsed) for r in legs] == [("move", 900), ("move", 900), ("travel", 6 * H)]
    receipts = [
        e.journey_result for e in events if e.journey_result and e.journey_result.journey == number
    ]
    assert len(receipts) == 1 and receipts[0].elapsed == 1800 + 6 * H


@pytest.mark.parametrize(
    "end", ["blocked", "cancel", "turn", "death", "turn after eating", "death after eating"]
)
def test_crossing_must_survive_arrival_at_the_road_and_the_whole_pass(end: str) -> None:
    w = separated()
    n = "Jon"
    task = Task(actor=n, verb="travel", item="Alderwick")
    assert submit(w, task) == "pending"
    clock.advance(w, 950)
    assert intervention(w.events, n, 0) == (task.cause, "pending")
    if end == "blocked":
        w.blocked["road"] = 1
        clock.advance(w, 1800)
    elif end == "cancel":
        activities.stop(w, n)
    else:
        elapsed = 900 if end.endswith("after eating") else 100
        clock.advance(w, 1800 + elapsed)
        if end.startswith("turn"):
            clock.turn_back(w, n)
            clock.advance(w, 1800 + 2 * elapsed)
        else:
            kin.death(w, n, "illness")
    assert n not in w.journeys and n not in w.travel
    assert execution(w.events, task.cause) == ("blocked" if end == "blocked" else "interrupted")
    assert w.people[n].town == "Greyhaven"
    assert w.economy.eaten.get(n, 0) == int(end.endswith("after eating"))
    w.check()


@pytest.mark.parametrize("revoked", [True, False])
def test_approach_to_work_can_end_in_refusal_or_actual_delivery(revoked: bool) -> None:
    w = separated()
    n = "Bess"
    job = Task(actor=n, verb="work", work_for="paid", item="build", travel_to=True)
    assert submit(w, job) == "pending"
    clock.advance(w, 850)
    if revoked:
        w.economy.hiring["Greyhaven market"].revoked = True
    clock.advance(w, 900)
    assert w.people[n].site == "Market"
    result = intervention(w.events, n, 0)
    assert result == (job.cause, "blocked" if revoked else "pending")
    if not revoked:
        clock.advance(w, 271 * 60)
        assert w.people[n].site == "Yard" and execution(w.events, job.cause) == "pending"
        assert not w.economy.wages.get(n)
        clock.advance(w, 287 * 60)
        assert w.people[n].site == "Market" and w.economy.wages[n]
        assert execution(w.events, job.cause) == "executed"
    else:
        assert not w.economy.wages.get(n) and n not in w.economy.loads
    w.check()


def test_neither_arrival_nor_loss_can_be_claimed_by_a_live_traveler_before_due() -> None:
    from living_world.domain import digest
    from living_world.simulation import passage

    w = opening()
    clock.begin(w, Task(actor="Jon", verb="travel", item="Alderwick"))
    trip = w.travel["Jon"]
    clock.advance(w, trip.due - 1)
    before = digest(w)
    for loss in (0, trip.cause):
        with pytest.raises(Invalid):
            passage.close(w, "Jon", loss=loss)
        assert digest(w) == before
    clock.advance(w, trip.due)
    assert w.people["Jon"].town == "Alderwick" and "Jon" not in w.travel
    assert sum(bool(e.resolution and e.resolution.attempt == trip.cause) for e in w.events) == 1
    w.check()
