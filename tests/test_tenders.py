"""A merchant can act on an outdated message without obtaining authority from it."""

from pathlib import Path

import pytest

from living_world.application.journal import Ledger
from living_world.domain import Invalid, accounts
from living_world.domain.state import DAY, Command, H, Task, World
from living_world.settings.coast import opening
from living_world.simulation import (
    arrivals,
    bargains,
    clock,
    freight,
    livelihoods,
    play,
    replies,
    shipping,
    tenders,
)

T, OTHER = "Greyhaven", "Alderwick"
S, B = T + " market", OTHER + " market"


def posted() -> World:
    w = opening()
    w.blocked["outside"] = 8
    accounts.endow(w, S, 0, {"parts": 45})
    for town in w.towns:
        tenders.publish(w, town)
    return w


def proposal(w: World) -> Task:
    task = Task(actor="Mira", town=T, verb="dispatch")
    shipping.propose(w, task)
    return task


def test_a_dated_request_is_the_same_after_an_unseen_change_of_authority() -> None:
    w = posted()
    assert not proposal(w).tenders
    w.at = DAY
    tenders.receive(w)
    [request] = proposal(w).tenders
    report = w.economy.markets[T].news[OTHER]
    assert request.item == "parts" and request.units == 11 and request.receipt == report.receipt
    assert request.acceptance == report.terms.source
    active = w.model_copy(deep=True)
    tenders.mandate(w, "Odo", False)
    assert proposal(w).tenders == [request] and not shipping.offers(w, proposal(w))
    assert shipping.offers(active, proposal(active)) == [request]
    assert w.economy.cash == active.economy.cash and w.economy.stock == active.economy.stock
    w.check()


@pytest.mark.parametrize("change", ["payment", "signer", "replacement", "valid"])
def test_a_transfer_needs_the_specific_terms_that_each_side_signed(change: str) -> None:
    w = posted()
    e = w.economy
    w.at = DAY
    tenders.receive(w)
    task = proposal(w)
    [q] = task.tenders
    clock.begin(w, task)
    assert task.holds[B]["coins"] == q.price and task.holds[S] == {"parts": q.units}
    clock.advance(w, task.due - 1)
    if change == "signer":
        freight.handover(w, OTHER, "Harri", w.serial)
    elif change == "replacement":
        tenders.publish(w, OTHER)
    elif change == "payment":
        task.loads[0].price += 1
    clock.advance(w, task.due)
    report = e.markets[T].news[OTHER]
    assert report.terms.demand["parts"] == 11
    assert all(x not in w.tasks for x in ("Mira", "Odo"))
    if change == "valid":
        [cargo] = e.freight
        event = next(ev for ev in w.events if ev.kind == "dispatch")
        assert {q.offer, q.acceptance, report.receipt} <= set(event.causes)
        assert cargo.units == 11 and cargo.paid == q.price and e.cash[B] == 1850 - q.price
        current = tenders.current(w, OTHER)
        assert current and current.remaining("parts") == 0
        assert current.demand["parts"] == 11 and "11 parts" in tenders.describe(current)
        assert freight.expected(w, OTHER, "parts") == 11
        assert not freight.market_supply(w, OTHER, "parts")
        assert livelihoods.regular(w, OTHER, "forge", livelihoods.forecast(w, OTHER))
        assert freight.routine_import(w, OTHER, "parts") == 11
    else:
        assert not e.freight and e.cash[B] == e.cash[S] == 1850
        assert accounts.available(w, S, "parts") == 48
        assert any(ev.kind == "blocked" and ev.actor == "Mira" for ev in w.events)
    w.check()


def test_a_delay_keeps_market_news_out_of_play_until_the_courier_arrives(tmp_path: Path) -> None:
    w = posted()
    w.blocked["road"] = 2
    db = Ledger(tmp_path)
    db.start("letters", w)
    _, a = db.run("letters", Command(kind="advance", until=2 * DAY - 1))
    assert not tenders.known(a, T) and not a.economy.freight
    rev, b = db.run("letters", Command(kind="advance", until=2 * DAY))
    [note] = tenders.known(b, T)
    assert note.sent == 0 and note.town == OTHER and note.author == "Odo"
    report = b.economy.markets[T].news[OTHER]
    event = next(e for e in b.events if e.number == report.receipt)
    assert (
        event.at == 2 * DAY and event.causes == [note.source] and event.site == b.services[T]["market"]
    )
    assert db.replay("letters") == rev
    db.enter("letters", "visitor", actor="Kit")
    _, guest = db.load("visitor")
    assert "Odo in Alderwick" in play.inquiry(guest, "trade")
    guest.people["Kit"].site = "Fields"
    assert "Odo in Alderwick" not in play.inquiry(guest, "trade")
    report.due = 1
    with pytest.raises(Invalid, match="circular"):
        b.check()


