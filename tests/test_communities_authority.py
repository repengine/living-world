"""Matched authority, experience and mobility controls on a fresh map."""

import pytest
from operations import complete_activity

from living_world.domain import accounts
from living_world.domain.state import DAY, Command, H, Invalid, Task, World
from living_world.domain.ties import bond
from living_world.settings.coast import opening
from living_world.simulation import (
    activities,
    appeals,
    arrivals,
    assistance,
    clock,
    freight,
    kin,
    offices,
    play,
    politics,
)
from living_world.simulation.decisions import disabled


def request_round(w: World) -> None:
    appeals.request_help(w, submit=clock.begin)
    latest = max((t.due for t in w.tasks.values() if t.verb == "request"), default=w.at)
    if latest > w.at:
        clock.advance(w, latest)


def vote(w: World, n: str, subject: str, target: str = "") -> None:
    politics.petition(w, n, subject, target)
    complete_activity(w, "Ruan", "support", "", n, 1)


@pytest.mark.parametrize("available", [True, False])
def test_conflicted_chair_cannot_block_a_witnessed_recall(available: bool) -> None:
    w = opening()
    town = w.towns[0]
    w.civic.leaders[town] = "Mira"
    complete_activity(w, "Alys", "challenge", "", "", 1)
    politics.petition(w, "Ruan", "election", "")
    assert len(w.civic.hearings) == 1
    hearing = w.civic.hearings[0]
    assert hearing.support == ["Alys", "Ruan"]
    if not available:
        w.people["Mira"].away = True
    politics.hearing(w, hearing, submit=clock.begin)
    assert w.civic.leaders[town] not in {"", "Mira"} and not w.civic.votes
    assert next(e.actor for e in w.events if e.kind == "ballot") not in {"Mira", "Alys"}
    assert w.economy.markets[town].delegate == "Mira"
    w.check()


def test_opposition_and_player_abstention_survive_replay() -> None:
    w = opening()
    w.player = "Mira"
    town = w.towns[0]
    vote(w, "Alys", "election")
    complete_activity(w, "Bess", "oppose", "", "Alys", 1)
    objection = w.serial
    saved = World.model_validate_json(w.model_dump_json())
    for x in (w, saved):
        politics.hearing(x, x.civic.hearings[0], submit=clock.begin)
        vote_event = next(e for e in x.events if e.kind == "ballot")
        assert objection in vote_event.causes
        assert vote_event.changes["Bess"] == -1 and "Mira" not in vote_event.changes
        assert x.civic.leaders[town] == "Ada"
    assert saved.model_dump_json() == w.model_dump_json()


def test_vacancy_and_unwilling_successor() -> None:
    w = opening()
    town = w.towns[0]
    w.civic.leaders[town] = ""
    vote(w, "Alys", "election")
    politics.hearing(w, w.civic.hearings[0], submit=clock.begin)
    assert w.civic.leaders[town]
    vote(w, "Alys", "delegate", "Cato")
    refusal = w.model_copy(deep=True)
    refusal.people["Cato"].traits.update(ambition=0, diligence=0)
    abstain = w.model_copy(deep=True)
    abstain.player = "Cato"
    for z in (abstain, refusal):
        politics.hearing(z, z.civic.hearings[0], submit=clock.begin)
        assert z.economy.markets[town].delegate == "Mira"
    politics.hearing(w, w.civic.hearings[0], submit=clock.begin)
    assert w.economy.markets[town].delegate == "Cato"
    assert "delegate Greyhaven" in w.people["Cato"].known_docs
    assert complete_activity(w, "Cato", "resign", "delegate", "", 1)
    assert w.economy.markets[town].delegate != "Cato"
    with pytest.raises(Invalid):
        complete_activity(w, "Cato", "resign", "delegate", "", 1)


def test_paid_freight_and_estate_are_independent_of_eligibility() -> None:
    w = opening()
    t = w.towns[0]
    key = t + " market"
    accounts.consume(w, key, "grain", w.economy.stock[key]["grain"] - 5)
    w.at = 8 * H
    freight.commission(w, "Mira", True)
    freight.draw_grain(w, t, submit=clock.begin)
    clock.advance(w, w.tasks["Mira"].due)
    lot = w.economy.freight[0]
    balance = w.economy.cash[key]
    kin.bequeath(w, "Mira", "Effie")
    kin.death(w, "Mira", "illness")
    assert w.society.estates["Mira"] == "Effie"
    successor = freight.authorized(w, t)
    assert successor and successor != "Effie"
    assert not w.civic.service.get("grain " + t)
    w.at = lot.due
    arrivals.receive(w)
    arrivals.receive(w)
    assert w.economy.stock[key]["grain"] == 5 + lot.units
    assert w.economy.cash[key] == balance and not w.economy.freight
    assert w.events[-1].causes == [lot.source]
    w.check()


