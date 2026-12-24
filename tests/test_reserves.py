"""Unextracted stock backs current commitments, including interruptions and weather."""

from pathlib import Path

import pytest
from operations import complete_activity

from living_world.application.journal import Ledger
from living_world.domain import Invalid, accounts
from living_world.domain.resources import Waterworks
from living_world.domain.state import DAY, Command, H, Task, World
from living_world.settings.coast import opening
from living_world.simulation import (
    activities,
    clock,
    directions,
    production,
    surveys,
    water,
)

T = "Greyhaven"


def leave(w: World, resource: str, units: int) -> None:
    source = w.economy.land[T].resources[resource]
    source.growth = 0
    production.withdraw(source, source.stock - units)


def test_the_second_person_cannot_commit_the_same_unmined_ore(tmp_path: Path) -> None:
    w = opening()
    leave(w, "ore", 2)
    first, second = "Bess", "Ruan"
    clock.begin(w, Task(actor=first, verb="work", item="mine", work_for="private"))
    assert accounts.unclaimed(w, T, "ore") == 0
    assert w.economy.land[T].resources["ore"].stock == 2
    db = Ledger(tmp_path)
    db.start("work", w)
    db.enter("work", "rival", actor=second)
    _, rival = db.run("rival", Command(kind="action", text="work private mine"))
    assert rival.at == 0 and rival.events[-1].kind == "blocked" and second not in rival.tasks
    assert rival.people[second].labor == 8
    db.enter("work", "pause", actor=first)
    _, paused = db.run("pause", Command(kind="action", text="interrupt"))
    assert accounts.unclaimed(paused, T, "ore") == 2
    clock.begin(paused, Task(actor=second, verb="work", item="mine", work_for="private"))
    with pytest.raises(Invalid, match="natural supplies"):
        activities.resume(paused, first)
    clock.advance(paused, paused.tasks[second].due)
    assert paused.people[second].inventory["ore"] == 2 and not paused.people[first].inventory.get("ore")
    assert not paused.economy.land[T].resources["ore"].stock
    paused.check()
    assert db.replay("pause") == 2 and db.replay("rival") == 2
    invalid = w.model_copy(deep=True)
    batch = invalid.tasks[first].batch
    assert batch
    batch.raw["ore"] += 1
    with pytest.raises(Invalid, match="natural reserve"):
        invalid.check()


def fieldwork(w: World) -> Task:
    plot = w.economy.fields["Jon plot"]
    plot.sown = plot.strips
    clock.begin(w, Task(actor="Jon", verb="work", item="till", target="Jon plot"))
    t = w.tasks["Jon"]
    assert t.batch and t.batch.stage == "tend"
    return t


def test_a_kitchen_and_a_field_compete_for_water_but_only_one_can_use_the_cistern() -> None:
    w = opening()
    leave(w, "water", 2)
    farm = fieldwork(w)
    assert not water.available(w, T)
    assert not accounts.spring_water(w, T)
    with pytest.raises(Invalid, match="drink"):
        clock.begin(w, Task(actor="Bess", verb="carry", item="water"))
    works = Waterworks(
        site="Square",
        town=T,
        owner="Jon",
        flow=1,
        remaining=0,
        condition=2,
        source=0,
        stored=1,
        captured=1,
    )
    w.economy.projects[T + " cistern"] = works
    accounts.endow(w, "Ruan", 0, {"grain": 1, "fuel": 1})
    clock.begin(w, Task(actor="Ruan", verb="work", item="hearth"))
    assert not water.available(w, T)
    # The household can draw from storage. The two spring measures are
    # promised to the field, without a fictitious negative spring balance.
    assert accounts.unclaimed(w, T, "water") == 0
    directions.learn(w, "Dain")
    surveys.inspect(w, "Dain", 0)
    assert w.people["Dain"].directions[T].surveyed["water"].available == 0
    assert surveys.expected(w, "Dain", "water") == 0
    w.check()
    clock.advance(w, 2 * H)
    assert works.drawn == 1 and not works.stored and w.economy.land[T].resources["water"].stock == 2
    assert w.economy.water_used[T + " hearth"] == 1
    clock.advance(w, farm.due)
    assert w.economy.fields["Jon plot"].growth and w.economy.water_used[T + " irrigation"] == 2
    assert not w.economy.land[T].resources["water"].stock
    w.check()


