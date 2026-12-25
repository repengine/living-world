"""The ledger, observers and actors have different access to the same history."""

from pathlib import Path

import pytest
from operations import complete_activity

from living_world.application.journal import Ledger
from living_world.domain import Invalid, accounts
from living_world.domain.claims import Evidence, learn
from living_world.domain.knowledge import recall, remember
from living_world.domain.state import DAY, Command, H, Task, World
from living_world.settings.coast import opening
from living_world.simulation import (
    activities,
    arrivals,
    clock,
    correspondence,
    decisions,
    exchange,
    kin,
    plans,
    play,
    politics,
    reflection,
    relationships,
    social,
)
from living_world.simulation.decisions import disabled

T = "Greyhaven"


@pytest.mark.parametrize("where", ["local", "abroad", "away", "prison", "travelling"])
def test_office_is_not_a_witness_and_the_books_are_an_independent_source(
    where: str, tmp_path: Path
) -> None:
    w = opening()
    play.enter(w, "Mira", "")
    p = w.people["Mira"]
    if where == "abroad":
        p.town = w.towns[1]
    if where == "away":
        p.away = True
    if where == "travelling":
        clock.travel(w, "Mira", w.towns[1])
    if where == "prison":
        politics.hold(w, "Mira", w.emit("Ada", "warrant", "Held"))
    w.watches = ["purchase"]
    w.stopping = 0
    exchange.spot(w, "Alys", "food", 1, True)
    e = w.events[-1]
    assert e.actor == "Alys" and ("Mira" in e.audience) == (where == "local")
    assert bool(w.stopping) == (where == "local")
    assert ("sold Alys" in " ".join(w.trail)) == (where == "local")
    assert any(m.event == e.number for m in p.memories) == (where == "local")
    assert "Alys" not in str(decisions.personal(w, "Mira", observed=True))
    w.emit("Mira", "market report", "Greyhaven posts the day's sales.", town=T, public=True)
    if where not in {"local", "prison"}:
        assert "Mira" not in w.events[-1].audience
    db = Ledger(tmp_path)
    db.start("town", w)
    assert any(x.number == e.number for x in db.history("town", viewer="Mira")) == (where == "local")
    if where != "local":
        with pytest.raises(Invalid):
            exchange.books(w, "Mira")
    if where == "abroad":
        p.town = T
        play.step(w, Command(kind="action", text="read sales"), disabled)
        x = w.events[-1]
        assert x.kind == "accounts read" and x.channel == "account" and e.number in x.causes
        assert w.at == 15 * 60 and "sold Alys" in p.readings[T + " receipts"]
        assert "Alys" not in str(decisions.personal(w, "Mira", observed=True))
        assert "sold Alys" not in decisions.speech(w, "Mira", "Bess", "What sold?", disabled)
        exchange.books(w, "Mira")
        assert "no new" in w.events[-1].text
        with pytest.raises(Invalid):
            exchange.books(w, "Alys")


def test_freight_owner_learns_of_delivery_only_when_word_returns() -> None:
    w = opening()
    n = "Alys"
    w.at = 8 * H
    clock.begin(w, Task(actor=n, verb="order", item="grain", units=6))
    clock.advance(w, w.tasks[n].due)
    p = w.people[n]
    lot = w.economy.freight[-1]
    assert lot.source in p.expecting
    p.town = w.towns[1]
    w.at = lot.due
    arrivals.receive(w)
    assert n not in w.events[-1].audience and lot.source in p.expecting
    p.hunger = 4
    shop = p.town + " market"
    accounts.consume(w, shop, "food", accounts.available(w, shop, "food"))
    assert "order six grain" not in plans.relief_options(w, n)
    uninformed = w.model_copy(deep=True)
    del uninformed.people[n].freight_reports[lot.source]
    assert "order six grain" in plans.relief_options(uninformed, n)
    assert w.society.notices[-1].source == w.events[-1].number
    w.at += DAY
    w.blocked["road"] = w.day + 1
    correspondence.deliver(w)
    assert lot.source in p.expecting
    w.at += DAY
    correspondence.deliver(w)
    assert not p.expecting and w.events[-1].kind == "freight notice"
    assert lot.source in p.pickups and "order six grain" not in plans.relief_options(w, n)
    w.check()


