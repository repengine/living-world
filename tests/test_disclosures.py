"""People can independently keep quiet, warn, or correct someone they actually told."""

from pathlib import Path

import pytest
from operations import through, unidentified_loss

from living_world.application.journal import Ledger
from living_world.domain.state import DAY, H
from living_world.domain.ties import bond
from living_world.simulation import play, politics


@pytest.mark.parametrize("trust", [5, 80])
def test_a_player_can_hear_an_honest_mistake_and_its_correction(tmp_path: Path, trust: int) -> None:
    w = unidentified_loss()
    bond(w.people["Ada"], "Bess").trust = trust
    w.people["Hale"].labor = 0
    db = Ledger(tmp_path)
    db.start("loss", w)
    db.enter("loss", "friend", actor="Bess")
    _, before = through(db, "friend", 3 * H)
    warned = trust == 80
    original = before.people["Ada"]
    [case] = original.unknown.values()
    assert case.subject == "Ruan" and not before.people["Bess"].beliefs.get("Ruan / theft")
    if warned:
        t = before.tasks["Ada"]
        assert t.verb == "gossip" and t.target == "Bess" and t.agreement == case.interpretation
        assert t.due == before.at + 300
    _, heard = through(db, "friend", 3 * H + 300)
    notes = play.notebook(heard).get("What I have heard", [])
    assert any("Ada suspects Ruan" in x for x in notes) == warned
    early = heard.people["Bess"].beliefs.get("Ruan / theft")
    assert bool(early) == warned
    if early:
        [opinion] = early.sources()
        assert opinion.tentative and not opinion.invented and opinion.claimant == "Ada"
        assert not politics.fresh_evidence(heard, "Bess", "Ruan")
        assert heard.people["Bess"].reputation["Ruan"] < 0
    _, later = through(db, "friend", DAY + 3 * H)
    if warned:
        assert later.people["Ada"].beliefs["Ruan / theft"].status == "contested"
        assert later.people["Bess"].beliefs["Ruan / theft"].status != "contested"
        assert not later.people["Bess"].beliefs.get("Mira / theft")
    _, revised = through(db, "friend", DAY + 14 * H)
    private = revised.people["Ada"].unknown[case.seen].revised
    assert private and revised.people["Ada"].reputation["Ruan"] == 0
    if warned:
        assert revised.people["Bess"].reputation["Ruan"] < 0
        assert revised.tasks["Ada"].agreement == private
    rev, final = through(Ledger(tmp_path), "friend", DAY + 14 * H + 300)
    all_events = db.history("friend", limit=10000)
    decision = next(e for e in all_events if e.actor == "Ada" and e.kind == "disclosure considered")
    assert (decision.choice == "keep quiet") != warned
    assert case.interpretation in decision.causes and not decision.audience
    testimony = [
        e
        for e in all_events
        if e.actor in {"Nell", "Hale"} and e.kind == "testimony" and e.counterparty == "Ada"
    ]
    assert {e.actor for e in testimony} == {"Nell", "Hale"}
    for account in testimony:
        assert account.resolution and account.resolution.completed and account.resolution.elapsed == 300
        review = next(e for e in all_events if e.number == account.resolution.decision)
        assert review.kind == "disclosure considered" and case.seen in review.causes
    assert set(e.number for e in testimony) <= set(
        next(e for e in all_events if e.number == private).causes
    )
    visible = db.history("friend", limit=10000, viewer="Bess")
    assert not any(e.number in (case.interpretation, private) for e in visible)
    assert not any("Mira in connection" in e.text for e in visible)
    corrections = [e for e in visible if e.kind == "correction" and e.actor == "Ada"]
    assert bool(corrections) == warned
    if warned:
        [correction] = corrections
        record = final.people["Bess"].reports[case.interpretation]
        assert record.withdrawn == correction.number and record.confidence == opinion.confidence
        assert final.people["Bess"].reputation["Ruan"] == 0
        assert not final.people["Bess"].concerns.get("Ada")
        assert any("corrected" in x for x in play.notebook(final)["What I have heard"])
    assert db.replay("friend") == rev
