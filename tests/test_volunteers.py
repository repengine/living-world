"""Witnesses choose whether to bring what they have or set out to obtain it."""

from pathlib import Path

import pytest
from community_branches import openings
from operations import complete_activity

from living_world.application.journal import Ledger
from living_world.domain import Invalid, accounts
from living_world.domain.state import DAY, Command, H, World
from living_world.domain.ties import bond
from living_world.settings.coast import opening
from living_world.simulation import (
    activities,
    appeals,
    clock,
    directions,
    play,
    production,
    surveys,
    water,
)
from living_world.simulation.decisions import disabled


def visit(n: str, k: str, item: str) -> World:
    w = opening(42, False, layout="districts")
    p, q = w.people[n], w.people[k]
    p.site = q.site
    p.labor = 0
    if item == "water":
        p.thirst = 2
    elif item == "food":
        p.hunger = 3
        for who in (n, k):
            accounts.consume(w, who, "food", w.people[who].inventory["food"])
        accounts.transfer(w, n, "outside", "coins", p.coins)
    else:
        w.economy.assets[w.economy.tools[n]].condition = 1
    q.traits["empathy"] = 100
    bond(p, k).trust = 100
    bond(q, n).trust = 0
    bond(q, n).affection = 0
    w.at = 3 * H - 1
    return w


def test_a_volunteer_charges_the_walk_but_the_recipient_still_needs_to_drink(tmp_path: Path) -> None:
    n, k = "Alys", "Jon"
    db = Ledger(tmp_path)
    db.start("visit", visit(n, k, "water"))

    def at(until: int) -> World:
        _, w = db.run("visit", Command(kind="advance", until=until))
        return w

    start = at(3 * H + 300)
    a = start.appeals[n]
    assert a.peer == k and a.pledged == [k] and not a.dispatched
    assert a.lead == H + (18 + 60 + 22) * 60
    depart = at(a.dispatch_at)
    assert depart.tasks[k].verb == "move" and depart.tasks[k].item == "Ford"
    assert n not in depart.tasks and not depart.economy.drink_credit.get(n)
    assert any(q.waiting_for == k and q.person == n for q in depart.revisit)
    draw = at(depart.tasks[k].due)
    assert draw.tasks[k].verb == "carry" and draw.tasks[k].due == draw.at + H
    assert not draw.economy.jar.get(k) and not draw.economy.drink_credit.get(n)
    before = at(a.due - H - 1)
    assert before.people[k].site == "Ford" and before.economy.jar[k] == 1
    assert not before.economy.jar.get(n) and n not in before.tasks
    arrived = at(a.due - H)
    assert arrived.people[k].site == "Fields" and arrived.tasks[k].verb == "answer"
    assert arrived.tasks[n].attending == "answer" and not arrived.appeals[n].attempts
    hand = at(a.due - H + 60)
    assert n not in hand.appeals and not hand.economy.jar[k]
    assert hand.economy.jar[n] == 1 and not hand.economy.drink_credit.get(n)
    assert hand.tasks[n].verb == "drink" and hand.tasks[n].due == hand.at + 60
    cancelled = hand.model_copy(deep=True)
    activities.stop(cancelled, n)
    clock.advance(cancelled, cancelled.at + 60)
    assert cancelled.economy.jar[n] == 1 and not cancelled.economy.drink_credit.get(n)
    used = at(hand.at + 60)
    assert used.economy.drink_credit[n] == 1 and not used.economy.jar[n]
    assert used.economy.trips[k] == 1 and used.people[k].labor == depart.people[k].labor - 2
    rev, night = db.run("visit", Command(kind="advance", until=DAY))
    assert night.economy.exposures[n].drank and night.people[n].thirst == 1
    assert not any(
        e.kind == "reconsidered" and "went without" in e.text and e.actor == n
        for e in db.history("visit")
    )
    assert Ledger(tmp_path).replay("visit") == rev


