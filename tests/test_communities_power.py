import pytest
from operations import complete_activity, inn_layout

from living_world.domain import accounts
from living_world.domain.state import DAY, Command, H, Invalid, Task, World
from living_world.settings.coast import opening
from living_world.simulation import (
    activities,
    appeals,
    arrivals,
    clock,
    mandates,
    plans,
    play,
    politics,
)
from living_world.simulation.decisions import disabled


def act(w: World, n: str, verb: str, item: str = "", target: str = "", units: int = 1) -> None:
    assert complete_activity(w, n, verb, item, target, units)


def test_assent_and_competing_claims() -> None:
    w = opening()
    assert w.economy.fields["old pasture"].owner == "Hugh"
    plans.review(w, "Giles", disabled, submit=clock.begin)
    assert "pasture" not in w.people["Giles"].known_docs
    clock.advance(w, w.tasks["Giles"].due)
    assert "pasture" in w.people["Giles"].known_docs
    clock.advance(w, DAY)
    clock.advance(w, w.tasks["Giles"].due)
    petition = next(o for o in w.civic.hearings if o.person == "Giles")
    assert petition.subject == "pasture"
    act(w, "Nico", "support", target="Giles")
    with pytest.raises(Invalid):
        act(w, "Nico", "oppose", target="Giles")
    politics.hearing(w, petition, submit=clock.begin)
    assert w.economy.fields["old pasture"].owner == "Giles"
    with pytest.raises(Invalid):
        act(w, "Mira", "inspect", "pasture")
    with pytest.raises(Invalid):
        act(w, "Mira", "petition", "pasture")
    with pytest.raises(Invalid):
        act(w, "Mira", "petition", "diamonds")
    w = opening()
    play.enter(w, "Ruan", "")
    act(w, "Ewan", "nominate", target="Ruan")
    assert w.stopping and "support Ewan" in play.suggestions(w)
    refused = w.model_copy(deep=True)
    for z, stance in [(w, "support"), (refused, "oppose")]:
        act(z, "Ruan", stance, target="Ewan")
        politics.hearing(z, z.civic.hearings[0], submit=clock.begin)
        z.check()
    assert w.civic.custody["lease"] == "Ruan" and refused.civic.custody["lease"] == "Ewan"


def test_power_finance_and_effects_of_ballots() -> None:
    w = opening()
    for v in ("tax", "mint", "divert", "retire", "arrest", "free"):
        with pytest.raises(Invalid):
            act(w, "Mira", v)
    with pytest.raises(Invalid):
        act(w, "Ada", "tax", units=25)
    act(w, "Ada", "tax", units=12)
    accounts.endow(w, "Ada", 0, {"iron": 1, "wood": 1})
    act(w, "Ada", "mint", units=10)
    act(w, "Ada", "retire", units=5)
    with pytest.raises(Invalid):
        act(w, "Ada", "retire", units=8)
    assert w.civic.issued == 5
    act(w, "Mira", "audit")
    act(w, "Ada", "divert", units=8)
    assert "Mira" not in w.events[-1].audience
    with pytest.raises(Invalid):
        act(w, "Mira", "denounce", target="Ada")
    act(w, "Mira", "audit")
    act(w, "Mira", "denounce", target="Ada")
    for subject in ("road", "relief", "levy", "complaint", "election"):
        act(w, "Jon", "petition", subject, "Ada")
        act(w, "Mira", "support", target="Jon")
        politics.hearing(w, w.civic.hearings[0], submit=clock.begin)
        if subject == "road":
            assert not w.civic.construction["Greyhaven"]
            clock.advance(w, w.at + 2 * H)
        if subject == "complaint":
            assert "Ada" in w.civic.imprisoned
            w.at += DAY
            politics.release(w)
            assert "Ada" not in w.civic.imprisoned
    assert w.counters["election"] and w.civic.construction["Greyhaven"]
    clock.block(w, "road", 5)
    clock.begin(w, Task(actor="Ada", verb="repair road"))
    clock.advance(w, w.at + 2 * H)
    assert w.blocked["road"] == w.day + 3
    if "Mira" in w.tasks:
        clock.advance(w, w.tasks["Mira"].due)
    act(w, "Mira", "challenge")
    # Another resident may already have petitioned about the blocked road.
    [challenge] = [h for h in w.civic.hearings if h.person == "Mira" and h.subject == "election"]
    pending = [h for h in w.civic.hearings if h != challenge]
    w.people["Mira"].away = True
    politics.hearing(w, challenge, submit=clock.begin)
    w.people["Mira"].away = False
    assert w.counters["adjourned"] == 1
    assert w.events[-1].kind == "adjourned" and challenge.source in w.events[-1].causes
    assert w.civic.hearings == pending
    w.check()


