"""Autonomous winter provision. No fixture supplies a choice, sale, cook or diner."""

from pathlib import Path

import pytest
from market_records import local_decisions
from operations import complete_activity

from living_world.application.journal import Ledger
from living_world.domain import Invalid, accounts
from living_world.domain.state import DAY, Command, Event, H, World
from living_world.settings.coast import opening
from living_world.simulation import bargains, clock, freight, production, tenders

T = "Greyhaven"
SHOP = T + " market"
OTHER = "Alderwick market"


def autumn(
    *, interrupted: bool = True, cookware: bool = True, flour: int = 492, closure: int = 12
) -> World:
    w = opening(day=272)
    e = w.economy
    clock.block(w, "outside", closure)
    if interrupted:
        clock.block(w, "harvest", 1)
    plot = e.fields["Jon plot"]
    plot.sown, plot.growth = plot.strips, 140
    for item in ("grain", "flour", "fish", "pan"):
        if (item != "pan" or not cookware) and (amount := accounts.available(w, SHOP, item)):
            accounts.consume(w, SHOP, item, amount)
    for name in ("wild", "fish"):
        pool = e.land[T].resources[name]
        production.withdraw(pool, pool.stock)
    accounts.endow(w, OTHER, 0, {"flour": flour - accounts.available(w, OTHER, "flour")})
    w.check()
    return w


def find(w: World, kind: str, material: str = "") -> Event:
    [event] = [e for e in w.events if e.kind == kind and material in e.text]
    return event


def examine(w: World) -> tuple[int, int]:
    meal = w.economy.exposures["Ruan"]
    return sum(r.missed for r in w.economy.exposures.values() if r.town == T), meal.eaten


def competitor(tmp_path: Path, w: World, *, space: bool) -> None:
    # A separate player attempt tests availability of the scarce road.
    start = w.model_copy(deep=True)
    n = "Harri"
    accounts.endow(start, n, 0, {"parts": 2})
    db = Ledger(tmp_path)
    db.start("market", start)
    db.enter("market", "seller", actor=n)
    request = Command(kind="action", text="ship 2 parts Greyhaven")
    if not space:
        with pytest.raises(Invalid, match="Space for 0 units"):
            db.run("seller", request)
        assert db.load("seller")[1].people[n].inventory["parts"] == 2
    else:
        version, end = db.run("seller", request)
        [lot] = [x for x in end.economy.freight if x.agent == n]
        assert lot.sent == w.at + H and lot.units == 2 and lot.item == "parts"
        assert end.people[n].coins == start.people[n].coins + lot.paid
        assert db.replay("seller") == version


def received_terms(w: World, offer: Event, answer: Event) -> Event:
    choices = local_decisions(w)
    [seller] = [x for x in choices if x.number in offer.causes]
    [buyer] = [x for x in choices if x.number in answer.causes]
    assert seller.actor == offer.actor and buyer.actor == answer.actor
    assert seller.counterparty == buyer.actor and buyer.counterparty == seller.actor
    assert (seller.at, buyer.at) == (offer.at, offer.at + DAY)
    [notice] = [x for x in w.events if x.kind == "trade circular" and offer.number in x.causes]
    assert notice.number in buyer.causes and notice.at == buyer.at
    [request] = [x for x in w.events if x.kind == "trade posting" and x.number in buyer.causes]
    assert request.actor == buyer.actor and request.at + DAY == seller.at
    assert any(
        x.number in seller.causes and request.number in x.causes and x.at == seller.at
        for x in w.events
        if x.kind == "trade circular"
    )
    assert any(
        x.actor == seller.actor
        and x.at == buyer.at + DAY
        and answer.number in note.causes
        and note.number in x.causes
        for x in choices
        for note in w.events
        if note.kind == "trade circular"
    )
    return buyer


