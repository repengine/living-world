"""An incomplete observation can lead to an honest mistake or to withholding judgment."""

import pytest
from operations import complete_activity

from living_world.domain import Invalid
from living_world.domain.state import DAY, H, Task, World
from living_world.settings.coast import opening
from living_world.simulation import clock, politics


def loss(contacts: tuple[str, ...] = ("Ruan",)) -> World:
    w = opening(2)
    w.people["Ada"].traits["risk"] = 90
    for n in ("Nell", "Hale"):
        w.people[n].skills["watch"] = 2
    for name in contacts:
        complete_activity(w, "Ada", "give", "food", name)
    complete_activity(w, "Mira", "steal", "food", "Ada")
    return w


@pytest.mark.parametrize("contacts", [(), ("Ruan",), ("Ruan", "Alys")])
def test_prior_contact_is_a_possible_lead_but_cannot_authorize_an_arrest(
    contacts: tuple[str, ...],
) -> None:
    w = loss(contacts)
    p = w.people["Ada"]
    [case] = p.unknown.values()
    assert {x.name for x in case.leads} == set(contacts)
    prior = case.text
    assert not case.interpretation and "Mira" not in prior
    clock.advance(w, 3 * H)
    e = w.current_event(case.interpretation)
    assert e and e.choice == ("Ruan" if len(contacts) == 1 else "unidentified")
    assert {case.seen, *(x.source for x in case.leads)} <= set(e.causes)
    assert bool(case.subject) == (len(contacts) == 1)
    assert case.text == prior
    if case.subject:
        thought = p.reports[case.interpretation]
        assert thought.tentative and not thought.invented and thought.via == "inference"
        assert thought.basis == case.seen and thought.occasion == case.occasion
        with pytest.raises(Invalid, match="evidence"):
            clock.begin(w, Task(actor="Ada", verb="arrest", target="Ruan"))
    assert not w.civic.imprisoned and not w.civic.suspicion.get("Ada")
    w.check()


def test_contradiction_weakens_an_impression_before_it_is_retracted() -> None:
    w = loss()
    p = w.people["Ada"]
    clock.advance(w, 3 * H)
    [case] = p.unknown.values()
    initial = p.reputation["Ruan"]
    complete_activity(w, "Nell", "gossip", "Mira", "Ada")
    clock.advance(w, 14 * H)
    first = w.current_event(case.review)
    assert first and first.choice == "uncertain"
    assert initial < p.reputation["Ruan"] < 0 and not case.revised
    assert p.beliefs["Ruan / theft"].status == "contested"
    w = World.model_validate_json(w.model_dump_json())
    complete_activity(w, "Hale", "gossip", "Mira", "Ada")
    p = w.people["Ada"]
    clock.advance(w, DAY + 3 * H)
    restored = p.unknown[case.seen]
    event = w.current_event(restored.revised)
    assert event and event.choice == "withdraw" and first.number in event.causes
    assert p.reputation["Ruan"] == 0 and p.reputation["Mira"] < 0
    assert p.reports[case.interpretation].withdrawn == event.number
    assert restored.text == case.text and restored.interpretation == case.interpretation
    assert not politics.fresh_evidence(w, "Ada", "Mira")
    w.check()
    restored.seen += 1
    with pytest.raises(Invalid, match="observation"):
        w.check()


@pytest.mark.parametrize("risk", [10, 90])
def test_a_letter_disappears_nearby_but_the_address_stays_private(risk: int) -> None:
    w = opening(4)
    p = w.people["Nell"]
    p.traits["risk"] = risk
    w.people["Bess"].skills["stealth"] = 3
    p.skills["watch"] = 3
    complete_activity(w, "Alys", "write", "Are you still in port?", "Ruan")
    clock.begin(w, Task(actor="Bess", verb="intercept", target="Ruan"))
    clock.advance(w, 2 * H - 120)
    complete_activity(w, p.name, "give", "food", "Bran")
    clock.advance(w, 3 * H)
    [case] = p.unknown.values()
    assert case.subject == ("Bran" if risk == 90 else "")
    assert case.occasion.action == "tampering" and not case.occasion.affected
    assert not p.mailbox
    assert "Ruan" not in str(case) and "Bess" not in str(case)
    assert ("Bran / tampering" in p.beliefs) == (risk == 90)
    w.check()
