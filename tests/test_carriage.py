"""Work is a sequence of decisions, travel and physical acts under separate titles."""

from pathlib import Path

import pytest
from operations import complete_activity
from settlements import district

from living_world.application.journal import Ledger
from living_world.domain import Invalid, accounts
from living_world.domain.resources import PACK
from living_world.domain.state import DAY, Command, H, Task, World
from living_world.settings.coast import opening
from living_world.simulation import activities, clock, kin, mandates, passage, play
from living_world.simulation.decisions import disabled


def test_worker_lives_through_each_leg_and_is_paid_only_after_delivery(tmp_path: Path) -> None:
    db = Ledger(tmp_path)
    w = district()
    db.start("coast", w)
    n = "Ewan"
    market = w.towns[0] + " market"

    def at(minute: int) -> World:
        rev, x = db.run("coast", Command(kind="advance", until=minute * 60))
        x.check()
        assert db.replay("coast") == rev
        return x

    first = at(375)
    assert first.people[n].routine.choice == "fish"
    assert first.tasks[n].cart and first.tasks[n].cart != first.tasks["Ruan"].cart
    assert n not in first.economy.loads
    during = at(391)
    load = during.economy.loads[n]
    assert load.order and not load.manifest and not load.performance
    assert load.capacity >= load.order.outputs["fish"] > PACK
    assert during.people[n].site == "Harbor" and during.tasks[n].verb == "work"
    assert during.economy.land[w.towns[0]].resources["fish"].drawn == 0
    assert during.economy.loads["Bess"].manifest == {"wood": 2}
    assert during.economy.loads["Jon"].manifest == {"grain": 9}
    assert during.people["Jon"].site == "Fields"
    start = at(631)
    catch = start.economy.loads[n]
    assert catch.manifest == {"fish": 15} and catch.performance
    assert start.economy.loads["Bess"].manifest == {"boards": 3}
    assert not accounts.available(start, n, "fish") and not accounts.available(start, market, "fish")
    assert not start.economy.wages.get(n) and not passage.packed(start, n)
    at_counter = at(646)
    assert not accounts.available(at_counter, market, "fish")
    assert at_counter.tasks[n].holds == {catch.account: catch.manifest}
    done = at(647)
    assert accounts.available(done, market, "fish") == 28 and n not in done.economy.loads
    assert done.economy.wages[n] == load.order.wage == 7
    assert catch.account not in done.economy.stock
    history = [e for e in db.history("coast", limit=600) if e.actor == n]
    wage = next(e for e in history if e.kind == "wage")
    delivery = next(e for e in history if e.kind == "load delivered")
    work = next(e for e in history if e.number == catch.performance)
    assert work.site == "Harbor" and work.resolution and work.resolution.elapsed == 4 * H
    assert delivery.site == wage.site == "Market" and work.number in delivery.causes
    assert delivery.resolution and delivery.resolution.elapsed == 60
    assert work.number in wage.causes
    assert at(662).people[n].site == "Square"


def test_unseen_depletion_and_a_personal_observation_change_tomorrows_choice() -> None:
    ready, empty = district(), district(depleted=True)
    n = "Ewan"
    for w in (ready, empty):
        clock.advance(w, 390 * 60)
        assert w.tasks[n].item == "Harbor" and w.people[n].routine.choice == "fish"
        assert "fish" not in w.people[n].directions[w.towns[0]].surveyed
    assert ready.people[n].routine.eligible == empty.people[n].routine.eligible
    for w in (ready, empty):
        clock.advance(w, DAY + 376 * 60)
        w.check()
    assert ready.people[n].routine.choice == "fish"
    r = empty.people[n].routine
    report = empty.people[n].directions[empty.towns[0]].surveyed["fish"]
    decision = next(e for e in empty.events if e.number == r.source)
    assert report.available == 0 and report.source in decision.causes
    assert "fish" in r.unavailable and "fish" not in r.eligible
    assert "fish" not in empty.people["Bess"].directions[w.towns[0]].surveyed
    assert len(r.eligible) > 1 and r.choice in r.eligible
    assert not empty.economy.wages.get(n) and n not in empty.economy.loads
    assert any(e.actor == n and e.kind == "supplies returned" for e in empty.events)
    assert not any(e.actor == n and e.kind == "work" for e in empty.events)


def test_revocation_before_acceptance_returns_supplies_after_acceptance_preserves_claim() -> None:
    before, after = district(), district()
    n = "Bess"
    for w, minute in ((before, 390), (after, 391)):
        clock.advance(w, minute * 60)
        town = w.towns[0]
        signer = mandates.signer(w, town, False)
        if signer in w.tasks:
            activities.stop(w, signer)
        assert w.people[signer].site == "Market"
        complete_activity(w, signer, "reserve", "freeze payroll", units=1)
        clock.advance(w, 13 * H)
        w.check()
        assert n not in w.economy.loads
    assert not before.economy.wages.get(n) and after.economy.wages[n]
    assert any(
        e.actor == n and e.kind == "supplies returned" and e.changes == {"wood": 2}
        for e in before.events
    )
    assert any(
        e.actor == n and e.kind == "load delivered" and e.changes == {"boards": 3} for e in after.events
    )


