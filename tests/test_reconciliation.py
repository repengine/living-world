"""A possible reason to forgive needs a contribution in the right direction."""

from pathlib import Path

import pytest
from operations import complete_activity, through

from living_world.application.journal import Ledger
from living_world.domain import DAY, Invalid
from living_world.domain.recollection import recall
from living_world.domain.state import Command, H, Task, World
from living_world.domain.ties import bond
from living_world.settings.coast import opening
from living_world.simulation import clock, decisions, reflection, relationships, social


def grievance() -> World:
    w = opening(42, False)
    p = w.people["Alys"]
    p.traits.update(pride=15, empathy=98, sociability=15)
    # A friend can lose standing without immediately losing all trust.
    bond(p, "Ruan").trust = 70
    p.reputation["Ruan"] = 90
    bad = w.emit(
        "Ruan", "unkept word", "Ruan did not bring the promised food.", audience=["Alys", "Ruan"]
    )
    relationships.react(w, "Alys", "Ruan", "betrayal", bad)
    return w


def reconsider(w: World, received: int = 0) -> None:
    # Isolate the due review, then follow through its normal occupation and effects.
    p = w.people["Alys"]
    c = p.concerns["Ruan"]
    w.at = DAY * c.due
    reflection.review(w, decisions.disabled, submit=clock.begin)
    r = w.current_event(c.last_review)
    assert r and r.causes == ([c.event, received] if received else [c.event])
    assert ("forgive" in r.changes) is bool(received)
    assert r.choice == ("forgive" if received else "seek an explanation")
    assert not c.settled and p.bonds["Ruan"].resentment
    clock.advance(w, w.tasks["Alys"].due)
    if received:
        assert c.settled > r.number and not p.bonds["Ruan"].resentment
        assert not c.questions
    else:
        assert not c.settled and c.questions == 1 and p.bonds["Ruan"].resentment
    w.check()


@pytest.mark.parametrize("verb", ["repay", "care", "give", "aid"])
@pytest.mark.parametrize("incoming", [False, True])
def test_only_receiving_help_supplies_evidence_of_amends(verb: str, incoming: bool) -> None:
    w = grievance()
    giver, other = ("Ruan", "Alys") if incoming else ("Alys", "Ruan")
    if verb == "repay":
        w.people[giver].debts[other] = 3
    elif verb == "care":
        w.people[other].health = 90
    complete_activity(w, giver, verb, "food" if verb in ("give", "aid") else "", other)
    receipt = w.serial
    assert any(m.event == receipt and m.shared for m in recall(w.people["Alys"], w.at, person="Ruan"))
    with pytest.raises(Invalid, match="did not provide"):
        relationships.react(w, giver, other, "aid", receipt)
    reconsider(World.model_validate_json(w.model_dump_json()), receipt if incoming else 0)


def test_a_report_is_relevant_to_reputation_but_is_not_a_personal_favor() -> None:
    w = grievance()
    complete_activity(w, "Ruan", "give", "food", "Nell")
    p = w.people["Alys"]
    before = p.reputation["Ruan"]
    complete_activity(w, "Nell", "gossip", "Ruan", "Alys")
    [account] = p.beliefs["Ruan / aid"].sources()
    assert account.via == "report" and p.reputation["Ruan"] > before
    assert not p.received_help("Alys", "Ruan", "aid", account.event)
    reconsider(w)


def test_a_witness_cannot_claim_to_have_received_the_delivery() -> None:
    w = grievance()
    p = w.people["Alys"]
    unseen = w.emit("Ruan", "aid", "Ruan helped Nell.", audience=["Nell", "Ruan", "Alys"])
    before = p.model_dump()
    with pytest.raises(Invalid, match="did not provide"):
        relationships.react(w, "Alys", "Ruan", "aid", unseen)
    assert p.model_dump() == before
    w.check()


def test_a_return_can_reopen_an_unavailable_request_without_a_topic(tmp_path: Path) -> None:
    w = grievance()
    c = w.people["Alys"].concerns["Ruan"]
    w.people["Ruan"].site = "Mill"
    w.at = DAY * c.due
    reflection.review(w, decisions.disabled, submit=clock.begin)
    first = w.current_event(c.last_review)
    assert first and first.comparison and first.choice == "keep my distance"
    assert first.comparison.options["seek an explanation"].excluded and c.awaiting == "ask about harm"
    db = Ledger(tmp_path)
    db.start("past", w)
    for site in ("Square", "Inn"):
        db.enter("past", site, "Ruan")
        _, z = db.run(site, Command(kind="action", text=f"walk to {site}"))
        response = z.people["Alys"].concerns["Ruan"]
        assert z.at == w.at + H // 4 and not response.questions and "Ruan" not in z.tasks
        if site == "Square":
            t = z.tasks["Alys"]
            assert t.verb == "ask about harm" and t.due == z.at + H
            choice = z.current_event(response.last_review)
            assert choice and choice.comparison and choice.choice == "seek an explanation"
            assert t.decision == choice.number and choice.causes[:2] == [c.event, first.number]
            available = z.current_event(choice.causes[-1])
            assert available and available.kind == "opportunity" and available.at == z.at
            assert not available.for_viewer("Ruan") and not choice.for_viewer("Ruan")
        else:
            assert "Alys" not in z.tasks and c == response
        j, q = through(db, site, z.at + H)
        asked = q.people["Alys"].concerns["Ruan"]
        assert asked.questions == int(site == "Square") and not asked.settled
        heard = [e for e in db.history(site, viewer="Ruan") if e.actor == "Alys"]
        assert [e.kind for e in heard] == (["request for explanation"] if site == "Square" else [])
        if heard:
            assert "promise you broke" in heard[0].text and "day 1" in q.trail[-1]
            assert q.people["Alys"].labor == z.people["Alys"].labor - 1
        assert Ledger(tmp_path).replay(site) == j


