"""The same personal work repertoire can serve a meal today or a longer ambition."""

from pathlib import Path

import pytest

from living_world.application.journal import Ledger
from living_world.domain import accounts
from living_world.domain.state import DAY, Command, H, Task
from living_world.settings.coast import opening
from living_world.simulation import clock, methods, payroll, production


@pytest.mark.parametrize("worker,skill,item", [("Bess", "build", "boards"), ("Ewan", "fish", "fish")])
@pytest.mark.parametrize("condition", ["opportunity", "no request", "shortage"])
def test_a_personal_reason_to_notice_a_technique_can_outlast_a_request(
    worker: str, skill: str, item: str, condition: str, tmp_path: Path
) -> None:
    w = opening(42, False, day=7)
    # The example finishes after today's final shift. Consider it now and act tomorrow.
    w.at += 17 * H + 60
    n = "Nell"
    p = w.people[n]
    assert not p.arrears and p.coins >= 12 and not p.hunger
    assert skill not in methods.familiar(w, n)
    if skill == "build":
        accounts.endow(w, worker, 0, {"wood": 2})
        if condition != "shortage":
            accounts.endow(w, n, 0, {"wood": 2})
    if item == "fish" and condition == "shortage":
        # Enough above the reserve for just one catch.
        pool = w.economy.land[p.town].resources[item]
        production.withdraw(pool, pool.stock - (pool.limit // 5 + 6))
    if condition != "no request":
        request = Task(actor="Tarn", verb="request", target=n, item=item, units=2)
        clock.begin(w, request)
        clock.advance(w, request.due)
    example = Task(actor=worker, verb="work", item=skill, work_for="private")
    clock.begin(w, example)
    clock.advance(w, example.due)
    source = w.people[worker].routine.outcome
    assert bool(methods.familiar(w, n).get(skill)) == (condition != "no request")
    if condition != "no request":
        evaluation = w.current_event(p.development.source)
        assert evaluation and evaluation.at == w.at and not evaluation.for_viewer(worker)
        assert {source, p.requests["Tarn"].latest} <= set(evaluation.causes)
    else:
        assert not p.development.source
    db = Ledger(tmp_path)
    db.start("observed", w)
    _, morning = db.run("observed", Command(kind="advance", until=8 * DAY + 6 * H))
    learner = morning.people[n]
    d = learner.development
    assert d.review and "trade" in learner.routine.eligible and not learner.skills.get(skill)
    decision = morning.current_event(learner.routine.source)
    assert decision and decision.comparison and not decision.for_viewer(worker)
    aim = d.active("independence")
    t = morning.tasks[n]
    if condition == "opportunity":
        assert aim and aim.subject == skill and aim.origin in decision.causes
        assert source in d.review.options[aim.wish].basis and not aim.receipts
        assert decision.choice == "own " + skill and source in decision.causes
        assert t.batch and t.batch.account == n and not t.batch.rank and t.effort == 5
    else:
        assert not aim and t.item == decision.choice == "trade"
        assert (source in d.review.basis) == (condition == "shortage")
        if condition == "shortage":
            assert any(opt.excluded and source in opt.basis for opt in d.review.options.values())
    rev, end = db.run("observed", Command(kind="advance", until=t.due))
    person = end.people[n]
    if condition == "opportunity":
        assert person.inventory[item] == 2 and person.practice[skill].count == 1
        expectation = decision.comparison.expectation
        assert expectation and not expectation.payer and expectation.wanted == {item: 2}
        result = person.development.outlook[expectation.concern].evidence[-1].result
        assert result and result.anticipated == expectation and result.satisfied
        assert result.received == {item: 2} and result.performance == person.routine.outcome
        intent = person.development.aims["independence"]
        assert intent.receipts == [person.routine.outcome] and intent.progress == 1 and not intent.proof
    else:
        assert not person.inventory.get(item) and skill not in person.practice
    assert Ledger(tmp_path).replay("observed") == rev
    end.check()


@pytest.mark.parametrize("flour,owed", [(True, True), (False, True), (True, False)])
def test_cooking_instead_of_risking_another_unpaid_shift(flour: bool, owed: bool) -> None:
    w = opening(42, False)
    n = "Sol"
    p = w.people[n]
    shop = p.town + " market"
    for item in ("coins", "food"):
        accounts.transfer(w, n, "outside", item, accounts.available(w, n, item))
    wild = w.economy.land[p.town].resources["wild"]
    production.withdraw(wild, wild.stock)
    if flour:
        accounts.endow(w, n, 0, {"flour": 2, "fuel": 1})
    accounts.transfer(w, shop, "outside", "coins", accounts.available(w, shop, "coins"))
    if owed:
        payroll.claim(w, shop, n, 25)
    clock.advance(w, 6 * H)
    review = w.current_event(p.routine.source)
    assert review and review.comparison
    options = review.comparison.options
    assert options["own gather"].excluded and not options["own graze"].excluded
    assert bool(options["own hearth"].excluded) != flour
    t = w.tasks[n]
    cook = flour and owed
    assert review.choice == ("own hearth" if cook else "graze")
    assert t.batch and (t.batch.account == n) == cook
    clock.advance(w, t.due)
    if cook:
        assert p.inventory["food"] == 6 and not p.inventory["fuel"] and p.labor == 6
        source = p.routine.outcome
        clock.advance(w, DAY)
        [meal] = [e for e in w.events if e.kind == "meal" and e.beneficiary == n]
        assert meal.stock[0].source == source and meal.stock[0].units == 3
    else:
        assert p.inventory.get("flour", 0) == 2 * flour and p.labor == 4
    w.check()


@pytest.mark.parametrize("donor,verb", [("Ruan", "give"), ("Jon", "aid")])
def test_one_more_unit_can_enable_a_credible_method_before_the_next_review(
    donor: str, verb: str, tmp_path: Path
) -> None:
    w = opening(42, False)
    n = "Nell"
    worker = "Bess"
    accounts.endow(w, worker, 0, {"wood": 2})
    accounts.endow(w, donor, 0, {"wood": 2})
    for order in (
        Task(actor="Tarn", verb="request", target=n, item="boards", units=2),
        Task(actor=worker, verb="work", item="build", work_for="private"),
        Task(actor=donor, verb=verb, item="wood", target=n, units=1),
    ):
        clock.begin(w, order)
        clock.advance(w, order.due)
    learner = w.people[n]
    aim = learner.development
    assert aim.review and aim.due > w.day and learner.inventory["wood"] == 1
    first = w.current_event(aim.source)
    assert first and first.at < w.at and not aim.active("independence")
    [excluded] = [opt for opt in aim.review.options.values() if opt.method == "build"]
    assert excluded.excluded and w.people[worker].routine.outcome in excluded.basis
    t = Task(actor=donor, verb=verb, item="wood", target=n, units=1)
    clock.begin(w, t)
    db = Ledger(tmp_path)
    db.start("second", w)
    _, pending = db.run("second", Command(kind="advance", until=t.due - 1))
    assert pending.people[n].development.source == first.number
    _, received = db.run("second", Command(kind="advance", until=t.due))
    plan = received.people[n].development
    chosen = plan.active("independence")
    assert chosen and chosen.subject == "build" and chosen.origin == plan.source
    decision = received.current_event(plan.source)
    assert decision and decision.at == t.due and first.number in decision.causes
    [gift] = [e for e in received.events if e.movement and e.movement.recipient == n]
    assert gift.number in decision.causes and not decision.for_viewer(donor)
    assert not chosen.receipts and received.people[n].inventory["wood"] == 2
    rev, end = db.run("second", Command(kind="advance", until=11 * H))
    assert end.people[n].inventory["boards"] == 2 and not end.people[n].inventory["wood"]
    assert end.people[n].development.aims["independence"].progress == 1
    assert db.replay("second") == rev
