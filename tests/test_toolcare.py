"""Equipment work must name who supplies and pays for the selected material."""

from pathlib import Path

import pytest

from living_world.application.journal import Ledger
from living_world.domain import Invalid, accounts
from living_world.domain.state import Command, H, Task, World
from living_world.settings.coast import opening
from living_world.simulation import activities, clock, livelihoods


def damaged(n: str, retail: bool) -> World:
    w = opening()
    w.economy.assets[w.economy.tools[n]].condition = 0
    if not retail:
        accounts.endow(w, n, 0, {"parts": 1})
    return w


@pytest.mark.parametrize("n,retail", [("Ruan", True), ("Jon", False)])
def test_supply_and_occupation_are_independent_of_who_requested_the_work(
    tmp_path: Path, n: str, retail: bool
) -> None:
    w = damaged(n, retail)
    tool = w.economy.tools[n]
    words = "repair " + tool + (" with market supplies" if retail else "")
    db = Ledger(tmp_path)
    db.start("shop", w)
    assert livelihoods.arrange_repair(w, n, submit=clock.begin)
    task = w.tasks[n]
    duration = task.due
    assert duration == (3 if retail else 2) * H
    assert bool(task.quote) == retail
    clock.advance(w, duration)
    w.check()
    for mode in ("order", "action"):
        db.enter("shop", mode, actor=n)
        if mode == "order":
            db.run(mode, Command(kind="order", text="in 1 minute, " + words))
            _, pending = db.run(mode, Command(kind="wait", until=duration + 59))
            t = pending.tasks[n]
            assert t.batch == task.batch and t.quote == task.quote and t.holds == task.holds
            assert pending.economy.occupied[tool] == n
            assert pending.economy.assets[tool].condition == 0
            rev, after = db.run(mode, Command(kind="wait", until=duration + 60))
        else:
            rev, after = db.run(mode, Command(kind="action", text=words))
        a, b = after.people[n], w.people[n]
        assert a.labor == b.labor and a.coins == b.coins and a.inventory == b.inventory
        assert a.inventory["scrap"] == 1
        assert after.economy.assets[tool].condition == w.economy.assets[tool].condition > 0
        entries = db.history(mode, viewer=n)
        [outcome] = [
            e.resolution for e in entries if e.resolution and e.resolution.operation == "repair"
        ]
        [done] = [e for e in entries if e.kind == "repair"]
        assert done.number in outcome.results and outcome.elapsed == duration and outcome.completed
        sales = [e for e in entries if e.kind == "purchase"]
        assert len(sales) == int(retail)
        if sales:
            assert sales[0].number in done.causes and sales[0].changes["parts"] == 1
            assert after.economy.markets[a.town].receipts[-1].event == sales[0].number
        assert db.replay(mode) == rev


def test_a_routine_flag_cannot_authorize_payment_or_change_the_selected_stock() -> None:
    n = "Jon"
    w = damaged(n, True)
    tool = w.economy.tools[n]
    with pytest.raises(Invalid, match="Missing parts"):
        clock.begin(w, Task(actor=n, verb="repair", item=tool, routine=True))
    t = Task(actor=n, verb="repair", item=tool, materials="market")
    cash = w.people[n].coins
    clock.begin(w, t)
    assert t.quote
    price = t.quote.price
    clock.advance(w, H)
    activities.stop(w, n, suspend=True)
    assert w.people[n].coins == cash and not w.economy.assets[tool].condition
    accounts.endow(w, n, 0, {"parts": 1})
    m = w.economy.markets[w.people[n].town]
    m.prices["parts"] += 1
    revived = World.model_validate_json(w.model_dump_json())
    pending = activities.resume(revived, n)
    assert pending.quote == t.quote and revived.people[n].coins == cash - price
    clock.advance(revived, pending.due)
    assert revived.people[n].inventory["parts"] == 1 and revived.people[n].coins == cash - price
    assert revived.economy.markets[w.people[n].town].traded["parts"] == 1
    revived.check()
    m.suspended = True
    with pytest.raises(Invalid):
        activities.resume(w, n)
    assert w.people[n].coins == cash and not w.economy.assets[tool].condition
    w.check()
