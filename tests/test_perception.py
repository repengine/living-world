"""Who actually took part is independent of who happened to see the event."""

from pathlib import Path

import pytest
from operations import complete_activity

from living_world.application.journal import Ledger
from living_world.domain.knowledge import recall
from living_world.domain.state import Command, World
from living_world.settings.coast import opening
from living_world.simulation import appeals, clock, decisions, play


def shared(w: World, observer: str, other: str, number: int) -> bool:
    return any(
        m.event == number
        and m.shared
        and m.place == w.people[observer].town
        and m.site == w.people[observer].site
        for m in recall(w.people[observer], w.at, person=other, mutual=True)
    )


@pytest.mark.parametrize(
    "recipient_present,bystander_present", [(True, False), (True, True), (False, True)]
)
def test_participants_cannot_be_inferred_from_the_number_of_witnesses(
    recipient_present: bool, bystander_present: bool
) -> None:
    w = opening()
    n, k, b = "Ewan", "Iona", "Kit"
    if not recipient_present:
        w.people[k].site = "Inn"
    if not bystander_present:
        w.people[b].site = "Inn"
    event = w.emit(n, "gift", f"{n} held out a bag for {k}.", counterparty=k, audience=[n, k, b])
    assert shared(w, n, k, event) == shared(w, k, n, event) == recipient_present
    assert not shared(w, n, b, event) and not shared(w, b, n, event)
    assert any(m.event == event for m in w.people[b].memories) == bystander_present
    chart = w.people[n].directions.get(w.people[n].town)
    assert (chart is not None and "person:" + k in chart.destinations) == recipient_present


@pytest.mark.parametrize("witness", [False, True])
def test_the_same_real_handoff_is_remembered_with_and_without_a_carer(
    tmp_path: Path, witness: bool
) -> None:
    w = opening()
    donor, ward, carer = "Ewan", "Effie", "Iona"
    play.enter(w, donor, "")
    appeals.open_request(w, ward, "food", 1, donor, representative=carer, submit=clock.begin)
    if not witness:
        w.people[carer].site = "Inn"
    db = Ledger(tmp_path)
    db.start("home", w)
    rev, after = db.run("home", Command(kind="action", text=f"answer 1 food {ward}"))
    [event] = [e for e in db.history("home") if e.kind == "assistance"]
    assert after.at == 60 and event.movement and event.movement.recipient == ward
    assert set(event.met) == {donor, ward} and (carer in event.audience) == witness
    assert shared(after, donor, ward, event.number) and shared(after, ward, donor, event.number)
    assert not shared(after, carer, donor, event.number)
    assert any(e.number == event.number for e in db.history("home", viewer=carer)) == witness
    assert any("aid" in line for line in decisions.conversation(after, ward, donor, "Do you remember?"))
    assert not any(
        "aid" in line for line in decisions.conversation(after, carer, donor, "Do you remember?")
    )
    assert db.replay("home") == rev


def test_companions_share_one_visit_without_losing_each_others_role() -> None:
    w = opening()
    n, k = "Alys", "Ruan"
    complete_activity(w, n, "gather", "", k, 1)
    complete_activity(w, k, "accept", "", n, 1)
    attendees = set(w.tasks)
    assert len(attendees) > 2 and {n, k} <= attendees
    clock.advance(w, w.tasks[n].due)
    [meeting] = [e for e in w.events if e.kind == "gather"]
    assert attendees == set(meeting.met)
    for who in attendees:
        for other in attendees:
            if who != other:
                assert shared(w, who, other, meeting.number)
        assert sum(m.event == meeting.number for m in w.people[who].memories) == 1
    w.check()
