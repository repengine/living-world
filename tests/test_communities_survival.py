"""Counterexamples from the adaptation audit. All interventions are explicit."""

import pytest
from operations import complete_activity, serve

from living_world.domain import accounts
from living_world.domain.presence import can_work
from living_world.domain.state import DAY, H, Invalid, Task, World
from living_world.settings.coast import opening
from living_world.simulation import (
    activities,
    appeals,
    clock,
    custody,
    drinking,
    economy,
    livelihoods,
    politics,
    procurement,
    production,
    provision,
    survival,
    water,
)

T = "Greyhaven"
SHOP = T + " market"


def act(w: World, n: str, verb: str, item: str = "", target: str = "", units: int = 1) -> None:
    assert complete_activity(w, n, verb, item, target, units)


def spring(w: World, qty: int) -> None:
    source = w.economy.land[T].resources["water"]
    if source.stock > qty:
        production.withdraw(source, source.stock - qty)
    elif qty > source.stock:
        source.recovered += qty - source.stock
        source.stock = qty
    source.growth = 0


def next_day(w: World) -> None:
    # Isolate the one-hour trip between the morning and midday shift boundaries.
    # No merchant loading shifts may span the omitted overnight period.
    w.economy.markets[T].suspended = True
    assert not w.tasks
    w.at = w.day * DAY + 8 * H
    for p in w.people.values():
        if p.alive:
            p.labor = 8
    drinking.rounds(w, True, submit=clock.begin)
    if w.tasks:
        clock.advance(w, max(t.due for t in w.tasks.values()))
    serve(w, w.living())
    w.at = (w.day + 1) * DAY
    economy.daily(w, submit=clock.begin)
    w.check()


@pytest.mark.parametrize(
    ("food", "drink", "kind"), [(True, False, "water"), (False, True, "food"), (False, False, "mixed")]
)
def test_exposure_illness_and_last_harm(food: bool, drink: bool, kind: str) -> None:
    w = opening(42, False)
    n = "Jon"
    p = w.people[n]
    w.player = n
    e = w.economy
    spring(w, 20 if drink else 0)
    p.health = 8
    p.sick_until = 5
    p.illness_source = w.emit(n, "illness", "Fever.")
    for _ in range(2):
        w.at += DAY
        if food:
            w.provisions = True
            act(w, "Vera", "feed", "food", n, units=3)
            assert e.eaten[n] == 3
            w.provisions = False
        if drink:
            p.health = 16
            act(w, n, "carry", "water")
            act(w, n, "drink")
            p.health = 8
        provision.nourish(w, n)
        if w.day == 1:
            assert p.alive and p.health == 8
            assert (n in e.danger) == (not food)
            assert (n in e.dehydrated) == (not drink)
    assert not p.alive and e.deaths_by_cause == {kind: 1}
    record = e.exposures[n]
    assert record.ill and record.source == e.injury[n]
    assert record.missed == (0 if food else 3)
    assert record.missed_drinks == int(not drink)
    assert p.illness_source in w.events[record.source - 1].causes
    assert e.injury[n] in next(x.causes for x in w.events if x.kind == "death")
    assert e.rollups["person:Jon"].missed == e.missed_meals
    assert e.rollups["home:South farm"].missed_drinks == e.missed_drinks
    w.check()


def test_fed_dry_then_hungry_no_dry_cross_recovery() -> None:
    w = opening(42, False)
    n = "Jon"
    p = w.people[n]
    e = w.economy
    spring(w, 0)
    for day in (1, 2):
        w.at = day * DAY
        serve(w, [n])
        provision.nourish(w, n)
    assert (p.hunger, p.thirst, p.health) == (0, 2, 90)
    assert e.required_meals == 6 and not e.missed_meals and e.missed_drinks == 2
    assert e.exposures[n].limits == ["empty source"]
    provision.fatigue(w, n)
    assert p.labor < 8 and e.work_lost[n] > 0
    spring(w, 10)
    w.player = n
    for day in (3, 4):
        w.at = day * DAY
        act(w, n, "carry", "water")
        act(w, n, "drink")
        provision.nourish(w, n)
    assert p.hunger == 6 and p.thirst == 0
    assert n in e.danger and n not in e.dehydrated
    w.routines = True
    for day in (5, 6, 7):
        w.at = day * DAY + 8 * H
        p.labor = 8
        drinking.distribute(w, T, [n], {}, submit=clock.begin)
        w.stopping = 0
        clock.advance(w, w.at + H)
        serve(w, [n])
        provision.nourish(w, n)
    assert n not in e.danger and p.health > 84
    w.check()


