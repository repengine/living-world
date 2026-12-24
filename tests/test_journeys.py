"""Opening circumstances only for the behavioral checks. The clock supplies the choices."""

from pathlib import Path

import pytest

from living_world.application.journal import Ledger
from living_world.domain import Invalid, accounts
from living_world.domain.state import DAY, Command, H, Task, World
from living_world.settings.coast import opening
from living_world.simulation import activities, clock, directions, play
from living_world.simulation.decisions import disabled


def dispersed() -> World:
    w = opening(42, False)
    town = w.towns[0]
    w.services[town].update(
        water="Ford", market="Market", council="Hall", post="Inn", landing="Harbor", crossing="Fields"
    )
    routes = w.ways[town]
    for dest in ("Ford", "Fields", "Hall", "Inn", "Harbor", "Wood"):
        routes[dest].origins = ["Market"]
    for raw, site in {"fish": "Harbor", "wild": "Wood", "wood": "Wood"}.items():
        w.economy.land[town].resources[raw].location = site
    return w


def evening() -> World:
    w = dispersed()
    w.at = 20 * H - 1
    return w


def test_unentered_household_learns_collects_and_returns_with_a_finite_load(tmp_path: Path) -> None:
    w = evening()
    db = Ledger(tmp_path)
    db.start("evening", w)
    n, k = "Iona", "Effie"

    def until(minutes: int) -> World:
        rev, x = db.run("evening", Command(kind="advance", until=20 * H + minutes * 60))
        assert db.replay("evening") == rev
        x.check()
        return x

    first = until(1)
    assert first.tasks[n].item == "Market" and first.journeys[n].expected == [
        "Market",
        "Ford",
        "Square",
    ]
    trip = first.journeys[n].stops[0].task
    assert trip and k in trip.clients
    assert k not in first.tasks
    source = first.people[n].directions[first.towns[0]].sources["water"]
    assert not first.economy.collected
    fetching = until(31)
    assert (
        fetching.tasks[n].verb == "fetch"
        and fetching.tasks[n].origin == "Ford"
        and k not in fetching.tasks
    )
    assert fetching.economy.collected == 0 and not fetching.economy.drink_credit.get(k)
    coming_back = until(91)
    assert coming_back.economy.jar[n] == 2 and coming_back.tasks[n].item == "Square"
    assert k not in coming_back.tasks and not coming_back.economy.drink_credit.get(k)
    at_door = until(105)
    assert at_door.tasks[k].target == n and not accounts.free_jar(at_door, n)
    assert at_door.tasks[n].origin == "Square"
    after = until(106)
    assert after.economy.drink_credit[k] == after.economy.drink_credit[n] == 1
    assert after.economy.delivered_by[k] == n and after.people[n].labor == 7
    assert after.economy.collected == after.economy.consumed_water == 30
    assert not after.economy.jar[n] and n not in after.journeys
    # Those living at the inn have a further walk after the same delivery.
    assert after.journeys and all(
        after.tasks[k].verb == "move"
        and after.tasks[k].item == "Inn"
        and after.economy.homes[after.people[k].home].site == "Inn"
        for k in after.journeys
    )
    home = until(136)
    assert not home.journeys and all(home.people[k].site == "Inn" for k in after.journeys)
    events = db.history("evening", limit=home.serial)
    decision = next(e for e in events if e.actor == n and e.kind == "travel decision")
    assert source in decision.causes and decision.changes["walk"] == 45 * 60
    handoff = next(e for e in events if e.actor == n and e.kind == "drinks delivered")
    assert handoff.resolution and handoff.resolution.attended == {k: 60} and handoff.site == "Square"


