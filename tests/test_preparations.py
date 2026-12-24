"""Securing supplies can advance a purpose without completing a move."""

from pathlib import Path

import pytest

from living_world.application.journal import Ledger
from living_world.domain import Invalid, accounts
from living_world.domain.state import DAY, Command, H, Task, World
from living_world.domain.ties import bond
from living_world.settings.coast import opening
from living_world.simulation import activities, clock, play

DEPARTURE = 3 * DAY
PARTY = {"Iona", "Kit", "Effie"}


def beginning() -> World:
    w = opening(42, layout="districts")
    p = w.people["Iona"]
    # She has two days of food for herself, no seventh portion for travel.
    accounts.transfer(w, p.name, "outside", "food", p.inventory["food"] - 6)
    p.thirst = 2
    p.contacts["May"] = 0
    p.addresses["May"] = "Alderwick"
    w.at = DAY - 1
    return w


def test_acquisition_costs_an_extra_trip_before_anyone_else_is_reserved(tmp_path: Path) -> None:
    w = beginning()
    # A prior shortfall gives Kit a reason to seek help of his own while
    # Iona is away. No appointment with either person is prearranged.
    w.people["Kit"].hunger = 3
    db = Ledger(tmp_path)
    db.start("empty", w)
    n = "Iona"

    def at(seconds: int) -> World:
        return db.run("empty", Command(kind="advance", until=DEPARTURE + seconds))[1]

    setting_out = at(0)
    invite = setting_out.society.lodging[n]
    assert invite.consent and not invite.moving and set(invite.companions) == (PARTY - {n})
    assert all(not setting_out.people[k].inventory["food"] for k in PARTY)
    start = setting_out.journeys[n]
    assert not start.party and not setting_out.tasks[n].holds
    assert setting_out.tasks["Kit"].verb == "request" and setting_out.tasks["Kit"].item == "food"
    assert setting_out.tasks["Kit"].target != n
    for k, minute in [("Kit", 85), ("Effie", 86)]:
        meeting = setting_out.people[k].deliveries[n]
        assert meeting.at == DEPARTURE + minute * 60
        assert meeting.site == setting_out.people[k].site and meeting.item == "food"
        event = next(e for e in db.history("empty", viewer=k) if e.number == meeting.source)
        assert set(event.audience) == {n, k} and start.source in event.causes
    cash = setting_out.people[n].coins
    at_stall = at(8 * 60)
    assert at_stall.tasks[n].verb == "buy" and at_stall.tasks[n].holds == {
        n: {"coins": 3},
        "Greyhaven market": {"food": 3},
    }
    bought = at(68 * 60)
    assert bought.people[n].inventory["food"] == 3 and bought.people[n].coins == cash - 3
    assert not bought.economy.eaten.get(n) and bought.tasks[n].walking
    first = at(86 * 60 - 1)
    assert (
        first.tasks[n].verb == "give"
        and first.tasks["Kit"].target == n
        and first.tasks["Kit"].attending == "give"
    )
    assert not first.people["Kit"].inventory["food"] and first.people[n].inventory["food"] == 2
    second = at(87 * 60 - 1)
    assert second.people["Kit"].inventory["food"] == 1 and not second.people["Effie"].inventory["food"]
    packing = at(147 * 60 - 1)
    assert packing.tasks[n].holds == {k: {"food": 1} for k in PARTY}
    assert packing.tasks[n].agreement == invite.consent and not PARTY.intersection(packing.travel)
    walking = at(147 * 60)
    assert walking.journeys[n].source != start.source and walking.society.lodging[n].moving
    assert all(walking.tasks[k].walking and walking.people[k].inventory["food"] == 1 for k in PARTY)
    crossing = at(188 * 60)
    assert PARTY <= crossing.travel.keys()
    for k in PARTY:
        t = crossing.travel[k].stopover
        assert t and not crossing.economy.eaten.get(k) and t.holds == {k: {"food": 1}}
        assert not crossing.people[k].inventory["food"]
    fed = at(203 * 60)
    assert all(fed.economy.eaten[k] == 1 and fed.people[k].inventory["food"] == 0 for k in PARTY)
    rev, settled = db.run("empty", Command(kind="advance", until=DEPARTURE + 10 * H))
    assert all(
        settled.people[k].home == invite.home and settled.people[k].site == invite.site for k in PARTY
    )
    events = db.history("empty", limit=settled.serial)
    bought_and_shared = sorted(
        (e.at, e.resolution.operation, e.resolution.elapsed)
        for e in events
        if e.resolution and e.resolution.journey == start.source
    )
    assert [(method, duration) for _, method, duration in bought_and_shared] == [
        ("move", 8 * 60),
        ("buy", H),
        ("move", 17 * 60),
        ("give", 60),
        ("give", 60),
        ("relocate", H),
    ]
    assert Ledger(tmp_path).replay("empty") == rev
    settled.check()