def test_water_priority_precedes_hired_work_and_expires() -> None:
    w = opening(42, False)
    economy.endow(w, "Jon", 20, {"grain": 3, "fuel": 1})
    act(w, "Jon", "hire", "hearth", "Vera", 8)
    w.player = "Ada"
    w.routines = True
    # Set the spring on the actual contracted day. Both histories consumed
    # and produced identically until the reserve is announced.
    while w.at < DAY:
        w.stopping = 0
        clock.advance(w, DAY)
    spring(w, 30)
    reserved = w.model_copy(deep=True)
    politics.reserve(reserved, "Ada", True)
    reserved.economy.water_until[T] = 2
    for copy in w, reserved:
        while copy.at < 2 * DAY:
            copy.stopping = 0
            clock.advance(copy, 2 * DAY)
            if copy is reserved and copy.at < 2 * DAY:
                assert water.priority(copy, T)
        copy.check()
    assert reserved.economy.missed_drinks == 0
    assert w.economy.missed_drinks > 0 and w.economy.work["hearth"] > 0
    assert reserved.economy.denied_work[T + " limited hearth"]
    assert any(x.kind == "lapsed contract" for x in reserved.events)
    assert not water.priority(reserved, T)
    assert "water " + T not in reserved.civic.service


def test_equal_claims_rotate_after_last_draw_not_one_name_per_day() -> None:
    w = opening(42, False)
    politics.reserve(w, "Ada", True)
    for n in w.living():
        economy.endow(w, n, 0, {"food": 25})
    other = w.model_copy(deep=True)
    other.people = dict(reversed(list(other.people.items())))
    for copy in (w, other):
        for _ in range(7):
            spring(copy, 15)
            next_day(copy)
        e = copy.economy
        assert e.missed_meals == 0
        assert e.missed_drinks == 105
        assert e.rollups["town:" + T].days == 210
        assert all(3 <= e.rollups["person:" + n].drank <= 4 for n in copy.living())
        assert all(p.health == 100 for p in copy.people.values())
    assert w.economy.rollups == other.economy.rollups


def test_sick_person_needs_a_real_carrier_or_a_full_jar() -> None:
    w = opening()
    n = "Jon"
    p = w.people[n]
    p.bonds = {}
    p.health = 12
    p.labor = 0
    p.sick_until = 2
    spring(w, 1)
    unsupported = w.model_copy(deep=True)
    supported = w.model_copy(deep=True)
    economy.endow(unsupported, n, 500, {})
    economy.transfer(supported, n, "outside", "coins", supported.people[n].coins)
    refused = w.model_copy(deep=True)
    refused.economy.donate["Vera"] = False
    refused.people["Vera"].bonds.clear()
    supported.economy.donate["Vera"] = True
    for branch, household in [(unsupported, [n]), (refused, [n, "Vera"]), (supported, [n, "Vera"])]:
        drinking.distribute(branch, T, [n], {p.home: household}, submit=clock.begin)
        assert not branch.economy.drink_credit
        clock.advance(branch, H)
        if branch is supported:
            assert branch.economy.delivered_by[n] == "Vera" and branch.people["Vera"].labor == 7
        assert branch.tasks[n].verb == "attend"
        clock.advance(branch, branch.tasks[n].due)
        serve(branch, [n])
        assert branch.economy.eaten[n] == 3 and n not in branch.tasks
        provision.nourish(branch, n)
    assert unsupported.economy.exposures[n].wealth == "week"
    assert supported.economy.exposures[n].wealth == "short"
    assert unsupported.economy.exposures[n].limits == ["no able carrier"]
    assert refused.economy.exposures[n].limits == ["no willing carrier"]
    assert supported.economy.exposures[n].drank == 1
    assert supported.people["Vera"].labor == 6
    nurse, meal = [e for e in supported.events if e.actor == "Vera" and e.kind in {"care", "meal"}]
    assert nurse.resolution and nurse.resolution.attended == {n: H}
    assert meal.resolution and meal.resolution.attended == {n: 900} and meal.at == 2 * H + 900
    assert supported.economy.land[T].resources["water"].stock == 0
    act(w, "Vera", "carry", "water", n)
    assert not water.available(w, T) and w.economy.jar[n] == 1
    drinking.distribute(w, T, [n], {}, submit=clock.begin)
    assert w.tasks[n].verb == "attend" and any(q.person == n for q in w.revisit)
    clock.advance(w, w.tasks[n].due)
    assert w.tasks[n].verb == "drink" and not w.economy.drink_credit.get(n)
    clock.advance(w, w.at + 60)
    provision.nourish(w, n)
    assert not p.thirst and w.economy.jar[n] == 0
    w.check()


