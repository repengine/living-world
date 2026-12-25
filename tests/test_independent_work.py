"""Longer plans and tomorrow's shift must start from the same person's evidence."""

from pathlib import Path

import pytest

from living_world.application.journal import Ledger
from living_world.domain import DAY
from living_world.domain.state import Command, H, World
from living_world.settings.coast import opening
from living_world.simulation import ambitions, clock, directions, production, surveys
from living_world.simulation.decisions import disabled


def at_inn(n: str, raw: str, *, empty: bool, seen: bool = False) -> World:
    w = opening(42, False, layout="districts", day=7)
    p = w.people[n]
    p.traits.update(independence=94, ambition=70)
    pool = w.economy.land[p.town].resources[raw]
    if empty:
        production.withdraw(pool, pool.stock)
    if seen:
        p.site = pool.location
        directions.observe(w, n, 0)
    p.site = "Inn"
    ambitions.assess(w, n, disabled)
    w.check()
    return w


@pytest.mark.parametrize(
    "n,raw,skill,site", [("Ruan", "fish", "fish", "Harbor"), ("Sol", "herd", "graze", "Fields")]
)
def test_an_unseen_shortage_cannot_decide_the_workers_aim(
    n: str, raw: str, skill: str, site: str, tmp_path: Path
) -> None:
    stocked = at_inn(n, raw, empty=False)
    empty = at_inn(n, raw, empty=True)
    plan = stocked.people[n].development
    aim = plan.active("independence")
    assert aim and aim.subject == skill
    assert plan.review == empty.people[n].development.review
    db = Ledger(tmp_path)
    for line, start in [("available", stocked), ("empty", empty)]:
        db.start(line, start)
        _, away = db.run(line, Command(kind="advance", until=start.at + 390 * 60))
        person = away.people[n]
        choice = away.current_event(person.routine.source)
        option = "own " + skill
        assert choice and choice.choice == option and choice.comparison
        assert n in away.journeys and person.site != site
        assert not surveys.report(away, n, raw)
        assert not person.development.aims["independence"].receipts
        _, later = db.run(line, Command(kind="advance", until=start.at + 14 * H))
        report = surveys.report(later, n, raw)
        assert report and report.site == site and report.source > choice.number
        proof = later.people[n].development.aims["independence"].receipts
        rev, next_day = db.run(line, Command(kind="advance", until=start.at + DAY + 7 * H))
        outcome = next_day.current_event(next_day.people[n].routine.source)
        assert outcome and outcome.comparison and outcome.at >= start.at + DAY
        rated = outcome.comparison.options[option]
        # A worker still at the source can inspect again on departure.
        # The next arrival may already have superseded that report by the cutoff.
        reports = [
            e
            for e in next_day.events
            if e.actor == n and e.kind == "source observed" and raw in e.changes
        ]
        source = report.source
        for sight in reports:
            if sight.number < outcome.number:
                assert sight.site == site and sight.number > source
                assert source not in rated.basis
                source = sight.number
            else:
                assert sight.number not in rated.basis and sight.number not in outcome.causes
        assert source in rated.basis and source in outcome.causes
        if line == "available":
            assert report.available and not rated.excluded and outcome.choice == option
            [source] = proof
            work = later.current_event(source)
            assert work and work.site == site and work.skill == skill and work.beneficiary == n
        else:
            assert not report.available and not proof
            assert any(e.actor == n and e.kind == "journey impeded" for e in later.events)
            assert rated.excluded and rated.score is None and outcome.choice != option
        assert Ledger(tmp_path).replay(line) == rev

    # An actual earlier inspection can affect the initial ambition too.
    for depleted in (False, True):
        prior = at_inn(n, raw, empty=depleted, seen=True)
        report = surveys.report(prior, n, raw)
        d = prior.people[n].development
        assert report and d.review
        proposal = d.review.options[aim.wish]
        assert report.source in proposal.basis
        assert bool(proposal.excluded) == depleted
        assert bool(d.active("independence")) != depleted


@pytest.mark.parametrize("before", [True, False])
def test_a_replenished_source_only_informs_the_next_choice_if_seen_before_leaving(before: bool) -> None:
    n = "Sol"
    w = at_inn(n, "herd", empty=True)
    morning = w.at + DAY
    departure = morning + H
    clock.advance(w, departure + (-60 if before else 60))
    p = w.people[n]
    herd = w.economy.land[p.town].resources["herd"]
    assert p.site == herd.location and not herd.stock
    assert (n in w.tasks) == (not before)
    herd.recovered += herd.limit
    herd.stock = herd.limit
    clock.advance(w, morning + 7 * H)
    report = surveys.report(w, n, "herd")
    assert report and report.available == (herd.limit if before else 0)
    observation = w.current_event(report.source)
    assert observation and observation.at == departure
    choice = w.current_event(p.routine.source)
    assert choice and choice.comparison
    option = choice.comparison.options["own graze"]
    assert report.source in option.basis and report.source in choice.causes
    assert (choice.choice == "own graze") == before and bool(option.excluded) != before
    clock.advance(w, morning + 14 * H)
    [work] = [e for e in w.events if e.actor == n and e.kind == "work" and e.at > morning]
    proof = p.development.aims["independence"].receipts
    if before:
        assert work.beneficiary == n and proof == [work.number] and work.changes["food"] > 0
    else:
        assert work.skill != "graze" and not proof
    w.check()
