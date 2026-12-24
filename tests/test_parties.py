"""One party on foot, separate travel documents, and an invitation checked at the door."""

from pathlib import Path

import pytest

from living_world.application.journal import Ledger
from living_world.domain import Invalid, accounts
from living_world.domain.presence import present
from living_world.domain.state import DAY, Command, H, Task, World
from living_world.settings.coast import opening
from living_world.simulation import activities, clock, kin, politics

FAMILY = {"Iona", "Kit", "Effie"}


def moving_household() -> World:
    w = opening(42, layout="districts")
    p = w.people["Iona"]
    # A reason to look for accommodation, a correspondent and sufficient food.
    p.thirst = 2
    p.contacts["May"] = 0
    p.addresses["May"] = "Alderwick"
    for k in FAMILY:
        accounts.transfer(w, "outside", k, "food", 10 - w.people[k].inventory["food"])
    w.at = DAY - 1
    return w


def test_an_invited_household_walks_to_the_pass_and_on_to_the_door(tmp_path: Path) -> None:
    w = moving_household()
    db = Ledger(tmp_path)
    db.start("family", w)

    def advance(at: int) -> World:
        _, state = db.run("family", Command(kind="advance", until=at))
        state.check()
        return state

    writing = advance(DAY + 12 * 60)
    sender = writing.tasks["Iona"]
    assert sender.verb == "shelter" and sender.holds == {"Iona": {"coins": 2}}
    assert sender.due == DAY + 72 * 60
    assert writing.people["Iona"].site == "Inn" and not sender.participants
    assert "Iona" not in writing.society.lodging
    posted = advance(sender.due)
    assert posted.people["Iona"].coins == w.people["Iona"].coins - 2
    assert set(posted.society.lodging["Iona"].companions) == FAMILY - {"Iona"}
    assert posted.tasks["Iona"].item == "Harbor"
    ready = advance(3 * DAY)
    n = "Iona"
    h = ready.society.lodging[n]
    assert h.host == "May" and h.site == "Fields" and h.consent and not h.moving
    assert ready.tasks[n].verb == "relocate" and {n, *ready.tasks[n].participants} == FAMILY
    before = {k: ready.people[k].labor for k in FAMILY}
    packing = ready.tasks[n].due
    walking = advance(packing + 60)
    trip = walking.journeys[n]
    assert trip.party and set(trip.party.members) == FAMILY and trip.onward
    assert not any(k in walking.travel or present(walking, k, "Greyhaven") for k in FAMILY)
    assert all(walking.tasks[k].walking for k in FAMILY)
    assert {walking.people[k].home for k in FAMILY} == {"Lark cottage"}
    assert not set(walking.economy.travelers).intersection(FAMILY)
    crossing = advance(packing + 41 * 60)
    assert FAMILY <= crossing.travel.keys()
    assert all(
        crossing.travel[k].started == packing + 41 * 60
        and crossing.travel[k].origin == "Fields"
        and crossing.travel[k].agreement == trip.source
        for k in FAMILY
    )
    for k in FAMILY:
        meal = crossing.travel[k].stopover
        assert meal and meal.holds == {k: {"food": 1}} and not crossing.economy.eaten.get(k)
    fed = advance(crossing.at + 900)
    assert all(fed.economy.eaten[k] == 1 for k in FAMILY)
    entry = crossing.travel[n].due
    gate = advance(entry)
    assert {gate.people[k].site for k in FAMILY} == {"Yard"}
    assert all(
        gate.people[k].town == "Alderwick"
        and gate.people[k].home == "Lark cottage"
        and gate.tasks[k].walking
        for k in FAMILY
    )
    at_door = advance(entry + 41 * 60 - 1)
    assert all(at_door.people[k].home == "Lark cottage" for k in FAMILY)
    rev, arrived = db.run("family", Command(kind="advance", until=entry + 41 * 60))
    assert Ledger(tmp_path).replay("family") == rev
    for k in FAMILY:
        p = arrived.people[k]
        assert p.site == "Fields" and p.home == "Orchard house"
        assert p.on_foot == 22 * 60 and p.labor == before[k] - 1 - int(k == n)
    assert n not in arrived.journeys and n not in arrived.society.lodging
    history = db.history("family", limit=arrived.serial)
    assert any(e.kind == "lodging request" and e.actor == n for e in history)
    assert any(e.kind == "lodging offer" and e.actor == "May" for e in history)
    legs = [e.resolution for e in history if e.resolution and e.resolution.journey == trip.source]
    assert [r.operation for r in legs] == ["move"] * 3 + ["travel"] * 3 + ["move"] * 3 + ["admit"]
    assert {r.participants[0] for r in legs if r.operation == "travel" and r.elapsed == 6 * H} == FAMILY
    assert all(
        set(r.participants) == FAMILY and set(r.attended.values()) == {r.elapsed}
        for r in legs
        if r.operation == "move"
    )
    results = [e for e in history if e.journey_result and e.journey_result.journey == trip.source]
    assert len(results) == 1 and results[0].at == arrived.at
    arrived.check()


def approach() -> World:
    """Include the earlier visit to the post and both complete day boundaries."""
    w = moving_household()
    w.at = 0
    kin.daily(w, submit=clock.begin)
    clock.advance(w, 2 * DAY + H + 60)
    assert any(e.kind == "lodging request" and e.actor == "Iona" and e.site == "Inn" for e in w.events)
    assert w.tasks["Kit"].walking and w.tasks["Iona"].item == "Market"
    w.check()
    return w


