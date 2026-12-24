"""A review is distinct from the attempts and outcomes of pursuing it."""

from pathlib import Path

import pytest
from community_audit import panel
from settlements import district, household

from living_world.application.journal import Ledger
from living_world.domain import accounts
from living_world.domain.state import Command, Task, World
from living_world.research.evidence import Trace, facts
from living_world.simulation import activities, clock


def first(w: World, actor: str) -> dict[str, object]:
    trace = Trace()
    for e in w.events:
        trace.record(e, "all-choices")
    choice = next(e for e in trace.choices.values() if e.actor == actor)
    return facts(choice, trace.effects[choice.number])


def operations(report: dict[str, object]) -> list[str]:
    rows = report["activities"]
    assert isinstance(rows, list)
    return [r["operation"] for r in rows]


def trips(report: dict[str, object]) -> list[tuple[bool, str]]:
    rows = report["journeys"]
    assert isinstance(rows, list)
    return [(r["inquiry"], r["status"]) for r in rows]


def test_a_replayed_choice_stays_open_through_production_and_closes_at_delivery(tmp_path: Path) -> None:
    db = Ledger(tmp_path)
    db.start("coast", district())

    def through(minute: int) -> dict[str, object]:
        db.run("coast", Command(kind="advance", until=minute * 60))
        rows = panel(Ledger(tmp_path), "coast", 1000, "all-choices")
        return next(row for row in rows if row["actor"] == "Ewan")

    for minute in (375, 390, 391, 631, 646):
        row = through(minute)
        assert row["performance"] == "pending" and trips(row) == [(False, "pending")]
        assert ("work" in operations(row)) == (minute >= 631)
    done = through(647)
    assert done["performance"] == "completed" and trips(done) == [(False, "completed")]
    assert operations(done) == ["collect supplies", "move", "work", "move", "deliver load"]
    assert done["benefit"] is None
    assert through(662) == done


@pytest.mark.parametrize("failure", ["empty", "delivery", "cancel"])
def test_a_blocked_journey_preserves_only_its_own_performed_stages(failure: str) -> None:
    w = district(depleted=failure == "empty")
    n = "Ewan"
    clock.advance(w, 631 * 60)
    if failure == "delivery":
        w.services["Greyhaven"]["market"] = "Square"
    elif failure == "cancel":
        activities.stop(w, n)
    clock.advance(w, 647 * 60)
    row = first(w, n)
    status = "interrupted" if failure == "cancel" else "blocked"
    assert trips(row) == [(False, status)] and row["performance"] == status
    assert ("work" in operations(row)) == (failure != "empty")
    assert "collect supplies" in operations(row) and "deliver load" not in operations(row)
    assert not w.economy.wages.get(n)
    if failure == "delivery":
        performance = w.economy.loads[n].performance
        assert performance and w.economy.loads[n].manifest == {"fish": 15}
        clock.advance(w, 1816 * 60)
        assert w.economy.wages[n] == 7
        assert first(w, n)["performance"] == "blocked"
        assert first(w, n)["activities"] == row["activities"]
        again = [e for e in w.events if e.actor == n and e.kind == "work decision"]
        assert len(again) == 2 and again[0].choice == again[1].choice
        assert w.tasks[n].journey == w.journeys[n].source
        assert w.journeys[n].decision == again[1].number
    w.check()


@pytest.mark.parametrize("moved", [False, True])
def test_identity_of_a_private_handoff_survives_a_search_and_disappearing_recipient(
    moved: bool,
) -> None:
    w = household()
    n, k = "Fara", "Una"
    clock.advance(w, 241 * 60)
    assert trips(first(w, n)) == [(True, "pending")]
    clock.advance(w, 316 * 60)
    row = first(w, n)
    assert row["performance"] == "pending" and trips(row) == [(True, "completed"), (False, "pending")]
    assert operations(row) == ["move", "buy"]
    if moved:
        clock.begin(w, Task(actor=k, verb="move", item="Market"))
    clock.advance(w, 331 * 60)
    row = first(w, n)
    assert row["performance"] == ("blocked" if moved else "completed")
    assert ("provide" in operations(row)) == (not moved)
    assert w.people[k].inventory.get("food", 0) == (0 if moved else 3)
    assert not w.care_plans[k].eaten and row["benefit"] is None
    w.check()


@pytest.mark.parametrize(
    "condition,expected",
    [("portion", "partial"), ("pause", "pending"), ("exhaustion", "blocked"), ("refusal", "declined")],
)
def test_progress_is_distinct_from_the_outcome_of_the_last_walk(condition: str, expected: str) -> None:
    w = household()
    n, k = "Fara", "Una"
    clock.advance(w, 241 * 60)
    if condition == "portion":
        shop = w.towns[0] + " market"
        accounts.consume(w, shop, "food", w.economy.stock[shop]["food"] - 1)
    if condition == "pause":
        activities.stop(w, n, suspend=True)
    if condition == "exhaustion":
        w.people[n].labor = 0
    if condition == "refusal":
        w.people[k].reputation[n] = -20
    clock.advance(w, 340 * 60)
    row = first(w, n)
    assert row["performance"] == expected
    if condition == "portion":
        assert trips(row)[-1] == (False, "completed")
        assert w.care_plans[k].delivered == w.people[k].inventory["food"] == 1
    elif condition == "pause":
        activities.resume(w, n)
        clock.advance(w, 434 * 60)
        assert first(w, n)["performance"] == "completed"
        assert w.care_plans[k].delivered == 3
    else:
        assert not w.care_plans[k].delivered
        assert ("buy" in operations(row)) == (condition == "refusal")
    w.check()
