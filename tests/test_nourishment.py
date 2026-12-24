"""Personal help before an errand returns and a meal for someone too weak to eat alone."""

from pathlib import Path

import pytest
from settlements import household

from living_world.application.journal import Ledger
from living_world.domain import Invalid, accounts, rations
from living_world.domain.state import DAY, Command, H, Task, World
from living_world.settings.coast import opening
from living_world.simulation import activities, clock, play, timing


def missed_breakfast() -> World:
    w = household()
    child = w.people["Una"]
    child.age, child.born, child.hunger = 1, -365, 1
    pool = child.home + " pantry"
    accounts.transfer(w, pool, "outside", "food", accounts.available(w, pool, "food"))
    w.people["Dain"].site = child.site
    return w


@pytest.mark.parametrize("other", ["here", "away", "unwilling", "distrusted"])
def test_independent_second_carer_changes_only_the_still_open_work(tmp_path: Path, other: str) -> None:
    g, n, k = "Fara", "Una", "Dain"
    w = missed_breakfast()
    q = w.people[k]
    if other == "away":
        q.site = "Square"
    if other == "unwilling":
        q.traits["empathy"] = q.customs["care"] = 0
        q.bonds[n].resentment = 40
        q.hunger = 2
    if other == "distrusted":
        w.people[n].reputation[k] = -20
    price = w.economy.markets[q.town].prices["food"]
    db = Ledger(tmp_path)
    db.start("morning", w)

    def step(until: int) -> World:
        _, current = db.run("morning", Command(kind="advance", until=until))
        current.check()
        return current

    start = step(4 * H)
    assert start.tasks[g].verb == "move" and start.care_plans[n].choice == "buy at the stalls"
    helping = other == "here"
    choices = [e for e in db.history("morning") if e.kind == "meal assistance" and e.actor == k]
    assert bool(choices) == (other != "away")
    if choices:
        see = next(e for e in db.history("morning") if e.kind == "care opportunity" and e.actor == k)
        assert see.number in choices[0].causes and see.counterparty == n
        assert (choices[0].choice == "decline") == (other == "unwilling")
    if other == "distrusted":
        assert any(e.kind == "declined" and e.actor == n for e in db.history("morning"))
    if helping:
        assert start.tasks[n].attending == "feed" and start.tasks[k].holds == {k: {"food": 2}}
        assert not rations.need(start, n) and rations.remaining(start, n) == 2
        assert not step(4 * H + 899).economy.eaten.get(n)
    else:
        assert n not in start.tasks
    after = step(4 * H + 900)
    assert after.economy.eaten.get(n, 0) == (2 if helping else 0)
    assert after.people[k].inventory["food"] == q.inventory["food"] - (2 if helping else 0)
    c = after.care_plans[n]
    assert c.report and not c.report.consumed and not c.delivered
    returning = step(5 * H + 29 * 60)
    assert returning.people[g].inventory["food"] == 2 and returning.people[g].labor == 7
    assert returning.people[g].coins == w.people[g].coins - 2 * price
    back = step(5 * H + 31 * 60)
    c = back.care_plans[n]
    assert c.report and c.report.consumed == (2 if helping else 0)
    assert back.people[g].inventory["food"] == (2 if helping else 0)
    assert c.delivered == back.people[n].inventory["food"] == (0 if helping else 2)
    assert not c.eaten
    if helping:
        events = db.history("morning", limit=back.serial)
        meal = next(e for e in events if e.kind == "meal" and e.beneficiary == n)
        assert meal.actor == k and meal.resolution and meal.resolution.attended == {n: 900}
        assert g not in meal.audience and back.people[n].bonds[k].last == meal.number
        report = next(e for e in events if e.number == c.report.source)
        assert report.at == 5 * H + 30 * 60 and meal.number in report.causes
        assert any(
            e.journey_result
            and e.journey_result.status == "superseded"
            and e.journey_result.last == report.number
            for e in events
        )
    rev, night = db.run("morning", Command(kind="advance", until=DAY))
    assert night.care_plans[n].eaten == 2 and not night.care_plans[n].missed
    meals = [
        e for e in db.history("morning", limit=night.serial) if e.kind == "meal" and e.beneficiary == n
    ]
    assert len(meals) == 1 and (meals[0].at < 5 * H) == helping
    assert Ledger(tmp_path).replay("morning") == rev