def test_road_petition_rechecks_work_and_funds() -> None:
    w = opening()
    town = w.towns[0]
    w.blocked["road"] = 100
    politics.petition(w, "Alys", "road", "")
    with pytest.raises(Invalid):
        complete_activity(w, "Effie", "support", "", "Alys", 1)
    politics.petition(w, "Ruan", "road", "")
    idle = w.model_copy(deep=True)
    for p in idle.people.values():
        p.labor = 0
    poor = w.model_copy(deep=True)
    accounts.transfer(poor, town, "Ada", "coins", poor.treasury[town])
    for z in (w, idle, poor):
        before = z.treasury[town]
        politics.hearing(z, z.civic.hearings[0], submit=clock.begin)
        assert z.blocked["road"] == 100
        assert bool(z.tasks) == (z is w)
        if z is w:
            (t,) = z.tasks.values()
            order = t.commission
            assert order and t.due == z.at + 2 * H and t.actor == order.worker
            assert t.holds[town]["coins"] == order.price + order.wage == before - z.treasury[town]
            coins = z.people[t.actor].coins
            cancelled = z.model_copy(deep=True)
            cancelled.economy.markets[town].suspended = True
            clock.advance(cancelled, t.due)
            assert cancelled.blocked["road"] == 100 and cancelled.treasury[town] == before
            assert cancelled.people[t.actor].coins == coins and not cancelled.economy.occupied
            cancelled.check()
            clock.advance(z, t.due)
            assert z.blocked["road"] == 98 and z.people[t.actor].coins == coins + order.wage
            assert before - z.treasury[town] == order.price + order.wage
        else:
            assert z.treasury[town] == before
        z.check()


def test_accounts_and_authorized_spending_are_distinct() -> None:
    w = opening()
    t = w.towns[0]
    shop = t + " market"
    complete_activity(w, "Ada", "divert", "", "", 1)
    vote(w, "Alys", "accounts")
    politics.hearing(w, w.civic.hearings[0], submit=clock.begin)
    assert w.civic.suspicion["Alys"]["Ada"]
    accounts.consume(w, shop, "grain", w.economy.stock[shop]["grain"])
    before = w.treasury[t]
    other = w.economy.cash[shop]
    vote(w, "Alys", "purchase")
    withheld = w.model_copy(deep=True)
    withheld.player = "Ada"
    for z in (w, withheld):
        politics.hearing(z, z.civic.hearings[0], submit=clock.begin)
        assert (z.treasury[t] < before) == (z is w)
        assert z.economy.cash[shop] == other
        assert not z.economy.freight
        assert ("Ada" in z.tasks) == (z is w)
        clock.advance(z, z.at + 2 * H)
        assert bool(z.economy.freight) == (z is w)
        z.check()


def test_direct_help_requires_capacity_at_delivery() -> None:
    w = opening()
    w.people["Ruan"].traits["empathy"] = 100
    appeals.open_request(w, "Alys", "coins", 1, "Ruan", submit=clock.begin)
    idle = w.model_copy(deep=True)
    idle.people["Ruan"].labor = 0
    jailed = w.model_copy(deep=True)
    jailed.civic.imprisoned["Ruan"] = 2 * DAY
    for z in (w, idle, jailed):
        clock.advance(z, 17 * H - 1)
        donor = z.people["Ruan"]
        coins, hours = donor.coins, donor.labor
        before = z.people["Alys"].coins
        clock.advance(z, 17 * H)
        assert ("Ruan" in z.tasks) == (z is not jailed)
        if z is not jailed:
            task = z.tasks["Ruan"]
            assert task.holds == {"Ruan": {"coins": 1}} and task.due == 17 * H + 60
        assert z.people["Alys"].coins == before
        assert donor.coins == coins - int(z is not jailed)
        clock.advance(z, 18 * H)
        assert donor.labor == hours and z.people["Alys"].coins - before == int(z is not jailed)
        result = next(e for e in z.events if e.number == z.people["Alys"].last_appeal)
        assert result.kind == ("unmet" if z is jailed else "resolved")
        assert result.actor == "Alys" and result.at == (18 * H if z is jailed else 17 * H + 60)
        assert "Alys" not in z.appeals