def test_no_teleporting_household_aid_and_no_drink_from_origin_in_transit() -> None:
    w = opening()
    p = w.people["Vera"]
    p.town = "Alderwick"
    p.labor = 0
    economy.transfer(w, "Vera", "outside", "coins", p.coins)
    economy.consume(w, "Vera", "food", p.inventory["food"])
    before = w.people["Jon"].inventory.copy()
    # There is a market at this address in the destination town. Only that
    # market may fulfill a local request. The original pantry is inaccessible.
    other = p.town + " market"
    old = accounts.available(w, other, "food")
    act(w, "Vera", "claim", "food", units=2)
    assert p.inventory["food"] == 2 and accounts.available(w, other, "food") == old - 2
    assert w.people["Jon"].inventory == before
    with pytest.raises(Invalid):
        act(w, "Jon", "carry", "water", "Vera")
    w.at = 20 * H
    spring(w, 2)
    clock.travel(w, "Jon", "Alderwick")
    assert not w.economy.eaten.get("Jon")
    clock.advance(w, w.at + 900)
    assert water.available(w, T) == 2 and w.economy.eaten["Jon"] == 1
    provision.nourish(w, "Jon")
    assert water.available(w, T) == 2 and w.economy.exposures["Jon"].traveler
    assert w.economy.exposures["Jon"].drank == 0
    w.check()


def test_no_cook_or_fuel_no_ready_meals_even_with_a_grain_reserve() -> None:
    w = opening()
    key = T + " seed"
    economy.transfer(w, SHOP, key, "grain", 100)
    stock = w.economy.stock[SHOP]
    for item in ("food", "flour", "fuel"):
        economy.consume(w, SHOP, item, stock[item])
    n = "Alys"
    p = w.people[n]
    p.labor = 0
    summary = survival.stocktake(w, T, [n])
    assert summary.ready == 0 and summary.grain and summary.seed == 100
    assert {"no workers", "no cook", "no fuel", "no miller"} <= set(summary.limits)
    p.labor = 2
    economy.endow(w, SHOP, 0, {"fuel": 1})
    estimate = survival.stocktake(w, T, [n])
    assert estimate.processable == 6
    livelihoods.workday(w, T, [n], submit=clock.begin)
    assert w.tasks[n].item == "hearth" and not stock.get("food")
    clock.advance(w, 2 * H)
    assert stock["food"] == 6 and p.labor == 0
    assert w.economy.stock[key]["grain"] == 100
    w.check()


