"""Compare unentered daily choices, pickup, shelter and actual intake."""

import pytest
from operations import complete_activity

from living_world.domain.state import DAY, H, World
from living_world.settings.coast import opening
from living_world.simulation import (
    activities,
    agenda,
    clock,
    directions,
    drinking,
    itineraries,
    production,
    sources,
    timing,
)


def stored(w: World, n: str) -> None:
    sources.collect(w, w.people[n].town, 1)
    w.economy.jar[n] = 1


@pytest.mark.parametrize(
    ("n", "shorter", "longer"),
    [("Kit", "fish", "forge"), ("Dain", "service", "weave"), ("Ned", "repair", "graze")],
)
def test_keeping_time_for_another_errand_can_change_which_paid_offer_is_taken(
    n: str, shorter: str, longer: str
) -> None:
    free = opening(42, layout="districts")
    free.people[n].labor = 6
    ready = free.model_copy(deep=True)
    stored(ready, n)
    for w, choice in ((free, shorter), (ready, longer)):
        clock.advance(w, 7 * H)
        r = w.people[n].routine
        assert r.choice == choice and {shorter, longer} <= set(r.eligible)
        assert ("drinking water" in r.conflicts.get(longer, [])) == (w is free)
        assert r.disposition == "chose" and r.chosen_by == "policy"
        clock.advance(w, DAY)
        assert w.economy.wages[n] > 0
        assert w.economy.exposures[n].drank == 1 and not w.people[n].thirst
        assert w.economy.trips.get(n, 0) == int(w is free or longer == "graze")
        assert any(e.actor == n and e.kind == "collection" for e in w.events) == (w is free)
        if w is ready:
            [drink] = [e for e in w.events if e.kind == "drink" and e.actor == n]
            assert drink.at == 5 * H + 60
            if longer == "graze":
                [use] = [e for e in w.events if e.kind == "water used" and e.actor == n]
                assert use.changes["water"] == -2 and use.at > drink.at
                assert not w.economy.jar[n]
        w.check()


def test_the_next_collection_uses_time_and_strength_left_after_every_leg() -> None:
    w = opening(42, layout="districts")
    n = "Giles"
    p = w.people[n]
    w.at = 17 * H
    p.labor = 3
    schedule = agenda.Agenda(w, n)
    here = timing.labor("site:" + p.site, 2)
    local = itineraries.estimate(w, n, [here])
    assert local.duration == 2 * H and local.effort == 2
    # A long detour can make an otherwise achievable drink or return impossible.
    trip = itineraries.estimate(w, n, [timing.labor("market", 2), itineraries.home(w, n)])
    assert trip.duration > local.duration and trip.walking > 0
    assert schedule.displaced(trip).value > schedule.displaced(local).value
    w.at = DAY - 60
    late = agenda.Agenda(w, n)
    assert [g.name for g in late.before] == ["shelter"]
    assert not late.displaced(itineraries.estimate(w, n, [])).value


