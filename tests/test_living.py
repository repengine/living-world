from pathlib import Path

import pytest

from living_world.domain import DAY, Invalid, digest
from living_world.domain.inference import Unavailable
from living_world.societies.living.economy import remit, rooms, transform
from living_world.societies.living.engine import Day, Ledger
from living_world.societies.living.minds import Private, Thought, exercise, recall, view
from living_world.societies.living.world import Tender, opening
from living_world.societies.minds import Task
from living_world.societies.model import Command
from living_world.societies.region.state import Finding, H
from living_world.societies.region.views import inbox
from living_world.societies.reports import journal


def advance(s: Day, until: int) -> None:
    cmd = Command(kind="advance", until=until)
    while s.w.at < until:
        s.step(cmd)


def act(s: Day, n: str, act: str, **args: object) -> None:
    choice = Thought.model_validate(dict(intent=act, act=act, **args))
    s.resolve({n: choice})
    s.mail()
    s.world.check()


def test_survey_and_secure_farmer() -> None:
    w = opening()
    s = Day(w)
    advance(s, 91 * DAY)
    assert w.people["Giles"].shortfalls and not w.people["Ari"].shortfalls
    assert w.lives["Giles"].earnings < w.lives["Ari"].earnings
    shifts = [e for e in s.events if e.actor == "Ari" and e.kind == "output"]
    recollected = [e for e in s.events if e.actor == "Ari" and e.kind == "recollection"]
    assert w.lives["Ari"].patterns["farmer"] == len(shifts) == 182
    assert [e.causes for e in recollected] == [[e.number] for e in shifts]
    assert len(w.lives["Ari"].important) <= 16
    assert any("harvested" in e.text for e in s.events)
    assert any(e.kind == "receipt" for e in s.events)
    w2 = opening()
    w2.titles["Giles plot"].capacity = 3
    advance(Day(w2), 40 * DAY)
    assert not w2.people["Giles"].shortfalls


def test_yard_supply_and_smith() -> None:
    w = opening()
    s = Day(w)
    w.people["Hal"].tools = 0
    s.output("Hal", 0)
    assert w.lives["Hal"].missed
    act(s, "Bess", "continue", import_units=1)
    assert w.freight and "oak" not in w.inventories["Bess"]
    assert not s.shipment("Mainland", "Bess", "oak", 456, 1, 1, "packet")
    assert not remit(w, "Bess", "Bran", -1)
    advance(s, 2 * DAY)
    assert w.progress["Trading house"] == 1 and w.people["Hal"].tools
    assert any("Delivery arrived" in e.text for e in s.events)
    act(s, "Bess", "continue", import_units=8)
    assert s.events[-2].kind == "blocked"


def test_roof_and_lodging() -> None:
    w = opening()
    s = Day(w)
    advance(s, 9 * H)
    assert rooms(w, "Inn") == 2
    act(s, "Fara", "repair")
    advance(s, 10 * H - 1)
    assert rooms(w, "Inn") == 2
    advance(s, 10 * H)
    assert rooms(w, "Inn") == 3 and w.lives["Fara"].plans[0].stage == "done"
    act(s, "Anya", "lodge", price=1, target="Fara", speech="Could I take a room?")
    act(s, "Fara", "reply", response="accept")
    assert rooms(w, "Inn") == 2 and w.people["Anya"].bed == "Fara"


def test_family_privacy_and_different_memories() -> None:
    w = opening()
    s = Day(w)
    act(
        s, "Kit", "ask", target="Ewan", speech="Let me try the yard.", promise="I will finish the nets."
    )
    act(
        s,
        "Ewan",
        "reply",
        response="decline",
        speech="Stay another season.",
        about="Kit",
        belief="Kit might leave.",
        impression="Restless",
        reflection="I dread winter",
        feeling="lonely",
        goal="Find another hand",
        after=2,
    )
    assert "I dread winter" not in view(w, "Kit")
    assert "Let me try" not in view(w, "Iona")
    assert "another season" in view(w, "Kit")
    act(s, "Kit", "reply", response="ignore")
    act(s, "Ewan", "ask", target="Kit", audible=True, speech="Someone needs to splice that line.")
    assert "splice" in view(w, "Iona")
    assert not s.send("Ewan", Thought(act="ask", intent="tell", target="Giles", speech="Test"), 0)
    assert not s.reply("Kit", Thought(intent="Wrong", target="Ada"), 0)
    act(s, "Kit", "reply", response="accept", promise="I will help.")
    assert "Ewan" in w.people["Kit"].promises
    advance(s, 10 * H)
    assert w.lives["Ewan"].plans[0].stage == "due"
    act(s, "Ewan", "continue", revise=1, stage="postponed", after=60, seek="Kit")
    advance(s, 21 * DAY)
    assert "Kit might leave" in view(w, "Ewan") and "Kit might leave" not in view(w, "Kit")
    w.lives["Ewan"].next_topic = "Kit"
    assert any(m.text == "Restless" for m in recall(w, "Ewan"))


