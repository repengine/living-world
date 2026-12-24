"""A wish for company needs a shared encounter or an answer to one's own overture."""

from pathlib import Path

import pytest
from operations import through

from living_world.application.journal import Ledger
from living_world.domain import Invalid, development
from living_world.domain.state import DAY, Command, H, World
from living_world.domain.ties import bond
from living_world.settings.coast import opening
from living_world.simulation import ambitions, decisions, play


def apart() -> World:
    w = opening(36, day=40)
    p = w.people["Alys"]
    b = bond(p, "Ruan")
    b.affection, b.trust = 80, 65
    p.contacts["Ruan"] = 0
    p.addresses["Ruan"] = "Greyhaven"
    w.people["Ruan"].site = "Inn"
    return w


@pytest.mark.parametrize("response", ["write", "reply to"])
def test_only_a_delivered_answer_completes_the_exchange(tmp_path: Path, response: str) -> None:
    db = Ledger(tmp_path)
    db.start("apart", apart())
    line = "reader"
    db.enter("apart", line, actor="Ruan")
    _, arrived = through(db, line, 41 * DAY + 21 * H)
    wish = arrived.people["Alys"].development.aims["companionship"]
    [question] = arrived.people["Ruan"].mailbox
    assert wish.subject == "Ruan" and wish.attempt_sources == [question.posting]
    assert question.event > question.posting > wish.origin
    assert "reply to Alys" in play.notebook(arrived)["Letters"][0]
    text = f"{response} Alys, I have missed you too."
    with pytest.raises(Invalid):
        db.run(line, Command(kind="action", text=text))
    _, arrived = db.run(line, Command(kind="action", text="walk Square"))
    cost = arrived.people["Ruan"].coins
    _, sent = db.run(line, Command(kind="action", text=text))
    assert sent.at == arrived.at + H and sent.people["Ruan"].coins == cost - 1
    [letter] = [m for m in sent.society.notices if m.subject == "Ruan" and m.kind == "letter"]
    answer = response == "reply to"
    assert letter.reply_to == (question.event if answer else 0)
    assert letter.answers == (question.posting if answer else 0)
    assert ("Alys" in sent.people["Ruan"].awaiting) != answer
    assert not sent.people["Alys"].development.aims["companionship"].proof
    if answer:
        corrupt = World.model_validate_json(sent.model_dump_json())
        packet = next(m for m in corrupt.society.notices if m.source == letter.source)
        packet.answers = wish.origin
        with pytest.raises(Invalid):
            corrupt.check()
        with pytest.raises(Invalid, match="unanswered"):
            db.run(line, Command(kind="action", text=text))
    _, before = through(db, line, letter.due - 1)
    assert len(before.people["Alys"].mailbox) == 1
    revision, after = through(db, line, letter.due)
    p = after.people["Alys"]
    returned = p.mailbox[-1]
    assert returned.posting == letter.source and returned.answers == letter.answers
    assert "I have missed you too." in returned.text
    if answer:
        [met] = [a for a in p.development.former if a.interest == "companionship"]
        assert met.origin == wish.origin and met.proof == returned.event
        receipt = after.current_event(met.proof)
        assert receipt and {question.posting, letter.source} <= set(receipt.causes)
    else:
        assert p.development.aims["companionship"].proof == 0
        with pytest.raises(Invalid, match="attendance"):
            development.progress(after, p.name, "companionship", "Ruan", returned.event, 1, "A reply.")
    assert not any("missed you too" in e.text for e in db.history(line, viewer="Jon"))
    assert db.replay(line) == revision
    returned.posting = returned.event
    with pytest.raises(Invalid, match="envelope"):
        after.check()


def test_an_audience_is_not_proof_of_shared_company() -> None:
    w = apart()
    n, k = "Alys", "Ruan"
    ambitions.assess(w, n, decisions.disabled)
    a = w.people[n].development.aims["companionship"]
    seen = w.emit(n, "visit", "I saw the gathering.", audience=[n, k])
    with pytest.raises(Invalid, match="attendance"):
        development.progress(w, n, a.interest, k, seen, 1, "We met.")
    assert not a.progress and not a.receipts
    w.check()
