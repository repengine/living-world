"""Overnight use of another household's limited space, across ordinary and delayed attempts."""

from pathlib import Path

import pytest

from living_world.application.journal import Ledger
from living_world.domain import Invalid, accounts
from living_world.domain.state import DAY, Command, H, Task, World
from living_world.domain.ties import Lodging
from living_world.settings.coast import opening
from living_world.simulation import (
    accommodation,
    activities,
    attendance,
    clock,
    decisions,
    directions,
    households,
    housing,
    occupation,
    play,
    shelter,
    stays,
)


def door() -> World:
    w = opening()
    for k in ("Ruan", "Fara", "Bess"):
        w.people[k].site = "Inn"
    h = w.economy.homes["Inn chambers"]
    h.beds = len(households.members(w, "Inn chambers")) + 1
    return w


def attempt(w: World, n: str = "Ruan", words: str = "lodge at inn") -> Task:
    t = stays.parse(w, n, words)
    assert t
    return t


def test_room_board_reports_price_but_no_remote_stock_and_the_guest_gains_no_share(
    tmp_path: Path,
) -> None:
    start = opening()
    start.people["Fara"].site = "Inn"
    start.weather["Greyhaven"] = "rain"
    db = Ledger(tmp_path)
    db.start("rain", start)
    db.enter("rain", "visitor", actor="Ruan")
    _, seen = db.run("visitor", Command(kind="inquiry", text="Where can I find rooms?"))
    assert "2 coins" in seen.events[-1].text and "Ask at the door" in seen.events[-1].text
    assert "free" not in seen.events[-1].text
    _, lodged = db.run("visitor", Command(kind="action", text="travel for lodge at inn"))
    p = lodged.people["Ruan"]
    s = lodged.society.stays[p.name]
    assert p.site == "Inn" and 0 < s.admitted == lodged.at == 15 * 60 + attendance.HANDOFF
    assert s.until == lodged.at + DAY and accommodation.bed(lodged, p.name) == s.home
    assert "Inn chambers" in play.scene(lodged) and "Check out" in play.inquiry(lodged, "rooms")
    assert p.home == start.people[p.name].home and not households.table(lodged, p.name)
    assert p.name not in households.members(lodged, s.home)
    assert households.pantry_food(lodged, p.name) is None
    assert p.coins == start.people[p.name].coins - 2
    assert lodged.people["Fara"].coins == start.people["Fara"].coins + 2
    rev, rested = db.run("visitor", Command(kind="action", text="rest 3"))
    r = rested.people[p.name].recovery
    assert r.outdoors == lodged.at and r.asleep == 3 * H and not r.without_bed and not r.disturbed
    assert db.replay("visitor") == rev
    rev, released = db.run("visitor", Command(kind="action", text="check out"))
    assert not released.society.stays and released.at == rested.at
    assert released.people[p.name].coins == p.coins
    assert not shelter.protected(released, p.name)
    assert db.replay("visitor") == rev


def test_last_bed_and_both_people_are_reserved_until_actual_payment() -> None:
    w = door()
    label = "Inn chambers"
    visitor = Lodging(host="Fara", town="Greyhaven", home=label, source=0, expires=2)
    assert housing.room(w, visitor, ["Bess"])
    t = attempt(w)
    before = w.people["Ruan"].coins
    clock.begin(w, t)
    assert t.due == attendance.HANDOFF and not w.society.stays
    assert w.tasks["Fara"].verb == "attend" and not housing.room(w, visitor, ["Bess"])
    assert accounts.available(w, "Ruan", "coins") == before - 2 and t.holds == {"Ruan": {"coins": 2}}
    assert w.people["Fara"].coins == 12
    with pytest.raises(Invalid, match="bed"):
        clock.begin(w, attempt(w, "Bess"))
    with pytest.raises(Invalid, match="Finish the current activity"):
        clock.begin(w, Task(actor="Fara", verb="rest"))
    clock.advance(w, t.due - 1)
    w.check()
    assert accommodation.free(w, label) == 0 and not w.society.stays
    occupation.stop(w, "Fara")
    assert housing.room(w, visitor, ["Bess"]) and accounts.available(w, "Ruan", "coins") == before
    other = attempt(w, "Bess")
    clock.begin(w, other)
    clock.advance(w, other.due)
    assert w.people["Ruan"].coins == before and not accommodation.free(w, label)
    assert accommodation.bed(w, "Bess") == label
    w.check()