def test_explanation_revision_and_failure_are_not_interchangeable() -> None:
    w = opening()
    appeals.open_request(w, "Alys", "food", 2, "Ruan", submit=clock.begin)
    w.player = "Ruan"
    complete_activity(w, "Ruan", "volunteer", "", "Alys", 1)
    accounts.consume(w, "Ruan", "food", w.people["Ruan"].inventory["food"])
    broken = w.model_copy(deep=True)
    complete_activity(w, "Ruan", "explain", "", "Alys", 1)
    clock.advance(w, 18 * H)
    assert w.appeals["Alys"].revised
    blocked = w.model_copy(deep=True)
    accounts.transfer(w, "Greyhaven market", "Ruan", "food", 2)
    assert w.tasks["Alys"].verb == "rest"
    with pytest.raises(Invalid, match="unavailable"):
        clock.begin(w, Task(actor="Ruan", verb="answer", target="Alys", item="food", units=2))
    assert w.people["Ruan"].inventory["food"] == 2
    clock.advance(w, DAY)
    assert w.at == 19 * H and "eat 2" in w.stop_reason
    # Ruan keeps both portions for the revised promise.
    play.step(w, Command(kind="wait", until=DAY), disabled)
    assert w.at == DAY and "Alys" not in w.tasks
    complete_activity(w, "Ruan", "answer", "food", "Alys", 2)
    clock.advance(broken, 18 * H)
    # Follow the actual extension through the shortage warning and its deadline.
    deadline = blocked.appeals["Alys"].due
    clock.advance(blocked, deadline)
    assert blocked.stopping and blocked.at == 19 * H and "Before midnight" in blocked.stop_reason
    play.step(blocked, Command(kind="wait", until=deadline), disabled)
    assert blocked.stopping and blocked.at == DAY
    while blocked.at < deadline:
        before = blocked.at
        play.step(blocked, Command(kind="wait", until=deadline), disabled)
        assert blocked.at > before
    assert blocked.at == deadline and "Alys" not in blocked.appeals
    assert (
        w.people["Alys"].bonds["Ruan"].trust
        > blocked.people["Alys"].bonds["Ruan"].trust
        > broken.people["Alys"].bonds["Ruan"].trust
    )
    assert (
        w.counters["resolved"]
        and blocked.counters["missed delivery"]
        and broken.counters["unkept word"]
    )


def test_unmet_request_reconsiders_new_danger_and_records_refusal() -> None:
    w = opening()
    p = w.people["Alys"]
    appeals.open_request(w, p.name, "coins", 1, "Ruan", submit=clock.begin)
    complete_activity(w, "Ruan", "refuse", "", p.name, 1)
    [refusal] = [e.number for e in w.events if e.kind == "refusal" and e.actor == "Ruan"]
    [review] = [e for e in w.events if e.kind == "help review" and e.actor == p.name]
    assert refusal in review.causes and not review.choice
    clock.advance(w, 18 * H)
    failure = p.last_appeal
    unresolved = next(e for e in w.events if e.number == failure)
    assert unresolved.kind == "unmet" and unresolved.actor == p.name and refusal in unresolved.causes
    assert review.number in unresolved.causes
    # Interrupt rest to test a renewed request and a different responder.
    for actor in [p.name, "Mira"]:
        assert w.tasks[actor].verb == "rest"
        activities.stop(w, actor)
    p.thirst = 2
    request_round(w)
    assert w.appeals[p.name].item == "water" and failure in w.events[-1].causes
    complete_activity(w, "Mira", "answer", "water", p.name, 1)
    assert w.economy.jar[p.name] == 1
    request_round(w)
    assert p.name not in w.appeals
    w.check()


