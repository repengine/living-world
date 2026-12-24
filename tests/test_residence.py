"""A relationship, title or reply alone does not complete a move."""

from pathlib import Path

import pytest
from operations import complete_activity

from living_world.application.journal import Ledger
from living_world.domain import Invalid
from living_world.domain.state import DAY, Command, H, Task, World
from living_world.domain.ties import bond
from living_world.settings.coast import opening
from living_world.simulation import accommodation, activities, clock, households, play
from living_world.simulation.decisions import disabled


def adoption(delegate: str = "Ruan") -> World:
    w = opening(layout="districts")
    n, k, guest = "Alys", "Iona", "Effie"
    # Both households meet at the harbor, away from the proposed new home.
    w.people[n].site = w.people["Ruan"].site = "Harbor"
    w.economy.homes["Salt steps"].delegate = delegate
    for actor, other in [(n, guest), (guest, n), ("Ruan", n)]:
        bond(w.people[actor], other).trust = 90
    complete_activity(w, n, "adopt", guest, k)
    complete_activity(w, k, "accept", "", n)
    assert w.people[guest].guardian == n and w.people[guest].home == w.people[k].home
    return w


def act(w: World, text: str) -> None:
    play.step(w, Command(kind="action", text=text), disabled)


def wait_until(w: World, due: int) -> None:
    while w.at < due:
        before = w.at
        play.step(w, Command(kind="wait", until=due), disabled)
        assert w.at > before


@pytest.mark.parametrize("own", [True, False])
def test_the_guardian_must_accompany_the_child_to_the_offered_place(tmp_path: Path, own: bool) -> None:
    n, k = "Alys", "Effie"
    w = adoption(n if own else "Ruan")
    db = Ledger(tmp_path)
    db.start("adopted", w)
    db.enter("adopted", "carer", actor=n)
    instruction = "send Effie home" if own else "send Effie to Ruan"
    if not own:
        _, invited = db.run("carer", Command(kind="action", text=instruction))
        assert instruction in play.suggestions(invited)
        assert invited.people[k].home == "Lark cottage" and invited.society.lodging[k].continuing
    _, going = db.run("carer", Command(kind="action", text=instruction))
    assert going.tasks[n].walking and going.tasks[k].walking and going.tasks[k].target == n
    assert going.people[k].home == "Lark cottage" and "cancel" in play.suggestions(going)
    assert going.tasks[n].due == going.at + 8 * 60
    _, early = db.run("carer", Command(kind="wait", until=going.at + 17 * 60 - 1))
    assert early.people[k].home == "Lark cottage" and early.people[k].site == "Market"
    assert early.tasks[n].participants == [k]
    rev, settled = db.run("carer", Command(kind="wait", until=early.at + 1))
    assert settled.people[k].home == "Salt steps" and settled.people[k].guardian == n
    assert settled.people[n].site == settled.people[k].site == "Square"
    assert not settled.society.lodging and Ledger(tmp_path).replay("carer") == rev
    settled.check()


def test_the_host_can_decline_a_room_without_taking_over_parental_rights() -> None:
    w = adoption()
    play.enter(w, "Ruan", "")
    complete_activity(w, "Alys", "send", "Effie", "Ruan")
    assert "decline lodging Effie" in play.suggestions(w)
    assert any("their guardian" in entry for entry in play.notebook(w)["My household"])
    before = w.at
    yes = w.model_copy(deep=True)
    act(w, "decline lodging Effie")
    act(yes, "host Effie")
    assert not w.society.lodging and yes.society.lodging["Effie"].consent
    for branch in (w, yes):
        assert branch.at == before and branch.people["Effie"].home == "Lark cottage"
        assert branch.people["Effie"].guardian == "Alys"
        branch.check()


@pytest.mark.parametrize("change", ["authority", "vacancy", "ward", "interrupt", "door"])
def test_approval_alone_cannot_secure_admission(change: str) -> None:
    w = adoption()
    n, k = "Alys", "Effie"
    play.enter(w, n, "")
    act(w, "send Effie to Ruan")
    clock.begin(w, play.parse(w, "send Effie to Ruan", "", disabled))
    assert w.tasks[k].target == n and not w.tasks[k].effort
    due = w.tasks[n].due
    wait_until(w, due - 1)
    house = w.economy.homes["Salt steps"]
    if change == "authority":
        house.delegate = house.owner
    if change == "ward":
        w.people[k].guardian = "Iona"
    if change == "vacancy":
        house.beds = len(households.members(w, "Salt steps"))
    if change == "interrupt":
        activities.stop(w, n, suspend=True)
        assert n not in w.tasks and k not in w.tasks
        w.society.lodging[k].consent = w.emit("Ruan", "replacement", "A different invitation.")
        with pytest.raises(Invalid):
            activities.resume(w, n)
    elif change == "door":
        wait_until(w, due + 17 * 60 - 1)
        house.delegate = house.owner
        wait_until(w, w.at + 1)
        assert w.people[n].site == w.people[k].site == "Market"
        assert any(
            e.resolution
            and e.resolution.operation == "move"
            and not e.resolution.completed
            and e.resolution.elapsed == 9 * 60
            and k in e.resolution.participants
            for e in w.events
        )
    else:
        wait_until(w, due)
        assert w.people[k].site == "Harbor" and w.people[n].site == "Harbor"
    assert w.people[k].home == "Lark cottage" and not w.journeys and k not in w.tasks
    w.check()


