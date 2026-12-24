"""A missed qualification can be a reason to ask a person about learning."""

import pytest
from test_opportunities import trade_post

from living_world.domain.state import H, Task
from living_world.settings.coast import opening
from living_world.simulation import clock, decisions, discovery, plans, staffing


@pytest.mark.parametrize("n,skill,worker", [("Nell", "fish", "Ewan"), ("Hale", "till", "Jon")])
@pytest.mark.parametrize("barrier", ["", "decline", "closed", "uninterested"])
def test_an_example_and_a_reason_can_together_support_a_request(
    n: str, skill: str, worker: str, barrier: str
) -> None:
    w = opening(both=False)
    p = w.people[n]
    role = trade_post(w, skill)
    role.members[worker] = 0
    role.capacity = 2
    if barrier == "uninterested":
        p.traits["curiosity"] = 1
        p.development.faculties.perception = 1
    if barrier == "decline":
        w.people[worker].traits.update(empathy=1, diligence=1)
    assert not p.skills.get(skill) and not p.development.aims and worker not in p.contacts
    discovery.inspect(w, n)
    lead = p.development.discoveries[staffing.vacancy(w, role).key()]
    # Isolate the subsequent decision. This first shift is a controlled demonstration.
    shift = Task(actor=worker, verb="work", item=skill, work_for="paid")
    clock.begin(w, shift)
    clock.advance(w, shift.due - 1)
    if barrier == "closed":
        role.capacity = 1
    clock.advance(w, shift.due)
    if barrier == "uninterested":
        assert not p.focus
        plans.review(w, n, decisions.disabled, submit=clock.begin)
    assert p.focus
    choice = w.current_event(p.focus.source)
    assert choice and choice.comparison
    label = f"ask {worker} to teach me {skill}"
    if barrier in {"closed", "uninterested"}:
        assert label not in choice.comparison.options
        assert (worker in p.examples) == (barrier == "closed")
        assert not any(e.kind == "instruction request" for e in w.events)
    else:
        sight = p.examples[worker][skill]
        assert choice.choice == label and choice.comparison.options[label].basis == [
            lead.source,
            sight.event,
        ]
        assert {lead.source, sight.event}.issubset(choice.causes) and not choice.for_viewer(worker)
        assert len(choice.changes) >= 2 and not p.practice and skill not in p.skills
        request = next(e for e in w.events if e.kind == "instruction request")
        answer = next(e for e in w.events if e.kind == "study decision" and e.actor == worker)
        assert request.actor == n and request.counterparty == worker and request.number in answer.causes
        if barrier == "decline":
            assert answer.choice == "keep my time free" and w.events[-1].kind == "declined"
            assert n not in w.tasks and not p.learned_from
        else:
            assert w.tasks[n].target == worker and w.tasks[worker].decision == answer.number
            clock.advance(w, shift.due + H - 1)
            assert skill not in p.skills
            clock.advance(w, shift.due + H)
            lesson = next(e for e in w.events if e.kind == "lesson" and e.actor == worker)
            assert lesson.resolution and lesson.resolution.attended == {n: H}
            assert p.skills[skill] == 1 and p.learned_from[skill] > lesson.number and not p.practice
            assert n not in role.members and not p.preferred_trade
    w.check()