def test_help_and_retracted_accusations_change_the_next_contact() -> None:
    w = opening()
    p = w.people["Alys"]
    p.traits["pride"] = 100
    bond(p, "Ruan").trust = 8
    bond(p, "Mira").trust = 6
    assert appeals.preferred(w, p.name) == "Ruan"
    complete_activity(w, "Bess", "accuse", "Ruan", p.name, 1)
    assert appeals.preferred(w, p.name) == "Mira"
    complete_activity(w, "Bess", "correct", "Ruan", p.name, 1)
    assert appeals.preferred(w, p.name) == "Ruan"
    complete_activity(w, "Mira", "aid", "food", p.name, 1)
    assert appeals.preferred(w, p.name) == "Mira"
    prior = p.bonds["Mira"].last
    appeals.open_request(w, p.name, "food", 1, submit=clock.begin)
    assert w.appeals[p.name].witnesses == ["Alys", "Mira"]
    assert prior in w.events[-1].causes


def test_cross_town_estate_awaits_collection_and_successor() -> None:
    w = opening()
    p = w.people["Kit"]
    kin.bequeath(w, "Ewan", "Kit")
    clock.begin(w, Task(actor=p.name, verb="travel", item=w.towns[1]))
    clock.advance(w, w.travel[p.name].due)
    assert w.economy.assets["Kit nets"].town == p.town == w.towns[1]
    w.blocked["road"] = 10
    before = p.inventory.copy()
    kin.death(w, "Ewan", "illness")
    assert p.inventory == before and not p.estate_source
    depot = next(iter(w.society.deposits))
    assert w.economy.stock[depot]["food"] == 7
    kin.death(w, "Kit", "illness")
    heir = w.society.deposits[depot].owner
    assert heir != "Kit"
    assert w.people[heir].town == w.towns[0]
    clock.advance(w, DAY)
    n = w.people[heir].inventory["food"]
    assert w.economy.assets["Ewan nets"].depot == depot
    assert not w.economy.stock[depot]["food"] and w.tasks[heir].verb == "collect"
    assert w.tasks[heir].holds[depot]["food"] == 7
    clock.advance(w, w.tasks[heir].due)
    assert w.people[heir].inventory["food"] == n + 7
    assert depot not in w.society.deposits
    w.check()


def test_lodging_refusal_and_player_consent() -> None:
    w = opening()
    w.player = "Jon"
    complete_activity(w, "Alys", "shelter", "", "Jon", 1)
    with pytest.raises(Invalid):
        complete_activity(w, "Alys", "relocate", target="Jon")
    complete_activity(w, "Jon", "host", "", "Alys", 1)
    complete_activity(w, "Alys", "relocate", target="Jon")
    assert w.people["Alys"].home == w.people["Jon"].home
    w.player = ""
    w.people["Mira"].hunger = 10
    complete_activity(w, "Alys", "shelter", "", "Mira", 1)
    assert "Alys" not in w.society.lodging
    assert w.events[-1].kind == "lodging refused"
    w.check()


def test_evacuate_pair_respects_provisions_road_time_and_return() -> None:
    w = opening()
    for k in ("Ruan", "Alys"):
        w.people[k].contacts["Willa"] = 0
        w.people[k].addresses["Willa"] = "Alderwick"
        complete_activity(w, k, "shelter", "", "Willa", 1)
    w.at = DAY
    kin.daily(w, submit=clock.begin)
    w.at = 2 * DAY
    kin.daily(w, submit=clock.begin)
    p = w.people["Ruan"]
    p.debts["Mira"] = 2
    w.blocked["road"] = 3
    with pytest.raises(Invalid, match="road"):
        complete_activity(w, p.name, "evacuate", "", "Alys", 1)
    assert not w.travel
    w.blocked.clear()
    empty = w.model_copy(deep=True)
    accounts.consume(empty, "Alys", "food", empty.people["Alys"].inventory["food"])
    with pytest.raises(Invalid, match="meal"):
        complete_activity(empty, p.name, "evacuate", "", "Alys", 1)
    assert not empty.travel
    from living_world.domain.state import Task

    t = Task(actor=p.name, verb="evacuate", target="Alys")
    clock.begin(w, t)
    assert not w.travel and t.participants == ["Alys"] and not t.passive
    assert w.tasks["Alys"].effort == 1 and t.holds == {"Ruan": {"food": 1}, "Alys": {"food": 1}}
    denied = w.model_copy(deep=True)
    denied.blocked["road"] = 3
    revoked = w.model_copy(deep=True)
    revoked.people["Alys"].reputation[p.name] = -90
    for halted in (denied, revoked):
        clock.advance(halted, t.due)
        assert not halted.travel and halted.counters["blocked"]
        assert halted.people["Alys"].inventory["food"] == w.people["Alys"].inventory["food"] + 1
        halted.check()
    clock.advance(w, t.due)
    assert set(w.travel) == {"Ruan", "Alys"}
    delayed = w.model_copy(deep=True)
    delayed.blocked["road"] = 3
    w.player = p.name
    for z in (w, delayed):
        outward = max(t.due for t in z.travel.values()) - z.at
        clock.advance(z, z.at + outward)
        if z is delayed:
            assert set(z.travel) == {"Ruan", "Alys"}
            assert all(t.due == z.at + outward for t in z.travel.values())
            clock.advance(z, z.at + outward)
        for k in ("Ruan", "Alys"):
            assert z.people[k].home == ("Salt steps" if z is delayed else "Reed farm")
        assert not z.society.lodging
        z.check()
    p.labor = 8
    complete_activity(w, p.name, "return", "", "", 1)
    clock.advance(w, w.travel[p.name].due)
    assert p.home == "Salt steps" and p.debts["Mira"] == 2
    w.check()