def test_observed_vs_unobserved_theft() -> None:
    cases = set()
    for seed in range(1, 20):
        w = opening(seed)
        act(w, "Mira", "steal", "food", "Ada")
        seen = "Ada" in w.events[-1].audience
        cases.add(seen)
        if seen:
            assert w.people["Ada"].bonds["Mira"].resentment
            act(w, "Ada", "arrest", target="Mira")
            with pytest.raises(Invalid):
                clock.travel(w, "Mira", "Alderwick")
            act(w, "Ada", "free", target="Mira")
        else:
            with pytest.raises(Invalid):
                act(w, "Ada", "arrest", target="Mira")
        w.check()
    assert cases == {True, False}


def test_combat_is_a_choice_even_at_the_boundary() -> None:
    w = opening()
    play.enter(w, "Mira", "")
    act(w, "Ewan", "threaten", target="Mira")
    assert "parley" in play.suggestions(w)
    start = w.at
    assert start == 60
    passive = w.model_copy(deep=True)
    for _ in range(3):
        play.step(passive, Command(kind="wait", until=start + 120), disabled)
    assert all(e.actor != "Mira" for e in passive.events if e.kind == "blow")
    with pytest.raises(Invalid):
        act(w, "Mira", "strike", target="Ada")
    act(w, "Mira", "defend")
    play.step(w, Command(kind="action", text="strike Ewan"), disabled)
    blow = w.events[-1]
    assert blow.kind == "blow" and blow.actor == "Ewan" and w.at == start + 60
    assert w.civic.army and w.civic.army.striker == "Mira"
    play.step(w, Command(kind="wait", until=start + 72), disabled)
    blow = w.events[-1]
    assert blow.kind == "blow" and blow.actor == "Mira" and blow.check and "Ewan" in blow.text
    assert w.at == start + 72
    play.step(w, Command(kind="direction", text="I concede"), disabled)
    assert not w.civic.army
    with pytest.raises(Invalid):
        act(w, "Mira", "parley")
    w.check()


@pytest.mark.parametrize("mode", ["raid", "deal", "recall", "starve", "block", "defend"])
def test_conflict_from_muster_to_aftermath(mode: str) -> None:
    w = opening()
    with pytest.raises(Invalid):
        politics.begin(w, "Mira", "Alderwick", True)
    politics.begin(w, "Hugh", "Greyhaven", True)
    a = w.civic.army
    assert a and len(a.party) > 1 and not a.defenders and "Ada" not in w.events[-1].audience
    assert all(w.tasks[n].verb == "confrontation" for n in a.party)
    if mode == "deal":
        with pytest.raises(Invalid, match="opposing"):
            act(w, "Hugh", "parley")
        clock.advance(w, 12 * H)
        act(w, "Hugh", "parley")
        assert any(e.kind == "parley" and e.check for e in w.events)
    elif mode == "recall":
        act(w, "Hugh", "withdraw")
    elif mode == "starve":
        for n in a.party:
            accounts.consume(w, n, "food", w.people[n].inventory["food"])
            w.people[n].hunger = 2
    elif mode == "block":
        clock.block(w, "road", 2)
    elif mode == "defend":
        with pytest.raises(Invalid):
            act(w, "Ada", "defend")
        clock.advance(w, 6 * H)
        assert all(name in w.travel for name in a.party) and not a.defenders
        with pytest.raises(Invalid):
            act(w, "Ada", "defend")
        clock.advance(w, a.due)
        assert len(a.defenders) > 1 and all(w.people[name].town == a.opponent for name in a.party)
        act(w, "Ada", "defend")
        assert "Ada" in a.defenders
    clock.advance(w, 23 * H + 60)
    assert w.civic.army is None and w.counters["aftermath"]
    if mode in {"starve", "block", "recall"}:
        assert not w.counters.get("blow")
    if mode == "raid":
        assert a.rounds == 6 and w.counters["blow"] == 6
    w.check()


