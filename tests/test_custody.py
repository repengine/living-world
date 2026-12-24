"""Handing over a local load, attending a pickup and returning at the agreed hour."""

import pytest

from living_world.domain import accounts
from living_world.domain.making import Design
from living_world.domain.state import DAY, Command, H, Invalid, Task, World
from living_world.settings.coast import opening
from living_world.simulation import activities, clock, custody, kin, play, preparations
from living_world.simulation.decisions import disabled


def test_rent_is_left_at_the_harvest_site_then_collected_in_loads() -> None:
    w = opening()
    n = "Alys"
    p = w.people[n]
    town = p.town
    w.people["Vera"].site = "Fields"
    key = custody.rent_account(w, town, "Vera", n)
    assert key != n and w.society.deposits[key].site == "Fields"
    accounts.transfer(w, town + " market", key, "grain", 15)
    play.enter(w, n, "")
    with pytest.raises(Invalid, match="held"):
        clock.begin(w, Task(actor=n, verb="collect"))
    assert "collect" not in play.suggestions(w)
    play.step(w, Command(kind="action", text="go to Fields"), disabled)
    assert "collect" in play.suggestions(w)
    before = p.inventory.get("grain", 0)
    clock.begin(w, Task(actor=n, verb="collect"))
    assert w.economy.stock[key]["grain"] == 3
    clock.advance(w, w.at + 59)
    activities.stop(w, n, suspend=True)
    assert w.economy.stock[key]["grain"] == 15 and p.inventory.get("grain", 0) == before
    p.site = "Mill"
    with pytest.raises(Invalid, match="place"):
        activities.resume(w, n)
    p.site = "Fields"
    assert activities.resume(w, n).due == w.at + 1
    accounts.transfer(w, town + " market", key, "grain", 2)
    w.check()
    saved = World.model_validate_json(w.model_dump_json())
    for z in (w, saved):
        clock.advance(z, z.at + 1)
        assert z.people[n].inventory["grain"] == before + 12 and z.economy.stock[key]["grain"] == 5
        start = z.at
        play.step(z, Command(kind="action", text="collect"), disabled)
        assert z.at == start + 60 and key not in z.society.deposits
        assert z.people[n].inventory["grain"] == before + 17
        assert custody.rent_account(z, town, "Vera", n) == n
        z.check()
    assert w.model_dump_json() == saved.model_dump_json()


def test_owner_dies_while_collecting_an_object_and_coins() -> None:
    w = opening()
    n = "Ewan"
    p = w.people[n]
    kin.bequeath(w, n, "Kit")
    kin.bequeath(w, "Bess", n)
    accounts.endow(w, "Bess", 0, {"wood": 1})
    clock.begin(
        w,
        Task(
            actor="Bess",
            verb="make",
            item="model",
            design=Design(name="model", method="shape", material="wood"),
        ),
    )
    clock.advance(w, w.tasks["Bess"].due)
    piece = next(iter(w.workshop.pieces.values()))
    origin = piece.origin
    p.site = "Inn"
    coins = w.people["Bess"].coins
    kin.death(w, "Bess", "illness")
    key = piece.holder
    tools = w.economy.assets["Bess tools"]
    assert tools.owner == n and tools.depot == key and not tools.carried
    assert coins and w.economy.cash[key] == coins and piece.owner == n
    p.site = "Square"
    preparations.collections(w, submit=clock.begin)
    assert w.tasks[n].pieces == [origin] and not w.economy.cash[key]
    assert w.tasks[n].equipment == ["Bess tools"]
    kin.death(w, n, "illness")
    assert tools.owner == "Kit" and tools.depot == key
    assert w.economy.cash[key] == coins and w.society.deposits[key].owner == "Kit"
    assert piece.holder == key and piece.owner == "Kit" and key not in w.economy.occupied
    clock.begin(w, Task(actor="Kit", verb="collect"))
    clock.advance(w, w.at + 60)
    assert piece.holder == "Kit" and key not in w.society.deposits
    assert tools.carried and tools.owner == "Kit" and not tools.depot
    assert w.economy.tools["Kit"] == "Kit nets"
    w.check()


def test_agreed_absence_has_an_exact_return_distinct_from_an_early_attempt() -> None:
    w = opening()
    n = "Ruan"
    clock.advance(w, 17)
    clock.begin(w, Task(actor=n, verb="leave", units=1))
    clock.advance(w, H + 17)
    due = w.at + DAY
    assert w.people[n].return_at == due and w.people[n].away
    early = w.model_copy(deep=True)
    clock.begin(early, Task(actor=n, verb="return"))
    clock.advance(early, early.at + H - 1)
    assert early.people[n].away
    clock.advance(early, early.at + 1)
    assert not early.people[n].away and not early.people[n].return_at
    clock.advance(w, due - 1)
    assert w.people[n].away
    closed = w.model_copy(deep=True)
    clock.block(closed, "outside", 1)
    clock.advance(w, due)
    assert w.society.arrivals == 1 and not w.people[n].away
    assert next(e.at for e in w.events if e.kind == "return" and e.actor == n) == due
    clock.advance(closed, due)
    assert closed.people[n].away
    clock.advance(closed, 2 * DAY)
    assert not closed.people[n].away and closed.society.arrivals == 1
    closed.check()
