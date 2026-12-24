"""A real shift requires a person, authority, resources and an elapsed interval."""

from pathlib import Path

import pytest
from operations import complete_activity

from living_world.application.journal import Ledger
from living_world.domain import Invalid, accounts
from living_world.domain.state import DAY, Command, H, Task
from living_world.settings.coast import opening
from living_world.simulation import (
    activities,
    clock,
    exchange,
    kin,
    livelihoods,
    mandates,
    payroll,
    play,
    politics,
    production,
)
from living_world.simulation.decisions import MODEL, Question, Reply, disabled

TOWN = "Greyhaven"
SHOP = TOWN + " market"


def test_normal_work_is_pending_at_dawn_and_survives_a_restart(tmp_path: Path) -> None:
    w = opening()
    before = accounts.totals(w)
    db = Ledger(tmp_path)
    db.start("town", w)
    _, started = db.run("town", Command(kind="advance", until=6 * H))
    order = started.tasks["Bess"]
    b = order.batch
    assert b and b.skill == "build" and b.employer == "Mira"
    assert b.account == b.payer == SHOP and b.inputs == {"wood": 2}
    assert before == accounts.totals(started)
    assert not started.economy.wages and "Bess" not in started.economy.days_worked
    assert started.people["Bess"].routine.source in next(
        e.causes for e in started.events if e.number == order.cause
    )
    balance = started.people["Bess"].coins
    _, done = Ledger(tmp_path).run("town", Command(kind="advance", until=order.due))
    assert done.people["Bess"].coins == balance + b.wage
    worked = next(e for e in done.events if e.actor == "Bess" and e.kind == "work")
    assert worked.at == order.due and order.cause in worked.causes
    assert worked.changes["boards"] == b.outputs["boards"]
    assert db.replay("town") == 2


def test_early_and_late_withdrawal_retain_exact_terms() -> None:
    w = opening()
    play.enter(w, "Mira", "")
    with pytest.raises(Invalid):
        complete_activity(w, "Bess", "reserve", "payroll", units=30)
    with pytest.raises(Invalid):
        complete_activity(w, "Mira", "reserve", "payroll", units=31)
    play.step(w, Command(kind="action", text="reserve 2 payroll"), disabled)
    h = w.economy.hiring[SHOP]
    assert h.signed and h.expires == 2
    before = w.model_copy(deep=True)
    for branch in (w, before):
        if branch is w:
            clock.begin(w, Task(actor="Bess", verb="work", item="build"))
        play.step(branch, Command(kind="action", text="reserve freeze payroll"), disabled)
        assert not mandates.authority(branch, TOWN) and mandates.authority(branch, TOWN, True)
    assert h.revoked and h.committed
    with pytest.raises(Invalid):
        complete_activity(w, "Mira", "reserve", "freeze payroll", units=1)
    with pytest.raises(Invalid):
        complete_activity(before, "Bess", "work", "build", "", 1)
    clock.begin(before, Task(actor="Bess", verb="work", item="build"))
    assert "Bess" not in before.tasks and before.at == w.at
    assert before.events[-1].kind == "blocked" and not before.economy.wages
    task = w.tasks["Bess"]
    assert task.batch and task.batch.authority == h.signed
    original = task.batch.wage
    accounts.transfer(w, SHOP, "outside", "coins", w.economy.cash[SHOP])
    play.step(w, Command(kind="wait", until=task.due), disabled)
    assert w.at == task.due
    assert w.people["Bess"].arrears == original and w.economy.arrears[SHOP]["Bess"] == original
    assert not before.economy.hiring[SHOP].committed
    for branch in (before, w):
        branch.check()


def test_standing_payroll_cannot_be_signed_from_custody_and_lapses_at_handover() -> None:
    w = opening()
    complete_activity(w, "Ada", "reserve", "staff", units=1)
    src = w.emit("Cato", "arrest", "Cato took Ada into custody.")
    politics.hold(w, "Ada", src)
    assert mandates.authority(w, TOWN, True)
    with pytest.raises(Invalid):
        complete_activity(w, "Ada", "reserve", "staff", units=30)
    with pytest.raises(Invalid):
        complete_activity(w, "Ada", "reserve", "freeze staff", units=1)
    w.at = DAY
    politics.release(w)
    assert not mandates.authority(w, TOWN, True)
    w.civic.leaders[TOWN] = "Mira"
    complete_activity(w, "Mira", "reserve", "staff", units=30)
    w.civic.leaders[TOWN] = "Ada"
    assert not mandates.authority(w, TOWN, True)
    assert mandates.authority(w, TOWN)
    w.economy.hiring[SHOP].committed = w.economy.hiring[SHOP].limit + 1
    with pytest.raises(Invalid, match="payroll"):
        w.check()


