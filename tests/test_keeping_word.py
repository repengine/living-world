"""A person may honor a promise after going elsewhere to work."""

from pathlib import Path

import pytest
from operations import through
from test_outreach import wait_for

from living_world.application.journal import Ledger
from living_world.domain import Invalid, accounts
from living_world.domain.state import Command, World
from living_world.domain.ties import bond
from living_world.settings.coast import opening
from living_world.simulation import decisions, play


def meeting(n: str, k: str, site: str, item: str, *, hazards: int = 0, minutes: int = 30) -> World:
    w = opening(42, False, layout="districts")
    # The starting encounter and resources are fixed. No assignment or itinerary.
    w.people[n].site = w.people[k].site = site
    worker = w.people[k]
    bond(worker, n).trust = 0
    worker.traits.update(empathy=75, risk=0)
    if item != "coins":
        accounts.endow(w, k, 0, {item: 2})
    path = w.ways[worker.town][site]
    path.minutes = minutes
    path.risk = hazards
    play.enter(w, n, "")
    play.step(w, Command(kind="action", text=f"request 2 {item} {k}"), decisions.disabled)
    return w


@pytest.mark.parametrize(
    ("n", "k", "site", "item"), [("Iona", "Bess", "Fields", "cloth"), ("Hale", "Ewan", "Inn", "parts")]
)
def test_leaving_for_work_need_not_break_a_promise(
    tmp_path: Path, n: str, k: str, site: str, item: str
) -> None:
    w = meeting(n, k, site, item, minutes=12)
    a = w.appeals[n]
    assert a.pledged == [k]
    [booking] = [q for q in w.revisit if q.actor == k and q.topic == "promise"]
    assert booking.source == a.promises[k] and booking.due == a.dispatch_at
    db = Ledger(tmp_path)
    db.start("home", w)
    _, depart = through(db, "home", booking.due)
    work = next(
        e
        for e in db.history("home", limit=depart.serial)
        if e.actor == k and e.resolution and e.resolution.operation == "work"
    )
    assert work.at < booking.due and work.site == depart.people[k].site != site
    assert depart.tasks[k].verb == "move" and n not in depart.tasks
    walk = depart.journeys[k]
    assert (
        walk.stops[0].meeting
        and walk.stops[0].meeting.purpose == "promise"
        and walk.stops[0].meeting.source == booking.source
    )
    assert walk.due == a.due and depart.people[k].inventory[item] == 2
    while depart.tasks[k].verb == "move":
        _, depart = through(db, "home", depart.tasks[k].due)
    assert depart.at > booking.due and depart.people[k].site == site
    assert depart.tasks[k].verb == "answer" and depart.tasks[n].attending == "answer"
    assert depart.tasks[k].agreement == a.source and depart.tasks[k].holds == {k: {item: 2}}
    _, before = through(db, "home", depart.at + 59)
    assert before.appeals[n].amount == 2 and not before.people[n].inventory.get(item)
    rev, done = through(db, "home", depart.at + 60)
    assert n not in done.appeals and done.people[n].inventory[item] == 2
    assert not done.people[k].inventory[item] and done.people[n].bonds[k].trust > 0
    [hand] = [e for e in done.events if e.kind == "assistance" and e.actor == k]
    assert hand.resolution and hand.resolution.attended == {n: 60}
    assert Ledger(tmp_path).replay("home") == rev


def test_choice_to_stay_is_different_from_no_time_left() -> None:
    n, k = "Alys", "Jon"
    result = []
    for risk, minutes in ((0, 30), (4, 30), (0, 55)):
        w = meeting(n, k, "Inn", "coins", hazards=risk, minutes=minutes)
        a = w.appeals[n]
        assert a.pledged == [k]
        wait_for(w, a.dispatch_at)
        assert w.people[k].site == "Fields"
        [review] = [
            e
            for e in w.events
            if e.actor == k
            and a.promises[k] in e.causes
            and e.kind in {"journey considered", "route unavailable"}
        ]
        result.append(review)
        earlier = w.people[n].coins
        wait_for(w, a.due)
        if review.choice == "go":
            assert w.people[n].coins == earlier + 2 and w.people[n].bonds[k].trust > 0
            assert not w.counters.get("unkept word")
        else:
            assert w.people[n].coins == earlier and w.people[n].bonds[k].trust < 0
            assert w.counters["unkept word"] == 1
    went, stayed, blocked = result
    assert went.choice == "go" and stayed.choice == "stay"
    assert went.changes["walk"] == stayed.changes["walk"] == 58 * 60
    assert stayed.changes["burden"] > went.changes["burden"]
    assert blocked.kind == "route unavailable" and "time" in blocked.text and not blocked.choice


def test_a_second_volunteer_changes_the_handoff_only_after_contact(tmp_path: Path) -> None:
    n, k, friend = "Alys", "Jon", "Sela"
    w = meeting(n, k, "Inn", "coins")
    w.people[friend].traits.update(empathy=95)
    bond(w.people[friend], n).trust = 90
    a = w.appeals[n]
    db = Ledger(tmp_path)
    db.start("loan", w)
    _, evening = through(db, "loan", a.dispatch_at - 8 * 60)
    assert evening.people[k].site == "Fields"
    db.run("loan", Command(kind="action", text="request 2 coins Sela"))
    _, left = through(db, "loan", a.dispatch_at + 120)
    assert n not in left.appeals and left.people[n].coins == evening.people[n].coins + 2
    assert k in left.journeys and left.people[k].requests[n].amount == 2
    assert not any(e.kind == "resolved" for e in db.history("loan", viewer=k, limit=left.serial))
    rev, done = through(db, "loan", a.due)
    events = db.history("loan", limit=done.serial)
    assert [e.actor for e in events if e.kind == "assistance" and e.counterparty == n] == [friend]
    [news] = [e for e in events if e.actor == k and e.kind == "request closed"]
    assert news.at == a.dispatch_at + 58 * 60 and news.site == "Inn"
    assert done.people[k].requests[n].latest == news.number and friend not in news.text
    assert done.people[k].coins == left.people[k].coins and done.people[n].coins == left.people[n].coins
    assert db.replay("loan") == rev


def test_the_helper_cannot_track_the_requester_at_a_distance() -> None:
    w = meeting("Alys", "Jon", "Inn", "coins")
    a = w.appeals["Alys"]
    wait_for(w, a.dispatch_at - 30 * 60)
    play.step(w, Command(kind="action", text="move Square"), decisions.disabled)
    wait_for(w, a.dispatch_at)
    assert w.journeys["Jon"].stops[0].destination == "site:Inn"
    wait_for(w, a.due)
    assert any(e.actor == "Jon" and e.kind == "missed meeting" and e.site == "Inn" for e in w.events)
    assert not w.counters.get("assistance") and w.people["Alys"].site == "Square"
    w.check()


def test_a_corrupt_appointment_cannot_authorize_another_volunteer() -> None:
    w = meeting("Alys", "Jon", "Inn", "coins")
    booking = next(q for q in w.revisit if q.actor == "Jon" and q.topic == "promise")
    booking.actor = "Bess"
    with pytest.raises(Invalid, match="reply"):
        w.check()
