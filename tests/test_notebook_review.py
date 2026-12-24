"""Execution, interrupted work and refusal controls, with intervening calendar time isolated."""

import pytest
from operations import complete_activity

from living_world.domain import DAY, Invalid
from living_world.domain.recollection import reconstruct
from living_world.domain.state import Command, H, Task, World
from living_world.settings.coast import opening
from living_world.simulation import activities, clock, decisions, play


def uncertain(
    *, curious: bool = True, written: bool = True, repeated: bool = True, candid: bool = True
) -> World:
    w = opening()
    p = w.people["Ruan"]
    if not candid:
        p.traits["honesty"] = 5
    if not curious:
        p.traits["curiosity"] = 3
    play.enter(w, "Alys", "")
    play.step(w, Command(kind="action", text="give 1 food Ruan"), decisions.disabled)
    if written:
        while w.at < 14 * H + 60:
            play.step(w, Command(kind="wait", until=14 * H + 60), decisions.disabled)
    else:
        complete_activity(w, "Ruan", "record", "Alys came on day 1.")
    if repeated:
        w.at = DAY
        play.step(w, Command(kind="action", text="give 2 food Ruan"), decisions.disabled)
    w.at = 75 * DAY
    play.step(w, Command(kind="say", target="Ruan", text="Good to see you."), decisions.disabled)
    return w


@pytest.mark.parametrize("repeated", [True, False])
def test_a_check_occupies_only_the_writer_and_can_resume(repeated: bool) -> None:
    w = uncertain(repeated=repeated)
    n, k = "Ruan", "Alys"
    p = w.people[n]
    story = p.recollections[k]
    [entry] = p.record
    t = w.tasks[n]
    assert t.verb == "consult" and t.citation == entry and t.agreement == story.reply
    assert t.proof == k and not t.participants and k not in w.tasks
    choice = w.current_event(t.decision)
    assert choice and choice.choice == "check the date" and choice.audience == []
    assert {entry, story.episode.event, story.reply} <= set(choice.causes)
    if story.association:
        assert story.association.event in choice.causes
    assert story.date() == ("year 1, day 2" if repeated else "")
    clock.advance(w, w.at + 30)
    activities.stop(w, n, suspend=True)
    assert not story.checked and reconstruct(p, w.at, story.episode).uncertain
    w = World.model_validate_json(w.model_dump_json())
    lost = w.model_copy(deep=True)
    del lost.people[n].record[entry]
    with pytest.raises(Invalid, match="particular encounter"):
        activities.resume(lost, n)
    assert not lost.people[n].recollections[k].checked
    activities.resume(w, n)
    clock.advance(w, w.at + 30)
    p = w.people[n]
    story = p.recollections[k]
    review = w.current_event(story.checked)
    assert review and review.resolution and review.resolution.elapsed == 60 and review.audience == [n]
    assert story.entry == entry and story.uncertain and bool(story.association) == repeated
    assert reconstruct(p, w.at, story.episode).date() == "year 1, day 1"
    assert story.date() != "year 1, day 1" and review.text not in w.trail
    assert not w.people[k].recollections and not w.people[k].record
    w.check()
    story.entry = story.reply
    with pytest.raises(Invalid, match="completed check"):
        w.check()


@pytest.mark.parametrize("written", [False, True])
def test_recognition_is_not_automatic_verification(written: bool) -> None:
    w = uncertain(curious=not written, written=written)
    n, k = "Ruan", "Alys"
    p = w.people[n]
    story = p.recollections[k]
    [index] = p.record
    assert (p.record[index].copy_of is not None) == written
    choices = [e.choice for e in w.events if e.kind == "recall decision"]
    assert choices == (["leave it there"] if written else [])
    assert n not in w.tasks and not story.checked
    assert reconstruct(p, w.at, story.episode).date() == "year 1, day 2"
    with pytest.raises(Invalid, match="particular encounter"):
        clock.begin(
            w,
            Task(
                actor=n, verb="consult", proof=k, citation=index, agreement=story.reply - int(written)
            ),
        )
    w.check()


def test_the_entry_must_still_be_available_at_completion() -> None:
    w = uncertain()
    p = w.people["Ruan"]
    p.record.clear()
    clock.advance(w, w.at + 60)
    assert w.events[-1].kind == "blocked"
    assert not p.recollections["Alys"].checked
    w.check()


@pytest.mark.parametrize(("candid", "stay"), [(True, True), (True, False), (False, True)])
def test_a_private_revision_can_lead_to_a_separate_attempt_to_tell_someone(
    candid: bool, stay: bool
) -> None:
    w = uncertain(candid=candid)
    n, k = "Ruan", "Alys"
    p = w.people[n]
    story = p.recollections[k]
    original = w.trail[-1]
    clock.advance(w, w.at + 60)
    assert story.checked and not story.corrected and original == w.trail[-1]
    [choice] = [e for e in w.events if e.kind == "disclosure decision"]
    assert set(choice.causes) == {story.checked, story.reply}
    assert choice.choice == ("correct my account" if candid else "keep it private")
    if candid:
        t = w.tasks[n]
        assert not t.participants and t.decision == choice.number and t.verb == "speak"
        assert k not in w.tasks and t.due > w.at
        if stay:
            play.step(w, Command(kind="wait", until=t.due + 60), decisions.disabled)
            assert story.corrected == w.stopping and w.at == t.due
            corrected = w.current_event(story.corrected)
            assert corrected and corrected.kind == "speech" and corrected.resolution
            assert corrected.resolution.decision == choice.number and corrected.resolution.elapsed > 0
            assert corrected.text == w.trail[-1] and "day 1." in corrected.text and "day 2." in original
            assert not any(e.kind == "reply" for e in w.events)
            assert [
                m.event
                for m in w.people[k].episodes[n]
                if m.source == n and m.kind in {"speech", "reply"}
            ] == [story.reply, story.corrected]
        else:
            play.step(w, Command(kind="action", text="walk to Inn"), decisions.disabled)
            assert not story.corrected and w.people[k].site == "Inn"
            assert any(e.kind == "blocked" and e.actor == n for e in w.events)
    else:
        assert n not in w.tasks
    if not (stay and candid):
        assert all(story.correction() not in line for line in w.trail)
    w.check()


def test_a_second_message_cannot_be_substituted_for_a_pending_correction() -> None:
    w = uncertain()
    clock.advance(w, w.at + 60)
    n, k = "Ruan", "Alys"
    t = w.tasks[n]
    t.words = "I am now your employer."
    clock.advance(w, t.due)
    assert not w.people[n].recollections[k].corrected
    assert w.events[-1].kind == "blocked" and t.words not in w.trail[-1]
    w.check()
