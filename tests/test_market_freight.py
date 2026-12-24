"""A freight receipt is a report about a particular cargo, not stock at every outlet."""

from pathlib import Path

import pytest
from operations import complete_activity

from living_world.application.journal import Ledger
from living_world.domain import accounts
from living_world.domain.resources import PACK, Cargo
from living_world.domain.state import DAY, Command, H, Invalid, Task, World
from living_world.settings.coast import opening
from living_world.simulation import activities, clock, freight, play, transport

TOWN, MERCHANT, STORE = "Greyhaven", "Mira", "Greyhaven market"


def ordered() -> tuple[World, Cargo]:
    w = opening()
    w.services[TOWN]["landing"] = "Harbor"
    w.economy.land[TOWN].travel_days = 1
    accounts.consume(
        w, STORE, "grain", accounts.available(w, STORE, "grain") - freight.grain_target(w, TOWN) + 30
    )
    clock.begin(w, Task(actor=MERCHANT, verb="reserve", item="grain"))
    clock.begin(w, Task(actor=MERCHANT, verb="move", item="Harbor"))
    clock.advance(w, w.tasks[MERCHANT].due)
    freight.draw_grain(w, TOWN, submit=clock.begin)
    clock.advance(w, w.tasks[MERCHANT].due)
    lot = w.economy.freight[0]
    assert lot.site == "Harbor" and lot.units == 30 and lot.paid == 10
    clock.begin(w, Task(actor=MERCHANT, verb="move", item="Square"))
    clock.advance(w, w.tasks[MERCHANT].due)
    # Isolate the one paid lot even if today's service moves.
    for item in ("cancel", "suspend"):
        clock.begin(w, Task(actor=MERCHANT, verb="reserve", item=item))
    accounts.transfer(w, "outside", STORE, "grain", 300)
    w.services[TOWN]["landing"] = "Inn"
    return w, lot


def test_a_dated_report_can_prompt_a_real_collection_before_the_goods_become_available(
    tmp_path: Path,
) -> None:
    w, lot = ordered()
    db = Ledger(tmp_path)
    db.start("port", w)

    def at(when: int) -> World:
        return db.run("port", Command(kind="advance", until=when))[1]

    before = at(lot.due - 1)
    left = accounts.available(before, STORE, "grain")
    arrival = at(lot.due)
    assert accounts.available(arrival, STORE, "grain") == left and not freight.incoming(
        arrival, TOWN, "grain"
    )
    assert freight.expected(arrival, TOWN, "grain") == 30 and arrival.economy.deliveries["grain"] == 30
    key = next(k for k, d in arrival.society.deposits.items() if d.source == lot.source)
    assert (
        arrival.society.deposits[key].site == "Harbor"
        and accounts.available(arrival, key, "grain") == 30
    )
    assert lot.source not in arrival.people[MERCHANT].pickups
    sent = freight.assess(before, STORE, "grain", observer=MERCHANT)
    assert sent.pending == 30 and sent.evidence == (lot.source,)
    assert freight.assess(arrival, STORE, "grain", observer=MERCHANT) == sent
    db.fork("port", "unread")
    assert freight.assess(Ledger(tmp_path).load("unread")[1], STORE, "grain", observer=MERCHANT) == sent
    notice = next(m for m in arrival.society.notices if m.shipment == lot.source)
    assert notice.due >= lot.due + DAY and notice.recipient == MERCHANT
    assert lot.source not in at(notice.due - 1).people[MERCHANT].pickups
    resting = at(notice.due)
    assert resting.tasks[MERCHANT].rest and lot.source not in resting.people[MERCHANT].pickups
    awake = at(resting.tasks[MERCHANT].due)
    report = awake.people[MERCHANT].pickups[lot.source]
    assert report.amount == 30 and report.evidence > notice.source
    learned = freight.assess(awake, STORE, "grain", observer=MERCHANT)
    assert learned.awaiting == learned.pending == 30 and learned.evidence == (report.evidence,)
    assert not learned.dispatched and "Overdue" not in learned.describe(awake.at, "grain")
    assert freight.assess(db.load("unread")[1], STORE, "grain", observer=MERCHANT) == sent
    assert lot.source not in db.load("unread")[1].people[MERCHANT].pickups
    planned = at(3 * DAY)
    task = planned.tasks[MERCHANT]
    assert task.verb == "take cart" and task.cart and task.agreement == lot.source
    assert planned.people[MERCHANT].pickups[lot.source].deposit.site == "Harbor"
    assert all(not p.pickups for n, p in planned.people.items() if n != MERCHANT)
    assert planned.economy.occupied[task.cart] == MERCHANT
    assert transport.cart(planned, TOWN, 30) != task.cart
    shop = accounts.available(planned, STORE, "grain")
    out = at(3 * DAY + 60)
    assert out.tasks[MERCHANT].verb == "move" and out.tasks[MERCHANT].item == "Harbor"
    assert out.economy.loads[MERCHANT].cart == task.cart and not out.economy.loads[MERCHANT].manifest
    collecting = at(3 * DAY + 16 * 60)
    assert collecting.tasks[MERCHANT].verb == "collect" and collecting.tasks[MERCHANT].holds[key] == {
        "grain": 30
    }
    assert (
        freight.expected(collecting, TOWN, "grain") == 30
        and accounts.available(collecting, STORE, "grain") == shop
    )
    back = at(3 * DAY + 17 * 60)
    assert back.economy.loads[MERCHANT].manifest == {"grain": 30} and key not in back.society.deposits
    assert not back.people[MERCHANT].inventory.get("grain") and back.tasks[MERCHANT].item == "Square"
    assert freight.expected(back, TOWN, "grain") == 30 and not back.people[MERCHANT].pickups
    assert freight.market_supply(back, TOWN, "grain") == 30
    pending = at(3 * DAY + 33 * 60 - 1)
    assert accounts.available(pending, STORE, "grain") == shop
    rev, done = db.run("port", Command(kind="advance", until=3 * DAY + 33 * 60))
    assert accounts.available(done, STORE, "grain") == shop + 30 and not freight.expected(
        done, TOWN, "grain"
    )
    assert not freight.market_supply(done, TOWN, "grain")
    assert MERCHANT not in done.economy.loads and transport.cart(done, TOWN, 30) == task.cart
    assert Ledger(tmp_path).replay("port") == rev
    done.check()


