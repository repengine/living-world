"""Counterfactual material controls against the fresh opening. No model providers."""

from collections import Counter

import pytest

from living_world.domain import DAY, Invalid
from living_world.societies.life import activities, assets, economy, finance, knowledge, material
from living_world.societies.life.contracts import Intention
from living_world.societies.life.world import World, newcomer, opening
from living_world.societies.living.economy import remit, rooms, transform
from living_world.societies.region.state import COAST, TOWN, H


def act(
    w: World, n: str, kind: str, item: str = "", target: str = "", units: int = 1, price: int = 0
) -> None:
    material.apply(w, n, Intention(kind=kind, target=target, item=item, units=units, price=price))


def start(w: World, n: str, hours: int = 4, crew: tuple[str, ...] = ()) -> None:
    for k in (*crew, n):
        w.people[k].place = w.people[k].shift
    material.work(w, n, crew, hours)


def test_roof_materials_skill_weather_and_private_observations() -> None:
    good = opening()
    bad = opening()
    key = "Inn roof"
    assert not assets.observe(good, "Bess", key)
    assert not assets.repair(good, "Bess", key)
    with pytest.raises(Invalid):
        material.apply(good, "Bess", Intention(kind="repair", site="Inn", item=key))
    old = rooms(good, "Inn")
    prior = good.material.observations["Fara"][key].model_copy()
    bad.titles[key].users.append("Bran")
    for w, n in [(good, "Bess"), (bad, "Bran")]:
        w.people[n].place = "Inn"
        assert not assets.repair(w, n, key)
        assert transform(w, n, {}, {"parts": 1})
        options = material.options(w, n)
        if n == "Bess":
            assert any(x.kind == "repair" for x in options)
        act(w, n, "inspect", key)
        act(w, n, "repair", key)
        assert not assets.repair(w, n, key)
        assert all(p.repairer == n for p in w.material.works[key].parts)
        assert w.inventories[n]["parts"] == 0 and w.inventories[n]["scrap"] == 1
        result = w.events[-1].check
        assert result and result.seed == 42 and result.input["rank"] == assets.rank(w, n, "repair")
        assert rooms(w, "Inn") == old + 1
        assert w.facts["Inn/roof"].source == w.events[-1].number
        assets.wear(w, key, 75)
        w.check()
    assert good.titles[key].condition > bad.titles[key].condition
    assert good.material.observations["Fara"][key] == prior
    assets.wear(bad, key, 1000)
    assert "leaking" in bad.facts["Inn/roof"].value
    assert rooms(bad, "Inn") == old
    good.people["Fara"].place = "Inn"
    assert assets.observe(good, "Fara", key)
    assert good.material.observations["Fara"][key] != prior
    fair = opening()
    rain = opening()
    rain.weather[COAST] = "rain"
    for d in range(1, 11):
        for w in (fair, rain):
            w.at = d * DAY
            material.daily(w)
            w.check()
    assert rain.titles["Sea Lark"].condition < fair.titles["Sea Lark"].condition


