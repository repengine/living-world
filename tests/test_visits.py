"""A remembered shortage can change when a person leaves. It grants no priority."""

from pathlib import Path

import pytest

from living_world.application.journal import Ledger
from living_world.domain import Invalid, accounts
from living_world.domain.state import DAY, Command, H, World
from living_world.settings.coast import opening
from living_world.simulation import clock, directions, play, timing


def evening(*, market: bool = False, closed: bool = True, minutes: int = 25) -> World:
    w = opening(42, False)
    town = w.towns[0]
    service, site = ("market", "Fields") if market else ("water", "Ford")
    w.services[town][service] = site
    way = w.ways[town][site]
    way.minutes = minutes
    if market:
        n = "Anya"
        p = w.people[n]
        accounts.transfer(w, n, "outside", "food", p.inventory["food"])
        w.economy.homes[p.home].pooled = False
        stall = town + " market"
        accounts.transfer(w, stall, "outside", "food", accounts.available(w, stall, "food"))
    elif closed:
        way.closed_until = DAY
    w.at = 19 * H + 1
    return w


@pytest.mark.parametrize("minutes", [12, 25, 45])
def test_a_missed_collection_changes_the_departure_time_but_creates_no_claim(
    tmp_path: Path, minutes: int
) -> None:
    w = evening(minutes=minutes)
    n = "Bess"
    db = Ledger(tmp_path)
    db.start("thirst", w)

    def step(until: int) -> World:
        rev, state = db.run("thirst", Command(kind="advance", until=until))
        assert Ledger(tmp_path).replay("thirst") == rev
        state.check()
        return state

    dawn = step(DAY)
    q = next(q for q in dawn.revisit if q.person == n)
    arrival = DAY + timing.DRINKS[0] * H
    assert q.appointment and q.appointment.by == arrival and q.due == arrival - minutes * 60
    proof = next(e for e in db.history("thirst", limit=dawn.serial) if e.number == q.source)
    assert dawn.economy.dehydrated[n] in proof.causes and proof.audience == [n]
    assert dawn.people[n].directions[w.towns[0]].sources["water"] in proof.causes
    before = step(q.due - 1)
    assert n not in before.tasks and not before.economy.drink_credit.get(n)
    approach = step(arrival - 1)
    assert approach.tasks[n].verb == "move" and approach.tasks[n].due == arrival
    assert not approach.tasks[n].water and approach.people[n].site == "Square"
    during = step(arrival)
    assert during.people[n].site == "Ford" and during.tasks[n].verb == "fetch"
    assert not during.economy.drink_credit.get(n)
    final = step(arrival + H)
    assert final.economy.drink_credit[n] == 1
    events = db.history("thirst", limit=final.serial)
    reason = next(
        e for e in events if e.actor == n and e.kind == "journey considered" and q.source in e.causes
    )
    assert reason.at == q.due and reason.changes["walk"] == minutes * 60
    assert any(e.actor == n and e.kind == "collection" and e.at == arrival + H for e in events)


@pytest.mark.parametrize("change", ["closed", "recovered", "taken control", "longer", "weak"])
def test_departure_is_a_new_choice_after_a_change_of_circumstances(change: str) -> None:
    w = evening()
    clock.advance(w, DAY)
    n = "Bess"
    p = w.people[n]
    q = next(q for q in w.revisit if q.person == n)
    way = w.ways[p.town]["Ford"]
    if change == "closed":
        way.closed_until = 2 * DAY
    if change == "recovered":
        # A measured portion is supplied before the walk.
        from living_world.simulation import sources

        sources.collect(w, p.town, 1)
        w.economy.jar[n] = 1
    if change == "taken control":
        clock.advance(w, q.due - 1)
        play.enter(w, n, "")
    if change == "longer":
        way.minutes += 10
    if change == "weak":
        p.labor = 1
        p.on_foot = 50 * 60
    clock.advance(w, q.due + 1)
    assert w.at >= q.due
    assert n not in w.tasks and n not in w.journeys and not w.economy.drink_credit.get(n)
    assert any(e.kind == "appointment reviewed" and q.source in e.causes for e in w.events)
    assert not any(e.kind == "journey considered" and q.source in e.causes for e in w.events)
    w.check()


def test_previous_access_and_a_missing_address_do_not_produce_the_same_plan() -> None:
    w = evening(closed=False)
    clock.advance(w, DAY)
    assert not w.people["Bess"].thirst and not any(q.person == "Bess" for q in w.revisit)
    x = evening()
    town = x.towns[0]
    x.ways[town]["Ford"].listed = False
    clock.advance(x, DAY)
    assert x.people["Bess"].thirst and not any(q.person == "Bess" for q in x.revisit)
    with pytest.raises(directions.Unknown):
        directions.known(x, "Bess", "water")


def test_a_food_shortage_can_lead_to_a_purchase_after_returning_from_work() -> None:
    w = evening(market=True)
    n = "Anya"
    clock.advance(w, DAY)
    q = next(q for q in w.revisit if q.person == n and q.topic == "food")
    assert q.appointment and q.appointment.destination == "market" and w.people[n].hunger == 3
    # Only the seller knows that a delivery has arrived.
    accounts.transfer(w, "outside", w.towns[0] + " market", "food", 115)
    clock.advance(w, q.due)
    assert w.tasks[n].verb == "move" and w.people[n].site == "Inn"
    assert any(e.kind == "work" and e.actor == n for e in w.events)
    opening_time = q.appointment.by
    clock.advance(w, opening_time)
    t = w.tasks[n]
    assert t.verb == "provision" and t.quote and t.origin == "Fields"
    assert not w.people[n].inventory["food"] and t.due == opening_time + H
    clock.advance(w, t.due)
    assert w.people[n].inventory["food"] == t.quote.amount == 3
    w.check()


def test_invalid_time_in_a_saved_appointment_is_rejected() -> None:
    w = evening()
    clock.advance(w, DAY)
    q = next(q for q in w.revisit if q.person == "Bess")
    assert q.appointment
    q.appointment.by = q.due
    with pytest.raises(Invalid, match="reconsideration"):
        w.check()
