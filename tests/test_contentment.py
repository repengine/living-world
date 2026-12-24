"""Ground a preference for continuity in a real choice and its result."""

from pathlib import Path

import pytest
from operations import complete_activity

from living_world.application.journal import Ledger
from living_world.domain import DAY, Invalid, accounts
from living_world.domain.state import Command, H
from living_world.settings.coast import opening
from living_world.simulation import ambitions, clock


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
            assert review.options[alternative].action == "experiment"
            assert review.options[alternative].method == skill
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


def test_a_wish_and_two_good_shifts_without_a_ready_experiment_are_not_enough() -> None:
    w = opening(42, False)
    p = w.people["Luz"]
    p.traits.update(risk=16, curiosity=74, ambition=32)
    p.aptitude["grind"] = 81
    clock.advance(w, 2 * DAY)
    r = p.development.review
    assert r and r.outcome == "preferred routine" and len(r.satisfactions) == 2
    [other] = r.scores.keys() - {r.routine}
    assert r.options[other].method == "grind" and not p.inventory.get("grain")
    assert not r.options[other].action and not r.content
    # A quote was seen too. It still cannot be substituted for pay at a new review.
    quotes = [e.number for e in w.events if e.actor == p.name and e.kind == "shift quote"]
    assert len(quotes) == 2
    revised = r.model_copy(deep=True)
    revised.satisfactions = quotes
    revised.options[r.routine].basis = quotes
    with pytest.raises(Invalid, match="recent outcomes"):
        w.emit(
            p.name,
            "personal review",
            "I got what I wanted.",
            comparison=revised,
            changes=r.scores,
            audience=[],
            channel="inference",
            choice=r.choice,
        )
    assert p.development.review == r
    w.check()


@pytest.mark.parametrize("worker,skill,sample", [("Luz", "grind", "grain"), ("Corin", "chop", "wood")])
@pytest.mark.parametrize("suitable", [True, False])
def test_a_new_sample_allows_a_fresh_choice_without_assigning_an_aim(
    worker: str, skill: str, sample: str, suitable: bool
) -> None:
    w = opening(42, False)
    p = w.people[worker]
    p.traits.update(risk=43, curiosity=74, ambition=32)
    p.aptitude[skill] = 81
    clock.advance(w, 2 * DAY)
    d = p.development
    first = d.source
    old = d.review
    assert old and old.choice == ambitions.QUIET and not old.content
    assert not d.aims and d.due > w.day + 28
    [wish] = old.scores.keys() - {old.routine}
    assert old.options[wish].interest == "mastery" and old.options[wish].method == skill
    assert sample in old.options[wish].reason and not old.options[wish].action
    assert old.options[wish].requires == {sample: 1}

    # Only the incoming gift is controlled. Neither the recipient's priority
    # nor their choice of how to use the sample is supplied.
    item = sample if suitable else "ore"
    accounts.endow(w, "Iona", 0, {item: 1})
    complete_activity(w, "Iona", "give", item, worker)
    [delivery] = [
        e for e in w.events if e.actor == "Iona" and e.kind == "aid" and e.counterparty == worker
    ]
    if not suitable:
        assert d.source == first and not d.aims and p.inventory[item] == 1
    else:
        review = w.current_event(d.source)
        assert review and review.comparison and review.at == delivery.at
        assert {delivery.number, first} <= set(review.causes)
        assert not review.for_viewer("Iona")
        new = review.comparison
        assert new.options[wish].action == "experiment" and not new.options[wish].requires
        assert (
            new.scores[wish] > old.scores[wish] and new.scores[new.routine] == old.scores[old.routine]
        )
        if worker == "Corin":
            assert new.content and new.choice == ambitions.QUIET
            assert not d.aims and p.inventory[sample] == 1
        else:
            task = w.tasks[worker]
            assert new.choice == wish and d.aims["mastery"].origin == review.number
            assert task.verb == "experiment" and accounts.claims(task)[worker] == {item: 1}
            activity = w.current_event(task.decision)
            assert activity and {review.number, delivery.number} <= set(activity.causes)
            clock.advance(w, task.due)
            [trial] = [e for e in w.events if e.actor == worker and e.kind == "trial"]
            assert trial.skill == skill and trial.changes[item] == -1
            assert trial.at == delivery.at + 3 * H and not p.inventory[item]
    w.check()


def test_a_first_step_needs_the_whole_missing_batch_once() -> None:
    from living_world.domain.deliberation import Alternative

    option = Alternative(reason="A batch for both households", requires={"water": 2, "flour": 3})
    stock = {"water": 2, "flour": 4, "grain": 1}
    assert not option.supplied({"water": 1, "flour": 4}, {"flour": 3})
    assert not option.supplied(stock, {"grain": 1})
    assert not option.supplied(stock, {"flour": 1})
    assert option.supplied(stock, {"flour": 2})
    assert option.supplied(stock, {"water": 1})
