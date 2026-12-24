"""Boundary probes use real elapsed time, intermediate checkpoints and adjacent alternatives."""

from pathlib import Path

import pytest
from operations import complete_activity

from living_world.application.journal import Ledger
from living_world.domain import Invalid
from living_world.domain.state import DAY, Command, H, World
from living_world.settings.coast import opening
from living_world.simulation import kin, play, politics
from living_world.simulation.decisions import disabled


def act(w: World, text: str) -> None:
    play.step(w, Command(kind="action", text=text), disabled)


@pytest.mark.parametrize("hour", [0, 1, 12, 23])
def test_release_exactly_after_one_day(tmp_path: Path, hour: int) -> None:
    w = opening()
    w.at = hour * H
    incident = w.emit("Ada", "theft", "Ada witnessed the loss.")
    w.civic.suspicion["Ada"] = {"Ruan": incident}
    complete_activity(w, "Ada", "arrest", "", "Ruan", 1)
    deadline = w.at + DAY
    assert w.civic.imprisoned["Ruan"] == deadline
    db = Ledger(tmp_path)
    db.start("custody", w)
    _, before = db.run("custody", Command(kind="advance", until=deadline - 1))
    assert "Ruan" in before.civic.imprisoned
    _, after = Ledger(tmp_path).run("custody", Command(kind="advance", until=deadline))
    release = next(e for e in after.events if e.kind == "release")
    assert release.at == deadline and release.causes == [w.civic.adjudicated[incident]]
    assert "Ruan" not in after.civic.imprisoned and not after.civic.sentences
    assert db.replay("custody") == 2


def test_action_cannot_steal_a_combat_turn_or_force_a_blow(tmp_path: Path) -> None:
    ledger = Ledger(tmp_path)
    ledger.start("root", opening())
    ledger.enter("root", "fight", visitor="Kestrel")

    def turn(text: str, kind: str = "action") -> World:
        return ledger.run("fight", Command(kind=kind, text=text))[1]

    w = turn("threaten Ruan")
    assert w.at == 60
    w = turn("strike Ruan")
    assert w.at == 120 and next(e for e in w.events if e.kind == "blow").actor == "Kestrel"
    w = turn("strike Ruan")
    assert w.at == 132 and next(e for e in w.events if e.kind == "blow").actor == "Ruan"
    with pytest.raises(Invalid, match="pending"):
        turn("strike Ruan")
    w = turn("12s", "wait")
    assert w.at == 144 and next(e for e in w.events if e.kind == "blow").actor == "Kestrel"
    w = turn("yield")
    assert not w.civic.army and ledger.replay("fight") == 6
    w = turn("threaten Ruan")
    turn("stance", "watch")
    stopped = turn("strike Ruan")
    assert stopped.stopping and stopped.at == w.at and not any(e.kind == "blow" for e in stopped.events)
    assert stopped.civic.army and stopped.civic.army.due == w.at + 60
    turn("clear", "watch")
    w = turn("defend")
    assert w.civic.army and not w.civic.army.striker
    w = turn("1m", "wait")
    assert not any(e.actor == "Kestrel" and e.kind == "blow" for e in w.events)
    ledger.replay("fight")


@pytest.mark.parametrize("health", [6, 34, 35])
def test_lethal_damage_and_successor(tmp_path: Path, health: int) -> None:
    w = opening()
    w.people["Ruan"].health = health
    w.people["Ruan"].traits["risk"] = 100
    w.people["Kit"].skills["arms"] = 10
    politics.begin(w, "Kit", "Ruan", False)
    assert w.civic.army
    a = w.civic.army
    warning = w.emit("Kit", "blow", "Ruan could die from another blow.", audience=["Kit", "Ruan"])
    a.warned["Ruan"] = warning
    db = Ledger(tmp_path)
    db.start("root", w)
    db.enter("root", "duel", actor="Ruan")
    _, w = db.run("duel", Command(kind="wait", until=60))
    blow = next(e for e in w.events if e.kind == "blow")
    assert blow.check and blow.check.input["potential damage"] == 34
    assert blow.changes["health"] == -min(health, 34)
    assert w.people["Ruan"].health == max(0, health - 34)
    if health <= 34:
        assert not w.people["Ruan"].alive
        death = next(e for e in w.events if e.kind == "death")
        assert blow.number in death.causes
        kin.death(w, "Ruan", "wounds")
        assert w.counters["death"] == 1
        _, other = db.enter("duel", "after", actor="Bess")
        assert other.player == "Bess" and db.replay("after") == 1
    else:
        assert w.people["Ruan"].alive
    assert db.replay("duel") == 2


def test_warning_does_not_cross_confrontations() -> None:
    w = opening()
    play.enter(w, "Ruan", "")
    w.people["Ruan"].health = 5
    w.people["Kit"].skills["arms"] = 10
    politics.begin(w, "Kit", "Ruan", False)
    play.step(w, Command(kind="wait", until=60), disabled)
    assert w.people["Ruan"].health >= 1 and w.civic.army and "Ruan" in w.civic.army.warned
    act(w, "yield")
    politics.begin(w, "Kit", "Ruan", False)
    assert w.civic.army and not w.civic.army.warned
    play.step(w, Command(kind="wait", until=w.at + 60), disabled)
    assert w.people["Ruan"].health >= 1 and w.people["Ruan"].alive