def test_a_message_that_expires_on_the_road_never_becomes_an_offer() -> None:
    w = posted()
    w.blocked["road"] = freight.TRADE_PERIOD
    w.at = DAY
    tenders.receive(w)
    assert not tenders.known(w, T)
    w.at = freight.TRADE_PERIOD * DAY
    tenders.receive(w)
    assert not w.economy.circulars and not tenders.known(w, T) and not tenders.current(w, T)
    w.check()


def proposed() -> World:
    w = posted()
    w.at = DAY
    tenders.receive(w)
    task = Task(
        actor="Mira", verb="quote", target=OTHER, quotation="counter", item="parts", units=8, limit=3
    )
    clock.begin(w, task)
    ev = w.events[-1]
    assert ev.kind == "counteroffer" and ev.resolution and ev.resolution.elapsed == 0
    assert ev.resolution.operation == "quote" and task.agreement in w.events[-2].causes
    assert not proposal(w).tenders and not w.economy.freight and not bargains.outstanding(w, OTHER)
    w.at = 2 * DAY
    tenders.receive(w)
    w.check()
    return w


@pytest.mark.parametrize("decision", ["decline", "accept", "alter", "replace", "revoke"])
def test_what_the_buyer_accepts_is_the_ceiling_even_if_the_seller_could_send_more(
    decision: str,
) -> None:
    w = proposed()
    e = w.economy
    [letter] = bargains.outstanding(w, OTHER)
    task = Task(
        actor="Odo",
        verb="quote",
        item="parts",
        target=T,
        units=5,
        quotation="decline" if decision == "decline" else "accept",
    )
    clock.begin(w, task)
    assert task.agreement == letter.receipt and not bargains.outstanding(w, OTHER)
    answer = w.events[-1]
    assert answer.kind == ("trade refusal" if decision == "decline" else "trade acceptance")
    assert not proposal(w).tenders and e.cash[S] == e.cash[B] == 1850
    with pytest.raises(Invalid, match="matching"):
        clock.begin(
            w, Task(actor="Odo", verb="quote", item="parts", target=T, units=5, quotation="accept")
        )
    w.at = 3 * DAY
    tenders.receive(w)
    delivery = proposal(w)
    if decision == "decline":
        assert not delivery.tenders and not e.freight
    else:
        [sale] = delivery.tenders
        assert sale.units == 5 and sale.price == 15 and sale.amendment == answer.number
        if decision == "replace":
            tenders.publish(w, OTHER)
        if decision == "alter":
            sale.rate += 1
        if decision in ("replace", "alter"):
            assert not shipping.offers(w, delivery)
        else:
            clock.begin(w, delivery)
            assert delivery.due == w.at + H and delivery.holds == {S: {"parts": 5}, B: {"coins": 15}}
            if decision == "revoke":
                tenders.mandate(w, "Odo", False)
            clock.advance(w, delivery.due)
        if decision == "accept":
            [load] = e.freight
            assert load.units == 5 and load.paid == 15 and e.cash[B] == 1835 and e.cash[S] == 1865
            assert not proposal(w).tenders
            assert answer.number in next(ev.causes for ev in w.events if ev.kind == "dispatch")
    if decision != "accept":
        assert not e.freight and e.cash[B] == e.cash[S] == 1850
    w.check()


@pytest.mark.parametrize("loss", ["authority", "office", "paper", "time"])
def test_a_delayed_answer_cannot_attach_to_another_offer_or_survive_a_move(loss: str) -> None:
    w = proposed()
    t = Task(actor="Odo", verb="quote", target=T, item="parts", units=3, quotation="accept")
    replies.identify(w, t, delayed=True)
    if loss == "authority":
        freight.handover(w, OTHER, "Harri", w.serial)
    elif loss == "office":
        w.people["Odo"].site = "Inn"
    elif loss == "paper":
        tenders.publish(w, OTHER)
    else:
        w.at = 4 * DAY
    with pytest.raises(Invalid):
        clock.begin(w, t)
    assert not any(e.kind == "trade acceptance" for e in w.events)
    w.check()


def test_merchant_can_quote_on_their_own_branch_without_committing_another_purse(
    tmp_path: Path,
) -> None:
    w = posted()
    w.at = DAY
    tenders.receive(w)
    db = Ledger(tmp_path)
    db.start("source", w)
    db.enter("source", "quote", actor="Mira")
    db.run("quote", Command(kind="action", text="reserve trade"))
    rev, after = db.run("quote", Command(kind="action", text="counter 4 parts to Alderwick at 3 each"))
    [proposal_event] = [x for x in after.events if x.kind == "counteroffer"]
    assert proposal_event.changes == {"price": 3, "units": 4}
    assert after.at == DAY and not after.economy.freight
    assert after.economy.cash == w.economy.cash
    assert not db.load("source")[1].economy.markets[T].correspondence
    assert db.replay("quote") == rev


