"""What a steward can learn from the counter, distinct from the research balance."""

import pytest

from living_world.domain import Invalid, accounts
from living_world.domain.state import DAY, Task, World
from living_world.settings.coast import opening
from living_world.simulation import (
    activities,
    arrivals,
    clock,
    decisions,
    freight,
    plans,
    production,
    shipping,
    surveys,
    survival,
    tenders,
)

T = "Greyhaven"
SHOP = T + " market"


def assessment(w: World) -> decisions.Question:
    questions: list[decisions.Question] = []

    def ask(q: decisions.Question) -> decisions.Reply:
        questions.append(q)
        return decisions.Reply(choice=2)

    w.local = True
    w.model = decisions.MODEL
    plans.supply_review(w, T, ask, submit=clock.begin)
    [review] = questions
    return review


def test_the_counters_records_do_not_change_when_a_researcher_changes_the_kitchen_schedule() -> None:
    first = opening(both=False)
    accounts.consume(first, SHOP, "grain", accounts.available(first, SHOP, "grain") - 5)
    other = first.model_copy(deep=True)
    first.economy.before[T] = survival.stocktake(first, T, ["Ada"])
    other.economy.before[T] = survival.stocktake(other, T, [])
    assert first.economy.before[T].processable > other.economy.before[T].processable
    one = assessment(first)
    assert one == assessment(other)
    assert "no entry for food" in one.prompt() and "Cooking could add" not in one.prompt()
    first.economy.before = other.economy.before
    prior = first.serial
    plans.supply_review(first, T, decisions.disabled, submit=clock.begin)
    assert first.serial == prior


def test_only_received_portions_from_the_last_complete_day_inform_the_review() -> None:
    w = opening(both=False)
    clock.begin(w, Task(actor="Alys", verb="work", item="hearth", work_for="paid"))
    clock.advance(w, DAY)
    market = w.economy.markets[T]
    clock.begin(w, Task(actor="Ada", verb="work", item="hearth", work_for="paid"))
    clock.advance(w, w.tasks["Ada"].due)
    receipts = [r for r in market.production if "food" in r.received]
    prior = [r for r in receipts if r.at < DAY]
    assert prior and len(prior) < len(receipts)
    accounts.consume(w, SHOP, "grain", accounts.available(w, SHOP, "grain") - 1)
    total = sum(r.received["food"] for r in prior)
    assert f"received {total} portions" in assessment(w).prompt()
    judgment = next(e for e in reversed(w.events) if e.kind == "deliberation")
    assert judgment.causes == [r.event for r in prior]
    assert all(w.events[r.event - 1].kind == "work" for r in prior)
    w.check()
    market.production.append(prior[0])
    with pytest.raises(Invalid, match="production"):
        w.check()