def test_the_helper_cannot_inspect_the_spring_from_a_farm() -> None:
    n, k = "Alys", "Jon"
    full = visit(n, k, "water")
    empty = full.model_copy(deep=True)
    pool = empty.economy.land[empty.people[k].town].resources["water"]
    production.withdraw(pool, pool.stock)
    witnessed = empty.model_copy(deep=True)
    witnessed.at = H
    witnessed.people[k].site = "Ford"
    directions.learn(witnessed, k)
    source = surveys.inspect(witnessed, k, 0)
    complete_activity(witnessed, k, "move", "Fields")
    report = surveys.current_service(witnessed, k, "water")
    assert report and report.source == source and report.service == 0
    for w in full, empty, witnessed:
        clock.advance(w, 3 * H + 300)
        assert w.appeals[n].peer == k
        assert (k in w.appeals[n].pledged) == (w is not witnessed)
    a = empty.appeals[n]
    assert a.dispatch_at == full.appeals[n].dispatch_at
    clock.advance(empty, a.dispatch_at)
    assert empty.tasks[k].item == "Ford"
    clock.advance(empty, empty.tasks[k].due)
    seen = surveys.current_service(empty, k, "water")
    assert seen and seen.service == 0 and not surveys.current_service(empty, n, "water")
    [failure] = [e for e in empty.events if e.actor == k and e.kind == "journey impeded"]
    assert failure.journey_result and failure.journey_result.status == "blocked"
    assert failure.journey_result.journey != empty.journeys[k].source
    assert n not in failure.audience and not a.attempts and not a.blocked
    notice = empty.people[n].deliveries[k]
    assert empty.tasks[k].item == "Fields" and empty.tasks[k].due == empty.at + 22 * 60
    clock.advance(empty, empty.tasks[k].due)
    assert empty.tasks[k].verb == "explain" and not a.blocked
    assert empty.people[n].deliveries[k] == notice
    clock.advance(empty, empty.tasks[k].due)
    assert empty.at < notice.at and a.heard(n, a.blocked[k]) and k not in empty.people[n].deliveries
    assert not a.attempts and not empty.economy.jar.get(n)
    [review] = [e for e in empty.events if e.kind == "help review" and e.actor == n]
    assert a.blocked[k] in review.causes and review.at == empty.at
    clock.advance(empty, a.due)
    assert not empty.economy.drink_credit.get(n) and not empty.economy.jar.get(n)
    assert any(e.actor == n and e.kind == "reconsidered" and k in e.text for e in empty.events)
    empty.check()


@pytest.mark.parametrize("n,k,item", [("Bran", "Fara", "food"), ("Jon", "Vera", "parts")])
def test_the_same_undertaking_can_require_a_purchase(n: str, k: str, item: str) -> None:
    w = visit(n, k, item)
    clock.advance(w, 3 * H + 300)
    a = w.appeals[n]
    assert a.pledged == [k] and a.item == item and a.lead > 2 * H
    clock.advance(w, a.dispatch_at - 1)
    before = w.people[k].coins
    clock.advance(w, a.dispatch_at)
    assert w.tasks[k].verb == "move" and not w.tasks[k].holds
    assert w.people[k].coins == before
    while w.tasks[k].verb == "move":
        clock.advance(w, w.tasks[k].due)
    t = w.tasks[k]
    assert t.verb == "buy" and t.delivery and t.delivery.method == "answer"
    assert t.delivery.agreement == a.source and t.delivery.recipient == n and t.quote
    assert w.people[k].site == "Market"
    assert not w.people[n].inventory.get(item)
    price = t.quote.amount * t.quote.price
    assert w.people[k].coins == before - price and t.due == w.at + H
    lost = w.model_copy(deep=True)
    activities.stop(lost, k)
    assert lost.people[k].coins == before
    clock.advance(lost, a.due)
    assert not lost.people[n].inventory.get(item) and not lost.counters.get("resolved")
    assert not any(e.kind == "assistance" and e.actor == k for e in lost.events)
    if item == "food":
        [ordinary] = [
            e for e in lost.events if e.kind == "food collection" and e.actor == k and e.at >= t.started
        ]
        assert ordinary.changes["purchased"] == 3 and ordinary.changes["coins"] == -3
        assert lost.people[k].coins == before - 3
    clock.advance(w, a.due - H)
    assert w.tasks[k].verb == "answer" and w.tasks[n].attending == "answer"
    assert not w.people[n].inventory.get(item)
    qty = a.amount
    clock.advance(w, w.at + 60)
    assert w.people[n].inventory[item] == qty and not w.people[k].inventory.get(item)
    assert n not in w.appeals and a.attempts[k]
    if item == "food":
        clerk = w.economy.markets[w.towns[0]].delegate
        closed = w.model_copy(deep=True)
        closed.economy.donate[clerk] = False
        for branch in w, closed:
            clock.advance(branch, 22 * H)
            assert branch.economy.eaten[n] == 2 and not branch.people[n].coins
            clock.advance(branch, DAY)
        assert closed.economy.exposures[n].eaten == 2 and closed.economy.exposures[n].missed == 1
        used = w.economy.exposures[n]
        assert used.eaten == 3 and not used.missed and used.access and used.access.donated == 1
        assert used.access.inquiry and used.access.inquiry in [
            e.number for e in w.events if e.kind == "relief visit" and e.actor == n
        ]
    else:
        clock.advance(w, DAY)
    w.check()


