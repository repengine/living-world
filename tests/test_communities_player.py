"""Adaptation probes at the real command, clock and journal boundaries."""

from pathlib import Path

import pytest

from living_world.application.answers import Receipt
from living_world.application.journal import Ledger
from living_world.domain import accounts
from living_world.domain.inference import Unavailable
from living_world.domain.state import DAY, Command, H, Invalid, World
from living_world.infrastructure.inference import STANDARD, InferenceRecord
from living_world.settings.coast import opening
from living_world.simulation import clock, freight, play
from living_world.simulation.decisions import MODEL, Question, disabled


def turn(w: World, text: str, kind: str = "action") -> None:
    play.step(w, play.prepare(w, Command(kind=kind, text=text)), disabled)


def simulated(q: Question) -> Receipt:
    return Receipt(
        role=q.role,
        actor=q.actor,
        sample=InferenceRecord(
            model=STANDARD, text='{"choice":1}', input_tokens=7, output_tokens=1, seconds=0.1
        ),
    )


def test_entry_is_atomic_and_reconstructs_only_the_selected_prefix(tmp_path: Path) -> None:
    calls: list[str] = []

    def record(q: Question) -> Receipt:
        calls.append(q.key())
        return simulated(q)

    ledger = Ledger(tmp_path, record)
    w = opening()
    w.local, w.model = True, MODEL
    ledger.start("base", w)
    with pytest.raises(Invalid):
        ledger.run("base", Command(kind="enter", text="Kestrel"))
    assert not ledger.pending("base")
    ledger.run("base", Command(kind="advance", until=3 * DAY))
    previous = ledger.load("base")
    submitted = len(calls)
    assert submitted > 0
    view = ledger.preview("base", 2 * DAY + H)
    assert view.base == 0 and view.state.at == 2 * DAY + H and not view.state.player
    assert ledger.preview("base", 0).state.at == 0
    assert ledger.preview("base", 3 * DAY).base == 1
    with pytest.raises(Invalid):
        ledger.enter("base", "invalid", actor="Mira", rev=1, at=2 * DAY)
    with pytest.raises(Invalid):
        ledger.preview("base", 4 * DAY)
    assert ledger.lines() == ["base"]
    rev, p = ledger.enter("base", "visit", actor="Mira", at=2 * DAY + H)
    assert len(calls) == submitted
    assert p.at == 2 * DAY + H and ledger.load("visit", 1)[1] == view.state.model_copy(
        update={"events": []}
    )
    assert ledger.usage("visit")["submissions"] == 0
    assert ledger.usage("visit")["reused"] == len(view.used or {}) > 0
    assert ledger.replay("visit") == rev == 2
    assert ledger.load("base") == previous
    assert all(e.at <= p.at for e in ledger.history("visit"))
    with pytest.raises(Invalid):
        ledger.preview("visit", p.at)


def test_costs_survive_invalid_actions_failures_and_resume(tmp_path: Path) -> None:
    attempts: list[str] = []

    def flaky(q: Question) -> Receipt:
        attempts.append(q.key())
        if len(attempts) == 2:
            raise InterruptedError()
        if len(attempts) == 3:
            raise Unavailable("stop")
        return simulated(q)

    ledger = Ledger(tmp_path, flaky)
    w = opening()
    w.local, w.model = True, MODEL
    ledger.start("base", w)
    ledger.enter("base", "visit", visitor="Kestrel")
    with pytest.raises(Invalid):
        ledger.run("visit", Command(kind="order", text="in 2 hours, do the usual thing"))
    assert ledger.usage("visit")["submissions"] == 1 and ledger.usage("visit")["calls"] == 0
    with pytest.raises(InterruptedError):
        ledger.run("visit", Command(kind="action", text="do something unusual with the gulls"))
    assert ledger.pending("visit") and ledger.usage("visit")["in_flight"] == 1
    with pytest.raises(Unavailable):
        ledger.run("visit", None)
    ledger.run("visit", None)
    cost = ledger.usage("visit")
    assert cost["submissions"] == 4 and cost["failed"] == cost["interrupted"] == 1
    assert cost["unpriced"] == 2 and cost["in_flight"] == 0
    assert cost["submitted_input_tokens"] == 14 and cost["submitted_output_tokens"] == 2
    assert cost["submitted_ms"] == 200 and cost["calls"] == 1
    assert len(set(attempts[1:])) == 1 and ledger.replay("visit") == 2
    matched = Ledger(tmp_path, cached=simulated)
    matched.run("visit", Command(kind="action", text="do something unusual with the gulls"))
    assert matched.usage("visit")["reused"] == 1 and matched.replay("visit") == 3


