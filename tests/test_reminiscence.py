"""Short controls for which personally remembered encounters can interfere with each other."""

import pytest

from living_world.domain import DAY, Invalid
from living_world.domain.recollection import dated, shared_memory
from living_world.domain.state import Command, World
from living_world.settings.coast import opening
from living_world.simulation import decisions, play


def encounters(item: str = "food", site: str = "Square") -> World:
    """Isolate the date cue. This fixture skips intervening life and proves no behavior during it."""
    w = opening()
    play.enter(w, "Alys", "")
    play.step(w, Command(kind="action", text="give 1 food Ruan"), decisions.disabled)
    w.at = DAY
    w.people["Alys"].site = w.people["Ruan"].site = site
    play.step(w, Command(kind="action", text=f"give 2 {item} Ruan"), decisions.disabled)
    return w


@pytest.mark.parametrize(
    ("day", "item", "site", "line"),
    [
        (11, "food", "Square", "That was year 1, day 1."),
        (80, "food", "Square", "I think it was year 1, day 2."),
        (80, "coins", "Square", "I can't place the day."),
        (80, "food", "Inn", "I can't place the day."),
    ],
)
def test_a_returning_friend_can_cue_a_mistaken_date(day: int, item: str, site: str, line: str) -> None:
    w = encounters(item, site)
    w.at = day * DAY
    p = w.people["Ruan"]
    first, later = p.episodes["Alys"]
    original = first.model_copy(deep=True)
    assert later.event != first.event
    assert shared_memory(w.people["Nell"], w.at, "Alys", "") is None
    play.step(w, Command(kind="say", target="Ruan", text="Hello."), decisions.disabled)
    account = p.recollections["Alys"]
    assert account.episode == first == original and first.at == 60
    assert account.association == (later if "think" in line else None)
    assert f"You gave me 1 food at Square. {line}" in w.trail[-1]
    reply = w.current_event(account.reply)
    assert reply and reply.kind == "reply" and reply.text == w.trail[-1]
    assert not {first.event, later.event}.intersection(reply.causes)
    if account.uncertain:
        assert "day 1" not in dated(p, w.at, first)
        assert all(
            "day 1" not in s for s in decisions.conversation(w, "Ruan", "Alys", "Do you remember?")
        )
    assert not w.people["Alys"].recollections
    w.check()


def test_retelling_cannot_rewrite_what_someone_saw_or_borrow_a_different_encounter() -> None:
    w = encounters("coins")
    w.at = 89 * DAY
    p = w.people["Ruan"]
    _, other = p.episodes["Alys"]
    altered = other.model_copy(deep=True)
    assert altered.exchange
    altered.exchange.amount = 1000
    with pytest.raises(Invalid, match="replace"):
        altered.check(w, p.name)
    play.step(w, Command(kind="say", target="Ruan", text="Good afternoon."), decisions.disabled)
    account = p.recollections["Alys"]
    account.association = other
    with pytest.raises(Invalid, match="similar encounter"):
        w.check()
    account.association = None
    account.reply = next(e.number for e in w.events if e.kind == "speech")
    with pytest.raises(Invalid, match="spoken recollection"):
        w.check()


def test_a_person_can_decline_when_a_recollection_is_available() -> None:
    w = encounters()
    w.at = 81 * DAY
    w.local = True
    w.model = decisions.MODEL
    choices: list[str] = []

    def decline(q: decisions.Question) -> decisions.Reply:
        assert q.role == "recall" and "day 2" in q.options[0]
        assert not any("day 1" in fact for fact in q.facts)
        choices.extend(q.options)
        return decisions.Reply(choice=len(q.options))

    play.step(w, Command(kind="say", target="Ruan", text="Welcome."), decline)
    assert choices and choices[-1] in w.trail[-1]
    assert not w.people["Ruan"].recollections
    w.check()
