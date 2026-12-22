from pathlib import Path

import pytest

from living_world.domain import DAY, Invalid
from living_world.persistence import Conflict
from living_world.providers import Unavailable
from living_world.societies.archive import Archive
from living_world.societies.engine import Round
from living_world.societies.minds import Task, fixture, perspective
from living_world.societies.model import Command, Proposal, Ruling, create


def test_society_year(tmp_path: Path) -> None:
    db = Archive(tmp_path)
    w = create()
    assert len(w.people) == 30 and not w.player
    db.start("grey", w)
    rev, w = db.run("grey", Command(kind="advance", until=90 * DAY))
    db.fork("grey", "crisis", rev)
    db.run("crisis", Command(kind="delay"))
    _, crisis = db.run("crisis", Command(kind="advance", until=150 * DAY))
    _, base = db.run("grey", Command(kind="advance", until=150 * DAY))
    assert crisis.stock < base.stock
    rev, w = db.run("grey", Command(kind="advance", until=365 * DAY))
    assert w.at == 365 * DAY and all(a.reviews >= 26 for a in w.people.values())
    assert db.replay("grey") == rev
    assert w.people["Ewan"].debts == {}
    assert db.load("grey", 0)[1].at == 0


@pytest.mark.parametrize("scenario", ["town", "station"])
def test_other(tmp_path: Path, scenario: str) -> None:
    a = Archive(tmp_path)
    w = create(scenario)
    assert len(w.people) == (100 if scenario == "town" else 30)
    a.start("alt", w)
    a.fork("alt", "single")
    rev, x = a.run("alt", Command(kind="advance", until=30 * DAY))
    for i in range(30):
        _, y = a.run("single", Command(kind="advance", until=(i + 1) * DAY), workers=1)
    assert x == y and a.replay("alt") == rev


def test_perspective_and_actions() -> None:
    w = create()
    e = Round(w, fixture)
    assert w.people["Ewan"].private not in perspective(w, "Bess")
    e.resolve({"Ewan": Proposal(intent="Speak", speech="I saw a whale", target="Bess")})
    assert "whale" not in perspective(w, "Bess")
    w.at = 21600
    e.physical(0)
    assert "whale" in perspective(w, "Bess") and "whale" not in perspective(w, "Cato")
    e.resolve({"Ewan": Proposal(intent="Go", travel="Yard")})
    w.at += 1800
    e.physical(21600)
    e.resolve(
        {
            "Ewan": Proposal(
                intent="Thank", target="Bess", give=2, promise="Repair it", reflection="grateful"
            )
        }
    )
    assert w.people["Bess"].coins == 14 and w.people["Ewan"].promises["Bess"] == "Repair it"
    e.resolve({"Ewan": Proposal(intent="Risk", target="Bess", give=100)})
    assert e.events[-1].kind == "blocked"
    e.resolve({"Bess": Proposal(intent="risk a trial")})
    assert e.events[-1].check and e.events[-1].check.input["rank"] == 4
    e.resolve({"Bess": Proposal(intent="invent a jig")})
    assert w.facts[str(w.serial)]
    e.resolve({"Pip": Proposal(intent="Run", travel="Yard")})
    assert e.events[-1].kind == "blocked"


def test_recovery(tmp_path: Path) -> None:
    a = Archive(tmp_path)
    w = create()
    w.people["Iona"].next_at = 0
    a.start("a", w)
    calls = []

    def interrupted(t: Task) -> Proposal | Ruling:
        calls.append(t.actor)
        if t.actor == "Ewan":
            a.pause("a")
        return fixture(t)

    with pytest.raises(Unavailable):
        a.run("a", Command(kind="advance", until=1), ask=interrupted, workers=1)
    assert calls == ["Ewan"]
    with pytest.raises(Conflict):
        a.run("a", Command(kind="advance", until=2))
    rev, _ = a.run("a", ask=interrupted)
    assert calls == ["Ewan", "Iona"] and a.replay("a") == rev
    with pytest.raises(Conflict):
        a.run("a", expected=0)
    with a.connect() as db:
        db.execute("UPDATE frames SET replies='{}' WHERE rev=1")
    with pytest.raises(Invalid):
        a.replay("a")


def test_player(tmp_path: Path) -> None:
    a = Archive(tmp_path)
    a.start("a", create())
    for actor in ("Ewan", "Visitor"):
        a.fork("a", actor)
        _, w = a.run(actor, Command(kind="enter", actor=actor))
        assert w.player == actor
        a.run(actor, Command(kind="inquiry"))
        a.run(actor, Command(kind="direction", text="A gust lifts the curtain."))
        if actor == "Ewan":
            a.run(actor, Command(kind="say", target="Iona", text="Morning"))
            a.run(actor, Command(kind="wait", until=3600))
        rev, w = a.run(actor, Command(kind="action", text="Draw a map"))
        assert w.people[actor].reviews == 0 and a.replay(actor) == rev
    assert not a.load("a")[1].player


def test_exchange_life_and_death() -> None:
    w = create()
    e = Round(w, fixture)
    offer = Proposal(intent="Bid", item="handcart", price=4)
    e.resolve({"Nell": offer, "Cato": offer})
    buyer = w.assets["handcart"]
    assert buyer in {"Nell", "Cato"} and w.people[buyer].coins == 8 and w.people["Mira"].coins == 16
    assert sum(x.coins for x in w.people.values()) == 360
    e.resolve({"Bess": Proposal(intent="Share", target="Bran", share=4)})
    assert w.people["Bran"].food == 14
    e.resolve(
        {
            "Bess": Proposal(intent="family", target="Corin", bond="family"),
            "Corin": Proposal(intent="family", target="Bess", bond="family"),
        }
    )
    w.at = w.births["Bess"]
    e.physical(w.at)
    assert len(w.people) == 31
    w.people["Ewan"].food = 0
    w.people["Ewan"].coins = 0
    w.people["Ewan"].busy = w.at + 7 * DAY
    for _ in range(6):
        w.at += DAY
        e.physical(w.at - DAY)
    assert not w.people["Ewan"].alive and not w.people["Iona"].partner
    w.check()
