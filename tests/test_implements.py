"""A tool a worker can use is different from material they can spend."""

from pathlib import Path

import pytest
from operations import complete_activity
from settlements import district

from living_world.application.journal import Ledger
from living_world.domain import Invalid, accounts
from living_world.domain.resources import Implement
from living_world.domain.state import Command, H, Task
from living_world.settings.coast import opening
from living_world.simulation import activities, clock, freight, livelihoods, production, survival

T = "Greyhaven"
SHOP = T + " market"


@pytest.mark.parametrize("pans", [0, 1])
def test_a_short_shift_can_only_turn_grain_into_food_with_real_cookware(pans: int) -> None:
    w = opening()
    n = "Alys"
    for item in ["flour", "food", "pan"]:
        remove = accounts.available(w, SHOP, item) - (pans if item == "pan" else 0)
        accounts.consume(w, SHOP, item, remove)
    w.people[n].labor = 2
    forecast = survival.stocktake(w, T, [n])
    assert forecast.processable == 6 * pans
    personal = accounts.available(w, n, "pan")
    assert personal == 1
    livelihoods.workday(w, T, [n], submit=clock.begin)
    decision = w.people[n].routine
    choice = next(e for e in w.events if e.number == decision.source)
    assert decision.choice == choice.choice and "gather" in decision.eligible
    task = w.tasks[n]
    assert task.batch and task.verb == "work" and task.item == choice.choice
    if pans:
        assert task.item == "hearth" and task.batch.implements == {"pan": 1}
        assert not accounts.available(w, SHOP, "pan") and accounts.possessed(w, SHOP)["pan"] == 1
        assert not production.plan(w, "Ada", "hearth", SHOP)
    else:
        assert "hearth" not in decision.eligible and task.item == "gather"
    clock.advance(w, task.due)
    assert accounts.available(w, SHOP, "food") == (6 if pans else 2)
    assert accounts.available(w, SHOP, "pan") == pans and accounts.available(w, n, "pan") == personal
    assert "pan" not in w.economy.markets[T].output
    w.check()


def test_an_interrupted_private_cook_cannot_take_back_a_sold_pan(tmp_path: Path) -> None:
    w = opening()
    n = "Bess"
    accounts.endow(w, n, 6, {"fuel": 1, "fish": 2})
    clock.begin(w, Task(actor=n, verb="work", item="roast", work_for="private"))
    with pytest.raises(Invalid):
        accounts.transfer(w, n, SHOP, "pan", 1)
    clock.advance(w, H)
    activities.stop(w, n, suspend=True)
    complete_activity(w, n, "sell", "pan")
    with pytest.raises(Invalid):
        activities.resume(w, n)
    assert not accounts.available(w, n, "pan") and accounts.available(w, n, "fish") == 2
    db = Ledger(tmp_path)
    db.start("cook", w)
    db.enter("cook", "customer", actor=n)
    _, ready = db.run("customer", Command(kind="action", text="buy 1 pan"))
    assert accounts.available(ready, n, "pan") == 1
    rev, done = db.run("customer", Command(kind="action", text="resume"))
    assert done.at == ready.at + H and accounts.available(done, n, "pan") == 1
    assert done.economy.produced["food"] == 4 and not accounts.available(done, n, "fish")
    assert "pan" not in done.economy.consumed and "pan" not in done.economy.produced
    assert db.replay("customer") == rev
    done.check()


@pytest.mark.parametrize("lost", [False, True])
def test_a_different_setting_can_require_a_basket_at_a_distant_source(lost: bool) -> None:
    w = district()
    n = "Ada"
    e = w.economy
    e.implements["basket"] = Implement(methods={"gather": 1}, market=1, price=4)
    accounts.endow(w, SHOP, 0, {"basket": 1})
    freight.post(w, T, len(w.people))
    w.ways[T]["Market"].directory = True
    w.people[n].site = "Market"
    clock.begin(w, Task(actor=n, verb="work", item="gather", work_for="paid", travel_to=True))
    assert w.tasks[n].holds == {SHOP: {"basket": 1}}
    clock.advance(w, w.tasks[n].due)
    assert e.loads[n].manifest == {"basket": 1} and not accounts.available(w, SHOP, "basket")
    assert not production.plan(w, "Mira", "gather", SHOP)
    if lost:
        field = e.land[T].resources["wild"]
        production.withdraw(field, field.stock)
    clock.advance(w, 3 * H)
    if lost:
        assert e.loads[n].manifest == {"basket": 1} and w.people[n].site == "Wood"
        assert not accounts.available(w, SHOP, "basket")
        clock.advance(w, 6 * H)
        assert w.tasks[n].item == "Market" and e.loads[n].manifest == {"basket": 1}
        assert any(x.actor == n and x.kind == "journey considered" for x in w.events)
        clock.advance(w, 6 * H + 16 * 60)
    assert n not in e.loads and accounts.available(w, SHOP, "basket") == 1
    assert not accounts.available(w, n, "basket") and "basket" not in e.markets[T].output
    assert not e.consumed.get("basket") and not e.produced.get("basket")
    if lost:
        assert not e.wages.get(n) and any(
            x.actor == n and x.kind == "supplies returned" for x in w.events
        )
    else:
        assert e.wages[n] and e.markets[T].output["food"] == 2
        assert any(x.actor == n and x.kind == "work" and x.site == "Wood" for x in w.events)
    w.check()