def test_project_limits_and_blocked_plans() -> None:
    w = opening()
    p = w.people["Nico"]
    p.arrears = 70
    plans.review(w, "Nico", disabled, submit=clock.begin)

    assert not mandates.member(w, "Nico", "guard") and p.work != "porter"
    p = w.people["Ari"]
    p.skills["forge"] = 9
    p.goal = "guard"
    p.hunger = 4
    p.needs = plans.motives(w, p)
    clock.block(w, "road", 10)
    opts = plans.alternatives(w, "Ari")
    assert {
        "apply for watch",
        "use my strongest trade",
        "petition for relief",
        "petition for road repairs",
    } <= opts.keys()
    for option in ("use my strongest trade", "apply for watch", "support a common table"):
        plans.implement(w, "Ari", option, submit=clock.begin)
        if "Ari" in w.tasks:
            clock.advance(w, w.tasks["Ari"].due)
    w.treasury["Alderwick"] = 0
    with pytest.raises(Invalid, match="funded"):
        plans.implement(w, "Ari", "apply for watch", submit=clock.begin)
    w.people["Ewan"].town = "Alderwick"
    assert plans.implement(w, "Ewan", "repay a creditor", submit=clock.begin)
    # The isolated date jumps below must not skip a pending employment response.
    w = opening()
    w.people["Giles"].town = "Greyhaven"
    for t in (1, 8, 15, 22):
        w.at = t * DAY
        plans.review(w, "Giles", disabled, submit=clock.begin)
    f = w.people["Giles"].focus
    assert f and f.status == "dormant" and f.attempts == 3
    w.people["Ari"].inventory["food"] = 0
    w.people["Ari"].hunger = 4
    appeals.request_help(w, submit=clock.begin)
    assert "Ari" not in w.appeals
    clock.advance(w, w.tasks["Ari"].due)
    assert "Ari" in w.appeals


def test_desperation_offers_a_risk_without_revealing_a_purse() -> None:
    w = opening()
    p = w.people["Mira"]
    p.hunger = 5
    p.traits.update(risk=100, honesty=0)
    p.contacts["Ada"] = 0
    p.needs = plans.motives(w, p)
    accounts.consume(w, "Mira", "food", p.inventory["food"])
    option = "try stealing a meal from Ada"
    assert option in plans.alternatives(w, "Mira")
    accounts.consume(w, "Ada", "food", w.people["Ada"].inventory["food"])
    assert option in plans.alternatives(w, "Mira")
    plans.implement(w, "Mira", option, submit=clock.begin)
    clock.advance(w, w.tasks["Mira"].due)
    assert w.events[-1].kind == "blocked" and not p.inventory.get("food")
    accounts.endow(w, "Ada", 0, {"food": 1})
    plans.implement(w, "Mira", option, submit=clock.begin)
    assert not p.inventory.get("food")
    clock.advance(w, w.tasks["Mira"].due)
    assert p.inventory.get("food") == 1
    act(w, "Ada", "divert")
    act(w, "Mira", "audit")
    option = "report Ada to the chair"
    assert option in plans.alternatives(w, "Mira")
    plans.implement(w, "Mira", option, submit=clock.begin)
    clock.advance(w, w.tasks["Mira"].due)
    assert w.tasks["Mira"].verb == "petition" and not w.civic.hearings
    clock.advance(w, w.tasks["Mira"].due)
    assert w.civic.hearings[0].subject == "complaint"
    act(w, "Ada", "toll", units=3)
    assert w.civic.toll["Greyhaven"] == 3
    act(w, "Ada", "toll", "abolish")
    assert not w.civic.toll["Greyhaven"]
    w.check()


def test_roof_time_and_outside_reach() -> None:
    w = opening()
    play.enter(w, "Ewan", "")
    assert "repair roof" in play.inquiry(w, "shelter")
    assert play.parse(w, "ship 2 fish outside", "", disabled).target == "outside"
    play.step(w, Command(kind="action", text="work fish"), disabled)
    assert w.at == 4 * H
    w.check()