def test_direct_joint_and_ordered_gathering_share_execution(tmp_path: Path) -> None:

    db = Ledger(tmp_path)
    w = opening()
    complete_activity(w, "Alys", "project", "gather", "Ruan", 1)
    complete_activity(w, "Ruan", "accept", "", "Alys", 1)
    agreement = w.society.offers[0]
    assert w.at == 600
    db.start("root", w)
    result = {}
    for branch in ("direct", "joint", "ordered"):
        db.enter("root", branch, actor="Alys")
        text = "work gather" if branch == "direct" else "contribute Ruan"
        if branch == "ordered":
            db.run(branch, Command(kind="order", text="in 1 minute, " + text))
            _, before = db.run(branch, Command(kind="wait", until=w.at + 60 + 2 * H - 1))
            assert before.tasks["Alys"].agreement == agreement.accepted
            assert before.people["Alys"].inventory == w.people["Alys"].inventory
            command = Command(kind="wait", until=w.at + 60 + 2 * H)
        else:
            command = Command(kind="action", text=text)
        rev, after = Ledger(tmp_path).run(branch, command)
        assert after.at == w.at + 2 * H + (60 if branch == "ordered" else 0)
        assert db.replay(branch) == rev
        p = after.people["Alys"]
        held = after.economy.stock[after.society.offers[0].store].get("food", 0)
        assert bool(held) == (branch != "direct")
        result[branch] = (p.labor, p.inventory | {"food": p.inventory["food"] + held})
        assert ("Alys" in after.society.offers[0].contributions) == (branch != "direct")
    assert result["direct"] == result["ordered"] == result["joint"]


def test_material_hold_interrupt_cancel_and_release(tmp_path: Path) -> None:
    from living_world.domain import accounts
    from living_world.domain.state import Task
    from living_world.simulation import activities, clock, production

    db = Ledger(tmp_path)
    w = opening()
    shop = "Greyhaven market"
    stock = w.economy.stock[shop]
    initial = accounts.totals(w)
    before = stock["wood"]
    db.start("root", w)
    db.enter("root", "shift", actor="Bess")
    db.run("shift", Command(kind="order", text="in 1m, work build"))
    _, partial = db.run("shift", Command(kind="wait", until=H + 60))
    assert accounts.totals(partial) == initial
    assert partial.economy.stock[shop]["wood"] == before - 2
    assert "Bess tools" in partial.economy.occupied and not partial.economy.work
    assert not production.plan(partial, "Bess", "build", shop)
    assert not partial.economy.days_worked
    db.fork("shift", "stop")
    _, cancelled = db.run("stop", Command(kind="action", text="cancel"))
    assert accounts.totals(cancelled) == initial and cancelled.economy.stock[shop]["wood"] == before
    # Other residents can be caring for their children in the meantime.
    retained = {key: owner for key, owner in partial.economy.occupied.items() if owner != "Bess"}
    assert (
        cancelled.tasks.keys() == partial.tasks.keys() - {"Bess"}
        and cancelled.economy.occupied == retained
    )
    assert cancelled.people["Bess"].labor == 7
    _, paused = Ledger(tmp_path).run("shift", Command(kind="action", text="interrupt"))
    assert paused.economy.occupied == retained and paused.people["Bess"].labor == 7
    assert paused.suspended["Bess"].due == 3 * H
    copy = paused.model_copy(deep=True)
    accounts.consume(copy, shop, "wood", before)
    with pytest.raises(Invalid, match="materials"):
        activities.resume(copy, "Bess")
    assert "Bess" in copy.suspended and copy.economy.occupied == retained
    revision, done = db.run("shift", Command(kind="action", text="resume"))
    assert done.people["Bess"].labor == 4 and done.economy.work["build"] == 4
    assert done.economy.stock[shop]["wood"] == before - 2 and done.at == 4 * H + 60
    assert db.replay("shift") == revision and db.replay("stop") == 1
    for cause in ("death", "arrest", "wear"):
        z = partial.model_copy(deep=True)
        if cause == "death":
            kin.death(z, "Bess", "wounds")
        elif cause == "arrest":
            politics.hold(z, "Bess", z.serial)
        else:
            z.economy.assets["Bess tools"].condition = 0
            clock.advance(z, z.tasks["Bess"].due)
            assert z.events[-1].kind == "blocked"
        assert (
            "Bess" not in z.tasks
            and "Bess" not in z.economy.occupied.values()
            and z.economy.stock[shop]["wood"] == before
        )
        if cause != "wear":
            assert z.economy.occupied == retained
        z.check()
    z = opening()
    a = z.people["Ruan"]
    a.skills["bake"] = 2
    z.people["Alys"].skills["bake"] = 2
    order = production.plan(z, "Ruan", "bake", shop)
    assert order and order.station == z.towns[0] + " bake"
    clock.begin(z, Task(actor="Ruan", verb="work", item="bake", batch=order, routine=True))
    assert not production.plan(z, "Alys", "bake", shop)
    z.check()


