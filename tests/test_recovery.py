"""Time asleep, interruptions, exposure and the next day's capacity."""

from pathlib import Path

import pytest

from living_world.application.journal import Ledger
from living_world.domain import Invalid
from living_world.domain.state import DAY, Command, H, Task, World
from living_world.settings.coast import opening
from living_world.simulation import activities, clock, play
from living_world.simulation.decisions import disabled


def injured() -> World:
    w = opening(42)
    w.people["Jon"].health = 70
    play.enter(w, "Jon", "")
    play.step(w, Command(kind="order", text="authorize meals and water"), disabled)
    return w


def until(w: World, at: int) -> None:
    while w.at < at:
        start = w.at
        play.step(w, Command(kind="wait", until=at), disabled)
        assert w.at > start


@pytest.mark.parametrize("orders", [[6], [3, 3], [1] * 6, []])
def test_splitting_a_rest_cannot_duplicate_recovery_or_prevent_fatigue(orders: list[int]) -> None:
    w = injured()
    n = w.player
    p = w.people[n]
    assert "rest 6" in play.inquiry(w, "how much sleep?")
    for hours in orders:
        play.step(w, Command(kind="action", text=f"rest {hours}"), disabled)
    assert w.at == sum(orders) * H
    until(w, DAY)
    record = w.economy.exposures[n]
    assert record.rest and record.rest.observed == DAY
    assert record.rest.asleep == sum(orders) * H
    assert record.rest.restored == p.health - 70 == (3 if orders else 0)
    assert record.eaten == 3 and record.drank == 1
    assert p.labor == (8 if orders else 5)
    assert record.sleep_loss == 8 - p.labor == p.recovery.loss
    assert record.rest.short() == p.recovery.debt == (0 if orders else 6 * H)
    assert ("cost you 3 working hours" in play.inquiry(w, "fatigue")) == (not orders)
    w.check()


def test_only_the_intervals_asleep_earn_recovery_across_branch_pause_and_replay(tmp_path: Path) -> None:
    w = injured()
    n = w.player
    clock.begin(w, Task(actor=n, verb="rest", units=4))
    db = Ledger(tmp_path)
    db.start("rest", w)
    _, partial = db.run("rest", Command(kind="wait", until=2 * H - 1))
    assert partial.people[n].health == 71 and "asleep until" in play.scene(partial)
    db.run("rest", Command(kind="action", text="interrupt"))
    rev, awake = db.run("rest", Command(kind="wait", until=3 * H))
    assert awake.people[n].health == 71 and awake.people[n].recovery.asleep == 2 * H - 1
    assert Ledger(tmp_path).replay("rest") == rev
    rev, done = Ledger(tmp_path).run("rest", Command(kind="action", text="resume"))
    assert done.at == 5 * H + 1 and done.people[n].health == 73
    assert done.people[n].recovery.asleep == 4 * H
    events = [
        e for e in db.history("rest", viewer=n) if e.actor == n and e.kind in {"rest", "interruption"}
    ]
    assert [e.changes["sleep"] for e in events] == [2 * H - 1, 2 * H + 1]
    assert [e.changes["health"] for e in events] == [1, 2]
    assert Ledger(tmp_path).replay("rest") == rev


@pytest.mark.parametrize("adverse", ["leak", "cold", "illness", "uninjured", "deprivation", "sound"])
def test_sleep_uses_the_conditions_during_each_interval(adverse: str) -> None:
    w = injured()
    n = w.player
    p = w.people[n]
    p.site = w.economy.homes[p.home].site
    roof = w.economy.assets[p.home + " roof"]
    w.weather[p.town] = "frost" if adverse == "cold" else "rain"
    if adverse == "leak":
        roof.condition = 0
    if adverse == "cold":
        p.clothing.condition = 0
    if adverse == "illness":
        p.sick_until = 2
    if adverse == "uninjured":
        p.health = 100
    if adverse == "deprivation":
        w.economy.impairment[n] = 29
    assert ("disturb" in play.inquiry(w, "sleep")) == (adverse in {"leak", "cold"})
    clock.begin(w, Task(actor=n, verb="rest", units=4))
    until(w, 2 * H)
    disturbed = adverse in {"leak", "cold"}
    assert p.recovery.disturbed == int(disturbed) * 2 * H
    assert p.recovery.sick == int(adverse == "illness") * 2 * H
    if adverse == "leak":
        assert p.health == 71
        w.weather[p.town] = "fair"
    until(w, 4 * H)
    assert (
        p.health
        == {"leak": 73, "cold": 72, "illness": 72, "uninjured": 100, "deprivation": 71, "sound": 73}[
            adverse
        ]
    )
    assert n not in w.tasks
    w.check()


