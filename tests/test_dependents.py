"""A ward can be fed, stranded or helped by someone their guardian knows."""

from pathlib import Path

import pytest

from living_world.application.journal import Ledger
from living_world.domain import Invalid, accounts
from living_world.domain.state import DAY, Command, H, Task, World
from living_world.domain.ties import bond
from living_world.settings.coast import opening
from living_world.simulation import clock, dependents, kin, play, politics, social, water
from living_world.simulation.decisions import MODEL, Question, Reply, disabled

CHILD = "Effie"
G = "Iona"


def short(*, poor: bool = False, helper: bool = False) -> World:
    w = opening()
    for n in [CHILD, G] if poor else [CHILD]:
        p = w.people[n]
        accounts.consume(w, n, "food", p.inventory["food"])
        accounts.transfer(w, n, "outside", "coins", p.coins)
    pool = w.people[CHILD].home + " pantry"
    accounts.consume(w, pool, "food", w.economy.stock[pool]["food"])
    accounts.transfer(w, pool, "outside", "coins", w.economy.cash[pool])
    if poor:
        w.people[G].traits["pride"] = 0 if helper else 100
        w.people[G].labor = 1 if helper else 2
    if helper:
        bond(w.people[G], "Ruan").trust = 90
        w.people["Ruan"].traits["empathy"] = 100
    return w


def test_two_hours_for_the_ward_displace_an_ordinary_shift(tmp_path: Path) -> None:
    w = short(poor=True)
    before = accounts.totals(w)
    db = Ledger(tmp_path)
    db.start("house", w)
    _, started = db.run("house", Command(kind="advance", until=4 * H))
    c = started.care_plans[CHILD]
    t = started.tasks[G]
    assert c.choice == "work for food" and c.delivered == 0
    assert t.target == CHILD and t.item == "packing" and t.due == 6 * H
    assert started.people[G].labor == 2 and accounts.totals(started) == before
    assert not next(e for e in started.events if e.number == c.decision).audience
    _, finished = Ledger(tmp_path).run("house", Command(kind="advance", until=23 * H))
    assert G not in finished.economy.days_worked
    assert finished.people[G].labor == 0
    c = finished.care_plans[CHILD]
    assert c.delivered == 3 and not c.eaten and c.delivery > t.cause
    _, ate = db.run("house", Command(kind="advance", until=DAY))
    assert ate.care_plans[CHILD].eaten == 3 and not ate.care_plans[CHILD].missed
    assert c.delivery in next(
        e.causes for e in ate.events if e.kind == "dependent meal" and e.actor == CHILD
    )
    assert db.replay("house") == 3


@pytest.mark.parametrize("blocked", [True, False])
def test_private_appeal_is_for_the_named_person_and_can_fail_at_delivery(blocked: bool) -> None:
    w = short(poor=True, helper=True)
    clock.advance(w, 4 * H)
    c = w.care_plans[CHILD]
    assert c.choice == "ask for help" and not w.appeals
    clock.advance(w, 5 * H)
    a = w.appeals[CHILD]
    assert a.person == CHILD and a.representative == G and a.amount == 3
    assert set(a.witnesses) == {"Ruan", G, CHILD} and a.due == 23 * H
    clock.advance(w, a.due - H + 59)
    assert w.tasks["Ruan"].verb == "answer" and not c.delivered
    assert w.tasks["Ruan"].due == w.at + 1 and w.tasks["Ruan"].holds == {"Ruan": {"food": 3}}
    if blocked:
        politics.hold(w, "Ruan", w.emit("Mira", "arrest", "Held for questioning."))
    clock.advance(w, a.due)
    assert not c.eaten and c.delivered == (0 if blocked else 3)
    assert CHILD not in w.appeals
    if c.delivery:
        event = next(e for e in w.events if e.number == c.delivery)
        assert event.movement and event.movement.recipient == CHILD and event.actor == "Ruan"
    clock.advance(w, DAY)
    assert w.care_plans[CHILD].eaten == 3
    assert c.settled > c.delivery
    w.check()


def test_only_authorized_relatives_spend_their_own_stores() -> None:
    w = short()
    p = w.people[G]
    food = p.inventory["food"]
    clock.advance(w, 4 * H)
    assert w.tasks[G].verb == "provide" and p.inventory["food"] == food
    w.people[CHILD].guardian = "Ewan"
    clock.advance(w, 5 * H)
    c = w.care_plans[CHILD]
    assert not c.delivered and c.obstacle and p.inventory["food"] == food
    with pytest.raises(Invalid):
        dependents.supply(w, Task(actor=G, verb="provide", item="food", units=1, target=CHILD))
    w.people[CHILD].guardian = G
    p.labor = 6
    clock.advance(w, 17 * H)
    assert c.attempts == 2 and w.care_plans[CHILD].delivered == 3
    assert not c.obstacle
    w.check()


