"""A private decision can change on a visit. A change elsewhere is insufficient."""

import pytest

from living_world.domain import Invalid, accounts
from living_world.domain.resources import Waterworks
from living_world.domain.state import DAY, H, World
from living_world.settings.coast import opening
from living_world.simulation import clock, decisions, directions, plans, production, surveys

TOWN = "Greyhaven"
SHOP = TOWN + " market"


def shortage(w: World) -> None:
    accounts.consume(w, SHOP, "food", accounts.available(w, SHOP, "food"))
    pool = w.economy.land[TOWN].resources["water"]
    production.withdraw(pool, pool.stock)


def test_unseen_changes_at_the_stalls_and_the_spring_cannot_prompt_a_request() -> None:
    w = opening(layout="districts")
    n = "Ruan"
    p = w.people[n]
    p.site = "Market"
    p.hunger = 4
    directions.observe(w, n, 0)
    p.site = "Inn"
    dark = w.model_copy(deep=True)
    shortage(dark)
    expected = plans.relief_options(w, n)
    assert expected == plans.relief_options(dark, n) and "petition for relief" in expected
    q = dark.people[n]
    q.site = "Market"
    directions.observe(dark, n, 0)
    q.site = "Inn"
    revised = plans.relief_options(dark, n)
    assert "order six grain" in revised and "petition for relief" not in revised
    assert "petition for water" not in revised
    q.site = "Ford"
    directions.observe(dark, n, 0)
    q.site = "Inn"
    assert "petition for water" in plans.relief_options(dark, n)
    dark.check()
    board = q.directions[TOWN].board
    assert board and (source := dark.current_event(board.source))
    assert source.actor == n and source.site == "Market" and source.audience == [n]
    board.source = dark.serial
    with pytest.raises(Invalid, match="directions"):
        dark.check()


def test_a_repair_observation_survives_a_walk_and_can_be_wrong() -> None:
    w = opening(layout="districts")
    n = "Bess"
    p = w.people[n]
    p.thirst = 1
    p.site = "Market"
    w.economy.projects[TOWN + " well"] = Waterworks(
        town=TOWN, owner=n, site="field", flow=6, remaining=0, source=0, condition=3
    )
    label = "buy parts and repair well"
    directions.observe(w, n, 0)
    assert label not in plans.relief_options(w, n)
    p.site = "Ford"
    directions.observe(w, n, 0)
    report = surveys.report(w, n, "water")
    assert report and report.work["well"].method == "repair"
    p.site = "Market"
    assert label in plans.relief_options(w, n)
    w.economy.projects[TOWN + " well"].condition = 38
    assert label in plans.relief_options(w, n)
    p.site = "Ford"
    directions.observe(w, n, 0)
    p.site = "Market"
    assert label not in plans.relief_options(w, n)
    w.check()


@pytest.mark.parametrize("blocked", [False, True])
def test_a_hungry_resident_can_choose_freight_or_seek_a_public_order(blocked: bool) -> None:
    w = opening(layout="districts")
    n = "Alys"
    p = w.people[n]
    w.at = 4 * H
    p.hunger = 4
    p.site = "Market"
    accounts.consume(w, SHOP, "food", accounts.available(w, SHOP, "food"))
    if blocked:
        w.ways[TOWN]["Harbor"].closed_until = DAY
    sight = directions.learn(w, n).board
    before = p.coins
    plans.review(w, n, decisions.disabled, submit=clock.begin)
    assert p.focus and sight
    choice = w.current_event(p.focus.source)
    assert choice and choice.comparison and sight.source in choice.causes
    order = choice.comparison.options["order six grain"]
    assert "out of food" in order.reason and not w.economy.freight and p.coins == before
    assert w.tasks[n].verb == "move"
    while n in w.tasks and w.tasks[n].walking:
        clock.advance(w, w.tasks[n].due)
    step = w.tasks[n]
    assert step.decision == choice.number and step.started > choice.at
    clock.advance(w, step.due)
    if blocked:
        assert order.excluded == "unreachable" and order.score is None
        assert choice.choice == "petition for grain" and step.verb == "petition" and p.site == "Hall"
        assert any(o.person == n and o.subject == "grain" for o in w.civic.hearings)
        assert not w.economy.freight and p.coins == before
    else:
        assert order.score and choice.choice == "order six grain"
        assert step.verb == "order" and p.site == "Harbor" and w.at - step.started == H
        [dispatch] = [ev for ev in w.events if ev.kind == "dispatch" and ev.actor == n]
        assert (
            dispatch.resolution
            and dispatch.resolution.elapsed == H
            and dispatch.resolution.decision == choice.number
        )
        assert p.coins == before - 2 and not accounts.available(w, n, "grain")
        assert any(lot.agent == lot.buyer == n and lot.units == 6 for lot in w.economy.freight)
    w.check()


