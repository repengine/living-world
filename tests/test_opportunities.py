"""A market or office has a notice. It takes a visitor to learn its terms."""

from pathlib import Path

import pytest

from living_world.application.journal import Ledger
from living_world.domain import DAY, Invalid
from living_world.domain.state import Command, H, Post, Task, World
from living_world.settings.coast import opening
from living_world.simulation import clock, decisions, discovery, plans, play, staffing


def trade_post(w: World, skill: str = "weave") -> Post:
    trade = Post(
        town="Greyhaven", name="assistant", skill=skill, minimum=1, wage=7, capacity=1, public=False
    )
    w.civic.posts.append(trade)
    return trade


def test_unqualified_visitors_can_still_learn_what_they_need_to_do() -> None:
    w = opening()
    role = trade_post(w)
    n = "Vera"
    play.enter(w, n, "")
    p = w.people[n]
    offer = staffing.vacancy(w, role)
    assert offer.terms in play.notebook(w)["Staffing"] and role not in staffing.board(w, n)
    assert "apply assistant" not in play.suggestions(w)
    with pytest.raises(Invalid, match="requirements"):
        clock.begin(w, Task(actor=n, verb="apply", item=role.name))
    p.skills[role.skill] = 1
    assert role in staffing.board(w, n) and "apply assistant" in play.suggestions(w)
    p.site = "Inn"
    assert offer.terms not in play.notebook(w)[
        "Staffing"
    ] and "apply assistant" not in play.suggestions(w)
    w.check()


@pytest.mark.parametrize("service", ["market", "council"])
def test_dated_opportunities_are_private_and_can_become_stale(service: str) -> None:
    w = opening()
    n = "Vera"
    p = w.people[n]
    role = trade_post(w) if service == "market" else staffing.name(w, p.town, "watch")
    w.services[p.town][service] = "Inn"
    offer = staffing.vacancy(w, role)
    assert offer in staffing.vacancies(w, p.town)
    discovery.inspect(w, n)
    known = p.development.discoveries
    assert offer.key() not in known
    p.site = "Inn"
    [learned] = discovery.inspect(w, n)
    assert learned.offer == offer and learned.current(w.at)
    e = w.current_event(learned.source)
    assert e and e.audience == [n] and e.site == "Inn" and e.text == offer.terms
    assert not e.for_viewer("Bess") and not w.people["Bess"].development.discoveries
    serial = w.serial
    assert discovery.inspect(w, n) == [learned] and w.serial == serial
    p.site = "Square"
    role.capacity = len(role.members)
    discovery.inspect(w, n)
    assert known[offer.key()] == learned and learned.current(w.at)
    assert not learned.current(offer.until) and offer.until > DAY
    p.site = "Inn"
    discovery.inspect(w, n)
    assert learned.withdrawn and not learned.current(w.at)
    role.capacity += 1
    [again] = discovery.inspect(w, n)
    assert learned.withdrawn < again.source and again.current(w.at)
    w.check()
    World.model_validate_json(w.model_dump_json()).check()
    again.offer.terms = "I have been appointed."
    with pytest.raises(Invalid, match="notice"):
        w.check()


def test_seeing_no_notice_is_different_from_sleeping_through_one() -> None:
    w = opening()
    n = "Vera"
    role = trade_post(w)
    clock.begin(w, Task(actor=n, verb="rest", units=1))
    assert staffing.vacancy(w, role) in staffing.vacancies(w, "Greyhaven")
    assert not discovery.inspect(w, n)
    role.capacity = 0
    assert not any(post.subject == role.name for post in staffing.vacancies(w, "Greyhaven"))
    assert not w.people[n].development.discoveries


