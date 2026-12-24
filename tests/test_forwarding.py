"""A person can respond only to the post they actually received."""

from pathlib import Path

import pytest

from living_world.application.journal import Ledger
from living_world.domain import Invalid
from living_world.domain.state import DAY, Command, H, Task, World
from living_world.domain.ties import bond
from living_world.settings.coast import opening
from living_world.simulation import ambitions, clock, correspondence, decisions, play


def through(db: Ledger, line: str, until: int) -> tuple[int, World]:
    revision, state = db.load(line)
    while state.at < until:
        before = state.at
        revision, state = db.run(line, Command(kind="wait", until=until))
        assert state.at > before
    return revision, state


@pytest.mark.parametrize("condition", ["intercepted", "replied", "declined"])
def test_the_same_question_can_go_missing_prompt_a_reply_or_go_unanswered(
    tmp_path: Path, condition: str
) -> None:
    w = opening(36)
    w.people["Bess"].skills["stealth"] = 3
    w.people["Ruan"].traits["sociability"] = 0 if condition == "declined" else 100
    question = "Are you still in port?"
    clock.begin(w, Task(actor="Alys", verb="write", target="Ruan", item=question))
    clock.advance(w, H)
    db = Ledger(tmp_path)
    db.start("sent", w)
    line = "post"
    db.enter("sent", line, actor="Bess")
    if condition == "intercepted":
        db.run(line, Command(kind="action", text="intercept letter for Ruan"))
    _, early = through(db, line, 7 * H - 1)
    assert not early.people["Ruan"].mailbox
    _, read = through(db, line, 7 * H)
    heard = condition != "intercepted"
    assert bool(read.people["Ruan"].awaiting) == heard
    assert bool(read.people["Bess"].mailbox) != heard
    _, choice = through(db, line, 14 * H)
    assert (bool(choice.tasks.get("Ruan") and choice.tasks["Ruan"].verb == "write")) == (
        condition == "replied"
    )
    rev, result = through(db, line, 21 * H)
    history = db.history(line, limit=10000)
    reviews = [e for e in history if e.kind == "letter decision" and e.actor == "Ruan"]
    if heard:
        [review] = reviews
        receipt = read.people["Ruan"].mailbox[0]
        assert receipt.at == 7 * H and question in receipt.text
        assert review.at == 14 * H and receipt.event in review.causes
        assert review.choice == ("reply" if condition == "replied" else "leave unanswered")
    else:
        assert not reviews and not result.people["Ruan"].mailbox
        [taken] = [e for e in history if e.kind == "letter intercepted"]
        assert taken.check and taken.check.result == "success" and taken.audience == ["Bess"]
    answer = [m for m in result.people["Alys"].mailbox if m.kind == "letter received"]
    assert bool(answer) == (condition == "replied")
    if answer:
        assert answer[0].at == 21 * H
        sent = next(e for e in history if e.actor == "Ruan" and e.kind == "letter sent")
        assert sent.changes == {"coins": -1, "hours": -1} and sent.at == 15 * H
    assert not any(question in e.text for e in db.history(line, viewer="Jon"))
    assert db.replay(line) == rev


def relocated(move: bool) -> World:
    w = opening()
    w.people["Alys"].addresses["Ruan"] = "Greyhaven"
    play.enter(w, "Ruan", "")
    for text in ["travel Alderwick", "migrate"] if move else ["travel Alderwick"]:
        play.step(w, Command(kind="action", text=text), decisions.disabled)
    assert w.people["Ruan"].town == "Alderwick"
    assert not w.society.forwarding
    while w.at < 2 * DAY + 1:
        play.step(w, Command(kind="wait", until=2 * DAY + 1), decisions.disabled)
    assert w.people["Alys"].addresses["Ruan"] == "Greyhaven"
    clock.begin(w, Task(actor="Alys", verb="write", target="Ruan", item="Where did you go?"))
    return w


@pytest.mark.parametrize("settled", [True, False])
def test_registration_reroutes_an_actual_letter_but_visiting_does_not(
    tmp_path: Path, settled: bool
) -> None:
    w = relocated(settled)
    line = "bag"
    db = Ledger(tmp_path)
    db.start(line, w)
    due = w.at + 7 * H
    _, first = through(db, line, due)
    [bag] = [m for m in first.society.notices if m.kind == "letter"]
    assert bag.address == bag.town == "Greyhaven" and bag.posted == due - 6 * H
    assert not first.people["Ruan"].mailbox
    assert bool(bag.relays) == settled and bag.expires == due + 7 * DAY
    if settled:
        [mark] = bag.relays
        assert mark.sent == due and mark.destination == "Alderwick"
        entry = first.society.forwarding["Greyhaven"]["Ruan"]
        assert entry.filing == mark.registration and entry.receipt > entry.filing
        forward = next(e for e in db.history(line) if e.number == mark.event)
        assert entry.receipt in forward.causes and not forward.audience
        broken = first.model_copy(deep=True)
        next(m for m in broken.society.notices if m.kind == "letter").relays[0].town = "Alderwick"
        with pytest.raises(Invalid, match="postal route"):
            broken.check()
    _, later = through(db, line, due + DAY - 1)
    assert not later.people["Ruan"].mailbox
    rev, delivered = through(db, line, due + DAY)
    recipient = delivered.people["Ruan"]
    assert bool(recipient.mailbox) == settled
    assert delivered.people["Alys"].addresses["Ruan"] == "Greyhaven"
    if settled:
        [receipt] = recipient.mailbox
        assert "Forwarded from Greyhaven" in receipt.text and "Where did you go?" in receipt.text
        event = next(e for e in db.history(line, viewer="Ruan") if e.number == receipt.event)
        assert set(bag.evidence()) <= set(event.causes)
    assert db.replay(line) == rev


