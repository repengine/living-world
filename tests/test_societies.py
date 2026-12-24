from pathlib import Path

import pytest

from living_world.domain import DAY, Invalid
from living_world.domain.inference import Unavailable
from living_world.persistence import Conflict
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
    assert w.at == 365 * DAY and all(a.reviews >= 26 and a.alive for a in w.people.values())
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


def test_household_care_respects_agency() -> None:
    w = create()
    e = Round(w, fixture)
    w.player = "Ewan"
    w.people["Ewan"].food = 50
    w.people["Iona"].food = 20
    w.people["Effie"].food = 0
    w.people["Effie"].coins = 0
    w.at = DAY
    e.physical(0)
    assert w.people["Ewan"].food == 49
    assert w.people["Effie"].hungry_days == 0
    assert any(x.actor == "Iona" and "Effie" in x.audience and x.kind == "care" for x in e.events)


def test_deadline_and_subscription() -> None:
    from living_world.societies.engine import review_in

    w = create()
    a = w.people["Ewan"]
    p = Proposal(intent="Work", hours=4, routine=True, wake_on=["import"])
    assert review_in(a, p) == 14 * DAY
    assert review_in(a, p.model_copy(update={"deadline": "Tide in four hours"})) == 4 * 3600
    e = Round(w, fixture)
    e.resolve({"Ewan": p})
    e.emit("Supply", "import", "A cargo arrived.", ["Ewan"])
    assert a.next_at == 600


def test_seller_precedence_and_inheritance() -> None:
    w = create()
    e = Round(w, fixture)
    bids = {
        "Nell": Proposal(intent="bid", item="handcart", price=5),
        "Mira": Proposal(intent="withdraw", item="handcart"),
    }
    e.resolve(bids)
    assert not w.offers and w.assets["handcart"] == "Mira"
    e.resolve({"Nell": bids["Nell"]})
    assert w.people["Nell"].coins == 12
    e.resolve({"Mira": Proposal(intent="offer", item="handcart", price=6)})
    assert w.offers["handcart"] == 6
    e.death("Mira")
    assert not w.offers and w.assets["handcart"] == "Luz"
    assert w.people["Luz"].coins == 24
    with pytest.raises(Invalid):
        e.resolve({"Mira": bids["Mira"]})


def test_protected_decisions(tmp_path: Path) -> None:
    w = create()
    w.player = "Kit"
    e = Round(w, fixture)
    for c in [
        Command(kind="say", target="Mira", text="Hello"),
        Command(kind="action"),
        Command(kind="enter", actor="Mira"),
    ]:
        with pytest.raises(Invalid):
            e.step(c)
    with pytest.raises(Invalid):
        e.emit("Kit", "report", "test", ["Kit"], [999])
    a = Archive(tmp_path)
    a.start("s", create())
    with pytest.raises(Invalid):
        a.run("s", Command(kind="delay"))
    with pytest.raises(Invalid):
        a.run("s")
    with pytest.raises(Invalid):
        a.run("s", Command(kind="advance"))
    with pytest.raises(Invalid):
        a.load("s", 5)


def test_dissent_and_authorized_grant() -> None:
    w = create()
    w.at = DAY

    def vote(t: Task) -> Proposal:
        if t.role == "Faction":
            return Proposal(intent="Aid", give=5, target="Ada")
        return Proposal(intent="Vote", vote=t.actor != "Mira")

    e = Round(w, vote)
    e.bodies()
    assert w.groups["Council"].funds == 15 and w.people["Ada"].coins == 17
    assert "4/5" in w.groups["Council"].minutes[-1]