@pytest.mark.parametrize("lost", ["infirm", "refusal", "expired", "meal", "notice", "stopped"])
def test_a_lost_party_member_or_grant_stops_the_whole_approach(lost: str) -> None:
    w = approach()
    n = "Iona"
    end = w.tasks[n].due
    journey = w.journeys[n].source
    if lost == "infirm":
        w.people["Effie"].health = 15
    if lost == "refusal":
        w.people["Kit"].guardian = "Ewan"
    if lost == "expired":
        w.society.lodging[n].expires = w.day
    if lost == "meal":
        accounts.consume(w, "Kit", "food", w.people["Kit"].inventory["food"])
        end = 2 * DAY + H + 41 * 60
    if lost == "notice":
        for entry in ("Market", "Inn"):
            w.ways["Greyhaven"][entry].protected = True
    if lost == "stopped":
        activities.stop(w, "Effie")
    clock.advance(w, end)
    assert not FAMILY.intersection(w.travel) and not FAMILY.intersection(w.tasks)
    assert not FAMILY.intersection(w.economy.travelers)
    assert n not in w.society.lodging and n not in w.journeys
    assert all(w.people[k].home == "Lark cottage" and not w.people[k].seeking_home for k in FAMILY)
    assert len({w.people[k].site for k in FAMILY}) == 1
    assert len({w.people[k].on_foot for k in FAMILY}) == 1
    [result] = [
        e.journey_result
        for e in w.events
        if e.actor == n and e.journey_result and e.journey_result.journey == journey
    ]
    assert result.status == ("interrupted" if lost == "stopped" else "blocked")
    w.check()


def test_pause_releases_the_party_and_resume_rechecks_every_walker() -> None:
    w = approach()
    n = "Iona"
    activities.stop(w, n, suspend=True)
    assert all(w.people[k].on_foot == 60 and k not in w.tasks for k in FAMILY)
    clock.advance(w, w.at + 2 * 60)
    lost = w.model_copy(deep=True)
    clock.begin(lost, Task(actor="Effie", verb="move", item="Square"))
    with pytest.raises(Invalid):
        activities.resume(lost, n)
    activities.resume(w, n)
    clock.advance(w, w.tasks[n].due)
    for k in FAMILY:
        assert w.people[k].site == "Market" and w.people[k].on_foot == 8 * 60
    w.check()


@pytest.mark.parametrize("lost", ["room", "title", "roof", "address", "death"])
def test_crossing_is_not_admission_after_a_change_at_the_house(lost: str) -> None:
    w = approach()
    n = "Iona"
    clock.advance(w, 2 * DAY + H + 41 * 60)
    arrival = w.travel[n].due
    clock.advance(w, arrival)
    key = "Orchard house"
    home = w.economy.homes[key]
    if lost == "room":
        home.beds = sum(p.home == key for p in w.people.values()) + 2
    if lost == "title":
        home.delegate = home.owner = "Rosa"
    if lost == "roof":
        w.economy.assets[key + " roof"].condition = 0
    if lost == "address":
        home.site = "Inn"
    if lost == "death":
        kin.death(w, "May", "illness")
    clock.advance(w, arrival + 41 * 60)
    assert not w.society.lodging.get(n)
    assert all(w.people[k].home == "Lark cottage" and w.people[k].town == "Alderwick" for k in FAMILY)
    assert any(
        e.actor == n and e.journey_result and e.journey_result.status == "blocked" for e in w.events
    )
    w.check()


def test_a_muster_also_requires_a_real_approach_and_current_authority() -> None:
    w = opening()
    n = "Hugh"
    town = w.people[n].town
    w.services[town]["crossing"] = "Fields"
    politics.begin(w, n, "Greyhaven", True)
    a = w.civic.army
    assert a
    clock.advance(w, a.due)
    assert a.phase == "approach" and all(w.tasks[k].walking for k in a.party)
    assert not w.travel
    refused = w.model_copy(deep=True)
    refused.civic.leaders[town] = a.party[1]
    clock.advance(refused, a.due)
    assert not refused.civic.army and not refused.travel
    clock.advance(w, a.due)
    assert a.phase == "march" and all(w.travel[k].origin == "Fields" for k in a.party)
    clock.turn_back(w, a.party[-1])
    assert not w.travel
    w.check()


def test_an_unrelated_action_cannot_use_another_partys_authority() -> None:
    w = approach()
    if "Alys" in w.tasks:
        activities.stop(w, "Alys")
    assert "Alys" not in w.tasks and "Alys" not in w.travel
    with pytest.raises(Invalid, match="agreed"):
        clock.begin(
            w, Task(actor="Alys", verb="travel", item="Alderwick", agreement=w.journeys["Iona"].source)
        )
    with pytest.raises(Invalid, match="invitation"):
        clock.begin(w, Task(actor="Alys", verb="admit", item="Orchard house"))
    w.check()


def test_another_entrance_is_a_real_detour_for_all_members() -> None:
    w = approach()
    n = "Iona"
    w.ways["Greyhaven"]["Market"].protected = True
    bad = w.tasks[n].due
    clock.advance(w, bad)
    assert w.tasks[n].item == "Inn" and w.journeys[n].expected == ["Inn", "Yard", "Wood", "Fields"]
    assert all(w.people[k].site == "Harbor" and w.people[k].on_foot == 8 * 60 for k in FAMILY)
    assert not FAMILY.intersection(w.travel)
    while n in w.tasks:
        clock.advance(w, w.tasks[n].due)
    assert all(
        w.travel[k].started
        == bad + 60 * sum(w.ways["Greyhaven"][key].minutes for key in ("Inn", "Yard", "Wood", "Fields"))
        for k in FAMILY
    )
    w.check()
