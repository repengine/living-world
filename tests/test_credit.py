"""An entry on the books does not give the debtor news of it."""

from pathlib import Path

import pytest
from operations import complete_activity, through

from living_world.application.journal import Ledger
from living_world.domain import DAY, Invalid, accounts
from living_world.domain.state import Command, H, World
from living_world.settings.coast import opening
from living_world.simulation import (
    ambitions,
    clock,
    correspondence,
    decisions,
    exchange,
    households,
    kin,
    plans,
    play,
)


def missed_charge(*, existing: int = 0) -> World:
    w = opening()
    p = w.people["Ruan"]
    p.site = "Mill"
    if existing:
        p.debts["Ada"] = existing
    w.at = 7 * DAY
    for house in w.economy.homes.values():
        if house.tenant and house.tenant != p.name:
            house.next_rent = 8
    households.rents(w)
    w.check()
    return w


def test_a_person_can_find_the_balance_on_arrival_and_pay_after_work() -> None:
    w = missed_charge()
    n, k = "Ruan", "Ada"
    p = w.people[n]
    before = p.coins
    source = w.economy.loan_source[n][k]
    rent = w.current_event(source)
    assert rent and k in rent.audience and n not in rent.audience
    assert p.debts == {k: 4} and not p.known_debts
    clock.advance(w, 7 * DAY + 6 * H)
    assert not any(e.actor == n and e.choice == "repay a creditor" for e in w.events)
    clock.advance(w, 7 * DAY + 8 * H)
    [statement] = [e for e in w.events if e.actor == n and e.kind == "account statement"]
    assert (
        statement.site == rent.site
        and source in statement.causes
        and statement.channel == "observation"
    )
    assert p.known_debts == {k: 4} and p.coins == before and w.tasks[n].verb == "work"
    assert w.reconsider[n].aims == [statement.number] and not statement.for_viewer("Alys")
    clock.advance(w, 7 * DAY + 12 * H)
    [review] = [e for e in w.events if e.actor == n and e.choice == "repay a creditor"]
    assert review.comparison and review.comparison.options[review.choice].basis == [statement.number]
    assert statement.number in review.causes and source not in review.causes
    [shift] = [e for e in w.events if e.actor == n and e.kind == "work"]
    [paid] = [e for e in w.events if e.actor == n and e.kind == "repayment"]
    assert shift.at == review.at == paid.at - 60 and statement.at < review.at
    assert paid.resolution and paid.resolution.decision == review.number
    assert paid.resolution.participants == [n, k] and paid.changes["coins"] == -4
    assert (
        not p.known_debts
        and not p.debts
        and not any(m.statement and m.recipient == n for m in w.society.notices)
    )
    w.check()


@pytest.mark.parametrize("visit", [False, True])
def test_reading_the_account_and_waiting_for_the_post_are_separate_channels(
    tmp_path: Path, visit: bool
) -> None:
    w = missed_charge()
    n, k = "Ruan", "Ada"
    source = w.economy.loan_source[n][k]
    db = Ledger(tmp_path)
    db.start("away", w)
    _, start = db.enter("away", "tenant", actor=n)
    line = "I owe 4 coins to Ada"
    assert line not in play.notebook(start)["Commitments"]
    assert not start.people[n].known_debts
    if visit:
        _, present = db.run("tenant", Command(kind="action", text="walk to Square"))
        assert line in play.notebook(present)["Commitments"] and present.at < 8 * DAY
    rev, after = through(db, "tenant", 8 * DAY + H)
    assert line in play.notebook(after)["Commitments"]
    visible = db.history("tenant", viewer=n)
    assert not any(e.number == source for e in visible)
    [report] = [e for e in visible if e.kind == "account statement"]
    assert report.channel == ("observation" if visit else "letter")
    assert (report.at < 8 * DAY) == visit and source in report.causes
    assert after.people[n].debt_receipt(k) == report.number
    assert not any(e.kind == "account statement" for e in db.history("tenant", viewer="Alys"))
    assert Ledger(tmp_path).replay("tenant") == rev


def test_a_late_charge_does_not_reinstate_a_payment_on_an_earlier_obligation() -> None:
    w = missed_charge(existing=3)
    p = w.people["Ruan"]
    w.people["Ada"].site = p.site
    assert p.known_debts == {"Ada": 3} and p.debts == {"Ada": 7}
    [notice] = [m for m in w.society.notices if m.recipient == p.name and m.statement]
    with pytest.raises(Invalid, match="outstanding"):
        complete_activity(w, p.name, "repay", "", "Ada", 4)
    total = accounts.totals(w)
    complete_activity(w, p.name, "repay", "", "Ada", 3)
    assert not p.known_debts and p.debts == {"Ada": 4}
    w.check()
    w.at = 8 * DAY
    correspondence.deliver(w)
    received = w.current_event(p.debt_receipt("Ada"))
    assert p.known_debts == p.debts and received and notice.source in received.causes
    assert accounts.totals(w) == total
    w.check()


