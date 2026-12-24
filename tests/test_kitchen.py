"""One hypothetical use of current labor. Compare it with the cost of the actual work."""

from pathlib import Path

import pytest
from settlements import district

from living_world.application.journal import Ledger
from living_world.domain import accounts
from living_world.domain.state import DAY, Command, H, World
from living_world.settings.coast import opening
from living_world.simulation import directions, survival

T = "Greyhaven"
SHOP = T + " market"


def dispersed() -> World:
    w = district()
    w.ways[T]["Market"].directory = True
    w.people["Ada"].site = "Market"
    accounts.consume(w, SHOP, "food", accounts.available(w, SHOP, "food"))
    return w


def test_fresh_water_work_and_return_are_distinct_from_the_time_to_buy_and_eat(tmp_path: Path) -> None:
    w = dispersed()
    n = "Ada"
    before = w.model_dump_json()
    assert not survival.stocktake(w, T, [n], until=227 * 60 - 1).ready
    [step] = survival.stocktake(w, T, [n], until=227 * 60).kitchen
    assert (step.processed, step.finish, step.walking, step.effort) == (211 * 60, 227 * 60, 45 * 60, 3)
    assert step.water == step.drawn == 1 and step.inputs == {"flour": 3, "fuel": 1}
    assert not survival.stocktake(w, T, [n], until=302 * 60 - 1).timely
    assert survival.stocktake(w, T, [n], until=302 * 60).timely == 9
    assert w.model_dump_json() == before
    db = Ledger(tmp_path)
    db.start("market", w)
    db.enter("market", "walk", actor=n)
    _, arrived = db.run("walk", Command(kind="action", text="travel for work paid hearth"))
    assert arrived.at == step.finish - 60 and arrived.people[n].site == "Market"
    assert not accounts.available(arrived, SHOP, "food")
    assert step.implements == {"pan": 1}
    assert arrived.economy.loads[n].manifest == step.outputs | step.implements
    assert any(
        e.at == step.processed and e.kind == "work" and e.actor == n and e.site == "Mill"
        for e in arrived.events
    )
    rev, finished = db.run("walk", Command(kind="wait", until=step.finish))
    assert finished.economy.wages[n] == step.wage and accounts.available(finished, SHOP, "food") == 9
    board = finished.economy.markets[T]
    assert board.output["food"] == 9 and "pan" not in board.output
    [line] = board.production
    assert line.received == {"food": 9} and line.at == step.finish
    assert next(e for e in finished.events if e.number == line.event).kind == "load delivered"
    assert "pan" not in board.issues[0]
    assert accounts.available(finished, SHOP, "pan") == accounts.available(w, SHOP, "pan")
    assert db.replay("walk") == rev
    finished.check()


@pytest.mark.parametrize("limit", ["outward", "homeward", "strength", "unknown"])
def test_nearby_changes_exclude_an_infeasible_shift_without_disclosing_a_remote_closure(
    limit: str,
) -> None:
    w = dispersed()
    n = "Ada"
    if limit == "outward":
        w.ways[T]["Ford"].closed_until = DAY
    if limit == "homeward":
        w.ways[T]["Market"].origins = ["Harbor"]
        w.ways[T]["Harbor"].origins = ["Market"]
    if limit == "strength":
        w.people[n].labor = 2
    if limit == "unknown":
        w.ways[T]["Market"].directory = False
    before = w.model_dump_json()
    assert not survival.stocktake(w, T, [n], until=227 * 60).processable
    assert w.model_dump_json() == before


def test_travelers_map_can_still_be_wrong_about_a_later_leg() -> None:
    w = dispersed()
    n = "Ada"
    w.ways[T]["Mill"].origins = ["Ford"]
    chart = directions.learn(w, n)
    assert survival.stocktake(w, T, [n], until=227 * 60).processable
    w.ways[T]["Mill"].closed_until = DAY
    assert not directions.preview(w, n).paths["Mill"].closed_until
    assert not survival.stocktake(w, T, [n], until=227 * 60).processable
    assert not chart.paths["Mill"].closed_until
    w.check()


def test_one_wagon_cannot_serve_concurrent_bakers_but_can_bring_back_flour_first() -> None:
    w = opening()
    w.services[T].update({"work:bake": "Mill", "work:grind": "Mill", "water": "Mill"})
    wagon = T + " wagon"
    w.economy.markets[T].carts = {wagon: 200}
    accounts.consume(w, SHOP, "food", accounts.available(w, SHOP, "food"))
    simultaneous = survival.stocktake(w, T, ["Dain", "Ada"], until=11 * H)
    first, second = simultaneous.kitchen
    assert first.cart == wagon and first.skill == "bake"
    assert second.begin < first.finish and not second.cart and second.skill == "hearth"
    accounts.consume(w, SHOP, "flour", accounts.available(w, SHOP, "flour"))
    staggered = survival.stocktake(w, T, ["Dain", "Luz"], until=11 * H)
    grind, bake = staggered.kitchen
    assert grind.cart == bake.cart == wagon
    assert grind.finish == bake.begin == 272 * 60 and bake.finish == 544 * 60
    assert bake.inputs["flour"] == grind.outputs["flour"] and bake.outputs == {"food": 108}
    assert staggered.timely == 108 and not w.economy.occupied
    w.check()


def test_stock_that_will_spoil_before_the_fire_is_done_does_not_count() -> None:
    w = opening()
    accounts.endow(w, SHOP, 0, {"fish": 2})
    w.at = 5 * DAY - 2 * H
    assert not survival.stocktake(w, T, ["Kit"]).processable
    w.at -= 1
    assert survival.stocktake(w, T, ["Kit"]).processable
    w.check()