def test_plateau_learning_teaching_and_aptitude() -> None:
    w = opening()
    learner = "Bran"
    skill = w.material.skills[learner]["build"]
    assert not assets.feedback(w, learner, "build", "", 1, 0)
    for _ in range(100):
        src = w.emit(learner, "practice", "Sawed the same joint.")
        assets.feedback(w, learner, "build", "same joint", 1, src)
    assert skill.contexts == {"same joint": 3}
    assert assets.rank(w, learner, "build") == 1
    assert not assets.lesson(w, "Bess", learner, "build")
    w.people[learner].place = w.people["Bess"].place
    assert not assets.lesson(w, learner, learner, "build")
    assert not assets.lesson(w, "Bess", learner, "build", hours=0)
    assert not assets.lesson(w, "Bess", learner, "archery")
    judgment = skill.judgment
    assert assets.lesson(w, "Bess", learner, "build", hours=2)
    assert skill.judgment == judgment and "build fundamentals" in skill.techniques
    w.people["Jon"].place = w.people["Vera"].place
    for n, limit in [("Jon", 100), ("Vera", 65)]:
        s = w.material.skills[n]["crop"]
        s.potential = limit
        s.techniques["wool mulch"] = w.emit(n, "experiment", "Verified wool mulch")
        for i in range(10):
            src = w.emit(n, "result", "Inspected the results")
            assert assets.feedback(w, n, "crop", f"soil case {i}", 4, src)
        assert s.judgment <= limit
    assert assets.rank(w, "Jon", "crop") == 4
    assert assets.rank(w, "Vera", "crop") == 3
    assert assets.lesson(w, "Jon", "Vera", "crop")
    assert not assets.study(w, "Bess", "crop", "imaginary", w.serial)
    assert assets.study(
        w, "Bess", "crop", "wool mulch", w.emit("Bess", "read", "Read the field journal")
    )
    assert not assets.study(w, "Bess", "crop", "wool mulch", w.serial)
    assert assets.rank(w, "Bess", "crop") == 0
    w.check()


def test_experiment_requires_sample_and_changes_later_work() -> None:
    w = opening()
    n = "Jon"
    assert not assets.experiment(w, n, "turn dirt into gold")
    assert not assets.experiment(w, n, "wool mulch")
    transform(w, n, {}, {"wool": 11})
    assert any(a.item == "wool mulch" and not a.familiar for a in material.options(w, n))
    for _ in range(10):
        act(w, n, "experiment", "wool mulch")
        if assets.knows(w, n, "crop", "wool mulch"):
            break
    assert assets.knows(w, n, "crop", "wool mulch")
    results = Counter(e.check.result for e in w.events if e.check)
    assert results.keys() == {"setback", "cost", "success"} and results["success"] == 1
    assert w.inventories[n]["wool"] == 11 - results.total()
    assert not assets.experiment(w, n, "wool mulch")
    start(w, n, 8)
    assert w.harvest[n] == 3 and w.inventories[n]["wool"] == 10 - results.total()
    w.check()


def test_real_hours_crew_capacity_and_tools() -> None:
    w = opening()
    key = "Trading house"
    n = "Ewan"
    material.work(w, n, (), 4)
    start(w, n, crew=(n,))
    assert w.lives[n].missed == 2
    start(w, n, 3, (n, "Kit"))
    assert w.inventories[key]["fish"] == 0
    start(w, n, 1, (n, "Kit"))
    assert w.inventories[key]["fish"] == 7
    start(w, n, crew=(n, "Kit"))
    start(w, "Dain")
    assert w.production == 48 and w.inventories[key]["fish"] == 2
    assets.wear(w, "Sea Lark", 680)
    assert 0 < w.titles["Sea Lark"].condition < 25
    start(w, n, crew=(n, "Kit"))
    assert w.lives[n].missed == 3
    assets.wear(w, "Sea Lark", 1000)
    start(w, n, crew=(n, "Kit"))
    assert w.lives[n].missed == 4
    w.people["Luz"].tools = 0
    start(w, "Luz")
    assert w.people["Luz"].tools == 23
    assert transform(w, key, {"parts": w.inventories[key]["parts"]}, {})
    w.people["Luz"].tools = 0
    start(w, "Luz")
    assert w.lives["Luz"].missed == 1
    w.check()


