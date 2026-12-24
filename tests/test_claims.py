"""Confidence belongs to a witness and an issue, not to the number of retellings."""

import pytest
from operations import complete_activity

from living_world.domain import Invalid
from living_world.domain.claims import Evidence, learn, withdraw
from living_world.domain.state import H, World
from living_world.settings.coast import opening


def test_retraction_can_arrive_by_a_different_chain_after_restore() -> None:
    w = opening()
    person = "Sela"
    complete_activity(w, "Alys", "accuse", person, "Ruan")
    complete_activity(w, "Alys", "gossip", person, "Hale")
    complete_activity(w, "Ruan", "gossip", person, "Nell")
    p = w.people["Nell"]
    [original] = p.gossip
    assert not original.invented and original.claimant == "Alys" and original.author == "Ruan"
    assert original.confidence == original.route[-1].confidence < original.route[0].confidence
    assert [r.at for r in original.route] == [300, 900]
    before = p.reputation[person]
    complete_activity(w, "Hale", "gossip", person, "Nell")
    assert p.gossip == [original] and p.reputation[person] == before < 0
    complete_activity(w, "Alys", "correct", person, "Ruan")
    assert not original.withdrawn and not w.people["Hale"].gossip[-1].withdrawn
    complete_activity(w, "Alys", "gossip", person, "Hale")
    w = World.model_validate_json(w.model_dump_json())
    p = w.people["Nell"]
    assert not p.reports[original.origin].withdrawn
    complete_activity(w, "Hale", "gossip", person, "Nell")
    [heard] = p.beliefs["Sela / theft"].evidence
    assert heard.route == original.route and heard.withdrawn > heard.event
    assert [(s.speaker, s.listener) for s in heard.correction] == [("Alys", "Hale"), ("Hale", "Nell")]
    assert heard.correction[-1].at == w.at
    assert p.reputation[person] == 0 and "Hale" not in p.bonds
    assert "Sela / theft" not in w.people["Alys"].beliefs
    w.check()
    heard.correction[0].listener = "Ruan"
    with pytest.raises(Invalid, match="chain"):
        w.check()


def test_one_voice_cannot_swamp_a_denial_and_withdrawal_cannot_buy_goodwill() -> None:
    w = opening()
    p = w.people["Ruan"]
    p.reputation["Sela"] = -99
    complete_activity(w, "Sela", "deny", "", "Ruan")
    view = p.beliefs["Sela / theft"]
    [contrary] = view.evidence
    complete_activity(w, "Alys", "accuse", "Sela", "Ruan")
    level = view.confidence
    for _ in range(13):
        complete_activity(w, "Alys", "accuse", "Sela", "Ruan")
    assert view.status == "contested" and view.confidence == level
    assert len(view.sources()) == 2 and contrary in view.sources()
    assert p.reputation["Sela"] == -100
    assert w.at > H
    for _ in range(14):
        complete_activity(w, "Alys", "correct", "Sela", "Ruan")
    assert view.sources() == [contrary]
    assert p.reputation["Sela"] == -99 and "theft" not in w.counters
    w.check()


def test_two_people_can_attest_to_help_from_separate_experiences() -> None:
    w = opening()
    complete_activity(w, "Alys", "give", "food", "Ruan")
    complete_activity(w, "Ruan", "gossip", "Alys", "Nell")
    p = w.people["Nell"]
    belief = p.beliefs["Alys / aid"]
    old = p.reputation["Alys"]
    (first,) = belief.sources()
    assert first.basis and first.basis < first.origin
    assert w.events[first.basis - 1].met == ["Alys", "Ruan"]
    complete_activity(w, "Alys", "give", "food", "Hale")
    complete_activity(w, "Hale", "gossip", "Alys", "Nell")
    accounts = belief.sources()
    assert {e.claimant for e in accounts} == {"Ruan", "Hale"}
    assert len({e.basis for e in accounts}) == 2
    assert p.reputation["Alys"] > old > 0
    assert not p.bonds.get("Alys")
    w.check()


def test_witnesses_can_disagree_about_one_taking_but_identify_people_at_different_ones() -> None:
    w = opening(2)
    p = w.people["Ada"]
    for n in ["Hale", "Nell"]:
        w.people[n].skills["watch"] = 1
    complete_activity(w, "Mira", "steal", "food", "Ada")
    [incident] = [e for e in w.events if e.kind == "theft"]
    occasion = incident.occasion
    glimpse = incident.for_viewer("Ada")
    assert occasion and glimpse and not glimpse.actor
    # Set up the listener's existing opinion to test matching only.
    number = w.emit("Ada", "impression", "I thought it was Ruan.", audience=[])
    thought = Evidence(
        event=number,
        origin=number,
        author=p.name,
        via="inference",
        statement="I thought it was Ruan.",
        at=w.at,
        confidence=42,
        transferable=True,
        tentative=True,
        occasion=occasion,
    )
    suspicion = learn(p, "Ruan", "theft", thought)
    assert p.beliefs["Ruan / theft"].status == "likely"
    complete_activity(w, "Nell", "gossip", "Mira", "Ada")
    evidence = p.beliefs["Mira / theft"]
    assert suspicion.status == "contested" and evidence.status == "contested"
    first = evidence.evidence[0]
    assert first.basis == incident.number and first.origin > number
    assert first.occasion == occasion and occasion.describe() in first.statement
    complete_activity(w, "Hale", "gossip", "Mira", "Ada")
    assert {s.claimant for s in p.competing(suspicion)} == {"Nell", "Hale"}
    assert len({s.basis for s in p.competing(suspicion)}) == 1
    for field, replacement in (("minute", 0), ("site", "Inn"), ("affected", "Alys")):
        different = occasion.model_copy(update={field: replacement})
        number = w.emit("Ada", "impression", "A separate thought.", audience=[])
        unrelated = learn(
            p,
            "Sela",
            "theft",
            thought.model_copy(
                update={
                    "origin": number,
                    "event": number,
                    "at": w.at,
                    "subject": "Sela",
                    "occasion": different,
                }
            ),
        )
        assert unrelated.status == "likely" and not unrelated.alternatives
    assert len(suspicion.alternatives) == 2
    correction = w.emit("Ada", "reconsidered", "I no longer think it was Ruan.", audience=[])
    withdraw(p, thought, correction, [])
    assert not evidence.alternatives and p.beliefs["Mira / theft"].status == "likely"
    w.check()
    restored = World.model_validate_json(w.model_dump_json())
    restored.check()
    restored.people["Ada"].beliefs["Mira / theft"].alternatives.append(number)
    with pytest.raises(Invalid, match="Belief"):
        restored.check()
