"""A missed opportunity may return. No one has promised to help just because they are free."""

import pytest
from test_job_visits import council

from living_world.domain import Invalid
from living_world.domain.state import Command, H, Task, World
from living_world.settings.coast import opening
from living_world.simulation import clock, decisions, plans, play


@pytest.mark.parametrize(("skill", "teacher"), [("fish", "Ewan"), ("repair", "Iona")])
def test_two_people_can_separately_learn_from_one_worker_without_double_booking(
    skill: str, teacher: str
) -> None:
    # Both observers start here. The player vacates one post. No study or travel is scripted.
    w = council(skill, teacher, "Sol")
    w.people["Sela"].site = "Inn"
    play.enter(w, "Bess", "")
    play.step(w, Command(kind="action", text="quit assistant"), decisions.disabled)
    clock.advance(w, 11 * H + 15 * 60 - 1)
    second = w.people["Sol"]
    focus = second.focus
    choice = f"ask {teacher} to teach me {skill}"
    assert focus and focus.awaiting == {choice: teacher} and focus.chosen == "keep my present routine"
    source = focus.source
    prior = w.current_event(source)
    assert prior and prior.comparison and prior.comparison.options[choice].excluded == "unavailable"
    first = w.tasks[teacher]
    assert first.target == "Sela" and first.due == w.at + 1 and "Sol" not in w.tasks
    invalid = w.model_copy(deep=True)
    copy = invalid.people["Sol"].focus
    assert copy
    copy.awaiting[choice] = "Bess"
    with pytest.raises(Invalid, match="obstacle"):
        invalid.check()
    again = World.model_validate_json(w.model_dump_json())
    clock.advance(w, first.due)
    cue = next(e for e in w.events if e.actor == "Sol" and e.kind == "opportunity")
    assert cue.at == first.due and cue.causes == [source] and cue.audience == ["Sol"]
    assert "Sela" not in cue.text and skill not in cue.text
    later = w.current_event(focus.source)
    assert later and cue.number in later.causes and later.choice == choice and len(later.changes) > 1
    next_lesson = w.tasks[teacher]
    assert next_lesson.target == "Sol" and next_lesson.started == first.due and not focus.awaiting
    assert next_lesson.decision != first.decision and skill not in second.skills
    clock.advance(w, 13 * H)
    clock.advance(again, 13 * H)
    assert w.model_dump() == again.model_dump()
    lessons = [e for e in w.events if e.kind == "lesson" and e.actor == teacher]
    assert [e.counterparty for e in lessons] == ["Sela", "Sol"]
    assert all(e.resolution and e.resolution.elapsed == H for e in lessons)
    assert all(w.people[n].skills[skill] == 1 and n in w.civic.applications for n in ("Sela", "Sol"))
    w.check()


@pytest.mark.parametrize("near", [True, False])
def test_a_creditor_becoming_free_only_matters_if_the_debtor_can_tell(near: bool) -> None:
    w = opening()
    n, k = "Harri", "Odo"
    p = w.people[n]
    clock.begin(w, Task(actor=k, verb="rest" if near else "move", item="" if near else "Inn"))
    plans.review(w, n, decisions.disabled, submit=clock.begin)
    assert p.focus and p.focus.awaiting == {"repay a creditor": k} and p.focus.obstacle
    amount = p.debts[k]
    clock.advance(w, H + 60)
    opportunities = [e for e in w.events if e.actor == n and e.kind == "opportunity"]
    if near:
        [heard] = opportunities
        assert heard.at == H and not p.focus.awaiting
        [paid] = [e for e in w.events if e.kind == "repayment" and e.actor == n]
        result = paid.resolution
        assert result and result.elapsed == 60 and result.participants == [n, k]
        decision = w.current_event(result.decision)
        assert decision and heard.number in decision.causes and decision.choice == "repay a creditor"
        assert p.debts[k] == 1 and p.coins == 5
    else:
        assert not opportunities and p.debts[k] == amount and p.focus.awaiting
    w.check()
