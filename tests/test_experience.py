"""Practice follows work across a change of setting, not a label in a schedule."""

import pytest
from operations import complete_activity

from living_world.domain import Invalid
from living_world.domain.knowledge import observe
from living_world.domain.state import World
from living_world.settings.coast import opening
from living_world.simulation import play


def shifts() -> World:
    w = opening()
    n = "Alys"
    play.enter(w, n, "")
    p = w.people[n]
    for _ in range(2):
        complete_activity(w, n, "work", "gather")
    w.economy.land[p.town].resources["wild"].location = "Wood"
    with pytest.raises(Invalid):
        complete_activity(w, n, "work", "gather")
    complete_activity(w, n, "move", "Wood")
    complete_activity(w, n, "work", "gather")
    p.work = "weaver"
    complete_activity(w, n, "work", "gather")
    return w


def test_a_move_and_a_different_livelihood_leave_distinct_examples() -> None:
    w = shifts()
    n = "Alys"
    actual = [e for e in w.events if e.actor == n and e.skill == "gather" and e.kind == "work"]
    assert len(actual) == 4
    for _ in range(3):
        observe(w, actual[-1], "gather")
    w.check()
    loaded = World.model_validate_json(w.model_dump_json())
    loaded.check()
    work = loaded.people[n].practice["gather"]
    assert (work.first, work.latest, work.count, work.hours) == (
        actual[0].number,
        actual[-1].number,
        4,
        8,
    )
    first, second, third = work.settings
    assert first.count == 2 and first.hours == 4 and first.start.site == "Square"
    assert first.last.event == actual[1].number
    assert first.trade == second.trade == "fish seller" and third.trade == "weaver"
    assert second.start.site == third.start.site == "Wood"
    assert second.start.event == actual[2].number and third.start.event == actual[3].number
    assert all(m.last.skill == "gather" for m in work.settings)
    with pytest.raises(Invalid, match="counted again"):
        work.add(first.start, first.trade, 2)
    loaded.people["Ruan"].practice["gather"] = work
    with pytest.raises(Invalid, match="named person"):
        loaded.check()