@pytest.mark.parametrize(
    "mode", ["absent", "unseen", "overlooked", "unavailable", "refused", "applied"]
)
def test_the_same_vacancy_can_be_missed_screened_declined_or_pursued(mode: str) -> None:
    """A single review isolates attention from timing. The resident makes the choice."""
    w = opening()
    n = "Nell"
    p = w.people[n]
    if mode != "absent":
        role = trade_post(w)
    if mode != "unavailable":
        p.skills["weave"] = 2
    if mode == "unseen":
        p.site = "Inn"
    if mode == "overlooked":
        p.development.faculties.perception = 2
    if mode == "refused":
        p.traits.update(risk=1, loyalty=98)
    visible = staffing.vacancies(w, p.town)
    assert any(x.subject == "assistant" for x in visible) == (mode != "absent")
    plans.review(w, n, decisions.disabled, submit=clock.begin)
    assert p.focus
    e = w.current_event(p.focus.source)
    assert e and e.comparison and not e.audience
    plan = "apply for assistant"
    if mode in {"absent", "unseen"}:
        assert plan not in e.comparison.options
        assert not any(x.offer.subject == "assistant" for x in p.development.discoveries.values())
    else:
        record = p.development.discoveries[staffing.vacancy(w, role).key()]
        assessment = e.comparison.options[plan]
        assert record.source in assessment.basis and record.source in e.causes
        if mode in {"overlooked", "unavailable"}:
            assert assessment.excluded == mode and plan not in e.changes
        else:
            assert plan in e.changes and not assessment.excluded
            if mode == "refused":
                assert e.comparison.outcome == "preferred routine" and e.choice != plan
    assert (e.choice == plan) == (mode == "applied")
    assert (n in w.tasks and w.tasks[n].verb == "apply") == (mode == "applied")
    assert not p.preferred_trade and not w.civic.applications
    assert not any(plan in line for line in decisions.personal(w, "Mira"))
    w.check()


@pytest.mark.parametrize(("person", "craft"), [("Nell", "weave"), ("Alys", "bake")])
def test_a_person_can_identify_a_new_trade_without_an_assigned_interest(
    tmp_path: Path, person: str, craft: str
) -> None:
    w = opening()
    role = trade_post(w, craft)
    p = w.people[person]
    p.skills[craft] = 2
    assert craft not in p.goal and not p.preferred_trade and not p.development.aims
    db = Ledger(tmp_path)
    db.start("jobs", w)
    # They can read the post on waking and file after eating, before the next day.
    _, filed = db.run("jobs", Command(kind="advance", until=21 * H + 20 * 60))
    actor = filed.people[person]
    known = actor.development.discoveries[staffing.vacancy(w, role).key()]
    assert actor.focus and actor.focus.chosen == "apply for assistant"
    decision = filed.current_event(actor.focus.source)
    assert decision and known.source in decision.causes and len(decision.changes) >= 2
    papers = filed.civic.applications[person]
    application = filed.current_event(papers.event)
    assert application and application.resolution and application.resolution.decision == decision.number
    assert application.at == filed.at and known.at < decision.at < application.at
    assert p.work == actor.work and not actor.preferred_trade
    _, shift = db.run("jobs", Command(kind="advance", until=DAY + 6 * H))
    appointed = shift.people[person]
    appointment = shift.current_event(appointed.preference_source)
    assert (
        appointment
        and appointment.kind == "appointment"
        and appointment.actor == papers.recipient != person
    )
    assert papers.event in appointment.causes and appointment.resolution
    review = filed.current_event(appointment.resolution.decision)
    assert review and review.choice == "appoint" and "reject" in review.changes
    job = shift.tasks[person]
    assert job.batch and job.batch.skill == craft and job.batch.employer == papers.recipient
    assert job.batch.wage == role.wage and appointed.work == p.work
    rev, end = db.run("jobs", Command(kind="advance", until=job.due))
    now = end.people[person]
    assert now.work == craft and now.practice[craft].latest > appointment.number
    assert any(
        e.kind == "wage" and e.actor == person and e.changes["coins"] == role.wage for e in end.events
    )
    assert db.replay("jobs") == rev