def test_guardian_can_bring_dependents_but_cannot_abandon_them() -> None:
    w = opening()
    p = w.people["Iona"]
    p.thirst = 2
    p.contacts["May"] = 0
    p.addresses["May"] = "Alderwick"
    kin.daily(w, submit=clock.begin)
    clock.advance(w, 2 * H)
    assert w.society.lodging["Iona"].host == "May"
    w.at = DAY
    kin.daily(w, submit=clock.begin)
    w.at = 2 * DAY
    kin.daily(w, submit=clock.begin)
    party = {"Iona", "Kit", "Effie"}
    assert party <= w.tasks.keys() and not w.travel
    assert set(w.tasks["Iona"].passive) == {"Kit", "Effie"}
    clock.advance(w, w.tasks["Iona"].due)
    assert party <= w.travel.keys()
    turned = w.model_copy(deep=True)
    clock.advance(turned, turned.at + H)
    clock.turn_back(turned, "Iona")
    assert all(turned.travel[n].due == turned.at + H for n in party)
    clock.advance(turned, turned.at + H)
    assert not turned.travel
    assert {
        e.actor
        for e in turned.events
        if e.resolution
        and e.resolution.operation == "travel"
        and e.resolution.attempt in {w.travel[k].cause for k in party}
        and e.resolution.interrupted
        and e.resolution.elapsed == 2 * H
    } == party
    assert all(turned.people[n].home != "Orchard house" for n in party)
    turned.check()
    clock.advance(w, max(t.due for t in w.travel.values()))
    assert all(w.people[k].home == "Orchard house" for k in ("Iona", "Kit", "Effie"))
    assert w.people["Ewan"].home == "Lark cottage"
    assert p.partner == "Ewan" and w.people["Effie"].guardian == "Iona"
    w.check()


def test_guardianship_requires_an_actual_offer_and_an_eligible_guardian() -> None:
    w = opening()
    with pytest.raises(Invalid):
        complete_activity(w, "Iona", "send", "Effie", "Bess", 1)
    # The other parent has rented a room nearby. No change to the family tree.
    complete_activity(w, "Ewan", "migrate", "", units=1)
    complete_activity(w, "Iona", "send", "Effie", "Ewan", 1)
    child = w.people["Effie"]
    assert child.guardian == "Iona"
    assert w.society.lodging["Effie"].consent
    complete_activity(w, "Iona", "send", "Effie", "Ewan", 1)
    assert child.guardian == "Ewan" and child.home == w.people["Ewan"].home
    assert w.people["Kit"].guardian == "Iona"
    assert child.parents == ["Iona", "Ewan"]
    w.check()


def test_away_passage_is_not_a_free_escape_from_deprivation() -> None:
    w = opening()
    p = w.people["Ruan"]
    p.hunger = 18
    accounts.consume(w, p.name, "food", p.inventory["food"])
    with pytest.raises(Invalid):
        complete_activity(w, p.name, "leave", "", units=7)
    assert p.name in w.living() and p.hunger == 18
    p.health = 11
    accounts.endow(w, p.name, 0, {"food": 1})
    with pytest.raises(Invalid):
        complete_activity(w, p.name, "leave", "", units=7)