def test_delivery_from_a_local_desk_survives_the_pass_closing_after_it_arrives() -> None:
    w = opening()
    p = w.people["Ruan"]
    p.town = "Alderwick"
    w.people["Alys"].addresses[p.name] = p.town
    clock.begin(w, Task(actor="Alys", verb="write", target=p.name, item="A note."))
    clock.advance(w, H)
    [letter] = [m for m in w.society.notices if m.kind == "letter"]
    p.away = True
    w.at = letter.due
    correspondence.deliver(w)
    assert letter.at_desk and not p.mailbox
    p.away = False
    w.blocked["road"] = w.day + 3
    w.at = letter.due
    correspondence.deliver(w)
    [note] = p.mailbox
    assert note.at == w.at and not w.society.notices


def test_expired_mail_returns_on_a_separate_round_without_disclosing_the_new_address() -> None:
    w = relocated(False)
    clock.advance(w, w.at + H)
    [letter] = [m for m in w.society.notices if m.kind == "letter"]
    w.at = letter.due
    correspondence.deliver(w)
    assert letter.at_desk is not None
    w.at = letter.expires
    correspondence.deliver(w)
    [reply] = [m for m in w.society.notices if m.kind == "returned"]
    assert reply.due == w.at + 6 * H and reply.address == "Greyhaven"
    sender = w.people["Alys"]
    assert len(sender.mailbox) == 1
    w.at = reply.due
    correspondence.deliver(w)
    sent, failed = sender.mailbox
    assert failed.kind == "letter returned" and failed.at > sent.at and "Alderwick" not in failed.text
    assert not w.people["Ruan"].mailbox


@pytest.mark.parametrize("suspended", [True, False])
def test_someone_who_misses_a_friend_must_reach_the_new_desk_before_posting(suspended: bool) -> None:
    w = opening(36)
    p = w.people["Alys"]
    b = bond(p, "Ruan")
    b.affection, b.trust = 80, 65
    w.people["Ruan"].town = p.addresses["Ruan"] = "Alderwick"
    w.services[p.town]["post"] = "Harbor"
    at = 40 * DAY + 14 * H
    w.at = at - 1
    if suspended:
        w.blocked["road"] = 41
    before = p.coins
    ambitions.assess(w, p.name, decisions.disabled)
    wish = p.development.aims["companionship"]
    clock.advance(w, at)
    assert w.tasks[p.name].verb == "move" and not wish.attempts
    arrive = w.tasks[p.name].due
    clock.advance(w, arrive)
    assert p.site == "Harbor" and not wish.attempts
    if suspended:
        assert p.name not in w.tasks and not p.mailbox and p.coins == before
        assert "pass is suspended" in wish.obstacle
        assert wish.review_event > wish.origin and wish.next_step == 41
        assert p.development.trigger == wish.review_event
    else:
        task = w.tasks[p.name]
        assert task.verb == "write" and task.due == arrive + H
        clock.advance(w, task.due)
        [sent] = p.mailbox
        assert p.coins == before - 1 and wish.attempt_sources == [sent.event]
        assert not wish.progress and not wish.proof and not wish.receipts
    w.check()


def test_reply_at_a_distant_desk_can_be_interrupted_without_losing_the_question() -> None:
    w = opening(36)
    p = w.people["Ruan"]
    p.traits["sociability"] = 100
    clock.begin(w, Task(actor="Alys", verb="write", target=p.name, item="Are you still in port?"))
    clock.advance(w, 7 * H)
    [question] = p.mailbox
    w.services[p.town]["post"] = "Inn"
    clock.advance(w, 14 * H)
    before = p.coins
    walk = w.tasks[p.name]
    assert walk.verb == "move" and walk.item == "Inn" and walk.due > w.at
    clock.advance(w, walk.due)
    writing = w.tasks[p.name]
    assert p.site == "Inn" and writing.agreement == question.event and writing.due == w.at + H
    assert writing.holds == {p.name: {"coins": 1}}
    w.services[p.town]["post"] = "Square"
    clock.advance(w, writing.due)
    assert p.mailbox == [question] and p.coins == before
    assert p.awaiting["Alys"] == question.event and p.name not in w.tasks
    assert not any(m.kind == "letter" for m in w.society.notices)
    w.check()


def test_another_question_arriving_during_writing_is_not_answered_retroactively() -> None:
    w = opening(36)
    p = w.people["Ruan"]
    p.traits["sociability"] = 100
    play.enter(w, "Alys", "")

    def wait(until: int) -> None:
        while w.at < until:
            play.step(w, Command(kind="wait", until=until), decisions.disabled)

    play.step(w, Command(kind="action", text="Write Ruan, Are you still in port?"), decisions.disabled)
    wait(7 * H + H // 2)
    play.step(w, Command(kind="action", text="Write Ruan, Will you travel?"), decisions.disabled)
    wait(14 * H)
    first = p.awaiting["Alys"]
    assert w.tasks[p.name].agreement == first
    wait(15 * H)
    old, new, sent = p.mailbox
    assert old.event == first and p.awaiting["Alys"] == new.event
    [reply] = [m for m in w.society.notices if m.kind == "letter"]
    assert reply.source == sent.event and reply.reply_to == first
    w.check()
