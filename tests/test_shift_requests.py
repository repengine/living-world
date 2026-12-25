"""A spending mandate, a proposal and an agreement have distinct effects."""

from pathlib import Path

import pytest
from operations import complete_activity

from living_world.application.journal import Ledger
from living_world.domain import accounts
from living_world.domain.state import DAY, Command, H, Invalid, Task, World
from living_world.settings.coast import opening
from living_world.simulation import activities, clock, livelihoods, mandates, play, shift_requests
from living_world.simulation.decisions import disabled

T = "Greyhaven"
SHOP = T + " market"


def stocked(use: int = 0, item: str = "fish", units: int = 70) -> World:
    w = opening(42, False)
    # Compare equal stocks at the counter. In one history residents also
    # drew supplies yesterday. The desk can see the resulting issue book.
    accounts.endow(w, SHOP, 0, {item: units + use})
    if use:
        accounts.transfer(w, SHOP, "Jon", item, use)
    w.at = DAY
    return w


@pytest.mark.parametrize("requested", [False, True])
def test_paid_work_respects_the_offer_and_replays(tmp_path: Path, requested: bool) -> None:
    w = opening(42, False) if requested else stocked()
    n = "Ruan"
    v = livelihoods.forecast(w, T)
    board = livelihoods.notice(w, T, len(w.people), v)
    options = livelihoods.alternatives(w, n, board, v)
    assert ("fish" in options) == requested
    assert ("propose paid fish" in options) != requested
    db = Ledger(tmp_path)
    db.start("base", w)
    _, start = db.enter("base", "work", actor=n)
    assert ("No regular shift" in livelihoods.postings(start, n)[0]) != requested
    assert ("propose paid fish" in play.suggestions(start)) != requested
    rev, after = db.run("work", Command(kind="action", text="work paid fish"))
    assert db.replay("work") == rev
    after.check()
    wage = after.economy.wages.get(n, 0)
    catch = after.economy.stock[SHOP]["fish"] - w.economy.stock[SHOP]["fish"]
    assert (wage, catch, after.at - w.at) == ((5, 13, 4 * H) if requested else (0, 0, 0))
    if not requested:
        assert not after.economy.hiring[SHOP].committed
        assert "propose paid fish" in after.stop_reason and not after.civic.shifts


@pytest.mark.parametrize("use", [0, 10])
def test_private_proposal_and_employer_choice_replay(tmp_path: Path, use: int) -> None:
    w = stocked(use)
    db = Ledger(tmp_path)
    db.start("base", w)
    db.enter("base", "worker", actor="Ruan")
    _, filed = db.run("worker", Command(kind="action", text="propose paid fish"))
    assert filed.at == w.at + 300 and not filed.economy.hiring[SHOP].committed
    a = filed.civic.shifts["Ruan"]
    assert a.received == a.event and not a.approved and a.expiry == filed.at + DAY
    assert not shift_requests.entries(filed, "Jon")
    decision = next(e for e in filed.events if e.kind == "shift decision")
    assert decision.actor == "Mira" and a.event in decision.causes and not decision.audience
    assert decision.comparison and set(decision.changes) == {"approve shift", "decline shift"}
    rev, answer = db.run("worker", Command(kind="wait", until=filed.at + 120))
    assert answer.at == filed.at + 120 and not answer.economy.wages
    assert answer.economy.stock[SHOP]["fish"] == 70
    budget = answer.economy.hiring[SHOP]
    if use:
        assert budget.committed == a.pay == 5
        assert answer.civic.shifts["Ruan"].approved and "Ruan" not in answer.tasks
        assert "approved" in str(play.notebook(answer)["Staffing"])
        rev, end = db.run("worker", Command(kind="action", text="work paid fish"))
        assert end.economy.wages["Ruan"] == end.economy.hiring[SHOP].committed == 5
        assert not end.civic.shifts and end.economy.stock[SHOP]["fish"] == 83
        assert end.at == answer.at + 4 * H
    else:
        assert not answer.civic.shifts and not budget.committed
        assert "declined" in answer.stop_reason
    assert db.replay("worker") == rev


@pytest.mark.parametrize("response", ["approve", "decline", "withdraw", "silence"])
def test_player_signer_cannot_be_bypassed(response: str) -> None:
    w = stocked(10)
    play.enter(w, "Mira", "")
    complete_activity(w, "Ruan", "propose paid", "fish")
    a = w.civic.shifts["Ruan"]
    assert not w.tasks and not a.approved
    assert {"approve shift Ruan", "decline shift Ruan"} <= set(play.suggestions(w))
    with pytest.raises(Invalid):
        clock.begin(w, Task(actor="Ada", verb="approve shift", target="Ruan"))
    with pytest.raises(Invalid):
        clock.begin(w, Task(actor="Ruan", verb="propose paid", item="fish"))
    if response == "silence":
        w.stopping = 0
        while w.at < a.expiry:
            w.stopping = 0
            clock.advance(w, a.expiry)
        assert any(e.kind == "shift lapsed" and e.actor == "Ruan" for e in w.events)
    elif response == "withdraw":
        complete_activity(w, "Ruan", "withdraw shift")
        with pytest.raises(Invalid):
            play.step(w, Command(kind="action", text="approve shift Ruan"), disabled)
    else:
        play.step(w, Command(kind="action", text=response + " shift Ruan"), disabled)
    assert not w.civic.shifts
    if response == "silence":
        assert not any(
            e.kind in {"shift approved", "shift declined"} and a.event in e.causes for e in w.events
        )
        w.check()
        return
    assert w.economy.hiring[SHOP].committed == (5 if response == "approve" else 0)
    assert ("Ruan" in w.tasks) == (response == "approve")
    w.check()


