"""The worker keeps the expectations they actually had before they knew the outcome."""

from pathlib import Path

import pytest
from settlements import district

from living_world.application.journal import Ledger
from living_world.domain import DAY, Invalid, accounts
from living_world.domain.state import Command
from living_world.simulation import clock


@pytest.mark.parametrize("till,received", [(0, 0), (41, 2), (43, 4)])
def test_a_private_forecast_survives_production_and_meets_only_its_own_wage(
    tmp_path: Path, till: int, received: int
) -> None:
    w = district()
    n = "Ewan"
    shop = w.towns[0] + " market"
    accounts.transfer(w, shop, w.towns[0], "coins", accounts.cash(w, shop))
    clock.block(w, "outside", 8)
    clock.advance(w, DAY + 600 * 60)
    job = w.tasks[n]
    person = w.people[n]
    earlier = person.development.outlook["pay from " + shop]
    first = earlier.evidence[-1].result
    assert first and first.anticipated.outlook == "uncertain" and not first.satisfied
    assert first.anticipated.wanted == {"coins": 6} and first.received == {"coins": 0}
    hope = job.expectation
    assert hope and hope.method == job.item == "fish" and hope.wanted == {"coins": 4}
    assert hope.support == [earlier.event] and hope.outlook == "doubtful"
    option = w.current_event(job.decision)
    assert option and option.comparison and option.comparison.expectation == hope
    assert option.choice == "fish" and not option.for_viewer("Kit")
    assert earlier.event in option.causes
    with pytest.raises(Invalid, match="own experience"):
        hope.model_copy(update={"confidence": 6}).verify(w, n)
    with pytest.raises(Invalid, match="expected terms"):
        job.model_copy(update={"decision": first.anticipated.decision}).check_expectation(w)
    # Change the till while the worker is still at the harbor. Iona and
    # Luz receive 16 coins at 10:15. Earlier deliveries in the 10:47 queue
    # claim another 17 before the shop can settle the six owed to Ewan.
    if till:
        accounts.transfer(w, w.towns[0], shop, "coins", till)
    db = Ledger(tmp_path)
    db.start("delivery", w)
    _, arrived = db.run("delivery", Command(kind="advance", until=DAY + 646 * 60))
    load = arrived.economy.loads[n]
    assert load.performance > hope.decision and load.expectation == hope
    assert accounts.cash(arrived, shop) == max(0, till - 16)
    assert arrived.people[n].development.outlook[hope.concern] == earlier
    assert not arrived.economy.wages.get(n) and arrived.economy.owed(shop, n) == 6
    rev, delivered = Ledger(tmp_path).run("delivery", Command(kind="advance", until=DAY + 647 * 60))
    after = delivered.people[n].development.outlook
    actual = after[hope.concern].evidence[-1]
    result = actual.result
    assert result and result.anticipated == hope and result.performance == load.performance
    assert result.received == {"coins": received}
    assert result.satisfied == result.surprise == (received == 4)
    assert actual.feeling == ("relieved" if received == 4 else "uneasy")
    assert delivered.economy.owed(shop, n) == (4 - received if till else 10)
    if till:
        old = after["settlement by " + shop].evidence[-1]
        assert old.experience.event < actual.experience.event and not old.result
        assert delivered.economy.wages[n] == 6 + received
    assert Ledger(tmp_path).replay("delivery") == rev
    delivered.check()
    result.received["coins"] += 1
    with pytest.raises(Invalid, match="actual performance"):
        delivered.check()


def test_unavailable_work_produces_no_memory_of_either_pay_or_nonpayment() -> None:
    w = district(depleted=True)
    clock.advance(w, 390 * 60)
    n = "Ewan"
    p = w.people[n]
    option = w.current_event(p.routine.source)
    assert option and option.comparison and option.comparison.expectation
    hope = option.comparison.expectation
    assert hope.method == "fish" and hope.outlook == "uncertain"
    assert p.town in p.directions
    clock.advance(w, DAY)
    assert p.directions[p.town].surveyed["fish"].source > hope.decision
    assert hope.concern not in p.development.outlook and not p.arrears
    assert not w.economy.loads.get(n)
    w.check()