def test_scheduled_work_starts_then_consumes_real_time_with_reload(tmp_path: Path) -> None:
    ledger = Ledger(tmp_path)
    ledger.start("base", opening())
    ledger.enter("base", "direct", visitor="Kestrel")
    _, direct = ledger.run("direct", Command(kind="action", text="work gather"))
    ledger.enter("base", "visit", visitor="Kestrel")
    ledger.run("visit", Command(kind="order", text="in 1 minute, work gather"))
    restarted = Ledger(tmp_path)
    _, w = restarted.run("visit", Command(kind="wait", text="1 minute"))
    t = w.tasks[w.player]
    assert t.started == 60 and t.due == direct.at + 60 and t.scheduled
    assert w.people[w.player].labor == 8 and w.people[w.player].inventory["food"] == 6
    restarted.run("visit", Command(kind="wait", text="1 hour"))
    _, w = restarted.run("visit", Command(kind="action", text="interrupt"))
    assert w.suspended[w.player].due == H
    revision, w = ledger.run("visit", Command(kind="action", text="resume"))
    assert w.at == direct.at + 60
    assert (w.people[w.player].inventory, w.people[w.player].labor) == (
        direct.people[w.player].inventory,
        6,
    )
    assert ledger.replay("visit") == revision
    ledger.enter("base", "busy", visitor="Kestrel")
    ledger.run("busy", Command(kind="order", text="in 1 minute, work gather"))
    _, w = ledger.run("busy", Command(kind="action", text="rest 2"))
    assert w.tasks[w.player].verb == "rest" and w.events[-1].kind == "missed order"
    assert w.at == 60 and not w.orders and w.people[w.player].labor == 8


def test_interrupted_long_wait_keeps_goal_and_watch() -> None:
    w = opening()
    play.enter(w, "", "Kestrel")
    turn(w, "food", "watch")
    turn(w, "90 days", "wait")
    # Food was produced in sight. The watch must use what the player actually saw.
    result = w.current_event(w.stopping)
    assert result and result.kind == "work" and result.changes["food"] > 0
    sight = result.for_viewer(w.player)
    assert sight and w.at == 10 * H and w.stop_reason == sight.text
    assert "food" in sight.text and "food" not in result.text
    assert not sight.stock and not sight.changes
    assert w.waiting == 90 * DAY and w.watches == ["food"]
    for day in range(2):
        turn(w, "continue", "wait")
        assert w.at == day * DAY + 19 * H and "Before midnight" in w.stop_reason
        assert w.waiting == 90 * DAY and w.watches == ["food"]
        turn(w, "continue", "wait")
        assert w.at == (day + 1) * DAY and w.waiting == 90 * DAY
        assert "food" in w.stop_reason and w.watches == ["food"]
    turn(w, "clear", "watch")
    start = w.at
    turn(w, "until delivery", "wait")
    assert w.stopping and w.waiting == start + 365 * DAY and w.waiting_watch == "delivery"
    turn(w, "continue", "wait")
    assert w.waiting_watch == "delivery" and w.waiting == start + 365 * DAY


