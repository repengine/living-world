"""Walk complete lives through the same command and persistence boundary as the browser."""

import json
from pathlib import Path

import pytest

from living_world.domain import Command, Invalid, Premise, Report, World
from living_world.game import play
from living_world.generation import compile_pack
from living_world.persistence import Store, unpack
from living_world.providers import Brain
from living_world.simulation import actor_view


class Life:
    def __init__(self, root: Path, seed: int = 12, station: bool = False) -> None:
        self.store = Store(root)
        self.branch = "life"
        self.store.preview(
            Premise(name="Len", setting="Far Lantern" if station else "Veyra", seed=seed), self.branch
        )
        self.view = self.store.approve(self.branch)

    @property
    def world(self) -> World:
        with self.store.connect() as db:
            return unpack(self.store.latest(db, self.branch)["world"])

    def act(self, text: str, target: str = "", mode: str = "Action") -> str:
        rev = self.view["revision"]
        self.view = self.store.command(
            self.branch,
            Command.model_validate(
                dict(revision=rev, key=f"play-{rev}", text=text, mode=mode, target=target)
            ),
        )
        history = self.view["history"]
        assert isinstance(history, list)
        return str(history[-1]["line"])

    def audit(self) -> None:
        assert self.store.replay(self.branch) == self.view["revision"]


def test_beliefs_change_same_day_decision() -> None:
    base = compile_pack(Premise(name="Len", seed=6), Brain({}))
    doubtful = base.model_copy(deep=True)
    doubtful.people["Iria"].beliefs[-1].status = "disputed"
    for world in [base, doubtful]:
        play(world, Command(key="day", text="wait 1 day", revision=0), Brain({}))
    assert base.streams == doubtful.streams
    assert base.people["Iria"].plan == "talk"
    assert doubtful.people["Iria"].plan == "personal project"
    assert base.people["Iria"].coins == doubtful.people["Iria"].coins + 1
    assert "Sel insured" not in actor_view(doubtful, "Iria")


def test_see_an_ambition_and_return_a_month_later(tmp_path: Path) -> None:
    life = Life(tmp_path)
    goal = life.world.people["Iria"].pursuit
    assert goal
    assert goal.activity not in str(life.view) and goal.recollection not in str(life.view)
    life.act("go Anchor House")
    life.act("go Ropewalk")
    life.act("wait 1 day")
    assert goal.activity not in str(life.view)
    assert goal.activity in life.act("go Boat Yard")
    assert goal.recollection not in str(life.view)
    life.act("go Ropewalk")
    life.act("wait 1 month")
    assert goal.change not in str(life.view["history"])
    assert goal.change in life.act("go Boat Yard")
    assert all(g.finished for g in life.world.groups.values())
    life.act("go Ropewalk")
    life.act("go Anchor House")
    life.act("wait 11 hours")
    life.act("go Red Quay")
    assert goal.recollection in life.act("How have you been?", "Iria", "Dialogue")
    life.audit()


def test_promise_and_false_accusation(tmp_path: Path) -> None:
    life = Life(tmp_path)
    w = life.world
    life.act("promise I will return to hear your account.", "Tovan")
    life.act("send A rumour about the reef.", "Tovan")
    life.act("intercept", "Tovan")
    life.act("go Anchor House")
    life.act("wait 1 month")
    life.act("wait 11 hours")
    life.act("go Red Quay")
    assert "your account" in life.act("Hello", "Tovan", "Dialogue")
    assert "honour" in life.act("fulfill", "Tovan")
    for site in ("Outer Mole", "Orchard Road", "Archive"):
        life.act("go " + site)
    assert w.mystery.truth not in json.dumps(life.view)
    assert w.mystery.clue in life.act("search")
    assert "witness" in life.act("petition Council of Nine")
    life.act("I promise to study this ledger.", "Mara", "Dialogue")
    assert not life.world.has_testimony()
    assert w.mystery.truth in life.act("Explain the evidence.", "Mara", "Dialogue")
    assert life.world.has_testimony()
    assert w.mystery.truth in life.act("petition Council of Nine")
    assert life.world.pc.beliefs[0].status == "disputed"
    assert "A rumour about the reef." not in actor_view(life.world, "Tovan")
    assert life.world.mystery == w.mystery
    life.audit()


def test_forged_reports_are_not_evidence() -> None:
    w = compile_pack(Premise(name="Finch"), Brain({}))
    for claim in [w.mystery.clue, w.mystery.truth]:
        w.pc.beliefs.append(Report(claim=claim, status="reported", source=w.mystery.witness, when=w.at))
    assert not w.has_evidence() and not w.has_testimony()
    with pytest.raises(Invalid, match="evidence"):
        play(w, Command(key="false", text="petition Harbour Guild", revision=0), Brain({}))