@pytest.mark.parametrize("change", ["owner", "price", "address", "capacity", "roof", "host"])
def test_access_is_rechecked_after_interruption(change: str) -> None:
    w = door()
    h = w.economy.homes["Inn chambers"]
    t = attempt(w)
    before = w.people["Ruan"].coins
    clock.begin(w, t)
    clock.advance(w, 25)
    occupation.stop(w, "Ruan", suspend=True)
    assert accommodation.free(w, t.item) == 1 and accounts.available(w, t.actor, "coins") == before
    if change == "owner":
        h.owner = "Bess"
    elif change == "price":
        clock.begin(w, attempt(w, "Fara", "list rooms for 3"))
    elif change == "address":
        h.site = "Square"
    elif change == "capacity":
        h.beds -= 1
    elif change == "roof":
        w.economy.assets["Inn chambers roof"].condition = 0
    else:
        w.people["Fara"].site = "Square"
    with pytest.raises(Invalid):
        activities.resume(w, t.actor)
    assert not w.society.stays and accounts.available(w, t.actor, "coins") == before
    assert "Fara" not in w.tasks


def test_no_payment_if_a_roof_fails_during_the_handoff() -> None:
    w = door()
    t = attempt(w)
    before = w.people["Fara"].coins
    clock.begin(w, t)
    clock.advance(w, t.due - 1)
    w.economy.assets["Inn chambers roof"].condition = 0
    clock.advance(w, t.due)
    assert not w.society.stays and before == w.people["Fara"].coins
    assert w.events[-1].kind == "blocked" and "bed" in w.events[-1].text
    w.check()


def test_a_new_property_offer_affects_only_future_guests_and_cannot_be_silently_renewed() -> None:
    w = opening()
    p = w.people["Mira"]
    price = p.coins
    w.player = p.name
    clock.begin(w, play.parse(w, "list rooms for 3 at Counting house", "", decisions.disabled))
    assert w.at == 0 and "3 coins" in play.inquiry(w, "overnight")
    t = attempt(w, "Bess", "lodge at counting house")
    clock.begin(w, t)
    clock.advance(w, t.due)
    assert p.coins == price + 3
    clock.begin(w, attempt(w, p.name, "withdraw rooms"))
    assert accommodation.bed(w, t.actor) == p.home and not w.economy.homes[p.home].offer
    with pytest.raises(Invalid, match="notice"):
        attempt(w, "Ruan", "lodge at counting house")
    assert not directions.preview(w, "Ruan").rooms.get(p.home)
    w.check()


def test_an_unspecified_player_host_cannot_be_occupied_by_the_previous_policy() -> None:
    w = door()
    play.enter(w, "Fara", "")
    with pytest.raises(Invalid, match="confirm"):
        clock.begin(w, attempt(w))
    assert not w.tasks and not w.society.stays
    clock.begin(w, attempt(w, "Fara", "list rooms for 2"))
    clock.begin(w, attempt(w))
    assert w.tasks["Fara"].verb == "attend"


def test_a_standing_order_does_not_accept_a_replacement_offer_at_the_same_price() -> None:
    w = door()
    w.player = "Ruan"
    t = attempt(w)
    clock.schedule(w, t, 120, "lodge at inn")
    assert accommodation.free(w, t.item) == 1 and not w.tasks
    clock.begin(w, attempt(w, "Fara", "list rooms for 2"))
    clock.advance(w, 180)
    assert not w.society.stays and not w.tasks
    assert any(e.kind == "missed order" and t.cause in e.causes for e in w.events)
    w.check()


def test_expiry_applies_halfway_through_sleep_without_charging_for_another_night() -> None:
    w = door()
    w.at = 2 * H
    w.player = "Ruan"
    t = attempt(w)
    clock.begin(w, t)
    clock.advance(w, t.due)
    s = w.society.stays["Ruan"]
    paid = w.people["Ruan"].coins
    w.at = s.until - H
    w.weather["Greyhaven"] = "rain"
    clock.begin(w, Task(actor="Ruan", verb="rest", units=2))
    clock.advance(w, s.until)
    assert "Ruan" not in w.society.stays
    assert not shelter.protected(w, "Ruan")
    w.weather["Greyhaven"] = "rain"
    clock.advance(w, s.until + H)
    r = w.people["Ruan"].recovery
    assert r.without_bed == r.disturbed == H
    assert w.people["Ruan"].coins == paid
    assert len([e for e in w.events if e.kind == "room released" and s.source in e.causes]) == 1
    w.check()
