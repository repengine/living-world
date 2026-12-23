"""Counterfactuals for the causal chain, and a small off-world transfer check."""

from pathlib import Path

import pytest

from living_world.domain import DAY, ROOT, Invalid
from living_world.societies.life import activities, assets, knowledge, material, people
from living_world.societies.life.contracts import Intention
from living_world.societies.life.engine import Clock
from living_world.societies.life.journal import Ledger, forbid
from living_world.societies.life.world import LifeRules, World, opening, rules_id
from living_world.societies.living.economy import transform
from living_world.societies.living.world import Contract, Person, title
from living_world.societies.model import Command, create
from living_world.societies.region.state import H, Resident, schedule


def test_maintenance_in_orbit_without_harbour_roles() -> None:
    station = create("station", 42)
    w = World(
        seed=42,
        rules=station.rules,
        config=LifeRules.model_validate_json((ROOT / "rules" / "life.json").read_bytes()),
        people={},
        sites={"Ring": "Horizon", "Lock": "Horizon"},
        stock={"Horizon": 0},
        offices={},
        goods={},
        weather={"Horizon": "fair"},
        outside=0,
    )
    w.edition = rules_id(w)
    w.jobs["tech"] = Contract(
        site="Lock", pay=0, craft="build", product="pump service", equipment="pump"
    )
    for n in ["Lin", "Kai"]:
        w.people[n] = Resident(
            age=32,
            work="tech",
            home="Ring",
            place="Lock",
            voice="careful",
            history="Joined in orbit",
            private="",
            ties={},
            birthplace="Horizon",
            residence="Horizon",
            vocation="tech",
            shift="Lock",
            habits=schedule("tech", 32),
            coins=0,
            food=0,
        )
        w.lives[n] = Person(values="crew", wish="secure habitat", self_image="technician", household="")
        w.beliefs[n] = []
        w.literacy[n] = ["common"]
        w.inventories[n] = {}
        people.enroll(w, n)
        assets.enroll(w, n)
    title(w, "pump", "Lin", "Lock", "machine", ["Lin", "Kai"])
    w.titles["pump"].condition = 30
    assets.construct(w, "pump", "Lin", "build")
    assert transform(w, "Lin", {}, {"parts": 2})
    assert assets.repair(w, "Lin", "pump")
    knowledge.write(w, "Lin", "Shift record", "pump", "Inspect the seal", public=True)
    knowledge.read(w, "Kai", "Shift record")
    assert "seal" in knowledge.context(w, "Kai")
    assert w.inventories["Lin"]["parts"] == 1 and w.events[-3].check
    w.check()


def test_loss_of_teacher_preserves_only_written_expertise() -> None:
    w = opening()
    teacher, reader = "Bess", "Orla"
    domain = "repair"
    method = next(iter(w.material.skills[teacher][domain].techniques))
    w.people[reader].place = w.people[teacher].place
    other = w.model_copy(deep=True)
    page = knowledge.write(w, teacher, "Yard notes", domain, method, public=True)
    assert page.technical
    for state in (w, other):
        state.people[teacher].alive = False
        material.death(state, teacher)
        assert not assets.knows(state, reader, domain, method)
    knowledge.read(w, reader, "Yard notes")
    assert assets.knows(w, reader, domain, method) and not assets.knows(other, reader, domain, method)
    with pytest.raises(Invalid):
        knowledge.read(other, reader, "Yard notes")


def test_giles_and_the_surviving_farm() -> None:
    w = opening()
    x = w.model_copy(deep=True)
    x.titles["Giles plot"].capacity = 3
    for state in (x, w):
        Clock(state, forbid).advance(2 * DAY)
        state.check()
    assert x.people["Giles"].coins > w.people["Giles"].coins
    assert x.people["Giles"].home == w.people["Giles"].home
    assert not x.social.turns and not w.social.turns


def test_regional_stress_is_controlled_and_reversible() -> None:
    normal = opening()
    other = opening()
    material.shock(other, "rebellion", 6)
    for state in (normal, other):
        Clock(state, forbid).advance(5 * DAY)
    assert other.material.arrears != normal.material.arrears
    assert other.cash() == normal.cash()
    assert not normal.material.effects


def test_stale_sites_and_paper_do_not_teleport() -> None:
    w = opening()
    a = Intention(kind="read", item="Missing", site="Slip house")
    activities.begin(w, "Bess", a, "knowledge")
    Clock(w, forbid).advance(H)
    assert any(x.actor == "Bess" and x.kind == "failed" for x in w.events)
    assert not w.beliefs["Bess"]


def test_player_time_and_earlier_branch_preserve_prior_facts(tmp_path: Path) -> None:
    a = Ledger(tmp_path)
    a.start("plain", opening())
    a.enter("plain", "writer", visitor="Joss")
    a.run("writer", Command(kind="action", text="Record cargo: salt"))
    a.run("writer", Command(kind="wait", until=H))
    a.fork("writer", "earlier", 1)
    a.run("earlier", Command(kind="action", text="Record cargo: flour"))
    a.run("earlier", Command(kind="wait", until=H))
    assert a.load("writer")[1].pages[-1].claim == "salt"
    assert a.load("earlier")[1].pages[-1].claim == "flour"
    assert a.replay("earlier") == 2
