"""Title to a tool, its custodian and the location where it can be used may differ."""

from pathlib import Path

import pytest

from living_world.application.journal import Ledger
from living_world.domain import accounts
from living_world.domain.state import Command, H, Invalid, Task
from living_world.research.interventions import readiness
from living_world.settings.coast import opening
from living_world.simulation import clock, play


@pytest.mark.parametrize("ordered", [False, True])
@pytest.mark.parametrize(
    ("worker", "skill", "site", "fixed", "minutes", "wage"),
    [
        ("Bess", "build", "Yard", True, 270, 5),
        ("Ewan", "fish", "Harbor", False, 275, 7),
    ],
)
def test_authorization_work_and_payment_happen_at_their_own_sites(
    tmp_path: Path,
    ordered: bool,
    worker: str,
    skill: str,
    site: str,
    fixed: bool,
    minutes: int,
    wage: int,
) -> None:
    w = opening(layout="districts")
    equipment = w.economy.tools[worker]
    tool = w.economy.assets[equipment]
    if fixed:
        tool.site = site
    db = Ledger(tmp_path)
    db.start("base", w)
    _, start = db.enter("base", "shift", actor=worker)
    assert equipment in play.inquiry(start, "my tools")
    words = "travel for work paid " + skill
    duration = (minutes + int(ordered)) * 60
    if ordered:
        db.run("shift", Command(kind="order", text="in 1 minute, " + words))
        _, last = db.run("shift", Command(kind="wait", until=duration - 1))
        assert last.economy.assets[equipment].condition == tool.condition - 1
        assert worker in last.economy.loads and not last.economy.wages.get(worker)
        rev, end = db.run("shift", Command(kind="wait", until=duration))
    else:
        rev, end = db.run("shift", Command(kind="action", text=words))
    assert end.at == duration and end.economy.wages[worker] == wage
    assert end.economy.assets[equipment].condition == tool.condition - 1
    assert (equipment in play.inquiry(end, "my tools")) is not fixed
    assert end.people[worker].site == "Market" and worker not in end.economy.loads
    events = [
        e
        for e in db.history("shift", viewer=worker)
        if e.actor == worker and e.kind in {"work order", "work", "load delivered", "wage"}
    ]
    assert [(e.kind, e.site) for e in events] == [
        ("work order", "Market"),
        ("work", site),
        ("load delivered", "Market"),
        ("wage", "Market"),
    ]
    assert events[1].resolution and events[1].resolution.elapsed == 4 * H
    assert events[3].at == duration and events[2].at == duration
    assert Ledger(tmp_path).replay("shift") == rev


@pytest.mark.parametrize("leave", [False, True])
def test_a_carrier_must_be_present_for_the_patch(leave: bool) -> None:
    w = opening()
    tool = w.economy.assets["Dain tools"]
    tool.condition = 0

    def offer() -> Task:
        return Task(actor="Jon", verb="salvage", item="Jon plough", target="Dain tools")

    w.people["Dain"].site = "Inn"
    with pytest.raises(Invalid, match="permission"):
        clock.begin(w, offer())
    w.people["Dain"].site = "Square"
    clock.begin(w, offer())
    clock.advance(w, 3 * H - 61)
    assert "Dain" not in w.tasks and not tool.condition
    if leave:
        clock.begin(w, Task(actor="Dain", verb="move", item="Inn"))
    clock.advance(w, 3 * H - 60)
    if leave:
        assert "Jon" not in w.tasks
    else:
        assert w.tasks["Dain"].attending == "salvage"
    clock.advance(w, 3 * H)
    assert not w.economy.occupied
    assert bool(w.economy.assets["Jon plough"].original) is leave
    assert bool(tool.condition) is not leave
    w.check()


@pytest.mark.parametrize("withdraw", [True, False])
def test_a_fixed_tool_requires_permission_but_no_carrier(withdraw: bool) -> None:
    w = opening()
    tool = w.economy.assets["Dain tools"]
    tool.condition = 0
    tool.site = "Square"
    w.people["Dain"].site = "Inn"
    clock.begin(w, Task(actor="Jon", verb="salvage", item="Jon plough", target="Dain tools"))
    assert not w.tasks["Jon"].roles
    clock.advance(w, 3 * H - 1)
    w.economy.donate["Dain"] = not withdraw
    clock.advance(w, 3 * H)
    assert bool(w.economy.assets["Jon plough"].original) is withdraw
    assert bool(tool.condition) is not withdraw
    w.check()


@pytest.mark.parametrize("who,method", [("Ewan", "travel Alderwick"), ("Jon", "leave 2")])
@pytest.mark.parametrize("fixed,spare", [(True, 0), (False, 0), (False, 1)])
def test_passage_across_either_boundary_includes_all_carried_equipment(
    tmp_path: Path, who: str, method: str, fixed: bool, spare: int
) -> None:
    w = opening()
    name = w.economy.tools[who]
    if fixed:
        w.economy.assets[name].site = w.people[who].site
    goods = sum(w.people[who].inventory.values())
    accounts.endow(w, who, 0, {"grain": 12 - spare - goods})
    db = Ledger(tmp_path)
    db.start("origin", w)
    _, before = db.enter("origin", "pack", actor=who)
    status, _ = readiness(before, who, method)
    if not fixed and not spare:
        assert status == "unavailable"
        with pytest.raises(Invalid, match="carried tools"):
            db.run("pack", Command(kind="action", text=method))
        return
    assert status == "ready"
    rev, after = db.run("pack", Command(kind="action", text=method))
    assert after.people[who].inventory["food"] == w.people[who].inventory["food"] - 1
    if method.startswith("travel"):
        assert after.people[who].town == "Alderwick"
        assert after.economy.assets[name].town == ("Greyhaven" if fixed else "Alderwick")
        assert (name in play.inquiry(after, "my tools")) is not fixed
    else:
        assert after.people[who].away and name not in play.inquiry(after, "my tools")
    assert Ledger(tmp_path).replay("pack") == rev