def test_knowledge_is_personal_and_temporary_closure_is_discovered_on_the_way() -> None:
    w = evening()
    n = "Kit"
    ways = w.ways[w.towns[0]]
    ways["Hall"].origins = ["Square"]
    ways["Hall"].minutes = 20
    ways["Ford"].origins.append("Hall")
    clock.advance(w, 20 * H + 60)
    assert w.tasks[n].item == "Market"
    control = w.model_copy(deep=True)
    unavailable = w.model_copy(deep=True)
    ways["Market"].closed_until = DAY
    unavailable.ways[w.towns[0]]["Ford"].closed_until = DAY
    assert directions.route(w, n, "water").legs == ("Market", "Ford")
    for z in control, w, unavailable:
        clock.advance(z, 22 * H + 6 * 60)
        z.check()

    def results(z: World, kind: str) -> list[int]:
        return [e.at - 20 * H for e in z.events if e.actor == n and e.kind == kind]

    assert results(control, "collection") == [90 * 60]
    assert results(w, "blocked") == [15 * 60] and results(w, "route revised") == [15 * 60]
    assert results(w, "collection") == [110 * 60]
    assert w.people[n].site == "Square"
    assert results(unavailable, "journey impeded") == [15 * 60]
    assert not results(unavailable, "collection") and unavailable.people[n].labor == 8
    assert not unavailable.economy.drink_credit.get(n)
    assert unavailable.people[n].directions[w.towns[0]].paths["Ford"].closed_until == DAY


def test_nearby_changed_recipient_preserves_unhanded_water() -> None:
    w = evening()
    k, n = "Effie", "Iona"
    clock.advance(w, 21 * H + 31 * 60)
    clock.begin(w, Task(actor=k, verb="move", item="Yard"))
    clock.advance(w, 22 * H)
    assert w.people[k].site == "Yard" and w.economy.drink_credit[n] == 1
    assert not w.economy.drink_credit.get(k) and w.economy.jar[n] == 1
    assert not any(e.movement and e.movement.recipient == k for e in w.events)
    w.check()


def test_unknown_unreachable_declined_and_urgent_trips_are_distinct() -> None:
    n = "Kit"
    unknown = evening()
    blocked = evening()
    quiet = evening()
    town = quiet.towns[0]
    unknown.ways[town]["Ford"].listed = False
    blocked.ways[town]["Ford"].protected = True
    quiet.ways[town]["Market"].minutes = 106
    quiet.people[n].health = 41
    urgent = quiet.model_copy(deep=True)
    urgent.people[n].thirst = 3
    for z in (unknown, blocked, quiet, urgent):
        clock.advance(z, 20 * H + 1)
        z.check()
    assert "water" not in unknown.people[n].directions[town].destinations
    assert any(e.actor == n and e.kind == "no directions" for e in unknown.events)
    assert any(e.actor == n and e.kind == "route unavailable" for e in blocked.events)
    assert not any(n in z.tasks for z in (unknown, blocked, quiet))
    assert any(
        e.actor == n and e.choice == "stay" and e.changes["go"] <= e.changes["stay"]
        for e in quiet.events
    )
    assert urgent.tasks[n].item == "Market"
    clock.advance(urgent, DAY - 1)
    assert urgent.economy.drink_credit[n] == 1


def test_discovery_requires_a_real_source_and_interruption_preserves_progress() -> None:
    w = evening()
    n = "Kit"
    clock.advance(w, 20 * H + 5 * 60)
    activities.stop(w, n, suspend=True)
    assert w.suspended[n].due == 600
    w.check()
    broken = w.model_copy(deep=True)
    broken.people[n].directions[w.towns[0]].sources.clear()
    with pytest.raises(Invalid, match="directions"):
        broken.check()
    play.enter(w, n, "")
    assert w.warned_intake == w.day and w.stopping and "water" in w.stop_reason
    play.step(w, Command(kind="action", text="resume"), disabled)
    assert w.at == 20 * H + 15 * 60 and not w.suspended
    assert n not in w.tasks and n not in w.journeys and w.people[n].site == "Market"
    assert not w.economy.drink_credit.get(n)
    w.check()


def test_direct_and_ordered_walk_use_known_legs_with_real_arrival_times() -> None:
    for kind, text, delay in (
        ("action", "walk to Ford", 0),
        ("order", "in 1 hour, go to Ford", H),
    ):
        w = dispersed()
        play.enter(w, "Kit", "")
        play.step(w, Command(kind=kind, text=text), disabled)
        if delay:
            assert w.orders
            clock.advance(w, delay + 30 * 60)
        assert w.at == delay + 30 * 60 and w.people["Kit"].site == "Ford"
        assert [e.site for e in w.events if e.actor == "Kit" and e.kind == "arrived"] == [
            "Market",
            "Ford",
        ]
        assert not w.journeys
        w.check()