@pytest.mark.parametrize("item", ["water", "food"])
def test_answering_by_errand_is_explicit_and_preserves_the_identity_of_the_request(item: str) -> None:
    w = visit("Alys", "Jon", item)
    n, k = "Alys", "Jon"
    w.at = 0
    play.enter(w, k, "")
    appeals.open_request(w, n, item, 1, k, submit=clock.begin)
    commands = play.suggestions(w)
    order = next(s for s in commands if s.startswith("answer by"))
    t = play.parse(w, order, "", disabled)
    assert t.delivery and t.delivery.agreement == w.appeals[n].source
    assert not any(o.kind == "appeal " + item and o.resident == k for o in openings(w, 0))
    with pytest.raises(Invalid):
        play.parse(w, order.replace(" 1 ", " 2 ", 1), "", disabled)
    play.step(w, Command(kind="action", text=order), disabled)
    assert n not in w.appeals and w.counters["resolved"]
    assert w.at > H and w.people[k].site == w.people[n].site
    w.check()


def provision_options(rested: int) -> World:
    w = visit("Bran", "Fara", "food")
    other = w.people["Sela"]
    bond(w.people["Bran"], "Sela").trust = 65
    bond(other, "Bran").trust = 95
    other.traits["empathy"] = 95
    other.labor = 3
    water.collect(w, other.town, 2)
    w.economy.jar["Sela"] = 2
    other.recovery.asleep = rested * H
    other.recovery.observed = w.at
    w.check()
    return w


