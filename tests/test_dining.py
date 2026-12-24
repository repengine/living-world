"""A portion is first reserved, then consumed by someone who can still eat it."""

from pathlib import Path

import pytest

from living_world.application.journal import Ledger
from living_world.domain import Invalid, accounts
from living_world.domain.state import DAY, Command, H, Task, World
from living_world.settings.coast import opening
from living_world.simulation import activities, clock, dining, households, housing, intake, timing


def leave(w: World, n: str, available: int) -> None:
    accounts.transfer(w, n, "outside", "food", accounts.available(w, n, "food") - available)


@pytest.mark.parametrize("reverse", [False, True])
def test_a_late_sitting_protects_competing_portions_and_settles_the_actual_meal(reverse: bool) -> None:
    w = opening(42)
    names = ["Jon", "Vera"]
    pool = households.account(w, names[0])
    leave(w, pool, 3)
    for n in names:
        leave(w, n, 0)
    if reverse:
        w.people = dict(reversed(w.people.items()))
    w.at = timing.LAST_MEAL - 1
    assert dining.shares(w, ["Vera"]) == {"Vera": 1}
    with pytest.raises(Invalid, match="available"):
        clock.begin(w, Task(actor="Vera", verb="eat", units=2))
    clock.advance(w, timing.LAST_MEAL)
    assert w.tasks["Vera"].holds == {pool: {"food": 1}}
    assert w.tasks["Jon"].holds == {pool: {"food": 2}}
    assert accounts.available(w, pool, "food") == 0
    assert accounts.possessed(w, pool)["food"] == 3
    w.check()
    clock.advance(w, DAY - 1)
    assert all(w.tasks[n].due == DAY and not w.economy.eaten.get(n) for n in names)
    clock.advance(w, DAY)
    assert accounts.possessed(w, pool).get("food", 0) == 0
    for n, qty in zip(names, [2, 1], strict=True):
        x = w.economy.exposures[n]
        assert x.eaten == qty and x.missed == 3 - qty
        assert x.access and x.access.pantry == qty
        [meal] = [e for e in w.events if e.kind == "meal" and e.actor == n]
        assert meal.resolution and meal.resolution.elapsed == 900 and meal.number in x.access.requests
    w.check()


@pytest.mark.parametrize("change", ["withdrawal", "move", "end pooling", "none"])
def test_resuming_dinner_needs_the_same_real_ingredients(change: str) -> None:
    w = opening()
    n = "Vera"
    pool = households.account(w, n)
    leave(w, n, 1)
    leave(w, pool, 2)
    before = accounts.totals(w)
    clock.begin(w, Task(actor=n, verb="eat", units=3))
    clock.advance(w, 420)
    t = activities.stop(w, n, suspend=True)
    assert t.holds == {n: {"food": 1}, pool: {"food": 2}}
    assert w.people[n].inventory["food"] == 1 and accounts.available(w, pool, "food") == 2
    assert not w.economy.eaten.get(n)
    w.check()
    if change == "none":
        clock.advance(w, 900)
        assert activities.resume(w, n).due == 1380
        clock.advance(w, 1380)
        assert accounts.totals(w) == before | {"food": before["food"] - 3}
        assert w.economy.eaten[n] == 3 and w.economy.access[n].pantry == 2
    else:
        if change == "withdrawal":
            clock.begin(w, Task(actor="Jon", verb="retrieve", item="food"))
        elif change == "move":
            housing.change_home(w, n, "Slip house")
        else:
            w.economy.homes[w.people[n].home].pooled = False
        with pytest.raises(Invalid, match="share"):
            activities.resume(w, n)
        assert accounts.totals(w) == before and not w.economy.eaten.get(n)
        assert n in w.suspended and n not in w.tasks
    w.check()


def test_a_revoked_share_returns_the_whole_serving_and_cannot_spend_a_stale_proof() -> None:
    w = opening()
    n = "Vera"
    leave(w, n, 1)
    before = accounts.totals(w)
    clock.begin(w, Task(actor=n, verb="eat", units=3))
    broken = w.model_copy(deep=True)
    broken.tasks[n].units = 1
    with pytest.raises(Invalid):
        broken.check()
    w.economy.homes[w.people[n].home].pooled = False
    clock.advance(w, 900)
    assert accounts.totals(w) == before and w.people[n].inventory["food"] == 1
    assert not w.economy.eaten.get(n) and not w.economy.access.get(n)
    assert any(e.actor == n and e.kind == "blocked" and "share" in e.text for e in w.events)
    w.check()


def test_sleeper_does_not_order_food_or_inspect_a_stall_at_settlement() -> None:
    w = opening()
    n = "Alys"
    w.at = 18 * H + 30
    before = w.people[n].inventory["food"]
    clock.begin(w, Task(actor=n, verb="rest", units=6))
    clock.advance(w, DAY)
    x = w.economy.exposures[n]
    assert x.access and x.access.market is None and "market not visited" in x.limits
    assert not x.eaten and x.missed == 3 and w.people[n].inventory["food"] == before
    w.check()


