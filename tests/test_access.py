"""Follow each meal, public allocation, water trip and injury through its own evidence."""

from pathlib import Path

import pytest
from operations import serve

from living_world.application.journal import Ledger
from living_world.domain import accounts, rations
from living_world.domain.state import DAY, Command, H, Invalid, Task, World
from living_world.settings.coast import opening
from living_world.simulation import (
    activities,
    clock,
    drinking,
    households,
    livelihoods,
    meals,
    offices,
    politics,
    procurement,
    provision,
    publicworks,
    survival,
    water,
)
from living_world.simulation.decisions import disabled

T = "Greyhaven"
S = T + " market"


def isolate(w: World, n: str) -> None:
    p = w.people[n]
    if p.coins:
        accounts.transfer(w, n, "outside", "coins", p.coins)
    if p.inventory.get("food"):
        accounts.consume(w, n, "food", p.inventory["food"])
    pool = p.home + " pantry"
    if pool in w.economy.cash:
        if w.economy.cash[pool]:
            accounts.transfer(w, pool, "outside", "coins", w.economy.cash[pool])
        if qty := w.economy.stock[pool].get("food"):
            accounts.consume(w, pool, "food", qty)
    p.labor = 0


@pytest.mark.parametrize("funds", range(4))
def test_each_affordable_portion_can_reach_effie(funds: int) -> None:
    w = opening()
    for k in ["Effie", "Iona", "Ewan", "Kit"]:
        isolate(w, k)
    accounts.transfer(w, T, "outside", "coins", w.treasury[T] - funds)
    # Isolate the public purse from the separate offer of surplus meals.
    w.economy.donate[w.economy.markets[T].delegate] = False
    initial = w.economy.stock[S]["food"]
    before = accounts.totals(w)
    serve(w, ["Effie"])
    provision.nourish(w, "Effie")
    meal = w.economy.exposures["Effie"]
    assert meal.required == 3 and meal.eaten == funds and meal.missed == 3 - funds
    assert meal.access and meal.access.public == funds and meal.access.public_funds == funds
    assert w.treasury[T] == 0 and w.economy.stock[S]["food"] == initial - funds
    assert accounts.totals(w) == before | {"food": before["food"] - funds}
    w.check()


@pytest.mark.parametrize("reverse", [False, True])
def test_public_funds_rotate_between_households_instead_of_the_first_claimant(reverse: bool) -> None:
    w = opening()
    names = ["Alys", "Luz"]
    for n in names:
        isolate(w, n)
    if reverse:
        names.reverse()
    accounts.transfer(w, T, "outside", "coins", w.treasury[T] - 1)
    # Isolate the public purse from the separate offer of surplus meals.
    w.economy.donate[w.economy.markets[T].delegate] = False
    for i in (1, 2):
        w.at = i * DAY
        serve(w, names)
        provision.settle_meals(w, T, names)
        assert sum(w.economy.exposures[n].eaten for n in names) == 1
        if i == 1:
            accounts.transfer(w, "outside", T, "coins", 1)
    assert [w.economy.rollups["person:" + n].eaten for n in names] == [1, 1]
    w.check()


@pytest.mark.parametrize("chair", ["custody", "incapacity", "vacancy", "player", "present"])
def test_the_chair_must_be_available_for_discretionary_spending(chair: str) -> None:
    w = opening()
    isolate(w, "Luz")
    accounts.endow(w, S, 0, {"boards": 24})
    if chair == "custody":
        politics.hold(w, "Ada", w.emit("Cato", "judgment", "Cato took Ada into custody."))
    elif chair == "incapacity":
        w.people["Ada"].health = 15
    elif chair == "vacancy":
        w.civic.leaders[T] = ""
    elif chair == "player":
        w.player = "Ada"
    # Isolate the public purse from the separate offer of surplus meals.
    w.economy.donate[w.economy.markets[T].delegate] = False
    before = w.treasury[T]
    publicworks.upkeep(w, T, disabled, submit=clock.begin)
    assert not w.tasks and w.treasury[T] == before
    clock.block(w, "road", 5)
    publicworks.upkeep(w, T, disabled, submit=clock.begin)
    assert bool(w.tasks) == (chair == "present")
    assert not w.civic.construction[T]
    clock.advance(w, 2 * H)
    assert w.blocked["road"] == (3 if chair == "present" else 5)
    serve(w, ["Luz"])
    provision.nourish(w, "Luz")
    assert (w.treasury[T] < before) == (chair == "present")
    assert w.economy.exposures["Luz"].eaten == 3 * int(chair == "present")
    assert bool(w.economy.relief.get(T)) == (chair == "present")
    assert bool(w.civic.construction.get(T)) == (chair == "present")
    w.check()


