"""The beneficiary of a request may be unaware of all or part of the conversation."""

from pathlib import Path

import pytest
from operations import complete_activity

from living_world.application.journal import Ledger
from living_world.domain import Invalid, accounts
from living_world.domain.state import Command, H, Task, World
from living_world.settings.coast import opening
from living_world.simulation import appeals, clock


def family(*, asleep: bool, others: bool = False, player: str = "") -> World:
    w = opening()
    w.player = player
    if not others:
        for name in w.living():
            if name not in {"Iona", "Kit", "Ruan"}:
                w.people[name].away = True
    if asleep:
        clock.begin(w, Task(actor="Kit", verb="rest"))
    appeals.open_request(w, "Kit", "food", 1, "Ruan", representative="Iona", submit=clock.begin)
    return w


@pytest.mark.parametrize("asleep", [True, False])
def test_whose_request_went_unanswered(tmp_path: Path, asleep: bool) -> None:
    w = family(asleep=asleep)
    a = w.appeals["Kit"]
    child = w.people[a.person]
    assert (a.person in a.witnesses) == (not asleep)
    assert child.last_appeal == (0 if asleep else a.source)
    assert ("Kit" in w.next_appeal) == (not asleep)
    complete_activity(w, "Ruan", "leave", units=2)
    db = Ledger(tmp_path)
    db.start("departure", w)
    rev, later = db.run("departure", Command(kind="advance", until=a.due))
    [failure] = [e for e in later.events if e.kind == "unmet" and e.actor == "Kit"]
    assert a.source in failure.causes and failure.at == a.due == 18 * H
    assert failure.audience == (["Iona"] if asleep else ["Iona", "Kit"])
    assert any(
        m.event == failure.number and m.kind == "care request unmet"
        for m in later.people["Iona"].memories
    )
    child = later.people["Kit"]
    assert child.last_appeal == (0 if asleep else failure.number)
    assert any(m.event == failure.number for m in child.memories) == (not asleep)
    assert "Kit" not in later.appeals and db.replay("departure") == rev


def test_hearing_a_later_request_gives_no_earlier_memory(tmp_path: Path) -> None:
    w = family(asleep=True, others=True)
    a = w.appeals["Kit"]
    assert not a.heard("Kit", a.source)
    complete_activity(w, "Ruan", "leave", units=2)
    db = Ledger(tmp_path)
    db.start("neighbors", w)
    rev, later = db.run("neighbors", Command(kind="advance", until=a.due))

    def event(kind: str) -> int:
        [e] = [e for e in later.events if e.kind == kind and "Iona" in e.audience]
        return e.number

    review, follow, hand, done = map(
        event, ("help review", "further request", "assistance", "resolved")
    )
    assert review < follow < hand < done
    renewed = later.current_event(follow)
    delivery = later.current_event(hand)
    assert (
        renewed and review in renewed.causes and "Kit" in renewed.audience and renewed.actor == "Iona"
    )
    assert (
        delivery
        and delivery.actor != "Ruan"
        and follow in delivery.causes
        and delivery.changes["food"] == 1
    )
    p = later.people["Kit"]
    assert p.last_appeal == done and not any(m.event == a.source for m in p.memories)
    assert any(m.event == hand and m.other == delivery.actor and m.kind == "aid" for m in p.memories)
    assert any(m.event == done and m.kind == "resolved" for m in p.memories)
    assert db.replay("neighbors") == rev


def test_awareness_must_match_the_observed_exchange() -> None:
    w = family(asleep=True)
    a = w.appeals["Kit"]
    a.received[a.source].append("Kit")
    with pytest.raises(Invalid, match="Invalid request"):
        w.check()


@pytest.mark.parametrize("heard", [True, False])
def test_only_the_author_who_received_the_explanation_can_extend_it(heard: bool) -> None:
    w = family(asleep=False, player="Ruan")
    complete_activity(w, "Ruan", "volunteer", target="Kit")
    if not heard:
        clock.begin(w, Task(actor="Iona", verb="rest"))
    accounts.consume(w, "Ruan", "food", w.people["Ruan"].inventory["food"])
    complete_activity(w, "Ruan", "explain", target="Kit")
    clock.advance(w, H)
    w = World.model_validate_json(w.model_dump_json())
    a = w.appeals["Kit"]
    explanation = a.blocked["Ruan"]
    assert a.heard("Kit", explanation) and a.heard("Iona", explanation) == heard
    with pytest.raises(Invalid, match="Only the requester"):
        complete_activity(w, "Kit", "delay", target="Ruan")
    if not heard:
        with pytest.raises(Invalid, match="Only the requester"):
            complete_activity(w, "Iona", "delay", target="Ruan")
    clock.advance(w, a.due)
    assert not any(e.actor == "Kit" and e.kind == "extension" for e in w.events)
    if heard:
        [extension] = [e for e in w.events if e.kind == "extension"]
        assert extension.actor == "Iona" and explanation in extension.causes
        assert a.revised and a.due == 30 * H and a.heard("Ruan", extension.number)
    else:
        assert "Kit" not in w.appeals and not a.revised
        assert w.people["Iona"].concerns["Ruan"].kind == "betrayal"
        assert "Ruan" not in w.people["Kit"].concerns
    w.check()
