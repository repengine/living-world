"""Dispersed services, autonomous discovery, execution and failure without a prescribed decision."""

from pathlib import Path

import pytest

from living_world.application.journal import Ledger
from living_world.domain import Invalid
from living_world.domain.state import Command, H, Stop, World
from living_world.settings import layout
from living_world.settings.coast import opening
from living_world.simulation import clock, directions, exchange, itineraries, play


def districts() -> World:
    return opening(42, layout="districts")


def test_two_unentered_settlements_learn_different_addresses_and_perform_different_work(
    tmp_path: Path,
) -> None:
    db = Ledger(tmp_path)
    w = districts()
    db.start("districts", w)
    rev, searching = db.run("districts", Command(kind="advance", until=6 * H + 1))
    assert db.replay("districts") == rev
    for n in "Bess", "Luz", "Hal":
        assert searching.tasks[n].item == "Market"
        assert searching.journeys[n].inquiry and searching.journeys[n].intended()[0].review == "work"
        with pytest.raises(directions.Unknown):
            directions.known(searching, n, "market")
        assert n not in searching.economy.loads
    rev, working = db.run("districts", Command(kind="advance", until=7 * H))
    for n, site in [("Bess", "Yard"), ("Luz", "Mill"), ("Hal", "Forge")]:
        assert working.tasks[n].verb == "work"
        assert working.people[n].site == site and n in working.economy.loads
        assert not working.people[n].routine.outcome
    rev, returning = db.run("districts", Command(kind="advance", until=11 * H))
    assert "Hal" not in returning.economy.loads and returning.people["Hal"].site == "Square"
    assert returning.tasks["Hal"].verb == "move" and returning.tasks["Hal"].item == "Market"
    assert returning.journeys["Hal"].result and returning.journeys["Hal"].result.status == "completed"
    rev, after = db.run("districts", Command(kind="advance", until=11 * H + 12 * 60))
    assert Ledger(tmp_path).replay("districts") == rev
    after.check()
    events = db.history("districts", limit=after.serial)
    for n, stall, skill, site in [
        ("Bess", "Market", "build", "Yard"),
        ("Luz", "Market", "grind", "Mill"),
        ("Hal", "Square", "forge", "Forge"),
    ]:
        route = [
            e
            for e in events
            if e.actor == n
            and e.kind
            in {
                "no directions",
                "market visit",
                "work decision",
                "work order",
                "work",
                "load delivered",
            }
        ]
        search, visit, choice, order, labor, delivery = route
        assert search.at < visit.at == choice.at < order.at < labor.at < delivery.at
        assert visit.site == order.site == delivery.site == stall
        assert choice.choice == labor.skill == skill
        assert labor.site == site
        assert labor.resolution and labor.resolution.completed
        assert delivery.resolution and delivery.resolution.journey == labor.resolution.journey
        assert n not in after.economy.loads
        assert after.people[n].site == site and after.people[n].labor < w.people[n].labor
        assert directions.known(after, n, "market") == stall


def test_new_worksite_and_missed_opportunity_when_one_approach_closes() -> None:
    chart = layout.select("districts")
    town = "Greyhaven"
    chart.towns[town].services["work:build"] = "Hall"
    moved = opening(layout=chart)
    closed = moved.model_copy(deep=True)
    closed.ways[town]["Market"].closed_until = 11 * H
    for w in (moved, closed):
        clock.advance(w, 11 * H)
        w.check()
    n = "Bess"
    labor = next(e for e in moved.events if e.actor == n and e.kind == "work")
    assert labor.site == "Hall" and labor.skill == "build"
    assert any(e.actor == n and e.kind == "load delivered" for e in moved.events)
    assert closed.people[n].site == "Inn"
    assert any(e.actor == n and e.kind == "route unavailable" for e in closed.events)
    assert not any(e.actor == n and e.kind in {"work", "work order"} for e in closed.events)
    assert not closed.people[n].routine.outcome
    clock.advance(closed, 17 * H)
    assert any(
        e.actor == n and e.kind == "work" and e.site == "Hall" and e.at > 12 * H for e in closed.events
    )
    closed.check()


def test_short_walk_cannot_spend_the_last_hour_twice() -> None:
    w = districts()
    n = "May"
    p = w.people[n]
    assert p.site == "Fields"
    p.labor = 1
    directions.learn(w, n)
    stop = Stop(destination="water", seconds=H, effort=1)
    p.on_foot = 49 * 60 - 1
    quote = itineraries.estimate(w, n, [stop, itineraries.home(w, n)])
    assert quote.walking == 11 * 60 and quote.duration == H + 11 * 60 and quote.effort == 1
    p.on_foot += 1
    with pytest.raises(directions.Inaccessible, match="strength"):
        itineraries.estimate(w, n, [stop])
    assert p.labor == 1 and not w.tasks


def test_hidden_location_cannot_leak_through_suggestions_inquiries_or_failed_trade() -> None:
    w = districts()
    n = "Bess"
    play.enter(w, n, "")
    town = w.people[n].town
    w.services[town]["market"] = "Hall"
    assert "Hall" not in directions.known_sites(w, n)
    assert any("directory" in x for x in directions.describe(w, n))
    assert "Hall" not in play.inquiry(w, "market prices")
    assert "Hall" not in str(play.notebook(w)["Market notices"])
    with pytest.raises(Invalid, match="directory"):
        exchange.quote(w, n, "food", 1, True)
    old = play.inquiry(w, "water"), play.suggestions(w)
    w.economy.land[town].resources["water"].stock = 0
    w.economy.stock[town + " market"]["grain"] = 0
    assert old == (play.inquiry(w, "water"), play.suggestions(w))


def test_settings_require_real_property_and_resource_addresses() -> None:
    with pytest.raises(Invalid, match="layout"):
        opening(layout="imagined")
    chart = layout.select("districts")
    d = chart.towns["Greyhaven"]
    for targets, key in ((d.resources, "water"), (d.equipment, "absent"), (d.homes, "foreign")):
        targets[key] = "Inn"
        with pytest.raises(Invalid):
            opening(layout=chart)
        del targets[key]
    d.services["market"] = "not a place"
    with pytest.raises(Invalid):
        opening(layout=chart)
