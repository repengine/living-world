"""The same voluntary lesson from both sides of the exchange."""

from pathlib import Path

import pytest

from living_world.application.journal import Ledger
from living_world.domain import Invalid
from living_world.domain.state import Command, H, Task
from living_world.settings.coast import opening
from living_world.simulation import activities, clock, decisions, play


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
        assert not pupil.apprentice and pupil.work == w.people[learner].work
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
    teacher.site = "Yard"
    play.step(w, Command(kind="action", text="study repair Iona"), decisions.disabled)
    assert w.events[-1].kind == "blocked" and w.counters["instruction request"] == 1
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