@pytest.mark.parametrize("first", ["Luz", "Ruan"])
def test_last_portion_is_visible_to_only_the_first_customer(first: str) -> None:
    w = opening()
    w.at = 19 * H
    names = ["Ruan", "Luz"]
    second = next(n for n in names if n != first)
    for k in names:
        isolate(w, k)
        w.people[k].labor = 1
        accounts.transfer(w, "outside", k, "coins", 3)
    accounts.consume(w, S, "food", w.economy.stock[S]["food"] - 1)
    w.economy.food_line[T] = w.people[second].claim_order
    procurement.rounds(w, submit=clock.begin)
    assert w.tasks[first].holds[S] == {"food": 1} and second not in w.tasks
    assert w.people[first].inventory["food"] == 0
    clock.advance(w, 20 * H)
    assert w.people[first].labor == 0 and w.people[second].labor == 1
    assert w.economy.food_line[T] == w.people[first].claim_order
    serve(w, names)
    provision.settle_meals(w, T, names)
    a, b = (w.economy.exposures[k] for k in (first, second))
    assert a.access and b.access and a.access.market and b.access.market
    assert a.access.market.stock == 1 and b.access.market.stock == 0
    assert a.eaten == 1 and b.eaten == 0
    assert "short ready stores" in a.limits and "empty ready stores" not in a.limits
    assert "empty ready stores" in b.limits
    w.check()


@pytest.mark.parametrize(("fed", "wet", "cause"), [(3, 0, "water"), (0, 1, "food"), (0, 0, "mixed")])
def test_damage_is_capped_and_recovery_does_not_count_as_cause(fed: int, wet: int, cause: str) -> None:
    w = opening()
    p = w.people["Jon"]
    for _ in range(2):
        w.at += DAY
        survival.settle(w, "Jon", 3, 3, 0, 0, p.coins)
    p.health = 5
    w.at += DAY
    survival.settle(w, "Jon", 3, 3, fed, wet, p.coins)
    e = w.economy
    row = e.exposures[p.name]
    assert row.hunger and row.thirst and row.mechanism == cause
    assert row.prior_health == row.harm == 5 and not row.health
    assert (
        row.food_injury + row.water_injury > 5
        and bool(row.food_injury) == (not fed)
        and bool(row.water_injury) == (not wet)
    )
    assert e.deaths_by_cause == {cause: 1}
    assert row.source in next(x.causes for x in w.events if x.kind == "death")
    w.check()