def test_orders_freight_storage_and_shocks() -> None:
    w = opening()
    n = "Mira"
    w.people[n].place = "Exchange"
    key = "Trading house"
    oak = w.inventories["Mainland"]["oak"]
    assert any(a.kind == "order" for a in material.options(w, n))
    with pytest.raises(Invalid):
        act(w, n, "order", "oak", key, 6, 1)
    act(w, n, "order", "oak", key, 6, 12)
    assert w.inventories["Mainland"]["oak"] == oak - 6
    assert w.inventories[key]["oak"] == 0
    assert w.freight[0].due == 36 * H
    w = World.model_validate_json(w.model_dump_json())
    w.at = 36 * H
    material.hourly(w)
    assert w.inventories[key]["oak"] == 6 and not w.freight
    start(w, "Bess", 8)
    hull = next(k for k in w.titles if k.startswith("Bess hull"))
    assert w.material.works[hull].maker == "Bess" and w.goods[hull].keeper == "Bess"
    assert w.inventories[key]["oak"] == 4
    with pytest.raises(Invalid):
        material.shock(w, "fate", 3)
    material.shock(w, "war", 2)
    act(w, n, "order", "oak", key, 1, 2)
    assert w.freight[0].due == w.at + 60 * H
    material.shock(w, "blockade", 1)
    with pytest.raises(Invalid):
        act(w, n, "order", "oak", key, 1, 2)
    material.shock(w, "blight", 1)
    start(w, "Jon")
    assert w.harvest["Jon"] == 0
    w.at = 7 * DAY
    transform(w, key, {}, {"fish": 150})
    assert transform(w, key, {"fuel": 150}, {})
    material.hourly(w)
    assert any(x.goods == "fish" for x in w.freight)
    assert any(x.goods == "fuel" for x in w.freight)
    fish = w.inventories[key]["fish"]
    economy.spoil(w, COAST)
    assert w.inventories[key]["fish"] < fish
    w.check()


def test_trade_barter_and_loan_terms() -> None:
    w = opening()
    a, b = "Jon", "Vera"
    src = w.emit(a, "bargain", "Agreed a trade.")
    assert not economy.exchange(w, a, "Bess", "seed", 2, 0, src)
    assert not economy.exchange(w, a, b, "seed", 2, 0, src, "food", 200)
    assert not economy.exchange(w, a, b, "seed", 2, 900, src)
    assert not economy.exchange(w, a, b, "loan", 500, 0, src)
    cash = w.people[a].coins
    assert economy.exchange(w, a, b, "seed", 2, 1, src, "food", 1)
    assert w.people[a].coins == cash + 1
    assert economy.exchange(w, a, b, "food", 1, 1, src)
    assert economy.exchange(w, a, b, "loan", 5, 1, src)
    assert w.people[b].debts[a] == 6
    act(w, b, "repay", target=a, units=3)
    assert w.people[b].debts[a] == 3
    assert any(x.kind == "repay" for x in material.options(w, b))
    act(w, b, "repay", target=a, units=8)
    assert a not in w.people[b].debts
    assert not finance.repay(w, b, a, 1)
    w.check()


def test_partial_spot_orders_limits_and_food_hardship() -> None:
    w = opening()
    n = "Bess"
    p = w.people[n]
    site = "Exchange"
    assert not economy.purchase(w, n, True, "parts", 1, 3)
    p.place = site
    key = "Trading house"
    transform(w, key, {"parts": 10}, {})
    assert not economy.purchase(w, n, True, "parts", 1, 1)
    act(w, n, "buy", "parts", units=8, price=3)
    assert w.inventories[n]["parts"] == 2
    assert not economy.purchase(w, n, True, "parts", 1, 4)
    assert any(x.kind == "sell" for x in material.options(w, n))
    act(w, n, "sell", "parts", units=1, price=1)
    act(w, n, "buy", "food", units=2, price=2)
    assert not economy.provision(w, n, 2, 0)
    assert remit(w, n, "Mainland", p.coins)
    assert economy.exchange(w, n, "Bess", "food", 1, 0, 0) is False
    w.consumption += p.food
    p.food = 0
    assert any(a.kind == "steal" for a in material.options(w, n))
    assert remit(w, "Mainland", "Slip house", 2)
    assert economy.provision(w, n, 4, 1)
    assert p.food == 2 and not w.offices["Slip house"].funds
    w.material.demand[COAST] = 40
    economy.quote(w, COAST)
    assert w.meal_price(COAST) == 2
    assert not economy.provision(w, n, 2, 1)
    w.check()


