"""First a notice, then evidence of a possible teacher. Neither implies a shift."""

from pathlib import Path

import pytest
from test_opportunities import trade_post

from living_world.application.journal import Ledger
from living_world.domain import DAY, Invalid
from living_world.domain.state import Command, H, World
from living_world.settings.coast import opening
from living_world.simulation import clock


def opening_for(skill: str, worker: str) -> World:
    w = opening(both=False)
    role = trade_post(w, skill)
    role.capacity = 2
    role.members[worker] = 0
    return w


@pytest.mark.parametrize("skill,worker,observer", [("fish", "Ewan", "Sol"), ("repair", "Iona", "Sela")])
def test_the_resident_discovers_a_teacher_learns_and_reassesses_a_post(
    tmp_path: Path, skill: str, worker: str, observer: str
) -> None:
    # Only the unfilled post and incumbent are new. No preferences, lessons,
    # staff decisions or routines come from this test.
    w = opening_for(skill, worker)
    who = w.people[observer]
    assert not who.skills.get(skill) and skill not in who.goal and not who.development.aims
    assert worker not in who.contacts and worker not in who.household_trades
    db = Ledger(tmp_path)
    db.start("seek", w)
    _, early = db.run("seek", Command(kind="advance", until=DAY + 10 * H - 1))
    p = early.people[observer]
    role = early.civic.posts[-1]
    notice = next(d for d in p.development.discoveries.values() if d.offer.subject == role.name)
    assert notice.interested and p.focus and p.focus.next_review > early.day
    initial = early.current_event(p.focus.source)
    application = "apply for " + role.name
    assert (
        initial
        and initial.comparison
        and initial.comparison.options[application].excluded == "unavailable"
    )
    _, during = db.run("seek", Command(kind="advance", until=DAY + 11 * H - 1))
    assert skill not in during.people[observer].skills
    assert during.tasks[observer].target == worker and during.tasks[worker].verb == "teach"
    assert observer not in during.civic.applications
    _, hired = db.run("seek", Command(kind="advance", until=DAY + 12 * H))
    appointment = hired.civic.posts[-1].members[observer]
    assert hired.people[observer].work == who.work
    assert hired.people[observer].preferred_trade == skill and hired.people[observer].skills[skill] == 1
    rev, end = db.run("seek", Command(kind="advance", until=2 * DAY + 12 * H))
    all_events = db.history("seek", limit=end.serial)
    seen = next(
        e for e in all_events if e.kind == "work" and e.actor == worker and e.for_viewer(observer)
    )
    request = next(
        e
        for e in all_events
        if e.actor == observer and e.kind == "decision" and seen.number in e.causes
    )
    assert request.choice == f"ask {worker} to teach me {skill}" and request.at == seen.at
    assert request.comparison and request.comparison.options[request.choice].basis == [
        notice.source,
        seen.number,
    ]
    assert not request.for_viewer(worker)
    practice = next(e for e in all_events if e.kind == "lesson" and e.counterparty == observer)
    learned = next(e for e in all_events if e.kind == "learned" and practice.number in e.causes)
    apply = next(e for e in all_events if e.actor == observer and e.choice == application)
    assert apply.at == learned.at == seen.at + H and learned.number in apply.causes
    assert request.number < practice.number < learned.number < apply.number < appointment
    assert practice.resolution and practice.resolution.attended == {observer: H}
    appoint = all_events[appointment - 1]
    assert appoint.actor not in (observer, worker) and appoint.kind == "appointment"
    new = end.people[observer]
    shift = all_events[new.routine.outcome - 1]
    decision = all_events[new.routine.source - 1]
    assert shift.kind == "work" and decision.comparison and decision.choice == shift.skill
    if skill == "fish":
        assert shift.skill == skill and new.work == skill
        assert any(
            e.kind == "livelihood" and {appointment, shift.number} <= set(e.causes) for e in all_events
        )
        assert any(
            e.kind == "wage" and shift.number in e.causes and e.changes["coins"] == role.wage
            for e in all_events
        )
    else:
        assert shift.skill == "weave" and new.work == who.work and skill not in new.practice
        missed = decision.comparison.options[skill]
        assert missed.excluded == "No regular shift in repair is requested now." and missed.basis == [
            appointment
        ]
        assert decision.comparison.options[shift.skill].reason == "cloth is in demand"
    assert db.replay("seek") == rev


def test_notice_during_occupied_time_waits_for_the_actual_break_and_survives_restore() -> None:
    w = opening_for("till", "Jon")
    # Tarn can fill the first vacancy. Luz can then learn from Tarn and take another.
    filled = w.model_copy(deep=True)
    limited = w.model_copy(deep=True)
    limited.civic.posts[-1].capacity += 1
    w.civic.posts[-1].capacity += 2
    clock.advance(filled, DAY + 10 * H)
    assert "Tarn" in filled.civic.posts[-1].members
    missed = next(
        d for d in filled.people["Sela"].development.discoveries.values() if d.offer.skill == "till"
    )
    assert missed.interested and missed.withdrawn and "Sela" not in filled.reconsider
    assert not any(e.actor == "Sela" and e.choice == "ask Jon to teach me till" for e in filled.events)
    clock.advance(limited, DAY + 10 * H)
    assert set(limited.civic.posts[-1].members) == {"Jon", "Tarn", "Luz"}
    assert "Sela" not in limited.reconsider
    assert not any(e.actor == "Sela" and e.kind == "instruction request" for e in limited.events)
    clock.advance(w, DAY + 9 * H)
    assert w.civic.posts[-1].members.keys() == limited.civic.posts[-1].members.keys()
    luz = next(e for e in w.events if e.actor == "Luz" and e.choice == "ask Tarn to teach me till")
    assert luz.number < w.people["Luz"].learned_from["till"] < w.civic.posts[-1].members["Luz"]
    n = "Sela"
    seen = w.reconsider[n].activities.copy()
    assert seen == sorted(w.people[n].examples[k]["till"].event for k in ("Luz", "Jon", "Tarn"))
    assert len(set(seen)) == 3
    work = w.tasks[n]
    assert work.verb == "work" and work.due > w.at
    other = w.model_copy(deep=True)
    other.reconsider[n].activities = [
        next(e.number for e in other.events if not e.audience and not e.observations)
    ]
    with pytest.raises(Invalid, match="own evidence"):
        other.check()
    z = World.model_validate_json(w.model_dump_json())
    clock.advance(w, work.due)
    clock.advance(z, work.due - 1)
    assert z.reconsider[n].activities == seen and z.tasks[n].verb == "work"
    clock.advance(z, work.due)
    assert n not in z.reconsider and w.model_dump() == z.model_dump()
    choices = [
        e for e in w.events if e.actor == n and set(seen) <= set(e.causes) and e.kind == "decision"
    ]
    assert (
        len(choices) == 1
        and choices[0].at == work.due
        and choices[0].choice == "ask Luz to teach me till"
    )
    decision = choices[0]
    assert decision.comparison
    for worker in ("Jon", "Luz", "Tarn"):
        option = f"ask {worker} to teach me till"
        rating = decision.comparison.options[option]
        assert not rating.excluded and option in decision.changes
        sight = w.people[n].examples[worker]["till"]
        assert sight.event in rating.basis and work.started < sight.at < decision.at
    z.check()
