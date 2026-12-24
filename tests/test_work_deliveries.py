"""Produce, return and offer only what has actually been made."""

from pathlib import Path

import pytest
from test_dependents import CHILD, G, short

from living_world.application.journal import Ledger
from living_world.domain import Invalid, accounts, digest
from living_world.domain.state import Command, H, Task, World
from living_world.domain.ties import bond
from living_world.settings.coast import opening
from living_world.simulation import (
    activities,
    clock,
    decisions,
    dependents,
    directions,
    play,
    production,
)


def supplies(*, tired: bool = False, kitchen: bool = False, empty: bool = False) -> World:
    w = short(poor=True)
    p = w.people[G]
    w.at = 4 * H
    p.labor = 2 if tired else 5
    town = p.town
    w.services[town]["market"] = "Inn"
    pool = w.economy.land[town].resources["wild"]
    pool.location = "Wood"
    if empty:
        production.withdraw(pool, pool.stock)
    if kitchen:
        accounts.endow(w, G, 0, {"flour": 2, "fuel": 1})
        w.services[town]["work:hearth"] = "Mill"
        w.services[town]["water"] = "Fields"
    dependents.consider(w, CHILD, decisions.disabled, submit=clock.begin)
    return w


def test_an_unseen_shortage_does_not_cancel_a_trip_before_departure() -> None:
    w = supplies()
    empty = supplies(empty=True)
    assert w.care_plans[CHILD] == empty.care_plans[CHILD]
    assert w.journeys[G] == empty.journeys[G]
    assert w.care_plans[CHILD].choice == "gather for food"
    for branch in w, empty:
        assert branch.tasks[G].item == "Wood" and not directions.report(branch, G, "wild")
        clock.advance(branch, branch.tasks[G].due)
        report = directions.report(branch, G, "wild")
        assert report and report.site == "Wood" and bool(report.available) == (branch is w)
        assert not branch.care_plans[CHILD].delivered
        branch.check()
    assert empty.care_plans[CHILD].obstacle and not empty.people[G].inventory["food"]
    assert not any(e.actor == G and e.kind == "work" for e in empty.events)
    assert w.tasks[G].verb == "work"
    clock.advance(w, 391 * 60)
    assert w.care_plans[CHILD].delivered == 2 and not w.people[G].inventory["food"]
    assert w.people[CHILD].inventory["food"] == 2 and w.people[G].labor == 3
    exhausted = supplies(tired=True)
    c = exhausted.care_plans[CHILD]
    assert c.choice == "ask for help" and "gather for food" in c.options
    assert exhausted.tasks[G].verb == "seek meals"
    w.check()


@pytest.mark.parametrize("intervened", [True, False])
def test_draw_make_return_check_and_deliver_are_separate_steps(
    tmp_path: Path, intervened: bool
) -> None:
    w = supplies(kitchen=True)
    assert w.care_plans[CHILD].choice == "hearth for food"
    steps = w.journeys[G].stops
    assert [s.destination for s in steps] == ["water", "work:hearth", "site:Square"]
    assert [s.seconds for s in steps] == [H, 2 * H, 60]
    assert not w.people[G].inventory.get("food") and CHILD not in w.tasks
    db = Ledger(tmp_path)
    db.start("cooking", w)

    def at(minutes: int) -> World:
        return db.run("cooking", Command(kind="advance", until=minutes * 60))[1]

    water = at(315)
    assert water.economy.jar[G] == 1 and water.people[G].site == "Fields"
    start = at(330)
    job = start.tasks[G]
    assert job.verb == "work" and job.item == "hearth" and job.batch and job.batch.carried_water == 1
    assert accounts.claims(job)[G] == {"flour": 2, "fuel": 1, "pan": 1} and CHILD not in start.tasks
    assert all(not accounts.available(start, G, item) for item in ("flour", "fuel", "pan"))
    before = at(449)
    assert not before.people[G].inventory["food"] and before.economy.jar[G] == 1
    assert not before.care_plans[CHILD].delivered and before.tasks[G].item == "hearth"
    done = at(450)
    assert done.people[G].inventory["food"] == 6 and not done.economy.jar[G]
    assert done.people[G].site == "Mill" and done.tasks[G].item == "Square"
    assert not done.people[CHILD].inventory["food"] and not done.care_plans[CHILD].delivered
    receipt = done.people[G].routine.outcome
    step = done.journeys[G].stops[0].task
    assert step and step.collected == receipt and step.units == 3
    history = db.history("cooking", limit=done.serial)
    work = next(e for e in history if e.number == receipt)
    assert work.kind == "work" and work.changes["food"] == 6
    assert any(e.actor == G and e.kind == "water used" and e.number < receipt for e in history)
    if intervened:
        accounts.endow(done, CHILD, 0, {"food": 3})
        clock.advance(done, 465 * 60)
        assert done.people[G].site == "Square" and done.people[G].inventory["food"] == 6
        assert not done.care_plans[CHILD].delivered
        assert any(e.actor == G and e.kind == "journey superseded" for e in done.events)
        done.check()
    else:
        arrival = at(465)
        assert arrival.tasks[G].verb == "provide" and arrival.tasks[CHILD].attending == "provide"
        assert arrival.tasks[G].collected == receipt
        given = at(466)
        assert given.people[CHILD].inventory["food"] == given.care_plans[CHILD].delivered == 3
        assert given.people[G].inventory["food"] == 3 and given.people[G].inventory["pan"] == 1
        assert db.replay("cooking") == 6


