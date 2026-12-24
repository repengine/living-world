"""Counterexamples from the first Greyhaven run and controlled alternatives."""

import json
from collections import Counter
from pathlib import Path

import pytest

from living_world.domain import DAY, Invalid, digest
from living_world.domain.inference import Unavailable
from living_world.societies.minds import Task
from living_world.societies.model import Command, create
from living_world.societies.region.engine import Regional, Session
from living_world.societies.region.state import COAST, TOWN, Choice, Finding, H, build
from living_world.societies.region.views import Packet, offline, perspective, present, referee, safe


def advance(s: Session, until: int) -> None:
    while s.w.at < until:
        s.step(Command(kind="advance", until=until))


def test_calendar() -> None:
    w = build()
    old = create()
    assert len(w.people) == 60 and len(build(both=False).people) == 30
    for n, p in old.people.items():
        q = w.people[n]
        assert p.ties.items() <= q.ties.items() and p.private == q.private and p.history == q.history
    s = Session(w)
    advance(s, 4 * H)
    assert [n for n, p in w.people.items() if p.current != "sleep"] == ["Nico", "Jori"]
    assert w.consumption == 0 and not any(p.reviews for p in w.people.values())
    advance(s, DAY)
    assert w.production and w.consumption == 180
    assert sum(p.reviews for p in w.people.values()) == 11
    assert len([k for k, p in w.people.items() if p.birthplace == TOWN]) == 30
    advance(s, 45 * DAY)
    assert not any(p.shortfalls for p in w.people.values())
    assert all(p.reviews and p.tools > 0 for p in w.people.values())
    assert {"maintenance", "trade", "output", "supplies", "weather", "allowance"} <= {
        e.kind for e in s.events
    }
    w.people["Jon"].food += 1
    with pytest.raises(Invalid):
        w.check()


def test_shift_requires_two_actors_and_later_work() -> None:
    w = build()
    s = Session(w)
    kit, ewan = w.people["Kit"], w.people["Ewan"]
    request = Choice(
        intent="Seek apprenticeship",
        act="ask",
        target="Ewan",
        speech="Can I try a shift?",
        promise="Work the extra shift",
    )
    s.choose("Kit", request)
    s.mail()
    assert "Kit" not in ewan.promises and "Ewan" not in kit.promises
    assert "shift" not in perspective(w, "Effie")
    assert not s.send("Kit", request, 0)
    s.choose(
        "Ewan",
        Choice(
            intent="Consider",
            act="reply",
            response="accept",
            promise="Inquire at the yard",
            speech="Yes, one shift.",
        ),
    )
    assert kit.promises == {"Bess": "Ask about a trial shift", "Ewan": "Work the extra shift"}
    assert ewan.promises["Kit"] == "Inquire at the yard"
    claim = Choice(
        intent="Report my work", act="fulfill", target="Ewan", speech="I finished the shift."
    )
    assert not s.interact("Kit", claim, 0)
    s.output("Kit", 0)
    assert s.interact("Kit", claim, 0)
    s.mail()
    assert s.reply(
        "Ewan", Choice(intent="Verify", act="reply", response="accept", speech="That counts."), 0
    )
    assert "Ewan" not in kit.promises and kit.fulfilled
    w.check()


@pytest.mark.parametrize(("person", "other"), [("Orla", "Iona"), ("Cato", "Mira")])
def test_absent_or_unwilling(person: str, other: str) -> None:
    w = build()
    s = Session(w)
    p = w.people[person]
    p.ties[other] = "neighbor"
    s.choose(person, Choice(intent="Ask", act="ask", target=other, speech="Help me read this?"))
    s.mail()
    if person == "Orla":
        assert w.letters[0].status == "sent"
    w.at = H
    s.mail()
    s.choose(other, Choice(intent="Decline", act="reply", response="decline", speech="Too busy."))
    assert not w.people[other].promises and not w.facts.get(p.place + "/terms")
    assert w.letters[0].status == "declined"
    assert not any(e.check for e in s.events)
    assert not safe(w, Finding(ordinary=other + " agrees to read the terms."))