def test_carrier_fills_spare_room_on_a_real_round_but_cannot_jump_a_scarce_queue() -> None:
    w = opening(42, layout="districts")
    carrier, ward = "May", "Sil"
    town = w.people[carrier].town
    scarce = w.model_copy(deep=True)
    pool = scarce.economy.land[town].resources["water"]
    production.withdraw(pool, pool.stock - 1)
    unseen = scarce.model_copy(deep=True)
    # Give the earlier visitor a reason to wait. The unobserved variant
    # has exactly the same hidden shortage but no report of it.
    home = scarce.people[carrier].site
    observed = 0
    for instance in (w, scarce, unseen):
        p = instance.people[carrier]
        p.site = instance.services[town]["water"]
        directions.learn(instance, carrier)
        if instance is not unseen:
            source = directions.inspect(instance, carrier, 0)
            if instance is scarce:
                observed = source
        complete_activity(instance, carrier, "move", home)
        assert p.site == home
        clock.advance(instance, 5 * H)
    assert observed
    assert scarce.people[carrier].on_foot == unseen.people[carrier].on_foot
    assert any(
        e.kind == "queue deferred" and observed in e.causes and e.actor == carrier
        for e in scarce.events
    )
    assert carrier in unseen.journeys and unseen.tasks[carrier].verb == "move"
    assert not directions.report(unseen, carrier, "water")
    clock.advance(unseen, 6 * H)
    report = directions.report(unseen, carrier, "water")
    assert report and report.rationed and report.service == 1
    assert not unseen.economy.drink_credit and sources.available(unseen, town) == 1
    assert not unseen.economy.trips.get(carrier) and unseen.people[carrier].site != home
    unseen.check()
    assert not scarce.economy.drink_credit and carrier not in scarce.journeys
    assert sources.available(scarce, town) == 1
    draw, offer, _ = w.journeys[carrier].stops
    assert draw.task and offer.task and draw.seconds == H and offer.seconds == 60
    assert set(draw.task.clients) == {ward, carrier}
    assert not w.economy.drink_credit
    clock.advance(w, 8 * H)
    assert w.economy.delivered_by[ward] == w.economy.delivered_by[carrier] == carrier
    assert w.economy.trips[carrier] == 1 and w.economy.consumed_water == 2
    assert not w.economy.jar[carrier]
    w.check()
    scarce.check()


def test_cancelled_drink_does_not_count_at_midnight_and_the_measure_remains_available() -> None:
    w = opening()
    n = "Jon"
    stored(w, n)
    w.at = DAY - 120
    drinking.distribute(w, w.people[n].town, [n], {}, submit=clock.begin)
    clock.advance(w, w.at + 59)
    assert w.tasks[n].verb == "drink" and not sources.stored(w, n)
    activities.stop(w, n)
    assert sources.stored(w, n) == n
    clock.advance(w, DAY)
    assert w.people[n].thirst == 1 and not w.economy.exposures[n].drank
    assert w.economy.jar[n] == 1 and not w.economy.consumed_water
    # The missed day prompted a fresh choice. Only tomorrow will benefit.
    assert w.tasks[n].verb == "drink" and w.tasks[n].due == DAY + 60
    clock.advance(w, DAY + 60)
    assert w.economy.drink_credit[n] == 1 and not w.economy.jar[n] and w.people[n].thirst == 1
    w.check()


@pytest.mark.parametrize("change", ["same", "relocated", "tomorrow"])
def test_an_observed_queue_belongs_to_one_place_and_day(change: str) -> None:
    w = opening(42, False, layout="districts")
    n = "Jon"
    p = w.people[n]
    town = p.town
    home = p.site
    p.site = w.services[town]["water"]
    pool = w.economy.land[town].resources["water"]
    production.withdraw(pool, pool.stock - 1)
    directions.learn(w, n)
    observed = directions.inspect(w, n, 0)
    complete_activity(w, n, "move", home)
    if change == "tomorrow":
        # Replenishment and the old queue are both observed on the ordinary clock.
        clock.advance(w, DAY)
        assert pool.stock > 1
    else:
        pool.stock += 100
        pool.recovered += 100
        if change == "relocated":
            w.services[town]["water"] = "Mill"
    p.thirst = 1
    morning = w.day * DAY + 5 * H
    clock.advance(w, morning)
    if change == "same":
        assert n not in w.journeys
        assert any(
            e.kind == "queue deferred" and e.actor == n and observed in e.causes for e in w.events
        )
        assert not w.economy.drink_credit.get(n)
    else:
        assert w.tasks[n].verb == "move"
        assert w.tasks[n].item == w.services[town]["water"]
        clock.advance(w, morning + 2 * H)
        new = directions.current_service(w, n, "water")
        assert new and new.source > observed and new.service and not new.rationed
        assert w.economy.drink_credit[n] == 1 and not w.people[n].inventory.get("water")
    w.check()