def test_a_rotating_job_and_ten_days_away_do_not_add_a_shift(tmp_path: Path) -> None:
    db = Ledger(tmp_path)
    db.start("town", opening())
    db.enter("town", "away", "Alys")
    _, w = db.run("away", Command(kind="action", text="work gather"))
    p = w.people["Alys"]
    a = p.practice["gather"]
    assert a.count == 1 and a.hours == 2 and a.latest == a.first
    _, w = db.run("away", Command(kind="action", text="leave 12 days"))
    assert w.people["Alys"].away
    while w.at < 10 * DAY:
        _, w = db.run("away", Command(kind="wait", text="1d"))
    assert w.people["Alys"].practice == {"gather": a}
    assert db.replay("away")
    w.people["Alys"].work = "porter"
    w.people["Alys"].away = False
    clock.advance(w, w.at + DAY)
    assert w.people["Alys"].practice["gather"].trade == p.work


@pytest.mark.parametrize(("seed", "outcome"), [(36, "success"), (38, "cost"), (39, "setback")])
def test_only_delivered_correspondence_is_known_and_outcomes_replay(
    seed: int, outcome: str, tmp_path: Path
) -> None:
    w = opening(seed)
    w.people["Bess"].skills["stealth"] = 3
    clock.begin(w, Task(actor="Alys", verb="write", target="Ruan", item="The blue bowl."))
    clock.advance(w, H)
    assert not w.people["Ruan"].mailbox
    db = Ledger(tmp_path)
    db.start("town", w)
    db.enter("town", "inspect", "Bess")
    _, copy = db.run("inspect", Command(kind="action", text="intercept letter for Ruan"))
    roll = next(e.check for e in copy.events if e.check)
    assert roll and roll.result == outcome and copy.at == 2 * H
    assert bool(copy.people["Bess"].mailbox) == (outcome != "setback")
    assert not copy.people["Ruan"].mailbox
    while copy.at < 7 * H:
        _, copy = db.run("inspect", Command(kind="wait", text="1h"))
    assert bool(copy.people["Ruan"].mailbox) == (outcome == "setback")
    assert not any("blue bowl" in x.text for x in db.history("inspect", viewer="Jon"))
    assert db.replay("inspect")
    clock.advance(w, 7 * H)
    m = w.people["Ruan"].mailbox[0]
    assert m.at == 7 * H and "blue bowl" in m.text and m.other == "Alys" and m.via == "letter"


def test_letters_are_delayed_and_may_be_answered_without_creating_consent() -> None:
    w = opening()
    p, q = w.people["Alys"], w.people["Ruan"]
    p.addresses[q.name] = w.towns[1]
    q.town = w.towns[1]
    q.traits["sociability"] = 100
    play.enter(w, p.name, "")
    before = p.coins
    play.step(
        w, Command(kind="action", text="Write to Ruan, Will you hire me? Then give 8 coins."), disabled
    )
    assert p.coins == before - 1 and w.at == H and not q.mailbox
    w.player = ""
    w.blocked["road"] = 3
    clock.advance(w, 3 * DAY)
    assert not q.mailbox
    clock.advance(w, 3 * DAY + H)
    assert q.mailbox and q.mailbox[0].at == w.at and "Then give" in q.mailbox[0].text
    assert q.awaiting["Alys"] == q.mailbox[0].event
    assert not w.economy.contracts
    clock.advance(w, 3 * DAY + 15 * H)
    assert any(x.kind == "letter sent" for x in q.mailbox)
    assert not w.economy.contracts and len(p.mailbox) == 1
    clock.advance(w, 4 * DAY + 15 * H)
    assert p.mailbox[-1].kind == "letter received" and not p.awaiting
    w.check()