def test_saleable_grain_excludes_the_owners_rent_and_seed() -> None:
    w = opening(both=False, day=240)
    e = w.economy
    f = e.fields["Jon plot"]
    f.sown, f.growth = 4, 140
    start = accounts.available(w, SHOP, "grain")
    clock.begin(w, Task(actor="Jon", verb="work", item="till", work_for="paid"))
    assert not e.markets[T].production
    clock.advance(w, w.tasks["Jon"].due)
    board = e.markets[T]
    [entry] = board.production
    gross = e.last_harvest["Jon plot"]
    assert entry.received == board.output == {"grain": gross - gross // 20 - 12, "straw": gross // 5}
    assert accounts.available(w, SHOP, "grain") == start + entry.received["grain"]
    assert accounts.available(w, T + " seed", "grain") == 12
    assert w.events[entry.event - 1].skill == "till"
    w.check()


@pytest.mark.parametrize("early", [False, True])
def test_the_chair_needs_evidence_from_the_spring_before_limiting_competing_claims(early: bool) -> None:
    w = opening(both=False)
    w.services[T]["water"] = "Ford"
    n = w.civic.leaders[T]
    spring = w.economy.land[T].resources["water"]
    if early:
        production.withdraw(spring, spring.stock - 1)
    plans.water_review(w, T, decisions.disabled, submit=clock.begin)
    assert not w.civic.service
    for site in ["Ford", "Square"]:
        clock.begin(w, Task(actor=n, verb="move", item=site))
        clock.advance(w, w.tasks[n].due)
    seen = surveys.report(w, n, "water")
    assert seen and seen.site == "Ford" and (seen.available == 1) == early
    if not early:
        production.withdraw(spring, spring.stock - 1)
    plans.water_review(w, T, decisions.disabled, submit=clock.begin)
    assert bool(w.civic.service.get("water " + T)) == early
    if early:
        choice = next(e for e in w.events if e.kind == "decision" and e.actor == n)
        assert choice.causes == [seen.source] and choice.site == "Square"
        assert w.events[seen.source - 1].site == "Ford"
    w.check()


def remote_loading(item: str) -> World:
    """Start matched private loads in Alderwick covering the same coin amount."""
    w = opening(42)
    w.at = DAY - 1800
    target = freight.grain_target(w, T)
    accounts.consume(w, SHOP, "grain", accounts.available(w, SHOP, "grain") - target + 6)
    accounts.endow(w, "Harri", 0, {"grain": 6, "fuel": 6})
    tenders.publish(w, T)
    clock.begin(w, Task(actor="Harri", verb="ship", item=item, units=6, target=T))
    assert w.events[-1].audience == ["Harri"]
    assert w.economy.cash[SHOP] == 1844
    assert w.tasks["Harri"].due == DAY + 1800
    w.check()
    return w


def test_private_loading_does_not_reach_the_buyer_or_change_its_bids() -> None:
    grain, fuel = remote_loading("grain"), remote_loading("fuel")
    assert freight.expected(grain, T, "grain") == freight.expected(fuel, T, "fuel") == 6
    assert freight.willing(grain, T) and freight.willing(fuel, T)
    assert assessment(grain.model_copy(deep=True)) == assessment(fuel.model_copy(deep=True))
    for w in (grain, fuel):
        posting = w.model_copy(deep=True)
        tenders.publish(posting, T)
        terms = tenders.current(posting, T)
        assert terms and terms.demand["grain"] == 6 and terms.demand["fuel"] == 8
        clock.advance(w, DAY)
        w.check()
        assert "Harri" in w.tasks and not w.people["Mira"].expecting
        review = next(
            e for e in w.events if e.actor == "Mira" and e.kind == "decision" and "grain" in e.text
        )
        assert review.choice == "authorize outside grain purchases"
        assert "No confirmed grain shipment." in review.text
    activities.stop(grain, "Harri", suspend=True)
    assert not freight.expected(grain, T, "grain")
    assert freight.willing(grain, T)
    grain.check()


def test_only_the_carrier_can_confirm_remaining_room_for_the_public_purchase() -> None:
    w = remote_loading("grain")
    chair = w.civic.leaders[T]
    order = Task(actor=chair, town=T, verb="purchase", item="grain", agreement=w.serial)
    assert shipping.grain_request(w, order, loading=False).units == 6
    with pytest.raises(Invalid, match="No unmet"):
        shipping.grain_request(w, order, loading=True)
    activities.stop(w, "Harri", suspend=True)
    assert shipping.grain_request(w, order, loading=True).units == 6
    clock.begin(w, order)
    with pytest.raises(Invalid, match="will not buy"):
        activities.resume(w, "Harri")
    assert freight.expected(w, T, "grain") == 6
    assert freight.assess(w, SHOP, "grain", observer=chair).loading == 6
    assert not freight.market_supply(w, T, "grain")
    w.check()


def test_a_paid_dispatch_changes_the_prompt_and_only_a_missed_date_is_overdue() -> None:
    w = opening()
    w.at = DAY // 3
    accounts.consume(
        w, SHOP, "grain", accounts.available(w, SHOP, "grain") - freight.grain_target(w, T) + 6
    )
    chair = w.civic.leaders[T]
    w.player = chair
    clock.begin(w, Task(actor=chair, verb="purchase", item="grain"))
    clock.advance(w, w.tasks[chair].due)
    [lot] = w.economy.freight
    assert not freight.willing(w, T)
    assert not freight.assess(w, SHOP, "grain", observer="Bess").pending
    assert freight.market_supply(w, T, "grain") == 6
    assert "6 grain dispatched. Expected" in assessment(w).prompt()
    decision = next(x for x in reversed(w.events) if x.kind == "deliberation")
    assert decision.causes == [lot.source]
    w.blocked["outside"] = 10
    w.at = lot.due
    arrivals.receive(w)
    assert "Overdue" not in assessment(w).prompt()
    w.at += 1
    assert "6 grain dispatched. Overdue." in assessment(w).prompt()
    w.blocked.clear()
    arrivals.receive(w)
    assert accounts.available(w, SHOP, "grain") == freight.grain_target(w, T)
    assert not freight.market_supply(w, T, "grain")
    w.check()
    w.economy.markets[T].inbound[lot.source].observed = w.at + 1
    with pytest.raises(Invalid, match="freight report"):
        w.check()