@pytest.mark.parametrize("end", ["death", "custody", "completion", "interruption"])
def test_employer_cannot_spend_materials_twice(end: str) -> None:
    w = opening()
    accounts.endow(w, "Jon", 20, {"grain": 3, "fuel": 1})
    complete_activity(w, "Jon", "hire", "hearth", "Vera", 8)
    w.at = DAY + 6 * H
    prior = accounts.totals(w)
    balance = w.people["Vera"].coins
    exchange.contracts(w, submit=clock.begin)
    t = w.tasks["Vera"]
    assert t.due == w.at + 2 * H and t.batch
    assert accounts.totals(w) == prior and not w.people["Jon"].inventory.get("grain")
    assert not production.plan(w, "Alys", "hearth", "Jon")
    clock.advance(w, t.due - H)
    if end == "death":
        kin.death(w, "Jon", "illness")
        assert "Vera" not in w.tasks and "lapsed contract" in w.counters
    elif end == "custody":
        politics.hold(w, "Jon", w.emit("Ada", "custody", "Jon must appear."))
    elif end == "interruption":
        activities.stop(w, "Vera", suspend=True)
        assert w.people["Jon"].inventory["grain"] == 3
        accounts.transfer(w, "Jon", "outside", "grain", 3)
        with pytest.raises(Invalid, match="materials"):
            activities.resume(w, "Vera")
    clock.advance(w, w.at + H)
    assert w.economy.wages.get("Vera", 0) == (8 if end == "completion" else 0)
    if end == "death":
        assert w.society.estates["Jon"] == "Vera"
        assert w.people["Vera"].coins == balance + 40 and w.people["Vera"].inventory["grain"] == 3
    else:
        assert w.people["Vera"].coins == balance + (8 if end == "completion" else 0)
    if end == "completion":
        result = next(e for e in w.events if e.kind == "service")
        assert t.agreement in result.causes and w.people["Vera"].routine.outcome in result.causes
    elif end == "custody":
        assert w.people["Jon"].inventory["grain"] == 3 and "lapsed contract" in w.counters
    w.check()


def test_entering_worker_retains_control_of_a_previously_agreed_shift() -> None:
    w = opening()
    accounts.endow(w, "Jon", 20, {"grain": 3, "fuel": 1})
    complete_activity(w, "Jon", "hire", "hearth", "Vera", 8)
    play.enter(w, "Vera", "")
    w.at = DAY + 6 * H
    exchange.contracts(w, submit=clock.begin)
    assert w.stopping and "Vera" not in w.tasks
    assert "Jon" in play.notebook(w)["Commitments"][0]
    declined = w.model_copy(deep=True)
    declined.at += DAY
    exchange.contracts(declined, submit=clock.begin)
    assert not declined.economy.contracts and "lapsed contract" in declined.counters
    play.step(w, Command(kind="action", text="work hearth"), disabled)
    assert w.at == DAY + 8 * H and w.economy.wages["Vera"] == 8
    assert not w.economy.contracts
    w.check()


def test_local_person_can_decline_a_posted_shift_from_private_evidence() -> None:
    w = opening()
    n = "Ruan"
    p = w.people[n]
    p.hunger = 2
    accounts.transfer(w, SHOP, "outside", "coins", w.economy.cash[SHOP])
    payroll.claim(w, SHOP, n, 17)
    w.local, w.model = True, MODEL
    seen = []

    def rest(q: Question) -> Reply:
        assert q.actor == n and any("17 coins" in s for s in q.facts)
        seen.append(q)
        return Reply(choice=next(i for i, x in enumerate(q.options, 1) if x.startswith("rest.")))

    livelihoods.workday(w, TOWN, [n], rest, submit=clock.begin)
    assert (
        len(seen) == 1 and not w.tasks and p.routine.choice == "rest" and p.routine.chosen_by == "local"
    )
    assert "fish" in p.routine.considered and "own gather" in p.routine.considered
    assert not w.events[-1].audience
    livelihoods.workday(w, TOWN, [n], disabled, submit=clock.begin)
    assert not w.tasks
    w.check()


def test_no_hidden_supply_or_water_in_roasting() -> None:
    w = opening()
    shop = w.economy.stock[SHOP]
    assert not production.plan(w, "Alys", "roast", SHOP)
    accounts.endow(w, SHOP, 0, {"fish": 4})
    trial = w.model_copy(deep=True)
    accounts.consume(trial, SHOP, "fuel", shop["fuel"])
    assert not production.plan(trial, "Alys", "roast", SHOP)
    water = w.economy.land[TOWN].resources["water"]
    production.withdraw(water, water.stock)
    before = shop["food"]
    clock.begin(
        w,
        Task(
            actor="Alys",
            verb="work",
            item="roast",
            batch=production.plan(w, "Alys", "roast", SHOP),
            routine=True,
        ),
    )
    assert shop["food"] == before and not shop["fish"]
    assert not w.economy.water_used
    clock.advance(w, 2 * H)
    assert shop["food"] == before + 8 and not w.economy.water_used
    w.check()