@pytest.mark.parametrize("loss", ["none", "patient", "helper", "stock", "recovered", "withdrawn"])
def test_joint_meal_revalidates_after_a_pause(loss: str) -> None:
    w = opening()
    n, k = "Jon", "Vera"
    w.people[n].health = 13
    food = accounts.available(w, n, "food")
    clock.begin(w, Task(actor=k, verb="feed", target=n, item="food", units=2))
    clock.advance(w, 300)
    activities.stop(w, k, suspend=True)
    assert not w.tasks and w.suspended[k].due == 600 and accounts.available(w, n, "food") == food
    w.check()
    if loss == "patient":
        w.people[n].site = "Inn"
    if loss == "helper":
        w.people[k].health = 15
    if loss == "stock":
        accounts.transfer(w, n, "outside", "food", food - 1)
    if loss == "recovered":
        w.people[n].health = 16
    if loss == "withdrawn":
        w.people[n].reputation[k] = -10
    clock.advance(w, 600)
    if loss != "none":
        with pytest.raises(Invalid):
            activities.resume(w, k)
        assert n not in w.tasks and not w.economy.eaten.get(n)
        return
    activities.resume(w, k)
    clock.advance(w, 1199)
    assert w.tasks[n].due == 1200 and not w.economy.eaten.get(n)
    clock.advance(w, 1200)
    meal = next(e for e in w.events if e.kind == "meal")
    assert meal.resolution and meal.resolution.elapsed == 900 and meal.resolution.attended == {n: 900}
    assert w.economy.eaten[n] == 2 and accounts.available(w, n, "food") == food - 2
    w.check()


@pytest.mark.parametrize("available", [True, False])
def test_a_stocked_table_can_still_leave_someone_hungry(available: bool) -> None:
    w = opening()
    n, k = "Jon", "Vera"
    w.at = timing.LAST_MEAL - 1
    w.people[n].health = 13
    w.people["Pip"].site = "Inn"
    if not available:
        clock.begin(w, Task(actor=k, verb="rest"))
    with pytest.raises(Invalid, match="help"):
        clock.begin(w, Task(actor=n, verb="eat"))
    clock.advance(w, timing.LAST_MEAL)
    if available:
        assert w.tasks[k].verb == "feed" and w.tasks[n].attending == "feed"
    else:
        assert n not in w.tasks
    clock.advance(w, DAY)
    x = w.economy.exposures[n]
    assert (x.eaten, x.missed) == ((3, 0) if available else (0, 3))
    assert ("no feeding help" in x.limits) != available


@pytest.mark.parametrize("ordered", [True, False])
def test_player_can_offer_time_for_an_adults_meal(tmp_path: Path, ordered: bool) -> None:
    w = opening()
    n, k = "Jon", "Vera"
    w.people[n].health = 10
    db = Ledger(tmp_path)
    db.start("illness", w)
    db.enter("illness", "family", actor=k)
    word = "feed 2 food Jon"
    if ordered:
        _, before = db.run("family", Command(kind="order", text="in 1 minute, " + word))
        assert "feed 3 food Jon" in play.suggestions(before)
        _, held = db.run("family", Command(kind="wait", until=959))
        assert held.tasks[n].due == 960 and not held.economy.eaten.get(n)
        rev, after = db.run("family", Command(kind="wait", until=960))
    else:
        rev, after = db.run("family", Command(kind="action", text=word))
    assert after.at == 900 + 60 * ordered and after.economy.eaten[n] == 2
    assert not after.economy.eaten.get(k)
    assert after.people[n].inventory["food"] == w.people[n].inventory["food"] - 2
    assert Ledger(tmp_path).replay("family") == rev


def test_an_unapproved_shortcut_cannot_claim_a_meal() -> None:
    w = missed_breakfast()
    k, n = "Dain", "Una"
    t = Task(actor=k, verb="feed", target=n, item="food", units=2)
    clock.begin(w, t)
    assert t.valid_serving()
    t.roles[n].after = 1
    assert not t.valid_serving()
    t.roles[n].after = 0
    t.due -= 1
    w.tasks[n].due -= 1
    with pytest.raises(Invalid):
        w.check()
    clock.advance(w, t.due)
    assert not w.economy.eaten.get(n)
    assert any(e.kind == "blocked" and e.actor == k for e in w.events)
    assert not w.tasks.get(k)
    w.check()
