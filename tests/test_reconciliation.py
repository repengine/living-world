"""A possible reason to forgive needs a contribution in the right direction."""

import pytest
from operations import complete_activity

from living_world.domain import DAY, Invalid
from living_world.domain.recollection import recall
from living_world.domain.state import World
from living_world.domain.ties import bond
from living_world.settings.coast import opening
from living_world.simulation import clock, decisions, reflection, relationships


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