def test_drawing_a_drink_needs_a_carrier_at_arrival(tmp_path: Path) -> None:
    w = opening()
    n = "Vera"
    w.people["Jon"].labor = 0
    w.people["Jon"].health = 12
    w.economy.donate[n] = True
    drinking.distribute(w, T, ["Jon"], {"South farm": ["Jon", n]}, submit=clock.begin)
    assert w.tasks[n].due == H and not w.economy.drink_credit
    clock.advance(w, H // 2)
    blocked = w.model_copy(deep=True)
    politics.hold(blocked, n, blocked.emit("Ada", "arrest", "Vera is taken into custody."))
    clock.advance(blocked, H)
    assert not blocked.economy.drink_credit and not blocked.economy.trips
    db = Ledger(tmp_path)
    db.start("sick", w)
    _, done = db.run("sick", Command(kind="advance", until=H))
    assert done.economy.drink_credit == {"Jon": 1}
    event = next(e for e in done.events if e.kind == "water aid")
    assert event.actor == n and event.at == H and event.movement and event.movement.recipient == "Jon"
    assert db.replay("sick") == 1


def test_food_for_labor_reserves_a_meal_instead_of_creating_one() -> None:
    w = opening()
    n = "Alys"
    isolate(w, n)
    w.people[n].labor = 2
    shop = w.economy.stock[S]
    before = shop["food"]
    assert meals.prepare(w, n, submit=clock.begin)
    assert w.tasks[n].item == "packing" and shop["food"] == before - 3
    clock.advance(w, H)
    assert not w.people[n].inventory.get("food")
    cancelled = w.model_copy(deep=True)
    activities.stop(cancelled, n)
    assert cancelled.economy.stock[S]["food"] == before and cancelled.people[n].labor == 1
    clock.advance(w, 2 * H)
    assert w.economy.work["packing"] == 2 and w.people[n].inventory["food"] == 3
    for branch in w, cancelled:
        branch.check()


def test_recovered_scrap_replaces_a_part_only_after_work() -> None:
    w = opening()
    p = w.people["Ruan"]
    p.work = "net maker"
    s = w.economy.stock[S]
    accounts.consume(w, S, "parts", s["parts"])
    accounts.endow(w, S, 0, {"scrap": 1})
    plentiful = w.model_copy(deep=True)
    accounts.endow(plentiful, S, 0, {"parts": 40})
    for branch in (w, plentiful):
        livelihoods.workday(branch, T, [p.name], submit=clock.begin)
    assert w.tasks[p.name].item == "repair" and not s["parts"]
    assert plentiful.tasks[p.name].item != "repair"
    clock.advance(w, w.tasks[p.name].due)
    assert s.get("parts") == 1 and w.economy.consumed["scrap"] == 2
    w.check()


def test_physical_coverage_reuses_the_recipe_and_waits_for_the_miller() -> None:
    from living_world.simulation import economy

    w = opening()
    m = w.economy.stock[S]
    for item in ("food", "flour"):
        accounts.consume(w, S, item, m[item])
    workers = ["Luz", "Dain"]
    before = w.model_dump_json()
    a = survival.stocktake(w, T, workers, until=8 * H)
    mill, oven = a.kitchen
    assert mill.worker == "Luz" and oven.worker == "Dain" and mill.finish == oven.begin
    assert oven.finish == 8 * H and mill.outputs["flour"] >= oven.inputs["flour"]
    assert a.ready == oven.outputs["food"] and not a.timely
    b = survival.stocktake(w, T, workers, until=9 * H)
    assert not b.timely
    last = survival.stocktake(w, T, workers, until=9 * H + 15 * 60)
    assert last.timely == a.ready and w.model_dump_json() == before
    from living_world.domain.state import Task

    clock.begin(w, Task(actor="Luz", verb="work", item="grind"))
    reserved = survival.stocktake(w, T, workers)
    assert reserved.held["grain"] == mill.inputs["grain"] and reserved.promised_hours == 4
    clock.advance(w, mill.finish)
    assert m["flour"] == mill.outputs["flour"]
    clock.begin(w, Task(actor="Dain", verb="work", item="bake"))
    clock.advance(w, oven.finish)
    assert m["food"] >= a.ready and w.economy.work["bake"] >= 4
    assert economy.report(w)["workday"]
    w.check()


def test_office_can_withhold_payroll_and_missing_time_restricts_coverage() -> None:
    w = opening()
    kitchen = ["Luz", "Dain"]
    first = survival.stocktake(w, T, kitchen)
    assert first.processable
    late = survival.stocktake(w, T, kitchen, until=H)
    assert not late.processable and "no preparation window" in late.limits
    w.economy.hiring[S].revoked = True
    closed = survival.stocktake(w, T, kitchen)
    assert "no hiring authority" in closed.limits and closed.ready == closed.food


def test_shift_snapshots_survive_segments_and_do_not_count_reset_hours_twice(tmp_path: Path) -> None:
    w = opening()
    other = w.model_copy(deep=True)
    clock.advance(w, 2 * DAY)
    db = Ledger(tmp_path)
    db.start("village", other)
    for upto in (4 * H, DAY, DAY + 9 * H, 2 * DAY):
        _, other = db.run("village", Command(kind="advance", until=upto))
    assert db.replay("village") == 4
    assert w.model_dump() == other.model_dump()
    e = other.economy
    assert e.previous_morning[T].at == DAY and e.morning[T].at == e.closing[T].at == 2 * DAY
    assert e.closing[T].hours < e.previous_morning[T].hours and not e.closing[T].processable
    assert e.previous_morning[T].intended == 90 and e.after[T].food == e.morning[T].food
    assert e.closing[T].withdrawals >= e.previous_morning[T].withdrawals


@pytest.mark.parametrize("late", [False, True])
def test_a_shift_can_displace_even_an_affordable_collection(late: bool) -> None:
    w = opening()
    isolate(w, "Ruan")
    p = w.people["Ruan"]
    p.labor = 2
    accounts.transfer(w, "outside", "Ruan", "coins", w.economy.markets[T].prices["boards"] + 2)
    accounts.transfer(w, T, "outside", "coins", w.treasury[T])
    w.economy.donate[w.economy.markets[T].delegate] = False
    # Leave one hour to shop and fifteen minutes to eat. Miss it by one second.
    latest = DAY - H - 15 * 60
    w.at = latest - H + int(late)
    clock.begin(w, Task(actor="Ruan", verb="buy", item="boards"))
    clock.advance(w, latest)
    if late:
        assert w.tasks["Ruan"].verb == "buy"
        assert "occupied at collection" in w.economy.access["Ruan"].limits
    else:
        assert w.tasks["Ruan"].verb == "provision"
        clock.advance(w, DAY - 15 * 60)
        assert w.tasks["Ruan"].verb == "eat" and not w.economy.eaten.get("Ruan")
    clock.advance(w, DAY)
    record = w.economy.exposures["Ruan"]
    assert record.access and record.access.purchased == record.eaten
    assert record.eaten == (0 if late else 2)
    w.check()


def test_pantry_space_is_reserved_and_access_is_rechecked_when_goods_arrive() -> None:
    w = opening()
    home = w.people["Vera"].home
    cupboard = w.economy.stock[home + " pantry"]
    w.economy.homes[home].pantry_capacity = sum(cupboard.values()) + 1
    before = accounts.totals(w)
    clock.begin(w, Task(actor="Vera", verb="store", item="food"))
    with pytest.raises(Invalid, match="room"):
        clock.begin(w, Task(actor="Jon", verb="store", item="food"))
    activities.stop(w, "Vera", suspend=True)
    clock.begin(w, Task(actor="Jon", verb="store", item="food"))
    with pytest.raises(Invalid, match="room"):
        activities.resume(w, "Vera")
    w.economy.homes[home].pooled = False
    clock.advance(w, H)
    assert accounts.totals(w) == before
    assert any(x.actor == "Jon" and x.kind == "blocked" for x in w.events)
    assert w.people["Jon"].labor == 7
    with pytest.raises(Invalid, match="No shared household"):
        activities.resume(w, "Vera")
    w.check()


@pytest.mark.parametrize("kind", ["well", "cistern"])
def test_funded_repairs_need_parts_a_worker_and_actual_service(kind: str) -> None:
    from living_world.domain.resources import Waterworks

    w = opening()
    key = T + " " + kind
    e = w.economy
    e.projects[key] = Waterworks(site="Square", owner="Jon", town=T, flow=8, remaining=0, source=0)
    # Nobody can be assumed to be on duty merely because there is a defect.
    quiet = w.model_copy(deep=True)
    for n in offices.eligible(quiet, T):
        if n != quiet.civic.leaders[T]:
            quiet.people[n].traits["diligence"] = 0
            quiet.people[n].hunger = 6
    publicworks.upkeep(quiet, T, disabled, submit=clock.begin)
    assert not quiet.tasks and not quiet.economy.projects[key].condition
    assert any(
        row.kind == "work decision" and row.choice == "keep my time free" for row in quiet.events
    )
    treasury, parts = w.treasury[T], e.stock[S]["parts"]
    publicworks.upkeep(w, T, disabled, submit=clock.begin)
    (job,) = w.tasks.values()
    worker = job.actor
    order = job.commission
    assert order and order.station == key and job.due == 2 * H
    assert e.occupied[key] == worker and e.stock[S]["parts"] == parts - 1
    assert not e.projects[key].condition
    funds = w.people[worker].coins
    cancelled = w.model_copy(deep=True)
    clock.advance(cancelled, job.due - 1)
    activities.stop(cancelled, worker)
    assert cancelled.treasury[T] == treasury and cancelled.economy.stock[S]["parts"] == parts
    assert key not in cancelled.economy.occupied and cancelled.people[worker].coins == funds
    assert not cancelled.economy.projects[key].condition and not cancelled.civic.construction[T]
    clock.advance(w, job.due)
    assert e.projects[key].maintainers == [worker] and e.projects[key].condition > 0
    assert (
        w.treasury[T] == treasury - order.wage - order.price
        and w.people[worker].coins == funds + order.wage
    )
    assert w.people[worker].labor == 6 and w.civic.construction[T] == 1
    for z in [cancelled, w]:
        z.weather[T] = "rain"
        water.renewable(z, T)
        assert z.economy.projects[key].stored == (8 if z is w else 0)
        z.check()


def test_a_pantry_report_distinguishes_spendable_food_from_the_protected_share() -> None:
    from living_world.simulation import play

    w = opening()
    play.enter(w, "Bess", "")
    n = w.player
    p = w.people[n]
    e = w.economy
    home = e.homes[p.home]
    pool = p.home + " pantry"
    accounts.endow(w, pool, 0, {"food": 3})
    stock = e.stock[pool]["food"]
    home.reserve = stock - 1
    assert households.pantry_food(w, n) == stock
    other = next(r.name for r in w.people.values() if r.home == p.home and r.name != n)
    home.delegate = other
    assert "one portion" in play.inquiry(w, "What can I take from the pantry?")
    with pytest.raises(Invalid, match="authority"):
        clock.begin(w, Task(actor=n, verb="retrieve", item="food", units=2))
    clock.begin(w, Task(actor=n, verb="retrieve", item="food"))
    assert "No portions" in play.inquiry(w, "pantry")
    activities.stop(w, n)
    assert households.pantry_food(w, n) == 1
    assert "food costs" in play.inquiry(w, "What prices are posted?")
    p.site = "Harbor"
    assert "cannot inspect" in play.inquiry(w, "pantry")
    assert "food costs" not in play.inquiry(w, "What prices are posted?")
    assert "No correspondence" in play.inquiry(w, "What post has arrived?")
    w.check()


def test_foregone_visit_is_not_evidence_about_remote_supply() -> None:
    w = opening()
    n = "Luz"
    isolate(w, n)
    w.services[T]["market"] = "Market"
    assert w.economy.stock[S]["food"] > 0
    provision.nourish(w, n)
    report = w.economy.exposures[n]
    assert report.missed and report.access and report.access.market is None
    assert "market not visited" in report.limits
    assert {"empty ready stores", "short ready stores", "unaffordable"}.isdisjoint(report.limits)


@pytest.mark.parametrize("prior", [0, 1])
def test_shortage_uses_the_recorded_requirement_and_prior_intake(
    monkeypatch: pytest.MonkeyPatch, prior: int
) -> None:
    w = opening()
    isolate(w, "Luz")
    accounts.transfer(w, "outside", "Luz", "coins", 3)
    accounts.consume(w, S, "food", w.economy.stock[S]["food"] - 3)
    w.economy.eaten["Luz"] = prior

    def daily_requirement(world: World, person: str) -> int:
        return 4

    monkeypatch.setattr(rations, "requirement", daily_requirement)
    assert rations.remaining(w, "Luz") == 4 - prior
    assert rations.need(w, "Luz") == 4 - prior
    procurement.rounds(w, submit=clock.begin)
    provision.nourish(w, "Luz")
    report = w.economy.exposures["Luz"]
    assert report.required == 4 and report.access and report.access.market
    assert report.access.market.consumed == prior
    for detail in ("short ready stores", "partly affordable"):
        assert (detail in report.limits) == (prior == 0)
