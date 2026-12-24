"""Material provenance follows the booked portions, even at equal age."""

from pathlib import Path

import pytest
from settlements import household
from test_preservation import N, no_meals

from living_world.application.journal import Ledger
from living_world.domain import Invalid, accounts
from living_world.domain.state import Command, H, Task, World
from living_world.simulation import activities, clock


def two_receipts() -> tuple[World, int, int]:
    w = no_meals()
    sources = []
    for _ in range(2):
        clock.begin(w, Task(actor=N, verb="work", work_for="private", item="gather"))
        clock.advance(w, w.tasks[N].due)
        sources.append(w.people[N].routine.outcome)
    first, second = sources
    assert second > first and w.economy.dates[N]["food"] == {5: {first: 2, second: 2}}
    return w, first, second


@pytest.mark.parametrize("pause", [True, False])
def test_same_day_supplies_have_separate_receipts_across_pause_and_reload(
    tmp_path: Path, pause: bool
) -> None:
    w, first, second = two_receipts()
    clock.begin(w, Task(actor=N, verb="eat", item="food", units=3))
    assert w.tasks[N].reserved_dates[N]["food"] == {5: {first: 2, second: 1}}
    accounts.endow(w, N, 0, {"food": 1})
    if pause:
        activities.stop(w, N, suspend=True)
        activities.resume(w, N)
        assert w.tasks[N].reserved_dates[N]["food"] == {5: {0: 1, first: 2}}
    db = Ledger(tmp_path)
    db.start("dinner", w)
    rev, end = db.run("dinner", Command(kind="advance", until=w.tasks[N].due))
    [meal] = [e for e in db.history("dinner", limit=end.serial) if e.kind == "meal" and e.actor == N]
    assert all(x.item == "food" and x.expires == 5 and not x.store for x in meal.stock)
    quantities = {x.source: x.units for x in meal.stock}
    assert quantities == ({0: 1, first: 2} if pause else {first: 2, second: 1})
    assert end.economy.eaten[N] == sum(quantities.values()) == 3
    assert end.economy.dates[N]["food"] == {5: ({second: 2} if pause else {0: 1, second: 1})}
    [personal] = [
        e for e in db.history("dinner", viewer=N, limit=end.serial) if e.number == meal.number
    ]
    assert personal.text == meal.text and not personal.stock
    assert Ledger(tmp_path).replay("dinner") == rev
    end.check()


def test_a_single_receipt_cannot_back_two_claims_even_when_the_total_is_right() -> None:
    w, first, second = two_receipts()
    clock.begin(w, Task(actor=N, verb="eat", units=2))
    assert w.tasks[N].reserved_dates[N]["food"] == {5: {first: 2}}
    batch = w.economy.dates[N]["food"][5]
    batch[first] = batch.pop(second)
    with pytest.raises(Invalid, match="receipt"):
        w.check()


@pytest.mark.parametrize("missing", [False, True])
def test_a_returning_carer_cannot_substitute_other_portions_for_an_identified_purchase(
    missing: bool, tmp_path: Path
) -> None:
    w = household()
    n, k = "Fara", "Una"
    clock.advance(w, 4 * H + 76 * 60)
    [buy] = [e for e in w.events if e.kind == "purchase" and e.actor == n]
    assert w.tasks[n].item == "Inn"
    assert sum(line.units for line in buy.stock if line.store == n) == 3
    # Alter only the goods available on the return leg. The order and route are unaltered.
    if missing:
        accounts.consume(w, n, "food", 1)
    accounts.endow(w, n, 0, {"food": 3})
    db = Ledger(tmp_path)
    db.start("visit", w)
    _, arrived = db.run("visit", Command(kind="advance", until=w.tasks[n].due))
    if missing:
        assert n not in arrived.tasks and k not in arrived.tasks
        assert arrived.economy.dates[n]["food"] == {5: {buy.number: 2, 0: 3}}
    else:
        assert arrived.tasks[n].reserved_dates[n]["food"] == {5: {buy.number: 3}}
        assert arrived.economy.dates[n]["food"] == {5: {0: 3}}
    rev, end = db.run("visit", Command(kind="advance", until=arrived.at + 60))
    assert end.care_plans[k].delivered == end.people[k].inventory["food"] == (0 if missing else 3)
    if not missing:
        [gift] = [
            e for e in db.history("visit", limit=end.serial) if e.kind == "food aid" and e.actor == n
        ]
        assert all(line.source == buy.number for line in gift.stock)
        assert end.economy.dates[k]["food"] == {5: {gift.number: 3}}
    else:
        assert end.people[n].inventory["food"] == 5
        assert any(
            e.kind == "journey impeded" and e.actor == n for e in db.history("visit", limit=end.serial)
        )
    assert Ledger(tmp_path).replay("visit") == rev
    end.check()


def test_the_remaining_claim_survives_loss_of_the_original_event_window(tmp_path: Path) -> None:
    w, first, second = two_receipts()
    clock.begin(w, Task(actor=N, verb="eat", units=1))
    db = Ledger(tmp_path)
    db.start("book", w)
    rev, _ = db.run("book", Command(kind="advance", until=w.tasks[N].due))
    restored = Ledger(tmp_path).load("book")[1]
    assert not restored.current_event(first) and not restored.current_event(second)
    day = restored.economy.outstanding["food"][5]
    assert day[first] == 1 and day[second] == 2
    again = restored.model_copy(deep=True)
    actual = again.economy.dates[N]["food"][5]
    actual[first], actual[second] = actual[second], actual[first]
    with pytest.raises(Invalid, match="outstanding receipts"):
        again.check()
    accounts.consume(restored, N, "food", 1)
    assert first not in day and day[second] == 2
    restored.check()
    assert db.replay("book") == rev
