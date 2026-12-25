"""Money, cargo and carrier capacity are committed only by elapsed work."""

from pathlib import Path

import pytest

from living_world.application.journal import Ledger
from living_world.domain import accounts
from living_world.domain.state import DAY, Command, H, Invalid, Task, World
from living_world.settings.coast import opening
from living_world.simulation import activities, clock, freight, shipping, tenders
from living_world.simulation.decisions import disabled

T = "Greyhaven"
S = T + " market"


def test_competing_sellers_cannot_claim_the_same_eager_buyer_or_the_same_lane() -> None:
    w = opening()
    w.at = 8 * H
    e = w.economy
    e.land[T].capacity = 8
    e.demand["boards"] = 6
    for n in ["Bess", "Ruan"]:
        accounts.endow(w, n, 0, {"boards": 6, "fish": 4})
    before = accounts.totals(w)
    cash = e.cash["outside"]
    clock.begin(w, Task(actor="Ruan", verb="ship", target="outside", item="boards", units=6))
    assert e.cash["outside"] == cash - 18 and e.demand["boards"] == 6 and not e.freight
    assert freight.load(w, T + " outside") == 6 and accounts.totals(w) == before
    for item, units, why in [("boards", 1, "buyer"), ("fish", 3, "room")]:
        with pytest.raises(Invalid, match=why):
            clock.begin(w, Task(actor="Bess", verb="ship", target="outside", item=item, units=units))
    clock.advance(w, 9 * H - 1)
    activities.stop(w, "Ruan", suspend=True)
    assert not freight.load(w, T + " outside") and e.cash["outside"] == cash
    clock.begin(w, Task(actor="Bess", verb="ship", target="outside", item="fish", units=4))
    with pytest.raises(Invalid, match="room"):
        activities.resume(w, "Ruan")
    clock.advance(w, w.tasks["Bess"].due)
    assert len(e.freight) == 1 and e.freight[0].item == "fish"
    assert accounts.totals(w) == before
    w.check()


def test_separate_purses_still_compete_for_the_same_boat_and_arrival_is_exact() -> None:
    w = opening()
    e = w.economy
    e.land[T].capacity = 12
    accounts.consume(w, S, "grain", e.stock[S]["grain"] - 10)
    freight.commission(w, "Mira", True)
    w.at = 22 * H + 33
    clock.begin(w, Task(actor="Jon", verb="order", item="grain", units=6))
    freight.draw_grain(w, T, submit=clock.begin)
    assert freight.expected(w, T, "grain") == 6 and not e.freight
    assert w.tasks["Jon"].holds["Jon"] == {"coins": 2}
    assert w.tasks["Mira"].holds[S] == {"coins": 2}
    assert w.tasks["Mira"].due == w.tasks["Jon"].due == w.at + H
    clock.advance(w, w.tasks["Jon"].due)
    assert e.markets[T].standing_loads == 1
    (lot,) = [q for q in e.freight if q.buyer == "Jon"]
    assert lot.due == w.at + 3 * DAY
    clock.advance(w, lot.due - 1)
    assert lot in e.freight
    clock.advance(w, lot.due)
    assert lot not in e.freight
    delivered = [x for x in w.events if lot.source in x.causes and x.kind == "delivery"]
    assert len(delivered) == 1 and delivered[0].at == lot.due
    w.check()


@pytest.mark.parametrize("interruption", ["mandate", "toll", "route", "site", "none"])
def test_an_interrupted_freight_order_rechecks_the_actual_terms(interruption: str) -> None:
    w = opening()
    w.at = 8 * H
    e = w.economy
    shop = w.towns[1] + " market"
    person = "Bess"
    accounts.endow(w, person, 0, {"boards": 5})
    funds = e.cash[shop]
    before = w.people[person].inventory["boards"]
    clock.begin(w, Task(actor=person, verb="ship", item="boards", units=5, target=w.towns[1]))
    clock.advance(w, w.at + H - 1)
    assert not e.freight and e.cash[shop] < funds
    if interruption == "mandate":
        tenders.mandate(w, "Odo", False)
    elif interruption == "toll":
        w.civic.toll[T] = 3
    elif interruption == "route":
        clock.block(w, "road", 2)
    elif interruption == "site":
        w.services[T]["landing"] = "Yard"
    clock.advance(w, w.at + 1)
    assert w.people[person].labor == 7 and person not in w.tasks
    assert bool(e.freight) == (interruption == "none")
    if interruption != "none":
        assert e.cash[shop] == funds and not freight.load(w, T + " road")
        assert w.people[person].inventory["boards"] == before
        assert any(x.kind == "blocked" and x.actor == person for x in w.events)
    w.check()