def test_a_question_no_one_heard_does_not_consume_an_opportunity() -> None:
    w = grievance()
    c = w.people["Alys"].concerns["Ruan"]
    w.at = c.due * DAY
    reflection.review(w, decisions.disabled, submit=clock.begin)
    first = c.last_review
    clock.begin(w, Task(actor="Ruan", verb="rest", units=2))
    clock.advance(w, w.at + H)
    [blocked] = [e for e in w.events if e.kind == "blocked" and e.actor == "Alys"]
    after = w.current_event(c.last_review)
    assert after and after.causes == [c.event, first, blocked.number]
    assert not c.questions and c.awaiting == "ask about harm" and "Alys" not in w.tasks
    z = World.model_validate_json(w.model_dump_json())
    clock.advance(z, z.at + H)
    retry = z.people["Alys"].concerns["Ruan"]
    assert z.tasks["Alys"].decision == retry.last_review > after.number and not retry.questions
    clock.advance(z, z.at + H)
    assert z.people["Alys"].concerns["Ruan"].questions == 1 and not retry.settled
    z.check()


@pytest.mark.parametrize("empathy,incoming", [(98, True), (8, True), (98, False)])
def test_help_after_a_question_can_change_the_choice_before_the_next_review(
    empathy: int, incoming: bool
) -> None:
    w = grievance()
    p = w.people["Alys"]
    p.traits["empathy"] = empathy
    reconsider(w)
    c = p.concerns["Ruan"]
    first = c.last_review
    giver, other = ("Ruan", "Alys") if incoming else ("Alys", "Ruan")
    complete_activity(w, giver, "give", "food", other)
    [gift] = [e for e in w.events if e.kind == "aid"]
    assert not c.settled and c.questions == 1
    if incoming:
        second = w.current_event(c.last_review)
        assert second and second.comparison and "forgive" in second.comparison.scores
        assert second.causes == [c.event, first, gift.number] and second.at == gift.at
        assert w.tasks["Alys"].decision == second.number
        assert c.response == ("forgive" if empathy == 98 else "seek an explanation")
        clock.advance(w, w.tasks["Alys"].due)
        assert bool(c.settled) == (empathy == 98) and c.questions == (1 if c.settled else 2)
        assert w.at - gift.at == (300 if c.settled else H)
        assert bool(p.bonds["Ruan"].resentment) == (not c.settled)
    else:
        assert c.last_review == first and "Alys" not in w.tasks
    w.check()


@pytest.mark.parametrize("verb", ["forgive", "ask about harm"])
def test_a_response_cannot_settle_or_address_a_different_incident(verb: str) -> None:
    w = grievance()
    p = w.people["Alys"]
    first = p.concerns["Ruan"]
    clock.begin(w, Task(actor="Alys", verb=verb, target="Ruan"))
    assert w.tasks["Alys"].agreement == first.event
    struck = w.emit("Ruan", "injury", "Ruan struck Alys.", audience=["Alys", "Ruan"])
    relationships.react(w, "Alys", "Ruan", "harm", struck)
    before = p.bonds["Ruan"].resentment
    clock.advance(w, w.tasks["Alys"].due)
    c = p.concerns["Ruan"]
    assert c.event == struck and not c.settled and not c.questions
    assert p.bonds["Ruan"].resentment == before > 0
    assert any(e.kind == "blocked" and "original matter" in e.text for e in w.events)
    w.check()


def test_the_social_round_cannot_replace_a_personal_judgment_with_automatic_forgiveness() -> None:
    w = grievance()
    p = w.people["Alys"]
    p.traits["sociability"] = 24
    p.customs["fairness"] = 0
    c = p.concerns["Ruan"]
    w.at = DAY * c.due
    reflection.review(w, decisions.disabled, submit=clock.begin)
    assert c.response == "keep my distance"
    # Isolate a later ordinary visiting day, before that decision comes up again.
    w.at = 38 * DAY
    social.daily(w, submit=clock.begin)
    assert w.day < c.due and w.tasks["Alys"].verb == "visit" and w.tasks["Alys"].target != "Ruan"
    assert not c.settled and p.bonds["Ruan"].resentment
    w.check()