def test_explicit_extension_is_bounded_and_authorized_by_requester() -> None:
    w = opening()
    w.player = "Alys"
    complete_activity(w, "Alys", "request", "food", "Ruan", 1)
    complete_activity(w, "Ruan", "volunteer", "", "Alys", 1)
    with pytest.raises(Invalid):
        complete_activity(w, "Ruan", "explain", "", "Alys", 1)
    accounts.consume(w, "Ruan", "food", w.people["Ruan"].inventory["food"])
    with pytest.raises(Invalid):
        complete_activity(w, "Ruan", "answer", "", "Alys", 1)
    complete_activity(w, "Ruan", "explain", "", "Alys", 1)
    with pytest.raises(Invalid):
        complete_activity(w, "Ruan", "delay", "", "Alys", 1)
    complete_activity(w, "Alys", "delay", "", "Ruan", 1)
    assert w.appeals["Alys"].due == 5 * 60 + 30 * H
    with pytest.raises(Invalid):
        complete_activity(w, "Alys", "delay", "", "Ruan", 1)
    with pytest.raises(Invalid):
        complete_activity(w, "Ruan", "volunteer", "", "Alys", 1)


def test_public_and_private_orders_use_only_their_authorized_purses() -> None:
    w = opening()
    t = w.towns[0]
    key = t + " market"
    w.player = "Mira"
    complete_activity(w, "Mira", "reserve", "trade", "", 1)
    assert freight.active(w, t)
    complete_activity(w, "Mira", "reserve", "suspend", "", 1)
    assert not freight.active(w, t)
    with pytest.raises(Invalid):
        clock.begin(w, Task(actor="Mira", verb="purchase", item="grain"))
    balances = (w.economy.cash[key], w.treasury[t], w.people["Mira"].coins)
    clock.begin(w, Task(actor="Mira", verb="order", item="grain", units=6))
    clock.advance(w, w.tasks["Mira"].due)
    assert w.people["Mira"].coins < balances[2]
    assert w.economy.cash[key] == balances[0] and w.treasury[t] == balances[1]
    accounts.consume(w, key, "grain", w.economy.stock[key]["grain"])
    w.player = "Ada"
    clock.begin(w, Task(actor="Ada", verb="purchase", item="grain"))
    clock.advance(w, w.tasks["Ada"].due)
    assert w.treasury[t] < balances[1] and w.economy.cash[key] == balances[0]
    w.check()


def test_succession_hands_down_the_water_order_and_the_right_to_revoke() -> None:
    w = opening()
    t = w.towns[0]
    politics.reserve(w, "Ada", True)
    source = w.civic.service["water " + t]
    expiry = w.economy.water_until[t]
    w.people["Ada"].health = 11
    with pytest.raises(Invalid):
        complete_activity(w, "Ada", "tax", "", "", 3)
    politics.daily(w, submit=clock.begin)
    new = w.civic.leaders[t]
    assert new != "Ada" and "Ada" in w.people[new].readings["chair " + t]
    assert w.civic.service["water " + t] == source and w.economy.water_until[t] == expiry
    politics.reserve(w, new, False)
    assert not w.civic.service["water " + t]
    assert source in w.events[-1].causes


def test_past_sponsor_or_current_delegate_cannot_confer_office_by_proxy() -> None:
    w = opening()
    t = w.towns[0]
    vote(w, "Alys", "delegate", "Cato")
    # Friendship with the sponsor does not accept a post for a reluctant nominee.
    bond(w.people["Cato"], "Alys").trust = 90
    w.people["Cato"].traits.update(ambition=0, diligence=0)
    politics.hearing(w, w.civic.hearings[0], submit=clock.begin)
    assert w.economy.markets[t].delegate == "Mira"
    vote(w, "Alys", "delegate", "Cato")
    complete_activity(w, "Mira", "resign", "delegate", "", 1)
    chosen = w.economy.markets[t].delegate
    politics.hearing(w, w.civic.hearings[0], submit=clock.begin)
    assert w.economy.markets[t].delegate == chosen
    assert "changed hands" in w.events[-1].text


def test_direct_request_for_grain_requires_consent_and_affordable_route() -> None:
    w = opening()
    town = w.towns[0]
    accounts.consume(w, town + " market", "grain", 4100)
    blocked = w.model_copy(deep=True)
    blocked.blocked["outside"] = 30
    held = w.model_copy(deep=True)
    held.player = "Mira"
    for z in (w, blocked, held):
        politics.petition(z, "Alys", "supply", "Mira")
        assert bool(z.civic.service.get("grain " + town)) == (z is w)
        assert not z.civic.hearings
        assert z.events[0].audience == ["Alys", "Mira"]
        z.check()
    assert blocked.counters["supply refusal"]
    assert held.counters == {"supply request": 1}
    with pytest.raises(Invalid):
        politics.petition(w, "Alys", "supply", "Mira")
    with pytest.raises(Invalid):
        politics.petition(held, "Alys", "supply", "Cato")