def test_well_requires_access_survey_time_materials_and_recharge() -> None:
    w = opening()
    n = "Jon"
    act(w, n, "prospect", "well")
    e = w.economy
    key = T + " well"
    works = e.projects[key]
    assert works.remaining == 6 and works.flow == 10 and works.site == "Jon plot"
    with pytest.raises(Invalid):
        act(w, n, "build", "well")
    economy.endow(w, n, 0, {"boards": 6})
    spring(w, 0)
    control = w.model_copy(deep=True)
    for day in range(1, 7):
        w.at = day * DAY
        w.people[n].labor = 8
        act(w, n, "build", "well")
        assert w.people[n].labor == 6 and not water.available(w, T)
        with pytest.raises(Invalid):
            act(w, n, "build", "well")
    assert e.work["well"] == 12 and e.consumed["boards"] == 6
    ground = e.land[T].resources["groundwater"]
    production.withdraw(ground, ground.stock - 12)
    w.at += DAY
    water.renewable(w, T)
    control.at = w.at
    act(control, n, "build", "well")
    assert control.economy.projects[key].remaining == 5
    water.renewable(control, T)
    assert water.available(w, T) == 10 and not water.available(control, T)
    act(w, n, "carry", "water", units=3)
    assert water.available(w, T) == 7
    w.at += DAY
    water.renewable(w, T)
    assert not ground.stock and water.available(w, T) == 9
    assert "well" in water.water_view(w, n)
    w.check()
    poor = opening(43)
    act(poor, n, "prospect", "well")
    assert poor.economy.projects[key].flow == 3
    failed = opening(40)
    act(failed, n, "prospect", "well")
    assert key not in failed.economy.projects
    with pytest.raises(Invalid):
        act(w, "Mira", "prospect", "well")
    works.drawn += 1
    with pytest.raises(Invalid, match="collection project"):
        w.check()


def test_cistern_harvests_only_rain_and_eventually_needs_repair() -> None:
    w = opening()
    n = "Vera"
    e = w.economy
    spring(w, 0)
    economy.endow(w, n, 0, {"boards": 3, "parts": 1})
    # Three separate construction days. Isolate the weather controls from natural rainfall.
    for day in range(3):
        assert not w.tasks
        w.at = day * DAY + 6 * H
        act(w, n, "build", "cistern")
        assert w.at == day * DAY + 8 * H
        if day < 2:
            with pytest.raises(Invalid, match="unavailable"):
                act(w, n, "build", "cistern")
    job = e.projects[T + " cistern"]
    water.renewable(w, T)
    assert not water.available(w, T)
    w.weather[T] = "rain"
    job.condition = 1
    water.renewable(w, T)
    assert water.available(w, T) == 24 and job.condition == 0
    water.renewable(w, T)
    assert water.available(w, T) == 24
    act(w, n, "repair", "cistern")
    assert job.condition and w.people[n].labor == 0
    w.weather[T] = "dry"
    water.renewable(w, T)
    assert water.available(w, T) == 23 and job.lost == 1
    w.check()


def test_storage_and_roof_losses_follow_the_material_balance() -> None:
    from living_world.simulation import shelter

    w = opening()
    n = "Vera"
    e = w.economy
    for item in ("food", "grain"):
        with pytest.raises(Invalid):
            act(w, n, "carry", item)
    with pytest.raises(Invalid):
        act(w, n, "carry", "water", units=4)
    with pytest.raises(Invalid):
        act(w, n, "drink")
    act(w, n, "carry", "water", units=3)
    with pytest.raises(Invalid):
        act(w, n, "carry", "water")
    with pytest.raises(Invalid):
        act(w, n, "drink", units=2)
    act(w, n, "carry", "water", "home", 3)
    assert e.cisterns["South farm"] == 3 and e.jar[n] == 0
    assert "drink" in water.water_options(w, n)
    act(w, n, "drink")
    assert e.cisterns["South farm"] == 2
    w.player = n
    w.weather[T] = "rain"
    e.assets["South farm roof"].condition = 0
    shelter.weather(w, {"South farm": [n]})
    assert e.cisterns["South farm"] == 1 and e.spilled == 1
    w.check()
    e.cisterns["South farm"] += 1
    with pytest.raises(Invalid, match="drinking stores"):
        w.check()