def test_food_can_be_eaten_after_a_negotiated_delivery_at_the_expense_of_another_shipment(
    tmp_path: Path,
) -> None:
    w = autumn()
    clock.advance(w, 279 * DAY)
    loss = find(w, "crop lost")
    offer = find(w, "counteroffer", "flour")
    answer = find(w, "trade acceptance", "flour")
    assert loss.actor == "Jon" and loss.changes["strips"] == -4 and not w.economy.last_harvest
    assert (offer.actor, answer.actor) == ("Odo", "Mira")
    assert offer.at + DAY == answer.at == w.at - DAY and answer.changes == {"price": 2, "units": 36}
    reasoning = received_terms(w, offer, answer)
    assert "food" in reasoning.text and "limit is 3 each" in reasoning.text and not reasoning.audience
    task = w.tasks["Odo"]
    assert task.verb == "dispatch" and task.due == w.at + H
    assert task.holds[SHOP] == {"coins": 72} and task.holds[OTHER] == {"flour": 36}
    competitor(tmp_path, w, space=False)
    clock.advance(w, 280 * DAY)
    sent = find(w, "dispatch", "flour")
    assert sent.at == 279 * DAY + H and answer.number in sent.causes
    assert not accounts.available(w, SHOP, "flour") and not accounts.available(w, SHOP, "food")
    assert examine(w)[1] == 0
    clock.advance(w, 280 * DAY + 16 * H - 60)
    delegated = w.model_copy(deep=True)
    # Change spending authority before the chair leaves. The applicants, decision and
    # distribution are still up to the people there that evening.
    complete_activity(delegated, "Ada", "reserve", "relief", "Nell", 2)
    clock.advance(w, 281 * DAY)
    clock.advance(delegated, 281 * DAY)
    received = find(w, "delivery", "flour")
    assert received.causes == [sent.number] and received.at == sent.at + DAY
    shifts = [e for e in w.events if e.town == T and e.kind == "work" and e.changes.get("flour", 0) < 0]
    assert all(e.at > received.at and e.changes["fuel"] < 0 for e in shifts)
    assert sum(-e.changes["flour"] for e in shifts) == received.changes["flour"] == 36
    assert sum(e.changes["food"] for e in shifts) == 108
    batches = {e.number for e in shifts}
    assert examine(w) == (7, 2) and examine(delegated) == (6, 2)
    for end, portions in ((w, 1), (delegated, 2)):
        purchased = end.economy.exposures["Sela"]
        assert purchased.access and purchased.access.purchased == 3
        assert purchased.hunger > 0 and purchased.health < 100
        serving(end, "Sela", 3, batches)
        # Money without the time to shop is not purchasing power.
        for name in ("Alys", "Ruan"):
            resident = end.economy.exposures[name]
            assert resident.access and resident.access.funds >= 6 and not resident.access.able
            assert not resident.access.purchased and not resident.access.public
            assert resident.access.donated == resident.eaten == 2 and resident.missed == 1
            assert resident.food_injury == 2 and resident.hunger > 0 and resident.health < 100
            serving(end, name, 2, batches)
        pip = end.economy.exposures["Pip"]
        assert pip.access and pip.eaten == 3 and pip.access.purchased == 1
        assert pip.access.donated == 2 and not pip.access.public
        serving(end, "Pip", 3, batches)
        # Nell's authorization pays for one of Ewan's portions. It frees
        # another donation for Una, who could not afford a meal herself.
        ewan = end.economy.exposures["Ewan"]
        assert ewan.access and ewan.eaten == 2 and ewan.access.public == int(end is delegated)
        assert ewan.access.donated == 3 - portions and not ewan.access.purchased
        serving(end, "Ewan", 2, batches)
        una = end.economy.exposures["Una"]
        assert una.access and una.access.donated == una.eaten == portions
        assert (
            una.access.public == 0 and una.missed == 3 - portions and una.food_injury == 2 * una.missed
        )
        assert ("relief unavailable" if end is w else "public funds exhausted") in una.limits
        serving(end, "Una", portions, batches)
        end.check()
    assert not any(e.kind == "public meals" and e.town == T and e.at > received.at for e in w.events)
    terms = find(delegated, "relief terms")
    [decision] = [
        e for e in delegated.events if e.kind == "relief decision" and terms.number in e.causes
    ]
    assert decision.actor == "Nell" and decision.choice == "release meals"
    [issued] = [e for e in delegated.events if e.kind == "public meals" and terms.number in e.causes]
    assert issued.actor == "Ewan" and issued.changes == {"food": 1, "coins": -2}
    assert any(decision.number in e.causes and e.number in issued.causes for e in delegated.events)
    assert issued.number in serving(delegated, "Ewan", 2, batches)


