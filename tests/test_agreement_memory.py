"""Keeping an undertaking in mind is separate from knowing its outcome."""

from pathlib import Path

import pytest
from operations import complete_activity, through
from test_undertakings import fieldwork

from living_world.application.journal import Ledger
from living_world.domain import DAY, Invalid, accounts, agreements
from living_world.domain.recollection import situation
from living_world.domain.state import Command, H, Task, World
from living_world.settings.coast import opening
from living_world.simulation import activities, clock, decisions, exchange, play, social


def sharing() -> World:
    w = opening()
    complete_activity(w, "Ruan", "project", "gather", "Alys")
    complete_activity(w, "Alys", "accept", "", "Ruan")
    complete_activity(w, "Ruan", "contribute", "", "Alys")
    play.enter(w, "Ruan", "")
    return w


@pytest.mark.parametrize("action", ["", "walk to Inn", "rest 3"])
def test_only_a_witness_sees_the_other_share_being_made(tmp_path: Path, action: str) -> None:
    """Control the work, vary what an actual player can see and later collect."""
    w = sharing()
    n, k = "Ruan", "Alys"
    p = w.people[n]
    src = w.society.offers[0].accepted
    initial = p.inventory["food"]
    [first] = p.obligations[src].progress
    assert first.source == n and first.occurrence == "contribution"
    assert src not in w.people["Nell"].obligations
    prior = play.notebook(w)["Commitments"][0]
    assert first.text in prior and src in situation(w, n).events
    clock.begin(w, Task(actor=k, verb="contribute", target=n))
    due = w.tasks[k].due
    db = Ledger(tmp_path)
    db.start("joint", w)
    if action:
        db.run("joint", Command(kind="action", text=action))
    rev, after = through(db, "joint", due)
    [finished] = [e for e in db.history("joint", limit=after.serial) if e.kind == "joint work"]
    assert finished.at == due and finished.changes["food"] > 0
    assert not after.society.offers and src not in after.people[k].obligations
    if not action:
        assert finished.for_viewer(n) and src not in situation(after, n).events
        assert after.people[n].inventory["food"] > initial and not after.society.deposits
    else:
        assert not finished.for_viewer(n) and after.people[n].inventory["food"] == initial
        [store] = after.society.deposits
        amount = after.economy.stock[store]["food"]
        assert amount > 0
        if action == "walk to Inn":
            assert src in situation(after, n).events and src not in after.people[n].pickups
            assert play.notebook(after)["Commitments"][0] == prior
            assert after.people[n].obligations[src].progress == [first]
            assert "contribute Alys" not in play.suggestions(after)
            _, after = Ledger(tmp_path).run("joint", Command(kind="action", text="walk to Square"))
        notice = after.people[n].pickups[src]
        assert notice.amount == amount and src not in situation(after, n).events
        assert after.people[n].inventory["food"] == initial
        [news] = [
            e for e in db.history("joint", viewer=n, limit=after.serial) if e.number == notice.evidence
        ]
        assert news and src in news.causes and news.at > finished.at and news.site == finished.site
        rev, received = db.run("joint", Command(kind="action", text="collect"))
        assert received.people[n].inventory["food"] == initial + amount
        assert not received.society.deposits and src not in received.people[n].pickups
    assert Ledger(tmp_path).replay("joint") == rev


def hired() -> World:
    w = opening()
    accounts.endow(w, "Jon", 20, {"grain": 3, "fuel": 1})
    complete_activity(w, "Jon", "hire", "hearth", "Vera", 8)
    play.enter(w, "Jon", "")
    w.at = DAY + 6 * H
    return w


def test_reserving_a_shift_does_not_erase_the_appointment() -> None:
    w = hired()
    src = w.economy.contracts[0].source
    initial = play.notebook(w)["Commitments"][0]
    assert "8 coins" in initial and "Vera" in initial
    exchange.contracts(w, submit=clock.begin)
    job = w.tasks["Vera"]
    assert not w.economy.contracts and job.agreement == src
    clock.advance(w, job.due - 1)
    assert play.notebook(w)["Commitments"][0] == initial
    assert src in situation(w, "Vera").events and src in situation(w, "Jon").events
    activities.stop(w, "Vera", suspend=True)
    restored = World.model_validate_json(w.model_dump_json())
    assert play.notebook(restored)["Commitments"][0] == initial
    activities.resume(restored, "Vera")
    restored.stopping = 0
    clock.advance(restored, restored.at + 1)
    assert restored.economy.wages["Vera"] == 8
    for person in ("Jon", "Vera"):
        assert src not in situation(restored, person).events
    restored.check()


