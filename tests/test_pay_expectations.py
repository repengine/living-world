"""Punctuality, contrary experience and settlement have different meanings."""

from pathlib import Path

import pytest
from operations import complete_activity

from living_world.application.journal import Ledger
from living_world.domain import DAY, Invalid, accounts
from living_world.domain.state import Command, H
from living_world.settings.coast import opening
from living_world.simulation import clock, payroll


def test_an_employers_good_record_has_personal_evidence(tmp_path: Path) -> None:
    db = Ledger(tmp_path)
    db.start("pay", opening())
    rev, after = db.run("pay", Command(kind="advance", until=3 * DAY))
    restored = db.load("pay")[1]
    for n, payer in (("Bess", "Greyhaven market"), ("Nell", "Greyhaven")):
        person = restored.people[n]
        experience = person.development.outlook["pay from " + payer]
        assert experience.confidence == 3 and experience.feeling == "satisfied"
        wages = [e for e in after.events if e.actor == n and e.kind == "wage"]
        assert len(wages) == 3 and experience.sources == [e.number for e in wages]
        for e in wages:
            [paid] = e.settlements
            assert paid.payer == payer and paid.coins == e.changes["earned"] > 0
            work = after.current_event(paid.performance)
            assert work and work.actor == n and work.resolution
            choice = after.current_event(work.resolution.decision)
            assert choice and choice.choice == work.skill and not choice.for_viewer("Kit")
        assert not any(i.startswith("settlement by ") for i in person.development.outlook)
    assert db.replay("pay") == rev


@pytest.mark.parametrize("prior", [False, True])
def test_recovering_goods_and_cash_does_not_rewrite_the_day_pay_was_due(prior: bool) -> None:
    w = opening()
    n = "Bess"
    p = w.people[n]
    shop = p.town + " market"
    if prior:
        for day in range(3):
            w.at = day * DAY
            p.labor = 8
            complete_activity(w, n, "work", "build")
    w.at = 3 * DAY
    p.labor = 8
    accounts.transfer(w, shop, "outside", "coins", accounts.available(w, shop, "coins"))
    complete_activity(w, n, "work", "build")
    d = p.development
    issue = "pay from " + shop
    memory = d.outlook[issue]
    failure = memory.event
    owed = p.arrears
    assert owed >= 2 and memory.direction < 0 and memory.feeling == "uneasy"
    assert memory.confidence == (3 if prior else 0)
    assert (d.inclination(issue, w.day) < 0) != prior
    before = p.coins
    complete_activity(w, n, "redeem", "food", units=1)
    restored = d.outlook["settlement by " + shop]
    assert "in goods" in restored.reason and restored.feeling == "encouraged"
    recovered = restored.event
    assert p.arrears == owed - 1 and p.coins == before
    accounts.transfer(w, "outside", shop, "coins", p.arrears)
    assert payroll.collect(w, shop, n) == owed - 1 and p.coins == before + owed - 1
    assert restored.sources == [recovered, restored.event] and restored.feeling == "relieved"
    assert "in coins" in restored.reason and not restored.confidence
    assert memory.event == failure and memory.direction < 0 and not p.arrears
    assert recovered > failure and restored.event > recovered
    clock.advance(w, w.at + H)
    with pytest.raises(Invalid, match="current settlement"):
        payroll.pay_experience(w, failure)
    w.check()
