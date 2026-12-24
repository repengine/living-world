"""Posting, carrying, believing and correcting are separate events."""

from pathlib import Path

import pytest
from operations import complete_activity, through

from living_world.application.journal import Ledger
from living_world.domain import Invalid, accounts
from living_world.domain.state import Command, H, Task, World
from living_world.domain.ties import bond
from living_world.settings.coast import opening
from living_world.simulation import clock, politics, statements


def removed_creditor() -> World:
    w = opening(2)
    for who in ("Nell", "Alys"):
        w.people[who].addresses["Ruan"] = "Greyhaven"
    accounts.transfer(w, "Mira", "outside", "coins", w.people["Mira"].coins)
    complete_activity(w, "Ruan", "lend", target="Mira", units=4)
    complete_activity(w, "Ruan", "move", item="Inn")
    w.people["Nell"].skills["watch"] = 2
    bond(w.people["Ruan"], "Nell").trust = 90
    complete_activity(w, "Mira", "steal", "food", "Ada")
    assert not politics.fresh_evidence(w, "Ruan", "Mira")
    return w


@pytest.mark.parametrize("second", [True, False])
def test_later_word_to_a_creditor_preserves_an_independent_source(tmp_path: Path, second: bool) -> None:
    w = removed_creditor()
    before = w.people["Alys"].coins
    n = "Ruan"
    if second:
        e = next(x for x in w.people["Nell"].reports.values() if x.kind == "theft")
        clock.begin(w, statements.letter(w, "Nell", n, e))
    db = Ledger(tmp_path)
    db.start("debt", w)
    db.enter("debt", "writer", actor="Alys")
    for act in (
        "invent theft by Mira to Hale",
        "mail account of theft by Mira to Ruan",
        "mail withdrawal of theft by Mira to Ruan",
    ):
        _, posted = db.run("writer", Command(kind="action", text=act))
    assert posted.people["Alys"].coins == before - 2 and posted.at == w.at + 300 + 2 * H
    topic = "Mira / theft"
    assert topic not in posted.people[n].beliefs
    first, second_post = [m for m in posted.society.notices if m.subject == "Alys"]
    assert first.account and not first.account.amendment
    assert second_post.account and second_post.account.amendment == "retracted"
    assert "invent" not in first.text + second_post.text
    _, heard = through(db, "writer", first.due)
    q = heard.people[n]
    earlier = q.beliefs[topic].sources()
    assert {x.claimant for x in earlier} == ({"Nell", "Alys"} if second else {"Alys"})
    if second:
        assert earlier[0].confidence > earlier[1].confidence
    [account] = [x for x in earlier if x.claimant == "Alys"]
    [leg] = account.route
    assert leg.via == "letter" and leg.sent == first.source and leg.posted == first.posted
    assert leg.at == first.due and leg.event > second_post.source
    rev, later = through(Ledger(tmp_path), "writer", second_post.due)
    p = later.people[n]
    view = p.beliefs[topic]
    assert {e.claimant for e in view.sources()} == ({"Nell"} if second else set())
    corrected = p.reports[account.origin]
    assert corrected.withdrawn and corrected.route == account.route
    assert corrected.correction[-1].sent == second_post.source
    assert q.reputation["Mira"] < p.reputation["Mira"] <= 0 and (p.reputation["Mira"] < 0) == second
    assert later.people["Mira"].debts[n] == 4 and not politics.fresh_evidence(later, n, "Mira")
    assert "Alys" not in p.awaiting and "Nell" not in p.awaiting
    assert db.replay("writer") == rev
    first.account.confidence = 99
    with pytest.raises(Invalid, match="postal route"):
        posted.check()


def posted_account(tmp_path: Path) -> tuple[Ledger, World]:
    w = opening(36)
    w.people["Bess"].skills["stealth"] = 3
    db = Ledger(tmp_path)
    db.start("town", w)
    db.enter("town", "speaker", actor="Alys")
    for act in ("assert tampering by Sela to Hale", "mail account of tampering by Sela to Ruan"):
        _, sent = db.run("speaker", Command(kind="action", text=act))
    return db, sent


def test_a_correction_that_overtakes_a_letter_prevents_stale_belief(tmp_path: Path) -> None:
    db, w = posted_account(tmp_path)
    [letter] = w.society.notices
    assert letter.account
    _, first = db.run("speaker", Command(kind="action", text="withdraw tampering by Sela to Ruan"))
    [early] = first.people["Ruan"].withdrawals.values()
    assert early.origin == letter.account.origin and early.route[0].at == w.at + 300
    rev, late = through(Ledger(tmp_path), "speaker", letter.due)
    q = late.people["Ruan"]
    assert q.mailbox and q.mailbox[-1].at == letter.due
    assert "Sela / tampering" not in q.beliefs and "Sela" not in q.reputation
    assert q.withdrawals[early.origin] == early and db.replay("speaker") == rev


def test_a_thief_can_read_the_account_but_cannot_receive_for_the_addressee(tmp_path: Path) -> None:
    db, w = posted_account(tmp_path)
    [letter] = w.society.notices
    clock.begin(w, Task(actor="Bess", verb="intercept", target="Ruan"))
    clock.advance(w, w.tasks["Bess"].due)
    [e] = w.people["Bess"].beliefs["Sela / tampering"].evidence
    assert e.route[-1].listener == "Bess" and e.route[-1].sent == letter.source
    assert not w.people["Ruan"].mailbox
    assert "Sela / tampering" not in w.people["Ruan"].beliefs
    assert "Bess" not in w.people["Alys"].assertions[e.origin].passed
    assert "Sela / tampering" not in w.people["Jon"].beliefs
    w.check()


def test_a_correction_during_writing_frees_the_fee_and_blocks_the_dispatch() -> None:
    w = opening()
    complete_activity(w, "Alys", "accuse", "Sela", "Ruan")
    author = w.people["Ruan"]
    cash = author.coins
    t = statements.letter(w, author.name, "Bess", author.gossip[-1])
    clock.begin(w, t)
    assert author.coins == cash - 1
    complete_activity(w, "Alys", "correct", "Sela", "Ruan")
    clock.advance(w, t.due)
    result = next(e for e in w.events if e.actor == author.name and e.kind == "blocked")
    assert result.resolution and not result.resolution.completed and result.resolution.elapsed == H
    assert not w.society.notices and not author.mailbox and author.coins == cash
    assert not w.people["Bess"].reports
    w.check()
