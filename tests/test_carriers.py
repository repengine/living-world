"""Who can get back to the household in time, and who decides to try?"""

from pathlib import Path

import pytest
from operations import complete_activity

from living_world.application.journal import Ledger
from living_world.domain.state import Command, H, World
from living_world.settings.coast import opening
from living_world.simulation import activities, clock, drinking, politics, production


def before_round() -> World:
    w = opening(42, layout="districts")
    w.at = 5 * H - 1
    w.people["Effie"].thirst = 1
    return w


@pytest.mark.parametrize(
    ("case", "carrier"),
    [
        ("ordinary", "Iona"),
        ("tired", "Ewan"),
        ("reluctant", "Ewan"),
        ("too costly", "Kit"),
        ("absent", "Kit"),
    ],
)
def test_household_asks_only_people_who_can_make_the_return(case: str, carrier: str) -> None:
    w = before_round()
    n, g = "Effie", "Iona"
    p = w.people[g]
    if case == "tired":
        p.on_foot = 3000
        p.labor = 1
    elif case == "reluctant":
        p.hunger, p.thirst = 5, 4
        p.traits["empathy"] = p.customs["care"] = 0
    elif case == "too costly":
        p.health, p.labor = 16, 2
        p.traits["loyalty"] = 0
    elif case == "absent":
        p.away = True
        w.people["Ewan"].away = True
    clock.advance(w, 5 * H)
    offers = [e for e in w.events if e.kind == "water decision" and e.counterparty == n]
    assert offers[-1].actor == carrier and offers[-1].choice == "bring water"
    assert all(not e.audience for e in offers)
    if case == "tired" or case == "absent":
        assert not any(e.actor == g for e in offers)
        reasons = w.economy.water_obstacles[n]
        assert any(("strength" if case == "tired" else "absent") in line for line in reasons)
    if case == "reluctant":
        assert offers[0].actor == g and offers[0].choice == "decline"
        assert offers[0].changes["help"] < offers[0].changes["keep time and supplies"]
    if case == "too costly":
        assert offers[0].actor == g and offers[0].choice == "bring water"
        assert any(
            e.kind == "journey considered" and e.choice == "stay" and e.actor == g for e in w.events
        )
    expected = next(q for q in w.revisit if q.person == n and q.waiting_for == carrier)
    task = w.journeys[carrier].stops[0].task
    assert task and n in task.clients and task.decision == offers[-1].number
    assert w.tasks[carrier].verb == "move" and n not in w.tasks
    w.check()
    clock.advance(w, expected.due - 1)
    assert w.tasks[n].attending == "fetch" and not w.economy.drink_credit.get(n)
    assert w.economy.jar[carrier] and w.economy.trips[carrier] == 1
    clock.advance(w, expected.due)
    assert w.economy.delivered_by[n] == carrier and w.economy.drink_credit[n] == 1
    assert not any(q.person == n and q.waiting_for for q in w.revisit)
    assert not w.economy.jar[carrier] and n not in w.economy.water_limits
    w.check()


@pytest.mark.parametrize("change", ["kept", "arrest", "cancel", "declined"])
def test_no_news_until_the_expected_handoff_then_a_different_offer(tmp_path: Path, change: str) -> None:
    w = opening(42, layout="districts")
    g, n, k = "Iona", "Effie", "Ewan"
    p = w.people[g]
    w.at = 8 * H
    # Isolate one request between rounds. No carrier, route or answer is prescribed.
    drinking.distribute(w, p.town, [n], {p.home: [n, k, g]}, submit=clock.begin)
    planned = next(q for q in w.revisit if q.person == n)
    assert planned.waiting_for == g
    seen = next(e for e in w.events if e.number == planned.source)
    assert seen.kind == "expected delivery" and seen.until == planned.due
    clock.advance(w, 8 * H + 20 * 60)
    if change == "arrest":
        politics.hold(w, g, w.emit("Mira", "arrest", "A warrant."))
    if change == "cancel":
        activities.stop(w, g)
    if change == "declined":
        w.people[n].reputation[g] = -10
    clock.advance(w, planned.due - 1)
    assert k not in w.tasks and not w.economy.drink_credit.get(n)
    assert not any(e.kind == "reconsidered" and e.actor == n for e in w.events)
    db = Ledger(tmp_path)
    db.start("delivery", w)
    _, review = db.run("delivery", Command(kind="advance", until=planned.due))
    if change == "kept":
        assert review.economy.delivered_by[n] == g and k not in review.tasks
        assert not any(e.kind == "reconsidered" and e.actor == n for e in db.history("delivery"))
    else:
        assert review.tasks[k].verb == "move" and not review.economy.drink_credit.get(n)
        heard = next(e for e in db.history("delivery") if e.actor == n and e.kind == "reconsidered")
        assert heard.at == planned.due and seen.number in heard.causes
        assert next(q.waiting_for for q in review.revisit if q.person == n) == k
    rev, done = db.run("delivery", Command(kind="advance", until=planned.due + 2 * H))
    assert done.economy.delivered_by[n] == (g if change == "kept" else k)
    assert done.economy.drink_credit[n] == 1 and done.economy.consumed_water == 1
    assert done.economy.jar.get(g, 0) == int(change == "declined")
    assert Ledger(tmp_path).replay("delivery") == rev


@pytest.mark.parametrize("quantity", [1, 2])
def test_a_held_drink_can_still_reach_a_dependent_after_the_source_runs_out(quantity: int) -> None:
    w = opening()
    g, n = "Iona", "Effie"
    p = w.people[g]
    w.people[n].thirst = 1
    w.at = H + 1
    complete_activity(w, g, "carry", "water", units=quantity)
    pool = w.economy.land[p.town].resources["water"]
    production.withdraw(pool, pool.stock)
    clock.advance(w, 5 * H)
    assert w.tasks[g].verb == "drink" and not w.economy.drink_credit.get(n)
    assert any(q.person == n and q.actor == g and q.due == 5 * H + 60 for q in w.revisit)
    clock.advance(w, 5 * H + 60)
    assert w.economy.drink_credit[g] == 1 and not w.economy.drink_credit.get(n)
    if quantity == 2:
        hold = w.tasks[g].water
        assert hold and hold.shared == 1 and not hold.draw
        assert w.tasks[n].attending == "fetch" and w.tasks[n].due == w.at + 60
    else:
        assert w.economy.water_limits[n] == "empty source"
    clock.advance(w, 5 * H + 120)
    assert not w.economy.jar[g] and w.economy.trips[g] == 1
    assert w.economy.drink_credit.get(n, 0) == quantity - 1
    assert w.economy.consumed_water == quantity and not pool.stock
    w.check()


def test_a_distant_guardian_cannot_observe_an_urgent_need_by_household_membership() -> None:
    w = before_round()
    n, g = "Effie", "Iona"
    w.people[g].site = "Market"
    w.people["Ewan"].away = True
    w.people["Kit"].away = True
    clock.advance(w, 5 * H)
    assert g not in w.journeys and g not in w.tasks
    assert w.economy.water_limits[n] == "no able carrier"
    assert "guardian absent" in w.economy.water_obstacles[n]
    assert not any(e.kind == "water decision" and e.actor == g for e in w.events)
    w.check()
