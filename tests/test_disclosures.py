"""People can independently keep quiet, warn, or correct someone they actually told."""

from pathlib import Path

import pytest
from operations import through, unidentified_loss

from living_world.application.journal import Ledger
from living_world.domain import accounts
from living_world.domain.state import DAY, H
from living_world.domain.ties import bond
from living_world.settings.coast import opening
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


@pytest.mark.parametrize("cash", [0, 1, 13])
def test_a_distant_warning_and_later_correction_require_separate_journeys(
    tmp_path: Path, cash: int
) -> None:
    w = opening(2)
    p = w.people["Ada"]
    recipient = w.people["Bess"]
    recipient.town = w.towns[1]
    p.addresses["Bess"] = recipient.town
    w.services[p.town]["post"] = "Hall"
    w = unidentified_loss(initial=w)
    bond(p, "Bess").trust = 80
    w.people["Hale"].labor = 0
    if p.coins != cash:
        accounts.transfer(w, p.name, "outside", "coins", p.coins - cash)
    db = Ledger(tmp_path)
    db.start("loss", w)
    db.enter("loss", "friend", actor="Bess")
    rev, decided = through(db, "friend", 3 * H)
    profile = decided.people[p.name]
    [matter] = profile.unknown.values()
    assert matter.subject == "Ruan"
    choices = [
        e
        for e in db.history("friend", limit=1000)
        if e.actor == p.name and e.kind == "disclosure considered"
    ]
    assert bool(choices) == bool(cash)
    if cash < 2:
        assert not (profile.reports[matter.interpretation].passed or profile.mailbox)
        if cash:
            [choice] = choices
            assert choice.choice == "keep quiet" and any("by post" in k for k in choice.changes)
        assert db.replay("friend") == rev
        return
    [plan] = choices
    assert "by post" in plan.choice and "Alderwick" in plan.choice
    assert decided.tasks[p.name].verb == "move"
    _, sent = through(db, "friend", 5 * H)
    [first] = [m for m in sent.society.notices if m.subject == p.name]
    assert first.posted > plan.at + H and first.due == first.posted + DAY
    topic = "Ruan / theft"
    assert topic not in sent.people["Bess"].beliefs
    _, late = through(db, "friend", 3 * DAY)
    [correction] = [m for m in late.society.notices if m.subject == p.name]
    assert late.people[p.name].unknown[matter.seen].revised
    assert correction.account and correction.account.amendment == "withdrawn"
    assert late.blocked["road"] > late.day and correction.due > correction.posted + DAY
    assert late.people["Bess"].beliefs[topic].sources()
    assert not late.people["Bess"].beliefs.get("Mira / theft")
    rev, last = through(Ledger(tmp_path), "friend", 5 * DAY)
    record = last.people["Bess"].reports[matter.interpretation]
    assert record.withdrawn and record.route[0].sent == first.source
    assert record.correction[0].sent == correction.source and record.correction[0].at > correction.due
    assert not last.people["Bess"].beliefs[topic].sources()
    letters = [
        e for e in db.history("friend", limit=20000) if e.kind == "letter sent" and e.actor == p.name
    ]
    assert len(letters) == 2
    for e in letters:
        assert e.site == "Hall" and e.changes["coins"] == -1
        assert e.resolution and e.resolution.completed and e.resolution.elapsed == H
    assert db.replay("friend") == rev