def test_household_rent_credit_and_restricted_support() -> None:
    w = opening()
    home = "South farm"
    jon = w.people["Jon"]
    w.at = 7 * DAY
    assert remit(w, "Jon", "Mainland", jon.coins)
    w.people["Vera"].standing = False
    finance.household(w, home)
    assert jon.debts["Ada"] == w.homes[home].lease
    assert remit(w, "Mainland", "Jon", 8)
    act(w, "Jon", "repay", target="Ada", units=5)
    assert not jon.debts
    w.people["Vera"].standing = True
    finance.household(w, home)
    assert w.lives["Vera"].contributions == 1
    p = w.people["Effie"]
    assert remit(w, "Effie", "Mainland", p.coins)
    w.homes["Lark cottage"].style = "separate"
    balance = w.people["Ewan"].coins
    assert economy.provision(w, "Effie", 1, 1)
    assert w.people["Ewan"].coins == balance - 1
    assert not material.options(w, "Effie")
    w.people["Ewan"].standing = False
    assert not economy.provision(w, "Ewan", 1, 1)
    w.at += 5 * H
    w.consumption += p.food
    p.food = 0
    material.hourly(w)
    assert "Effie" in w.material.shortfalls
    prior = w.serial
    material.hourly(w)
    assert w.serial == prior
    w.check()


def test_tax_currency_and_named_authority() -> None:
    w = opening()
    m = w.material
    actor = "Ada"
    key = "Council"
    ada = w.people[actor]
    assert any(a.item == "iron" for a in material.options(w, actor))
    ada.place = "Chapel"
    assert not finance.fiscal(w, actor, "mint", key, 100)
    transform(w, actor, {}, {"iron": 2})
    assert any(a.kind == "mint" for a in material.options(w, actor))
    original = w.cash()
    act(w, actor, "mint", target=key, units=100)
    assert w.cash() == original + 100
    economy.quote(w, COAST)
    assert w.meal_price(COAST) == 2
    assert any(a.kind == "retire" for a in material.options(w, actor))
    assert not finance.fiscal(w, actor, "retire", key, 110)
    act(w, actor, "retire", target=key, units=100)
    economy.quote(w, COAST)
    assert w.meal_price(COAST) == 1
    act(w, actor, "tax", target=key, units=20)
    assert m.tax[COAST] == 20
    m.turnover[COAST] = 50
    finance.levy(w, COAST)
    assert w.offices[key].funds == 30
    assert not finance.fiscal(w, "Ewan", "tax", key, 20)
    w.people["Ewan"].place = "Chapel"
    assert not finance.fiscal(w, "Ewan", "audit", key, 5)
    assert not finance.fiscal(w, "Ewan", "tax", key, 20)
    assert not finance.fiscal(w, actor, "divert", key, 15)
    assert not finance.fiscal(w, actor, "mint", "Bogus", 15)
    w.check()


def test_delegated_misappropriation_is_concealed_until_audit() -> None:
    w = opening()
    key = "Garrison"
    for n in ["Maud", "Gret", "Piers"]:
        w.people[n].place = "Keep"
    assert not finance.fiscal(w, "Piers", "divert", key, 5)
    act(w, "Gret", "divert", target=key, units=5)
    d = w.material.diversions[0]
    assert not d.discovery and not w.material.incidents and w.events[-1].audience == ["Gret"]
    act(w, "Maud", "audit", target=key)
    assert d.discovery and [d.source] == w.events[-1].causes[-1:]
    assert not any(a.kind == "investigate" for a in material.options(w, "Piers"))
    assert any(a.kind == "investigate" for a in material.options(w, "Maud"))
    act(w, "Maud", "audit", target=key)
    assert len(w.material.incidents) == 1
    assert not finance.fiscal(w, "Gret", "mint", key, 5)
    w.offices[key].delegates.pop("Gret")
    assert not finance.fiscal(w, "Gret", "divert", key, 1)
    assert not finance.standing(w, key)
    w.check()