def test_order_vote_transfer() -> None:
    w = build()
    s = Session(w)
    motion = Choice(act="propose", intent="Grain fees", speech="Two coins", office="Council", price=2)
    assert not s.authority("Yves", motion, 0)
    s.choose("Ada", motion)
    w.at = H
    s.mail()
    g = w.offices["Council"]
    assert len(w.letters) == 4
    for n, value in (("Bess", False), ("Mira", True), ("Jon", True)):
        assert not g.fee
        s.choose(n, Choice(act="ballot", intent="Vote", vote=value))
    assert g.fee == 2 and g.policy == "Two coins"
    assert "False" not in perspective(w, "Mira")
    c = Choice(act="delegate", intent="Appoint", office="Garrison", target="Levin", item="spend")
    assert not s.authority("Nico", c, 0)
    assert s.authority("Maud", c, 0)
    pay = Choice(act="pay", intent="Wages", target="Nico", give=2, office="Garrison")
    assert not s.interact("Wren", pay, 0)
    assert s.interact("Levin", pay, 0)
    order = Choice(
        act="order",
        intent="Seek help",
        target="Kit",
        office="Boats household",
        speech="Fetch the nets.",
    )
    assert s.authority("Ewan", order, 0)
    s.mail()
    s.choose(
        "Kit", Choice(act="reply", intent="Bargain", response="counter", speech="Only after class.")
    )
    assert w.letters[-1].recipient == "Ewan"
    w.at = 4 * DAY
    s.mail()
    assert not w.letters and not w.people["Kit"].promises.get("Ewan")
    w.check()


def test_assets() -> None:
    w = build()
    s = Session(w)
    a = w.goods["handcart"]
    c = Choice(act="offer", intent="Cart", target="Cato", price=4, item="handcart", speech="Want it?")
    assert "Mira" in json.loads(perspective(w, "Yves"))["property_at_hand"]["handcart"]["owner"]
    assert not s.interact("Yves", c, 0)
    assert s.interact("Mira", c, 0)
    s.mail()
    assert a.owner == "Mira"
    s.choose("Cato", Choice(act="reply", intent="Buy", response="accept"))
    assert a.owner == a.keeper == "Cato"
    assert w.people["Cato"].coins == 8
    w.people["Mira"].place = "Boats"
    s.choose("Ewan", Choice(act="pay", intent="Pay arrears", target="Mira", give=4, share=1))
    assert w.people["Ewan"].debts["Mira"] == 2
    w.check()


def test_roof_timing_interruption_and_false_belief() -> None:
    w = build()
    s = Session(w)
    f = w.people["Fara"]
    s.see("Fara")
    f.place = "Yard"
    p = w.people["Anya"]
    w.at = 3 * H + 3000
    w.next_tick = 4 * H
    c = Choice(act="repair", intent="Patch the leak")
    assert s.start("Anya", c, 0)
    assert p.materials == 1
    advance(s, 4 * H)
    assert "leaking" in w.facts["Inn/roof"].value
    assert s.pause("Anya", "pause")
    advance(s, 5 * H)
    assert s.pause("Anya", "resume")
    advance(s, 5 * H + 2999)
    assert p.task and not p.conditions
    advance(s, 5 * H + 3000)
    assert w.facts["Inn/roof"].since == 5 * H + 3000 and not p.task
    assert "leak" in f.private and "patched" not in perspective(w, "Fara")
    f.place = "Inn"
    s.see("Fara")
    assert not f.plan and not f.private and "patched" in perspective(w, "Fara")
    assert not s.start("Anya", c, 0)
    assert not s.pause("Anya", "pause")


