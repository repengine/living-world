"""Ground a preference for continuity in a real choice and its result."""

from pathlib import Path

import pytest

from living_world.application.journal import Ledger
from living_world.domain import DAY, accounts
from living_world.domain.state import Command, H
from living_world.settings.coast import opening
from living_world.simulation import ambitions


@pytest.mark.parametrize("risk,aptitude", [(16, 81), (82, 81), (16, 50)])
def test_satisfaction_can_support_a_choice_to_keep_time_for_regular_work(
    tmp_path: Path, risk: int, aptitude: int
) -> None:
    w = opening(42, False)
    people = {"Corin": ("chop", "wood"), "Luz": ("grind", "grain")}
    for n, (skill, sample) in people.items():
        p = w.people[n]
        p.traits.update(risk=risk, curiosity=74, ambition=32)
        p.aptitude[skill] = aptitude
        accounts.endow(w, n, 0, {sample: 1})
    db = Ledger(tmp_path)
    db.start("steady", w)
    _, before = db.run("steady", Command(kind="advance", until=2 * DAY))
    rev, after = Ledger(tmp_path).run("steady", Command(kind="advance", until=2 * DAY + 10 * H))
    experiment = risk == 82
    for n, (skill, sample) in people.items():
        p = before.people[n]
        d = p.development
        review = d.review
        assert review and review.judgment == "policy" and not review.urgent
        visited = [e for e in before.events if e.actor == n and e.kind == "work decision"]
        assert len(visited) == 2 and len(review.satisfactions) == 2
        for choice, receipt in zip(visited, review.satisfactions, strict=True):
            assert choice.comparison and choice.choice == skill
            wish = choice.comparison.expectation
            assert wish and wish.alternative in choice.changes and wish.alternative != "rest"
            paid = before.current_event(receipt)
            assert paid and paid.actor == n and paid.changes["coins"] == wish.wanted["coins"]
            assert paid.kind == "wage" and paid.number in review.options[review.routine].basis
        assert accounts.possessed(before, n)[sample] == 1 and p.practice[skill].count == 2
        assert p.inventory[sample] == 1 - int(experiment)
        if experiment:
            task = before.tasks[n]
            assert task.verb == "experiment" and accounts.claims(task)[n] == {sample: 1}
            assert task.due == 2 * DAY + 3 * H and not d.aims["mastery"].attempts

        assert p.coins >= 12 and not (p.arrears or p.hunger or p.thirst)
        assert review.content == (not experiment and aptitude == 81)
        if aptitude == 50:
            assert review.outcome == "no alternative" and d.choice == ambitions.NO_PROPOSAL
        else:
            [alternative] = review.scores.keys() - {ambitions.QUIET}
            assert (
                skill in alternative and p.practice[skill].latest in review.options[alternative].basis
            )
            assert (d.choice == alternative) == experiment
        events = [e for e in after.events if e.actor == n]
        trials = [e for e in events if e.kind == "trial"]
        [next_choice] = [e for e in events if e.kind == "work decision"]
        [shift] = [e for e in events if e.kind == "work"]
        [work] = [e.resolution for e in events if e.resolution and shift.number in e.resolution.results]
        assert work.decision == next_choice.number and work.completed
        assert work.attempt in shift.causes
        assert d.source in next_choice.causes and next_choice.choice == shift.skill
        person = after.people[n]
        if experiment:
            [trial] = trials
            aim = person.development.aims["mastery"]
            assert aim.origin == d.source and trial.number in aim.attempt_sources
            assert trial.resolution and trial.resolution.elapsed == 3 * H
            assert trial.changes[sample] == -1 and not person.inventory[sample]
            assert not aim.proof and trial.number < next_choice.number
        else:
            assert not trials and not d.aims and person.inventory[sample] == 1
        if n == "Luz" and experiment:
            assert shift.skill == "till" and work.elapsed == 2 * H
            assert person.skills["till"] == 1
        else:
            assert shift.skill == skill and work.elapsed == 4 * H
        [pay] = [e for e in events if e.kind == "wage"]
        assert pay.settlements[0].performance == shift.number
        assert pay.changes["coins"] == (3 if n == "Luz" and experiment else 5)
        assert not next_choice.for_viewer("Jon")
    assert db.replay("steady") == rev
