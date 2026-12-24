"""Walk complete lives through the same command and persistence boundary as the browser."""

import json
from pathlib import Path

import pytest

from living_world.campaign import Command, Premise, Report, World
from living_world.campaign_clock import actor_view
from living_world.domain import Invalid
from living_world.game import play
from living_world.generation import compile_pack
from living_world.persistence import Store, unpack
from living_world.providers import Brain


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


def test_duel_recovery_and_new_trade(tmp_path: Path) -> None:
    life = Life(tmp_path, seed=0)
    line = life.act("fight", "Iria")
    assert "badly hurt" in line and "lasting impairment" in line
    earlier = life.branch
    life.branch = str(life.store.fork(earlier, 1)["branch"])
    life.view = life.store.view(life.branch)
    assert "healed stiffly" in life.act("wait 4 months")
    assert life.world.pc.wounds[0].severity == "permanent"
    life.act("work")
    life.audit()
    life.branch = earlier
    life.view = life.store.view(earlier)
    life.act("treat")
    life.act("wait 4 months")
    assert not life.world.pc.wounds
    life.act("wait 11 hours")
    wealth = life.world.pc.coins + life.world.people["Neris"].coins
    assert "lamp maker" in life.act("apprentice", "Neris")
    assert life.world.pc.skills["lamp maker"] == 1
    assert wealth == life.world.pc.coins + life.world.people["Neris"].coins
    assert "Neris" in life.world.pc.milestones[-1]
    assert "finish a shift" in life.act("work lamp maker")
    life.audit()


def test_market_crisis_and_apprentice(tmp_path: Path) -> None:
    life = Life(tmp_path, seed=1)
    life.act("go Anchor House")
    life.act("go Ropewalk")
    life.act("go Boat Yard")
    for _ in range(30):
        life.act("work")
        life.act("train")
        life.act("wait 8 hours")
    w = life.world
    assert w.day == 31 and w.pc.skills["Shipbuilding"] >= 2
    assert any("shipment has failed" in r.claim for r in w.news)
    assert w.prices["rent"] == 8 and w.prices["shift"] == 4
    assert w.pc.home != w.pc.place
    life.act("rent")
    assert life.world.pc.home == "Boat Yard"
    assert "4 shells" in life.act("work")
    assert life.world.pc.coins == w.pc.coins - 8 + 4
    life.audit()


def test_debts_and_estates(tmp_path: Path) -> None:
    from living_world.campaign import Turn
    from living_world.campaign_clock import death

    life = Life(tmp_path)
    assert "declines" in life.act("loan 3", "Iria")
    life.act("promise to return", "Iria")
    life.act("fulfill", "Iria")
    start = life.world
    life.act("loan 3", "Iria")
    w = life.world
    assert w.pc.debts == {"Iria": 3} and w.pc.coins == start.pc.coins + 3
    assert w.people["Iria"].coins == start.people["Iria"].coins - 3
    for text in ("loan 1", "loan 0", "loan 9", "loan -1"):
        with pytest.raises(Invalid):
            life.act(text, "Iria")
    death(w, Turn(), "Iria")
    assert w.pc.debts == {"Tovan": 3}
    w = life.world
    death(w, Turn(), w.player)
    assert not w.pc.debts and w.people["Iria"].coins == start.people["Iria"].coins
    life.act("repay", "Iria")
    assert life.world.pc.coins == start.pc.coins and not life.world.pc.debts
    with pytest.raises(Invalid):
        life.act("repay", "Iria")
    life.audit()


def test_directed_escape_and_quiet_conversation(tmp_path: Path) -> None:
    life = Life(tmp_path)
    life.act("I am captured.", mode="Direction")
    life.act("I escape to Anchor House.", mode="Direction")
    assert "Leto answers" in life.act("How have you been?", "Leto", "Dialogue")
    assert "action" not in life.world.streams
    life.audit()


def test_station_maintenance_case(tmp_path: Path) -> None:
    life = Life(tmp_path, station=True)
    d = life.world.dispute
    assert d and d.finding not in json.dumps(life.view)
    assert "bearing" in life.act("How are the repairs going?", "Kit", "Dialogue")
    life.act("send The pressure gauge is fine.", "Kit")
    life.act("intercept", "Kit")
    life.act("go Crew Mess")
    life.act("go Air Plant")
    with pytest.raises(Invalid):
        life.act("mediate")
    assert d.finding in life.act("power")
    start = life.world
    assert start.can_mediate()
    line = life.act("mediate")
    w = life.world
    assert "give up a paid shift" in line and w.pc.coins == start.pc.coins
    assert start.at + 8 * 3600 == w.at
    assert w.groups[d.opponent].supply == start.groups[d.opponent].supply - 1
    assert "shudders" not in w.places[w.pc.place].detail and "hum in unison" in line
    assert w.dispute and w.dispute.mediated and not w.can_mediate()
    with pytest.raises(Invalid):
        life.act("mediate")
    life.act("wait 1 month")
    assert "The pressure gauge is fine." not in actor_view(life.world, "Kit")
    life.audit()