def test_rebellion_halts_payments_without_forcing_desertion() -> None:
    w = opening()
    key = "Garrison"
    p = w.people["Gret"]
    material.shock(w, "rebellion", 2)
    material.shock(w, "war", 2)
    w.material.turnover[TOWN] = 120
    assert remit(w, key, "Mainland", w.offices[key].funds)
    assert not finance.resign(w, "Gret")
    start(w, "Gret")
    assert p.wage_due == 2 and p.employment == key
    act(w, "Gret", "practice", "archery")
    assert w.material.skills["Gret"]["archery"].contexts
    w.at = DAY
    material.daily(w)
    prior = w.serial
    material.daily(w)
    assert prior == w.serial
    assert w.material.arrears[TOWN] == 36 and p.wage_due == 2 and p.employment == key
    assert any(x.kind == "resign" and not x.familiar for x in material.options(w, "Gret"))
    act(w, "Gret", "resign")
    assert p.employment == "" and p.wage_due and not finance.standing(w, key)
    w.people["Maud"].place = "Keep"
    assert any(a.kind == "authorize" for a in material.options(w, "Maud"))
    act(w, "Maud", "authorize", target=key)
    w.at += DAY
    material.daily(w)
    assert not p.wage_due and w.material.arrears[TOWN] == 0
    w.check()


def test_counterfeiting_and_road_robbery_move_real_goods() -> None:
    w = opening()
    n = "Hal"
    p = w.people[n]
    transform(w, n, {}, {"iron": 1})
    assert any(x.kind == "counterfeit" for x in material.options(w, n))
    p.place = "Forge"
    act(w, n, "counterfeit")
    assert w.material.counterfeit == 5 and not w.inventories[n]["iron"]
    with pytest.raises(Invalid):
        act(w, n, "counterfeit")
    with pytest.raises(Invalid):
        act(w, n, "ambush")
    p.place = "Fair"
    act(w, n, "ambush")
    assert not w.events[-1].check
    industry = economy.Industry(w)
    assert industry.shipment("Mainland", "Guild", "oak", 6, 12, 2, "Rosa")
    w.at = H
    act(w, n, "ambush")
    assert w.events[-1].check
    assert w.freight[0].units + w.inventories[n].get("oak", 0) == 6
    w.at = 2 * H
    material.hourly(w)
    assert w.inventories["Guild"]["oak"] + w.inventories[n].get("oak", 0) == 6
    assert not industry.shipment("Guild", "Guild", "oak", 2, 0, 5, "Rosa")
    assert not industry.shipment("Mainland", "Guild", "oak", 10**6, 12, 2, "Rosa")
    w.check()


def test_crime_requires_observation_corroboration_and_authorized_response() -> None:
    w = opening()
    n = "Bran"
    actor = "Ada"
    assert not finance.steal(w, n)
    for name in [n, "Mira", "Ewan", "Hal", "Alys"]:
        w.people[name].place = "Exchange"
    act(w, n, "steal", "food")
    c = w.material.incidents[-1]
    assert c.witnesses and actor not in c.witnesses
    w.people[actor].place = "Exchange"
    assert not any(a.kind == "investigate" for a in material.options(w, actor))
    with pytest.raises(Invalid):
        act(w, actor, "arrest", target=n)
    for witness in ("Mira", "Ewan"):
        material.apply(
            w,
            witness,
            next(x for x in material.options(w, witness) if x.kind == "report" and x.target == actor),
        )
        material.apply(w, actor, next(x for x in material.options(w, actor) if x.kind == "investigate"))
        assert (actor in c.verified) == (witness == "Ewan")
    activities.begin(w, n, Intention(kind="work", site=w.people[n].place, hours=3), "people")
    for _ in range(10):
        material.apply(w, actor, next(x for x in material.options(w, actor) if x.kind == "arrest"))
        if c.disposed:
            break
    assert c.disposed and material.detained(w, n)
    with pytest.raises(Invalid):
        act(w, n, "ambush")
    material.hourly(w)
    assert n not in w.activities
    w.at = w.material.detention[n]
    material.hourly(w)
    assert n not in w.material.detention and w.events[-1].kind == "release"
    w.check()


