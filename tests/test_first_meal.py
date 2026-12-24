"""A guardian's alternatives before and after a ward's first missed appointment."""

from pathlib import Path

import pytest

from living_world.application.journal import Ledger
from living_world.domain import accounts
from living_world.domain.state import DAY, Command, H, Invalid, Task, World
from living_world.domain.ties import bond
from living_world.settings.coast import opening
from living_world.simulation import activities, clock, intake, play

CHILD, CARER, NEIGHBOR = "Effie", "Iona", "Ewan"


def household(helper: str = "absent") -> World:
    w = opening(42, False, layout="districts")
    c = w.people[CHILD]
    g = w.people[CARER]
    k = w.people[NEIGHBOR]
    for owner in [CHILD, CARER, c.home + " pantry"]:
        accounts.consume(w, owner, "food", accounts.available(w, owner, "food"))
        accounts.transfer(w, owner, "outside", "coins", accounts.cash(w, owner))
    g.labor = 1
    g.traits["pride"] = 0
    bond(g, NEIGHBOR).trust = 90
    bond(k, CHILD).trust = 90
    k.traits["empathy"] = 100
    k.away = helper == "absent"
    if helper == "resentful":
        bond(k, CHILD).resentment = 150
        k.traits["empathy"] = 0
    w.people["Kit"].away = True
    return w


@pytest.mark.parametrize("helper", ["willing", "resentful", "interrupted"])
def test_an_appeal_can_lead_to_a_meal_or_leave_one_last_sitting(helper: str) -> None:
    w = household(helper)
    assert not w.player and not w.care_plans and not w.people[CHILD].hunger
    clock.advance(w, 4 * H - 1)
    assert CHILD not in w.appeals
    clock.advance(w, 4 * H + 300)
    c = w.care_plans[CHILD]
    a = w.appeals[CHILD]
    assert c.need == 3 and c.choice == "ask for help" and a.peer == NEIGHBOR
    assert a.representative == CARER and NEIGHBOR in a.witnesses
    if helper == "resentful":
        assert a.refused == [NEIGHBOR] and not a.pledged
        assert any(e.actor == NEIGHBOR and e.kind == "refusal" for e in w.events)
    else:
        assert a.pledged == [NEIGHBOR] and not a.refused
        clock.advance(w, a.dispatch_at + 59)
        assert w.tasks[NEIGHBOR].verb == "answer" and w.tasks[CHILD].attending == "answer"
        assert not accounts.available(w, CHILD, "food") and not w.economy.eaten.get(CHILD)
        if helper == "interrupted":
            activities.stop(w, NEIGHBOR)
        clock.advance(w, a.dispatch_at + 60)
        assert accounts.available(w, CHILD, "food") == (3 if helper == "willing" else 0)
    clock.advance(w, 23 * H)
    if helper == "willing":
        assert w.economy.eaten[CHILD] == 3 and CARER not in w.journeys
        assert any(e.kind == "assistance" and e.actor == NEIGHBOR for e in w.events)
    else:
        assert any(e.kind == "unmet" and e.actor == CHILD for e in w.events)
        assert not any(e.kind == "assistance" and e.actor == NEIGHBOR for e in w.events)
        assert w.tasks[CHILD].attending == "move" and w.tasks[CARER].participants == [CHILD]
        assert w.tasks[CHILD].due == w.tasks[CARER].due == w.at + 8 * 60
        clock.advance(w, 23 * H + 44 * 60)
        assert w.tasks[CHILD].verb == "claim" and CHILD not in w.economy.eaten
        clock.advance(w, DAY - 1)
        assert w.tasks[CHILD].verb == "eat" and not w.economy.eaten.get(CHILD)
        assert not accounts.available(w, CHILD, "food")
    clock.advance(w, DAY)
    x = w.economy.exposures[CHILD]
    assert (x.eaten, x.missed, x.missed_drinks) == (3, 0, 1) and c.eaten == 3 and c.settled
    assert x.access
    assert (x.access.given, x.access.donated) == ((3, 0) if helper == "willing" else (0, 3))
    assert bool(x.access.inquiry) == (helper != "willing")
    assert c.delivered == (3 if helper == "willing" else 0)
    assert c.report and c.report.consumed == 3 and c.report.received == c.delivered
    w.check()