def test_private_offers_recheck_cost_and_refusals_are_witnessed() -> None:
    w = opening()
    bond(w.people["Mira"], "Ruan").trust = 50
    estranged = w.model_copy(deep=True)
    estranged.people["Mira"].bonds["Ruan"].resentment = 100
    appeals.open_request(estranged, "Ruan", "food", 1, "Mira", submit=clock.begin)
    assert estranged.appeals["Ruan"].refused == ["Mira"]
    appeals.open_request(w, "Ruan", "food", 1, "Mira", submit=clock.begin)
    assert w.appeals["Ruan"].pledged == ["Mira"]
    accounts.consume(w, "Mira", "food", w.people["Mira"].inventory["food"])
    clock.advance(w, 18 * H)
    case = w.appeals["Ruan"]
    assert case.revised and case.blocked["Mira"]
    # Receiving five portions before dinner can leave only two by the
    # next collection. The same supply just before dispatch leaves a surplus.
    early = w.model_copy(deep=True)
    accounts.transfer(early, "Greyhaven market", "Mira", "food", 5)
    clock.advance(early, case.due - H)
    assert early.people["Mira"].inventory["food"] == 2
    assert "Ruan" in early.appeals and not early.counters.get("resolved")
    clock.advance(w, case.due - H - 1)
    accounts.transfer(w, "Greyhaven market", "Mira", "food", 5)
    clock.advance(w, case.due - H)
    assert w.tasks["Mira"].verb == "answer" and w.tasks["Mira"].target == "Ruan"
    assert w.tasks["Mira"].due == w.at + 60 and not w.counters.get("resolved")
    clock.advance(w, case.due)
    assert w.counters["resolved"]
    assert not w.counters.get("unkept word")
    w.check()


def test_rejected_help_does_not_reopen_on_identical_evidence() -> None:
    w = opening()
    p = w.people["Alys"]
    p.hunger = 2
    accounts.consume(w, p.name, "food", p.inventory["food"])
    bond(p, "Mira").trust = 30
    request_round(w)
    complete_activity(w, "Mira", "refuse", "", p.name, 1)
    w.at = w.appeals[p.name].due
    appeals.settle(w, w.appeals[p.name], submit=clock.begin)
    request_round(w)
    assert p.name not in w.appeals
    p.hunger += 1
    request_round(w)
    assert p.name in w.appeals
    w.check()


def test_posted_address_opens_a_route_without_promising_lodging() -> None:
    w = opening()
    p = w.people["Ruan"]
    assert not p.contacts and not p.bonds
    p.thirst = 2
    blocked = w.model_copy(deep=True)
    blocked.blocked["road"] = 7
    dry = w.model_copy(deep=True)
    dry.people["Bo"].thirst = 8
    for z in (w, blocked, dry):
        for day in (0, 1, 2):
            z.at = day * DAY
            kin.daily(z, submit=clock.begin)
            if "Ruan" in z.tasks:
                clock.advance(z, z.tasks["Ruan"].due + H)
        z.check()
    assert "Ruan" in w.travel
    assert w.travel["Ruan"].destination == "Alderwick"
    assert "Ruan" not in blocked.travel
    assert blocked.counters["route unavailable"] == 1
    assert blocked.people["Ruan"].home == blocked.people["Fara"].home
    assert not any(e.kind == "lodging refused" and e.actor == "Bo" for e in blocked.events)
    assert "Ruan" not in dry.travel
    assert dry.counters["lodging refused"]
    assert not any(e.kind == "lodging refused" and "Ruan" in e.audience for e in dry.events)
    assert any(e.kind == "lodging reply" and "Ruan" in e.audience for e in dry.events)


def test_office_claim_and_objection_require_current_authority() -> None:
    w = opening()
    for item in ("delegate", "complaint"):
        with pytest.raises(Invalid):
            politics.petition(w, "Alys", item, "")
    with pytest.raises(Invalid):
        politics.petition(w, "Effie", "road", "")
    politics.petition(w, "Alys", "road", "")
    with pytest.raises(Invalid):
        politics.petition(w, "Alys", "water", "")
    politics.petition(w, "Ruan", "road", "")
    w.player = "Mira"
    politics.hearing(w, w.civic.hearings[0], submit=clock.begin)
    assert "authorized" in w.events[-1].text
    assert not w.civic.construction[w.towns[0]]