@pytest.mark.parametrize("mode", ["private", "paid", "voluntary"])
def test_the_same_batch_can_be_made_for_different_accounts(tmp_path: Path, mode: str) -> None:
    w = opening()
    n = "Bess"
    p = w.people[n]
    accounts.endow(w, n, 0, {"wood": 2})
    shop = w.economy.stock[SHOP]
    db = Ledger(tmp_path)
    db.start("home", w)
    account = n if mode == "private" else SHOP
    b = production.plan(w, n, "build", account)
    assert b
    for branch in ("direct", "ordered"):
        db.enter("home", branch, actor=n)
        action = f"work {mode} build"
        if branch == "ordered":
            db.run(branch, Command(kind="order", text="in 1 minute, " + action))
            _, before = db.run(branch, Command(kind="wait", until=b.hours * H + 59))
            assert not before.economy.wages and before.tasks[n].batch
            cmd = Command(kind="wait", until=b.hours * H + 60)
        else:
            cmd = Command(kind="action", text=action)
        rev, after = db.run(branch, cmd)
        q = after.people[n]
        stall = after.economy.stock[SHOP]
        assert after.at == b.hours * H + 60 * int(branch == "ordered") and q.labor == p.labor - b.hours
        for current, previous, receives in [
            (q.inventory, p.inventory, mode == "private"),
            (stall, shop, mode != "private"),
        ]:
            assert current.get("wood", 0) == previous.get("wood", 0) - 2 * int(receives)
            assert current.get("boards", 0) == previous.get("boards", 0) + b.outputs["boards"] * int(
                receives
            )
        assert (q.coins > p.coins) == (mode == "paid")
        assert (n in after.economy.days_worked) == (mode == "paid")
        assert not after.economy.markets[p.town].fallback.get("second shift")
        received = [e for e in after.events if e.actor == n and e.kind == "market contribution"]
        assert len(received) == int(mode == "voluntary")
        if received:
            [supply] = received
            assert supply.changes == b.outputs
            assert q.routine.outcome in supply.causes
        assert db.replay(branch) == rev


@pytest.mark.parametrize("verb", ["work", "employment", "prepare"])
def test_a_prepared_batch_is_only_a_proposal(verb: str) -> None:
    w = opening()
    n = "Vera"
    boss = "Jon"
    owner = {"employment": boss, "work": SHOP, "prepare": n}[verb]
    accounts.endow(w, owner, 20, {"grain": 3, "fuel": 1})
    if verb == "employment":
        complete_activity(w, boss, "hire", "hearth", n, 8)
        w.at = DAY + 6 * H
    b = production.plan(w, n, "hearth", owner)
    assert b
    job = Task(
        actor=n, verb=verb, item="hearth", target=n if verb == "prepare" else "", batch=b, routine=True
    )
    if verb == "employment":
        job.target = b.employer = b.payer = boss
        b.wage = 8
        job.agreement = b.authority = w.economy.contracts[-1].source
    b.outputs["food"] = 200
    b.hours = 1
    before = accounts.totals(w)
    with pytest.raises(Invalid):
        clock.begin(w, job)
    assert not w.tasks and not w.economy.occupied and not w.economy.wages
    assert before == accounts.totals(w)
    w.check()


def test_suspended_payroll_and_revoked_voluntary_supply() -> None:
    w = opening()
    n = "Bess"
    clock.begin(w, Task(actor=n, verb="work", item="build"))
    clock.advance(w, H)
    hired = activities.stop(w, n, suspend=True)
    assert hired.batch
    committed = w.economy.hiring[SHOP].committed
    clock.begin(w, Task(actor=n, verb="work", item="gather", work_for="paid"))
    assert n not in w.tasks and w.at == H
    assert w.events[-1].kind == "blocked" and not w.economy.wages
    assert w.economy.hiring[SHOP].committed == committed
    activities.resume(w, n)
    clock.advance(w, w.tasks[n].due)
    assert w.economy.wages[n] == hired.batch.wage
    before = w.economy.stock[SHOP]["wood"]
    clock.begin(w, Task(actor=n, verb="work", item="build", work_for="voluntary"))
    activities.stop(w, n, suspend=True)
    complete_activity(w, "Mira", "reserve", "freeze payroll", units=1)
    with pytest.raises(Invalid, match="Permission"):
        activities.resume(w, n)
    assert w.economy.stock[SHOP]["wood"] == before
    w.check()