def serving(w: World, n: str, portions: int, batches: set[int]) -> set[int]:
    """Follow what the diner actually ate back to the bakers using the imported flour."""
    meals = [e for e in w.events if e.kind == "meal" and e.beneficiary == n and e.at > 280 * DAY]
    assert sum(-e.changes["food"] for e in meals) == portions
    assert sum(x.units for e in meals for x in e.stock) == portions
    receipts = {x.source for e in meals for x in e.stock}
    for key in receipts:
        receipt = w.current_event(key)
        assert receipt and receipt.stock and all(line.source in batches for line in receipt.stock)
        assert all(key in meal.causes for meal in meals if any(x.source == key for x in meal.stock))
    return receipts


@pytest.mark.parametrize("interrupted,cookware", [(False, True), (True, False)])
def test_a_working_harvest_or_an_unusable_kitchen_changes_the_buyers_answer(
    tmp_path: Path, interrupted: bool, cookware: bool
) -> None:
    w = autumn(interrupted=interrupted, cookware=cookware)
    clock.advance(w, 279 * DAY)
    offer = find(w, "counteroffer", "flour")
    refusal = find(w, "trade refusal", "flour")
    assert offer.changes == {"price": 2, "units": 36} and refusal.actor == "Mira"
    reason = received_terms(w, offer, refusal)
    assert "limit is 1 each" in reason.text and "no new way" in reason.text
    assert not any(x.item == "flour" for x in w.economy.freight)
    if not interrupted:
        assert find(w, "harvest").changes["grain"] == 1680
        assert not w.economy.lost_crops and accounts.available(w, SHOP, "grain")
    else:
        competitor(tmp_path, w, space=True)
    clock.advance(w, 281 * DAY)
    assert not any(e.kind == "delivery" and "flour" in e.text for e in w.events)
    if interrupted:
        fed = {n: x.eaten for n, x in w.economy.exposures.items() if x.town == T and x.eaten}
        assert fed == {"Sol": 3, "Mira": 3, "Cato": 2}
        assert examine(w) == (82, 0)
        [grazing] = [
            e
            for e in w.events
            if e.at > 280 * DAY and e.town == T and e.kind == "work" and e.changes.get("food", 0) > 0
        ]
        assert grazing.skill == "graze" and grazing.changes["food"] == sum(fed.values())
        for n, portions in fed.items():
            serving(w, n, portions, {grazing.number})
    else:
        assert examine(w) == (0, 3)
    w.check()


def foundry(*, ore: bool = True, meals: int = 0) -> World:
    """Reverse trading partners. The local timber cannot sustain a charcoal fire."""
    w = opening(day=3)
    clock.block(w, "outside", 8)
    for item in ("wood", "scrap", "pan", "fuel"):
        accounts.consume(w, OTHER, item, accounts.available(w, OTHER, item))
    timber = w.economy.land["Alderwick"].resources["wood"]
    production.withdraw(timber, timber.stock)
    if not ore:
        accounts.consume(w, OTHER, "ore", accounts.available(w, OTHER, "ore"))
        pool = w.economy.land["Alderwick"].resources["ore"]
        production.withdraw(pool, pool.stock)
    accounts.endow(w, SHOP, 0, {"fuel": 83 - accounts.available(w, SHOP, "fuel")})
    accounts.endow(w, OTHER, 0, {"food": meals})
    w.check()
    clock.advance(w, 9 * DAY)
    w.check()
    return w


