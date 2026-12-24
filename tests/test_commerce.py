"""Dated bids, travel with market property and loading at a different site."""

from pathlib import Path

import pytest

from living_world.application.journal import Ledger
from living_world.domain import accounts
from living_world.domain.state import DAY, Command, H, Invalid, Task
from living_world.settings.coast import opening
from living_world.simulation import activities, clock, freight, play, shipping

TOWN, N, SHOP = "Greyhaven", "Mira", "Greyhaven market"


def test_ordinary_trade_takes_real_goods_to_the_landing_before_booking_and_departure(
    tmp_path: Path,
) -> None:
    w = opening(layout="districts")
    clock.advance(w, DAY - 1)
    db = Ledger(tmp_path)
    db.start("trade", w)
    _, decision = db.run("trade", Command(kind="advance", until=DAY))
    trip = decision.tasks[N]
    assert trip.verb == shipping.CONSIGN and trip.holds == {SHOP: {"boards": 2}}
    assert accounts.possessed(decision, SHOP)["boards"] == 9
    assert decision.economy.markets[TOWN].issues[0]["wool"] == 2
    assert (
        accounts.available(decision, SHOP, "wool") == 10
        and freight.surplus(decision, TOWN, "wool") == 0
    )
    initial = decision.economy.cash[SHOP]
    _, out = db.run("trade", Command(kind="advance", until=DAY + 60))
    load = out.economy.loads[N]
    assert load.outbound and load.manifest == {"boards": 2}
    assert not freight.expected(out, TOWN, "boards")
    assert accounts.possessed(out, SHOP)["boards"] == 7
    assert out.tasks[N].item == "Harbor" and out.tasks["Odo"].item == "Market"
    assert not freight.expected(out, TOWN, "flour") and not freight.load(out, TOWN + " outside")
    assert out.economy.cash[SHOP] == initial
    _, docking = db.run("trade", Command(kind="advance", until=out.tasks[N].due))
    assert docking.people["Odo"].site == "Market" and docking.tasks["Odo"].item == "Ford"
    booking = docking.tasks[N]
    assert docking.people[N].site == "Harbor" and booking.verb == "dispatch"
    assert booking.holds[load.account] == {"boards": 2} and booking.holds[SHOP] == {"coins": 49}
    assert booking.due == docking.at + 2 * H and freight.load(docking, TOWN + " outside") == 72
    assert (
        not freight.incoming(docking, TOWN, "flour") and freight.expected(docking, TOWN, "flour") == 63
    )
    assert docking.economy.loads[N].manifest == accounts.possessed(docking, load.account)
    _, sent = db.run("trade", Command(kind="advance", until=booking.due))
    assert {(x.item, x.units) for x in sent.economy.freight if x.agent == N} == {
        ("flour", 63),
        ("parts", 7),
        ("boards", 2),
    }
    assert sent.economy.cash[SHOP] == initial - 49 + 6 and not sent.economy.loads[N].manifest
    assert sent.people[N].labor == docking.people[N].labor - 2
    assert sent.tasks[N].item == "Market"
    rev, done = db.run("trade", Command(kind="advance", until=sent.tasks[N].due + 60))
    assert done.people[N].site == "Market" and N not in done.economy.loads
    assert done.people["Odo"].site == "Ford" and done.tasks["Odo"].item == "Market"
    assert [(lot.item, lot.units) for lot in done.economy.freight if lot.agent == "Odo"] == [
        ("flour", 48)
    ]
    assert any(
        e.actor == N and e.kind == "journey considered" and e.choice == "go"
        for e in db.history("trade", viewer=N, limit=done.serial)
    )
    assert Ledger(tmp_path).replay("trade") == rev