@pytest.mark.parametrize("closed", [True, False])
def test_meals_still_on_the_shelf_but_no_available_helper(tmp_path: Path, closed: bool) -> None:
    w = household()
    g, n = CARER, CHILD
    town = w.people[g].town
    if closed:
        w.ways[town]["Market"].closed_until = DAY
    db = Ledger(tmp_path)
    db.start("short", w)
    _, asked = db.run("short", Command(kind="advance", until=4 * H + 300))
    assert asked.care_plans[n].choice == "ask for help"
    assert set(asked.appeals[n].witnesses) == {g, n} and not asked.appeals[n].refused
    _, walk = db.run("short", Command(kind="advance", until=22 * H + 1))
    if closed:
        assert g not in walk.journeys and n not in walk.tasks
        assert any(
            e.actor == g and e.kind == "route unavailable" and "seek relief" in e.text
            for e in walk.events
        )
    else:
        assert walk.tasks[g].item == "Market" and walk.tasks[n].attending == "move"
        assert not walk.economy.eaten.get(n)
    rev, after = db.run("short", Command(kind="advance", until=DAY))
    assert Ledger(tmp_path).replay("short") == rev
    x = after.economy.exposures[n]
    assert after.economy.stock[town + " market"]["food"] >= 3
    assert (x.eaten, x.missed, x.hunger) == ((0, 3, 3) if closed else (3, 0, 0))
    assert x.access
    assert (x.access.market is None) == closed
    assert x.access.donated == (0 if closed else 3)
    assert after.care_plans[n].missed == x.missed
    after.check()


def test_a_player_can_walk_with_a_dependent_to_use_a_different_service(tmp_path: Path) -> None:
    db = Ledger(tmp_path)
    db.start("house", household())
    _, entered = db.enter("house", "drink", actor=CARER)
    assert intake.escort(entered, CARER, CHILD) == "accompany Effie to Market"
    _, arrival = db.run("drink", Command(kind="action", text="accompany Effie to Ford"))
    assert arrival.at == 26 * 60
    for n in (CARER, CHILD):
        assert arrival.people[n].site == "Ford" and arrival.people[n].on_foot == arrival.at
    assert not arrival.economy.drink_credit.get(CHILD)
    rev, served = db.run("drink", Command(kind="action", text="fetch water Effie"))
    assert served.at == arrival.at + H and served.economy.drink_credit[CHILD] == 1
    assert served.economy.delivered_by[CHILD] == CARER
    assert Ledger(tmp_path).replay("drink") == rev


@pytest.mark.parametrize("change", ["withdrawal", "guardian", "exhaustion", "none"])
def test_both_walkers_must_still_be_able_and_willing_on_resume(change: str) -> None:
    w = household()
    play.enter(w, CARER, "")
    order = Task(actor=CARER, verb="accompany", target=CHILD, item="Ford")
    clock.begin(w, order)
    clock.advance(w, 7 * 60)
    activities.stop(w, CARER, suspend=True)
    for n in (CARER, CHILD):
        assert n not in w.tasks and w.people[n].site == "Harbor" and w.people[n].on_foot == 7 * 60
    if change == "withdrawal":
        bond(w.people[CHILD], CARER).resentment = 150
    elif change == "guardian":
        w.people[CHILD].guardian = NEIGHBOR
    elif change == "exhaustion":
        w.people[CHILD].labor = 0
        w.people[CHILD].on_foot = H - 1
    if change != "none":
        with pytest.raises(Invalid, match="agreement|strength"):
            activities.resume(w, CARER)
        assert not w.tasks.get(CHILD) and CARER in w.suspended
        activities.stop(w, CARER, paused=True)
    else:
        activities.resume(w, CARER)
        clock.advance(w, 26 * 60)
        for n in (CARER, CHILD):
            assert w.people[n].site == "Ford" and w.people[n].on_foot == 26 * 60
    assert CARER not in w.journeys
    w.check()


def test_an_invitation_does_not_reveal_the_childs_answer_before_asking(tmp_path: Path) -> None:
    w = household()
    bond(w.people[CHILD], CARER).resentment = 150
    db = Ledger(tmp_path)
    db.start("house", w)
    _, entered = db.enter("house", "offer", actor=CARER)
    before = entered.model_dump_json(), entered.serial
    attempt = intake.escort(entered, CARER, CHILD)
    assert before == (entered.model_dump_json(), entered.serial)
    assert attempt == "accompany Effie to Market"
    rev, after = db.run("offer", Command(kind="action", text=attempt))
    assert not after.journeys and not after.tasks
    refusal = next(e for e in db.history("offer") if e.kind == "declined")
    assert refusal.actor == CHILD and set(refusal.audience) == {CHILD, CARER}
    assert after.people[CHILD].site == after.people[CARER].site == "Harbor"
    assert Ledger(tmp_path).replay("offer") == rev


def test_someone_elses_child_or_a_player_is_never_scheduled_as_a_companion() -> None:
    for actor in [NEIGHBOR, CHILD]:
        w = household("willing")
        play.enter(w, actor, "")
        leader = NEIGHBOR if actor == NEIGHBOR else CARER
        with pytest.raises(Invalid, match="guardian"):
            clock.begin(w, Task(actor=leader, verb="accompany", target=CHILD, item="Market"))
        assert not w.tasks and not w.journeys
