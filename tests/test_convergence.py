"""Small matched controls for the remaining Phase 3 execution and measurement gaps."""

from pathlib import Path

import pytest
from community_branches import intervention
from community_crisis import trace

from living_world.application.journal import Ledger
from living_world.domain import Invalid, digest
from living_world.domain.state import Command, Task, World
from living_world.research.interventions import readiness, submit
from living_world.settings.coast import opening
from living_world.simulation import attendance, clock, economy, exchange, social


class KnownGap(AssertionError):
    """Only the observed discrepancy is expected. Other failures must stop CI."""


def entered(path: Path, w: World, n: str) -> Ledger:
    db = Ledger(path)
    db.start("base", w)
    db.enter("base", "line", actor=n)
    return db


def food(w: World) -> tuple[int, int]:
    return w.people["Iona"].inventory["food"], w.people["Effie"].inventory["food"]


def offer(method: str) -> Task:
    return Task(actor="Iona", verb=method, target="Effie", item="food", units=1)


def test_occupied_gift_cannot_bypass_execution(tmp_path: Path) -> None:
    w = opening()
    clock.begin(w, Task(actor="Iona", verb="rest", units=1))
    database = entered(tmp_path, w, "Iona")
    rev, before = database.load("line")
    with pytest.raises(Invalid, match="Interrupt your current activity first"):
        database.run("line", Command(kind="action", text="give 1 food Effie"))
    assert database.load("line") == (rev, before)
    assert database.replay("line") == rev
    donor, recipient = food(w)
    tasks = w.model_copy(deep=True).tasks
    assert submit(w.model_copy(deep=True), offer("give")) == "blocked"
    with pytest.raises(Invalid, match="Only the clock"):
        economy.perform(w, offer("give"))
    w.check()
    assert w.at == 0 and w.tasks == tasks and not any(e.resolution for e in w.events)
    assert food(w) == (donor, recipient)


@pytest.mark.parametrize("actor", ["Jon", "Ewan", "Ada"])
@pytest.mark.xfail(
    strict=True, raises=KnownGap, reason="The study dispatches travel as an ordinary task"
)
def test_readiness_predicts_permission_to_travel(tmp_path: Path, actor: str) -> None:
    db = entered(tmp_path, opening(), actor)
    _, start = db.run("line", Command(kind="order", text="authorize routines"))
    original = digest(start)
    action = "travel Alderwick"
    screen = readiness(start, actor, action)
    assert digest(start) == original
    rev, after = db.run("line", Command(kind="action", text=action))
    assert after.people[actor].town == "Alderwick" and after.at == 21600
    assert db.replay("line") == rev
    if screen == ("unavailable", "No physical method has been agreed for this action."):
        raise KnownGap(f"{actor} was screened out but reached Alderwick")
    assert screen == ("ready", "")


def test_readiness_preserves_local_access(tmp_path: Path) -> None:
    db = entered(tmp_path, opening(), "Jon")
    _, start = db.run("line", Command(kind="order", text="authorize routines"))
    assert readiness(start, "Jon", "walk to Keep")[0] == "unavailable"
    with pytest.raises(Invalid):
        db.run("line", Command(kind="action", text="walk to Keep"))
    assert readiness(start, "Jon", "walk to Inn") == ("ready", "")
    rev, done = db.run("line", Command(kind="action", text="walk to Inn"))
    assert done.at == 900 and done.people["Jon"].site == "Inn"
    assert db.replay("line") == rev


@pytest.mark.parametrize("method", ["give", "aid", "provide"])
def test_pending_offer_has_real_work_and_a_hold(method: str) -> None:
    w = opening()
    task = offer(method)
    donor, recipient = food(w)
    assert submit(w, task) == "pending"
    assert task.due == w.tasks["Effie"].due == 60
    assert w.tasks["Iona"].holds == {"Iona": {"food": 1}}
    assert food(w) == (donor - 1, recipient)  # The other unit is held in the task.
    clock.advance(w, task.due)
    assert food(w) == (donor - 1, recipient + 1)
    assert any(e.resolution and e.resolution.attended == {"Effie": 60} for e in w.events)
    w.check()


@pytest.mark.parametrize("method", ["give", "aid", "provide"])
@pytest.mark.xfail(strict=True, raises=KnownGap, reason="Research loses pre-attempt refusals")
def test_refusal_is_terminal_without_inventing_an_attempt(tmp_path: Path, method: str) -> None:
    w = opening()
    w.people["Effie"].reputation["Iona"] = -40
    db = entered(tmp_path, w, "Iona")
    before = food(w)
    rev, player = db.run("line", Command(kind="action", text=f"{method} 1 food Effie"))
    assert db.replay("line") == rev
    status = submit(w, offer(method))
    for result in (w, player):
        assert result.at == 0 and not result.tasks and food(result) == before
        assert [e.kind for e in result.events if e.kind != "control"] == ["declined"]
        assert not any(e.resolution for e in result.events)
        result.check()
    try:
        _, classification = intervention(player.events, "Iona", 0)
    except Invalid as exc:
        if (
            status == "pending"
            and str(exc) == "Expected exactly one intervention attempt at the registered time."
        ):
            raise KnownGap(
                "No task exists, yet submit reports pending and the study requires an attempt"
            ) from exc
        raise
    assert classification == status == "declined"


@pytest.mark.xfail(strict=True, raises=KnownGap, reason="The crisis trace counts travellers at home")
def test_crisis_trace_uses_the_same_population_in_transit() -> None:
    w = opening()

    def counts() -> dict[str, object]:
        return {t: trace(w, t)["pop"] for t in w.towns}

    before = w.population()
    assert counts() == before
    home = w.people["Jon"].town
    clock.travel(w, "Jon", "Alderwick")
    measured, current = counts(), w.population()
    assert current == before | {home: before[home] - 1}
    clock.advance(w, w.travel["Jon"])
    assert counts() == w.population() == current | {"Alderwick": before["Alderwick"] + 1}
    if measured == before:
        raise KnownGap(f"Crisis reports {measured} in transit, world reports {current}")
    assert measured == current


@pytest.mark.parametrize("method", ["give", "aid", "provide"])
def test_one_handoff_interval_controls_quotes_and_validation(
    monkeypatch: pytest.MonkeyPatch, method: str
) -> None:
    w = opening()
    monkeypatch.setattr(attendance, "HANDOFF", 90)
    donor, recipient = food(w)
    task = offer(method)
    clock.begin(w, task)
    assert task.due == w.tasks["Effie"].due == 90
    w.check()
    clock.advance(w, 89)
    assert "Effie" in w.tasks and not any(e.resolution for e in w.events)
    clock.advance(w, 90)
    assert not w.tasks and food(w) == (donor - 1, recipient + 1)
    assert any(e.resolution and e.resolution.attended == {"Effie": 90} for e in w.events)
    w.check()


@pytest.mark.parametrize("method", ["give", "aid", "hire", "repay", "buy", "work"])
def test_no_unbound_completion_even_with_a_free_actor(method: str) -> None:
    w = opening()
    before = digest(w)
    task = offer(method)
    for fn in (clock.deliver, exchange.complete, economy.perform, social.perform):
        with pytest.raises(Invalid, match="Only the clock"):
            fn(w, task)
    assert digest(w) == before