def test_changed_agreement_and_personal_water_timing() -> None:
    from living_world.domain.state import Task
    from living_world.simulation import appeals, clock

    w = opening()
    complete_activity(w, "Alys", "project", "gather", "Ruan", 1)
    complete_activity(w, "Ruan", "accept", "", "Alys", 1)
    t = Task(actor="Alys", verb="contribute", target="Ruan")
    clock.begin(w, t)
    from living_world.simulation.projects import settle

    old = w.society.offers.pop()
    settle(w, old)
    complete_activity(w, "Alys", "project", "gather", "Ruan", 1)
    complete_activity(w, "Ruan", "accept", "", "Alys", 1)
    clock.advance(w, t.due)
    assert w.society.offers[0].accepted != old.accepted and not w.society.offers[0].contributions
    assert not w.economy.work and any(
        e.actor == "Alys"
        and e.kind == "interruption"
        and t.cause in e.causes
        and old.accepted in e.causes
        and e.resolution
        and e.resolution.interrupted
        and e.resolution.elapsed == 0
        for e in w.events
    )
    w.check()
    for action in ["answer 1 water Ewan", "carry 1 water Ewan"]:
        w = opening()
        play.enter(w, "Mira", "")
        appeals.open_request(w, "Ewan", "water", 1, "Mira", submit=clock.begin)
        act(w, action)
        assert w.at == H and w.economy.jar["Ewan"] == 1 and w.people["Mira"].labor == 7


def test_turn_back_retraces_only_the_road_already_travelled(tmp_path: Path) -> None:
    db = Ledger(tmp_path)
    db.start("root", opening())
    db.enter("root", "road", visitor="Kestrel")
    db.run("road", Command(kind="order", text="in 30 minutes, work gather"))
    _, road = db.run("road", Command(kind="action", text="travel Alderwick"))
    assert road.at == H // 2 and road.travel["Kestrel"].started == 0
    rev, back = Ledger(tmp_path).run("road", Command(kind="action", text="turn back"))
    assert back.at == H and not back.travel
    returned = next(e for e in back.events if e.actor == "Kestrel" and e.kind == "returned")
    assert returned.resolution and returned.resolution.interrupted
    assert (
        returned.resolution.attempt == road.travel["Kestrel"].cause and returned.resolution.elapsed == H
    )
    assert back.people["Kestrel"].town == "Greyhaven" and db.replay("road") == rev


def test_midnight_preserves_partial_effort_and_does_not_extend_the_agreement() -> None:
    from living_world.domain.state import Task
    from living_world.simulation import clock

    w = opening()
    w.player = "Alys"
    complete_activity(w, "Alys", "project", "gather", "Ruan", 1)
    complete_activity(w, "Ruan", "accept", "", "Alys", 1)
    project = w.society.offers[0]
    w.at = project.due * DAY + 23 * H
    w.stopping = 0
    clock.begin(w, Task(actor="Alys", verb="contribute", target="Ruan"))
    clock.advance(w, (project.due + 1) * DAY)
    assert "Before midnight" in w.stop_reason and w.tasks["Alys"].verb == "contribute"
    play.step(w, Command(kind="wait", until=(project.due + 1) * DAY), disabled)
    assert w.at == (project.due + 1) * DAY
    assert project not in w.society.offers and not project.contributions
    assert "Alys" not in w.tasks and "Alys" not in w.suspended
    ended = next(e for e in w.events if e.kind == "interruption" and project.accepted in e.causes)
    assert ended.at == w.at and ended.resolution and ended.resolution.elapsed == H
    assert ended.resolution.interrupted and not ended.resolution.completed
    assert project.store not in w.economy.stock
    restored = World.model_validate_json(w.model_dump_json())
    for branch in (w, restored):
        prior = branch.people["Alys"].labor
        branch.stopping = 0
        clock.advance(branch, branch.at + H)
        assert branch.people["Alys"].labor == prior
        assert not any(e.actor == "Alys" and e.kind == "blocked" for e in branch.events)
        assert not any(e.actor == "Alys" and e.kind == "work" for e in branch.events)
        branch.check()
    assert restored.model_dump() == w.model_dump()


def test_finish_a_shift_after_a_watch_without_waiting_an_extra_hour(tmp_path: Path) -> None:
    from living_world.domain.state import Task
    from living_world.simulation import clock

    db = Ledger(tmp_path)
    w = opening()
    play.enter(w, "Alys", "")
    with pytest.raises(Invalid):
        play.prepare(w, Command(kind="wait", text="until free"))
    clock.begin(w, Task(actor="Alys", verb="work", item="gather"))
    clock.advance(w, H + 15)
    db.start("shift", w)
    _, w = db.run("shift", Command(kind="wait", text="until free"))
    assert w.at == 2 * H and "Alys" not in w.tasks and w.people["Alys"].practice["gather"].count == 1
    assert db.replay("shift")