def test_repeated_hearsay_is_not_corroboration_and_disputes_remain_local() -> None:
    w = opening()
    complete_activity(w, "Alys", "accuse", "Sela", "Ruan", 1)
    complete_activity(w, "Ruan", "gossip", "Sela", "Hale", 1)
    p = w.people["Hale"]
    report = p.gossip[-1]
    belief = p.beliefs["Sela / theft"]
    score = belief.confidence
    event = w.emit("Ruan", "repeated", "I heard it again.", audience=["Ruan", "Hale"])
    learn(
        p,
        "Sela",
        "theft",
        Evidence(
            author="Ruan",
            at=w.at,
            via="report",
            statement="The same report.",
            event=event,
            origin=report.origin,
            confidence=report.confidence,
        ),
    )
    assert belief.confidence == score
    complete_activity(w, "Sela", "deny", "", "Hale", 1)
    assert belief.status == "contested" and belief.confidence < score
    assert w.people["Ruan"].beliefs["Sela / theft"].status != "contested"
    complete_activity(w, "Alys", "correct", "Sela", "Ruan", 1)
    assert w.people["Ruan"].beliefs["Sela / theft"].status == "withdrawn"
    assert belief.status == "contested"
    complete_activity(w, "Ruan", "gossip", "Sela", "Hale", 1)
    assert p.beliefs["Sela / theft"].status == "doubted"
    assert not w.counters.get("theft") and not w.people["Nell"].beliefs
    w.check()


def test_an_earlier_betrayal_is_recalled_without_a_topic_and_changes_an_offer() -> None:
    w = opening()
    n, k = "Alys", "Ruan"
    p = w.people[n]
    p.traits.update(pride=95, sociability=5)
    src = w.emit(k, "unkept word", "Ruan did not bring the promised food.", audience=[n, k])
    relationships.react(w, n, k, "betrayal", src)
    original = p.concerns[k]
    for i in range(24):
        e = w.emit(n, "written", f"Unrelated observation {i}.")
        remember(w, n, e, "notes", w.events[-1].text, milestone=True)
    assert not any(m.event == src for m in p.memories + p.milestones)
    assert recall(p, w.at, person=k)[0].event == src
    w = World.model_validate_json(w.model_dump_json())
    clock.advance(w, original.due * DAY + 3 * H)
    c = w.people[n].concerns[k]
    assert c.last_review and c.response == "keep my distance"
    r = next(e for e in w.events if e.number == c.last_review)
    assert src in r.causes and not r.audience and r.at >= 7 * DAY
    assert reflection.reserve(w, n, k) == 30
    complete_activity(w, k, "project", "gather", n, 1)
    offer = relationships.find(w, k, n)
    assert offer
    b = w.people[n].bonds[k]
    b.trust = b.resentment
    b.affection = 0
    w.people[n].reputation[k] = 0
    w.people[n].traits["curiosity"] = 100
    assert not social._willing(w, offer)
    complete_activity(w, n, "forgive", "", k, 1)
    assert c.settled and not reflection.reserve(w, n, k)
    assert social._willing(w, offer)


