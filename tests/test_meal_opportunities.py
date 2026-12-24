"""The same local work should be discoverable for oneself and for one's ward."""

import pytest
from test_dependents import CHILD, G, short

from living_world.domain import accounts
from living_world.domain.state import H, World
from living_world.simulation import clock, decisions, dependents, meals, production, sources


def inn() -> World:
    w = short(poor=True)
    p = w.people[G]
    w.at = 4 * H
    p.site = w.people[CHILD].site = "Inn"
    # With two hours left she can work here. Even another minute on foot would cost an hour.
    p.on_foot = H - 60
    w.economy.land[p.town].resources["wild"].location = "Wood"
    return w


@pytest.mark.parametrize("local", [True, False])
def test_only_the_visible_harvest_changes_local_work(local: bool) -> None:
    seen = []
    for empty in False, True:
        w = inn()
        pool = w.economy.land[w.people[G].town].resources["wild"]
        if local:
            pool.location = "Inn"
        if empty:
            production.withdraw(pool, pool.stock)
        options = meals.options(w, G, G, 3)
        assert bool(options) == (local and not empty)
        dependents.consider(w, CHILD, decisions.disabled, submit=clock.begin)
        plan = w.care_plans[CHILD]
        assert not plan.obstacle
        seen.append((plan.options, plan.choice))
        if options:
            assert plan.choice == "work for food" and w.tasks[G].item == "gather"
            before = pool.stock
            clock.advance(w, w.tasks[G].due)
            assert before - pool.stock == plan.delivered == 2
            assert not w.people[G].labor and w.people[CHILD].inventory["food"] == 2
        else:
            assert "work for food" not in plan.options
            assert plan.choice == "ask for help" and w.tasks[G].verb == "seek meals"
        w.check()
    assert (seen[0] != seen[1]) == local


@pytest.mark.parametrize("supply", ["roast", "water", "jar"])
def test_a_real_kitchen_or_spare_water_changes_the_care_decision(supply: str) -> None:
    for supplied in False, True:
        w = inn()
        p = w.people[G]
        kitchen = w.services[p.town]
        item = "fish" if supply == "roast" else "flour"
        accounts.endow(w, G, 0, {item: 2, "fuel": 1})
        if supply == "jar":
            amount = 2 if supplied else 1
            sources.collect(w, p.town, amount)
            w.economy.jar[G] = amount
        else:
            kitchen["work:roast" if supply == "roast" else "water"] = "Inn" if supplied else "Wood"
        own = meals.options(w, G, G, 3)
        dependents.consider(w, CHILD, decisions.disabled, submit=clock.begin)
        c = w.care_plans[CHILD]
        assert bool(own) == ("work for food" in c.options) == supplied
        assert not c.obstacle
        if supplied:
            t = w.tasks[G]
            method = "roast" if supply == "roast" else "hearth"
            assert t.item == method and t.batch == own[method] and t.due == 6 * H
            assert not c.delivered and not p.inventory[item] and not p.inventory["fuel"]
            clock.advance(w, t.due - 60)
            assert w.tasks[CHILD].verb == "attend" and not c.delivered
            clock.advance(w, t.due)
            assert c.delivered == w.people[CHILD].inventory["food"] == 3
            assert p.inventory["food"] == (1 if supply == "roast" else 3)
            assert not p.labor
        else:
            assert c.choice == "ask for help"
            assert p.inventory[item] == 2 and p.inventory["fuel"] == 1
        if supply == "jar":
            assert w.economy.jar[G] == 1
        w.check()
