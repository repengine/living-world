"""Dates follow the stock through booking, cancellation, custody and partial shipment."""

from pathlib import Path

import pytest
from operations import complete_activity
from settlements import district

from living_world.application.journal import Ledger
from living_world.domain import Invalid, accounts
from living_world.domain.state import DAY, Command, H, Task, World, timestamp
from living_world.settings.coast import opening
from living_world.simulation import (
    activities,
    arrivals,
    clock,
    correspondence,
    custody,
    play,
    preservation,
    tenders,
)

N = "Bess"


def no_meals() -> World:
    w = opening(both=False)
    accounts.consume(w, N, "food", accounts.available(w, N, "food"))
    return w


@pytest.mark.parametrize("day", [3, 4])
def test_a_fresh_delivery_does_not_substitute_for_perished_material_mid_shift(
    tmp_path: Path, day: int
) -> None:
    w = no_meals()
    accounts.endow(w, N, 0, {"fish": 1, "fuel": 1})
    w.at = (day + 1) * DAY - H
    clock.begin(w, Task(actor=N, verb="work", item="roast", work_for="private"))
    t = w.tasks[N]
    assert t.reserved_dates == {N: {"fish": {5: {0: 1}}}}
    accounts.endow(w, N, 0, {"fish": 1})
    db = Ledger(tmp_path)
    db.start("cook", w)
    revision, after = db.run("cook", Command(kind="advance", until=t.due))
    assert db.replay("cook") == revision
    e = after.economy
    assert N not in after.tasks and not after.issuing
    assert e.dates[N]["fish"] == {day + 5: {0: 1}}
    food = after.people[N].inventory["food"]
    outcome = [x for x in after.events if x.actor == N and x.kind in {"interruption", "work"}]
    [result] = outcome
    if day == 3:
        assert food == 2 and e.dates[N]["food"] == {day + 6: {result.number: 2}}
        assert result.kind == "work" and e.consumed["fish"] == 1
        assert not e.spoiled.get("fish") and not after.people[N].inventory["fuel"]
    else:
        assert not food and result.kind == "interruption" and "spoiled" in result.text
        assert result.at == t.due - H and e.spoiled["fish"] == 1
        assert after.people[N].inventory["fuel"] == 1 and not e.consumed.get("fish")
        [notice] = [
            x for x in after.events if x.actor == N and x.kind == "spoilage" and "fish" in x.changes
        ]
        assert notice.audience == [N] and notice.changes["fish"] == -1
    after.check()


@pytest.mark.parametrize("pause", [True, False])
def test_eating_uses_the_booked_portion_and_a_new_booking_takes_the_oldest_first(pause: bool) -> None:
    w = no_meals()
    w.at = DAY
    accounts.endow(w, N, 0, {"food": 1})
    clock.begin(w, Task(actor=N, verb="eat"))
    assert w.tasks[N].reserved_dates == {N: {"food": {6: {0: 1}}}}
    accounts.transfer(w, "Ewan", N, "food", 1)
    if pause:
        activities.stop(w, N, suspend=True)
        assert w.economy.dates[N]["food"] == {5: {0: 1}, 6: {0: 1}}
        assert not w.suspended[N].reserved_dates
        activities.resume(w, N)
        assert w.tasks[N].reserved_dates == {N: {"food": {5: {0: 1}}}}
    clock.advance(w, w.tasks[N].due)
    assert w.economy.dates[N]["food"] == {6 if pause else 5: {0: 1}}
    assert w.economy.eaten[N] == 1
    w.check()


@pytest.mark.parametrize("held", [False, True])
def test_cargo_is_not_redated_on_departure_delay_or_delivery(held: bool) -> None:
    w = opening()
    e = w.economy
    other = w.towns[1]
    shop = other + " market"
    accounts.endow(w, N, 0, {"fish": 1})
    # The first notice expires before this cargo leaves. A fresh offer
    # actually reaches the loading desk while the first fish is still edible.
    w.at = 3 * DAY
    tenders.publish(w, other)
    w.at = 4 * DAY + 8 * H
    tenders.receive(w)
    [bid] = tenders.known(w, w.people[N].town)
    assert bid.town == other and bid.sent == 3 * DAY and bid.expires > w.at + H
    accounts.endow(w, N, 0, {"fish": 2})
    complete_activity(w, N, "ship", "fish", other, 3)
    [lot] = e.freight
    assert lot.dates == {5: {0: 1}, 9: {0: 2}}
    if held:
        clock.block(w, "road", 6)
    w.at = lot.due
    future = w.model_copy(deep=True)
    future.economy.freight[0].dates = {w.day + 5: {0: 3}}
    with pytest.raises(Invalid, match="dated stock"):
        future.check()
    arrivals.receive(w)
    [loss] = [x for x in w.events if x.kind == "cargo spoiled"]
    assert loss.changes == {"fish": -1} and lot.source in loss.causes
    assert e.spoiled["fish"] == 1 and lot.units == 2 and lot.dates == {9: {0: 2}}
    if held:
        assert e.freight and lot.held and not e.deliveries.get("fish")
        w.at = 9 * DAY
        arrivals.receive(w)
        assert not e.deliveries.get("fish") and e.spoiled["fish"] == 3
        assert lot.source in w.people[N].expecting and lot.source not in e.markets[other].inbound
        w.at += DAY
        correspondence.deliver(w)
        reported = e.markets[other].inbound[lot.source]
        assert reported.status == "lost" and reported.observed == w.at
        assert w.events[reported.evidence - 1].kind == "freight notice"
        assert lot.source not in w.people[N].expecting
    else:
        delivery = next(x for x in w.events if x.kind == "delivery" and lot.source in x.causes)
        assert e.deliveries["fish"] == 2 and e.dates[shop]["fish"][9] == {delivery.number: 2}
        [flow] = delivery.stock
        assert flow.expires == 9 and flow.units == 2 and flow.store == shop and flow.item == "fish"
    assert not e.freight
    arrivals.receive(w)
    assert e.deliveries.get("fish", 0) + e.spoiled["fish"] == 3
    activity = e.shipments.internal
    assert activity.sent == {"fish": 3} and not e.outside_sold
    assert activity.spoiled == {"fish": 3 if held else 1}
    assert activity.received == ({} if held else {"fish": 2})
    corrupt = w.model_copy(deep=True)
    corrupt.economy.shipments.imports.received["fish"] = 1
    with pytest.raises(Invalid, match="shipment"):
        corrupt.check()
    w.check()