def test_estate_transfers_assets_debts_and_claims_not_expertise() -> None:
    w = opening()
    n, heir = "Ewan", "Iona"
    m = w.material
    w.partners = {n: heir, heir: n}
    assert economy.Industry(w).shipment("Mainland", n, "oak", 1, 1, 12, "packet")
    transform(w, n, {}, {"parts": 3})
    w.people["Kit"].debts[n] = 3
    w.people[heir].debts[n] = 1
    m.mandates["Trading house"].active = False
    assert not finance.claim(w, "Trading house", n, 3)
    assert not m.wages["Trading house"].get(heir)
    prior = m.skills[heir].copy()
    w.people[n].alive = False
    material.death(w, n)
    assert not material.options(w, n)
    assert not w.partners and m.estates[n] == heir
    assert w.goods["Sea Lark"].owner == heir and w.goods["Sea Lark"].keeper == heir
    assert m.skills[heir] == prior
    assert w.people[heir].debts == {"Mira": 6}
    assert w.people["Kit"].debts == {heir: 3}
    assert w.freight[0].receiver == heir
    assert w.people[heir].wage_due == 3 and not w.people[n].wage_due
    assert w.inventories[heir]["parts"] == 3 and not w.inventories[n]["parts"]
    assert w.offices["Lark cottage"].chair == heir
    assert not finance.standing(w, "Fleet")
    with pytest.raises(Invalid):
        material.death(w, n)
    newcomer(w, "Jun")
    assert any(a.kind == "buy" for a in material.options(w, "Jun"))
    assert "coins" in material.context(w, "Jun")
    w.people["Jun"].alive = False
    material.death(w, "Jun")
    assert m.estates["Jun"] == "" and w.people["Jun"].coins == 12
    w.check()


def test_equipment_issue_and_corrupt_snapshots_fail_closed() -> None:
    w = opening()
    n = "Bran"
    assert not material.equip(w, n)
    w.people[n].place = "Keep"
    original = w.inventories["Guild"]["iron"]
    assert material.equip(w, n) and not material.equip(w, n)
    assert w.inventories["Guild"]["iron"] == original - 1
    w.people[n].place = "Inn"
    w.people[n].standing = False
    assert any(x.kind == "inspect" for x in material.options(w, n))
    w.check()
    w.material.issued += 10
    with pytest.raises(Invalid, match="currency"):
        w.check()
    w.material.issued -= 10
    w.material.works["Sea Lark"].parts[0].condition = 40
    with pytest.raises(Invalid, match="components"):
        w.check()
    assets.project(w, "Sea Lark")
    w.people[n].wage_due = 5
    with pytest.raises(Invalid, match="payroll"):
        w.check()
    w.people[n].wage_due = 0
    w.people[n].debts[n] = 1
    with pytest.raises(Invalid, match="creditor"):
        w.check()
    w.people[n].debts.clear()
    w.material.skills[n]["build"].last_feedback = w.serial + 1
    with pytest.raises(Invalid, match="learning"):
        w.check()
    w.material.skills.pop(n)
    with pytest.raises(Invalid, match="identity"):
        w.check()


