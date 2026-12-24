"""Physical collection is downstream of a decision with valid, bounded authority."""

from pathlib import Path

import pytest
from operations import complete_activity

from living_world.application.journal import Ledger
from living_world.domain import Invalid, accounts
from living_world.domain.state import DAY, Command, H, Task, World
from living_world.settings.coast import opening
from living_world.simulation import (
    activities,
    attendance,
    clock,
    households,
    intake,
    mandates,
    offices,
    play,
    relief,
    timing,
)
from living_world.simulation.decisions import disabled


def empty(w: World, n: str) -> None:
    town = w.people[n].town
    w.economy.donate[w.economy.markets[town].delegate] = False
    for owner in (n, households.account(w, n)):
        if owner:
            for item in ("coins", "food"):
                if amount := accounts.available(w, owner, item):
                    accounts.transfer(w, owner, "outside", item, amount)


def order(w: World, n: str, quantity: int = 3) -> Task:
    t = Task(actor=n, verb="claim", item="food", units=quantity)
    clock.begin(w, t)
    return t


@pytest.mark.parametrize("client,agent", [("Kit", "Vera"), ("Jo", "Giles")])
@pytest.mark.parametrize("authority", ["none", "authorized", "refusal"])
def test_a_deputy_must_reach_the_stall_and_decide_to_release_the_funds(
    client: str, agent: str, authority: str
) -> None:
    w = opening(42, layout="districts")
    town = w.people[client].town
    chair = w.civic.leaders[town]
    market = w.services[town]["market"]
    council = w.services[town]["council"]
    w.at = 22 * H + 60
    w.people[agent].site = council
    w.people[client].site = market
    empty(w, client)
    w.people[client].labor = 0
    assert w.people[chair].site == council != market
    if authority != "none":
        complete_activity(w, chair, "reserve", "relief", agent, 2)
    if authority == "refusal":
        w.people[agent].traits.update(empathy=0, loyalty=0, independence=100)
    assert w.at == 22 * H + 60
    with pytest.raises(Invalid, match="released"):
        order(w, client)
    clock.begin(w, Task(actor=agent, verb="move", item=market))
    clock.advance(w, 23 * H)
    assert w.people[agent].site == market and w.people[chair].site == council
    offered = authority == "authorized"
    b = mandates.meal_budget(w, town)
    decisions = [e for e in w.events if e.kind == "relief decision" and e.actor == agent]
    assert bool(decisions) == bool(b)
    if b:
        assert not b.committed and b.signed in decisions[0].causes
        assert decisions[0].choice == ("release meals" if offered else "keep funds")
    if offered:
        t = w.tasks[client]
        assert t.verb == "claim" and t.release and t.release.official == agent
        assert t.holds == {town + " market": {"food": 2}, town: {"coins": 2}}
        assert not accounts.available(w, client, "food")
        w.check()
        clock.advance(w, t.due)
        assert b and b.committed == 2
        assert accounts.available(w, client, "food") == 2 and not w.economy.eaten.get(client)
    clock.advance(w, DAY)
    x = w.economy.exposures[client]
    assert x.access and x.eaten == x.access.public == 2 * offered and x.missed == 3 - 2 * offered
    if offered:
        assert any(e.kind == "public meals" and e.number in x.access.requests for e in w.events)
    else:
        assert ("relief declined" if b else "relief unavailable") in x.limits
    assert not mandates.meal_budget(w, town)
    w.check()


def delegated() -> World:
    w = opening(42)
    for n in ["Alys", "Luz"]:
        empty(w, n)
    complete_activity(w, "Ada", "reserve", "relief", "Vera", 3)
    clock.begin(w, Task(actor="Ada", verb="rest"))
    return w


def test_interrupted_collection_cannot_overdraw_a_shared_mandate() -> None:
    w = delegated()
    town = w.towns[0]
    before = accounts.totals(w)
    t = order(w, "Alys")
    clock.advance(w, 20)
    with pytest.raises(Invalid, match="released"):
        order(w, "Luz")
    activities.stop(w, "Alys", suspend=True)
    w.check()
    assert accounts.totals(w) == before
    other = order(w, "Luz")
    with pytest.raises(Invalid, match="allocation"):
        activities.resume(w, "Alys")
    clock.advance(w, other.due)
    assert not w.people["Alys"].inventory["food"] and w.people["Luz"].inventory["food"] == 3
    assert t.release and t.release.signed and w.economy.relief_authority[town].committed == 3
    with pytest.raises(Invalid, match="budget"):
        activities.resume(w, "Alys")
    assert accounts.totals(w) == before
    broken = w.model_copy(deep=True)
    broken.suspended["Alys"].holds[town]["coins"] = 1
    with pytest.raises(Invalid):
        broken.check()
    w.check()