@pytest.mark.parametrize("rested,empty", [(2, False), (2, True), (1, True)])
def test_after_a_missed_errand_only_a_reachable_contact_can_hear_another_request(
    tmp_path: Path, rested: int, empty: bool
) -> None:
    w = provision_options(rested)
    n, k, other = "Bran", "Fara", "Sela"
    clock.advance(w, 3 * H + 300)
    a = w.appeals[n]
    assert a.pledged == [k] and other not in a.witnesses
    clock.advance(w, a.dispatch_at)
    assert w.tasks[k].walking and k in w.people[n].deliveries
    meeting = w.people[n].deliveries[k]
    expected = meeting.at + 60
    if empty:
        market = a.town + " market"
        accounts.transfer(w, market, "outside", "food", w.economy.stock[market]["food"])
    db = Ledger(tmp_path)
    db.start("visit", w)

    def observe(at: int) -> World:
        return db.run("visit", Command(kind="advance", until=at))[1]

    before = observe(expected - 1)
    assert other not in before.appeals[n].witnesses
    assert not any(e.actor == n and e.kind == "help review" for e in db.history("visit"))
    assert (k in before.journeys and before.journeys[k].source == w.journeys[k].source) != empty
    on_time = observe(expected)
    if not empty:
        assert n not in on_time.appeals and on_time.people[n].inventory["food"] == 2
    elif rested == 2:
        assert on_time.tasks[n].verb == "request" and on_time.tasks[n].target == other
        assert other not in on_time.appeals[n].witnesses
        told = observe(expected + 300)
        appeal = told.appeals[n]
        assert other in appeal.witnesses and other in appeal.pledged
        assert (appeal.amount, appeal.source, appeal.due) == (2, a.source, a.due)
        assert not appeal.attempts and told.tasks[n].attending == "answer"
        assert told.tasks[other].holds == {other: {"food": 2}}
        delivered = observe(expected + 360)
        assert n not in delivered.appeals and delivered.people[n].inventory["food"] == 2
        assert not delivered.economy.eaten.get(n)
    else:
        assert on_time.tasks[other].rest and other not in on_time.appeals[n].witnesses
    rev, end = db.run("visit", Command(kind="advance", until=22 * H))
    history = db.history("visit", limit=end.serial)
    choices = [e for e in history if e.actor == n and e.kind == "help review"]
    if empty:
        [review] = choices
        [missed] = [
            e for e in history if e.actor == k and e.kind == "missed meeting" and e.at < expected
        ]
        assert n not in missed.audience and k in before.people[n].deliveries
        assert any(
            e.actor == n and e.kind == "attempt" and "rest" in e.text and e.at < missed.at < e.until
            for e in history
        )
        assert not any(e.actor == k and e.kind == "explanation" for e in history)
        assert meeting.source in review.causes and review.at == expected
        assert review.choice == (other if rested == 2 else "")
        assert any(
            e.actor == k and e.kind == "journey impeded" and e.at < review.at and n not in e.audience
            for e in history
        )
        assert not any(e.actor == k and e.kind == "assistance" for e in history)
    else:
        assert not choices
    if rested == 2:
        [hand] = [e for e in history if e.kind == "assistance" and n in e.audience]
        assert hand.actor == (other if empty else k)
        assert end.economy.eaten[n] == 2 and any(
            e.actor == n and e.kind == "meal" and e.at > hand.at for e in history
        )
    else:
        assert any(e.kind == "unmet" and e.actor == n and e.at == a.due for e in history)
        assert not end.economy.eaten.get(n)
    end.check()
    assert db.replay("visit") == rev


def test_an_explicit_refusal_can_prompt_a_different_person_to_supply_repair_materials() -> None:
    n, k, other = "Jon", "Vera", "Fara"
    w = visit(n, k, "parts")
    p, q = w.people[n], w.people[other]
    q.site = p.site
    q.labor = 0
    w.people[k].reputation[n] = -99
    bond(p, other).trust = 65
    bond(q, n).trust = 95
    accounts.transfer(w, "outside", other, "parts", 3)
    clock.advance(w, 3 * H + 300)
    a = w.appeals[n]
    original = a.source
    assert a.refused == [k] and other not in a.witnesses
    [refusal] = [e for e in w.events if e.actor == k and e.kind == "refusal"]
    assert other not in refusal.audience
    assert w.tasks[n].target == other and w.tasks[n].due == w.at + 300
    assert w.tasks[n].agreement == original
    clock.advance(w, w.tasks[n].due)
    assert a.pledged == [other] and not a.attempts
    [second] = [e for e in w.events if e.kind == "further request" and e.actor == n]
    assert set(second.audience) == {n, other} and second.until == a.due
    assert original in second.causes and other not in next(
        e.audience for e in w.events if e.number == original
    )
    clock.advance(w, a.due)
    assert n not in w.appeals and p.inventory["parts"] == 1 and q.inventory["parts"] == 2
    assert list(a.attempts) == [other]
    w.check()