def test_fieldwork_cannot_silently_change_materials_or_become_another_job() -> None:
    w = opening()
    leave(w, "water", 5)
    task = fieldwork(w)
    assert water.available(w, T) == 3
    dry = w.model_copy(deep=True)
    dry.weather[T] = "dry"
    clock.advance(dry, task.due)
    assert not dry.economy.fields["Jon plot"].growth and water.available(dry, T) == 5
    assert not dry.economy.wages.get("Jon") and dry.people["Jon"].labor == 5

    rain = w.model_copy(deep=True)
    activities.stop(rain, "Jon", suspend=True)
    rain.weather[T] = "rain"
    activities.resume(rain, "Jon")
    assert water.available(rain, T) == 5
    clock.advance(rain, task.due)
    assert rain.economy.fields["Jon plot"].growth and water.available(rain, T) == 5
    assert rain.economy.wages["Jon"]

    harvest = opening()
    harvest.at = 182 * DAY - 2 * H
    complete_activity(harvest, "Mira", "reserve", "payroll", units=30)
    late = fieldwork(harvest)
    assert late.due > 182 * DAY
    clock.advance(harvest, 182 * DAY)
    assert late.charged == 2 and harvest.season == "autumn"
    before = harvest.people["Jon"].labor
    clock.advance(harvest, late.due)
    assert harvest.people["Jon"].labor == before - 1
    assert harvest.economy.fields["Jon plot"].sown == 4 and not harvest.economy.last_harvest
    assert not harvest.economy.wages.get("Jon")
    assert any(e.kind == "blocked" and e.actor == "Jon" for e in harvest.events)
    for branch in (rain, dry, harvest):
        branch.check()


@pytest.mark.parametrize("verb", ["contribute", "fulfill"])
def test_an_absent_agreement_costs_no_invented_wait(verb: str) -> None:
    w = opening()
    clock.begin(w, Task(actor="Ruan", verb=verb, target="Alys"))
    receipt = w.events[-1].resolution
    assert not w.at and not w.tasks and receipt and not receipt.elapsed and not receipt.completed
    assert w.people["Ruan"].labor == 8
    w.check()


@pytest.mark.parametrize("shared", [True, False])
def test_a_drink_is_reserved_at_its_source_and_never_taken_without_an_order(
    tmp_path: Path, shared: bool
) -> None:
    from living_world.simulation import provision

    w = opening()
    n = "Iona"
    home = w.people[n].home
    water.collect(w, T, 1)
    if shared:
        w.economy.cisterns[home] = 1
    else:
        w.economy.jar[n] = 1
    db = Ledger(tmp_path)
    db.start("world", w)
    db.enter("world", "tea", actor=n)
    _, manual = db.load("tea")
    assert "choose when to drink" in water.water_view(manual, n)
    provision.nourish(manual, n)
    assert manual.people[n].thirst == 1 and water.stored(manual, n)
    db.run("tea", Command(kind="order", text="in 1m, drink"))
    _, during = db.run("tea", Command(kind="wait", until=119))
    assert during.tasks[n].proof == (home if shared else n)
    assert not water.stored(during, n) and not during.economy.consumed_water
    if shared:
        assert not water.stored(during, "Ewan")
        with pytest.raises(Invalid):
            clock.begin(during, Task(actor="Ewan", verb="drink"))
    cancelled = during.model_copy(deep=True)
    activities.stop(cancelled, n)
    diner = "Ewan" if shared else n
    assert water.stored(cancelled, diner)
    clock.begin(cancelled, Task(actor=diner, verb="drink"))
    assert not cancelled.economy.consumed_water
    clock.advance(cancelled, cancelled.at + 60)
    assert cancelled.economy.consumed_water == cancelled.economy.drink_credit[diner] == 1
    cancelled.check()
    rev, after = Ledger(tmp_path).run("tea", Command(kind="wait", until=120))
    assert after.economy.consumed_water == after.economy.drink_credit[n] == 1
    assert db.replay("tea") == rev


def test_deliberate_meal_holds_exact_food_until_eaten() -> None:
    w = opening()
    n = "Alys"
    before = accounts.totals(w)
    qty = accounts.available(w, n, "food")
    clock.begin(w, Task(actor=n, verb="eat", units=2))
    assert accounts.totals(w) == before and accounts.available(w, n, "food") == qty - 2
    clock.advance(w, 899)
    assert not w.economy.eaten.get(n)
    activities.stop(w, n, suspend=True)
    assert accounts.available(w, n, "food") == qty
    accounts.transfer(w, n, "Ruan", "food", qty - 1)
    with pytest.raises(Invalid):
        activities.resume(w, n)
    accounts.transfer(w, "Ruan", n, "food", 1)
    activities.resume(w, n)
    clock.advance(w, 900)
    assert w.economy.eaten[n] == 2 and not accounts.available(w, n, "food")
    w.check()


def test_observed_spring_capacity_uses_only_the_uncovered_part_of_flexible_claims() -> None:
    w = opening()
    leave(w, "water", 3)
    w.economy.projects[T + " cistern"] = Waterworks(
        site="Square",
        town=T,
        owner="Jon",
        flow=1,
        remaining=0,
        condition=2,
        source=0,
        stored=1,
        captured=1,
    )
    clock.begin(w, Task(actor="Jon", verb="carry", item="water", units=2))
    assert accounts.free_water(w, T) == 2
    assert accounts.unclaimed(w, T, "water") == 2
    activities.stop(w, "Jon")
    assert accounts.free_water(w, T) == 4
    assert accounts.unclaimed(w, T, "water") == 3
    w.check()
