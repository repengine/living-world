"""A completed check survives a change of subject and normal notebook turnover."""

import pytest
from operations import complete_activity
from test_notebook_review import uncertain

from living_world.domain import Invalid
from living_world.domain.experience import NOTE_LIMIT
from living_world.domain.recollection import reconstruct
from living_world.domain.state import Command, World
from living_world.simulation import clock, decisions, play


@pytest.mark.parametrize("candid", [True, False])
def test_check_another_encounter_with_the_same_person_without_undoing_the_first(candid: bool) -> None:
    w = uncertain(candid=candid)
    n, k = "Ruan", "Alys"
    clock.advance(w, w.tasks[n].due)
    if candid:
        clock.advance(w, w.tasks[n].due)
    checked = w.people[n].recollections[k]
    review = w.current_event(checked.checked)
    assert review and review.for_viewer(k) is None and review.for_viewer("Bess") is None
    first = checked.episode
    assert checked.checked and bool(checked.corrected) == candid
    assert checked.association and checked.date() == "year 1, day 2"
    assert reconstruct(w.people[n], w.at, checked.association).date() != "year 1, day 1"
    play.step(w, Command(kind="action", text="give 1 coins Ruan"), decisions.disabled)
    play.step(w, Command(kind="say", target=n, text="Do you remember the coins?"), decisions.disabled)
    assert "coins" in w.trail[-1]
    p = w.people[n]
    assert p.recollections[k].episode.event != first.event and not p.recollections[k].checked
    assert p.earlier_checks[first.event] == checked and not w.people[k].earlier_checks
    w.check()
    saved = World.model_validate_json(w.model_dump_json())
    saved.check()
    assert reconstruct(saved.people[n], saved.at, first).date() == "year 1, day 1"
    play.step(saved, Command(kind="say", target=n, text="Do you remember food?"), decisions.disabled)
    assert "food" in saved.trail[-1] and "day 1." in saved.trail[-1]
    assert saved.people[n].recollections[k] == checked and not saved.people[n].earlier_checks
    assert saved.counters["checked note"] == 1 and n not in saved.tasks
    saved.check()
    p.earlier_checks[checked.association.event] = checked
    with pytest.raises(Invalid, match="distinct checked"):
        w.check()


def test_expiration_after_a_check_is_different_from_a_missing_source() -> None:
    w = uncertain(candid=False)
    n, k = "Ruan", "Alys"
    clock.advance(w, w.tasks[n].due)
    p = w.people[n]
    story = p.recollections[k]
    assert story.entry in p.record and story.checked
    lost = World.model_validate_json(w.model_dump_json())
    del lost.people[n].record[story.entry]
    with pytest.raises(Invalid, match="completed check"):
        lost.check()
    for index in range(NOTE_LIMIT):
        complete_activity(w, n, "record", f"Something else I saw. Entry {index + 1}.")
    assert len(p.record) == NOTE_LIMIT and min(p.record) > story.entry
    assert reconstruct(p, w.at, story.episode).date() == "year 1, day 1"
    w.check()
    World.model_validate_json(w.model_dump_json()).check()


def test_a_changed_entry_in_a_restored_world_is_not_a_verification() -> None:
    w = uncertain()
    saved = World.model_validate_json(w.model_dump_json())
    t = saved.tasks["Ruan"]
    p = saved.people[t.actor]
    copy = p.record[t.citation].copy_of
    assert copy
    copy.at += 1
    clock.advance(saved, t.due)
    assert not p.recollections["Alys"].checked
    assert not saved.counters.get("checked note") and saved.events[-1].kind == "blocked"