@pytest.mark.parametrize("unavailable", ["away", "prison", "occupied", "no hours", "child"])
def test_unavailable_caregivers_never_count_as_refusing(unavailable: str) -> None:
    w = short()
    if unavailable == "away":
        w.people[G].away = True
    elif unavailable == "prison":
        politics.hold(w, G, w.emit("Mira", "arrest", "A warrant."))
    elif unavailable == "occupied":
        clock.begin(w, Task(actor=G, verb="rest", units=5))
    elif unavailable == "no hours":
        w.people[G].labor = 0
    else:
        w.player = CHILD
    clock.advance(w, 4 * H)
    assert not any(e.kind == "care decision" and e.actor == G for e in w.events)
    if unavailable in {"occupied", "no hours"}:
        assert w.care_plans[CHILD].obstacle and not w.care_plans[CHILD].attempts
    else:
        assert CHILD not in w.care_plans


def test_caregivers_have_private_choices_before_the_deadline() -> None:
    w = short()
    w.people[CHILD].hunger = 1
    w.local, w.model = True, MODEL

    def defer(q: Question) -> Reply:
        assert q.actor == G and CHILD in q.goal and "Ruan" not in str(q.facts)
        return Reply(choice=q.options.index("defer") + 1)

    clock.advance(w, 4 * H, defer)
    c = w.care_plans[CHILD]
    assert c.choice == "defer" and G not in w.tasks and c.obstacle == "Deferred"


def test_player_receives_a_warning_and_can_choose_partial_support() -> None:
    w = short()
    play.enter(w, G, "")
    play.step(w, Command(kind="wait", until=10 * H), disabled)
    c = w.care_plans[CHILD]
    assert w.at == 4 * H and not c.decision and not c.delivery
    assert "provide 3 food Effie" in play.suggestions(w)
    play.step(w, Command(kind="action", text="provide 2 food Effie"), disabled)
    assert w.at == 5 * H and c.delivered == 2 and c.choice == "provide"
    assert "provide 1 food Effie" in play.suggestions(w)
    w.check()


@pytest.mark.parametrize("problem", ["full", "unwilling", "waiting"])
def test_lodging_capacity_and_personal_consent_are_different(problem: str) -> None:
    w = opening()
    f = w.people["Fara"]
    w.blocked["road"] = 2
    if problem == "full":
        w.economy.homes[f.home].capacity = kin._home_size(w, f.home)
    elif problem == "unwilling":
        f.traits["empathy"] = 0
        f.customs["care"] = 0
        f.reputation["Ruan"] = -90
    else:
        w.player = "Fara"
    kin._seek(w, "Ruan")
    assert "Ruan" not in w.society.lodging
    clock.advance(w, 2 * H)
    p = w.people["Ruan"]
    if problem == "waiting":
        assert not w.society.lodging["Ruan"].consent and not p.lodging_retry
        return
    assert p.lodging_retry["Fara"] == (7 if problem == "unwilling" else 2)
    assert any(
        e.kind == ("lodging refused" if problem == "unwilling" else "lodging unavailable")
        and e.actor == "Fara"
        for e in w.events
    )
    assert "Bo" not in p.lodging_retry
    w.at = DAY
    kin._seek(w, "Ruan")
    assert len([e for e in w.events if e.kind == "route unavailable"]) == 1
    w.at = 2 * DAY
    kin._seek(w, "Ruan")
    clock.advance(w, w.tasks["Ruan"].due)
    assert w.society.lodging["Ruan"].host == "Bo"
    assert w.society.lodging["Ruan"].due == 3
    w.check()


