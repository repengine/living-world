"""Boundary probes use real elapsed time, intermediate checkpoints and adjacent alternatives."""

from pathlib import Path

import pytest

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
    politics.perform(w, "Ada", "arrest", "", "Ruan", 1)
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