def test_cancelling_a_standing_order_invalidates_unfinished_loading() -> None:
    w = opening()
    w.at = 8 * H
    e = w.economy
    accounts.consume(w, S, "grain", e.stock[S]["grain"] - 430)
    before = e.cash[S]
    freight.commission(w, "Mira", True)
    freight.draw_grain(w, T, submit=clock.begin)
    assert w.tasks["Mira"].effort == 2
    clock.advance(w, 9 * H)
    activities.stop(w, "Mira", suspend=True)
    assert e.cash[S] == before and not e.freight
    freight.commission(w, "Mira", False)
    with pytest.raises(Invalid, match="ended"):
        activities.resume(w, "Mira")
    assert w.people["Mira"].labor == 7 and not e.markets[T].standing_loads
    w.check()


def test_loading_that_crosses_midnight_reserves_the_departure_day() -> None:
    w = opening()
    w.at = 23 * H + 10
    w.economy.land[T].capacity = 5
    clock.begin(w, Task(actor="Jon", verb="order", item="grain", units=5))
    assert freight.load(w, T + " outside") == 0
    assert freight.load(w, T + " outside", 1) == 5
    with pytest.raises(Invalid, match="room"):
        clock.begin(w, Task(actor="Vera", verb="order", item="grain"))
    clock.advance(w, DAY + 10)
    assert freight.load(w, T + " outside") == 5
    assert any(q.buyer == "Jon" and q.sent == w.at for q in w.economy.freight)
    w.check()


def test_private_order_and_delayed_instruction_keep_exact_charges_on_reload(tmp_path: Path) -> None:
    for delayed in [False, True]:
        db = Ledger(tmp_path)
        name = "delayed" if delayed else "direct"
        w = opening()
        w.player = "Jon"
        db.start(name, w)
        if delayed:
            db.run(name, Command(kind="order", text="in 1 minute, order 6 grain"))
            _, pending = db.run(name, Command(kind="wait", text="1h", until=H))
            assert pending.tasks["Jon"].holds["outside"] == {"grain": 6}
            db = Ledger(tmp_path)
            _, z = db.run(name, Command(kind="wait", text="until finished", until=H + 60))
        else:
            _, z = db.run(name, Command(kind="action", text="order 6 grain"))
        assert z.people["Jon"].labor == 7 and w.people["Jon"].coins - z.people["Jon"].coins == 2
        event = next(x for x in db.history(name) if x.kind == "dispatch")
        assert event.resolution and event.resolution.completed and event.resolution.elapsed == H
        assert event.at == H + int(delayed) * 60 and len(z.economy.freight) == 1
        assert db.replay(name) == (3 if delayed else 1)


def test_player_can_see_remaining_slots_and_recheck_after_release_or_rollover() -> None:
    from living_world.simulation import play

    w = opening()
    play.enter(w, "", "Kestrel")
    w.at = DAY - 2 * H
    accounts.consume(w, S, "grain", w.economy.stock[S]["grain"] - 1)
    w.economy.land[T].capacity = 12
    clock.begin(w, Task(actor="Jon", verb="order", item="grain", units=10))
    assert "Space for up to 2" in play.inquiry(w, "grain")
    assert "order 2 grain" in play.suggestions(w)
    clock.begin(w, Task(actor="Bess", verb="order", item="grain", units=2))
    assert "freight route is full" in play.inquiry(w, "grain")
    assert not any(s.startswith("order ") for s in play.suggestions(w))
    activities.stop(w, "Bess")
    assert "order 2 grain" in play.suggestions(w)
    clock.advance(w, DAY - H)
    assert "grain stall" in w.stop_reason and w.tasks["Jon"].due == DAY - H
    play.step(w, Command(kind="wait", until=DAY - H), disabled)
    assert w.at == DAY - H and w.tasks["Jon"].verb == "eat"
    assert any(e.actor == "Jon" and e.at == w.at and e.kind == "dispatch" for e in w.events)
    assert "order 10 grain" in play.suggestions(w)
    assert freight.space(w, T, "outside", w.day) == 2
    w.people[w.player].site = "Mill"
    assert "Space for" not in play.inquiry(w, "grain")
    assert not any(s.startswith("order ") for s in play.suggestions(w))
    w.check()