def test_race_and_fact_provenance() -> None:
    w = build()
    s = Session(w)
    c = Choice(act="repair", intent="Patch")
    for n in ("Fara", "Anya"):
        assert s.start(n, c, 0)
    w.at = H
    for n in ("Anya", "Fara"):
        s.finish(n)
    assert w.people["Fara"].materials == 2 and w.people["Anya"].materials == 1
    old = s.fact("Anya", "Inn", "color", "red", 0)
    new = s.fact("Anya", "Inn", "color", "blue", 0)
    assert w.facts["Inn/color"].replaces == old and old in s.events[new - 1].causes
    s.fact("Anya", "Inn", "color", "blue", 0)
    assert s.events[-1].kind == "unchanged"
    s.choose("Iona", Choice(act="travel", travel="Boats", intent="Continue my work"))
    assert not w.people["Iona"].task and s.events[-1].kind == "present"
    assert not s.start("Iona", Choice(act="travel", intent="Nowhere"), 0)


def test_frozen_cause_and_rules() -> None:
    w = build()
    s = Session(w)
    source = s.emit("Kit", "report", "Offer of land", seen=["Bess"])
    w.people["Bess"].watch = "bell"
    bell = s.emit("Ada", "report", "ring bell", seen=["Bess"])
    s.choose(
        "Bess",
        Choice(intent="Consider land", evidence=[1], reflection="I remember the offer", trigger="land"),
    )
    assert s.events[-3].causes == [bell] and s.events[-2].causes == [source]
    s.choose("Bess", Choice(intent="Continue", evidence=[99]))
    assert not s.events[-1].causes
    c = Choice(act="physical", intent="Leave a mark")
    t = referee(w, "Bess", c)
    assert "private" not in t.prompt(False)
    assert isinstance(t.parse('{"ordinary":"red stripe"}'), Finding)
    assert (
        Packet(role="Character", actor="Bess", view="{}", question="").parse(c.model_dump_json()) == c
    )
    s.resolve({"Bess": c})
    advance(s, H)
    assert "Yard/mark" in w.facts and not any(e.check for e in s.events)
    for i in range(2):
        s.resolve({"Bess": c})
        advance(s, (i + 2) * H)
    assert len(w.precedents) == 2
    r = Finding(
        ordinary="Rope taut",
        cost="Rope taut but frayed",
        setback="Rope slack",
        uncertain=True,
        property="tension",
    )
    assert s.start("Bess", c, 0, r)
    advance(s, 4 * H)
    checks = [e.check for e in s.events if e.check]
    assert (
        len(checks) == 1 and checks[0].delta == w.facts["Yard/tension"].value and checks[0].seed == 42
    )
    assert not safe(w, r.model_copy(update={"cost": "Rope taut"}))
    assert not s.start("Bess", c, 0, Finding(ordinary="The council approves"))
    w.check()


def test_migration_and_independent_reply() -> None:
    w = build()
    s = Session(w)
    p = w.people["Sol"]
    persona = p.history
    trip = Choice(act="travel", intent="Seek enlistment", travel="Keep")
    s.choose("Sol", trip)
    assert not present(p, "Fields")
    advance(s, 12 * H)
    assert p.place == "Keep" and p.history == persona and p.home == "Fields"
    ask = Choice(act="enlist", intent="Volunteer", target="Piers", speech="Can I serve?")
    s.choose("Sol", ask)
    s.mail()
    s.choose("Piers", Choice(intent="No", act="reply", response="decline"))
    assert not p.employment
    ask.speech = "What about a trial?"
    s.choose("Sol", ask)
    s.mail()
    s.choose("Piers", Choice(intent="Yes", act="reply", response="accept"))
    assert p.employment and p.work == "soldier" and p.shift == "Keep"
    s.choose("Sol", Choice(act="letter", target="Anya", speech="I joined up", intent="Write home"))
    assert "joined up" not in perspective(w, "Anya")
    assert s.interact("Sol", Choice(intent="Leave", act="resign"), 0)
    assert p.work == "herder"
    s.choose("Sol", Choice(act="travel", intent="Find rooms", travel="Lodge"))
    advance(s, 13 * H)
    assert p.place == "Lodge"
    s.choose("Sol", Choice(intent="Rent", act="lodge", target="Bo", price=1, speech="A bed?"))
    s.mail()
    s.choose("Bo", Choice(intent="Agree", act="reply", response="accept"))
    assert p.home == "Lodge" and p.residence == TOWN
    advance(s, 42 * H)
    assert "joined up" in perspective(w, "Anya") or any(
        e.text == "I joined up" and "Anya" in e.audience for e in s.events
    )
    assert any(e.kind == "rent" for e in s.events)
    s.choose("Sol", Choice(act="return", intent="Go home"))
    advance(s, 54 * H)
    assert p.place == p.home == "Fields" and p.residence == COAST
    w.check()