@pytest.mark.parametrize(
    ("mode", "amount", "passed"),
    [("declined", 3, 0), ("price", 0, 0), ("partial", 1, 1), ("revoked", 3, 2)],
)
def test_a_purchase_is_not_permission_to_move(mode: str, amount: int, passed: int) -> None:
    w = beginning()
    n = "Iona"
    if mode == "declined":
        bond(w.people["Kit"], n).trust = -20
    clock.advance(w, DEPARTURE)
    p = w.people[n]
    cash = p.coins
    assert w.tasks[n].walking
    if mode == "price":
        w.economy.markets[p.town].prices["food"] = cash
    elif mode == "partial":
        stall = p.town + " market"
        accounts.transfer(w, stall, "outside", "food", w.economy.stock[stall]["food"] - 1)
    elif mode == "revoked":
        clock.advance(w, DEPARTURE + 87 * 60 - 1)
        w.society.lodging.pop(n)
    clock.advance(w, DEPARTURE + 2 * H)
    assert p.coins == cash - amount and p.inventory["food"] == amount - passed
    assert sum(w.people[k].inventory["food"] for k in PARTY - {n}) == passed
    assert all(w.people[k].home == "Lark cottage" for k in PARTY)
    assert not PARTY.intersection(w.travel) and n not in w.journeys
    failed = [
        e.journey_result for e in w.events if e.journey_result and e.actor == n and e.at >= DEPARTURE
    ]
    assert failed and failed[-1].status == ("declined" if mode == "declined" else "blocked")
    assert not any(e.actor == n and e.kind == "migration" for e in w.events)
    w.check()


@pytest.mark.parametrize("broke", [True, False])
def test_an_independent_departure_from_a_different_home(broke: bool) -> None:
    w = opening(42, both=False, layout="districts")
    n = "Sela"
    p = w.people[n]
    p.traits["independence"] = 100
    p.household_since = -181
    p.born = 1 - 120 * 78
    accounts.transfer(w, n, "outside", "food", p.inventory["food"])
    if broke:
        accounts.transfer(w, n, "outside", "coins", p.coins)
    w.at = DAY - 1
    clock.advance(w, DAY + 3 * H)
    if broke:
        assert p.site == "Inn" and any(
            e.kind == "journey delayed" and "afford" in e.text for e in w.events if e.actor == n
        )
    else:
        assert p.site == "Harbor" and p.return_at == DAY + 154 * 60 + 32 * DAY
        assert not p.inventory.get("food") and w.society.departures == 1
        steps = [e.resolution.operation for e in w.events if e.actor == n and e.resolution]
        assert steps == ["move", "move", "buy", "move", "leave"]
    assert p.away != broke
    assert any(e.kind == "purchase" and e.actor == n for e in w.events) != broke
    w.check()


def test_orders_never_spend_unoffered_money_and_a_limit_survives_suspension() -> None:
    w = opening()
    n = "Sela"
    play.enter(w, n, "")
    p = w.people[n]
    accounts.transfer(w, n, "outside", "food", p.inventory["food"])
    cash = p.coins
    with pytest.raises(Invalid, match="meal"):
        clock.begin(w, Task(actor=n, verb="leave", units=7))
    clock.begin(w, Task(actor=n, verb="buy", item="food", limit=2))
    clock.advance(w, H - 1)
    activities.stop(w, n, suspend=True)
    assert p.coins == cash
    w.economy.markets[p.town].prices["food"] = 3
    with pytest.raises(Invalid, match="price"):
        activities.resume(w, n)
    assert p.coins == cash and n not in w.tasks
    w.check()
