"""The person who knows a trade and the one who can teach it can differ."""

import pytest

from living_world.domain import Invalid
from living_world.domain.deliberation import Alternative
from living_world.domain.state import H, Task
from living_world.settings.coast import opening
from living_world.simulation import clock, decisions, instruction


@pytest.mark.parametrize("ability", [True, False])
def test_a_job_change_out_of_sight_leaves_the_pupils_expectation_intact(ability: bool) -> None:
    w = opening()
    tutor = w.people["Iona"]
    tutor.work = "merchant"
    if not ability:
        tutor.skills.pop("repair")
    instruction.consider(w, "Kit", submit=clock.begin)
    review = w.events[0]
    assert review.comparison and review.comparison.outcome == "chose an alternative"
    assert review.choice == "ask Iona to teach me repair"
    assert "trade" not in " ".join(review.changes)
    assert not review.for_viewer("Iona")
    assert bool(w.tasks) == ability
    if ability:
        clock.advance(w, H)
        learned = w.people["Kit"].examples["Iona"]["repair"]
        assert learned.shared and learned.occurrence == "lesson"
        assert w.people["Kit"].skills["repair"] == 1
        link = w.people["Kit"].mentorship
        assert link and link.practice == learned.event
        assert instruction.examples(w.people["Kit"])["Iona", "repair"][1] == link.source
    else:
        assert w.events[-1].kind == "instruction unavailable"
        assert not w.people["Kit"].examples
    w.check()


@pytest.mark.parametrize("words", ["Who are you?", "What's your job?"])
def test_contact_alone_supplies_no_trade_and_the_listener_has_a_personal_source(words: str) -> None:
    w = opening()
    work = "job" in words
    task = Task(actor="Bran", verb="speak", target="Ewan", words=words)
    clock.begin(w, task)
    clock.advance(w, task.due)
    pupil = w.people[task.actor]
    assert task.target in pupil.contacts
    assert ("Ewan", "fish") in instruction.examples(pupil) if work else not pupil.examples
    assert "Ewan" not in w.people["Sela"].examples
    reply = next(e for e in w.events if e.kind == "reply")
    before = w.serial
    instruction.consider(w, task.actor, submit=clock.begin)
    review = w.current_event(before + 1)
    assert review and review.comparison
    proposed = "ask Ewan to teach me fish"
    assert (proposed in review.changes) == work
    if work:
        assert review.choice == proposed
        assert review.comparison.options[proposed].basis == [reply.number]
        assert reply.number in review.causes
        assert not pupil.practice and "fish" not in pupil.skills
        w.check()
        pupil.examples["Sela"] = pupil.examples["Ewan"]
        with pytest.raises(Invalid, match="personal source"):
            w.check()
    else:
        assert reply.number not in review.causes
        w.check()


def test_a_crowded_choice_keeps_a_way_to_refuse_and_records_what_was_presented() -> None:
    w = opening()
    w.local = True
    w.model = decisions.MODEL
    ratings = {"keep my time": 0, **{f"study with {n}": i for i, n in enumerate(w.people, 1)}}
    reasons = {
        label: Alternative(reason="I could " + label, score=point) for label, point in ratings.items()
    }

    def decline(q: decisions.Question) -> decisions.Reply:
        assert q.options[-1] == "keep my time" and len(q.options) == decisions.MAX_OPTIONS
        assert "I could study with Ewan" not in q.facts
        return decisions.Reply(choice=len(q.options))

    picked, src = decisions.weigh(
        w,
        "Kit",
        "Whom could I ask?",
        ratings,
        decline,
        kind="study decision",
        reasons_for=reasons,
        routine="keep my time",
    )
    event = w.current_event(src)
    assert picked == "keep my time" and event and event.comparison
    assert event.comparison.outcome == "preferred routine"
    assert set(event.comparison.presented) < event.changes.keys()