def test_transport_and_stress() -> None:
    w = build()
    s = Session(w)
    p = w.people["Mira"]
    c = Choice(act="deliver", intent="Deliver supplies", target="Odo", travel="Arcade", share=2)
    assert s.start("Mira", c, 0)
    w.check()
    assert s.pause("Mira", "cancel") and p.food == 10
    assert s.start("Mira", c, 0)
    advance(s, 13 * H)
    assert any(e.kind == "delivered" for e in s.events)
    p.food = 0
    w.initial_food = w.food() - w.production + w.consumption + w.lost
    p.thirst = 30
    p.water = 0
    advance(s, 14 * H)
    assert p.conditions
    advance(s, 3 * DAY)
    assert any(e.kind == "recovery" for e in s.events)
    p.tools = 0
    s.output("Mira", 0)
    assert s.events[-1].kind == "missed"
    s.choose("Mira", Choice(intent="Stay home", act="routine", hour=8, habit="rest", ambition="Study"))
    assert p.habits[8] == "rest" and p.ambition == "Study"
    s.choose("Mira", Choice(intent="Recover", act="rest"))
    advance(s, w.at + H)
    assert not p.task


def test_replay_concurrency_recovery_and_player(tmp_path: Path) -> None:
    db = Regional(tmp_path)
    hashes = set()
    cmd = Command(kind="advance", until=DAY)
    for workers in (1, 2, 4):
        line = str(workers)
        db.start(line, build())
        rev, w = db.run(line, cmd, workers=workers)
        hashes.add(digest(w))
        assert rev == db.replay(line)
    assert len(hashes) == 1
    hits: Counter[str] = Counter()

    def fail(t: Task) -> Choice | Finding:
        hits[t.actor] += 1
        if sum(hits.values()) == 2:
            raise Unavailable("disconnect")
        return offline(t)

    db.start("retry", build())
    with pytest.raises(Unavailable):
        db.run("retry", cmd, workers=1, ask=fail)
    db.pause("retry")
    rev, w = db.run("retry", workers=1, ask=fail)
    assert digest(w) in hashes and db.replay("retry") == rev
    assert list(hits.values()).count(2) == 1 and sum(hits.values()) == 12
    for n in ("Anya", "Traveler"):
        db.fork("1", n)
        _, branch = db.run(n, Command(kind="enter", actor=n))
        assert not branch.people[n].standing
        db.run(n, Command(kind="action", text="authorize"))
        db.run(n, Command(kind="action", text="withdraw"))
        db.run(n, Command(kind="direction", text="The door is blue"))
        with pytest.raises(Invalid):
            db.run(n, Command(kind="direction", text="The door is red"))
        db.run(n, Command(kind="say", target="Fara", text="Any rooms?"))
        db.run(n, Command(kind="action", text='{"intent":"Mend","act":"repair"}'))
        db.run(n, Command(kind="action", text="pause"))
        db.run(n, Command(kind="action", text="resume"))
        last, branch = db.run(n, Command(kind="wait", until=DAY + 8 * H))
        assert branch.player == n and db.replay(n) == last
    assert db.load("1")[1].player == ""


