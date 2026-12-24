"""A remembered attainment must still be attributable to the right person and performance."""

import pytest

from living_world.domain import DAY, Invalid, accounts
from living_world.domain.state import World
from living_world.settings.coast import opening
from living_world.simulation import ambitions, clock, decisions, exchange


def test_each_pursuit_keeps_the_terms_of_its_own_evidence_on_reload() -> None:
    w = opening(42, False, day=7)
    p = w.people["Ruan"]
    accounts.transfer(w, p.name, p.town + " market", "coins", p.coins - 2)
    clock.advance(w, 9 * DAY)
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
