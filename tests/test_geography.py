"""Physical action cannot ignore the addresses of goods, facilities and people."""

import pytest

from living_world.domain import Invalid, accounts
from living_world.domain.presence import at_home, at_service, together
from living_world.domain.state import H, Task
from living_world.settings.coast import opening
from living_world.simulation import activities, clock, geography, play, production


def test_departure_suspends_contact_until_arrival_or_withdrawal() -> None:
    w = opening(42, False)
    n, k = "Kit", "Iona"
    town = w.people[n].town
    play.enter(w, n, "")
    assert together(w, n, k) and at_home(w, n)
    walk = Task(actor=n, verb="move", item="Mill")
    clock.begin(w, walk)
    assert not play.nearby(w) and not at_home(w, n) and not at_service(w, n, "market")
    assert "on the way" in play.scene(w)
    w.emit(k, "argument", "Where are you?", audience=[k, n])
    assert w.events[-1].audience == [k] and w.events[-1].site == "Square"
    w.emit(k, "notice", "Come and listen.", public=True)
    assert n not in w.events[-1].audience
    clock.advance(w, walk.due)
    assert "at the Mill" in play.scene(w)
    w.emit(k, "talk", "Answer me.", audience=[n, k])
    assert w.events[-1].audience == [k]
    clock.begin(w, Task(actor=n, verb="move", item="Square"))
    clock.advance(w, w.at + 60)
    w.ways[town]["Square"].closed_until = H
    clock.advance(w, w.tasks[n].due)
    assert not together(w, n, k) and w.people[n].site == "Mill"
    assert w.events[-1].kind == "blocked"
    w.check()


def test_raw_grounds_and_fixed_tools_must_be_together_for_the_entire_shift() -> None:
    w = opening(42, False)
    n = "Kit"
    p = w.people[n]
    fish = w.economy.land[p.town].resources["fish"]
    nets = w.economy.assets[w.economy.tools[n]]
    fish.location = "Ford"
    nets.site = "Harbor"
    task = Task(actor=n, verb="work", item="fish", work_for="private")
    quote = production.plan(w, n, "fish", n)
    assert quote and not geography.at_workplace(w, quote)
    for site in ("Square", "Harbor", "Ford"):
        p.site = site
        with pytest.raises(Invalid, match="local access"):
            clock.begin(w, task.model_copy())
    nets.site = p.site
    clock.begin(w, task)
    assert accounts.unclaimed(w, p.town, "fish") < fish.stock
    clock.advance(w, H)
    activities.stop(w, n, suspend=True)
    nets.site = "Inn"
    with pytest.raises(Invalid, match="local access"):
        activities.resume(w, n)
    nets.site = p.site
    activities.resume(w, n)
    clock.advance(w, task.due - 1)
    fish.location = "Mill"
    clock.advance(w, task.due)
    assert w.events[-1].kind == "blocked" and not fish.drawn
    assert p.labor == 4 and "fish" not in p.inventory
    assert not w.economy.occupied
    w.check()


def test_land_and_ingredient_stores_are_physical_even_when_owned_or_authorized() -> None:
    w = opening()
    field = w.economy.fields["Giles plot"]
    field.site = "Fields"
    with pytest.raises(Invalid, match="local access"):
        clock.begin(w, Task(actor="Giles", verb="work", item="till", work_for="paid"))
    n = "Bess"
    p = w.people[n]
    shop = p.town + " market"
    w.services[p.town]["work:build"] = "Yard"
    accounts.transfer(w, shop, n, "wood", 2)
    with pytest.raises(Invalid, match="local access"):
        clock.begin(w, Task(actor=n, verb="work", item="build", work_for="private"))
    assert p.inventory["wood"] == 2
    p.site = "Yard"
    clock.begin(w, Task(actor=n, verb="work", item="build", work_for="private"))
    assert p.inventory["wood"] == 0
    clock.advance(w, w.tasks[n].due)
    assert p.inventory["boards"] and not field.sown
    w.check()
