"""The same voluntary lesson from both sides of the exchange."""

from pathlib import Path

import pytest
from community_panel import Trial
from community_trials import metrics

from living_world.application.journal import Ledger
from living_world.domain import Invalid
from living_world.domain.state import DAY, Command, H, Task
from living_world.settings.coast import opening
from living_world.simulation import activities, clock, decisions, instruction, play


@pytest.mark.parametrize(
    ("teacher", "learner", "skill"),
    [("Iona", "Kit", "repair"), ("Jon", "Alys", "till"), ("Bess", "Bran", "build")],
)
def test_both_roles_and_a_standing_request_use_the_same_practice(
    tmp_path: Path, teacher: str, learner: str, skill: str
) -> None:
    w = opening()
    db = Ledger(tmp_path)
    db.start("origin", w)
    attempts = []
    for branch, actor, action in (
        ("teacher", teacher, f"teach {skill} {learner}"),
        ("pupil", learner, f"study {skill} {teacher}"),
        ("ordered", learner, f"study {skill} {teacher}"),
    ):
        db.enter("origin", branch, actor=actor)
        now = branch != "ordered"
        if now:
            cmd = Command(kind="action", text=action)
        else:
            db.run(branch, Command(kind="order", text="in 1m, " + action))
            _, prior = db.run(branch, Command(kind="wait", until=H + 59))
            assert prior.tasks[learner].verb == "attend" and prior.tasks[teacher].verb == "teach"
            assert not prior.economy.experience.get(learner)
            assert prior.people[learner].labor == prior.people[teacher].labor == 8
            cmd = Command(kind="wait", until=H + 60)
        rev, after = Ledger(tmp_path).run(branch, cmd)
        assert after.at == H + (0 if now else 60)
        result = next(e for e in db.history(branch, viewer=actor) if e.kind == "lesson")
        assert result.resolution and result.resolution.elapsed == H and result.resolution.completed
        assert result.resolution.participants == [teacher, learner]
        assert after.people[teacher].labor == after.people[learner].labor == 7
        pupil = after.people[learner]
        assert not pupil.mentorship and pupil.work == w.people[learner].work
        attempts.append((result.changes, pupil.skills, after.economy.experience[learner]))
        assert db.replay(branch) == rev
    assert attempts[0] == attempts[1] == attempts[2]


def test_taking_control_during_a_lesson_preserves_the_choice_to_finish_or_leave(tmp_path: Path) -> None:
    w = opening()
    clock.begin(w, Task(actor="Jon", verb="teach", item="till", target="Alys"))
    db = Ledger(tmp_path)
    db.start("class", w)
    db.run("class", Command(kind="advance", until=H - 1))
    for arm in ("cancel", "continue"):
        db.enter("class", arm, actor="Alys")
        if arm == "cancel":
            _, before = db.load(arm)
            assert play.suggestions(before) == ["cancel"] and "Cancel to leave" in play.scene(before)
            with pytest.raises(Invalid, match="leave"):
                activities.stop(before, "Alys", suspend=True)
            _, before = db.run(arm, Command(kind="action", text="cancel"))
            assert "Alys" not in before.tasks and "Jon" not in before.tasks
        rev, after = db.run(arm, Command(kind="wait", until=H))
        assert after.people["Jon"].labor == after.people["Alys"].labor == 7
        assert bool(after.economy.experience.get("Alys")) == (arm == "continue")
        assert db.replay(arm) == rev


def test_player_permission_is_specific_and_the_other_party_can_decline() -> None:
    w = opening()
    play.enter(w, "Kit", "")
    with pytest.raises(Invalid, match="willing"):
        clock.begin(w, Task(actor="Iona", verb="teach", item="repair", target="Kit"))
    teacher = w.people["Iona"]
    teacher.hunger = 5
    teacher.traits.update(empathy=1, diligence=1)
    play.step(w, Command(kind="action", text="study repair Iona"), decisions.disabled)
    assert not w.at and not w.tasks and not w.economy.experience
    assert w.events[-1].kind == "declined"
    request = next(e for e in w.events if e.kind == "instruction request")
    with pytest.raises(Invalid, match="willing"):
        clock.begin(
            w, Task(actor="Iona", verb="teach", item="repair", target="Kit", cause=request.number)
        )
    # Outside the district there is no physical attempt. Even the instruction
    # prepared in the teacher's presence must check again at its due time.
    remote = w.model_copy(deep=True)
    play.step(remote, Command(kind="order", text="in 1m, study repair Iona"), decisions.disabled)
    remote.people["Iona"].site = "Yard"
    before = remote.serial
    with pytest.raises(Invalid, match="local access"):
        play.step(remote, Command(kind="action", text="study repair Iona"), decisions.disabled)
    assert remote.serial == before and not remote.at and not remote.tasks
    play.step(remote, Command(kind="wait", until=60), decisions.disabled)
    assert remote.events[-1].kind == "missed order" and "local access" in remote.events[-1].text
    assert remote.counters["instruction request"] == 1 and not remote.economy.experience
    assert not any("Iona" in e.audience for e in remote.events)
    remote.check()

    # Being at the right site still does not guarantee a hearing.
    clock.begin(w, Task(actor="Iona", verb="rest"))
    play.step(w, Command(kind="action", text="study repair Iona"), decisions.disabled)
    assert w.events[-1].kind == "blocked" and w.counters["instruction request"] == 1
    assert w.events[-1].audience == ["Kit"] and w.tasks["Iona"].rest
    assert not w.at and not w.economy.experience
    w.check()