@pytest.mark.parametrize("already_repaired", [False, True])
def test_a_person_plans_a_purchase_and_return_from_two_dated_observations(
    already_repaired: bool,
) -> None:
    w = opening(layout="districts")
    w.at = 4 * H
    n = "Bess"
    p = w.people[n]
    p.thirst = 1
    p.site = "Market"
    board = directions.learn(w, n).board
    job = w.economy.projects[TOWN + " well"] = Waterworks(
        town=TOWN, owner=n, site="field", flow=6, remaining=0, source=0, condition=3
    )
    p.site = "Ford"
    report = directions.observe(w, n, 0)
    p.site = "Inn"
    if already_repaired:
        job.condition = 38
    before = p.coins
    plans.review(w, n, decisions.disabled, submit=clock.begin)
    assert p.focus and board
    choice = w.current_event(p.focus.source)
    assert choice and choice.choice == "buy parts and repair well"
    assert {report, board.source} <= set(choice.causes)
    assert p.coins == before and not w.tasks[n].holds
    stops = []
    while n in w.journeys:
        task = w.tasks[n]
        if not task.walking:
            stops.append((p.site, task.verb, task.decision, task.due - w.at))
        clock.advance(w, task.due)
    assert p.coins == before - board.prices["parts"] and p.site == "Ford"
    assert stops[0] == ("Market", "buy", choice.number, H)
    if already_repaired:
        assert p.focus.status == "blocked" and len(stops) == 1
        assert job.condition == 38 and p.inventory["parts"] == 1
    else:
        assert p.focus.status == "acted" and stops[1:] == [("Ford", "repair", choice.number, 2 * H)]
        assert not p.inventory.get("parts") and job.condition > 3 and n in job.maintainers
        result = w.current_event(job.source)
        assert result and result.resolution and result.resolution.decision == choice.number
    w.check()


@pytest.mark.parametrize("closed", [False, True])
def test_a_nomination_has_the_same_location_costs_as_a_request_for_assistance(closed: bool) -> None:
    w = opening(layout="districts")
    n = "Ruan"
    p = w.people[n]
    w.at = 4 * H
    p.site = "Square"
    original = w.civic.custody["lease"]
    if closed:
        w.ways[TOWN]["Hall"].closed_until = DAY
    plans.review(w, n, decisions.disabled, submit=clock.begin)
    assert p.focus
    choice = w.current_event(p.focus.source)
    assert choice and choice.comparison
    label = "seek command under lease"
    method = choice.comparison.options[label]
    assert method.action == "nominate"
    if closed:
        assert method.excluded == "unreachable" and method.score is None
        assert not w.civic.hearings and n not in w.tasks
    else:
        assert choice.choice == label and "walk" in method.reason
        assert w.tasks[n].item == "Hall" and not w.civic.hearings
        clock.advance(w, w.tasks[n].due)
        assert w.tasks[n].verb == "nominate" and w.tasks[n].decision == choice.number
        due = w.tasks[n].due
        clock.advance(w, due - 1)
        assert not w.civic.hearings
        clock.advance(w, due)
        [hearing] = w.civic.hearings
        assert hearing.person == n and hearing.subject == "lease" and p.site == "Hall"
        event = w.current_event(hearing.source)
        assert event and event.resolution and event.resolution.elapsed == 300
    assert w.civic.custody["lease"] == original
    w.check()