def test_unattended_deposit_expires_and_a_players_note_lists_only_their_remaining_stock() -> None:
    w = opening()
    town = w.people[N].town
    w.player = N
    k = custody.deposit(w, town, N, w.serial, "Harbor", held=True)
    accounts.endow(w, k, 0, {"fish": 3})
    w.at = DAY
    accounts.endow(w, N, 0, {"fish": 2})
    lines = play.notebook(w)["Eating and drinking"]
    assert f"Use 2 fish before {timestamp(6 * DAY)}." in lines
    assert not any("3 fish" in line or k in line for line in lines)
    w.at = 5 * DAY
    preservation.age(w)
    assert k not in w.society.deposits and k not in w.economy.stock
    assert w.economy.spoiled["fish"] == 3 and w.economy.dates[N]["fish"] == {6: {0: 2}}
    preservation.age(w)
    assert w.economy.spoiled["fish"] == 3
    w.check()


@pytest.mark.parametrize("error", ["missing", "extra", "future", "reserved"])
def test_an_unbalanced_or_impossible_age_register_cannot_publish(error: str) -> None:
    w = opening()
    if error == "missing":
        del w.economy.dates[N]
    elif error == "reserved":
        clock.begin(w, Task(actor=N, verb="eat"))
        w.tasks[N].reserved_dates = {}
    else:
        dates = w.economy.dates[N]["food"]
        if error == "future":
            dates[6] = dates.pop(5)
        else:
            dates[5][0] += 1
    with pytest.raises(Invalid, match="dates|dated stock"):
        w.check()


def test_a_failed_work_trip_returns_only_the_surviving_inputs_and_no_payment(tmp_path: Path) -> None:
    w = district()
    n, town = "Ada", w.towns[0]
    shop = town + " market"
    w.services[town]["work:roast"] = "Mill"
    w.ways[town]["Market"].directory = True
    w.people[n].site = "Market"
    accounts.endow(w, shop, 0, {"fish": 3})
    w.at = 5 * DAY - 8 * 60
    db = Ledger(tmp_path)
    db.start("origin", w)
    db.enter("origin", "carry", actor=n)
    _, out = db.run("carry", Command(kind="action", text="travel for work paid roast"))
    load = out.economy.loads[n]
    assert out.at == 5 * DAY and out.tasks[n].item == "Mill" and load.manifest == {"fuel": 1, "pan": 1}
    [loss] = [
        x for x in out.events if x.actor == n and load.source in x.causes and x.kind == "spoilage"
    ]
    assert not loss.audience and loss.changes == {"fish": -3}
    _, blocked = db.run("carry", Command(kind="wait", until=5 * DAY + H))
    assert blocked.people[n].site == "Mill" and blocked.at == 5 * DAY + 8 * 60
    assert any(
        x.kind == "journey impeded" and n in x.audience and "materials" in x.text
        for x in blocked.events
    )
    assert n not in blocked.tasks and not blocked.economy.loads[n].performance
    _, back = db.run("carry", Command(kind="action", text="walk to Market"))
    fuel = accounts.available(back, shop, "fuel")
    pans = accounts.available(back, shop, "pan")
    revision, done = db.run("carry", Command(kind="action", text="deliver load"))
    assert accounts.available(done, shop, "fuel") == fuel + 1
    assert accounts.available(done, shop, "pan") == pans + 1
    assert any(
        x.kind == "supplies returned" and x.changes == {"fuel": 1, "pan": 1} for x in done.events
    )
    assert n not in done.economy.loads and load.account not in done.economy.stock
    assert not done.economy.wages.get(n) and done.economy.spoiled["fish"] == 3
    assert db.replay("carry") == revision
    done.check()


def test_edible_cargo_cannot_leave_under_an_expired_notice() -> None:
    w = opening()
    initial = tenders.current(w, w.towns[1])
    assert initial
    w.at = initial.expires
    accounts.endow(w, N, 0, {"fish": 2})
    dates = w.economy.dates[N]["fish"].copy()
    assert min(dates) > w.day
    with pytest.raises(Invalid, match="current authorized buyer"):
        clock.begin(w, Task(actor=N, verb="ship", item="fish", target=w.towns[1], units=2))
    assert w.economy.dates[N]["fish"] == dates and not w.economy.freight
    w.check()