def test_water_reserve_cost_and_consent() -> None:
    from living_world.simulation import production

    w = opening()
    # Hold the chair in both branches. An autonomous Ada could reverse open use
    # when she sees the shortage before the day's first shift.
    play.enter(w, "Ada", "")
    with pytest.raises(Invalid):
        act(w, "Jon", "reserve", "water")
    act(w, "Jon", "petition", "water")
    act(w, "Vera", "support", target="Jon")
    act(w, "Ada", "support", target="Jon")
    w.stopping = 0
    w.stop_reason = ""
    politics.hearing(w, w.civic.hearings[0], submit=clock.begin)
    assert "priority" in play.inquiry(w, "spring")
    act(w, "Ada", "reserve", "abolish")
    assert "Work draws first" in play.inquiry(w, "water")
    spring = w.economy.land["Greyhaven"].resources["water"]
    production.withdraw(spring, spring.stock - 30)
    spring.growth = 0
    w.routines = True
    reserved = w.model_copy(deep=True)
    act(reserved, "Ada", "reserve", "water")
    for branch in (w, reserved):
        while branch.at < DAY:
            branch.stopping = 0
            clock.advance(branch, DAY)
        assert "spring" in branch.stop_reason or any(
            e.kind == "shortage" and "spring" in e.text for e in branch.events
        )
        branch.check()
    assert reserved.counters["drinking reserve"] == 1
    assert not sum("short of water" in e.text for e in reserved.events)
    assert sum("short of water" in e.text for e in w.events) > 0
    assert reserved.economy.work != w.economy.work


@pytest.mark.parametrize("choice", ["raid", "withdraw", "parley", "cut", "refuse"])
@pytest.mark.parametrize("central", [True, False])
def test_armed_column_alternatives_in_player_time(choice: str, central: bool) -> None:
    w = inn_layout(central)
    play.enter(w, "Hugh", "")
    if choice == "refuse":
        w.civic.mandate["Alderwick"] = 0
        for p in w.people.values():
            p.traits["loyalty"] = 20
    if choice == "cut":
        clock.block(w, "road", 2)
    play.step(w, Command(kind="action", text="raid Greyhaven"), disabled)
    if choice == "parley":
        while w.civic.army and w.civic.army.phase != "engaged":
            play.step(w, Command(kind="wait", until=w.civic.army.due), disabled)
    if choice in ("parley", "withdraw"):
        play.step(w, Command(kind="action", text=choice), disabled)
    while w.at < 23 * H:
        play.step(w, Command(kind="wait", until=23 * H), disabled)
    # Account for the wages of actual daytime workers in both towns.
    balances = {k: v + w.economy.payroll.get(k, 0) for k, v in w.treasury.items()}
    if choice in ("raid", "parley"):
        wounded = {"Cato", "Fenn", "Sol"} if central else {"Nell", "Hale", "Maud", "Fenn"}
        if not central and choice == "raid":
            wounded.add("Linn")
        assert {n for n in w.living() if w.people[n].health < 100} == wounded
        assert all(w.people[n].health == 85 for n in wounded)
        if choice == "raid":
            assert w.blocked["road"] == 3 and balances == {"Greyhaven": 1242, "Alderwick": 1258}
        else:
            assert w.counters["blow"] == 5 and w.counters["parley"] == 1
    else:
        assert not w.counters.get("blow") and all(v == 1250 for v in balances.values())
    w.check()


