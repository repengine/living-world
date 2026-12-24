"""A merchant can act on an outdated message without obtaining authority from it."""

from pathlib import Path

import pytest

from living_world.application.journal import Ledger
from living_world.domain import Invalid, accounts
from living_world.domain.state import DAY, Command, Task, World
from living_world.settings.coast import opening
from living_world.simulation import clock, freight, play, shipping, tenders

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
        assert current and current.demand["parts"] == 0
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