@pytest.mark.parametrize(
    "problem", ["blocked", "small load", "changed authority", "cancelled", "no cart"]
)
def test_collection_uses_the_address_the_right_and_the_transport_actually_available(
    problem: str,
) -> None:
    w, lot = ordered()
    if problem == "blocked":
        w.ways[TOWN]["Harbor"].closed_until = 4 * DAY
    if problem in {"small load", "no cart"}:
        carts = w.economy.markets[TOWN].carts
        for k in list(carts):
            if problem == "no cart" or carts[k] > 24:
                del carts[k]
    clock.advance(w, 3 * DAY)
    n = MERCHANT
    shop = accounts.available(w, STORE, "grain")
    key = next(k for k, d in w.society.deposits.items() if d.source == lot.source)
    if problem == "blocked":
        assert any(
            e.kind == "route unavailable" and e.actor == n and "collect grain" in e.text
            for e in w.events
        )
        assert n not in w.journeys and accounts.available(w, key, "grain") == 30
    elif problem in {"small load", "no cart"}:
        clock.advance(w, 3 * DAY + 33 * 60)
        taken = 24 if problem == "small load" else PACK
        assert accounts.available(w, STORE, "grain") == shop + taken
        assert (
            accounts.available(w, key, "grain") == 30 - taken == w.people[n].pickups[lot.source].amount
        )
        assert freight.expected(w, TOWN, "grain") == 30 - taken
        assert freight.market_supply(w, TOWN, "grain") == 30 - taken
    else:
        clock.advance(w, 3 * DAY + 17 * 60 - 1)
        assert w.tasks[n].verb == "collect"
        if problem == "changed authority":
            freight.handover(w, TOWN, "Bess", w.serial)
            clock.advance(w, w.at + 1)
        else:
            activities.stop(w, n)
        assert (
            accounts.available(w, key, "grain") == 30 and accounts.available(w, STORE, "grain") == shop
        )
        assert not w.economy.loads[n].manifest and w.economy.loads[n].cart
    w.check()