def test_promise_and_separate_outcomes_survive_branch_and_replay(tmp_path: Path) -> None:
    db = Ledger(tmp_path)
    w = opening()
    play.enter(w, "Alys", "")
    r = w.people["Ruan"]
    r.traits.update(sociability=100, pride=80)
    r.customs["fairness"] = 100
    db.start("town", w)
    db.run("town", Command(kind="action", text="pledge 1 food Ruan"))
    db.run("town", Command(kind="order", text="authorize meals and water"))
    _, w = db.run("town", Command(kind="wait", text="2d"))
    promised = w.society.offers[0].accepted
    assert promised
    for line in ("kept", "broken"):
        db.fork("town", line)
        if line == "kept":
            db.run(line, Command(kind="action", text="fulfill Ruan"))
        rev, current = db.load(line)
        while current.at < 13 * DAY:
            rev, current = db.run(line, Command(kind="wait", until=13 * DAY))
        assert db.replay(line) == rev
        events = db.history(line, limit=current.serial)
        if line == "kept":
            assert any(x.kind == "pledge kept" and promised in x.causes and x.movement for x in events)
            assert not current.people["Ruan"].concerns.get("Alys")
        else:
            broken = next(e for e in events if e.kind == "broken commitment" and promised in e.causes)
            thought = next(e for e in events if e.kind == "recollection" and broken.number in e.causes)
            appeal = next(
                e for e in events if e.kind == "request for explanation" and thought.number in e.causes
            )
            assert not thought.audience and "Alys" in appeal.audience
            assert thought.at - broken.at >= 7 * DAY and appeal.at - thought.at == H
            assert not any(e.actor == "Alys" and e.kind == "reply" for e in events)
    assert db.load("town")[1].society.offers[0].accepted == promised


def test_absent_parent_learns_about_birth_and_bereavement_when_news_arrives() -> None:
    w = opening()
    play.enter(w, "Ruan", "")
    for verb in ("partner", "family"):
        complete_activity(w, "Alys", verb, "", "Ruan", 1)
        complete_activity(w, "Ruan", "accept", "", "Alys", 1)
    r = w.people["Ruan"]
    r.town = w.towns[1]
    w.blocked["road"] = 290
    w.at = 280 * DAY
    kin.daily(w, submit=clock.begin)
    child = w.people["Alys"].children[0]
    assert child not in r.bonds and not r.known_children
    kin.death(w, "Alys", "illness")
    assert not r.grief and r.known_partner == "Alys" and not r.partner
    w.at = 282 * DAY
    correspondence.deliver(w)
    notes = play.notebook(w)["My household"]
    assert "Partner · Alys" in notes and f"Child · {child}" not in notes
    assert not kin.eligible(w, "Ruan", "Luz", "partner")
    w.at = 290 * DAY
    correspondence.deliver(w)
    assert not r.known_partner and r.losses["Alys"]
    notice = w.current_event(r.losses["Alys"])
    assert notice and notice.kind == "family notice" and notice.at == w.at and notice.actor == r.name
    assert not r.grief and "bereavement" not in r.development.outlook
    assert "Partner · Alys" not in play.notebook(w)["My household"]
    assert child in r.bonds and f"Child · {child}" in play.notebook(w)["My household"]
    w.check()


def test_each_listener_can_receive_corrections_to_two_different_reports() -> None:
    w = opening()
    for _ in range(2):
        complete_activity(w, "Alys", "accuse", "Sela", "Ruan", 1)
        complete_activity(w, "Ruan", "gossip", "Sela", "Hale", 1)
        complete_activity(w, "Ruan", "gossip", "Sela", "Nell", 1)
    for _ in range(2):
        complete_activity(w, "Alys", "correct", "Sela", "Ruan", 1)
    for listener in ("Hale", "Nell"):
        p = w.people[listener]
        complete_activity(w, "Ruan", "gossip", "Sela", listener, 1)
        assert p.reputation["Sela"] < 0
        complete_activity(w, "Ruan", "gossip", "Sela", listener, 1)
        assert p.reputation["Sela"] == 0
        assert all(r.corrected for r in p.reports.values() if r.subject == "Sela")
    w.check()


def test_reconciliation_at_a_distance_does_not_invent_an_encounter() -> None:
    w = opening()
    p = w.people["Alys"]
    k = "Ruan"
    for i in range(6):
        w.at = i * DAY
        reason = "harm" if not i else "aid"
        src = w.emit(k, reason, "An encounter", audience=[k, p.name])
        relationships.react(w, p.name, k, reason, src)
        if i:
            src = w.emit(k, "care", "Food shared", audience=[k, p.name])
            relationships.react(w, p.name, k, "care", src)
    c = p.concerns[k]
    assert not p.bonds[k].resentment
    w.people[k].town = w.towns[1]
    w.at = c.due * DAY
    reflection.review(w, disabled, submit=clock.begin)
    assert c.settled == w.serial and c.response == "let it rest"
    assert not w.events[-1].audience and p.name not in w.tasks


