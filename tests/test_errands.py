"""An intention to bring supplies is different from buying them or delivering them."""

from pathlib import Path

import pytest
from settlements import household

from living_world.application.journal import Ledger
from living_world.domain import Invalid, accounts
from living_world.domain.participation import Delivery
from living_world.domain.state import DAY, Command, H, Task, World
from living_world.settings.coast import opening
from living_world.simulation import access, clock, play
from living_world.simulation.decisions import disabled


def test_a_carer_can_discover_the_price_then_buy_and_return_without_spending_the_wards_time(
    tmp_path: Path,
) -> None:
    db = Ledger(tmp_path)
    w = household()
    db.start("errand", w)

    def step(minutes: int) -> World:
        rev, x = db.run("errand", Command(kind="advance", until=4 * H + minutes * 60))
        assert Ledger(tmp_path).replay("errand") == rev
        x.check()
        return x

    n, k = "Fara", "Una"
    start = step(1)
    c = start.care_plans[k]
    assert c.choice == "buy at the stalls" and "ask for help" in c.options and c.delivered == 0
    assert start.tasks[n].verb == "move" and k not in start.tasks
    assert start.people[n].coins == w.people[n].coins
    collecting = step(16)
    assert collecting.tasks[n].verb == "buy" and k not in collecting.tasks
    price = collecting.economy.markets["Greyhaven"].prices["food"]
    assert collecting.tasks[n].holds[n]["coins"] == 3 * price
    returning = step(76)
    assert returning.people[n].inventory["food"] == 3 and not returning.people[k].inventory["food"]
    assert not returning.care_plans[k].delivered and k not in returning.tasks
    handoff = step(90)
    assert handoff.tasks[k].verb == "attend" and handoff.tasks[k].due == handoff.at + 60
    after = step(91)
    assert after.people[n].coins == w.people[n].coins - 3 * price
    assert after.care_plans[k].delivered == after.people[k].inventory["food"] == 3
    assert after.people[n].labor == 7 and after.people[k].labor == 8
    events = db.history("errand", limit=after.serial)
    purchase = next(e for e in events if e.actor == n and e.kind == "purchase")
    gift = next(e for e in events if e.actor == n and e.kind == "food aid")
    assert purchase.site == "Square" and gift.site == "Inn"
    assert gift.resolution and gift.resolution.attended == {k: 60}
    assert purchase.resolution and purchase.resolution.journey == gift.resolution.journey
    assert gift.number == after.care_plans[k].delivery
    _, day = db.run("errand", Command(kind="advance", until=DAY))
    assert day.care_plans[k].eaten == 3 and not day.people[k].hunger


@pytest.mark.parametrize("obstacle", ["recipient", "relationship", "supply", "budget", "authority"])
def test_a_planned_purchase_does_not_commit_either_counterparty(obstacle: str) -> None:
    w = household()
    n, k = "Fara", "Una"
    if obstacle == "supply":
        store = "Greyhaven market"
        accounts.transfer(w, store, "outside", "food", accounts.available(w, store, "food"))
    if obstacle == "budget":
        w.economy.markets["Greyhaven"].prices["food"] = 50
    clock.advance(w, 4 * H + 1)
    c = w.care_plans[k]
    assert c.choice == "buy at the stalls" and w.tasks[n].verb == "move"
    initial = w.people[n].coins
    if obstacle == "authority":
        clock.advance(w, 5 * H + 14 * 60)
        w.people[k].guardian = "Dain"
    if obstacle in {"recipient", "relationship"}:
        clock.advance(w, 5 * H + 16 * 60)
        if obstacle == "recipient":
            clock.begin(w, Task(actor=k, verb="move", item="Mill"))
        else:
            w.people[k].reputation[n] = -20
    clock.advance(w, 5 * H + 32 * 60)
    if obstacle in {"recipient", "relationship", "authority"}:
        assert w.people[n].coins == initial - 3 and w.people[n].inventory["food"] == 3
        if obstacle == "authority":
            purchase, failure = [
                e for e in w.events if e.actor == n and e.kind in {"purchase", "journey impeded"}
            ]
            assert purchase.site == "Square" and purchase.at == 5 * H + 15 * 60
            assert failure.site == "Inn" and failure.at == purchase.at + 15 * 60
            assert "dependent" in failure.text
    else:
        assert w.people[n].coins == initial and not w.people[n].inventory["food"]
    assert not c.delivered and not w.people[k].inventory.get("food")
    assert any(
        e.journey_result and e.actor == n and e.journey_result.status in {"blocked", "declined"}
        for e in w.events
    )
    w.check()