@pytest.mark.parametrize("change", ["mandate", "competing use", "interrupted", "closure", "delivery"])
def test_early_market_terms_are_neither_payment_nor_a_guarantee_of_sale(change: str) -> None:
    w = opening(layout="districts")
    clock.advance(w, DAY + 60)
    e = w.economy
    load = e.loads[N]
    cash = e.cash[SHOP]
    if change == "mandate":
        freight.handover(w, TOWN, "Bess", w.serial)
    elif change == "competing use":
        accounts.consume(w, SHOP, "boards", 2)
    elif change == "closure":
        w.blocked["outside"] = 2
    elif change == "delivery":
        accounts.transfer(w, "outside", SHOP, "flour", 60)
    clock.advance(w, w.tasks[N].due)
    if change == "interrupted":
        clock.advance(w, w.at + H)
        activities.stop(w, N, suspend=True)
        assert accounts.possessed(w, load.account) == {"boards": 2}
        accounts.consume(w, SHOP, "boards", 2)
        with pytest.raises(Invalid, match="reserve"):
            activities.resume(w, N)
        activities.stop(w, N, paused=True)
    clock.advance(w, DAY + 3 * H)
    lots = {x.item: x.units for x in e.freight if x.agent == N}
    if change == "competing use":
        assert lots == {"boards": 1, "flour": 63, "parts": 7}
        assert e.stock[SHOP]["boards"] == 6 and e.cash[SHOP] == cash - 49 + 3
        assert N not in e.loads
    elif change == "delivery":
        assert lots == {"boards": 2, "flour": 3, "parts": 7}
        assert e.cash[SHOP] == cash - 9 + 6 and N not in e.loads
    else:
        assert not lots and e.cash[SHOP] == cash
        assert e.loads[N].outbound and accounts.possessed(w, load.account) == {"boards": 2}
        assert freight.load(w, TOWN + " outside") == 0
    w.check()


@pytest.mark.parametrize("decision", ["unreachable", "declined"])
def test_trip_offers_distinguish_an_unusable_landing_from_a_refused_risk(decision: str) -> None:
    w = opening(layout="districts")
    clock.advance(w, DAY - 1)
    harbor = w.ways[TOWN]["Harbor"]
    if decision == "unreachable":
        harbor.closed_until = 2 * DAY
    else:
        w.people[N].traits["risk"] = 0
        harbor.risk = 4
        w.people[N].skills[harbor.skill] = 0
    clock.advance(w, DAY + H)
    assert not any(x.agent == N for x in w.economy.freight)
    assert not freight.expected(w, TOWN, "flour")
    assert not any(e.actor == N and e.kind == "goods entrusted" for e in w.events)
    considered = [
        e.choice
        for e in w.events
        if e.at >= DAY and e.actor == N and e.kind == "journey considered" and "freight" in e.text
    ]
    if decision == "unreachable":
        assert any(e.actor == N and e.kind == "route unavailable" for e in w.events) and not considered
    else:
        assert considered == ["stay"]
    w.check()


@pytest.mark.parametrize("payer", ["shop", "chair"])
def test_signed_load_and_public_purchase_need_identical_travel_and_actual_loading(payer: str) -> None:
    w = opening()
    w.services[TOWN]["landing"] = "Harbor"
    w.at = 4 * H
    accounts.consume(
        w, SHOP, "grain", accounts.available(w, SHOP, "grain") - freight.grain_target(w, TOWN) + 30
    )
    chair = w.civic.leaders[TOWN]
    n = N if payer == "shop" else chair
    w.player = n
    shop = w.economy.cash[SHOP]
    public = w.treasury[TOWN]
    if payer == "shop":
        clock.begin(w, Task(actor=N, verb="reserve", item="grain"))
        freight.draw_grain(w, TOWN, submit=clock.begin)
    else:
        clock.begin(w, Task(actor=chair, verb="purchase", item="grain", travel_to=True))
    assert w.tasks[n].item == "Harbor" and w.tasks[n].due > w.at
    assert not freight.expected(w, TOWN, "grain")
    accounts.transfer(w, "outside", SHOP, "grain", 6)
    clock.advance(w, w.tasks[n].due)
    booking = w.tasks[n]
    assert booking.due == w.at + H and booking.loads[0].units == 24
    assert not freight.incoming(w, TOWN, "grain")
    assert freight.expected(w, TOWN, "grain") == 24
    clock.advance(w, booking.due)
    assert freight.incoming(w, TOWN, "grain") == 24
    assert w.treasury[TOWN] == public - (8 if n == chair else 0)
    assert w.economy.cash[SHOP] == shop - (8 if n == N else 0)
    w.check()