def test_conservation_prevents_irrigation_and_improvised_cooking_uses_flour() -> None:
    w = opening()
    n = "Jon"
    e = w.economy
    plot = e.fields[n + " plot"]
    plot.sown = plot.strips
    spring(w, 20)
    with pytest.raises(Invalid):
        act(w, n, "conserve", "grain")
    act(w, n, "conserve")
    assert production.produce(w, n, "till", SHOP, requested=n + " plot") == 0
    assert water.available(w, T) == 20
    act(w, n, "conserve")
    assert production.produce(w, n, "till", SHOP, requested=n + " plot") > 0
    assert water.available(w, T) == 18 and plot.growth
    politics.reserve(w, "Ada", True)
    w.at += DAY
    assert production.produce(w, n, "till", SHOP, requested=n + " plot") == 0
    politics.reserve(w, "Ada", False)
    p = w.people["Alys"]
    p.home = ""
    p.labor = 2
    economy.transfer(w, p.name, "outside", "coins", p.coins)
    economy.consume(w, p.name, "food", p.inventory["food"])
    economy.consume(w, SHOP, "food", e.stock[SHOP]["food"])
    economy.endow(w, p.name, 0, {"flour": 1, "straw": 2})
    from living_world.simulation import meals

    assert meals.prepare(w, p.name, submit=clock.begin)
    assert w.tasks[p.name].due == w.at + 2 * H and not p.inventory.get("food")
    clock.advance(w, w.tasks[p.name].due)
    assert p.inventory["food"] == 3 and p.labor == 0 and not p.inventory["straw"]
    w.check()


def test_resumed_record_matches_continuous_advances_and_counts_people_once() -> None:
    initial = opening()
    continuous = initial.model_copy(deep=True)
    clock.advance(continuous, 6 * DAY)
    for day in range(1, 7):
        clock.advance(initial, day * DAY)
        initial = World.model_validate_json(initial.model_dump_json())
    assert initial.model_dump() == continuous.model_dump()
    e = continuous.economy
    assert e.ration_days == sum(t.days for k, t in e.rollups.items() if k.startswith("town:"))
    assert e.required_meals == sum(t.required for k, t in e.rollups.items() if k.startswith("wealth:"))
    assert (
        sum(t.missed_drinks for k, t in e.rollups.items() if k.startswith("home:")) == e.missed_drinks
    )