def boards(
    *,
    resident: bool = False,
    willing: bool = True,
    recipient: str = "Orla",
    trust: int = 80,
    remaining: int = 8,
) -> World:
    w = opening(42, False)
    n, k = "Bess", recipient
    p, q = w.people[n], w.people[k]
    q.labor = remaining
    w.at = 15 * H if resident else 0
    w.services[p.town]["work:build"] = "Mill"
    p.traits["empathy"] = 95 if willing else 10
    bond(p, k).trust = 80 if willing else 0
    bond(q, n).trust = trust
    accounts.endow(w, n, 0, {"wood": 3})
    accounts.transfer(w, n, "outside", "coins", p.coins)
    if not resident:
        play.enter(w, n, "")
    t = Task(actor=k, verb="request", target=n, item="boards", units=2)
    clock.begin(w, t)
    clock.advance(w, t.due)
    return w


def test_the_same_request_can_prompt_a_refusal_or_an_independent_production_trip() -> None:
    refused = boards(resident=True, willing=False)
    n, k = "Bess", "Orla"
    assert refused.appeals[k].refused == [n] and not refused.appeals[k].pledged
    w = boards(resident=True)
    a = w.appeals[k]
    assert a.pledged == [n] and not a.refused
    clock.advance(w, a.dispatch_at)
    first = w.tasks[n]
    assert first.item == "Mill" and n in w.people[k].deliveries
    decision = next(e for e in w.events if e.actor == n and e.kind == "supply decision")
    assert decision.choice == "work" and decision.changes["amount"] == 2 and a.source in decision.causes
    clock.advance(w, first.due)
    job = w.tasks[n]
    assert job.delivery and job.delivery.agreement == a.source and job.verb == "work"
    assert job.batch and job.batch.account == n and accounts.claims(job) == {n: {"wood": 2}}
    assert not accounts.available(w, n, "wood") and accounts.possessed(w, n)["wood"] == 2
    assert job.item == "build" and job.units == 1 and job.handoff_units == 2
    assert job.due == first.due + 4 * H and not a.attempts
    clock.advance(w, job.due)
    assert not a.attempts and w.people[n].inventory["boards"] == 3
    clock.advance(w, w.tasks[n].due)
    assert w.tasks[k].attending == "answer" and w.tasks[n].holds[n] == {"boards": 2}
    clock.advance(w, w.tasks[n].due)
    assert k not in w.appeals and a.attempts[n] > decision.number
    assert w.people[n].inventory["boards"] == 1 and w.people[k].inventory["boards"] == 2
    w.check()


@pytest.mark.parametrize("delay", [0, 1])
def test_an_explicit_method_is_available_directly_and_by_order(delay: int) -> None:
    w = boards()
    initial = digest(w)
    text = next(s for s in play.suggestions(w) if "making" in s and "boards" in s)
    assert digest(w) == initial
    assert text == "answer by making 2 boards for Orla using build"
    start = w.at
    if delay:
        play.step(w, Command(kind="order", text="in 1m, " + text), decisions.disabled)
        play.step(w, Command(kind="wait", until=start + (271 + delay) * 60), decisions.disabled)
    else:
        play.step(w, Command(kind="action", text=text), decisions.disabled)
    assert w.at == start + (271 + delay) * 60 and "Orla" not in w.appeals
    assert w.people["Orla"].inventory["boards"] == 2 and w.people["Bess"].inventory["boards"] == 1
    made = next(e for e in w.events if e.actor == "Bess" and e.kind == "work")
    shared = next(e for e in w.events if e.kind == "assistance")
    assert made.site == "Mill" and shared.site == "Square" and shared.at - made.at == 16 * 60
    assert shared.resolution and shared.resolution.attended == {"Orla": 60}
    w.check()


def test_a_proposed_method_cannot_promote_a_private_shift_to_paid_or_change_the_requested_goods() -> (
    None
):
    w = boards()
    n = "Bess"
    for text in (
        "answer by making 2 cloth for Orla using build",
        "answer by making 2 boards for Orla using fish",
        "make 4 boards for Orla using build",
    ):
        with pytest.raises(Invalid):
            play.step(w, Command(kind="action", text=text), decisions.disabled)
        assert not w.tasks and not w.journeys
    t = play.parse(w, "make 2 boards for Orla using build", "", decisions.disabled)
    t.work_for = "paid"
    with pytest.raises(Invalid, match="private shift"):
        clock.begin(w, t)
    t.work_for = "private"
    clock.begin(w, t)
    clock.advance(w, w.tasks[n].due + H)
    job = w.tasks[n]
    assert job.verb == "work" and job.delivery and job.delivery.product
    assert w.people[n].inventory["wood"] == 1
    changed = w.model_copy(deep=True)
    follow = changed.journeys[n].stops[1].task
    assert follow
    follow.units = 3
    clock.advance(changed, job.due)
    assert changed.people[n].inventory["wood"] == 3 and not changed.people[n].inventory.get("boards")
    assert not changed.journeys and changed.appeals["Orla"].amount == 2
    activities.stop(w, n, suspend=True)
    assert w.people[n].inventory["wood"] == 3 and not w.people[n].inventory.get("boards")
    activities.resume(w, n)
    clock.advance(w, job.due + 16 * 60)
    assert w.people["Orla"].inventory["boards"] == 2 and w.appeals["Orla"].amount == 2
    assert w.people[n].inventory["boards"] == 1
    w.check()