@pytest.mark.parametrize("cause", ["withdrawn", "successor", "moved stall", "unchanged"])
def test_the_charge_is_conditional_until_collection(cause: str) -> None:
    w = delegated()
    town = w.towns[0]
    before = w.treasury[town]
    stock = w.economy.stock[town + " market"]["food"]
    t = order(w, "Luz")
    assert w.treasury[town] == before - 3 and not w.economy.relief_authority[town].committed
    if cause == "withdrawn":
        activities.stop(w, "Ada")
        complete_activity(w, "Ada", "reserve", "freeze relief")
    elif cause == "successor":
        offices.handover(
            w, town, "chair", "Jon", w.emit("Jon", "elected", "A different chair takes office.")
        )
    elif cause == "moved stall":
        w.services[town]["market"] = "Inn"
    clock.advance(w, t.due)
    delivered = 3 if cause == "unchanged" else 0
    assert w.treasury[town] == before - delivered
    assert w.economy.stock[town + " market"]["food"] == stock - delivered
    assert w.people["Luz"].inventory["food"] == delivered
    assert w.economy.relief.get(town, 0) == delivered
    assert not w.economy.eaten.get("Luz")
    w.check()


@pytest.mark.parametrize("posted", [False, True])
def test_a_sleeping_delegate_can_only_supply_against_a_prior_offer(posted: bool) -> None:
    w = opening()
    town = w.towns[0]
    n = "Alys"
    empty(w, n)
    donor = w.economy.markets[town].delegate
    w.economy.donate[donor] = True
    accounts.transfer(w, town, "outside", "coins", w.treasury[town])
    if posted:
        relief.open_table(w, town)
    clock.begin(w, Task(actor=donor, verb="rest"))
    start = w.serial
    if posted:
        t = order(w, n)
        clock.advance(w, t.due)
        assert t.release and 0 < t.release.offer < start
        assert w.economy.access[n].donated == 3 and w.people[n].inventory["food"] == 3
    else:
        with pytest.raises(Invalid, match="released"):
            order(w, n)
        assert not accounts.available(w, n, "food")
    assert not any(e.actor == donor and e.number > start and e.kind == "meal offer" for e in w.events)
    w.check()


@pytest.mark.parametrize("late", [False, True])
def test_the_last_claim_requires_time_for_both_intervals(
    monkeypatch: pytest.MonkeyPatch, late: bool
) -> None:
    w = opening()
    n = "Luz"
    empty(w, n)
    monkeypatch.setattr(attendance, "HANDOFF", 90)
    last = timing.LAST_MEAL - 90
    w.at = last - H + int(late)
    clock.begin(w, Task(actor=n, verb="rest"))
    clock.advance(w, last)
    if not late:
        assert w.tasks[n].verb == "claim" and w.tasks[n].due == timing.LAST_MEAL
        clock.advance(w, timing.LAST_MEAL)
        assert w.tasks[n].verb == "eat" and not w.economy.eaten.get(n)
    clock.advance(w, DAY)
    x = w.economy.exposures[n]
    assert x.eaten == (0 if late else 3)
    assert x.access and x.access.public == x.eaten
    w.check()


def test_the_player_can_delegate_but_is_never_volunteered() -> None:
    w = opening()
    n = "Luz"
    empty(w, n)
    play.enter(w, "Ada", "")
    assert "reserve AMOUNT relief" in play.inquiry(w, "relief")
    with pytest.raises(Invalid, match="released"):
        order(w, n)
    play.step(w, Command(kind="action", text="reserve 3 relief for Vera"), disabled)
    assert "Vera" in play.inquiry(w, "relief")
    t = order(w, n)
    assert t.release and t.release.official == "Vera"
    play.step(w, Command(kind="action", text="reserve freeze relief"), disabled)
    clock.advance(w, t.due)
    assert w.economy.relief_authority[w.towns[0]].revoked and not w.people[n].inventory["food"]
    w.check()