def test_market_will_not_pay_for_a_covered_order_after_loading_started() -> None:
    w = opening()
    w.at = 4 * H
    cash = w.economy.cash[SHOP]
    freight.orders(w, TOWN, submit=clock.begin)
    end = w.tasks[N].due
    clock.advance(w, end - 1)
    accounts.transfer(w, "outside", SHOP, "flour", 150)
    clock.advance(w, end)
    assert not freight.incoming(w, TOWN, "flour") and w.economy.cash[SHOP] == cash
    assert any(e.actor == N and e.kind == "blocked" and "shortage" in e.text for e in w.events)
    w.check()


@pytest.mark.parametrize("change", ["walk", "delivery", "replaced", "moved", "closed", "cancelled"])
def test_conflicting_activity_defers_inspection_not_a_preapproved_purchase(change: str) -> None:
    w = opening()
    w.at = DAY - 60
    w.services[TOWN]["landing"] = "Harbor"
    clock.begin(w, Task(actor=N, verb="move", item="Inn"))
    clock.advance(w, DAY)
    later = next(q for q in w.revisit if q.actor == N and q.topic == "trade")
    assert later.due == w.tasks[N].due and not freight.expected(w, TOWN, "flour")
    if change == "delivery":
        accounts.transfer(w, "outside", SHOP, "flour", 100)
    if change == "replaced":
        freight.handover(w, TOWN, "Bess", w.serial)
    clock.advance(w, later.due)
    if change == "replaced":
        assert N not in w.tasks
    else:
        assert w.tasks[N].item == "Square"
        assert not freight.load(w, TOWN + " outside")
        if change in {"moved", "closed"}:
            w.services[TOWN]["market"] = "Mill"
            if change == "closed":
                w.ways[TOWN]["Mill"].closed_until = 2 * DAY
        if change == "cancelled":
            activities.stop(w, N)
    clock.advance(w, DAY + 3 * H)
    sent = {x.item: x.units for x in w.economy.freight if x.agent == N}
    if change == "delivery":
        assert "flour" not in sent and sent.get("parts")
    elif change in {"cancelled", "replaced"}:
        assert not sent and not any(x.actor == N and x.kind == "market visit" for x in w.events)
    elif change == "closed":
        assert not sent and w.people[N].site == "Square"
        assert not any(x.kind == "market visit" and x.actor == N for x in w.events)
    elif change == "moved":
        visit = next(x for x in w.events if x.actor == N and x.kind == "market visit")
        assert visit.at == DAY + 44 * 60 and visit.site == "Mill"
        assert any(
            x.actor == N and x.at == DAY + 29 * 60 and x.kind == "route revised" for x in w.events
        )
        assert sent == {"flour": 72}
    else:
        visit = next(x for x in w.events if x.actor == N and x.kind == "market visit")
        assert visit.at > later.due and visit.site == "Square"
        assert sent == {"flour": 72}
    assert not any(q.actor == N and q.topic == "trade" for q in w.revisit)
    w.check()


def test_a_standing_mandate_discloses_the_journey_and_cannot_read_distant_books() -> None:
    w = opening()
    play.enter(w, N, "")
    w.services[TOWN]["landing"] = "Harbor"
    assert "carry goods to the landing" in play.inquiry(w, "trade")
    assert "reserve trade" in play.suggestions(w)
    clock.begin(w, Task(actor=N, verb="move", item="Harbor"))
    clock.advance(w, w.tasks[N].due)
    assert "reserve trade" not in play.suggestions(w)
    assert "manage 4300 grain" not in play.inquiry(w, "trade")
    assert "order 10 grain" in play.inquiry(w, "trade")
    with pytest.raises(Invalid):
        clock.begin(w, Task(actor=N, verb="reserve", item="trade"))
    w.check()