def test_private_turns_and_silence() -> None:
    w = opening()
    s = Day(w)
    advance(s, 9 * H)
    called: list[str] = []

    def choose(t: Task) -> Thought:
        called.append(t.actor)
        assert "one JSON" in t.prompt()
        assert "secret feeling" not in t.view
        return Thought(
            act="reply",
            intent="respond",
            speech="Yes?",
            reflection="secret feeling",
            close=len(called) == 2,
        )

    s.ask = choose
    act(s, "Corin", "ask", target="Sela", speech="Can we talk?")
    advance(s, 9 * H + 119)
    assert not called
    advance(s, 9 * H + 260)
    assert called == ["Sela", "Corin"]
    assert not inbox(w, "Corin")
    act(s, "Bess", "ask", target="Bran", speech="Can I count on you?")
    act(s, "Bran", "continue")
    assert w.letters[-1].status == "unanswered"
    assert not w.people["Bran"].promises


def test_help_lesson_refusal_and_withdrawal() -> None:
    w = opening()
    s = Day(w)
    advance(s, 9 * H)
    act(s, "Bess", "ask", target="Bran", deal="lesson", item="hulls", speech="Want a lesson?")
    act(s, "Bran", "reply", response="decline")
    assert not w.partners
    act(s, "Bran", "ask", target="Bess", deal="help", item="boat", speech="I can hold the boards.")
    act(s, "Bess", "reply", response="accept")
    assert w.partners["Bran"] == "Bess"
    advance(s, 10 * H)
    assert any(e.kind == "collaboration" for e in s.events)
    act(s, "Bran", "continue", quit_team=True)
    assert not w.partners


def test_loan_sale_custody_and_double_spend() -> None:
    w = opening()
    s = Day(w)
    advance(s, 9 * H)

    def tender(kind: str, item: str) -> Tender:
        return Tender.model_validate(
            dict(kind=kind, seller="Corin", buyer="Bran", item=item, units=2, price=1)
        )

    assert s.settle(tender("sale", "boards"))
    assert not s.settle(tender("sale", "boards"))
    assert s.settle(tender("loan", "coins")) and w.people["Bran"].debts["Corin"] == 2
    assert not s.settle(tender("lend", "slip"))
    t = tender("lend", "slip")
    t.seller = "Bess"
    assert s.settle(t) and not s.settle(t)
    assert w.goods["slip"].owner == "Bess" and w.goods["slip"].keeper == "Bran"
    t = tender("loan", "money")
    t.units = 1000
    assert not s.settle(t)
    w.check()
    with pytest.raises(Invalid):
        transform(w, "Corin", {}, {"fish": -1})


@pytest.mark.parametrize("yes", [True, False])
def test_interview_and_continuous_return(yes: bool) -> None:
    w = opening()
    s = Day(w)
    n = "Sol"
    first = w.people[n]
    act(s, n, "travel", travel="Keep")
    advance(s, 12 * H)
    assert first.place == "Keep"
    act(s, n, "enlist", target="Piers", speech="Can I join?")
    act(s, "Piers", "reply", response="accept" if yes else "decline")
    assert (first.work == "soldier") == yes
    if yes:
        act(s, n, "resign")
    act(s, n, "return")
    advance(s, DAY)
    assert first.place == first.home and first.shift == "Fields"


def test_cross_town_knowledge_and_estimates() -> None:
    w = opening()
    s = Day(w)
    w.people["Rosa"].ties["Bess"] = "client"
    act(s, "Rosa", "letter", target="Bess", speech="I heard the mill burned.")
    assert "mill burned" not in view(w, "Bess")
    advance(s, 12 * H)
    assert "mill burned" in view(w, "Bess") and "mill burned" not in view(w, "Bran")
    assert not any("burned" in f.value for f in w.facts.values())
    assert "survey removed" not in view(w, "Bess")


def test_quiet_and_isolated_controls() -> None:
    worlds = [opening(policy=k) for k in ("routines", "contact", "full")]
    for w in worlds:
        advance(Day(w), DAY)
    assert not any(p.reviews for p in worlds[1].people.values())
    assert worlds[0].stock == worlds[1].stock == worlds[2].stock
    assert sum(t.contact for x in worlds[0].lives.values() for t in x.ties.values()) == 0
    assert sum(t.contact for x in worlds[1].lives.values() for t in x.ties.values()) > 0
    assert any(p.reviews for p in worlds[2].people.values())
    assert any(not p.reviews for p in worlds[2].people.values())
    w = worlds[0]
    for name in ("people", "balance", "partners", "lives"):
        bad = w.model_copy(deep=True)
        if name == "balance":
            bad.balance["iron"] += 1
        if name == "people":
            bad.titles.pop("Sea Lark")
        if name == "partners":
            bad.partners["Bess"] = "Bran"
        if name == "lives":
            bad.lives["Bess"].ties["Ghost"] = bad.lives["Bess"].ties["Corin"]
        with pytest.raises(Invalid):
            bad.check()