def test_fuel_opens_an_unrelated_trade_only_if_there_is_something_to_smelt() -> None:
    w = foundry(meals=500)
    offer, later = [e for e in w.events if e.kind == "counteroffer" and "fuel" in e.text]
    approved = find(w, "trade acceptance", "fuel")
    arrived = find(w, "delivery", "fuel")
    assert (offer.actor, approved.actor) == ("Mira", "Odo")
    assert arrived.changes["fuel"] == approved.changes["units"] == 36
    basis = received_terms(w, offer, approved)
    assert "forge from ore" in basis.text
    forge = next(
        e for e in w.events if e.kind == "work" and e.actor == "Hal" and e.changes.get("parts")
    )
    assert forge.at > arrived.at and forge.changes["hours"] == -4
    assert {k: forge.changes[k] for k in ("fuel", "ore", "parts")} == {
        "fuel": -1,
        "ore": -2,
        "parts": 6,
    }

    # The buyer posted again one hour before the shipment arrived.
    # The seller can act on that dated request even after the buyer has the fuel.
    sent = find(w, "dispatch", "fuel")
    renewed = next(
        e for e in w.events if e.kind == "trade posting" and e.actor == "Odo" and e.at > sent.at
    )
    assert renewed.at + H == arrived.at and renewed.changes["demand fuel"] == 36
    assert sent.number not in renewed.causes and arrived.causes == [sent.number]
    assert later.at == renewed.at + DAY and later.changes == {"price": 1, "units": 21}
    assert any(
        e.number in later.causes and renewed.number in e.causes
        for e in w.events
        if e.kind == "trade circular"
    )
    clock.advance(w, later.at + DAY)
    refusal = find(w, "trade refusal", "fuel")
    assert refusal.actor == "Odo" and renewed.number in refusal.causes
    assert find(w, "dispatch", "fuel") == sent
    w.check()

    absent = foundry(ore=False, meals=500)
    assert find(absent, "counteroffer", "fuel").changes == offer.changes
    assert find(absent, "trade refusal", "fuel").actor == "Odo"
    assert not any(e.kind == "dispatch" and "fuel" in e.text for e in absent.events)


def test_purchase_does_not_compel_a_smith_to_ignore_the_food_shortage() -> None:
    w = foundry()
    arrived = find(w, "delivery", "fuel")
    assert arrived.changes["fuel"] == 36 and accounts.available(w, OTHER, "ore") >= 2
    choices = [e for e in w.events if e.actor == "Hal" and e.at > arrived.at]
    assert any(e.kind == "work decision" and "gather" in e.text for e in choices)
    assert any(e.kind == "work" and e.changes.get("food", 0) > 0 for e in choices)
    assert not any(e.kind == "work" and e.changes.get("parts") for e in choices)