@pytest.mark.parametrize("item", ["wool", "parts"])
@pytest.mark.parametrize(("business", "expected"), [("cancel", 5), ("buy", 0), ("sell", 6)])
def test_local_use_and_time_to_replace_goods_change_the_next_export_offer(
    item: str, business: str, expected: int
) -> None:
    w = opening()
    w.at = DAY - H - 1
    m = w.economy.markets[TOWN]
    for product in [*freight.STAPLES, "wool"]:
        target = m.needs[product] + 5 * int(item == product)
        if target > accounts.available(w, SHOP, product):
            accounts.endow(w, SHOP, 0, {product: target - accounts.available(w, SHOP, product)})
    accounts.endow(w, "Jon", 5, {item: 1})
    verb = "sell" if business == "sell" else "buy"
    clock.begin(w, Task(actor="Jon", verb=verb, item=item))
    assert not m.issues
    if business == "cancel":
        activities.stop(w, "Jon")
    clock.advance(w, DAY)
    assert m.issues == ({0: {item: 1}} if business == "buy" else {})
    assert freight.forecast_use(w, TOWN, item) == (7 if business == "buy" else 0)
    exported = sum(
        q.units for task in w.tasks.values() for q in task.loads if q.item == item and q.seller == SHOP
    )
    assert exported == expected
    if business == "buy":
        # At the same price and stock, earlier replacement makes some of the same goods saleable.
        accounts.endow(w, SHOP, 0, {item: 3})
        assert freight.surplus(w, TOWN, item) == 0
        w.economy.land[TOWN].travel_days = 1
        assert freight.surplus(w, TOWN, item) == 2
    w.check()


def test_returned_supplies_do_not_count_as_use_and_remote_production_waits_for_a_report() -> None:
    w = opening(layout="districts")
    n = "Bess"
    w.player = n
    m = w.economy.markets[TOWN]
    w.economy.assets[w.economy.tools[n]].site = "Yard"
    clock.begin(w, Task(actor=n, verb="work", item="build", work_for="paid", travel_to=True))
    clock.advance(w, 9 * 60)
    assert w.economy.loads[n].manifest == {"wood": 2} and not m.issues
    cancelled = w.model_copy(deep=True)
    activities.stop(cancelled, n)
    clock.begin(cancelled, Task(actor=n, verb="deliver load"))
    clock.advance(cancelled, cancelled.tasks[n].due)
    assert n not in cancelled.economy.loads and not cancelled.economy.markets[TOWN].issues
    clock.advance(w, 270 * 60 - 1)
    assert w.economy.loads[n].performance and not m.issues
    clock.advance(w, 270 * 60)
    assert m.issues == {0: {"wood": 2}}
    w.check()
    m.issues[0]["coins"] = 1
    with pytest.raises(Invalid, match="market issues"):
        w.check()


@pytest.mark.parametrize("other_market", [False, True])
def test_a_merchant_checks_the_books_if_there_is_still_someone_to_trade_with(
    other_market: bool,
) -> None:
    w = opening(both=other_market)
    w.services[TOWN]["market"] = "Market"
    w.at = DAY - 60
    # The closure runs through tomorrow's departure window.
    clock.block(w, "outside", 2)
    clock.advance(w, DAY + H)
    visits = [x for x in w.events if x.kind == "market visit" and x.actor == N]
    assert bool(visits) == other_market
    assert not any(x.route == "outside" for x in w.economy.freight)
    assert freight.active(w, TOWN)
    w.check()