def test_mind_contract() -> None:
    t = Private(role="Character", actor="Kit", view=view(opening(), "Kit"), question="Decide")
    assert "schema" in t.prompt(False) or "properties" in t.prompt(False)
    for invalid in (
        '{"intent":"x","act":"ask"}',
        '{"intent":"x","speech":"yes"}',
        '{"intent":"x","deal":"loan"}',
    ):
        with pytest.raises(ValueError):
            t.parse(invalid)
    t.role = "Adjudicator"
    assert isinstance(t.parse('{"ordinary":"salt"}'), Finding)
    assert t.prompt()
    with pytest.raises(Invalid):
        exercise(t)


def test_resume_and_schedule_independence(tmp_path: Path) -> None:
    a = Ledger(tmp_path)
    cmd = Command(kind="advance", until=DAY)
    hashes = set()
    for i in [1, 2, 4]:
        a.start(str(i), opening())
        rev, w = a.run(str(i), cmd, workers=i)
        assert a.replay(str(i)) == rev
        hashes.add(digest(w))
        assert a.load(str(i), rev - 2)[1].at < DAY
    assert len(hashes) == 1
    calls: list[str] = []

    def broken(t: Task) -> Thought | Finding:
        if len(calls) == 2:
            raise Unavailable("offline")
        calls.append(t.actor)
        return exercise(t)

    a.start("retry", opening())
    with pytest.raises(Unavailable):
        a.run("retry", cmd, workers=1, ask=broken)
    a.pause("retry")
    rev, w = a.run("retry")
    assert digest(w) in hashes
    events, responses = journal(a, "retry", rev)
    assert len(responses) == sum(e.kind == "choice" for e in events)
    with a.connect() as db:
        db.execute("UPDATE frames SET hash='broken' WHERE line='retry' AND rev=3")
    with pytest.raises(Invalid):
        a.load("retry", 4)


def test_property_sale_order_and_expiry() -> None:
    w = opening()
    s = Day(w)
    advance(s, 9 * H)
    act(s, "Mira", "offer", target="Nell", item="handcart", price=2)
    act(s, "Nell", "reply", response="accept")
    assert w.goods["handcart"].owner == "Nell" and w.titles["handcart"].users == ["Nell"]
    act(s, "Maud", "order", office="Garrison", target="Piers", speech="Take stock.")
    act(s, "Piers", "reply", response="accept")
    assert w.people["Piers"].terms["Garrison"] == "Take stock."
    act(s, "Ruan", "ask", target="Kit", speech="Fine day!", close=True, permit=3)
    assert w.lives["Ruan"].budget == 3
    act(s, "Kit", "ask", target="Ruan", speech="Help?", deal="help", item="nets")
    w.policy = "contact"
    advance(s, 10 * H)
    assert w.tenders[-1].status == "expired"
    assert not w.partners


def test_pending_order_and_stale_knowledge() -> None:
    w = opening()
    s = Day(w)
    before = view(w, "Alys")
    other = w.model_copy(deep=True)
    act(s, "Harri", "continue", standing_order="Harri")
    assert before == view(w, "Alys")
    for state in (w, other):
        day = Day(state)
        act(day, "Alys", "travel", travel="Arcade")
        advance(day, 12 * H)
        act(day, "Alys", "continue", standing_order="Harri")
    assert other.people["Alys"].coins == w.people["Alys"].coins + 5
    assert w.inventories["Alys"]["salted fish"] == 3 and other.inventories["Harri"]["salted fish"] == 3
    assert "three lots" not in view(w, "Alys")


def test_no_deceased_viewpoint() -> None:
    w = opening()
    w.people["Ewan"].alive = False
    session = Day(w)
    with pytest.raises(Invalid, match="living resident"):
        session.step(Command(kind="enter", actor="Ewan"))
    assert not bool(w.player)
    session.step(Command(kind="enter", actor="Bess"))
    assert w.player == "Bess"


def test_one_shift_is_one_experience_even_if_the_worker_changes_trade() -> None:
    w = opening()
    s = Day(w)
    advance(s, 13 * H)
    n = "Ari"
    life = w.lives[n]
    assert len(life.shifts) == 1
    result = life.shifts[0]
    w.people[n].work = w.people["Ewan"].work
    s.remember_day(n)
    for day in range(1, 11):
        w.at = day * DAY
        s.remember_day(n)
    assert life.patterns == {"farmer": 1}
    recalled = [m for m in life.important if m.kind == "recollection"]
    assert len(recalled) == 1 and recalled[0].at == result.at and "farmer" in recalled[0].text
    s.difficulty(n, "The pass is closed", result.event)
    s.remember_day(n)
    assert life.patterns == {"farmer": 1}