def test_policy_builds_and_retains_supplies_for_second_drought() -> None:
    """Imposed weather and source stock only. The policies must find sites and materials."""
    w = opening(42, False)
    spring(w, 1)
    e = w.economy
    source = e.land[T].resources["water"]
    source.growth = 20
    clock.advance(w, 25 * DAY)
    assert len(w.living()) == 30 and not e.hunger_deaths and e.work["roast"] > 0
    assert e.missed_meals < e.required_meals // 20
    # Only one drink on the first day. A later replenishment cannot be backdated.
    assert 29 <= e.missed_drinks < e.drink_days // 5
    well, cistern = (e.projects[T + " " + kind] for kind in ("well", "cistern"))
    assert well.remaining == cistern.remaining == 0
    assert well.drawn > 0 and cistern.drawn > 0 and well.maintainers and cistern.maintainers
    assert e.work["well"] == 12 and e.work["cistern"] == 6
    source.growth = 175
    clock.advance(w, 33 * DAY)
    assert cistern.stored > 0 and well.stored > 0
    spent = well.drawn + cistern.drawn
    meals = e.missed_meals
    initial_fish = accounts.totals(w)["fish"]
    already_caught = e.produced["fish"]
    already_spoiled = e.spoiled.get("fish", 0)
    already_used = e.consumed["fish"]
    lost = World.model_validate_json(w.model_dump_json())
    for works in lost.economy.projects.values():
        works.condition = 0
        works.lost += works.stored
        works.stored = 0
    depleted = []
    for branch in w, lost:
        spring(branch, 0)
        coast = World.model_validate_json(branch.model_dump_json())
        fish = coast.economy.land[T].resources["fish"]
        production.withdraw(fish, fish.stock)
        fish.growth = 0
        depleted.append(coast)
        clock.advance(branch, 36 * DAY)
        branch.check()
    assert well.drawn + cistern.drawn > spent
    assert lost.economy.missed_drinks > e.missed_drinks
    # Stored food and dry preparation can bridge the first days after the water fails.
    assert lost.economy.work.get("roast", 0) > e.work.get("roast", 0)
    assert lost.economy.work.get("bake", 0) < e.work.get("bake", 0)
    for branch in w, lost:
        clock.advance(branch, 37 * DAY)
        branch.check()
    # The loss no longer costs meals while fresh catches can replace most of
    # the prepared reserve. Require actual inputs, output and intake.
    assert lost.economy.missed_meals == e.missed_meals == meals
    assert 0 < accounts.totals(lost)["food"] < accounts.totals(w)["food"]
    roasting = [ev for ev in lost.events if ev.kind == "work" and ev.skill == "roast"]
    fish_used = -sum(ev.changes["fish"] for ev in roasting)
    assert fish_used > initial_fish
    assert sum(ev.changes["food"] for ev in roasting) == 2 * fish_used
    assert all(ev.changes["fuel"] < 0 for ev in roasting)
    catches = sum(ev.changes["fish"] for ev in lost.events if ev.kind == "work" and ev.skill == "fish")
    assert catches == lost.economy.produced["fish"] - already_caught > 0
    spoiled = lost.economy.spoiled.get("fish", 0) - already_spoiled
    assert lost.economy.consumed["fish"] - already_used == fish_used
    assert initial_fish + catches == fish_used + spoiled + accounts.totals(lost).get("fish", 0)
    for branch in (w, lost):
        served = [ev for ev in branch.events if ev.at > 36 * DAY and ev.kind == "meal"]
        assert {ev.actor for ev in served} == set(branch.living())
        assert -sum(ev.changes["food"] for ev in served) == 90

    # Same day and starting stores. Leave the fish on hand alone and prevent a
    # new catch. Can water-dependent cooking still protect the next four days?
    intact, damaged = depleted
    for branch in depleted:
        clock.advance(branch, 37 * DAY)
        branch.check()
        assert not any(ev.kind == "work" and ev.skill == "fish" for ev in branch.events)
    assert intact.economy.missed_meals == meals
    assert damaged.economy.missed_meals > intact.economy.missed_meals
    assert damaged.economy.missed_drinks > intact.economy.missed_drinks
    assert damaged.economy.work["bake"] < intact.economy.work["bake"]
    assert damaged.economy.work["roast"] < lost.economy.work["roast"]
    assert not accounts.totals(damaged).get("food")


def test_claim_sources_reconcile_mixed_day_and_changing_capacity() -> None:
    w = opening()
    e = w.economy
    n = "Alys"
    p = w.people[n]
    p.labor = 0
    p.home = ""
    economy.transfer(w, n, "outside", "coins", p.coins)
    economy.consume(w, n, "food", p.inventory["food"])
    economy.consume(w, SHOP, "food", e.stock[SHOP]["food"])
    spring(w, 0)
    w.blocked["road"] = 3
    e.before_meals[T] = survival.stocktake(w, T, [n])
    procurement.rounds(w, submit=clock.begin)
    provision.nourish(w, n)
    row = e.exposures[n]
    assert row.missed == 3 and row.missed_drinks == 1 and row.source
    assert row.limits[0] == "empty ready stores"
    assert {"unable to work", "unaffordable", "empty source", "route restricted", "no workers"} <= set(
        row.limits
    )
    assert e.rollups["wealth:short"].days == 1
    w.check()


def test_absent_titleholder_must_collect_rent_at_the_producing_town() -> None:
    w = opening()
    e = w.economy
    n = "Jon"
    w.people[n].town = "Alderwick"
    field = e.fields["Jon plot"]
    e.cultivate[n] = True
    field.sown = field.strips
    w.at = 190 * DAY
    assert production.produce(w, "Vera", "till", SHOP, requested="Jon plot") > 0
    held = next(k for k, record in w.society.deposits.items() if record.owner == n)
    assert e.stock[held]["grain"] == field.previous // 20
    assert custody.rent_account(w, T, "Vera", n) == held
    assert w.society.deposits[held].town == T
    assert not w.people[n].inventory.get("grain")
    assert e.stock[T + " seed"]["grain"] == field.strips * 3
    w.check()