def test_grain_import_needs_signature_stock_time_and_money() -> None:
    from living_world.simulation import freight

    w = opening()
    play.enter(w, "Mira", "")
    shop = "Greyhaven market"
    e = w.economy
    accounts.consume(w, shop, "grain", e.stock[shop]["grain"] - 455)
    assert "reserve grain" in play.suggestions(w)
    with pytest.raises(Invalid):
        act(w, "Jon", "reserve", "grain")
    act(w, "Jon", "petition", "grain")
    act(w, "Vera", "support", target="Jon")
    agreed = w.model_copy(deep=True)
    politics.hearing(w, w.civic.hearings[0], submit=clock.begin)
    assert "grain Greyhaven" not in w.civic.service
    act(agreed, "Mira", "support", target="Jon")
    politics.hearing(agreed, agreed.civic.hearings[0], submit=clock.begin)
    assert "reserve cancel" in play.inquiry(agreed, "grain")
    act(w, "Mira", "reserve", "grain")
    with pytest.raises(Invalid):
        act(w, "Mira", "reserve", "grain")
    source = w.civic.service["grain Greyhaven"]
    before = e.cash[shop]
    w.blocked["outside"] = 2
    w.at = DAY
    freight.draw_grain(w, "Greyhaven", submit=clock.begin)
    assert not e.freight and e.cash[shop] == before and w.events[-1].kind == "unfilled order"
    w.at = 2 * DAY
    freight.draw_grain(w, "Greyhaven", submit=clock.begin)
    scheduled = w.tasks["Mira"]
    assert not e.freight and scheduled.agreement == source
    play.step(w, Command(kind="wait", until=scheduled.due, text="until finished"), disabled)
    assert any(source in e.causes and e.kind == "dispatch" for e in w.events)
    assert e.stock[shop]["grain"] == 455 and e.cash[shop] == before - 9
    assert len(e.freight) == 1 and e.freight[0].units == 25
    w.at = 3 * DAY
    freight.draw_grain(w, "Greyhaven", submit=clock.begin)
    assert len(e.freight) == 1
    act(w, "Mira", "reserve", "cancel")
    w.at = e.freight[0].due
    arrivals.receive(w)
    assert e.stock[shop]["grain"] == 480 and not e.freight
    w.check()
    accounts.transfer(agreed, shop, "Mira", "coins", agreed.economy.cash[shop])
    agreed.at = 2 * DAY
    freight.draw_grain(agreed, "Greyhaven", submit=clock.begin)
    assert not agreed.economy.freight
    agreed.at = 31 * DAY
    freight.draw_grain(agreed, "Greyhaven", submit=clock.begin)
    assert "grain Greyhaven" not in agreed.civic.service
    assert "lapsed" in agreed.events[-1].text
    agreed.check()


@pytest.mark.parametrize("backed", [True, False])
def test_same_incident_cannot_reopen_after_verdict_but_new_evidence_can(backed: bool) -> None:
    w = opening()
    option = "report Ada to the chair"
    act(w, "Ada", "divert")
    first = w.serial
    for name in ("Mira", "Jon"):
        act(w, name, "audit")
        w.people[name].needs = plans.motives(w, w.people[name])
        assert option in plans.alternatives(w, name)
    plans.implement(w, "Mira", option, submit=clock.begin)
    clock.advance(w, w.tasks["Mira"].due)
    assert w.tasks["Mira"].verb == "petition" and not w.civic.hearings
    clock.advance(w, w.tasks["Mira"].due)
    assert option not in plans.alternatives(w, "Mira")
    if backed:
        act(w, "Jon", "support", target="Mira")
    politics.hearing(w, w.civic.hearings[0], submit=clock.begin)
    assert first in w.events[-2].causes and w.civic.adjudicated[first] == w.serial
    assert ("Ada" in w.civic.imprisoned) == backed
    # Include the auditors' actual rest after the sentence expires.
    clock.advance(w, DAY + 3 * H)
    assert "Ada" not in w.civic.imprisoned
    clock.advance(w, DAY + 4 * H)
    for auditor in ("Jon", "Mira"):
        if auditor in w.tasks:
            assert w.tasks[auditor].verb == "rest"
            activities.stop(w, auditor)
    assert not {"Ada", "Mira", "Jon"}.intersection(w.tasks)
    w = World.model_validate_json(w.model_dump_json())
    for name in ("Mira", "Jon"):
        act(w, name, "audit")
        assert w.civic.suspicion[name]["Ada"] == first
        assert option not in plans.alternatives(w, name)
        with pytest.raises(Invalid):
            act(w, name, "denounce", target="Ada")
    act(w, "Ada", "divert")
    second = w.serial
    act(w, "Mira", "audit")
    assert politics.fresh_evidence(w, "Mira", "Ada") == second
    assert option in plans.alternatives(w, "Mira")
    assert option not in plans.alternatives(w, "Jon")
    w.check()
