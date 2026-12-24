"""Physical shelter, recollection and taking a fresh look are different capabilities."""

import pytest

from living_world.domain import accounts
from living_world.domain.presence import at_home, witness
from living_world.domain.state import H, Task
from living_world.settings.coast import opening
from living_world.simulation import (
    activities,
    clock,
    custody,
    decisions,
    directions,
    households,
    play,
    prices,
)


def test_a_sleeper_keeps_seen_prices_and_a_bed_without_surveying_any_changes() -> None:
    w = opening()
    n = "Ewan"
    play.enter(w, n, "")
    p = w.people[n]
    town = p.town
    notice = directions.learn(w, n).model_copy(deep=True)
    assert notice.board and notice.board.prices["food"] != 73
    clock.begin(w, Task(actor=n, verb="rest", units=2))
    other = w.model_copy(deep=True)
    other.people["Mira"].site = "Inn"
    for store in [p.home + " pantry", town + " market"]:
        accounts.transfer(other, store, "outside", "food", accounts.available(other, store, "food"))
    other.economy.markets[town].prices["food"] = 73
    other.economy.land[town].resources["water"].stock = 0
    other.economy.assets[p.home + " roof"].condition = 0
    assert play.notebook(w) == play.notebook(other)
    for q in ("who is here", "water", "prices", "pantry", "roof", "rooms"):
        assert play.inquiry(w, q) == play.inquiry(other, q)
    assert not play.nearby(other) and not clock.outlook(other)
    assert at_home(other, n) == p.home and not witness(other, n)
    assert prices.known(other, n) == notice.board and not prices.visible(other, n)
    assert directions.preview(other, n) == notice
    with pytest.raises(directions.Inaccessible):
        directions.learn(other, n)
    activities.stop(other, n, suspend=True)
    assert at_home(other, n) == p.home and witness(other, n)
    assert "73" in play.inquiry(other, "prices") and "holds 0" in play.inquiry(other, "water")
    assert households.pantry_food(other, n) == 0 and "0/" in play.inquiry(other, "roof")
    assert "Mira" not in play.nearby(other) and play.nearby(other)
    assert other.people[n].directions[town] == notice
    assert directions.learn(other, n).board != notice.board


@pytest.mark.parametrize("separation", ["asleep", "other site", "none"])
def test_speech_and_documentary_replies_require_a_real_listener(separation: str) -> None:
    w = opening(layout="districts")
    a, b = "Vera", "Jon"
    w.people[b].site = w.people[a].site = "Market"
    play.enter(w, a, "")
    if separation == "asleep":
        clock.begin(w, Task(actor=b, verb="rest", units=1))
    if separation == "other site":
        w.people[b].site = "Square"
    ask = "What work do you do? What are the prices and who is the delegate?"
    hear = separation == "none"
    assert (b in play.nearby(w)) == (separation != "other site")
    assert (b in play.listeners(w)) == hear
    assert bool(decisions.conversation(w, b, a, ask)) == hear
    assert bool(decisions.recollections(w, b, a, ask)) == hear
    assert bool(decisions.speech(w, b, a, ask, decisions.disabled)) == hear


def test_the_owner_asleep_at_harvest_must_collect_the_rent_after_waking() -> None:
    w = opening()
    n, k = "Ruan", "Vera"
    p = w.people[n]
    assert custody.rent_account(w, p.town, k, n) == n
    clock.begin(w, Task(actor=n, verb="rest", units=2))
    store = custody.rent_account(w, p.town, k, n)
    accounts.transfer(w, k, store, "coins", 2)
    assert store != n and not custody.ready(w, n)
    assert not any(n in e.audience for e in w.events if e.kind == "rent held")
    clock.advance(w, 2 * H)
    assert custody.ready(w, n) == store and accounts.available(w, store, "coins") == 2
    w.check()


def test_going_short_does_not_let_a_sleeper_plan_a_trip_until_she_can_read_the_signs() -> None:
    w = opening(layout="districts")
    n = "Alys"
    p = w.people[n]
    w.at = 18 * H + 30
    accounts.transfer(w, n, "outside", "food", accounts.available(w, n, "food"))
    clock.begin(w, Task(actor=n, verb="rest", units=8))
    wake = w.tasks[n].due
    clock.advance(w, wake - 1)
    shortage = w.economy.dehydrated[n]
    assert not p.directions
    [later] = [q for q in w.revisit if q.person == n]
    assert later.topic == "departures" and later.appointment is None and later.due == wake
    assert not any(e.kind == "deferred" and n in e.audience for e in w.events)
    clock.advance(w, wake)
    [review] = [q for q in w.revisit if q.person == n and q.topic == "drink"]
    assert review.appointment and wake < review.due < review.appointment.by
    [planned] = [e for e in w.events if e.number == review.source]
    assert planned.at == wake and {shortage, p.directions[p.town].seen, later.source} <= set(
        planned.causes
    )
    clock.advance(w, review.appointment.by + H)
    assert any(review.source in e.causes and e.kind == "journey considered" for e in w.events)
    assert p.site == w.services[p.town]["water"] and w.economy.drink_credit[n]
    w.check()