def test_cancel_and_death_preserve_separate_titles_and_earned_pay() -> None:
    w = district()
    clock.advance(w, 400 * 60)
    activities.stop(w, "Bess")
    held = w.economy.loads["Bess"]
    assert accounts.available(w, held.account, "wood") == 2
    assert "Bess" not in w.journeys and not passage.packed(w, "Bess")
    clock.advance(w, 631 * 60)
    kin.death(w, "Ewan", "accident")
    town = w.towns[0]
    key = next(k for k, d in w.society.deposits.items() if d.owner == town and d.site == "Harbor")
    assert accounts.available(w, key, "fish") == 15
    assert not accounts.available(w, town + " market", "fish")
    assert w.economy.arrears[town + " market"][w.society.estates["Ewan"]] == 7
    clock.advance(w, 13 * H)
    assert not w.economy.wages.get("Bess") and held.account not in w.economy.stock
    w.check()


def test_player_and_standing_work_collect_supplies_travel_and_make_the_same_delivery() -> None:
    for kind, text, delay in (
        ("action", "travel for work paid build", 0),
        ("order", "in 1 hour, travel for work paid build", H),
    ):
        w = district()
        n = "Bess"
        play.enter(w, n, "")
        with pytest.raises(Invalid):
            clock.begin(w, Task(actor=n, verb="work", work_for="paid", item="build"))
        play.step(w, Command(kind=kind, text=text), disabled)
        if delay:
            clock.advance(w, delay + 287 * 60)
        assert w.at == delay + 287 * 60
        assert w.people[n].site == "Market" and w.economy.wages[n]
        delivery = next(e for e in w.events if e.actor == n and e.kind == "load delivered")
        assert delivery.changes == {"boards": 3} and delivery.at == w.at
        assert [(e.site, e.at - delay) for e in w.events if e.actor == n and e.kind == "work"] == [
            ("Yard", 271 * 60)
        ]
        w.check()


def test_private_trip_and_public_cooking_with_a_separate_water_stop() -> None:
    w = district()
    play.enter(w, "Kit", "")
    play.step(w, Command(kind="action", text="travel for work private fish"), disabled)
    assert w.at == 270 * 60 and w.people["Kit"].site == "Harbor"
    assert accounts.available(w, "Kit", "fish") == 11 and not w.economy.wages.get("Kit")
    w.check()
    x = district()
    play.enter(x, "Ada", "")
    play.step(x, Command(kind="action", text="travel for work paid hearth"), disabled)
    assert [
        (e.site, e.at // 60)
        for e in x.events
        if e.actor == "Ada" and e.kind in {"carry", "water used", "load delivered"}
    ] == [("Ford", 91), ("Mill", 226), ("Market", 242)]
    assert not x.economy.jar["Ada"] and x.economy.wages["Ada"]
    x.check()


def test_short_direct_walk_remembers_the_source_left_behind() -> None:
    w = opening(42, False)
    play.enter(w, "Kit", "")
    with pytest.raises(Invalid, match="already"):
        play.step(w, Command(kind="action", text="walk to Square"), disabled)
    assert not w.at and not w.tasks
    play.step(w, Command(kind="action", text="go to Fields"), disabled)
    assert w.people["Kit"].directions[w.towns[0]].destinations["source:wild"] == "Square"
    with pytest.raises(Invalid, match="local access"):
        play.step(w, Command(kind="action", text="work gather"), disabled)
    play.step(w, Command(kind="action", text="travel for work private gather"), disabled)
    assert w.at == 150 * 60 and w.people["Kit"].site == "Square"
    w.check()


def test_volunteer_output_credits_the_market_only_on_the_actual_return() -> None:
    w = district()
    n = "Bess"
    market = w.people[n].town + " market"
    before = accounts.available(w, market, "boards")
    play.enter(w, n, "")
    play.step(w, Command(kind="order", text="in 1 hour, travel for work voluntary build"), disabled)
    clock.advance(w, H + 271 * 60)
    assert w.people[n].site == "Yard" and w.tasks[n].verb == "move"
    load = w.economy.loads[n]
    assert load.performance and load.manifest == {"boards": 3}
    assert accounts.available(w, market, "boards") == before
    assert not any(e.kind == "market contribution" for e in w.events)
    w.check()

    stopped = World.model_validate_json(w.model_dump_json())
    activities.stop(stopped, n)
    until = H + 287 * 60
    clock.advance(stopped, until)
    assert n not in stopped.journeys and stopped.economy.loads[n].manifest == load.manifest
    assert accounts.available(stopped, market, "boards") == before
    assert not any(e.kind == "market contribution" for e in stopped.events)
    stopped.check()

    clock.advance(w, until)
    [delivered, credit] = [
        e for e in w.events if e.actor == n and e.kind in {"load delivered", "market contribution"}
    ]
    assert {load.performance, delivered.number} <= set(credit.causes)
    assert delivered.at == credit.at == until and credit.changes == {"boards": 3}
    assert accounts.available(w, market, "boards") == before + 3 and n not in w.economy.loads
    assert not w.economy.wages.get(n) and w.people[n].site == "Market"
    w.check()