def test_an_unreachable_debtor_neither_acts_nor_learns_about_a_missed_deadline() -> None:
    w = missed_charge()
    n, k = "Ruan", "Ada"
    p = w.people[n]
    p.town = "Alderwick"
    p.site = w.services[p.town]["post"]
    w.blocked["road"] = 16
    w.at = w.economy.loan_due[n][k] - H
    prior = w.serial
    correspondence.deliver(w)
    exchange.defaults(w, submit=clock.begin)
    assert not p.known_debts and n not in w.tasks
    assert not any(e.number > prior and (e.actor == n or n in e.audience) for e in w.events)
    w.at += H
    exchange.defaults(w, submit=clock.begin)
    missed = w.current_event(w.economy.defaulted[n][k])
    assert missed and not missed.for_viewer(n) and not p.known_debts
    assert not p.bonds.get(k) and p.debts == {k: 4}
    w.at = 17 * DAY
    correspondence.deliver(w)
    assert p.known_debts == p.debts and p.debt_receipt(k) > missed.number
    w.check()


def test_an_inherited_claim_does_not_give_the_new_parties_the_old_loan_as_evidence() -> None:
    w = opening()
    giver, heir, other = "Giles", "Willa", "May"
    testator = w.people[giver]
    testator.debts["Odo"] = testator.coins + 12
    debtor = w.people[other]
    debtor.debts[giver] = 8
    debtor.site = "Mill"
    kin.bequeath(w, giver, heir)
    w.people[heir].site = "Mill"
    kin.death(w, giver, "illness")
    beneficiary = w.people[heir]
    assert beneficiary.debts == {"Odo": 12} and not beneficiary.known_debts
    assert debtor.debts == {heir: 8} and debtor.known_debts == {giver: 8}
    broken = w.model_copy(deep=True)
    broken.society.notices = [m for m in broken.society.notices if m.recipient != other]
    with pytest.raises(Invalid, match="reconcile"):
        broken.check()
    w.check()
    w.at = DAY
    correspondence.deliver(w)
    for person, creditor in ((debtor, heir), (beneficiary, "Odo")):
        assert person.known_debts == person.debts
        evidence = w.current_event(person.debt_receipt(creditor))
        assert evidence and evidence.kind == "account statement" and evidence.audience == [person.name]
        assert w.society.probate[giver].event in evidence.causes
    w.check()


def test_believing_a_balance_is_clear_is_distinct_from_the_ledger_and_a_new_charge(
    tmp_path: Path,
) -> None:
    n, k = "Ruan", "Ada"
    accounts_seen = set()
    db = Ledger(tmp_path)
    for issue in ("before", "after", "none"):
        w = opening(day=7)
        p = w.people[n]
        p.debts[k] = 3
        w.people[k].site = p.site = "Mill"
        p.traits["honesty"] = 99
        home = next(h for h in w.economy.homes.values() if h.tenant == n)
        home.next_rent = w.day
        if issue == "before":
            households.rents(w)
        assert p.known_debts == {k: 3}
        ambitions.assess(w, n, decisions.disabled)
        first = p.development.aims["solvency"]
        plans.review(w, n, decisions.disabled, submit=clock.begin)
        offer = w.tasks[n]
        assert offer.verb == "repay" and offer.units == 3 and offer.target == k
        clock.advance(w, offer.due)
        paid = w.current_event(first.latest)
        assessment = w.current_event(first.end)
        assert paid and assessment and paid.resolution and paid.resolution.decision == offer.decision
        assert assessment.kind == "ambition assessed" and assessment.channel == "inference"
        assert not assessment.for_viewer(k) and not p.known_debts and not first.correction
        accounts_seen.add((first.wish, assessment.text, p.development.outlook["achievement"].feeling))
        if issue == "before":
            assert first.stage == "presumed" and not first.proof and p.debts[k] == 4
        else:
            assert first.proof == paid.number and first.stage == "fulfilled" and not p.debts
        if issue == "after":
            households.rents(w)
        assert not p.known_debts and not first.correction
        w.check()
        db.start(issue, w)
        rev, z = db.run(issue, Command(kind="advance", until=7 * DAY + 13 * H))
        prior = next(
            a
            for a in z.people[n].development.former
            if a.origin == first.origin and a.interest == "solvency"
        )
        assert bool(prior.correction) == (issue == "before")
        assert prior.proof == first.proof and not z.people[n].debts
        statements = [e for e in z.events if e.actor == n and e.kind == "account statement"]
        if issue == "none":
            assert not statements and not any(e.actor == n and e.kind == "repayment" for e in z.events)
        else:
            [statement] = statements
            assert "Entered" in statement.text and not statement.for_viewer("Iona")
            new = next(
                a
                for a in z.people[n].development.former
                if a.interest == "solvency" and a.origin > statement.number
            )
            judgment = z.current_event(new.origin)
            payment = z.current_event(new.proof)
            assert new.target == new.progress == 4 and judgment and payment
            assert statement.number in judgment.causes and payment.kind == "repayment"
            assert statement.at < judgment.at == payment.at - 60 and statement.number in payment.causes
            if issue == "before":
                correction = z.current_event(prior.correction)
                assert correction and not correction.audience and correction.at == statement.at
                assert set(correction.causes) == {prior.end, statement.number}
                assert correction.number in judgment.causes
                assert not any(e.number == correction.number for e in db.history(issue, viewer=k))
                corrupt = z.model_copy(deep=True)
                old = next(
                    a
                    for a in corrupt.people[n].development.former
                    if a.origin == prior.origin and a.interest == "solvency"
                )
                old.proof = old.latest
                with pytest.raises(Invalid, match="cannot claim performance"):
                    corrupt.check()
            else:
                assert not any(e.kind == "ambition corrected" and e.actor == n for e in z.events)
        assert Ledger(tmp_path).replay(issue) == rev
    assert len(accounts_seen) == 1