@pytest.mark.parametrize("mode", ["action", "order"])
def test_buying_boards_for_a_neighbor_requires_an_actual_offer_and_can_be_ordered(mode: str) -> None:
    w = opening(layout="districts")
    n, k = "Ewan", "Kit"
    play.enter(w, n, "")
    prior = w.people[k].inventory.get("boards", 0)
    money = w.people[n].coins
    text = "buy 1 boards for Kit up to 3 coins"
    delay = 5 if mode == "order" else 0
    if delay:
        play.step(w, Command(kind="order", text="in 5 minutes, " + text), disabled)
        play.step(w, Command(kind="wait", until=91 * 60), disabled)
    else:
        play.step(w, Command(kind="action", text=text), disabled)
    assert w.at == (86 + delay) * 60 and w.people[n].site == "Harbor"
    assert w.people[k].inventory["boards"] == prior + 1 and w.people[n].coins == money - 3
    purchase = next(e for e in w.events if e.actor == n and e.kind == "purchase")
    gift = next(e for e in w.events if e.actor == n and e.kind == "aid")
    assert gift.at - purchase.at == 18 * 60 and purchase.site == "Market" and gift.site == "Harbor"
    assert gift.resolution and gift.resolution.attended == {k: 60}
    w.check()


def test_no_unapproved_alternate_supplier_or_unknown_recipient() -> None:
    w = household()
    play.enter(w, "Fara", "")
    with pytest.raises(Invalid, match="recipient"):
        play.parse(w, "buy 1 food for unknown up to 2 coins", "", disabled)
    for method, item in (("buy", "wood"), ("carry", "food"), ("swap", "parts"), ("steal", "grain")):
        with pytest.raises(Invalid):
            clock.begin(
                w,
                Task(
                    actor="Fara",
                    verb=method,
                    item=item,
                    delivery=Delivery(method="give", recipient="Una"),
                ),
            )
    assert not w.tasks and not w.journeys


@pytest.mark.parametrize("partial", [False, True])
def test_price_rise_at_the_stalls_requires_prior_authority_for_a_smaller_order(partial: bool) -> None:
    w = household()
    w.economy.markets["Greyhaven"].prices["boards"] = 3
    n, k = "Fara", "Una"
    balance = w.people[n].coins
    task = Task(
        actor=n,
        verb="buy",
        item="boards",
        units=2,
        delivery=Delivery(recipient=k, method="aid", budget=6, partial=partial),
    )
    clock.begin(w, task)
    w.economy.markets["Greyhaven"].prices["boards"] = 4
    clock.advance(w, w.at + 92 * 60)
    assert w.people[n].coins == balance - (4 if partial else 0)
    assert w.people[k].inventory.get("boards", 0) == int(partial)
    assert any(
        e.journey_result
        and e.journey_result.status == ("completed" if partial else "blocked")
        and e.journey_result.journey == task.cause
        for e in w.events
    )
    w.check()


def test_water_uses_a_jar_without_a_purchase_or_a_second_draw_on_delivery() -> None:
    w = household()
    n, k = "Fara", "Una"
    play.enter(w, n, "")
    coins = w.people[n].coins
    initial = w.economy.land["Greyhaven"].resources["water"].stock
    start = w.at
    play.step(w, Command(kind="action", text="bring 2 water to Una"), disabled)
    assert w.at - start == 91 * 60
    assert w.people[n].coins == coins
    assert w.economy.jar[k] == 2 and not w.economy.jar[n]
    assert w.economy.land["Greyhaven"].resources["water"].stock == initial - 2
    first, last = [
        e.resolution
        for e in w.events
        if e.actor == n and e.resolution and e.resolution.operation == "carry"
    ]
    assert first and first.elapsed == H and first.participants == [n]
    assert last and last.elapsed == 60 and last.attended == {k: 60}
    w.check()