def test_a_missed_shift_does_not_send_a_distant_employer_the_result() -> None:
    w = hired()
    src = w.economy.contracts[0].source
    w.people["Jon"].site = "Inn"
    exchange.contracts(w, submit=clock.begin)
    event = w.events[-1]
    assert event.kind == "lapsed contract" and event.audience == ["Vera"]
    assert not w.economy.contracts and src not in situation(w, "Vera").events
    assert src in situation(w, "Jon").events and "Vera" in play.notebook(w)["Commitments"][0]
    assert not agreements.open_business(w.people["Jon"], 2 * DAY)
    w.check()


def test_a_heard_response_replaces_a_proposal_and_only_the_original_terms_count() -> None:
    w = opening()
    complete_activity(w, "Alys", "pledge", "coins", "Hale", 3)
    play.enter(w, "Hale", "")
    assert "Pending" in play.notebook(w)["Commitments"][0]
    another = w.model_copy(deep=True)
    play.step(another, Command(kind="action", text="decline Alys"), decisions.disabled)
    assert not another.people["Hale"].obligations and not another.people["Alys"].obligations
    play.step(w, Command(kind="action", text="accept Alys"), decisions.disabled)
    complete_activity(w, "Alys", "fulfill", "coins", "Hale", 1)
    entry = next(iter(w.people["Hale"].obligations.values()))
    assert entry.agreed and "1 of 3" in entry.reminder()
    one = entry.reminder()
    for other, visible in (("Hale", True), ("Nell", False)):
        assert (one in decisions.conversation(w, "Alys", other, "our agreement")) == visible
        assert (one in decisions.recollections(w, "Alys", other, "our agreement")) == visible
        assert (
            decisions.speech(w, "Alys", other, "our agreement", decisions.disabled) == one
        ) == visible
    assert one not in str(decisions.personal(w, "Alys", observed=True))
    w.check()
    entry.progress.append(entry.progress[0].model_copy())
    with pytest.raises(Invalid, match="witnessed part"):
        w.check()
    entry.progress.pop()
    entry.terms.units += 1
    with pytest.raises(Invalid, match="original meeting"):
        w.check()


@pytest.mark.parametrize("displaced", [True, False])
def test_an_order_from_elsewhere_cannot_probe_rights_to_a_field(displaced: bool) -> None:
    w = fieldwork()
    play.enter(w, "Jori", "")
    p = w.people["Jori"]
    [agreement] = p.obligations
    play.step(w, Command(kind="action", text="walk to Inn"), decisions.disabled)
    if displaced:
        w.economy.fields["Willa plot"].owner = "Giles"
    social.attend_offers(w, submit=clock.begin)
    assert bool(w.society.offers) != displaced
    if displaced:
        assert not w.people["Willa"].obligations
        assert not next(e for e in w.events if e.kind == "project displaced").for_viewer("Jori")
    play.step(w, Command(kind="order", text="in 1 minute, contribute Willa"), decisions.disabled)
    [order] = w.orders
    assert order.agreement == agreement
    play.step(w, Command(kind="wait", until=order.due), decisions.disabled)
    event = next(e for e in w.events if e.kind == "missed order")
    assert "agreed site" in event.text and agreement in p.obligations
    assert p.site == "Inn" and not p.obligations[agreement].progress
    play.step(w, Command(kind="action", text="walk to Square"), decisions.disabled)
    assert ("contribute Willa" in play.suggestions(w)) != displaced
    assert (agreement in p.obligations) != displaced
    if displaced:
        [update] = [e for e in w.events if e.kind == "work unavailable" and e.actor == "Jori"]
        assert update.at == w.at and agreement in update.causes and "Giles" not in update.text
    w.check()


def test_a_person_who_has_done_their_part_cannot_book_it_twice() -> None:
    w = sharing()
    with pytest.raises(Invalid, match="existing matter"):
        play.step(w, Command(kind="order", text="in 1 minute, contribute Alys"), decisions.disabled)
    assert not w.orders


def test_a_failed_step_is_evidence_of_one_persons_own_difficulty() -> None:
    w = opening()
    n, k = "Ruan", "Alys"
    accounts.endow(w, k, 0, {"grain": 1})
    complete_activity(w, k, "project", "supper", n)
    complete_activity(w, n, "accept", "", k)
    src = w.society.offers[0].accepted
    before = w.people[n].contacts.copy()
    with pytest.raises(Invalid, match="preceding contribution"):
        complete_activity(w, n, "contribute", "", k)
    entry = w.people[n].obligations[src]
    own = entry.setbacks[n]
    assert not entry.progress and not w.people[k].obligations[src].setbacks
    attitude = w.people[n].bonds[k]
    assert attitude.kind == "impeded" and attitude.last == own.event
    assert not attitude.resentment and not attitude.shared and not attitude.familiarity
    assert w.people[n].contacts == before
    w.check()
