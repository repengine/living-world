"""A remembered attainment must still be attributable to the right person and performance."""

import pytest
from operations import complete_activity

from living_world.domain import DAY, Invalid, accounts
from living_world.domain.development import Development
from living_world.domain.intentions import Ambition
from living_world.domain.state import H, Task, World
from living_world.settings.coast import opening
from living_world.simulation import activities, ambitions, clock, decisions, exchange


def saving() -> World:
    w = opening(42, False, day=7)
    p = w.people["Ruan"]
    accounts.transfer(w, p.name, p.town + " market", "coins", p.coins - 2)
    clock.advance(w, 9 * DAY)
    return w


def test_each_pursuit_keeps_the_terms_of_its_own_evidence_on_reload() -> None:
    w = saving()
    z = World.model_validate_json(w.model_dump_json())
    z.check()
    assert not z.events
    facts = {}
    for n, p in z.people.items():
        d = p.development
        for aim in [*d.aims.values(), *d.former]:
            if not aim.performance:
                continue
            last = aim.performance[-1]
            e = w.current_event(aim.latest)
            assert e and e.number == last.event and e.kind == last.kind and e.at == last.at
            assert last.person == n and last.subject == aim.subject
            facts[aim.interest] = last
            if aim.interest == "independence":
                assert e.beneficiary == n and aim.subject == e.skill
                assert e.changes["hours"] < 0 and any(x > 0 for x in e.changes.values())
            elif aim.interest == "mastery":
                assert e.changes["proficiency"] == last.amount and aim.proof == last.event
            elif aim.interest == "savings":
                assert e.changes["coins"] == sum(s.coins for s in e.settlements if s.recipient == n) > 0
            elif aim.interest == "solvency":
                assert e.counterparty == aim.subject and e.changes["debt"] == -last.amount
    assert {"independence", "solvency", "savings", "mastery"} <= facts.keys()
    for record in facts.values():
        person = record.person
        record.person = "Someone else"
        with pytest.raises(Invalid, match="intended pursuit"):
            z.check()
        record.person = person
    z.check()
    debtor = facts["solvency"].person
    paid = next(a for a in w.people[debtor].development.former if a.interest == "solvency")
    assert paid.performance[-1] == facts["solvency"]
    paid.performance[-1].amount += 1
    with pytest.raises(Invalid, match="repayment"):
        w.check()


def test_consecutive_payments_must_account_for_the_earlier_installment() -> None:
    w = opening(day=7)
    n = "Ewan"
    ambitions.assess(w, n, decisions.disabled)
    a = w.people[n].development.aims["solvency"]
    for value in (3, 4, 5):
        exchange.repayment(w, n, "Mira", value)
    assert [s.prior for s in a.performance] == [0, 3, 7] and a.progress == 12
    assert not a.proof
    w.check()
    a.performance[-1].prior = 8
    with pytest.raises(Invalid, match="previous performance"):
        w.check()


def test_returned_coins_cannot_replenish_a_reserve_from_earnings() -> None:
    first = saving()
    reloaded = World.model_validate_json(first.model_dump_json())
    n = "Ruan"
    for w in (first, reloaded):
        p = w.people[n]
        a = p.development.aims["savings"]
        assert a.baseline == 7 and a.progress == p.coins == 10 and a.target == 12
        if w is reloaded:
            complete_activity(w, n, "give", "coins", "Alys", 7)
            complete_activity(w, "Alys", "give", "coins", n, 7)
            assert p.coins == 10 and a.progress == 3
        clock.advance(w, 9 * DAY + 12 * H)
        assert p.coins == 15
        last = a.performance[-1]
        earned = w.current_event(last.event)
        assert (
            earned
            and earned.kind == last.kind == "wage"
            and earned.changes["coins"] == last.amount == 5
        )
        if w is first:
            assert a.proof == last.event and a.progress == 15
        else:
            assert a.progress == 8 and not a.proof and p.development.priority == "savings"
        clock.advance(w, 10 * DAY + 12 * H)
        assert a.stage == "fulfilled"
        assert len(a.receipts) == (3 if w is reloaded else 2)
        assert a.progress == (12 if w is reloaded else 15)
        w.check()


def test_the_same_reserve_accepts_sales_and_never_exceeds_what_is_kept() -> None:
    w = saving()
    p = w.people["Ruan"]
    a = p.development.aims["savings"]
    accounts.endow(w, p.name, 0, {"grain": 1, "wood": 1})
    for item in ("grain", "wood"):
        previous = p.coins
        complete_activity(w, p.name, "sell", item)
        last = a.performance[-1]
        assert last.kind == "sale" and last.amount == p.coins - previous == 1
    assert a.progress == 12 and a.proof == last.event
    assert [s.kind for s in a.performance] == ["wage", "sale", "sale"]
    w.check()
    a.kept += 1
    with pytest.raises(Invalid, match="retained earnings"):
        w.check()


def test_pledged_coins_still_belong_to_the_saver_until_the_transfer() -> None:
    w = saving()
    n = "Ruan"
    p = w.people[n]
    gift = Task(actor=n, verb="give", target="Alys", item="coins", units=7)
    clock.begin(w, gift)
    clock.advance(w, gift.due - 1)
    a = p.development.aims["savings"]
    assert p.coins == 3 and gift.holds[n] == {"coins": 7}
    assert a.progress == accounts.owned_coins(w, n) == 10
    w.check()
    interrupted = World.model_validate_json(w.model_dump_json())
    activities.stop(interrupted, n, suspend=True)
    person = interrupted.people[n]
    goal = person.development.aims["savings"]
    assert person.coins == goal.progress == 10
    interrupted.check()
    activities.resume(interrupted, n)
    assert interrupted.tasks[n].due == gift.due
    # Spending elsewhere can use only the free balance. The pledge survives.
    accounts.transfer(interrupted, n, p.town + " market", "coins", 2)
    assert person.coins == 1 and goal.progress == 8
    interrupted.check()
    for state, remaining in ((w, 3), (interrupted, 1)):
        paid = state.people["Alys"].coins
        clock.advance(state, gift.due)
        assert state.people["Alys"].coins == paid + 7
        assert state.people[n].coins == remaining
        assert state.people[n].development.aims["savings"].progress == remaining
        state.check()


def test_repetition_keeps_first_latest_and_unresolved_outcomes_distinct() -> None:
    d = Development()
    for index in range(1, 24):
        goal = Ambition(
            interest="solvency",
            subject="creditor",
            wish="pay",
            motive="owe money",
            stage="presumed"
            if index in {3, 4, 5}
            else "abandoned"
            if index in {6, 7, 8}
            else "fulfilled",
            end_day=index * 10,
            end=index * 100,
        )
        d.retire(goal)
    assert [a.end_day for a in d.former] == [10, 30, 40, 50, 60, 80, 180, 190, 200, 210, 220, 230]
    d.retire(
        Ambition(
            interest="solvency",
            subject="someone else",
            wish="pay",
            motive="owe money",
            stage="fulfilled",
            end_day=330,
            end=3400,
        )
    )
    assert [a.end_day for a in d.former] == [10, 30, 40, 50, 60, 80, 230, 330]