def test_a_local_answer_controls_only_the_teachers_consent() -> None:
    def choose(q: decisions.Question) -> decisions.Reply:
        assert q.actor == "Jon" and "teach Alys till" in q.options
        return decisions.Reply(choice=1, words="Alys learns and I am owed a fee.")

    for scheduled in (True, False):
        w = opening()
        w.local = True
        w.model = decisions.MODEL
        play.enter(w, "Alys", "")
        prior = w.people["Jon"].coins
        if scheduled:
            play.step(w, Command(kind="order", text="in 1m, study till Jon"), choose)
            play.step(w, Command(kind="wait", until=60), choose)
        else:
            play.step(w, Command(kind="action", text="study till Jon"), choose)
        assert w.events[-1].kind == "declined"
        assert w.people["Jon"].coins == prior and not w.economy.experience and not w.tasks
        assert w.at == int(scheduled) * 60


@pytest.mark.parametrize("limited", ["Bran", "Ewan", "", "interrupt"])
def test_a_completed_lesson_is_separate_from_each_choice_to_continue(limited: str) -> None:
    w = opening()
    # A shipyard worker knows someone who fishes. Neither has an appointment.
    pupil = w.people["Bran"]
    teacher = w.people["Ewan"]
    exchange = Task(
        actor=pupil.name,
        target=teacher.name,
        verb="speak",
        words="How do you make a living? What is your job?",
    )
    clock.begin(w, exchange)
    clock.advance(w, exchange.due)
    assert pupil.examples[teacher.name]["fish"].occurrence == "reply"
    finish = w.at + H
    pupil.traits["curiosity"] = 50
    teacher.traits.update(empathy=77, diligence=77)
    if limited in w.people:
        w.people[limited].labor = 1
    instruction.consider(w, pupil.name, submit=clock.begin)
    assert w.tasks[teacher.name].item == "fish" and w.tasks[pupil.name].target == teacher.name
    clock.advance(w, finish - 1)
    assert not pupil.mentorship and not w.society.mentorships
    if limited == "interrupt":
        activities.stop(w, pupil.name)
    clock.advance(w, finish)
    continued = [e for e in w.events if e.kind == "mentoring decision"]
    if limited == "interrupt":
        assert not continued and not pupil.mentorship and not w.counters.get("lesson")
        assert not w.economy.experience.get(pupil.name)
    else:
        lesson = next(e for e in w.events if e.kind == "lesson" and e.actor == teacher.name)
        assert lesson.counterparty == pupil.name and lesson.resolution
        assert lesson.resolution.attended == {pupil.name: H}
        assert w.economy.experience[pupil.name]["fish/instruction from Ewan at level 4"] == 1
        assert pupil.skills["fish"] == 1 and pupil.learned_from["fish"] > lesson.number
        assert all(lesson.number in e.causes and e.number > lesson.number for e in continued)
        assert [e.actor for e in continued] == (["Bran"] if limited == "Bran" else ["Bran", "Ewan"])
        if limited:
            assert not pupil.mentorship and not w.people[limited].labor
            assert continued[-1].actor == limited and continued[-1].choice in {
                "leave it here",
                "keep my time free",
            }
        else:
            link = w.people[pupil.name].mentorship
            assert link and link.teacher == teacher.name and link.practice == lesson.number
            assert link.skill == "fish" and link.source > continued[-1].number
    assert teacher.name not in w.tasks and pupil.name not in w.tasks
    row = Trial.model_validate(metrics(w))
    assert row.mentorships == int(not limited) and row.apprenticeships is None
    old = Trial(seed=42, apprenticeships=3)
    assert old.mentorships is None and old.apprenticeships == 3
    if not limited:
        clock.advance(w, DAY)
        retained = w.people["Bran"].mentorship
        assert retained and retained.teacher == "Ewan"
        assert not any(e.actor == "Bran" and e.kind == "adulthood" for e in w.events)
        corrupt = w.model_copy(deep=True)
        invalid = corrupt.people["Bran"].mentorship
        assert invalid
        invalid.practice = invalid.source
        with pytest.raises(Invalid, match="acquaintance"):
            corrupt.check()
    w.check()