@pytest.mark.parametrize(
    "initial,supplied,loaded,released",
    [
        (441, False, 0, 0),
        (475, False, 34, 0),
        (475, True, 34, 34),
        (477, False, 36, 0),
        (477, True, 36, 36),
        (492, False, 36, 36),
        (499, False, 36, 36),
    ],
)
def test_a_late_statement_can_prompt_a_separate_order_only_for_the_missing_amount(
    initial: int, supplied: bool, loaded: int, released: int
) -> None:
    w = autumn(flour=initial, closure=10)
    if supplied:
        accounts.endow(w, "Ari", 0, {"flour": 1})
    clock.block(w, "grain", 12)
    clock.advance(w, 279 * DAY)
    # A sale to a resident and ingredients used at work both appear in
    # the shop's books. Do not charge the trial that used the sample again.
    uses = [
        (event.at // DAY, -event.changes["flour"])
        for event in w.events
        if event.town == "Alderwick" and event.kind == "work" and event.changes.get("flour", 0) < 0
    ]
    [sample] = [
        e for e in w.events if e.kind == "purchase" and e.town == "Alderwick" and e.changes.get("flour")
    ]
    assert sample.at // DAY == 273 and sample.changes["flour"] == 1
    assert any(
        e.actor == sample.actor
        and e.kind == "trial"
        and e.changes.get("flour") == -1
        and e.number > sample.number
        for e in w.events
    )
    total = sum(qty for _, qty in uses) + sample.changes["flour"]
    recent = sum(qty for day, qty in uses if day >= 275)
    assert (total, recent) == (115, 78)
    forecast = (9 * recent + 3) // 4
    assert freight.forecast_use(w, "Alderwick", "flour") == forecast
    assert loaded == min(36, max(0, initial - total - 150 - forecast))
    # A later purchase can draw the market below its protected reserve
    # even though the goods for this shipment were already set aside.
    late = w.tasks["Ari"]
    if supplied:
        assert late.verb == "experiment" and accounts.claims(late)["Ari"] == {"flour": 1}
    else:
        assert late.verb == "buy" and late.holds[OTHER]["flour"] == 1
    assert accounts.available(w, OTHER, "flour") == initial - total - loaded - int(not supplied)
    if loaded:
        assert w.tasks["Odo"].holds[OTHER] == {"flour": loaded}
        assert w.tasks["Odo"].decision < late.decision
    clock.advance(w, 280 * DAY + 3 * H)
    if loaded and not released:
        assert any(
            e.actor == "Odo" and e.kind == "blocked" and "local reserve" in e.text for e in w.events
        )
        assert not any(e.kind == "dispatch" and "flour" in e.text for e in w.events)
    accepted = find(w, "trade acceptance", "flour")
    statement = find(w, "trade statement", "flour")
    assert accepted.changes["units"] == 36
    assert statement.at == 280 * DAY and statement.changes == {"dispatched": released, "agreed": 36}
    shipments = [e for e in w.events if e.kind == "dispatch" and "flour" in e.text]
    assert sum(e.changes["units"] for e in shipments) == released
    assert sum(e.changes["price"] for e in shipments) == released * 2
    assert all(x.number in statement.causes for x in shipments)
    assert not statement.audience
    # The road closes after dispatch. The closing letter has a life of its own.
    clock.block(w, "road", 2)
    clock.advance(w, 282 * DAY - 1)
    assert not any("Closing statement" in s for s in bargains.register(w, T))
    assert not any(e.kind == "trade circular" and statement.number in e.causes for e in w.events)
    offset = len(w.events)
    restored = World.model_validate_json(w.model_dump_json())
    assert not restored.events
    clock.advance(w, 282 * DAY)
    receipt = next(e for e in w.events if e.kind == "trade circular" and statement.number in e.causes)
    assert receipt.at == w.at
    assert any(f"{released} of 36 flour" in s for s in bargains.register(w, T))
    notice = next(e for e in w.events if e.kind == "trade decision" and receipt.number in e.causes)
    assert notice.actor == "Mira" and not notice.audience
    assert not any(x.sender == "outside" for x in w.economy.freight)
    if released < 36:
        order = w.tasks["Mira"]
        assert order.verb == "dispatch" and order.decision == notice.number and order.due == w.at + H
        assert order.holds["outside"] == {"flour": 36 - released}
    clock.advance(w, 282 * DAY + H)
    clock.advance(restored, w.at)
    assert restored.model_dump() == w.model_dump()
    assert restored.events == w.events[offset:] and restored.cause == w.cause == 0
    tenders.receive(w)
    assert find(w, "trade statement", "flour") == statement
    actual = [x for x in w.economy.freight if x.sender == "outside" and x.buyer == SHOP]
    if released == 36:
        assert not actual and "close the order" in notice.text
    else:
        [lot] = actual
        assert lot.units == 36 - released and lot.item == "flour" and lot.paid > 0
        event = next(e for e in w.events if e.number == lot.source)
        assert receipt.number in event.causes and event.at == receipt.at + H
    w.check()


def test_a_smaller_replacement_does_not_suppress_an_ordinary_restocking_request() -> None:
    w = autumn(flour=475, closure=9)
    accounts.endow(w, "Ari", 0, {"flour": 1})
    clock.block(w, "grain", 12)
    clock.advance(w, 281 * DAY + 6 * H)
    assert find(w, "trade statement", "flour").changes["dispatched"] == 34
    [lot] = [
        x for x in w.economy.freight if x.sender == "outside" and x.buyer == SHOP and x.item == "flour"
    ]
    assert lot.units == w.economy.land[T].capacity == 72
    w.check()


@pytest.mark.parametrize("initial", [500, 537, 540, 600, 612])
def test_a_larger_supply_allows_an_earlier_regular_shipment(initial: int) -> None:
    w = autumn(flour=initial)
    clock.advance(w, 278 * DAY + H)
    [order] = [e for e in local_decisions(w) if "regular price" in e.text and "flour" in e.text]
    sent = find(w, "dispatch", "flour")
    delivery = find(w, "delivery", "flour")
    assert order.actor == "Odo" and order.counterparty == "Mira"
    assert order.at == 277 * DAY and sent.at == order.at + H and sent.changes["price"] == 36
    assert any(
        (e := w.current_event(key)) and e.kind == "attempt" and order.number in e.causes
        for key in sent.causes
    )
    assert sent.changes["units"] == 36 and delivery.changes["flour"] == 36
    assert delivery.at == sent.at + DAY and delivery.causes == [sent.number]
    assert not any(e.kind == "counteroffer" and "flour" in e.text for e in w.events)
    w.check()