def test_real_nursing_requires_presence_at_the_end_of_the_hour() -> None:
    w = opening()
    p = w.people[CHILD]
    p.sick_until = 5
    p.health = 84
    clock.advance(w, H)
    nurse = next(k for k, t in w.tasks.items() if t.verb == "care" and t.target == CHILD)
    assert p.sick_until == 5 and not p.care_root
    assert w.tasks[CHILD].verb == "attend" and not w.tasks[CHILD].effort
    with pytest.raises(Invalid):
        clock.travel(w, CHILD, w.towns[1])
    patient_labor = p.labor
    from living_world.simulation import activities

    with pytest.raises(Invalid, match="workspace"):
        clock.begin(w, Task(actor="Jon", verb="care", target=CHILD))
    blocked = w.model_copy(deep=True)
    activities.stop(blocked, nurse)
    clock.advance(w, 2 * H)
    clock.advance(blocked, 2 * H)
    assert w.people[CHILD].sick_until == 4 and w.people[CHILD].health > 84
    assert w.people[nurse].labor == 7 and p.care_hours == 1 and p.labor == patient_labor
    assert not blocked.people[CHILD].care_root and blocked.people[CHILD].sick_until == 5
    assert not any(task.target == CHILD for task in w.tasks.values())
    w.check()
    blocked.check()


@pytest.mark.parametrize(
    ("dry", "clothed", "hours"),
    [(True, True, 0), (True, False, 1), (False, True, 1), (False, False, 2)],
)
def test_frost_exposure_depends_on_garment_and_home(dry: bool, clothed: bool, hours: int) -> None:
    from living_world.simulation import provision, shelter

    w = opening()
    n = "Jon"
    p = w.people[n]
    w.weather[p.town] = "frost"
    p.clothing.condition = 10 if clothed else 1
    w.economy.assets[p.home + " roof"].condition = 12 if dry else 0
    shelter.exposure(w)
    assert p.clothing.sheltered == dry and p.labor == 8 - hours and p.clothing.nights == int(hours > 0)
    if hours:
        cold = next(e for e in w.events if e.number == p.clothing.exposed)
        assert cold.changes["hours"] == -hours
        if not clothed:
            assert p.clothing.warning in cold.causes
    provision.nourish(w, n, [])
    exposure = w.economy.exposures[n]
    assert exposure.sheltered == dry and exposure.cold_hours == hours and not exposure.harm
    w.check()


def test_cloth_has_to_arrive_and_be_sewn_before_it_protects_a_child() -> None:
    w = opening()
    p = w.people[CHILD]
    p.clothing.condition = 0
    shop = "Greyhaven market"
    price = w.economy.markets[p.town].prices["cloth"]
    accounts.endow(w, G, price + 10, {})
    funds = w.people[G].coins
    clock.advance(w, 3 * H)
    assert (
        w.tasks[G].verb == "buy"
        and w.tasks[G].follow == "repair"
        and w.tasks[G].follow_item == "clothes"
    )
    dear = w.model_copy(deep=True)
    dear.economy.markets[p.town].prices["cloth"] += 1
    clock.advance(dear, 4 * H)
    assert not dear.people[CHILD].clothing.condition and dear.people[G].coins == funds
    before = accounts.totals(w)
    stock = w.economy.stock[shop]["cloth"] + w.tasks[G].holds[shop]["cloth"]
    clock.advance(w, 4 * H)
    assert w.tasks[G].verb == "repair" and w.tasks[G].due == 6 * H
    assert w.economy.stock[shop]["cloth"] == stock - 1 and accounts.totals(w) == before
    assert w.people[G].coins == funds - price and not p.clothing.condition
    clock.advance(w, 6 * H)
    assert p.clothing.maker == G and p.clothing.condition >= 180
    assert w.economy.consumed["cloth"] == 1
    assert w.people[G].labor == 5 and w.economy.work["sew"] == 2
    w.check()


def test_player_preserves_fabric_on_cancel_and_cannot_spend_it_twice() -> None:
    w = opening()
    p = w.people[CHILD]
    p.clothing.condition = 0
    play.enter(w, G, "")
    accounts.endow(w, G, 0, {"cloth": 1})
    play.step(w, Command(kind="order", text="in 1h, repair clothes Effie"), disabled)
    clock.advance(w, 2 * H)
    assert w.people[G].inventory["cloth"] == 0
    play.step(w, Command(kind="action", text="cancel"), disabled)
    assert w.people[G].inventory["cloth"] == 1 and p.clothing.condition == 0
    play.step(w, Command(kind="action", text="repair clothes Effie"), disabled)
    assert p.clothing.maker == G and w.at == 4 * H
    play.step(w, Command(kind="order", text="in 1h, repair clothes Effie"), disabled)
    play.step(w, Command(kind="wait", until=7 * H), disabled)
    assert w.stopping and any(e.kind == "missed order" for e in w.events)
    assert w.economy.consumed["cloth"] == 1
    w.check()