@pytest.mark.parametrize("delayed", [False, True])
def test_a_resident_can_eat_from_the_table_on_a_standing_or_direct_request(
    tmp_path: Path, delayed: bool
) -> None:
    w = opening(42, layout="districts")
    n = "Kit"
    leave(w, n, 1)
    pool = households.account(w, n)
    available = accounts.available(w, pool, "food")
    assert available >= 2
    advice = intake.remedies(w, n)
    hidden = w.model_copy(deep=True)
    leave(hidden, "Effie", 0)
    assert intake.remedies(hidden, n) == advice
    db = Ledger(tmp_path)
    db.start("before", w)
    db.enter("before", "life", n)
    if delayed:
        db.run("life", Command(kind="order", text="in 1 minute, eat 3"))
        _, pending = db.run("life", Command(kind="wait", until=959))
        assert not pending.economy.eaten.get(n) and pending.tasks[n].holds[pool] == {"food": 2}
        pending.check()
        action = Command(kind="wait", until=960)
    else:
        action = Command(kind="action", text="eat 3")
    rev, after = db.run("life", action)
    assert after.at == 900 + 60 * delayed and after.economy.eaten[n] == 3
    assert accounts.available(after, pool, "food") == available - 2
    assert after.economy.access[n].pantry == 2
    assert Ledger(tmp_path).replay("life") == rev
    after.check()


@pytest.mark.parametrize("helped", [False, True])
@pytest.mark.parametrize("hours", [1, 2])
def test_resuming_a_meal_competes_with_a_new_diner_even_with_a_carer(
    tmp_path: Path, helped: bool, hours: int
) -> None:
    w = opening()
    diner, carer, other = "Jon", "Vera", "Pip"
    pool = households.account(w, diner)
    for n in (diner, other):
        leave(w, n, 0)
    leave(w, pool, 2)
    if helped:
        w.people[diner].health = 13
    actor = carer if helped else diner
    clock.begin(w, Task(actor=other, verb="rest", units=hours))
    clock.begin(
        w,
        Task(
            actor=actor,
            verb="feed" if helped else "eat",
            target=diner if helped else "",
            item="food",
            units=2,
        ),
    )
    clock.advance(w, 300)
    paused = activities.stop(w, actor, suspend=True)
    assert paused.holds == {pool: {"food": 2}}
    assert accounts.available(w, pool, "food") == 2
    db = Ledger(tmp_path)
    db.start("table", w)
    rev, after = db.run("table", Command(kind="advance", until=H))
    assert db.replay("table") == rev
    if hours == 1:
        assert dining.entitlement(after, diner) == 1
        with pytest.raises(Invalid, match="share"):
            activities.resume(after, actor)
        assert actor in after.suspended and not (set(after.tasks) & {diner, carer})
        assert not after.economy.eaten.get(diner)
        clock.begin(after, Task(actor=other, verb="eat", units=1))
        clock.advance(after, H + 900)
        assert after.economy.eaten[other] == 1
        assert accounts.available(after, pool, "food") == 1
    else:
        assert dining.entitlement(after, diner) == 2
        assert activities.resume(after, actor).due == H + 600
        clock.advance(after, H + 600)
        assert after.economy.eaten[diner] == 2
        assert not accounts.available(after, pool, "food")
    after.check()


@pytest.mark.parametrize("assisted", [False, True], ids=["personal", "assisted"])
@pytest.mark.parametrize("returning", [False, True], ids=["unchanged", "competing_claim"])
def test_recheck_the_pantry_share_on_resume(tmp_path: Path, assisted: bool, returning: bool) -> None:
    """4B.3. The original pantry share must still be valid on either route."""
    w = opening(42)
    actor = "Vera" if assisted else "Jon"
    if assisted:
        w.people["Jon"].health = 13
    pool = households.account(w, "Jon")
    leave(w, "Jon", 0)
    leave(w, "Pip", 0)
    leave(w, pool, 3)
    w.people["Pip"].site = "Inn"
    if returning:
        clock.begin(w, Task(actor="Pip", verb="move", item="Square"))
        assert w.tasks["Pip"].due == 900
    w.check()
    db = Ledger(tmp_path)
    db.start("main", w)
    db.enter("main", "play", actor=actor)
    meal = "feed 3 food Jon" if assisted else "eat 3"
    db.run("play", Command(kind="order", text="in 1 minute, " + meal))
    _, started = db.run("play", Command(kind="wait", until=300))
    assert started.tasks[actor].holds == {pool: {"food": 3}}
    db.run("play", Command(kind="action", text="interrupt"))
    before, paused = db.run("play", Command(kind="wait", until=900))
    assert accounts.available(paused, pool, "food") == 3
    assert dining.entitlement(paused, "Jon") == (2 if returning else 3)
    if returning:
        if assisted:
            assert dining.entitlement(paused, "Pip") == 1
        checkpoint = db.load("play")
        with pytest.raises(Invalid, match="share"):
            db.run("play", Command(kind="action", text="resume"))
        assert db.load("play") == checkpoint
        assert db.replay("play") == before
    else:
        end, served = db.run("play", Command(kind="action", text="resume"))
        assert served.economy.eaten["Jon"] == 3 and served.at == 1560
        assert db.replay("play") == end