def test_a_scheduled_player_claim_and_eating_are_separate_replayable_operations(tmp_path: Path) -> None:
    w = opening()
    n = "Luz"
    empty(w, n)
    assert "claim 3 food" in intake.reminder(w, n)
    db = Ledger(tmp_path)
    db.start("before", w)
    db.enter("before", "resident", n)
    db.run("resident", Command(kind="order", text="in 1 minute, claim 3 food"))
    _, pending = db.run("resident", Command(kind="wait", until=119))
    assert pending.tasks[n].release and not pending.people[n].inventory["food"]
    pending.check()
    _, issued = Ledger(tmp_path).run("resident", Command(kind="wait", until=120))
    assert issued.people[n].inventory["food"] == 3 and not issued.economy.eaten.get(n)
    rev, after = db.run("resident", Command(kind="action", text="eat 3"))
    assert after.at == 1020 and after.economy.eaten[n] == 3
    history = db.history("resident", viewer=n)
    authorized = next(e for e in history if e.kind == "authorized")
    assert any(e.kind == "meal available" and authorized.number in e.causes for e in history)
    assert db.replay("resident") == rev
    after.check()


def traveler(posted: bool) -> World:
    w = opening(42, False, layout="districts")
    n = "Kit"
    p = w.people[n]
    p.home = ""
    empty(w, n)
    p.labor = 0
    desk = w.economy.markets[p.town]
    w.economy.donate[desk.delegate] = posted
    w.at = 22 * H - 1
    return w


def test_a_person_without_money_can_look_for_relief_but_cannot_see_the_offer_from_home() -> None:
    n = "Kit"
    departed = []
    for posted in (True, False):
        w = traveler(posted)
        p = w.people[n]
        clock.advance(w, 22 * H)
        assert w.tasks[n].verb == "move" and w.tasks[n].item == "Market"
        departed.append([(e.text, e.changes) for e in w.events if e.actor == n])
        assert not p.coins and not p.labor and not w.economy.access[n].market
        clock.advance(w, w.tasks[n].due)
        visit = w.economy.access[n]
        assert visit.market and visit.inquiry and p.on_foot == 8 * 60 and p.site == "Market"
        assert not p.inventory["food"] and not visit.public and not visit.donated
        clock.advance(w, 23 * H)
        if posted:
            order = w.tasks[n]
            assert order.verb == "claim" and order.release and order.release.donated == 3
            source = next(e for e in w.events if e.number == order.release.approved)
            assert visit.inquiry in source.causes and not p.inventory["food"]
        else:
            assert n not in w.tasks and "relief unavailable" in visit.limits
        clock.advance(w, DAY)
        e = w.economy.exposures[n]
        assert (e.eaten, e.missed) == ((3, 0) if posted else (0, 3))
        w.check()
    assert departed[0] == departed[1]


def test_player_can_follow_distant_relief_advice_with_just_enough_walking_time(tmp_path: Path) -> None:
    n = "Kit"
    w = traveler(True)
    relief.open_table(w, w.towns[0])
    db = Ledger(tmp_path)
    db.start("remaining", w)
    db.enter("remaining", "reach", n)
    _, start = db.load("reach")
    advice = intake.reminder(start, n)
    assert "travel for claim 3 food" in advice and "24 minutes" in advice
    late = start.model_copy(deep=True)
    late.at = DAY - 24 * 60 + 1
    assert "travel for claim" not in intake.reminder(late, n)
    _, obtained = db.run("reach", Command(kind="action", text="travel for claim 3 food"))
    assert obtained.at == start.at + 9 * 60 and obtained.people[n].inventory["food"] == 3
    assert not obtained.economy.eaten.get(n)
    rev, used = db.run("reach", Command(kind="action", text="eat 3"))
    assert used.at == start.at + 24 * 60 and used.economy.eaten[n] == 3
    assert db.replay("reach") == rev


@pytest.mark.parametrize("sleeping", [False, True])
def test_the_author_of_a_standing_offer_does_not_acquire_a_meeting_by_donating(sleeping: bool) -> None:
    w = opening()
    n = "Alys"
    town = w.people[n].town
    empty(w, n)
    donor = w.economy.markets[town].delegate
    w.economy.donate[donor] = True
    accounts.transfer(w, town, "outside", "coins", w.treasury[town])
    relief.open_table(w, town)
    if sleeping:
        clock.begin(w, Task(actor=donor, verb="rest"))
    clock.advance(w, order(w, n).due)
    [aid] = [e for e in w.events if e.kind == "food aid" and e.actor == n]
    assert aid.movement and aid.movement.sender == donor
    assert not aid.met and (donor in aid.audience) != sleeping
    assert accounts.available(w, n, "food") == 3
    assert not any(m.event == aid.number and m.shared for m in w.people[n].memories)
    assert w.people[n].bonds[donor].last == aid.number
    assert w.people[n].received_help(n, donor, "aid", aid.number)
    assert not w.people[donor].received_help(donor, n, "aid", aid.number)
    w.check()