def test_autonomous_approach_response_and_paid_work() -> None:
    w = stocked(25)
    w.at = 2 * DAY
    p = w.people["Ruan"]
    accounts.endow(w, SHOP, 0, {"cloth": 50, "parts": 50})
    accounts.transfer(w, p.name, "outside", "coins", p.coins - 4)
    # No public service shifts or unfinished field work compete for his time.
    mandates.revoke(w, T, "Ada", True)
    for f in w.economy.fields.values():
        f.tended_day = w.day
    livelihoods.workday(w, T, [p.name], submit=clock.begin)
    assert w.tasks[p.name].verb == "propose paid"
    clock.advance(w, w.at + 420)
    b = w.tasks[p.name].batch
    assert b and b.approval and b.employer == "Mira"
    assert [e.choice for e in w.events if e.kind in {"work decision", "shift decision"}] == [
        "propose paid fish",
        "approve shift",
        "fish",
    ]
    clock.advance(w, w.tasks[p.name].due)
    assert w.economy.wages[p.name] == w.economy.hiring[SHOP].committed == b.wage
    w.check()


def test_late_read_and_interrupted_work_after_approval() -> None:
    w = stocked(20, "flour", 70)
    play.enter(w, "Luz", "")
    w.people["Mira"].site = "Yard"
    complete_activity(w, "Luz", "propose paid", "grind")
    a = w.civic.shifts["Luz"]
    assert not a.received and not shift_requests.entries(w, "Mira")
    w.people["Mira"].site = "Square"
    clock.advance(w, w.at + H)
    assert a.received > a.event and a.decision > a.received
    assert a.approved and not w.economy.wages
    w.stopping = 0
    before = w.economy.stock[SHOP]["grain"]
    clock.begin(w, Task(actor="Luz", verb="work", item="grind", work_for="paid"))
    t = w.tasks["Luz"]
    clock.advance(w, w.at + H)
    activities.stop(w, "Luz", suspend=True)
    w = World.model_validate_json(w.model_dump_json())
    accounts.endow(w, SHOP, 0, {"flour": 200})
    activities.resume(w, "Luz")
    clock.advance(w, w.tasks["Luz"].due)
    assert t.batch and before - w.economy.stock[SHOP]["grain"] == t.batch.inputs["grain"]
    assert w.economy.wages["Luz"] == w.economy.hiring[SHOP].committed == a.pay
    w.check()


@pytest.mark.parametrize("change", ["revoked", "budget", "signer", "departure"])
def test_reply_rechecks_authority_and_contact_at_completion(change: str) -> None:
    w = stocked(10)
    play.enter(w, "Mira", "")
    complete_activity(w, "Ruan", "propose paid", "fish")
    w.stopping = 0
    clock.begin(w, Task(actor="Mira", verb="approve shift", target="Ruan"))
    budget = w.economy.hiring[SHOP]
    if change == "revoked":
        budget.revoked = True
    elif change == "budget":
        budget.limit = 4
    elif change == "signer":
        w.economy.markets[T].delegate = "Bess"
    else:
        w.people["Ruan"].site = "Yard"
    clock.advance(w, w.tasks["Mira"].due)
    assert not budget.committed and not w.civic.shifts["Ruan"].approved
    assert w.events[-1].kind == "blocked" and not w.economy.wages


def test_one_signed_limit_cannot_cover_two_promises_or_be_charged_twice() -> None:
    w = stocked(20)
    play.enter(w, "Ruan", "")
    budget = w.economy.hiring[SHOP]
    budget.limit = 5
    complete_activity(w, "Ruan", "propose paid", "fish")
    clock.advance(w, w.tasks["Mira"].due)
    assert w.civic.shifts["Ruan"].approved and budget.committed == 5
    with pytest.raises(Invalid, match="payroll"):
        clock.begin(w, Task(actor="Kit", verb="propose paid", item="fish"))
    complete_activity(w, "Ruan", "withdraw shift")
    assert not budget.committed and not w.civic.shifts
    w.check()