def test_a_newborns_first_day_starts_at_birth_with_a_real_carrier(tmp_path: Path) -> None:
    w = opening()
    for verb in ("partner", "family"):
        social.perform(w, "Alys", verb, "", "Ruan", 1)
        social.perform(w, "Ruan", "accept", "", "Alys", 1)
    w.at = 279 * DAY + 23 * H
    db = Ledger(tmp_path)
    db.start("family", w)
    _, w = db.run("family", Command(kind="advance", until=280 * DAY))
    n = w.people["Alys"].children[0]
    child = w.people[n]
    assert child.born == 280 and not child.thirst and not child.hunger
    assert child.clothing.condition == child.clothing.original
    assert n not in w.economy.exposures and w.economy.drink_days == 60
    _, w = db.run("family", Command(kind="advance", until=280 * DAY + 5 * H))
    carrier = next(t for t in w.tasks.values() if t.verb == "fetch" and n in t.clients)
    assert carrier.actor != "Alys" and carrier.due == w.at + H
    assert not w.economy.drink_credit.get(n)
    _, w = db.run("family", Command(kind="advance", until=281 * DAY))
    e = w.economy.exposures[n]
    assert e.eaten == e.required == 2 and e.drank == 1 and e.cared_hours
    assert w.economy.delivered_by[n] == carrier.actor
    assert db.replay("family") == 3


def test_occupied_carer_can_try_again_before_committing_to_paid_work() -> None:
    w = opening()
    p = w.people[CHILD]
    p.thirst = 1
    p.bonds = {G: p.bonds[G]}
    w.people["Ewan"].away = True
    w.people["Kit"].away = True
    clock.begin(w, Task(actor=G, verb="rest", units=6))
    clock.advance(w, 5 * H)
    assert w.economy.water_limits[CHILD] == "no able carrier"
    assert w.economy.water_obstacles[CHILD] == ["guardian occupied"]
    assert not w.economy.drink_credit.get(CHILD)
    scarce = w.model_copy(deep=True)
    spring = scarce.economy.land[p.town].resources["water"]
    from living_world.simulation import production

    production.withdraw(spring, spring.stock - 1)
    clock.advance(scarce, 6 * H)
    assert not any(CHILD in t.clients for t in scarce.tasks.values())
    clock.advance(w, 6 * H)
    task = w.tasks[G]
    assert task.verb == "fetch" and CHILD in task.clients and task.due == 7 * H
    clock.advance(w, 7 * H)
    assert w.economy.drink_credit[CHILD] and CHILD not in w.economy.water_obstacles
    assert w.economy.delivered_by[CHILD] == G and w.people[G].labor == 7
    w.check()


def test_an_exhausted_guardian_was_unavailable_and_cannot_be_counted_as_refusing() -> None:
    w = opening()
    p = w.people[CHILD]
    w.people[G].labor = 0
    p.bonds = {G: p.bonds[G]}
    w.people["Ewan"].away = True
    w.people["Kit"].away = True
    water.distribute(w, p.town, [CHILD], {p.home: [CHILD, G]})
    assert w.economy.water_limits[CHILD] == "no able carrier"
    assert w.economy.water_obstacles[CHILD] == ["guardian exhausted"]
    assert not w.tasks
    assert not any(e.kind == "refusal" for e in w.events)


def test_midnight_migration_cannot_take_yesterdays_dinner_or_tomorrows_travel_food() -> None:
    w = opening()
    n = "Ruan"
    kin._ask_bed(w, n, "Bo")
    clock.advance(w, 2 * DAY + 23 * H)
    p = w.people[n]
    assert not w.society.lodging[n].due
    while p.inventory.get("food", 0) > 1:
        accounts.consume(w, n, "food", 1)
    assert p.inventory["food"] == 1
    road = w.model_copy(deep=True)
    del road.society.lodging[n]
    clock.travel(road, n, road.towns[1])
    for branch in [w, road]:
        clock.advance(branch, 3 * DAY)
        if branch is w:
            assert n not in w.travel and w.tasks[n].holds[n] == {"food": 1}
            clock.advance(w, w.tasks[n].due)
        assert n in branch.travel
        branch.check()
    e = w.economy
    assert not e.exposures[n].traveler and e.exposures[n].eaten == 3
    assert w.departed[n] == 3 * DAY + H and e.eaten[n] == 1
    assert p.hunger == 0 and p.inventory["food"] == 0
    prior = road.economy.exposures[n]
    assert prior.traveler and prior.missed == 2 and prior.eaten == 1
    assert "travel stores" in prior.limits and n not in road.economy.eaten
