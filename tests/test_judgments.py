"""A decision can turn on a person passed over, a contradiction or a retraction."""

from pathlib import Path

import pytest
from operations import complete_activity

from living_world.application.journal import Ledger
from living_world.domain import accounts
from living_world.domain.judgments import assess
from living_world.domain.state import Command, H, Task, World
from living_world.domain.ties import bond
from living_world.settings.coast import opening
from living_world.simulation import appeals, clock, play, politics


def tools_due(corrected: bool, rested: bool) -> World:
    """Hold contact, freely available parts and elapsed time fixed through the disclosure."""
    w = opening()
    p = w.people["Bess"]
    p.traits["pride"] = 100
    w.economy.assets[w.economy.tools[p.name]].condition = 1
    shop = p.town + " market"
    accounts.consume(w, shop, "parts", w.economy.stock[shop]["parts"])
    for k, trust in (("Ruan", 8), ("Mira", 6)):
        bond(p, k).trust = trust
        q = w.people[k]
        accounts.endow(w, k, 0, {"parts": 10})
        q.traits["empathy"] = 100
        bond(q, p.name).trust = 20
    complete_activity(w, "Hale", "accuse", "Ruan", p.name)
    if corrected:
        complete_activity(w, "Hale", "correct", "Ruan", p.name)
    else:
        clock.advance(w, 600)
    for actor in ("Bess", "Ruan", "Mira"):
        clock.begin(w, Task(actor=actor, verb="carry", item="water", units=3))
    clock.advance(w, w.at + H)
    if rested:
        for actor in ("Ruan", "Mira"):
            clock.begin(w, Task(actor=actor, verb="rest", units=4))
    return w


@pytest.mark.parametrize("corrected,rested", [(False, True), (True, True), (True, False)])
def test_a_different_contact_only_matters_if_someone_can_still_respond(
    tmp_path: Path, corrected: bool, rested: bool
) -> None:
    w = tools_due(corrected, rested)
    n = "Bess"
    [account] = w.people[n].beliefs["Ruan / theft"].evidence
    assert not politics.fresh_evidence(w, n, "Ruan")
    db = Ledger(tmp_path)
    db.start("shop", w)
    _, evening = db.run("shop", Command(kind="advance", until=20 * H + 300))
    [review] = [e for e in evening.events if e.actor == n and e.kind == "help review"]
    assert evening.appeals[n].peer == "Corin"
    assert not evening.people[n].inventory.get("parts")
    assert review.audience == [n]
    if rested:
        assert account.reference in review.causes
        assert review.changes["Ruan"] == (8 if corrected else 4)
        assert review.changes["Mira"] == 6
        assert review.choice == ("Ruan" if corrected else "Mira")
        second = evening.tasks[n]
        assert second.decision == review.number and second.target == review.choice
    else:
        assert not review.choice
        assert all(evening.tasks[k].rest for k in ("Mira", "Ruan"))
    rev, end = Ledger(tmp_path).run("shop", Command(kind="advance", until=22 * H))
    assert end.people[n].inventory.get("parts", 0) == int(rested)
    assert not end.counters.get("theft")
    receipts = [e for e in end.events if e.kind == "assistance" and n in e.audience]
    if rested:
        [receipt] = receipts
        assert receipt.actor == review.choice and receipt.resolution and receipt.resolution.elapsed > 0
        assert review.number in receipt.causes and receipt.changes["parts"] == 1
    else:
        assert not receipts and any(e.kind == "unmet" and e.actor == n for e in end.events)
    rev, worked = db.run("shop", Command(kind="advance", until=32 * H))
    if rested:
        [choice] = [e for e in worked.events if e.kind == "repair decision" and e.actor == n]
        assert (
            choice.choice == "personal"
            and choice.changes["methods"] == 2
            and not choice.changes["cost"]
        )
        assert not worked.people[n].inventory.get("parts") and worked.people[n].inventory["scrap"] == 1
        [repair] = [e for e in worked.events if e.kind == "repair" and e.actor == n]
        assert repair.resolution and repair.resolution.decision == choice.number
    assert db.replay("shop") == rev


def test_compact_account_recovers_dissent_and_the_current_correction_after_reload() -> None:
    w = opening()
    complete_activity(w, "Sela", "deny", "", "Ruan")
    n = "Ruan"
    q = w.people[n]
    key = "Sela / theft"
    [denial] = q.beliefs[key].sources()
    complete_activity(w, "Alys", "accuse", "Sela", n)
    old = q.beliefs[key].confidence
    for _ in range(13):
        complete_activity(w, "Alys", "accuse", "Sela", n)
    assert denial.event not in {m.event for m in q.memories}
    assert old == q.beliefs[key].confidence
    complete_activity(w, "Hale", "accuse", "Sela", n)
    assert q.beliefs[key].confidence > old
    complete_activity(w, "Hale", "correct", "Sela", n)
    w = World.model_validate_json(w.model_dump_json())
    play.enter(w, n, "")
    q = w.people[n]
    b = q.beliefs[key]
    summary = assess(q, b)
    assert denial.event in summary.sources()
    assert b.confidence == old and b.status == "contested"
    assert len(summary.sources()) == 3
    [note] = play.notebook(w)["What I have heard"]
    assert "Sela disputed" in note and note.count("Alys reported") == 1
    assert "Hale reported" in note and "corrected" in note
    w.check()


def test_a_carer_cannot_cite_the_wards_private_testimony() -> None:
    w = opening()
    complete_activity(w, "Nell", "accuse", "Ruan", "Kit")
    private = w.people["Kit"].gossip[-1].event
    complete_activity(w, "Hale", "accuse", "Ruan", "Iona")
    known = w.people["Iona"].gossip[-1].event
    appeals.open_request(w, "Kit", "food", 1, "Ruan", representative="Iona", submit=clock.begin)
    request = w.events[w.appeals["Kit"].source - 1]
    assert request.actor == "Iona" and known in request.causes and private not in request.causes