def test_single_and_bulk_hauling_respect_other_drinking_claims() -> None:
    w = opening(42, False)
    spring(w, 30)
    politics.reserve(w, "Ada", True)
    n = "Jon"
    with pytest.raises(Invalid, match="resident"):
        act(w, n, "carry", "water", units=2)
    assert water.available(w, T) == 30 and w.people[n].labor == 8
    act(w, n, "carry", "water")
    assert "carry water" not in water.water_options(w, n)
    with pytest.raises(Invalid, match="resident"):
        act(w, n, "carry", "water")
    assert water.available(w, T) == 29 and w.people[n].labor == 7
    assert w.economy.water_used == {T + " drink": 1}
    w.check()
    moved = w.model_copy(deep=True)
    act(moved, n, "carry", "water", "home")
    count = sum(p.home == moved.people[n].home for p in moved.people.values())
    for _ in range(count - 1):
        act(moved, n, "carry", "water", "home")
    with pytest.raises(Invalid, match="resident"):
        act(moved, n, "carry", "water", "home")
    moved.check()
    act(w, n, "drink")
    with pytest.raises(Invalid, match="resident"):
        act(w, n, "carry", "water")
    spring(w, 30)
    act(w, n, "carry", "water")
    w.check()
    w.economy.water_used[T + " bake"] = w.economy.land[T].resources["water"].drawn
    with pytest.raises(Invalid, match="exceeds withdrawals"):
        w.check()


def test_names_and_lookup_order_do_not_break_ties_for_each_drink() -> None:
    # Isolate enough able residents that no relationships are required for this test.
    w = opening(42, False)
    renamed = w.model_copy(deep=True)
    names = [n for n in w.living() if can_work(w, n)]
    renamed.people = {
        alias: renamed.people[old].model_copy(update={"name": alias})
        for old, alias in zip(names, reversed(names), strict=True)
    }
    for day in range(7):
        results = []
        for branch in (w, renamed):
            branch.at = day * DAY + 8 * H
            branch.economy.drink_credit.clear()
            spring(branch, 13)
            order = names if branch is w else list(reversed(names))
            drinking.distribute(branch, T, order, {}, submit=clock.begin)
            clock.advance(branch, branch.at + H)
            results.append([branch.people[k].claim_order for k in branch.economy.drink_credit])
        assert len(results[0]) == 13 and results[0] == results[1]


def test_stored_water_at_home_and_food_count_independently_of_spring() -> None:
    w = opening(42, False)
    pending = sorted(w.living(), key=lambda k: can_work(w, k))
    while pending:
        for n in pending.copy():
            actor = n if w.people[n].age >= 12 else w.people[n].guardian
            if actor in w.tasks or n in w.tasks:
                continue
            clock.begin(w, Task(actor=actor, verb="carry", item="water", target=n))
            pending.remove(n)
        assert any(t.verb == "carry" for t in w.tasks.values())
        clock.advance(w, w.at + H)
    assert all(w.economy.jar[n] == 1 for n in w.living())
    spring(w, 0)
    next_day(w)
    e = w.economy
    assert e.consumed_water == len(w.living()) == e.drink_days == 30
    assert not e.missed_drinks and not e.missed_meals
    next_day(w)
    assert w.economy.missed_drinks == 30 and not e.missed_meals
    assert not e.danger and len(e.dehydrated) == 30
    assert e.consumed_water == 30
    w.check()


def test_one_free_hour_fills_one_jar_for_a_carer_and_two_dependents() -> None:
    w = opening()
    n = "Vera"
    home = w.people[n].home
    w.people[n].labor = 1
    names = [n, "Jon", "Mira", "Hale"]
    for k in names[1:]:
        p = w.people[k]
        p.guardian, p.home, p.labor, p.bonds = n, home, 0, {}
    spring(w, 4)
    drinking.distribute(w, T, names, {home: names}, submit=clock.begin)
    assert not w.economy.drink_credit and w.tasks[n].due == H
    clock.advance(w, H)
    assert len(w.economy.drink_credit) == 3
    assert w.economy.work["water"] == w.economy.trips[n] == 1
    assert not w.people[n].labor and water.available(w, T) == 1
    assert len(w.economy.water_limits) == 1


