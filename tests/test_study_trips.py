"""A trip to practise together lasts through the other person’s response and contribution."""

from pathlib import Path

import pytest
from operations import through
from test_encounters import meeting
from test_reconsideration import opening_for

from living_world.application.journal import Ledger
from living_world.domain import DAY, Invalid
from living_world.domain.perception import Boundary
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


@pytest.mark.parametrize(
    ("skill", "teacher", "n", "site"),
    [("fish", "Ewan", "Sol", "Harbor"), ("repair", "Iona", "Sela", "Yard")],
)
def test_a_distant_demonstration_can_suggest_where_to_ask_even_if_the_worker_moves(
    skill: str, teacher: str, n: str, site: str
) -> None:
    for visible in (False, True):
        w = opening_for(skill, teacher)
        town = w.towns[0]
        w.services[town]["work:" + skill] = site
        if skill in w.economy.land[town].resources:
            w.economy.land[town].resources[skill].location = site
        w.ways[town]["Square"].lines[site] = Boundary(metres=w.reach.recognition + int(not visible))
        w.people[teacher].site = site
        p = w.people[n]
        assert skill not in p.skills and teacher not in p.examples and teacher not in p.contacts
        clock.advance(w, DAY + 10 * H + 16 * 60)
        prior, job = [
            e for e in w.events if e.actor == teacher and e.kind == "work" and e.skill == skill
        ]
        [lead] = p.development.openings_to_learn(skill, 0, w.at)
        assert (
            prior.number < lead.source < job.number and prior.site == site and not prior.for_viewer(n)
        )
        assert job.site == site and job.at == w.at and p.site == "Square"
        assert p.focus
        seen = job.for_viewer(n)
        if not visible:
            assert not seen and teacher not in p.examples
            chart = p.directions[town]
            if skill == "repair":
                # An earlier sighting of the same person did not show this skill.
                assert chart.destinations["person:" + teacher] == "Square"
                old = w.current_event(chart.sources["person:" + teacher])
                assert old and old.number < job.number and (glimpse := old.for_viewer(n))
                assert glimpse.kind == "sighting" and not glimpse.skill and glimpse.actor == teacher
            else:
                assert "person:" + teacher not in chart.destinations
            clock.advance(w, 2 * DAY)
            assert skill not in p.skills and not any(
                e.actor == n and e.kind in {"instruction request", "application"} for e in w.events
            )
            w.check()
            continue
        assert seen and seen.actor == teacher and seen.site == site and seen.kind == "sighting"
        assert not seen.changes and not seen.met and teacher not in p.contacts
        choice = w.current_event(p.focus.source)
        assert choice and choice.comparison and {lead.source, job.number} <= set(choice.causes)
        option = choice.comparison.options[choice.choice]
        assert option.action == "study" and option.contact == teacher and site in option.reason
        assert w.tasks[n].item == site and w.tasks[teacher].item == "Square"
        assert not w.tasks[n].participants and teacher not in p.contacts
        forged = w.model_copy(deep=True)
        forged.people[n].directions[town].destinations["person:" + teacher] = "Mill"
        with pytest.raises(Invalid, match="sighting"):
            forged.check()
        clock.advance(w, w.tasks[n].due)
        assert (
            p.site == site and skill not in p.skills and not w.economy.experience.get(n, {}).get(skill)
        )
        missed = w.current_event(p.focus.source)
        assert missed == choice and p.focus.status == "blocked"
        assert (
            p.focus.awaiting == {choice.choice: teacher}
            and "person:" + teacher not in p.directions[town].destinations
        )
        assert not any(e.actor == n and e.kind == "instruction request" for e in w.events)
        w.check()
        clock.advance(w, 2 * DAY)
        [again] = [
            e for e in w.events if e.actor == n and e.kind == "opportunity" and teacher in e.text
        ]
        [ask] = [
            e
            for e in w.events
            if e.actor == n and again.number in e.causes and e.choice == choice.choice
        ]
        [lesson] = [
            e for e in w.events if e.actor == teacher and e.counterparty == n and e.kind == "lesson"
        ]
        [application] = [e for e in w.events if e.actor == n and e.kind == "application"]
        assert ask.site == lesson.site == application.site == "Square" and ask.at > w.at - DAY
        assert ask.at == again.at == lesson.at - H and lesson.at + 300 == application.at
        assert lesson.resolution and lesson.resolution.attended == {n: H} and p.skills[skill] == 1
        assert not choice.for_viewer(teacher) and not ask.for_viewer(teacher)
        w.check()


@pytest.mark.parametrize("minutes", [22, 23])
def test_a_free_teacher_cannot_be_reserved_by_walking_towards_them(minutes: int) -> None:
    n, k = "Sela", "Iona"
    w = opening_for("repair", k)
    town = w.towns[0]
    role = w.civic.posts[-1]
    role.capacity = 8
    role.public = True
    for name in ("Sol", "Nell", "Ren"):
        w.people[name].skills["repair"] = 1
    w.services[town].update({"work:repair": "Yard", "market": "Yard"})
    teacher = w.people[k]
    teacher.site = w.economy.homes[teacher.home].site = "Yard"
    w.ways[town]["Yard"].minutes = minutes
    p = w.people[n]
    assert k not in p.examples and k not in p.contacts and not p.development.aims
    clock.advance(w, DAY + 10 * H + (15 + minutes) * 60)
    assert p.focus and p.site == "Square" and w.tasks[n].item == "Yard"
    chosen = w.current_event(p.focus.source)
    assert chosen and chosen.choice == f"ask {k} to teach me repair" and chosen.comparison
    assert p.examples[k]["repair"].event in chosen.causes
    assert chosen.comparison.options[chosen.choice].contact == k
    student = w.tasks[k].target
    assert w.tasks[k].verb == "teach" and student != n
    ready = w.tasks[k].due
    assert ready == DAY + 11 * H
    trip = w.journeys[n]
    arrives = w.tasks[n].due
    assert arrives - w.at == minutes * 60
    clock.advance(w, arrives)
    assert p.site == "Yard" and "repair" not in p.skills and n not in role.members
    if arrives < ready:
        assert ready - arrives == 60 and trip.result and trip.result.status == "blocked"
        assert w.tasks[k].target == student and p.focus.awaiting == {chosen.choice: k}
        assert n not in w.tasks
        clock.advance(w, ready)
        assert not p.focus.awaiting and p.focus.source != chosen.number
    else:
        assert arrives - ready == 60 and not trip.result and p.focus.source == chosen.number
        assert w.tasks[n].journey == trip.source
    begin = w.at
    assert w.tasks[k].target == n and w.tasks[n].target == k and w.tasks[n].due == begin + H
    clock.advance(w, begin + H)
    assert p.skills["repair"] == 1 and n not in role.members
    if arrives > ready:
        assert (
            trip.result
            and trip.result.status == "completed"
            and trip.result.elapsed == minutes * 60 + H
        )
    assert w.tasks[n].item == "Square" and w.tasks[n].walking
    clock.advance(w, w.tasks[n].due + 300)
    assert n in w.civic.applications and n not in role.members
    w.check()