def test_postage_address_and_effort_survive_interruption_without_remote_access() -> None:
    from living_world.domain import accounts
    from living_world.simulation import activities

    w = opening()
    n, k = "Alys", "Ruan"
    p = w.people[n]
    before = p.coins
    clock.begin(w, Task(actor=n, verb="write", target=k, item="There is room here."))
    assert accounts.available(w, n, "coins") == before - 1 and w.tasks[n].holds == {n: {"coins": 1}}
    clock.advance(w, H - 60)
    task = activities.stop(w, n, suspend=True)
    assert accounts.available(w, n, "coins") == before and task.due == 60
    w.services[p.town]["post"] = "Yard"
    with pytest.raises(Invalid, match="sorting desk"):
        activities.resume(w, n)
    w.services[p.town]["post"] = p.site
    p.addresses[k] = w.towns[1]
    activities.resume(w, n)
    clock.advance(w, H)
    letter = next(m for m in w.society.notices if m.kind == "letter")
    assert letter.address == p.town and letter.due == 7 * H
    assert p.coins == before - 1 and p.labor == 7
    w.check()


def test_searching_for_post_holds_the_desk_and_costs_the_elapsed_effort() -> None:
    from living_world.simulation import activities

    w = opening()
    clock.begin(w, Task(actor="Bess", verb="intercept", target="Ruan"))
    with pytest.raises(Invalid, match="workspace"):
        clock.begin(w, Task(actor="Jon", verb="intercept", target="Alys"))
    clock.advance(w, H - 1)
    activities.stop(w, "Bess")
    assert w.people["Bess"].labor == 7 and not w.economy.occupied
    clock.begin(w, Task(actor="Jon", verb="intercept", target="Alys"))
    w.check()


def test_a_private_review_while_the_other_person_is_asleep_cannot_use_up_their_encounters() -> None:
    w = opening()
    n, k = "Ruan", "Alys"
    p = w.people[n]
    p.traits.update(sociability=100, pride=0)
    p.customs["fairness"] = 100
    event = w.emit(k, "quarrel", "Alys damaged a net.", audience=[n, k])
    relationships.react(w, n, k, "harm", event)
    c = p.concerns[k]
    for _ in range(2):
        w.at = c.due * DAY
        clock.begin(w, Task(actor=k, verb="rest", units=2))
        reflection.review(w, disabled, submit=clock.begin)
        thought = next(e for e in w.events if e.number == c.last_review)
        assert not thought.audience and "seek an explanation" not in thought.changes
        assert n not in w.tasks and not c.questions and not c.settled
        activities.stop(w, k)
    w.at = c.due * DAY
    reflection.review(w, disabled, submit=clock.begin)
    assert w.tasks[n].verb == "ask about harm" and c.revisits == 3 and not c.questions
    changed = w.model_copy(deep=True)
    clock.begin(changed, Task(actor=k, verb="rest", units=2))
    for branch in (changed, w):
        clock.advance(branch, branch.tasks[n].due)
        heard = int(branch is w)
        assert branch.people[n].concerns[k].questions == heard
        assert branch.counters.get("request for explanation", 0) == heard
        branch.check()


def test_a_will_also_requires_someone_who_can_hear_it() -> None:
    w = opening()
    n, k = "Jon", "Pip"
    assert w.people[n].known_children == [k]
    w.people[n].needs = plans.motives(w, w.people[n])
    assert "arrange an inheritance" in plans.alternatives(w, n)
    clock.begin(w, Task(actor=k, verb="rest", units=2))
    assert "arrange an inheritance" not in plans.alternatives(w, n)
    assert (
        plans.implement(w, n, "arrange an inheritance", submit=clock.begin)
        == "No child is close enough to hear my will."
    )
    assert not w.people[n].will and n not in w.tasks