def test_a_claim_in_the_queue_excludes_competing_draw_until_interruption() -> None:
    w = opening(42, False)
    spring(w, 1)
    source = w.economy.land[T].resources["water"]
    initial = source.drawn
    drinking.distribute(w, T, ["Mira"], {}, submit=clock.begin)
    assert w.tasks["Mira"].water and w.tasks["Mira"].water.draw == 1
    assert not water.available(w, T) and source.stock == 1
    assert not production.process_water(w, T, "hearth", 1)
    other = Task(actor="Vera", verb="carry", item="water")
    with pytest.raises(Invalid):
        clock.begin(w, other)
    w.check()
    broken = w.model_copy(deep=True)
    broken.tasks["Mira"].water = None
    with pytest.raises(Invalid, match="load"):
        broken.check()
    clock.advance(w, H - 1)
    activities.stop(w, "Mira", suspend=True)
    assert water.available(w, T) == 1 and not w.economy.drink_credit
    clock.begin(w, other)
    with pytest.raises(Invalid):
        activities.resume(w, "Mira")
    clock.advance(w, other.due)
    assert source.drawn - initial == w.economy.jar["Vera"] == 1 and not water.available(w, T)
    assert w.people["Vera"].labor == 7 and not w.economy.drink_credit.get("Mira")
    w.check()


@pytest.mark.parametrize("requested", [True, False])
def test_delivering_a_filled_jar_is_a_handoff_not_a_second_trip(requested: bool) -> None:
    w = opening(42, False)
    spring(w, 1)
    n, k = "Mira", "Jon"
    clock.begin(w, Task(actor=n, verb="carry", item="water"))
    clock.advance(w, H)
    assert not water.available(w, T) and w.economy.jar[n] == 1
    if requested:
        appeals.open_request(w, k, "water", 1, n, submit=clock.begin)
    w.people[n].labor = 0
    t = Task(actor=n, verb="answer" if requested else "carry", item="water", target=k)
    clock.begin(w, t)
    assert t.due == H + 60 and t.water and t.water.shared == 1 and not t.water.draw
    assert not water.stored(w, n)
    clock.advance(w, t.due - 1)
    assert not w.economy.jar.get(k)
    remote = w.model_copy(deep=True)
    remote.people[k].site = "Harbor"
    for z in w, remote:
        clock.advance(z, t.due)
        assert z.economy.trips[n] == 1 and z.economy.work["water"] == 1
        assert z.economy.jar.get(k, 0) == int(z is w)
        assert z.economy.jar[n] == int(z is remote)
        assert not z.people[n].labor
        assert (k in z.appeals) == (requested and z is remote)
        z.check()


def test_a_shared_round_keeps_other_deliveries_when_one_recipient_leaves() -> None:
    w = opening(42, False)
    spring(w, 2)
    n, k = "Vera", "Pip"
    ward = w.people[k]
    assert ward.guardian == n
    ward.labor = 0
    drinking.distribute(w, T, [n, k], {}, submit=clock.begin)
    task = w.tasks[n]
    assert task.verb == "fetch" and set(task.clients) == {n, k}
    clock.advance(w, H // 2)
    clock.begin(w, Task(actor=k, verb="move", item="Harbor"))
    clock.advance(w, H)
    assert w.economy.drink_credit.get(n) == 1
    assert not w.economy.drink_credit.get(k) and ward.site == "Harbor"
    assert water.available(w, T) == 1 and w.economy.delivered_by == {n: n}
    ev = next(e for e in w.events if e.kind == "collection" and e.actor == n)
    assert ev.resolution and ev.resolution.elapsed == H and ev.resolution.attempt == task.cause
    assert ev.changes == {"hours": -1, "water": 1, "missed": 1}
    assert not w.counters.get("water aid")
    w.check()
