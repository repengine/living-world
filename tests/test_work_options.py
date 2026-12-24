"""A review distinguishes proposals blocked before a decision from actual refusals."""

import pytest
from operations import complete_activity
from settlements import district

from living_world.domain import DAY, Invalid, accounts
from living_world.domain.state import H, Task, World
from living_world.settings.coast import opening
from living_world.simulation import clock, livelihoods, play, production
from living_world.simulation.decisions import disabled


def test_a_remote_source_only_blocks_a_proposal_after_personal_experience() -> None:
    n = "Ewan"
    w = district(depleted=True)
    town = w.towns[0]
    view = livelihoods.forecast(w, town)
    with pytest.raises(Invalid, match="market"):
        livelihoods.choose(w, n, [], disabled, view, submit=clock.begin)
    clock.advance(w, 390 * 60)
    first = w.current_event(w.people[n].routine.source)
    assert first and first.comparison and first.choice == "fish"
    considered = first.comparison.options["fish"]
    assert considered.score and "minutes of walking" in considered.reason
    assert not considered.excluded
    clock.advance(w, DAY + 376 * 60)
    p = w.people[n]
    report = p.directions[town].surveyed["fish"]
    next_time = w.current_event(p.routine.source)
    assert next_time and next_time.comparison and not next_time.audience
    blocked = next_time.comparison.options["fish"]
    assert blocked.score is None and "catch" in blocked.excluded
    assert report.source in blocked.basis and report.source not in considered.basis
    assert report.source in next_time.causes and "fish" not in next_time.changes
    assert next_time.comparison.scores == next_time.changes
    assert next_time.choice in next_time.changes and next_time.choice != "fish"
    assert not first.for_viewer(n)
    World.model_validate_json(w.model_dump_json()).check()


def test_missing_material_and_missing_appointment_are_different_reasons() -> None:
    w = opening()
    n = "Ruan"
    p = w.people[n]
    account = p.town + " market"
    held = w.economy.stock[account].get("wool", 0)
    if held:
        accounts.transfer(w, account, "outside", "wool", held)
    view = livelihoods.forecast(w, p.town)
    board = [
        livelihoods.Opening("weave", "cloth", 20),
        livelihoods.Opening("guard", "public safety", 50),
    ]
    livelihoods.choose(w, n, board, disabled, view, submit=clock.begin)
    review = w.current_event(p.routine.source)
    assert review and review.comparison
    for skill, reason in [("weave", "materials"), ("guard", "appointment")]:
        option = review.comparison.options[skill]
        assert option.score is None and reason in option.excluded
        assert skill not in review.changes and skill in p.routine.unavailable
        assert production.plan(w, n, skill, account) is None
    w.check()


def test_the_worker_and_visitor_read_the_same_public_demand_but_only_at_the_market() -> None:
    w = opening()
    n = "Ruan"
    play.enter(w, n, "")
    p = w.people[n]
    town = p.town
    shop = town + " market"
    accounts.endow(w, shop, 0, {"fish": 50})
    blocked = livelihoods.regular_offer(w, n, "fish", livelihoods.forecast(w, town))
    assert blocked and blocked in play.notebook(w)["Shifts requested"]
    assert "fish" not in livelihoods.alternatives(w, n, [], livelihoods.forecast(w, town))
    p.site = "Yard"
    assert not play.notebook(w)["Shifts requested"]
    with pytest.raises(Invalid, match="market"):
        livelihoods.regular_offer(w, n, "fish", livelihoods.forecast(w, town))
    p.site = w.services[town]["market"]
    accounts.transfer(w, shop, "outside", "fish", w.economy.stock[shop]["fish"])
    assert "fish" in livelihoods.alternatives(w, n, [], livelihoods.forecast(w, town))
    assert "seeking regular fish work" in str(play.notebook(w)["Shifts requested"])
    assert not p.practice and not w.economy.wages
    w.check()


@pytest.mark.parametrize(
    "worker,issuer,mandate,activity",
    [("Nell", "Ada", "staff", "trade"), ("Ruan", "Mira", "payroll", "fish")],
)
def test_the_worker_can_read_a_quote_without_seeing_the_authorization(
    worker: str,
    issuer: str,
    mandate: str,
    activity: str,
) -> None:
    w = opening(42, False, layout="districts")
    p = w.people[worker]
    town = p.town
    p.site = "Inn"
    complete_activity(w, issuer, "reserve", mandate, units=6)
    [signed] = [e for e in w.events if e.kind == "payroll terms"]
    assert signed.actor == issuer and not signed.for_viewer(worker)
    clock.begin(w, Task(actor=worker, verb="move", item=w.services[town]["market"]))
    clock.advance(w, 6 * H)
    decision = w.current_event(p.routine.source)
    assert decision and decision.comparison and decision.choice == activity
    [offer] = [e for e in w.events if e.actor == worker and e.kind == "shift quote"]
    assert offer.site == w.services[town]["market"] and offer.at == decision.at
    assert offer.number in decision.comparison.options[activity].basis
    assert signed.number in offer.causes and signed.number not in decision.causes
    assert offer.for_viewer(worker) and not offer.for_viewer(issuer)
    clock.advance(w, 14 * H)
    wage = next(e for e in w.events if e.actor == worker and e.kind == "wage")
    assert signed.number in wage.causes and wage.changes["coins"] == offer.changes[activity]
    w.check()