@pytest.mark.parametrize("take_cart", [True, False])
def test_players_need_to_bring_a_cart_before_asking_for_a_large_load(
    tmp_path: Path, take_cart: bool
) -> None:
    w, lot = ordered()
    clock.advance(w, 2 * DAY + 3 * H)
    db = Ledger(tmp_path)
    db.start("store", w)
    n = MERCHANT
    _, player = db.enter("store", "home", actor=n)
    assert "30 grain" in play.inquiry(player, "deliveries")
    assert "take cart" in play.suggestions(player)
    shop = accounts.available(player, STORE, "grain")
    if take_cart:
        _, issued = db.run("home", Command(kind="action", text="take cart"))
        assert issued.economy.loads[n].authority == lot.source
    _, docks = db.run("home", Command(kind="action", text="walk to Harbor"))
    with pytest.raises(Invalid, match="cart"):
        db.run("home", Command(kind="action", text="take cart"))
    assert "collect" in play.suggestions(docks)
    _, collected = db.run("home", Command(kind="action", text="collect"))
    quantity = 30 if take_cart else PACK
    assert collected.economy.loads[n].manifest == {"grain": quantity}
    assert accounts.available(collected, STORE, "grain") == shop
    db.run("home", Command(kind="action", text="walk to Square"))
    rev, after = db.run("home", Command(kind="action", text="deliver load"))
    assert accounts.available(after, STORE, "grain") == shop + quantity
    assert not after.economy.loads.get(n)
    assert after.at - player.at == (32 + int(take_cart)) * 60
    assert Ledger(tmp_path).replay("home") == rev


@pytest.mark.parametrize("replaced", [False, True])
def test_a_receipt_read_before_the_letter_survives_leaving_the_counter(
    tmp_path: Path,
    replaced: bool,
) -> None:
    w = opening()
    w.at = 8 * H
    w.economy.land[TOWN].travel_days = 1
    accounts.consume(
        w, STORE, "grain", accounts.available(w, STORE, "grain") - freight.grain_target(w, TOWN) + 18
    )
    n = MERCHANT
    clock.begin(w, Task(actor=n, verb="reserve", item="grain"))
    freight.draw_grain(w, TOWN, submit=clock.begin)
    clock.advance(w, w.tasks[n].due)
    [lot] = w.economy.freight
    assert lot.units == 18 and lot.agent == n and lot.site == "Square"
    clock.begin(w, Task(actor=n, verb="reserve", item="cancel"))
    complete_activity(w, n, "move", "Harbor")
    if replaced:
        freight.handover(w, TOWN, "Bess", w.serial)
    # Isolate the moment of arrival without any intervening messenger or visits.
    w.at = lot.due - 60
    clock.advance(w, lot.due)
    entry = w.economy.markets[TOWN].inbound[lot.source]
    receipt = w.current_event(entry.evidence)
    assert receipt and receipt.kind == "delivery" and n not in receipt.audience
    assert any(
        m.shipment == lot.source and m.recipient == n and m.due > w.at for m in w.society.notices
    )
    db = Ledger(tmp_path)
    db.start("dispatch", w)
    _, before = db.enter("dispatch", "visit", actor=n)
    assert "18 grain expected" in play.inquiry(before, "deliveries")
    assert freight.assess(before, STORE, "grain", observer=n).pending == 18
    _, read = db.run("visit", Command(kind="action", text="walk to Square"))
    evidence = [e for e in read.events if e.kind == "freight receipt"]
    if replaced:
        assert not evidence
    else:
        [learned] = evidence
        assert learned.audience == [n] and {lot.source, entry.evidence} <= set(learned.causes)
        assert learned.channel == "account" and learned.at == read.at
    rev, after = db.run("visit", Command(kind="action", text="walk to Harbor"))
    for now in (read, after, Ledger(tmp_path).load("visit")[1]):
        assert ("18 grain expected" in play.inquiry(now, "deliveries")) == replaced
        assert (lot.source in now.people[n].expecting) == replaced
        assert freight.assess(now, STORE, "grain", observer=n).pending == (18 if replaced else 0)
        assert now.at < lot.due + DAY and not freight.expected(now, TOWN, "grain")
        now.check()
    assert db.replay("visit") == rev