def test_empty_mandate_does_not_spend_or_infer_a_player_vote() -> None:
    w = opening()
    t = w.towns[0]
    for n in offices.local(w, t):
        w.people[n].traits.update(ambition=0, diligence=0)
    w.player = "Cato"
    complete_activity(w, "Mira", "resign", "delegate", "", 1)
    assert freight.authorized(w, t) == ""
    cash = w.economy.cash[t + " market"]
    freight.orders(w, t, submit=clock.begin)
    assert w.economy.cash[t + " market"] == cash
    vote(w, "Alys", "delegate", "Cato")
    complete_activity(w, "Cato", "support", "", "Alys", 1)
    politics.hearing(w, w.civic.hearings[0], submit=clock.begin)
    assert freight.authorized(w, t) == "Cato" and not freight.active(w, t)
    w.check()


def test_no_electorate_cannot_record_a_weekly_ballot() -> None:
    w = opening()
    t = w.towns[0]
    w.civic.leaders[t] = ""
    for k in offices.local(w, t):
        w.civic.imprisoned[k] = 30 * DAY
    start = w.serial
    offices.elect(w, t, 0)
    assert w.serial == start and w.civic.leaders[t] == ""
    w.civic.imprisoned.clear()
    offices.elect(w, t, 0)
    assert w.serial > start and w.civic.leaders[t] in offices.eligible(w, t)
    w.check()


def test_unanswered_request_changes_contact_once_without_assigning_blame() -> None:
    w = opening()
    p = w.people["Alys"]
    p.hunger = 4
    accounts.consume(w, p.name, "food", p.inventory["food"])
    bond(p, "Mira").trust = 60
    bond(p, "Ruan").trust = 35
    accounts.consume(w, "Mira", "food", w.people["Mira"].inventory["food"])
    request_round(w)
    first = w.appeals[p.name]
    assert first.peer == "Mira" and not first.refused
    w.at = first.due
    appeals.settle(w, first, submit=clock.begin)
    loss = w.serial
    assert p.bonds["Mira"].trust == 60
    request_round(w)
    assert p.name not in w.appeals
    w.at = DAY
    answered = w.model_copy(deep=True)
    accounts.consume(w, "Ruan", "food", w.people["Ruan"].inventory["food"])
    for history in [answered, w]:
        request_round(history)
        retry = history.appeals[p.name]
        assert retry.peer == "Ruan" and loss in history.events[-1].causes
        history.at = retry.due - H
        assistance.dispatch(history, retry, submit=clock.begin)
        clock.advance(history, retry.due)
    assert answered.people[p.name].inventory["food"] == 2
    assert not p.inventory.get("food")
    w.at = 2 * DAY
    request_round(w)
    assert p.name not in w.appeals
    assert appeals.preferred(w, p.name) == "Mira"
    appeals.open_request(w, p.name, "water", 1, submit=clock.begin)
    assert w.appeals[p.name].peer == "Mira"


def test_cash_failure_reopens_food_request_and_expires_at_next_levy() -> None:
    from living_world.simulation import plans

    w = opening()
    p = w.people["Alys"]
    p.hunger = 4
    accounts.consume(w, p.name, "food", p.inventory["food"])
    accounts.transfer(w, p.town, "Ada", "coins", w.treasury[p.town])
    # Knowing there are meals for sale does not reveal the public balance.
    assert "petition for relief" in plans.relief_options(w, p.name)
    w.next_appeal[p.name] = 8
    vote(w, p.name, "relief")
    assert "petition for relief" not in plans.relief_options(w, p.name)
    w.at = 2 * DAY
    politics.hearing(w, w.civic.hearings[0], submit=clock.begin)
    heard = w.serial
    assert politics.unfunded_relief(w, p.name) == heard
    assert "petition for relief" not in plans.relief_options(w, p.name)
    assert not politics.unfunded_relief(w, "Bess")
    request_round(w)
    assert w.appeals[p.name].item == "food"
    assert heard in next(e for e in w.events if e.number == w.appeals[p.name].source).causes
    w.at = 7 * DAY
    assert "petition for relief" in plans.relief_options(w, p.name)
