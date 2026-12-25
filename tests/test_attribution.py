"""Published work follows who actually acted and who took part on this occasion."""

from pathlib import Path

import pytest
from community_audit import panel

from living_world.application.journal import Ledger
from living_world.domain.state import DAY, Command, H, World
from living_world.research.evidence import Trace, facts
from living_world.settings.coast import opening
from living_world.simulation import activities, attendance, clock, instruction


def openings() -> World:
    w = opening()
    # First monthly review falls tomorrow. A different household has a
    # resident with experience suited to a currently advertised vacancy.
    student = w.people["Kit"]
    student.born -= (student.born - 1) % 30
    p = w.people["Ari"]
    p.goal = "guard duty"
    p.traits["risk"] = 92
    p.skills["guard"] = 3
    return w


def decision(db: Ledger, actor: str, mode: str) -> dict[str, object]:
    [row] = [r for r in panel(db, "town", 1000, mode) if r["actor"] == actor]
    return row


def receipts(row: dict[str, object], key: str) -> list[dict[str, object]]:
    values = row[key]
    assert isinstance(values, list)
    return [dict(r) for r in values]


@pytest.mark.parametrize("reputation", [0, -75])
def test_filing_the_application_does_not_perform_the_signers_work(
    tmp_path: Path, reputation: int
) -> None:
    w = openings()
    w.people["Hugh"].reputation["Ari"] = reputation
    db = Ledger(tmp_path)
    db.start("town", w)
    # Waking at the desk can reveal the vacancy before tomorrow's review.
    _, applying = db.run("town", Command(kind="advance", until=21 * H + 15 * 60))
    form = applying.tasks["Ari"]
    assert form.verb == "apply" and form.started == applying.at and form.due == applying.at + 300
    choice = applying.current_event(form.decision)
    assert choice and choice.choice == "apply for watch"
    [notice] = [e for e in applying.events if e.actor == "Ari" and e.kind == "notice read"]
    assert notice.number in choice.causes and notice.at < choice.at
    assert "Ari" not in applying.civic.applications
    _, filed_at = db.run("town", Command(kind="advance", until=form.due))
    reply = filed_at.tasks["Hugh"]
    paper = filed_at.civic.applications["Ari"]
    assert paper.received == paper.event and reply.agreement == paper.event
    assert reply.started == form.due and reply.due == form.due + 120
    _, before = db.run("town", Command(kind="advance", until=reply.due - 1))
    applicant = decision(db, "Ari", "decision")
    [filed] = receipts(applicant, "activities")
    assert filed["operation"] == "apply" and filed["elapsed"] == 300
    assert not filed["attended"] and not applicant["participated"]
    office = decision(db, "Hugh", "recruitment decision")
    assert office["performance"] == "pending" and not office["activities"]
    assert not applicant["pending"] and not applicant["other_activities"]
    _, after = db.run("town", Command(kind="advance", until=reply.due))
    applicant = decision(db, "Ari", "decision")
    office = decision(db, "Hugh", "recruitment decision")
    [signed] = receipts(office, "activities")
    assert signed["operation"] == ("appoint" if not reputation else "reject")
    assert signed["elapsed"] == 120 and signed["completed"]
    assert signed["participants"] == ["Hugh"] and not signed["attended"]
    assert applicant["activities"] == [filed] and applicant["other_activities"] == [signed]
    assert not applicant["participated"] and not office["participated"]
    assert (
        "Ari"
        in next(r.members for r in after.civic.posts if r.town == "Alderwick" and r.name == "watch")
    ) == (not reputation)
    assert after.economy.days_worked == before.economy.days_worked
    assert after.economy.wages == before.economy.wages
    assert not any(
        e.actor == "Ari" and e.skill == "guard" and e.kind == "work"
        for e in db.history("town", limit=after.serial)
    )
    rev, tomorrow = db.run("town", Command(kind="advance", until=DAY + 420))
    assert decision(db, "Hugh", "recruitment decision")["activities"] == [signed]
    assert "Ari" not in tomorrow.civic.applications
    assert tomorrow.economy.days_worked.get("Ari") == after.economy.days_worked.get("Ari")
    assert tomorrow.economy.wages.get("Ari") == after.economy.wages.get("Ari")
    assert Ledger(tmp_path).replay("town") == rev


