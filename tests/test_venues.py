"""A method determines the workplace for a local or travelling attempt."""

from pathlib import Path

import pytest

from living_world.application.journal import Ledger
from living_world.domain import Invalid
from living_world.domain.state import DAY, Command, H, Task, World
from living_world.settings.coast import opening
from living_world.simulation import activities, clock, directions, play
from living_world.simulation.decisions import disabled


def resident() -> World:
    w = opening(layout="districts")
    play.enter(w, "Ruan", "")
    return w


@pytest.mark.parametrize("ordered", [False, True])
@pytest.mark.parametrize(
    "action,site,method,minutes",
    [
        ("leave 7", "Harbor", "leave", 85),
        ("migrate", "Inn", "migrate", 72),
        ("travel for sell 1 food", "Market", "sell", 68),
        ("travel for petition water", "Hall", "petition", 20),
    ],
)
def test_site_and_interval_survive_orders_and_replay(
    tmp_path: Path, ordered: bool, action: str, site: str, method: str, minutes: int
) -> None:
    db = Ledger(tmp_path)
    w = opening(layout="districts")
    n = "Ruan"
    db.start("origin", w)
    db.enter("origin", "visit", actor=n)
    deadline = (minutes + 5 * ordered) * 60
    if ordered:
        db.run("visit", Command(kind="order", text="in 5 minutes, " + action))
        _, early = db.run("visit", Command(kind="wait", until=deadline - 1))
        task = early.tasks[n]
        assert task.verb == method and task.origin == site and task.due == deadline
        assert early.people[n].home == "Salt steps" and not early.people[n].away
        assert not early.civic.hearings
        assert task.holds.get(n, {}).get("coins", 0) == (4 if method == "migrate" else 0)
        assert early.people[n].coins + task.holds.get(n, {}).get("coins", 0) == w.people[n].coins
        assert (
            early.people[n].inventory["food"] + task.holds.get(n, {}).get("food", 0)
            == w.people[n].inventory["food"]
        )
        early.check()
        rev, state = db.run("visit", Command(kind="wait", until=deadline))
    else:
        rev, state = db.run("visit", Command(kind="action", text=action))
    assert Ledger(tmp_path).replay("visit") == rev
    p = state.people[n]
    assert p.site == site and state.at == deadline
    events = db.history("visit", limit=state.serial)
    done = [e.resolution for e in events if e.actor == n and e.resolution]
    assert done and all(r.completed for r in done)
    assert sum(r.elapsed for r in done) == minutes * 60
    assert done[-1].operation == method and all(r.operation == "move" for r in done[:-1])
    assert len({r.journey for r in done}) == 1
    if method == "leave":
        assert p.away and p.return_at == deadline + 7 * DAY and state.society.departures == 1
        assert p.inventory["food"] == w.people[n].inventory["food"] - 1
        assert "return" in play.suggestions(state)
    elif method == "migrate":
        assert p.home != "Salt steps" and p.former_home == "Salt steps"
        assert state.economy.homes[p.home].site == site and p.coins == w.people[n].coins - 4
    elif method == "sell":
        assert p.inventory["food"] == w.people[n].inventory["food"] - 1 and p.coins > w.people[n].coins
    else:
        assert state.civic.hearings[0].person == n and state.civic.hearings[0].subject == "water"
    state.check()


def test_local_action_does_not_authorize_a_walk_and_a_walk_cannot_hold_stock() -> None:
    w = resident()
    n = w.player
    p = w.people[n]
    with pytest.raises(Invalid, match="stalls"):
        play.step(w, Command(kind="action", text="buy 1 food"), disabled)
    assert not w.at and not w.tasks and not w.journeys
    before = p.inventory["food"]
    clock.begin(w, play.parse(w, "travel for buy 1 food", "", disabled))
    assert w.tasks[n].verb == "move" and not w.tasks[n].holds
    clock.advance(w, w.tasks[n].due)
    assert w.tasks[n].verb == "buy" and w.tasks[n].holds[n]["coins"]
    clock.advance(w, w.tasks[n].due - 1)
    w.services[p.town]["market"] = "Inn"
    clock.advance(w, w.at + 1)
    assert not p.away and p.inventory["food"] == before and n not in w.journeys
    assert any(e.journey_result and e.journey_result.status == "blocked" for e in w.events)
    w.check()


def test_a_personal_address_comes_from_an_encounter_and_can_be_wrong() -> None:
    w = resident()
    n, k = w.player, "Alys"
    play.step(w, Command(kind="say", text="Good day.", target=k), disabled)
    exchange = w.events[-1].number
    assert w.people[n].directions["Greyhaven"].sources["person:" + k] == exchange
    play.step(w, Command(kind="action", text="go to Market"), disabled)
    assert directions.known(w, n, "person:" + k) == "Square" and k not in play.nearby(w)
    here = w.model_copy(deep=True)
    clock.begin(w, Task(actor=k, verb="move", item="Hall"))
    for x, amount in ((here, 1), (w, 0)):
        portions = x.people[k].inventory["food"]
        started = x.at
        play.step(x, Command(kind="action", text="travel for give 1 food to Alys"), disabled)
        assert x.people[n].site == "Square" and x.at - started == (9 + amount) * 60
        assert x.people[k].inventory["food"] == portions + amount
        assert ("person:" + k in x.people[n].directions["Greyhaven"].destinations) == bool(amount)
        x.check()
    with pytest.raises(directions.Unknown):
        play.step(w, Command(kind="action", text="travel for give 1 food to Alys"), disabled)
    # A missed encounter does not invalidate a known postal address.
    play.step(
        w,
        Command(kind="action", text="travel for write Alys, I looked for you then I missed you."),
        disabled,
    )
    assert w.people[n].site == "Inn" and any(
        e.kind == "letter sent"
        and "I looked for you then I missed you." in e.text
        and e.audience == [n]
        for e in w.events
    )
    assert "person:" + k not in w.people[n].directions["Greyhaven"].destinations


def test_outside_passage_can_be_interrupted_and_landing_revalidated() -> None:
    w = resident()
    n = w.player
    p = w.people[n]
    before = p.inventory["food"]
    clock.begin(w, Task(actor=n, verb="leave", units=10))
    clock.advance(w, 25 * 60 + H - 1)
    assert not p.away and w.tasks[n].holds == {n: {"food": 1}}
    activities.stop(w, n, suspend=True)
    w.services[p.town]["landing"] = "Inn"
    with pytest.raises(Invalid):
        activities.resume(w, n)
    w.services[p.town]["landing"] = "Harbor"
    activities.resume(w, n)
    clock.advance(w, w.at + 1)
    assert p.away and p.inventory["food"] == before - 1
    due = p.return_at
    play.step(w, Command(kind="action", text="return"), disabled)
    assert w.at == 25 * 60 + 2 * H and not p.away and p.site == "Harbor"
    assert p.return_at == 0 and w.at < due and w.society.arrivals == 1
    w.check()


def test_an_order_must_already_be_an_activity_and_never_an_encounter_response() -> None:
    w = resident()
    for action in ("yield", "travel for I try to travel for buy 1 grain", "travel for go to Inn"):
        with pytest.raises(Invalid):
            play.step(w, Command(kind="order", text="in 1 hour, " + action), disabled)
        assert not w.orders and not w.tasks and not w.at
