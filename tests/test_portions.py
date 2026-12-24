"""Material provenance follows the booked portions, even at equal age."""

from pathlib import Path

import pytest
from test_preservation import N, no_meals

from living_world.application.journal import Ledger
from living_world.domain import Invalid, accounts
from living_world.domain.state import Command, Task, World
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