@pytest.mark.parametrize("item", ["parts", "grain"])
@pytest.mark.parametrize("loss", [0, 1])
def test_road_and_outside_sales_share_one_local_reserve_until_departure(item: str, loss: int) -> None:
    w = opening()
    e = w.economy
    buyer = w.towns[1]
    destination = buyer + " market"
    # A posted shortfall of one and a more eager outside buyer.
    for town in w.towns:
        shop = town + " market"
        for product in ("flour", "fuel", "parts"):
            target = e.markets[town].needs[product]
            if product == item:
                target += 3 if town == T else -1
            accounts.make(w, shop, product, target - accounts.available(w, shop, product))
    if item == "grain":
        accounts.make(w, S, item, freight.reserve_floor(w, T) + 3 - accounts.available(w, S, item))
        accounts.consume(
            w,
            destination,
            item,
            accounts.available(w, destination, item) - freight.grain_target(w, buyer) + 1,
        )
    for town in w.towns:
        tenders.publish(w, town)
    w.at = DAY + 4 * H
    tenders.receive(w)
    # The harvest is now a day nearer. Recompute today's actual protection.
    floor = freight.reserve_floor(w, T) if item == "grain" else e.markets[T].needs[item]
    before = accounts.available(w, S, item)
    cash = e.cash[S]
    t = Task(actor="Mira", verb="dispatch")
    clock.begin(w, t)
    assert [(q.route, q.units) for q in t.loads if q.item == item] == [
        ("road", 1),
        ("outside", before - floor - 1),
    ]
    assert accounts.available(w, S, item) == floor and not e.freight
    clock.advance(w, t.due - 1)
    if loss:
        accounts.consume(w, S, item, loss)
    clock.advance(w, t.due)
    sent = [lot for lot in e.freight if lot.item == item]
    posting = e.markets[buyer].posting
    assert posting
    if loss:
        assert not sent and e.cash[S] == cash
        assert accounts.possessed(w, S)[item] == before - loss
        assert any(
            x.actor == "Mira" and x.kind == "blocked" and "local reserve" in x.text for x in w.events
        )
        assert posting.demand[item] == 1
    else:
        assert {lot.buyer: lot.units for lot in sent} == {destination: 1, "outside": before - floor - 1}
        assert e.cash[S] > cash and accounts.possessed(w, S)[item] == floor
        assert posting.demand[item] == 1 and not posting.remaining(item)
    w.check()


def test_an_unseen_export_can_block_a_sale_only_when_the_carrier_checks_the_bid() -> None:
    w = opening()
    w.economy.demand["wool"] = 4
    accounts.endow(w, "Harri", 0, {"wool": 4})
    accounts.transfer(w, "outside", S, "flour", 90)
    offer = Task(actor="Mira", town=T, verb="dispatch")
    shipping.propose(w, offer)
    assert any(q.item == "wool" and q.units == 4 for q in shipping.offers(w, offer))
    clock.begin(w, Task(actor="Harri", verb="ship", target="outside", item="wool", units=4))
    assert w.events[-1].audience == ["Harri"]
    now = Task(actor="Mira", town=T, verb="dispatch")
    shipping.propose(w, now)
    assert now.tenders == offer.tenders
    assert all(q.item != "wool" for q in shipping.offers(w, now))
    activities.stop(w, "Harri")
    assert any(q.item == "wool" and q.units == 4 for q in shipping.offers(w, now))
    w.check()


@pytest.mark.parametrize("item", ["parts", "boards"])
def test_only_completed_exports_enter_the_external_buyers_stock(item: str) -> None:
    w = opening()
    w.at = 8 * H
    e = w.economy
    e.demand[item] = 5
    original = accounts.possessed(w, "outside").get(item, 0)
    exports = e.shipments.exports
    for n, amount in [("Bess", 2), ("Ruan", 3)]:
        accounts.endow(w, n, 0, {item: amount})
        clock.begin(w, Task(actor=n, verb="ship", target="outside", item=item, units=amount))
        clock.advance(w, w.tasks[n].due)
    first, last = e.freight
    assert first.due + H == last.due and exports.sent[item] == 5
    clock.advance(w, first.due - 1)
    assert not exports.received.get(item) and accounts.possessed(w, "outside").get(item, 0) == original
    clock.advance(w, first.due)
    assert first not in e.freight and last in e.freight
    assert exports.sent[item] > exports.received[item] > 0
    assert exports.received[item] == 2 and accounts.possessed(w, "outside")[item] == original + 2
    e.shipments.check(e.freight, e.outside_routes)
    history = list(w.events)
    w = World.model_validate_json(w.model_dump_json())
    e = w.economy
    exports = e.shipments.exports
    assert last in e.freight and exports.sent[item] - exports.received[item] == last.units
    clock.advance(w, last.due)
    assert exports.received[item] == exports.sent[item] == 5
    assert last not in e.freight and accounts.possessed(w, "outside")[item] == original + 5
    assert not e.shipments.imports.received.get(item)
    for lot in (first, last):
        [receipt] = [e for e in history + w.events if e.kind == "delivery" and lot.source in e.causes]
        assert receipt.at == lot.due and receipt.changes == {item: lot.units}
    w.check()
