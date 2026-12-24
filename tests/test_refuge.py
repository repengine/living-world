"""Overnight decisions use only experienced conditions and personally discovered notices."""

from pathlib import Path

import pytest

from living_world.application.journal import Ledger
from living_world.domain import accounts
from living_world.domain.resources import RoomOffer
from living_world.domain.state import DAY, Command, H, World
from living_world.settings.coast import opening
from living_world.simulation import accommodation, clock

FIRST = "Inn chambers"
OTHER = "Counting house"
TOWN = "Greyhaven"


def rainy(*, leak: bool = True) -> World:
    w = opening()
    w.at = H - 1
    w.weather[TOWN] = "rain"
    e = w.economy
    p = w.people["Bess"]
    p.recovery.debt = 4 * H
    e.assets[p.home + " roof"].condition = 0
    w.people["Fara"].site = "Inn"
    e.homes[OTHER].site = w.people["Mira"].site = "Yard"
    e.homes[OTHER].offer = RoomOffer(host="Mira", fee=3, source=0)
    w.ways[TOWN]["Yard"].minutes = 25
    if leak:
        e.assets[FIRST + " roof"].condition = 0
    w.check()
    return w


@pytest.mark.parametrize(
    "failure", ["leak", "absent", "full", "late closure", "withdrawn", "failed handoff"]
)
def test_the_first_choice_cannot_read_distant_capacity_and_failure_prompts_another(
    failure: str,
) -> None:
    n = "Bess"
    a = rainy(leak=False)
    b = rainy(leak=failure == "leak")
    if failure == "absent":
        b.people["Fara"].site = "Mill"
    if failure == "full":
        b.economy.homes[FIRST].beds = len(accommodation.reserved(b, FIRST))
    started = b.at
    for w in a, b:
        clock.advance(w, H)
        assert w.tasks[n].item == "Inn" and not w.society.stays
        assert w.people[n].directions[TOWN].rooms[FIRST].places is None

    def choices(w: World) -> list[tuple[str, dict[str, int]]]:
        return [(e.text, e.changes) for e in w.events if e.actor == n and e.kind == "shelter review"]

    assert choices(a) == choices(b) and choices(a)[0][1]["other places"] == 2
    if failure == "late closure":
        b.ways[TOWN]["Inn"].closed_until = DAY
    if failure == "withdrawn":
        b.economy.homes[FIRST].offer = None
    if failure == "failed handoff":
        first = b.tasks[n]
        clock.advance(b, first.due + 30)
        assert b.tasks[n].verb == "lodge" and b.tasks["Fara"].verb == "attend"
        b.economy.assets[FIRST + " roof"].condition = 0
    for w in a, b:
        clock.advance(w, 2 * H)
        w.check()
    assert a.society.stays[n].home == FIRST and a.people[n].coins == 16
    assert b.society.stays[n].home == OTHER and b.people[n].coins == 15
    assert b.people["Mira"].coins == a.people["Mira"].coins + 3
    assert b.people["Fara"].coins == a.people["Fara"].coins - 2
    for w in (a, b):
        clock.advance(w, 4 * H + 50 * 60)
        w.check()
    assert b.people[n].recovery.asleep == a.people[n].recovery.asleep == 3 * H
    assert b.people[n].recovery.outdoors > a.people[n].recovery.outdoors
    if failure == "leak":
        assert b.people[n].recovery.outdoors == b.society.stays[n].admitted - started == 41 * 60 + 1
        assert any(x.kind == "no lodging" and x.actor == n and "roof" in x.text for x in b.events)
    assert len([x for x in b.events if x.kind == "room let" and x.actor == n]) == 1