def test_pending_practice_is_neither_instruction_nor_learning(tmp_path: Path) -> None:
    db = Ledger(tmp_path)
    db.start("town", openings())
    _, before = db.run("town", Command(kind="advance", until=DAY + H - 1))
    assert not before.people["Kit"].mentorship and not before.society.mentorships
    for actor in ["Iona", "Kit"]:
        pending = decision(db, actor, "study decision")
        assert pending["performance"] == "pending" and pending["pending"] and not pending["learned"]
    rev, after = db.run("town", Command(kind="advance", until=DAY + H))
    pupil = decision(db, "Kit", "study decision")
    teacher = decision(db, "Iona", "study decision")
    [request] = receipts(pupil, "declarations")
    [practice] = receipts(teacher, "activities")
    assert request["operation"] == "study" and request["elapsed"] == 0
    assert practice["trigger"] == request["attempt"]
    assert practice["roles"] == {"Kit": "worker"} and practice["attended"] == {"Kit": H}
    assert (
        pupil["participated"] == [practice]
        and not pupil["activities"]
        and not pupil["other_activities"]
    )
    assert pupil["learned"] == [
        next(e.number for e in after.events if e.kind == "learned" and e.actor == "Kit")
    ]
    assert not teacher["learned"] and not teacher["participated"]
    assert db.replay("town") == rev


@pytest.mark.parametrize("interrupt", [False, True])
def test_a_later_lesson_is_not_another_hour_for_the_same_request(interrupt: bool) -> None:
    w = openings()
    clock.advance(w, DAY + H)
    link = w.people["Kit"].mentorship
    assert link and link.teacher == "Iona" and link.skill == "repair"
    # A supervision appointment can end before the pupil wakes. The
    # teacher may then eat, rest or meet a dependent before work.
    pair = {"Iona", "Kit"}
    while busy := pair.intersection(w.tasks):
        due = max(w.tasks[k].due for k in busy)
        assert w.at < due < DAY + 6 * H
        clock.advance(w, due)
    # The next appointment still leaves too little time for an hour.
    available = attendance.free_until(w, "Iona", w.at + H)
    assert w.at < available < w.at + H
    instruction.consider(w, "Kit", submit=clock.begin)
    assert w.events[-1].kind == "instruction unavailable" and not pair.intersection(w.tasks)
    # Neither the request nor the first lesson reserved the morning.
    clock.advance(w, DAY + 6 * H)
    assert all(w.tasks[n].verb == "work" for n in pair)
    clock.advance(w, max(w.tasks[n].due for n in pair))
    assert attendance.free_until(w, "Iona", w.at + H) == w.at + H
    instruction.consider(w, "Kit", submit=clock.begin)
    assert w.tasks["Iona"].verb == "teach"
    end = w.tasks["Iona"].due
    if interrupt:
        clock.advance(w, end - 1)
        activities.stop(w, "Kit")
    else:
        clock.advance(w, end)
    trace = Trace()
    for e in w.events:
        trace.record(e, "study decision")
    first, unavailable, second = [
        facts(c, trace.effects[c.number]) for c in trace.choices.values() if c.actor == "Kit"
    ]
    assert unavailable["performance"] == "unavailable"
    assert not unavailable["participated"] and not unavailable["learned"]
    [earlier] = receipts(first, "participated")
    [later] = receipts(second, "participated")
    assert earlier["trigger"] != later["trigger"]
    assert earlier["completed"] and earlier["elapsed"] == H and first["performance"] == "participated"
    assert later["interrupted"] == interrupt and later["elapsed"] == H - int(interrupt)
    assert second["performance"] == ("interrupted" if interrupt else "participated")
    assert not second["learned"]
    w.check()


def test_entering_a_resident_can_cancel_the_initial_practice_without_any_continuing_link(
    tmp_path: Path,
) -> None:
    db = Ledger(tmp_path)
    db.start("town", openings())
    db.run("town", Command(kind="advance", until=DAY + H - 1))
    for person in ("Kit", "Iona"):
        db.enter("town", person, actor=person)
        rev, after = db.run(person, Command(kind="action", text="cancel"))
        assert after.at == DAY + H - 1 and not after.society.mentorships
        assert (
            not after.people["Kit"].mentorship
            and "Iona" not in after.tasks
            and "Kit" not in after.tasks
        )
        assert not [e for e in db.history(person, viewer=person) if e.kind in ("mentorship", "lesson")]
        assert db.replay(person) == rev