def test_fractions_of_walking_effort_accumulate_across_distinct_interrupted_legs() -> None:
    w = dispersed()
    n = "Kit"
    play.enter(w, n, "")
    play.step(w, Command(kind="action", text="go to Ford"), disabled)
    assert w.people[n].on_foot == H // 2
    clock.begin(w, Task(actor=n, verb="move", item="Square"))
    clock.advance(w, w.at + 300)
    activities.stop(w, n, suspend=True)
    clock.advance(w, w.at + 600)
    activities.resume(w, n)
    clock.advance(w, w.tasks[n].due)
    assert w.people[n].on_foot == 45 * 60
    clock.begin(w, Task(actor=n, verb="move", item="Market"))
    clock.advance(w, w.tasks[n].due)
    assert w.people[n].labor == 7 and w.people[n].on_foot == 0
    w.check()


def test_a_new_sign_changes_the_destination_for_only_those_who_read_it() -> None:
    w = evening()
    n = "Kit"
    town = w.towns[0]
    w.ways[town]["Market"].directory = True
    clock.advance(w, 20 * H + 10)
    old = directions.known(w, n, "water")
    prior = w.people[n].directions[town].sources["water"]
    w.services[town]["water"] = "Inn"
    assert directions.known(w, n, "water") == old == "Ford"
    clock.advance(w, 20 * H + 15 * 60)
    assert directions.known(w, n, "water") == "Inn" and w.tasks[n].item == "Inn"
    revised = next(e for e in w.events if e.actor == n and e.kind == "route revised")
    source = w.people[n].directions[town].sources["water"]
    assert prior < source < revised.number and source in revised.causes
    clock.advance(w, 22 * H)
    assert w.economy.drink_credit[n] and any(
        e.site == "Inn" and e.actor == n and e.kind == "collection" for e in w.events
    )
    w.check()


def test_one_day_of_distributed_service_without_a_player() -> None:
    w = dispersed()
    clock.advance(w, DAY)
    served = [e for e in w.events if e.kind == "collection" and e.changes["water"]]
    assert served and all(e.site == "Ford" for e in served)
    assert all(not p.thirst for p in w.people.values())
    assert any(e.kind == "water aid" and e.site == "Square" for e in w.events)
    w.check()


def test_visit_precedes_commitment_and_a_revoked_offer_changes_the_decision() -> None:
    w = dispersed()
    n = "Bess"
    p = w.people[n]
    shop = p.town + " market"
    w.at = 6 * H - 1
    clock.advance(w, 6 * H + 1)
    assert w.tasks[n].item == "Market" and p.routine.search and not p.routine.reported
    assert n not in w.economy.days_worked and not w.economy.hiring[shop].committed
    changed = w.model_copy(deep=True)
    changed.economy.hiring[shop].revoked = True
    closed = changed.model_copy(deep=True)
    closed.economy.hiring[p.town].revoked = True
    for z in w, changed, closed:
        clock.advance(z, 6 * H + 15 * 60)
        r = z.people[n].routine
        assert r.search < r.reported < r.source
        event = next(e for e in z.events if e.number == r.source)
        assert r.reported in event.causes and event.site == "Market"
        clock.advance(z, 11 * H)
        assert z.people[n].site == "Square"
        z.check()
    assert p.routine.choice == "build" and w.economy.wages[n] > 0
    assert p.coins > changed.people[n].coins
    assert any(
        e.kind == "work" and e.actor == n and e.site == "Market" and e.changes["boards"]
        for e in w.events
    )
    # A withdrawal only binds that employer. Follow the second choice all the way to pay.
    assert changed.people[n].routine.choice == "service" and changed.economy.wages[n] == 3
    [shift] = [e for e in changed.events if e.kind == "work" and e.actor == n]
    assert shift.site == "Market" and shift.changes == {"hours": -4}
    [payment] = [e for e in changed.events if e.kind == "wage" and e.actor == n]
    [paid] = [s for s in payment.settlements if s.coins]
    assert (paid.payer, paid.coins, paid.balance) == (p.town, 3, 0)
    assert not changed.economy.hiring[shop].committed and not changed.economy.owed(shop, n)
    assert not any(e.kind == "work" and e.actor == n for e in closed.events)
    assert n not in closed.economy.wages
    assert p.coins > changed.people[n].coins > closed.people[n].coins