def test_local_warning_permission_and_market_order() -> None:
    w = opening()
    play.enter(w, "", "Kestrel")
    shop = w.towns[0] + " market"
    accounts.consume(w, shop, "grain", w.economy.stock[shop]["grain"] - 1)
    turn(w, "1h", "wait")
    assert "nearly empty" in play.scene(w) and "Mira" in w.stop_reason
    assert "order 10 grain" in play.suggestions(w)
    advice = play.inquiry(w, "how much grain")
    assert "manage" not in advice and "reserve trade" not in advice and "Mira" in advice
    turn(w, "1h", "wait")
    assert not w.stopping and all(e.kind != "shortage" for e in w.events)
    turn(w, "reserve suspend")
    assert w.events[-1].kind == "blocked"
    before = w.at
    turn(w, "order grain")
    assert w.at - before == H and w.events[-1].kind == "dispatch"
    assert "10 grain expected Year 1, day 4" in play.inquiry(w, "delivery")
    assert w.people["Kestrel"].labor == 7
    w.check()


def test_delegates_rights_and_travel_visibility() -> None:
    w = opening()
    play.enter(w, "Mira", "")
    assert "reserve trade" in play.inquiry(w, "mandate")
    assert "manage 4300 grain" in play.inquiry(w, "grain")
    turn(w, "reserve trade")
    assert freight.active(w, w.towns[0]) and "reserve suspend" in play.inquiry(w, "trade")
    turn(w, "reserve suspend")
    assert not freight.active(w, w.towns[0]) and "suspended" in play.inquiry(w, "grain")
    turn(w, "carry 2 water home")
    assert "household has 2" in play.inquiry(w, "water")
    clock.travel(w, w.player, w.towns[1])
    assert "cannot inspect" in play.inquiry(w, "roof")
    assert "no tools" in play.inquiry(w, "tools")
    assert "spring holds" not in play.inquiry(w, "water")
    with pytest.raises(Invalid):
        play.inquiry(w, "grain")
    assert not play.notebook(w)["Local conditions"]
    w.people[w.player].hunger = 2
    w.people[w.player].thirst = 1
    assert "2 meals and 1 drink" in play.inquiry(w, "health")


def test_daily_observation_and_exact_sibling_replay(tmp_path: Path) -> None:
    ledger = Ledger(tmp_path)
    ledger.start("source", opening())
    ledger.run("source", Command(kind="advance", until=3 * DAY))
    ledger.run("source", Command(kind="advance", until=4 * DAY))
    dates: list[tuple[int, int]] = []
    assert ledger.replay("source", through=1, observe_day=lambda w, rev: dates.append((w.at, rev))) == 1
    assert dates == [(0, 0), (DAY, 0), (2 * DAY, 0), (3 * DAY, 1)]
    ledger.fork("source", "unentered", at=DAY)
    ledger.enter("source", "routine", actor="Ada", at=DAY)
    assert ledger.load("unentered") == ledger.load("routine", 1)
    assert ledger.replay("unentered") == 1 and ledger.replay("routine") == 2
    with pytest.raises(Invalid):
        ledger.replay("routine", observe_day=lambda w, rev: None)
    _, same = ledger.run("unentered", Command(kind="advance", until=4 * DAY))
    assert ledger.load("source")[1].model_dump() == same.model_dump()
    assert ledger.replay("unentered") == 2


@pytest.mark.parametrize(
    ("command", "verb", "item", "target"),
    [
        ("petition delegate Mira", "petition", "delegate", "Mira"),
        ("send Bess Mira", "send", "Bess", "Mira"),
        ("move Mira", "relocate", "", "Mira"),
        ("carry 2 water home", "carry", "water", "home"),
        ("explain Mira", "explain", "", "Mira"),
        ("delay Mira", "delay", "", "Mira"),
        ("prospect well", "prospect", "well", ""),
        ("build cistern", "build", "cistern", ""),
    ],
)
def test_voluntary_paths_parse(command: str, verb: str, item: str, target: str) -> None:
    w = opening()
    play.enter(w, "Jon", "")
    t = play.parse(w, command, "", disabled)
    assert (t.verb, t.item, t.target) == (verb, item, target)