def test_the_repaired_roof_changes_the_next_guests_opportunity_and_the_owners_receipts(
    tmp_path: Path,
) -> None:
    db = Ledger(tmp_path)
    for branch in ("available", "empty"):
        start = rainy()
        e = start.economy
        e.homes["Salt steps"].beds = 1
        assert not accommodation.bed(start, "Alys")
        if branch == "empty":
            shop = TOWN + " market"
            for item in ("wood", "boards"):
                accounts.consume(start, shop, item, accounts.available(start, shop, item))
        db.start(branch, start)
        _, first = db.run(branch, Command(kind="advance", until=2 * H))
        assert first.society.stays["Bess"].home == OTHER and not accommodation.free(first, FIRST)
        _, prior = db.run(branch, Command(kind="advance", until=3 * H + 15 * 60))
        assert prior.people["Fara"].site == "Square" and not accommodation.free(prior, FIRST)
        rev, after = db.run(branch, Command(kind="advance", until=DAY + 4 * H))
        history = db.history(branch, limit=after.serial)
        roof = after.economy.assets[FIRST + " roof"]
        host = "Fara"
        wages = sum(x.changes["coins"] for x in history if x.actor == host and x.kind == "wage")
        takings = [x for x in history if x.kind == "room let" and x.counterparty == host]
        buys = [x for x in history if x.actor == host and x.kind == "purchase"]
        assert wages == 5
        if branch == "available":
            assert len(buys) == 1 and buys[0].changes["wood"] == 2
            assert roof.maker == host and accommodation.free(after, FIRST)
            [job] = [x for x in history if x.number == roof.source]
            assert job.kind == "roof repair" and job.at == 6 * H + 30 * 60 and job.changes["wood"] == -2
            assert {x.actor for x in takings} == {"Alys", "Mira"}
            [let] = [x for x in takings if x.actor == "Alys"]
            assert any(
                x.actor == "Alys"
                and x.kind == "directions"
                and job.number in x.causes
                and x.number in let.causes
                for x in history
            )
            assert not after.people["Alys"].recovery.disturbed
            assert after.people["Alys"].recovery.asleep >= 2 * H
        else:
            assert not buys and not roof.condition and not accommodation.free(after, FIRST)
            assert any(x.actor == host and x.kind == "materials unavailable" for x in history)
            assert any(
                x.actor == "Alys" and x.kind == "no lodging" and FIRST in x.text for x in history
            )
            assert not takings and after.people["Alys"].recovery.disturbed >= 2 * H
        income = -sum(x.changes["coins"] for x in takings)
        assert income == (4 if branch == "available" else 0)
        assert after.people[host].coins == start.people[host].coins + wages + income + sum(
            x.changes["coins"] for x in buys
        )
        assert db.replay(branch) == rev


@pytest.mark.parametrize(
    ("minutes", "other_places", "response"), [(10, 1, "go"), (55, 1, "stay"), (180, 0, "")]
)
def test_a_crowded_dry_home_in_another_settlement_changes_the_value_of_a_walk(
    minutes: int, other_places: int, response: str
) -> None:
    w = opening()
    w.at = H - 1
    p = w.people["Harri"]
    before = p.coins
    p.recovery.debt = 4 * H
    w.weather[p.town] = "rain"
    w.economy.homes[p.home].beds = 2
    assert not accommodation.bed(w, p.name) and accommodation.dry(w, p.home)
    w.economy.homes["Old posting house"].site = w.people["Bo"].site = "Yard"
    w.ways[p.town]["Yard"].minutes = minutes
    clock.advance(w, 4 * H + 20 * 60)
    reviews = [x for x in w.events if x.actor == p.name and x.kind == "shelter review"]
    assert reviews[0].changes["other places"] == other_places
    if response == "go":
        assert (
            p.site == "Yard"
            and p.coins == before - 1
            and p.recovery.asleep == 3 * H
            and not p.recovery.disturbed
        )
        assert w.society.stays[p.name].offer.host == "Bo"
    else:
        assert len(reviews) == 1 and reviews[0].choice == response
        assert p.site == "Square" and before == p.coins
        assert p.recovery.asleep == p.recovery.disturbed == p.recovery.without_bed
        assert not p.recovery.outdoors
    w.check()


def test_travel_time_decides_whether_the_host_can_still_receive_a_guest() -> None:
    def arrive(minutes: int) -> World:
        w = rainy(leak=False)
        w.economy.homes[OTHER].offer = None
        w.at = 16 * H - 1
        host, guest = w.people["Fara"], w.people["Bess"]
        for p in (host, guest):
            p.recovery.observed = w.at
        guest.recovery.debt = 2 * H
        host.labor = 1
        host.recovery.asleep = H
        w.ways[TOWN]["Inn"].minutes = minutes
        w.check()
        clock.advance(w, 19 * H + 10 * 60)
        w.check()
        assert any(e.actor == "Fara" and e.at == 17 * H and "sets out" in e.text for e in w.events)
        assert any(
            e.actor == "Bess" and e.kind == "arrived" and e.at == 16 * H + minutes * 60
            for e in w.events
        )
        return w

    early, late = arrive(58), arrive(61)
    assert any(e.actor == "Bess" and e.kind == "room let" and e.at < 17 * H for e in early.events)
    assert not any(e.actor == "Bess" and e.kind == "room let" for e in late.events)
    assert any(e.actor == "Bess" and e.kind == "journey impeded" for e in late.events)
    a, b = early.people["Bess"], late.people["Bess"]
    assert a.coins + 2 == b.coins
    assert a.recovery.disturbed == 0 and b.recovery.disturbed >= 2 * H