def test_competing_worker_fills_demand_before_a_second_worker_can_start() -> None:
    w = opening(42, False)
    accounts.endow(w, SHOP, 0, {"fish": 36})
    assert not livelihoods.regular_offer(w, "Kit", "fish", livelihoods.forecast(w, T))
    clock.begin(w, Task(actor="Ruan", verb="work", item="fish", work_for="paid"))
    charged = w.economy.hiring[SHOP].committed
    clock.begin(w, Task(actor="Kit", verb="work", item="fish", work_for="paid"))
    assert w.events[-1].kind == "blocked" and "propose paid" in w.events[-1].text
    assert "Kit" not in w.tasks and w.economy.hiring[SHOP].committed == charged == 5
    w.check()


@pytest.mark.parametrize("release", [False, True])
def test_a_previous_promise_can_cover_the_forecast_before_any_catch(release: bool) -> None:
    w = stocked(8)
    play.enter(w, "Ruan", "")
    complete_activity(w, "Ruan", "propose paid", "fish")
    clock.advance(w, w.tasks["Mira"].due)
    first = w.civic.shifts["Ruan"]
    assert first.approved and w.economy.hiring[SHOP].committed == 5
    w.stopping = 0
    if release:
        complete_activity(w, "Ruan", "withdraw shift")
    else:
        clock.advance(w, w.at + 120)
    complete_activity(w, "Kit", "propose paid", "fish")
    choice = w.tasks["Mira"]
    assert choice.verb == ("approve shift" if release else "decline shift")
    clock.advance(w, choice.due)
    assert w.economy.stock[SHOP]["fish"] == 70 and not w.economy.wages
    assert bool("Kit" in w.tasks) == release
    w.check()


def test_an_unused_approval_releases_only_its_own_allowance_at_expiry() -> None:
    w = stocked(10)
    play.enter(w, "Ruan", "")
    complete_activity(w, "Ruan", "propose paid", "fish")
    clock.advance(w, w.tasks["Mira"].due)
    a = w.civic.shifts["Ruan"]
    assert a.approved
    budget = w.economy.hiring[SHOP]
    while w.at < a.expiry - 1:
        w.stopping = 0
        clock.advance(w, a.expiry - 1)
    before = budget.committed
    w.stopping = 0
    clock.advance(w, a.expiry)
    assert budget.committed == before - a.pay and not w.civic.shifts.get("Ruan")
    assert not w.economy.wages.get("Ruan") and any(
        e.kind == "shift lapsed" and a.approved in e.causes for e in w.events
    )
    w.check()


def test_approval_follows_the_worker_and_the_return_delivery(tmp_path: Path) -> None:
    w = opening(42, False, layout="districts")
    for n in ["Mira", "Ruan"]:
        w.people[n].site = "Market"
    accounts.endow(w, SHOP, 0, {"fish": 80})
    accounts.transfer(w, SHOP, "Jon", "fish", 10)
    w.at = DAY
    db = Ledger(tmp_path)
    db.start("base", w)
    db.enter("base", "worker", actor="Ruan")
    _, filed = db.run("worker", Command(kind="action", text="propose paid fish"))
    _, agreed = db.run("worker", Command(kind="wait", until=filed.at + 120))
    a = agreed.civic.shifts["Ruan"]
    assert a.approved and a.workplace == "Harbor"
    rev, end = db.run("worker", Command(kind="action", text="travel for work paid fish"))
    [delivery] = [e for e in end.events if e.kind == "load delivered" and e.actor == "Ruan"]
    [wage] = [e for e in end.events if e.kind == "wage" and e.actor == "Ruan"]
    assert a.approved in wage.causes and wage.settlements[0].performance in delivery.causes
    assert delivery.at == wage.at and delivery.number < wage.number
    assert end.people["Ruan"].site == delivery.site == "Market"
    assert end.at > agreed.at + a.hours * H and not end.civic.shifts
    assert end.economy.stock[SHOP]["fish"] == 70 + a.outputs["fish"]
    assert end.economy.wages["Ruan"] == end.economy.hiring[SHOP].committed == a.pay
    assert db.replay("worker") == rev
    end.check()


def test_closed_demand_before_travel_explains_how_to_propose() -> None:
    w = stocked()
    play.enter(w, "Ruan", "")
    start = w.at
    with pytest.raises(Invalid, match="propose paid fish"):
        play.step(w, Command(kind="action", text="travel for work paid fish"), disabled)
    assert w.at == start and not w.economy.hiring[SHOP].committed and not w.journeys


def test_an_absent_signer_does_not_see_a_private_withdrawal() -> None:
    w = stocked(10)
    play.enter(w, "Mira", "")
    complete_activity(w, "Ruan", "propose paid", "fish")
    assert w.civic.shifts["Ruan"].received
    w.people["Mira"].site = "Yard"
    complete_activity(w, "Ruan", "withdraw shift")
    [withdrawal] = [e for e in w.events if e.kind == "shift withdrawn"]
    assert not withdrawal.for_viewer("Mira")
    assert not w.civic.shifts and not w.economy.hiring[SHOP].committed
    w.check()
