"""An intended date is an opportunity to decide again, including after occupation."""

from pathlib import Path

from living_world.application.journal import Ledger
from living_world.domain import DAY, accounts
from living_world.domain.state import Command, H, Task, World
from living_world.settings.coast import opening
from living_world.simulation import clock, occupation


def check_follow_up(w: World, n: str, source: int, at: int, material: str) -> None:
    [review] = [
        e for e in w.events if e.actor == n and e.kind == "personal review" and source in e.causes
    ]
    assert review.at == at and review.comparison and not review.audience
    [decision] = [
        e
        for e in w.events
        if e.actor == n and e.at == at and e.kind == "decision" and source in e.causes
    ]
    assert review.number in decision.causes and decision.comparison
    assert decision.choice == "buy a sample of " + material
    [sample] = [
        e
        for e in w.events
        if e.actor == n and e.kind == "purchase" and e.at > at and e.changes.get(material)
    ]
    assert sample.resolution and sample.resolution.decision == decision.number
    assert sample.changes["coins"] < 0
    [trial] = [e for e in w.events if e.kind == "trial" and e.actor == n and e.at > at]
    assert trial.resolution and trial.resolution.elapsed == 3 * H and trial.changes[material] == -1
    retry = w.current_event(trial.resolution.decision)
    assert retry and sample.number in retry.causes
    aim = w.people[n].development.aims["mastery"]
    assert aim.attempt_sources == [source, trial.number]
    assert n not in w.reconsider


def test_a_setback_reaches_a_new_choice_when_due_or_on_becoming_free(tmp_path: Path) -> None:
    initial = opening()
    clock.advance(initial, 9 * DAY - 60)
    failed = {}
    for n, day in [("Luz", 9), ("Bran", 10)]:
        p = initial.people[n]
        aim = p.development.aims["mastery"]
        [source] = aim.attempt_sources
        trial = initial.current_event(source)
        assert trial and trial.check and trial.check.result == "setback"
        assert aim.next_step == day and p.focus and p.focus.next_review > day
        failed[n] = source
    at = 9 * DAY
    start = initial.model_dump_json()
    # A control with the same lived attempt and motivation, but little spare cash.
    low = World.model_validate_json(start)
    accounts.transfer(low, "Luz", "outside", "coins", low.people["Luz"].coins - 7)
    ready = World.model_validate_json(start)
    # A five-minute conversation starts when Luz wakes. Her own review
    # is due at midnight and must remain pending until the exchange ends.
    for branch in (ready, low):
        clock.advance(branch, at)
        talk = branch.tasks["Luz"]
        assert talk.verb == "gossip" and talk.started == at and talk.due == at + 300
        clock.advance(branch, talk.due - 1)
        waiting = branch.reconsider["Luz"]
        assert waiting.aims == waiting.activities == [failed["Luz"]]
        assert not any(e.actor == "Luz" and e.kind == "decision" for e in branch.events)
    available = ready.tasks["Luz"].due
    clock.advance(low, at + 6 * H)
    [decision] = [
        e for e in low.events if e.actor == "Luz" and e.kind == "decision" and failed["Luz"] in e.causes
    ]
    assert decision.at == available and decision.choice == "keep my present routine"
    assert not any(e.actor == "Luz" and e.kind in {"purchase", "trial"} for e in low.events)
    low.check()

    # Change only the remaining duration of rest. No application or new
    # experiment is prescribed. Both pending reasons must survive a reload.
    asleep = World.model_validate_json(start)
    assert occupation.stop(asleep, "Luz").verb == "rest"
    clock.begin(asleep, Task(actor="Luz", verb="rest", units=2))
    free = asleep.tasks["Luz"].due
    clock.advance(asleep, free - 1)
    pending = asleep.reconsider["Luz"]
    assert pending.aims == pending.activities == [failed["Luz"]]
    assert not any(e.actor == "Luz" and e.kind == "decision" for e in asleep.events)
    db = Ledger(tmp_path)
    db.start("rest", asleep)
    rev, after = Ledger(tmp_path).run("rest", Command(kind="advance", until=at + 8 * H))
    check_follow_up(after, "Luz", failed["Luz"], free, "grain")
    assert db.replay("rest") == rev

    clock.advance(ready, 10 * DAY + 6 * H)
    check_follow_up(ready, "Luz", failed["Luz"], available, "grain")
    check_follow_up(ready, "Bran", failed["Bran"], 10 * DAY, "wood")
    ready.check()