@pytest.mark.parametrize("share", [False, True])
def test_unknown_stock_does_not_change_a_search_but_changes_what_is_bought_and_eaten(
    tmp_path: Path,
    share: bool,
) -> None:
    n = "Ruan"
    db = Ledger(tmp_path)
    departures = []
    for line, stock in (("empty", 0), ("food", 7)):
        w = dispersed()
        p = w.people[n]
        shop = p.town + " market"
        w.at = 19 * H - 1
        accounts.consume(w, n, "food", p.inventory["food"])
        accounts.consume(w, shop, "food", w.economy.stock[shop]["food"] - stock)
        if not share:
            w.people["Alys"].traits.update(empathy=0, loyalty=0)
        db.start(line, w)
        _, leaving = db.run(line, Command(kind="advance", until=19 * H + 1))
        at_home = leaving.economy.access[n]
        assert at_home.market is None
        departures.append([(e.text, e.changes) for e in db.history(line) if e.actor == n])
        assert leaving.tasks[n].item == "Market" and leaving.people[n].coins == p.coins
        _, occupied = db.run(line, Command(kind="advance", until=20 * H + 1))
        if stock:
            assert occupied.tasks[n].verb == "provision" and occupied.tasks[n].quote
            assert any(q.topic == "drink" and q.actor == n for q in occupied.revisit)
        else:
            assert occupied.tasks[n].verb == "move"
        rev, after = db.run(line, Command(kind="advance", until=DAY))
        assert not after.people[n].thirst
        if not stock:
            # Remaining home after seeing the empty stall makes a household
            # offer possible. It still depends on the other resident.
            events = db.history(line, limit=after.serial)
            [choice] = [e for e in events if e.actor == "Alys" and e.kind == "household decision"]
            assert choice.choice == ("share" if share else "keep")
            assert sum(e.actor == n and e.kind == "market visit" for e in events) == 1
            assert bool([e for e in events if e.actor == "Alys" and e.kind == "food aid"]) == share
        if stock or share:
            assert not after.revisit
        else:
            # All earlier deferrals have closed. Only the missed meal gives
            # rise to a new appointment to try the next day's market.
            assert len(after.revisit) == 1
            planned = after.revisit[0]
            assert planned.actor == planned.person == n and planned.topic == "food"
            assert planned.appointment and planned.appointment.destination == "market"
            assert planned.due == DAY + 19 * H - 15 * 60
            review = next(e for e in db.history(line, limit=after.serial) if e.number == planned.source)
            assert review.at == DAY and after.economy.danger[n] in review.causes
        seen = after.economy.exposures[n].access
        assert seen and seen.market and seen.market.at == leaving.tasks[n].due
        assert seen.market.site == "Market" and bool(seen.market.stock) == bool(stock)
        assert after.people[n].hunger == (0 if stock or share else 3)
        assert after.economy.exposures[n].eaten == (3 if stock or share else 0)
        assert seen.given == (3 if share and not stock else 0)
        assert after.people[n].coins == p.coins - (3 if stock else 0)
        if stock:
            events = db.history(line, limit=after.serial)
            assert len(events) == after.serial and events[0].number == 1
            turns = [e for e in events if e.actor == n]
            deferred = next(e for e in turns if e.kind == "deferred")
            reviewed = next(e for e in turns if e.kind == "reconsidered")
            bought = next(e for e in turns if e.kind == "food collection")
            drink = next(e for e in turns if e.kind == "collection")
            assert deferred.at < bought.at < reviewed.at < drink.at
            assert deferred.number in reviewed.causes
            assert (bought.site, reviewed.site, drink.site) == ("Market", "Square", "Ford")
        assert db.replay(line) == rev
    assert departures[0] == departures[1]