def test_farmer_possibilities_and_evidence() -> None:
    w = build()
    s = Session(w)
    w.at = 9 * H
    w.next_tick = 10 * H
    s.choose("Willa", Choice(intent="Keep my garden", outlook="content", motive="I like this life"))
    assert w.people["Willa"].next_review == w.at + 28 * DAY
    claim = s.emit("Hugh", "report", "The surveyed plot was let to someone else", seen=["Giles"])
    s.choose(
        "Giles",
        Choice(
            intent="Petition for restitution",
            act="ask",
            target="Hugh",
            evidence=[1],
            speech="Read the deed to me",
            outlook="urgent",
        ),
    )
    assert s.events[-1].kind == "sent" and s.events[-2].causes == [claim]
    w.people["Giles"].ties["Hugh"] = "reeve"
    s.choose(
        "Giles",
        Choice(
            intent="Petition",
            act="ask",
            target="Hugh",
            speech="Will you see my claim?",
            outlook="urgent",
        ),
    )
    assert w.people["Giles"].next_review == w.at + 6 * H
    s.choose(
        "Ari",
        Choice(
            act="travel",
            intent="Ask the recruiter about pay",
            travel="Keep",
            outlook="uneasy",
            ambition="Serve",
        ),
    )
    assert w.people["Ari"].employment == ""
    advance(s, 10 * H)
    assert w.people["Ari"].place == "Keep"
    assert w.people["Willa"].place == w.people["Giles"].place == "Crofts"
    assert "surveyed plot" not in perspective(w, "Ari")
    assert "surveyed plot" not in perspective(w, "Hugh")


def test_hard_cases() -> None:
    w = build()
    s = Session(w)
    assert not s.start("Jon", Choice(act="work", intent="Plant at midnight"), 0)
    s.choose(
        "Iona",
        Choice(act="travel", travel="Boats", target="Ewan", speech="What was the catch?", intent="Ask"),
    )
    assert w.letters[0].recipient == "Ewan"
    s.mail()
    s.choose("Ewan", Choice(act="reply", response="ignore", intent="Say nothing"))
    assert len(w.letters) == 1
    p = w.people["Anya"]
    assert s.start("Anya", Choice(act="repair", intent="Patch"), 0)
    assert not s.start("Anya", Choice(act="repair", intent="Patch"), 0)
    assert not s.pause("Anya", "resume")
    assert s.pause("Anya", "cancel") and p.materials == 2
    w.people["Effie"].food = 0
    w.people["Effie"].coins = 0
    w.stock[COAST] = 0
    w.offices["Trading house"].funds = 0
    w.initial_food = w.food()
    w.initial_cash = w.cash()
    s.replenish("Effie")
    assert w.people["Effie"].food == 3
    w.people["Ewan"].standing = False
    s.replenish("Effie")
    s.output("Jon", 0)
    assert w.people["Jon"].wage_due == 1
    s.routine("Effie", 7)
    w.people["Effie"].food = 0
    s.routine("Effie", 12)
    assert w.people["Effie"].shortfalls
    assert not s.send("Kit", Choice(act="ask", target="Kit", intent="Ask"), 0)
    assert not s.authority(
        "Maud",
        Choice(act="delegate", office="Garrison", target="Piers", item="delegate", intent="Delegate"),
        0,
    )


def test_regional_stress_variants() -> None:
    w = build()
    s = Session(w)
    p = w.people["Mira"]
    c = Choice(act="deliver", intent="Deliver supplies", target="Odo", travel="Arcade", share=2)
    assert s.start("Mira", c, 0)
    w.people["Odo"].place = "Lodge"
    p2 = w.people["Sol"]
    p2.home = "Lodge"
    p2.bed = "Bo"
    p2.rent = 99
    advance(s, 17 * H)
    assert any(e.kind == "released" for e in s.events)
    assert p2.debts["Bo"] == 99
    assert s.start(
        "Mira",
        Choice(act="physical", intent="Draw"),
        0,
        Finding(ordinary="Blue stripe", property="mark"),
    )
    s.fact("Clare", p.place, "mark", "Red stripe", 0)
    advance(s, 18 * H)
    assert w.facts["Arcade/mark"].value == "Red stripe"
    assert s.start("Hugh", Choice(act="work", intent="Tally"), 0)
    advance(s, 22 * H)
    assert w.people["Hugh"].completed_work
    w.check()


def test_no_deceased_viewpoint() -> None:
    w = build()
    w.people["Ewan"].alive = False
    session = Session(w)
    with pytest.raises(Invalid, match="living resident"):
        session.step(Command(kind="enter", actor="Ewan"))
    assert not bool(w.player)
    session.step(Command(kind="enter", actor="Bess"))
    assert w.player == "Bess"