def test_the_collection_must_still_match_the_plan_at_completion() -> None:
    w = household()
    n = "Fara"
    original = w.people[n].coins
    clock.advance(w, 4 * H + 16 * 60)
    assert w.tasks[n].verb == "buy"
    planned = w.journeys[n].stops[0].task
    assert planned and planned.delivery
    assert w.people[n].coins + w.tasks[n].holds[n]["coins"] == original
    planned.delivery.budget += 1
    with pytest.raises(Invalid, match="match"):
        w.check()
    clock.advance(w, 5 * H + 16 * 60)
    assert w.people[n].coins == original and not w.people[n].inventory["food"]
    assert not w.care_plans["Una"].delivered
    w.check()


def test_a_person_with_enough_portions_does_not_seek_a_second_parcel() -> None:
    w = household()
    accounts.transfer(w, "outside", "Fara", "food", 3)
    clock.advance(w, 4 * H + 60)
    c = w.care_plans["Una"]
    assert c.delivered == 3 and c.choice == "provide"
    assert not any("at the stalls" in name for name in c.options)
    assert not w.journeys.get("Fara")
    w.check()


@pytest.mark.parametrize(("ordered", "decline"), [(False, False), (True, False), (True, True)])
def test_a_guardian_can_see_whether_their_partial_purchase_reached_the_table(
    tmp_path: Path, ordered: bool, decline: bool
) -> None:
    db = Ledger(tmp_path)
    n, k = "Fara", "Una"
    w = household()
    if decline:
        w.people[k].reputation[n] = -10
    db.start("home", w)
    db.enter("home", "bring", actor=n)
    _, warning = db.run("bring", Command(kind="wait", until=4 * H))
    assert warning.care_plans[k].need == 3
    words = "buy 2 food for Una up to 2 coins"
    if ordered:
        db.run("bring", Command(kind="order", text="in 1 minute, " + words))
        _, after = db.run("bring", Command(kind="wait", until=4 * H + 92 * 60))
    else:
        _, after = db.run("bring", Command(kind="action", text=words))
    qty = 0 if decline else 2
    assert after.at == 4 * H + (90 + int(ordered) + int(not decline)) * 60
    assert after.people[n].coins == w.people[n].coins - 2
    assert after.people[n].inventory.get("food", 0) == 2 - qty
    plan = after.care_plans[k]
    assert plan.delivered == after.people[k].inventory["food"] == qty and not plan.eaten
    story = db.history("bring", viewer=n)
    pickup = next(e for e in story if e.kind == "purchase" and e.actor == n)
    assert pickup.site == "Square" and pickup.resolution and pickup.resolution.elapsed == H
    if decline:
        assert any(e.kind == "declined" and k in e.text for e in story)
        assert not plan.delivery
    else:
        gift = next(e for e in story if e.number == plan.delivery)
        assert gift.site == "Inn" and gift.resolution and gift.resolution.attended == {k: 60}
        assert gift.resolution.journey == pickup.resolution.journey
    _, warning = db.run("bring", Command(kind="wait", until=DAY))
    assert warning.at == 19 * H and warning.warned_intake == 0
    assert not warning.economy.eaten.get(n) and not warning.manages_needs(n)
    rev, night = db.run("bring", Command(kind="wait", until=DAY))
    assert night.at == DAY
    intake = night.economy.exposures[k]
    assert intake.access
    assert intake.eaten == 3 and intake.access.guardian == qty and intake.access.pantry == 3 - qty
    assert not night.economy.exposures[n].eaten and night.people[n].inventory.get("food", 0) == 2 - qty
    meal = next(e for e in db.history("bring", viewer=n) if e.kind == "dependent meal" and e.actor == k)
    assert "ate 3" in meal.text and (plan.delivery in meal.causes) is not decline
    assert Ledger(tmp_path).replay("bring") == rev