def test_a_cancelled_nap_still_counts_but_does_not_grant_future_time() -> None:
    w = injured()
    n = w.player
    with pytest.raises(Invalid, match="24 hours"):
        clock.begin(w, Task(actor=n, verb="rest", units=25))
    clock.begin(w, Task(actor=n, verb="rest", units=4))
    until(w, H + 1)
    unheard = w.emit("Kit", "request", "Will you help me?", audience=["Kit", n])
    assert n not in w.events[-1].audience and unheard not in w.people[n].known
    activities.stop(w, n, suspend=True)
    assert w.events[-1].changes == {"health": 1, "sleep": H + 1}
    activities.stop(w, n, paused=True)
    assert not w.events[-1].changes
    until(w, 3 * H)
    assert w.people[n].health == 71 and w.people[n].recovery.asleep == H + 1
    w.check()


def test_a_rest_can_span_days_without_assigning_the_same_hour_twice() -> None:
    w = injured()
    n = w.player
    until(w, DAY - H)
    clock.begin(w, Task(actor=n, verb="rest", units=3))
    until(w, DAY)
    p = w.people[n]
    r = w.economy.exposures[n].rest
    assert r and r.asleep == H and r.restored == 1
    assert p.recovery.debt == 5 * H and p.recovery.loss == 2 and p.labor == 6
    until(w, DAY + 2 * H)
    assert p.recovery.asleep == 2 * H and p.health == 73
    completed = next(e for e in w.events if e.actor == n and e.kind == "rest")
    assert completed.changes == {"sleep": 3 * H, "health": 3}
    w.check()


def test_an_expected_delivery_changes_a_choice_without_claiming_time() -> None:
    w = opening(42)
    n, k = "Ruan", "Effie"
    clock.advance(w, 17 * H + H // 2)
    alone = w.model_copy(deep=True)
    clock.begin(w, Task(actor=n, verb="carry", item="water", target=k))
    meeting = w.people[k].deliveries[n]
    assert k not in w.tasks and meeting.at == w.at + H - 60
    assert n not in w.people["Kit"].deliveries
    clock.advance(w, 18 * H)
    clock.advance(alone, 18 * H)
    assert k not in w.tasks and alone.tasks[k].verb == "rest"
    missed = w.model_copy(deep=True)
    play.enter(missed, k, "")
    assert "Ruan" in play.inquiry(missed, "expected deliveries")
    play.step(missed, Command(kind="action", text="rest 1"), disabled)
    assert not missed.economy.jar.get(k) and missed.tasks[n].verb == "eat"
    assert any(e.kind == "interruption" and e.actor == n and "carry" in e.text for e in missed.events)
    assert not play.notebook(missed)["Expected deliveries"]
    clock.advance(w, meeting.at)
    assert w.tasks[k].verb == "attend" and w.tasks[k].target == n
    clock.advance(w, meeting.at + 60)
    assert w.economy.jar[k] == 1 and n not in w.people[k].deliveries
    for branch in w, alone, missed:
        branch.check()


def test_one_morning_does_not_charge_the_same_sleep_shortfall_at_every_review() -> None:
    w = opening(42)
    clock.advance(w, DAY)
    names = [n for n in w.living() if w.people[n].recovery.debt == H]
    assert names
    clock.advance(w, DAY + 5 * H)
    rested = [n for n in names if w.people[n].recovery.asleep]
    assert rested and all(w.people[n].recovery.asleep == H for n in rested)
    assert all(w.people[n].recovery.observed == 5 * H for n in names)
    w.check()


def test_a_corrupt_interval_cannot_cross_the_checkpoint() -> None:
    w = injured()
    n = w.player
    clock.begin(w, Task(actor=n, verb="rest", units=2))
    until(w, H)
    t = w.tasks[n]
    assert t.rest
    t.rest.seconds += 1
    with pytest.raises(Invalid):
        w.check()
    t.rest.seconds -= 1
    t.verb = "buy"
    with pytest.raises(Invalid):
        w.check()
    t.verb = "rest"
    activities.stop(w, n, suspend=True)
    assert t.rest.record() == {}
    w.check()
    t.due += 60
    with pytest.raises(Invalid):
        w.check()


@pytest.mark.parametrize("outdoors", [6 * H - 1, 6 * H])
def test_going_home_before_midnight_preserves_earlier_exposure(outdoors: int) -> None:
    w = opening(42)
    n = "Jon"
    p = w.people[n]
    p.site = "Mill"
    w.at = DAY - 7 * H
    w.weather[p.town] = "frost"
    play.enter(w, n, "")
    until(w, w.at + outdoors - 15 * 60)
    play.step(w, Command(kind="action", text="walk to Square"), disabled)
    assert p.site == w.economy.homes[p.home].site and w.at == DAY - 7 * H + outdoors
    assert p.recovery.outdoors == outdoors
    until(w, DAY)
    history = w.economy.exposures[n]
    assert history.rest and history.rest.outdoors == outdoors and history.sheltered
    assert history.cold_hours == int(outdoors == 6 * H)
    assert history.sleep_loss == 0 and p.labor == 8 - history.cold_hours
    assert w.weather[p.town] != "frost"
    w.check()