def late_acknowledgment() -> World:
    """A reply is in the mail. No regular trading round is due on delivery day."""
    w = posted()
    w.at = 3 * H
    for town in w.towns:
        tenders.publish(w, town)
    w.at = DAY + 3 * H
    tenders.receive(w)
    clock.begin(
        w,
        Task(
            actor="Mira",
            verb="quote",
            target=OTHER,
            item="parts",
            units=5,
            limit=3,
            quotation="counter",
        ),
    )
    w.at = 2 * DAY + 3 * H
    tenders.receive(w)
    clock.begin(w, Task(actor="Odo", verb="quote", target=T, item="parts", units=5, quotation="accept"))
    w.at = 3 * DAY + 2 * H
    return w


def test_a_midday_approval_waits_for_the_sellers_attention_before_loading() -> None:
    w = late_acknowledgment()
    free = w.at + 2 * H
    clock.begin(w, Task(actor="Mira", verb="rest", units=2))
    clock.advance(w, free - H)
    m = w.economy.markets[T]
    arrived = next(x for x in m.correspondence if x.receipt)
    assert arrived.receipt and arrived.receipt not in m.considered
    assert not w.economy.freight and w.tasks["Mira"].verb == "rest"
    clock.advance(w, free)
    booking = w.tasks["Mira"]
    assert booking.verb == "dispatch" and booking.decision == m.considered[arrived.receipt]
    assert booking.holds[B] == {"coins": 15} and booking.due == free + H
    clock.advance(w, booking.due)
    [consignment] = w.economy.freight
    assert m.filled == {arrived.source: {consignment.source: 5}}
    with pytest.raises(Invalid, match="Invalid use"):
        m.filled[arrived.source][consignment.source] = 6
        w.check()
    m.filled[arrived.source][consignment.source] = 5
    deadline = 4 * DAY + 3 * H
    clock.advance(w, deadline - 1)
    assert not any(e.kind == "trade statement" for e in w.events)
    clock.advance(w, deadline + 1)
    [statement] = [e for e in w.events if e.kind == "trade statement"]
    assert statement.at == deadline and consignment.source in statement.causes
    assert not m.filled
    w.check()


def test_the_buyer_learns_nothing_about_a_sellers_private_interruption_from_the_register() -> None:
    w = late_acknowledgment()
    w.civic.toll[T] = 2
    clock.advance(w, 4 * DAY + 3 * H)
    assert not w.economy.markets[T].filled
    assert not any(e.kind == "dispatch" and e.movement and e.movement.item == "parts" for e in w.events)
    assert not any("statement" in note for note in bargains.register(w, OTHER))
    clock.advance(w, 5 * DAY + 3 * H)
    [account] = [s for s in play._market(w, "Odo") if "Closing statement" in s]
    assert "0 of 5 parts" in account and "0 coins" in account and "5 unfilled" in account
    assert "changed" not in account and "Mira" not in account
    assert not any("Closing statement" in s for s in play._market(w, "Harri"))
    w.check()


@pytest.mark.parametrize("held", [True, False])
def test_a_closing_statement_can_report_a_dispatch_but_never_a_second_delivery(held: bool) -> None:
    w = late_acknowledgment()
    clock.advance(w, 3 * DAY + 5 * H)
    [lot] = w.economy.freight
    assert lot.units == 5 and lot.item == "parts" and lot.buyer == B
    if held:
        w.blocked["parts"] = 7
    assert not freight.market_supply(w, OTHER, "parts")
    w.at = 4 * DAY + 3 * H
    tenders.receive(w)
    w.at = lot.due
    arrivals.receive(w)
    assert not freight.market_supply(w, OTHER, "parts")
    w.at = 5 * DAY + 3 * H
    tenders.receive(w)
    book = w.economy.markets[OTHER]
    statement = next(m for m in book.correspondence if m.revision and m.revision.reply == "statement")
    known = freight.assess(w, B, "parts", observer="Odo")
    assert known.pending == (5 if held else 0)
    if held:
        assert known.evidence == (statement.receipt,)
        assert "No arrival date reported." in known.describe(w.at, "parts")
        assert freight.routine_import(w, OTHER, "parts") == 6
        w.at = 10 * DAY
        tenders.receive(w)
        assert not book.correspondence and freight.market_supply(w, OTHER, "parts") == 5
        arrivals.receive(w)
    assert not freight.market_supply(w, OTHER, "parts")
    assert book.inbound[lot.source].status == "received"
    assert accounts.available(w, B, "parts") == 8
    w.check()
