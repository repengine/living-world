"""Only supply and travel conditions differ. Nobody is assigned an errand or a shift."""

from pathlib import Path

import pytest

from living_world.application.journal import Ledger
from living_world.domain import accounts
from living_world.domain.state import Command, H, World
from living_world.settings.coast import opening
from living_world.simulation import accommodation, clock

TOWN = "Greyhaven"
SHOP = TOWN + " market"
START = 3 * H


def dispersed(*, child: bool = False) -> World:
    w = opening()
    w.at = START - 1
    n = "Iona" if child else "Fara"
    p = w.people[n]
    p.site = w.economy.homes[p.home].site
    w.services[TOWN]["market"] = "Yard"
    w.ways[TOWN]["Yard"].minutes = 12
    w.ways[TOWN][p.site].minutes = 18
    if child:
        w.people["Effie"].clothing.condition = 0
    else:
        w.economy.assets[p.home + " roof"].condition = 0
    accounts.endow(w, n, 10, {})
    w.check()
    return w


def remove(w: World, item: str) -> None:
    accounts.consume(w, SHOP, item, accounts.available(w, SHOP, item))


def test_owner_checks_the_directory_and_sees_alternatives_only_at_the_stalls(tmp_path: Path) -> None:
    db = Ledger(tmp_path)
    n = "Fara"
    leaving = []
    for branch, item, units in (("logs", "wood", 2), ("sawn", "boards", 1), ("empty", "", 0)):
        w = dispersed()
        if item != "wood":
            remove(w, "wood")
        if not item:
            remove(w, "boards")
        p = w.people[n]
        key = p.home + " roof"
        assert not accommodation.free(w, p.home)
        db.start(branch, w)
        _, trip = db.run(branch, Command(kind="advance", until=START + 15 * 60))
        chart = trip.people[n].directions[TOWN]
        assert trip.people[n].site == "Square" and chart.destinations["market"] == "Yard"
        assert not chart.board and n in trip.journeys and trip.tasks[n].item == "Yard"
        assert trip.people[n].coins == p.coins
        leaving.append([(e.kind, e.text, e.changes) for e in db.history(branch) if e.actor == n])
        _, offer = db.run(branch, Command(kind="advance", until=START + 27 * 60))
        assert offer.people[n].site == "Yard" and not offer.economy.assets[key].condition
        if not item:
            assert offer.tasks[n].verb == "move" and offer.tasks[n].item == "Inn"
            rev, back = db.run(branch, Command(kind="advance", until=START + 45 * 60))
            assert back.people[n].site == "Inn" and back.people[n].coins == p.coins
            assert not accommodation.free(back, p.home)
            assert any(x.kind == "materials unavailable" and x.actor == n for x in db.history(branch))
        else:
            buy = offer.tasks[n]
            assert buy.holds[SHOP] == {item: units}
            _, returned = db.run(branch, Command(kind="advance", until=START + 105 * 60))
            repair = returned.tasks[n]
            assert (
                returned.people[n].site == "Inn"
                and repair.batch
                and repair.batch.inputs == {item: units}
            )
            assert returned.people[n].coins == p.coins - w.economy.markets[TOWN].prices[item] * units
            assert not accommodation.free(returned, p.home) and repair.due == START + 225 * 60
            rev, patched = db.run(branch, Command(kind="advance", until=repair.due))
            assert patched.people[n].labor == p.labor - 3 and patched.people[n].on_foot == 45 * 60
            assert patched.economy.assets[key].maker == n and accommodation.free(patched, p.home) > 0
            [receipt] = [
                e
                for e in db.history(branch, limit=patched.serial)
                if e.actor == n and e.kind == "roof repair"
            ]
            assert receipt.changes[item] == -units and receipt.at == repair.due
            assert patched.economy.assets[key].source == receipt.number
        assert db.replay(branch) == rev
    assert leaving[0] and leaving[0] == leaving[1] == leaving[2]


@pytest.mark.parametrize("change", ["none", "absent", "price", "no money", "path"])
def test_guardian_seeks_cloth_and_returns_to_the_last_place_the_child_was_seen(change: str) -> None:
    w = dispersed(child=True)
    p = w.people["Iona"]
    child = w.people["Effie"]
    if change == "no money":
        accounts.transfer(w, p.name, "outside", "coins", p.coins)
    if change == "path":
        w.ways[TOWN]["Yard"].closed_until = 8 * H
    before = p.coins
    clock.advance(w, START)
    if change in {"path", "no money"}:
        assert p.name not in w.tasks and not child.clothing.condition
        assert p.coins == before and p.site == "Square"
        return
    assert w.tasks[p.name].item == "Yard"
    clock.advance(w, START + 12 * 60)
    buy = w.tasks[p.name]
    assert buy.verb == "buy" and buy.holds[SHOP] == {"cloth": 1}
    if change == "price":
        w.economy.markets[TOWN].prices["cloth"] += 1
    clock.advance(w, buy.due)
    if change == "price":
        assert p.site == "Yard" and p.coins == before and not p.inventory.get("cloth")
        assert not child.clothing.condition and p.name not in w.journeys
    else:
        assert p.inventory["cloth"] == 1 and w.tasks[p.name].item == "Square"
        if change == "absent":
            child.site = "Mill"
        clock.advance(w, START + 90 * 60)
        assert p.site == "Square" and p.coins == before - buy.limit and not child.clothing.condition
        if change == "absent":
            assert p.name not in w.journeys and p.inventory["cloth"] == 1
            assert any(e.actor == p.name and e.kind == "journey impeded" for e in w.events)
        else:
            job = w.tasks[p.name]
            assert job.verb == "repair" and job.due == START + 210 * 60
            clock.advance(w, job.due)
            assert child.clothing.condition > 0 and child.clothing.maker == p.name
            assert p.labor == 5 and p.on_foot == 30 * 60 and not p.inventory["cloth"]
    w.check()