@pytest.mark.parametrize("earlier", [1, 3])
def test_an_absent_carer_does_not_know_about_an_intervening_gift(earlier: int) -> None:
    # A controlled handoff, independent of the carer's travel decision.
    w = household()
    g, n, helper = "Fara", "Una", "Dain"
    w.people[helper].site = "Inn"
    clock.advance(w, 4 * H + 30 * 60)
    c = w.care_plans[n]
    assert c.report and c.report.source == c.source
    clock.begin(w, Task(actor=helper, verb="give", target=n, item="food", units=earlier))
    clock.advance(w, 5 * H + 29 * 60)
    assert c.delivered == earlier and c.report.received == 0
    assert w.people[g].inventory["food"] == 3 and w.people[g].labor == 7
    assert not access.check_in(w, c)
    previous = c.delivery
    clock.advance(w, w.at + 60)
    report = next(e for e in w.events if e.number == c.report.source)
    assert report.kind == "meal update" and previous in report.causes
    assert report.at == w.at and set(report.audience) == {n, g}
    assert c.report.received == earlier and not c.report.consumed
    if earlier == 3:
        stop = next(
            e
            for e in w.events
            if e.actor == g and e.journey_result and e.journey_result.status == "superseded"
        )
        assert stop.journey_result and stop.journey_result.last == report.number
        assert not c.obstacle and c.delivery == previous and g not in w.tasks
    else:
        assert w.tasks[g].holds == {g: {"food": 3 - earlier}} and w.tasks[n].due == w.at + 60
        clock.advance(w, w.at + 60)
        assert c.delivery > previous
    assert c.need == c.delivered == 3 and w.people[g].inventory["food"] == earlier
    assert not w.economy.eaten.get(n)
    w.check()


def test_a_missed_warning_waits_for_the_conflicting_rest_to_end() -> None:
    w = household()
    g, n = "Fara", "Una"
    clock.begin(w, Task(actor=g, verb="rest", units=1))
    clock.advance(w, 4 * H)
    c = w.care_plans[n]
    assert not c.report and c.obstacle and not c.decision
    assert not next(e.audience for e in w.events if e.number == c.source)
    review = next(q for q in w.revisit if q.person == n and q.topic == "care")
    assert review.due == w.tasks[g].due
    clock.advance(w, review.due)
    assert c.report and c.report.at == w.at and c.decision > c.report.source
    heard = next(e for e in w.events if e.number == c.report.source)
    assert review.source in heard.causes and c.report.source in next(
        e.causes for e in w.events if e.number == c.decision
    )
    assert g in heard.audience and c.attempts == 1
    w.check()


def test_returning_to_the_same_address_does_not_reveal_a_missed_meal_report(tmp_path: Path) -> None:
    db = Ledger(tmp_path)
    g, n = "Fara", "Una"
    db.start("home", household())
    db.enter("home", "carer", actor=g)
    db.run("carer", Command(kind="wait", until=4 * H))
    db.run("carer", Command(kind="action", text="rest 21"))
    rev, w = db.run("carer", Command(kind="wait", until=25 * H))
    c = w.care_plans[n]
    assert w.at == 25 * H and g not in w.tasks
    assert c.report and c.settled and c.report.source != c.settled
    assert c.eaten == 3 and not c.report.consumed
    assert g not in next(
        e.audience for e in db.history("carer", limit=w.serial) if e.number == c.settled
    )
    assert all(e.number != c.settled for e in db.history("carer", viewer=g, limit=w.serial))
    assert "Ate 3" not in str(play.notebook(w)["Dependents"])
    assert Ledger(tmp_path).replay("carer") == rev
    c.report.source = c.settled
    with pytest.raises(Invalid, match="report"):
        w.check()


def test_a_former_guardian_cannot_set_out_under_an_old_arrangement() -> None:
    w = household()
    n, k = "Fara", "Una"
    w.people[k].guardian = "Dain"
    coins = w.people[n].coins
    plan = Delivery(method="provide", recipient=k, budget=3)
    with pytest.raises(Invalid, match="dependent"):
        clock.begin(w, Task(actor=n, verb="buy", item="food", delivery=plan))
    assert n not in w.tasks and n not in w.journeys and w.people[n].coins == coins
    w.check()
