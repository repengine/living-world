"""Additional listeners do not create fresh entitlement or a later deadline."""

from pathlib import Path

import pytest

from living_world.application.journal import Ledger
from living_world.domain import accounts
from living_world.domain.state import Command, Invalid, Task, World
from living_world.domain.ties import bond
from living_world.settings.coast import opening
from living_world.simulation import activities, appeals, clock, play
from living_world.simulation.decisions import disabled


def wait_for(w: World, when: int) -> None:
    while w.at < when:
        start = w.at
        play.step(w, Command(kind="wait", until=when), disabled)
        assert w.at > start


def first() -> World:
    w = opening()
    play.enter(w, "Ruan", "")
    play.step(w, Command(kind="action", text="request 2 food Mira"), disabled)
    assert w.at == 300 and set(w.appeals["Ruan"].witnesses) == {"Mira", "Ruan"}
    return w


def test_the_player_can_take_the_same_need_to_a_second_listener(tmp_path: Path) -> None:
    w = first()
    n = "Ruan"
    a = w.appeals[n]
    for text in ("request 1 food Alys", "request 2 parts Alys", "request 2 food Mira"):
        with pytest.raises(Invalid):
            play.step(w, Command(kind="action", text=text), disabled)
    db = Ledger(tmp_path)
    db.start("request", w)
    rev, after = db.run("request", Command(kind="action", text="request 2 food Alys"))
    updated = after.appeals[n]
    assert (after.at, updated.source, updated.amount, updated.due) == (600, a.source, a.amount, a.due)
    [further] = [e for e in db.history("request", viewer="Alys") if e.kind == "further request"]
    assert set(further.audience) == {"Alys", n} and a.source in further.causes
    assert not any(e.kind == "further request" for e in db.history("request", viewer="Mira"))
    assert db.replay("request") == rev


@pytest.mark.parametrize("reason", ["partial", "gone", "suspended", "late"])
def test_an_additional_hearing_requires_the_same_terms_and_remaining_opportunity(reason: str) -> None:
    w = first()
    n = "Ruan"
    a = w.appeals[n]
    t = Task(actor=n, verb="request", target="Alys", item="food", units=2)
    if reason == "late":
        a.due = w.at + 359
        with pytest.raises(Invalid, match="time"):
            clock.begin(w, t)
    elif reason == "partial":
        clock.schedule(w, t, 120, "request 2 food Alys")
        clock.begin(w, Task(actor="Mira", verb="answer", target=n, item="food"))
        wait_for(w, w.at + 120)
        assert a.amount == 1 and a.attempts["Mira"]
        assert w.counters["missed order"]
    else:
        clock.begin(w, t)
        assert t.agreement == a.source and not t.participants
        if reason == "suspended":
            activities.stop(w, n, suspend=True)
            w.people["Alys"].site = "Yard"
            with pytest.raises(Invalid):
                activities.resume(w, n)
        else:
            clock.begin(w, Task(actor="Alys", verb="move", item="Yard"))
            wait_for(w, t.due)
            assert any(e.kind == "blocked" and e.actor == n for e in w.events)
    assert "Alys" not in a.witnesses and not w.counters.get("further request")
    w.check()


def test_a_carer_must_still_be_responsible_when_the_next_person_hears() -> None:
    w = opening()
    author, ward, first_helper, next_helper = "Iona", "Effie", "Jon", "Bess"
    bond(w.people[author], next_helper).trust = 95
    bond(w.people[first_helper], ward).resentment = 99
    appeals.open_request(
        w, ward, "food", 1, first_helper, representative=author, contingent=True, submit=clock.begin
    )
    a = w.appeals[ward]
    assert a.refused == [first_helper] and w.tasks[author].target == next_helper
    assert not w.tasks.get(ward) and author in next(e.audience for e in w.events if e.kind == "refusal")
    lost = w.model_copy(deep=True)
    lost.people[ward].guardian = "Ewan"
    for branch in (w, lost):
        clock.advance(branch, 300)
        assert (next_helper in branch.appeals[ward].witnesses) == (branch is w)
        assert branch.appeals[ward].source == a.source
        branch.check()


@pytest.mark.parametrize("outcome", ["refused", "covered", "promised", "left"])
def test_why_a_second_person_would_be_asked_for_the_same_supply(outcome: str) -> None:
    w = opening()
    n, helper, other = "Ewan", "Mira", "Iona"
    play.enter(w, helper, "")
    for k in [helper, other]:
        accounts.transfer(w, "outside", k, "parts", 2)
    if outcome == "covered":
        accounts.transfer(w, "outside", n, "parts", 2)
    bond(w.people[other], n).trust = 95
    appeals.open_request(w, n, "parts", 2, helper, submit=clock.begin)
    a = w.appeals[n]
    pledged = outcome in {"promised", "left"}
    action = "volunteer" if pledged else "refuse"
    play.step(w, Command(kind="action", text=f"{action} {n}"), disabled)
    if outcome == "left":
        play.step(w, Command(kind="action", text="go to Yard"), disabled)
        assert w.people[helper].site == "Yard"
    if pledged:
        wait_for(w, a.dispatch_at)
    reviews = [e for e in w.events if e.kind == "help review" and e.actor == n]
    assert reviews and reviews[-1].changes["outstanding"] == 2
    assert reviews[-1].changes["shortfall"] == (0 if outcome == "covered" else 2)
    assert other not in reviews[-1].audience
    wait_for(w, a.dispatch_at + 360)
    if outcome in {"refused", "left"}:
        assert reviews[-1].choice == other
        assert not w.appeals.get(n) and other in a.attempts
        assert not accounts.available(w, other, "parts")
    else:
        assert not reviews[-1].choice and other not in a.witnesses and w.appeals[n].amount == 2
        assert accounts.available(w, other, "parts") == 2
        if pledged:
            wait_for(w, a.due - 60)
            play.step(w, Command(kind="action", text=f"answer 2 parts {n}"), disabled)
            assert helper in a.attempts and n not in w.appeals
            assert w.at == a.due and not accounts.available(w, helper, "parts")
        else:
            wait_for(w, a.due)
            assert n not in w.appeals and any(e.kind == "unmet" and e.actor == n for e in w.events)
    assert accounts.available(w, n, "parts") == 2 and not w.counters.get("unkept word")
    w.check()
