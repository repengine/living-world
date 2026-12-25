"""A trip to practise together lasts through the other person’s response and contribution."""

from pathlib import Path

import pytest
from operations import through
from test_encounters import meeting

from living_world.application.journal import Ledger
from living_world.domain import Invalid
from living_world.domain.state import Command, H, World
from living_world.simulation import activities, clock, decisions, play


@pytest.mark.parametrize(
    ("n", "k", "skill"), [("Kit", "Iona", "repair"), ("Bran", "Bess", "build"), ("Alys", "Jon", "till")]
)
@pytest.mark.parametrize("result", ["complete", "cancel", "pause", "decline"])
def test_a_request_cannot_complete_a_journey_whose_purpose_is_a_lesson(
    n: str, k: str, skill: str, result: str
) -> None:
    w, last = meeting(n, k, moved=False)
    play.enter(w, n, "")
    if result == "decline":
        w.people[k].traits.update(empathy=1, diligence=1)
        w.people[k].hunger = 4
    p = w.people[n]
    before = p.skills.get(skill, 0)
    start = w.at
    job = play.parse(w, f"travel for study {skill} {k}", "", decisions.disabled)
    clock.begin(w, job)
    j = w.journeys[n]
    route = w.current_event(j.source)
    assert route and last in route.causes and j.stops[0].seconds == H
    assert w.tasks[n].walking and k not in w.tasks
    clock.advance(w, w.tasks[n].due)
    assert p.site == "Inn" and w.at - start == 720 and p.skills.get(skill, 0) == before
    if result == "decline":
        assert n not in w.tasks and k not in w.tasks and n not in w.journeys
        assert j.result and j.result.status == "declined" and j.result.elapsed == 720
        assert not w.economy.experience.get(n)
        w.check()
        return
    assert j.result is None and w.journeys[n] is j
    active = w.tasks[n]
    assert active.verb == "attend" and active.journey == j.source and active.due - w.at == H
    assert w.tasks[k].verb == "teach" and w.tasks[k].target == n
    wrong = w.model_copy(deep=True)
    wrong.tasks[n].item = "other"
    with pytest.raises(Invalid, match="appointment"):
        wrong.check()
    clock.advance(w, active.due - 1)
    w = World.model_validate_json(w.model_dump_json())
    w.check()
    assert w.journeys[n].result is None and not w.economy.experience.get(n)
    if result == "cancel":
        activities.stop(w, n)
    elif result == "pause":
        activities.stop(w, k, suspend=True)
    else:
        clock.advance(w, active.due)
    assert n not in w.journeys and k not in w.tasks and n not in w.tasks
    [end] = [
        e.journey_result for e in w.events if e.journey_result and e.journey_result.journey == j.source
    ]
    assert end and end.elapsed == w.at - start
    if result == "complete":
        assert end.status == "completed" and end.elapsed == 720 + H
        evidence = w.current_event(end.last)
        assert evidence and evidence.kind == "lesson" and evidence.resolution
        assert evidence.resolution.attended == {n: H} and w.economy.experience[n]
    else:
        assert end.status == "interrupted" and end.elapsed == 719 + H
        assert not w.economy.experience.get(n)
        if result == "pause":
            activities.resume(w, k)
            clock.advance(w, active.due)
            assert w.economy.experience[n] and n not in w.journeys
            assert len([e for e in w.events if e.journey_result]) == 1
    w.check()


def test_player_and_standing_request_end_with_the_same_participants_and_receipt(tmp_path: Path) -> None:
    n, k = "Kit", "Iona"
    w, _ = meeting(n, k, moved=False)
    db = Ledger(tmp_path)
    db.start("history", w)
    words = "travel for study repair Iona"
    for line, delay in (("now", 0), ("order", 60)):
        db.enter("history", line, n)
        start = w.at + delay
        if delay:
            db.run(line, Command(kind="order", text="in 1m, " + words))
            _, midway = through(db, line, start + 720 + H - 1)
            assert midway.tasks[n].journey == midway.journeys[n].source
            assert midway.tasks[k].verb == "teach" and not midway.economy.experience.get(n)
            rev, end = through(Ledger(tmp_path), line, start + 720 + H)
        else:
            rev, end = db.run(line, Command(kind="action", text=words))
        assert end.at == start + 720 + H and end.people[n].skills["repair"] == 1
        assert n not in end.journeys and not {n, k}.intersection(end.tasks)
        log = db.history(line, limit=end.serial)
        [done] = [e.journey_result for e in log if e.actor == n and e.journey_result]
        assert done and done.elapsed == 720 + H and done.status == "completed"
        [receipt] = [e for e in log if e.number == done.last]
        assert receipt.kind == "lesson" and receipt.resolution
        assert receipt.resolution.participants == [k, n] and receipt.resolution.attended == {n: H}
        assert Ledger(tmp_path).replay(line) == rev