def test_rediscovery_after_death_requires_a_legible_record() -> None:
    w = opening()
    w.people["Jon"].place = "South farm"
    w.people["Vera"].place = "South farm"
    assert transform(w, "Jon", {}, {"wool": 10})
    for _ in range(10):
        act(w, "Jon", "experiment", "wool mulch")
        if assets.knows(w, "Jon", "crop", "wool mulch"):
            break
    page = knowledge.write(w, "Jon", "Spring notes", "crop", "wool mulch", public=True)
    assert page.technical
    w.people["Jon"].alive = False
    material.death(w, "Jon")
    assert not assets.knows(w, "Vera", "crop", "wool mulch")
    assert page.owner == "Vera" and page.author == "Jon"
    damaged = World.model_validate_json(w.model_dump_json())
    damaged.pages[-1].condition = 10
    knowledge.read(damaged, "Vera", "Spring notes")
    assert not assets.knows(damaged, "Vera", "crop", "wool mulch")
    knowledge.read(w, "Vera", "Spring notes", copy_as="Second notebook")
    assert assets.knows(w, "Vera", "crop", "wool mulch")
    assert w.pages[-1].technical and w.pages[-1].original == page.original
    w.check()


def test_unwitnessed_theft_changes_stores_without_informing_officials() -> None:
    w = opening()
    n = "Bran"
    w.people[n].place = "Exchange"
    p = w.people[n]
    before = p.food
    act(w, n, "steal", "food")
    assert p.food == before + 1 and not w.events[-1].check
    assert not w.material.incidents[-1].witnesses
    for person in ("Ada", "Maud"):
        w.people[person].place = "Exchange"
        assert not any(o.kind in {"investigate", "arrest"} for o in material.options(w, person))
    w.check()


@pytest.mark.parametrize(
    ("merchant", "site", "org", "worker"),
    [("Mira", "Exchange", "Trading house", "Jon"), ("Odo", "Arcade", "Guild", "Nara")],
)
def test_takeover_preserves_signed_commercial_mandate(
    merchant: str, site: str, org: str, worker: str
) -> None:
    w = opening()
    w.player = merchant
    p = w.people[merchant]
    p.standing = False
    p.place = site
    assert finance.standing(w, org)
    assert not economy.provision(w, merchant, 1, 1)
    material.apply(w, merchant, next(x for x in material.options(w, merchant) if x.kind == "order"))
    assert w.freight[-1].receiver == org
    start(w, worker)
    assert w.people[worker].completed_work
    assert economy.provision(w, worker, 1, 1)
    w.material.mandates[org].active = False
    assert not finance.standing(w, org)
    assert not economy.provision(w, worker, 1, 1)
    w.check()


def test_covert_counterfeits_do_not_appear_as_published_issues() -> None:
    w = opening()
    before = material.options(w, "Ada")
    w.people["Hal"].place = "Forge"
    transform(w, "Hal", {}, {"iron": 1})
    act(w, "Hal", "counterfeit")
    assert w.material.counterfeit and before == material.options(w, "Ada")
    w.people["Ada"].place = "Chapel"
    assert not finance.fiscal(w, "Ada", "retire", "Council", 1)
    w.check()


def test_same_pupil_same_hours_different_teacher_repertoire() -> None:
    trained = opening()
    expert = World.model_validate_json(trained.model_dump_json())
    teacher = expert.material.skills["Jon"]["crop"]
    teacher.techniques["wool mulch"] = expert.emit("Jon", "experiment", "Confirmed the method.")
    for i in range(7):
        source = expert.emit("Jon", "feedback", "Observed crop response on a different soil.")
        assets.feedback(expert, "Jon", "crop", f"soil {i}", 4, source)
    assert assets.rank(expert, "Jon", "crop") == 4
    assert assets.rank(trained, "Jon", "crop") == 3
    before = trained.material.skills["Vera"]["crop"].judgment
    for w in (trained, expert):
        assert assets.lesson(w, "Jon", "Vera", "crop", hours=2)
        assert w.material.skills["Vera"]["crop"].judgment == before
        w.check()
    assert not assets.knows(trained, "Vera", "crop", "wool mulch")
    assert assets.knows(expert, "Vera", "crop", "wool mulch")
    assert (
        expert.material.skills["Vera"]["crop"].understanding
        > trained.material.skills["Vera"]["crop"].understanding
    )