def test_the_last_bed_cannot_be_offered_twice_during_a_return() -> None:
    w = opening(layout="districts")
    play.enter(w, "Ruan", "")
    act(w, "migrate")
    h = w.economy.homes["Salt steps"]
    h.beds = len(households.members(w, "Salt steps")) + 1
    assert accommodation.vacant(w, "Salt steps", ["Bess"])
    clock.begin(w, Task(actor="Ruan", verb="return"))
    assert not accommodation.vacant(w, "Salt steps", ["Bess"])
    activities.stop(w, "Ruan", suspend=True)
    assert accommodation.vacant(w, "Salt steps", ["Bess"])
    h.delegate = h.owner
    with pytest.raises(Invalid):
        activities.resume(w, "Ruan")
    assert not w.society.lodging and not w.journeys
    w.check()


@pytest.mark.parametrize("change", ["lost", "new", "same"])
def test_return_by_title_cannot_turn_into_a_request_or_the_reverse(change: str) -> None:
    w = opening(layout="districts")
    n = "Alys" if change == "new" else "Ruan"
    play.enter(w, n, "")
    act(w, "migrate")
    assert "return" in play.suggestions(w)
    assert any("Earlier home · Salt steps" in note for note in play.notebook(w)["My household"])
    p = w.people[n]
    here = p.home
    clock.begin(w, Task(actor=n, verb="return"))
    move = w.tasks[n].move
    assert move and move.kind == ("request" if change == "new" else "return")
    due = w.tasks[n].due
    wait_until(w, due - 1)
    house = w.economy.homes["Salt steps"]
    if change != "same":
        house.delegate = "Alys"
    wait_until(w, due)
    assert p.home == here
    if change == "same":
        assert w.tasks[n].verb == "move"
        wait_until(w, w.tasks[n].due)
        assert p.home == "Salt steps" and p.site == "Square" and p.former_home == here
    else:
        assert not w.journeys and not w.society.lodging
        assert any(e.actor == n and e.kind == "blocked" for e in w.events)
        assert not any(e.actor == n and e.kind == "lodging request" for e in w.events)
    w.check()


def test_the_requester_cannot_read_a_reply_while_it_is_on_its_way() -> None:
    w = opening(layout="districts")
    n = "Alys"
    bond(w.people["Ruan"], n).trust = 70
    play.enter(w, n, "")
    act(w, "migrate")
    act(w, "return")
    p = w.people[n]
    assert p.former_host == "Ruan" and p.home != "Salt steps"
    notes = play.notebook(w)["My household"]
    assert "Waiting for word" in notes[-1]
    assert not w.society.lodging[n].consent
    wait_until(w, DAY)
    assert w.society.lodging[n].consent
    assert play.notebook(w)["My household"] == notes and "relocate Ruan" not in play.suggestions(w)
    wait_until(w, 2 * DAY)
    assert "Places for Alys" in play.notebook(w)["My household"][-1]
    assert "relocate Ruan" in play.suggestions(w)
    act(w, "relocate Ruan")
    assert w.tasks[n].walking and p.home != "Salt steps"
    wait_until(w, w.tasks[n].due)
    assert p.home == "Salt steps" and p.site == "Square"
    w.check()


@pytest.mark.parametrize("willing", [True, False])
def test_a_carer_can_seek_admission_or_defer_after_the_same_adoption(willing: bool) -> None:
    # The agreement above is a fixture. The later decision and trip run unentered.
    w = adoption("Alys")
    p = w.people["Alys"]
    if not willing:
        bond(p, "Effie").resentment = 100
        p.reputation["Effie"] = -75
    clock.advance(w, 3 * H)
    k = "Effie"
    assert w.people[k].guardian == "Alys"
    assert (w.people[k].home == "Salt steps") == willing
    assert any(e.kind == "lodging deferred" and e.actor == "Alys" for e in w.events) != willing
    assert any(e.kind == "settled" and e.actor == k for e in w.events) == willing
    w.check()
