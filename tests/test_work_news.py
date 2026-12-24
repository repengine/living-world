"""Isolate the contact used to answer a question, including several exchanges on return."""

import pytest
from operations import complete_activity

from living_world.domain import DAY
from living_world.domain.recollection import last_visit
from living_world.domain.state import Command, World
from living_world.settings.coast import opening
from living_world.simulation import decisions, play


@pytest.mark.parametrize("new", [True, False])
def test_the_last_visit_sets_the_start_of_the_news_and_routine_work_is_familiar(new: bool) -> None:
    # Dates are separated to isolate memory. This supplies no evidence of agency over the gap.
    w = opening()
    n, k = "Alys", "Ruan"
    play.enter(w, n, "")
    play.step(w, Command(kind="action", text="give 1 food Ruan"), decisions.disabled)
    if not new:
        complete_activity(w, k, "work", "gather")
    w.at = DAY
    play.step(w, Command(kind="action", text="give 1 food Ruan"), decisions.disabled)
    p = w.people[k]
    visit = last_visit(p.episodes[n])
    assert visit and visit.at // DAY == 1
    complete_activity(w, k, "work", "fish")
    if new:
        w.at = 2 * DAY
        complete_activity(w, k, "work", "gather")
    assert p.practice["fish"].first > visit.event
    assert (p.practice["gather"].first > visit.event) == new
    w.at = 3 * DAY
    for _ in range(4):
        play.step(w, Command(kind="say", target=k, text="Hello."), decisions.disabled)
    assert last_visit(p.episodes[n], before=w.at) == visit and len(p.episodes[n]) <= 6
    w = World.model_validate_json(w.model_dump_json())
    play.step(w, Command(kind="say", target=k, text="How is work?"), decisions.disabled)
    reply = w.trail[-1]
    assert "fisher" in reply and "fish work" not in reply and ("gather work" in reply) == new
    shared = w.people[n].examples[k]["gather" if new else "fish"]
    assert shared.text == reply and shared.occurrence == "reply"
    assert "gather" not in w.people[n].practice and not w.people["Nell"].examples
    w.check()