@pytest.mark.parametrize("item", ["parts", "wool"])
@pytest.mark.parametrize(("transit", "expected"), [(3, 1), (1, 4)])
def test_a_quiet_trade_period_does_not_erase_demand_during_a_longer_replacement_cycle(
    item: str, transit: int, expected: int
) -> None:
    w = opening()
    m = w.economy.markets[TOWN]
    w.economy.land[TOWN].travel_days = transit
    for supply, limit in freight.STAPLES.items():
        if supply != item:
            accounts.endow(w, SHOP, 0, {supply: max(0, limit - accounts.available(w, SHOP, supply))})
    accounts.endow(w, SHOP, 0, {item: m.needs[item] + 7 - accounts.available(w, SHOP, item)})
    accounts.transfer(w, SHOP, "Jon", item, 3)
    assert m.issues[0][item] == 3 and accounts.available(w, SHOP, item) == m.needs[item] + 4
    # Hold all other demand constant while the last issue ages out of the trading period.
    w.at = 6 * DAY
    freight.post(w, TOWN, w.population()[TOWN])
    t = Task(actor=N, town=TOWN, verb="dispatch")
    shipping.propose(w, t)
    assert sum(q.units for q in t.tenders if q.item == item and q.buyer == "outside") == expected
    assert freight.forecast_use(w, TOWN, item) == 4 - expected
    w.at = 8 * DAY
    freight.post(w, TOWN, w.population()[TOWN])
    assert not m.issues and freight.surplus(w, TOWN, item) == 4
    w.check()


def test_a_private_booking_at_the_harbor_affects_loading_but_not_the_trip_from_the_market() -> None:
    base = opening(layout="districts")
    clock.advance(base, DAY - 1)
    base.people["Jon"].site = "Harbor"
    assert base.people[N].site == "Market"
    proposals = []
    for reserved in (0, 10):
        w = base.model_copy(deep=True)
        if reserved:
            clock.begin(w, Task(actor="Jon", verb="order", item="grain", units=reserved))
            assert N not in w.events[-1].audience
        clock.advance(w, DAY)
        decision = next(
            e for e in w.events if e.at >= DAY and e.actor == N and e.kind == "journey considered"
        )
        assert decision.choice == "go" and "72 units" in decision.text
        task = w.tasks[N]
        assert task.verb == shipping.CONSIGN and task.holds[SHOP] == {"boards": 2}
        proposals.append((decision.text, task.tenders))
        clock.advance(w, task.due)
        assert w.tasks[N].item == "Harbor" and w.economy.loads[N].manifest == {"boards": 2}
        clock.advance(w, w.tasks[N].due)
        booking = w.tasks[N]
        assert booking.verb == "dispatch" and w.people[N].site == "Harbor"
        assert sum(lot.units for lot in booking.loads) == 72 - reserved
        assert freight.load(w, TOWN + " outside") == 72
        clock.advance(w, DAY + 3 * H)
        sent = {lot.item: lot.units for lot in w.economy.freight if lot.agent == N}
        if reserved:
            assert sent == {"flour": 62}
            assert any(
                e.kind == "load delivered" and e.actor == N and e.changes == {"boards": 2}
                for e in w.events
            )
        else:
            assert sent == {"flour": 63, "parts": 7, "boards": 2}
        assert N not in w.economy.loads and w.people[N].site == "Market"
        w.check()
    assert proposals[0] == proposals[1]


def test_a_chair_can_leave_the_hall_with_authority_but_no_current_count_of_grain() -> None:
    for gap in (0, 16):
        w = opening(layout="districts")
        n = w.civic.leaders[TOWN]
        w.people[n].site = "Hall"
        w.player = n
        w.at = 4 * H
        funds = w.treasury[TOWN]
        accounts.consume(
            w, SHOP, "grain", accounts.available(w, SHOP, "grain") - freight.grain_target(w, TOWN) + gap
        )
        clock.begin(w, Task(actor=n, verb="purchase", item="grain", travel_to=True))
        [stop] = w.journeys[n].stops
        assert stop.task and stop.task.tenders[0].units == 72
        while n in w.tasks and w.tasks[n].verb == "move":
            clock.advance(w, w.tasks[n].due)
        assert w.people[n].site == "Harbor" and w.at > 4 * H and accounts.owned_coins(w, TOWN) == funds
        if gap:
            assert w.tasks[n].loads[0].units == gap and w.tasks[n].holds[TOWN] == {"coins": 6}
            clock.advance(w, w.tasks[n].due)
            assert freight.incoming(w, TOWN, "grain") == 16 and w.treasury[TOWN] == funds - 6
        else:
            assert n not in w.tasks and not freight.expected(w, TOWN, "grain")
            assert w.events[-1].kind == "journey impeded"
        w.check()
