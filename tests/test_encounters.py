"""A personal address is a lead, never a claim on another person's participation."""

import pytest

from living_world.domain.state import H, Task, World
from living_world.settings.coast import opening
from living_world.simulation import clock, decisions, plans, play


def meeting(n: str, k: str, *, moved: bool, debt: int = 0) -> tuple[World, int]:
    w = opening(layout="districts")
    w.at = 4 * H
    p = w.people[n]
    if debt:
        p.debts[k] = debt
    p.site = w.people[k].site = "Inn"
    clock.begin(w, Task(actor=n, verb="give", item="coins", units=1, target=k))
    clock.advance(w, w.tasks[n].due)
    last = p.directions[p.town].sources["person:" + k]
    gift = w.current_event(last)
    assert gift and set(gift.met) == {n, k}
    clock.begin(w, Task(actor=n, verb="move", item="Square"))
    if moved:
        clock.begin(w, Task(actor=k, verb="move", item="Yard"))
    clock.advance(w, w.tasks[n].due)
    return w, last


@pytest.mark.parametrize(
    ("n", "k", "label", "action", "seconds"),
    [
        ("Giles", "Hugh", "inspect the survey of pasture", "document", 900),
        ("Harri", "Odo", "repay a creditor", "repayment", 60),
    ],
)
def test_a_real_encounter_can_prompt_a_journey_but_cannot_guarantee_an_exchange(
    n: str, k: str, label: str, action: str, seconds: int
) -> None:
    offers = []
    for moved in (False, True):
        w, gift = meeting(n, k, moved=moved)
        p = w.people[n]
        before = p.coins
        plans.review(w, n, decisions.disabled, submit=clock.begin)
        assert p.focus
        choice = w.current_event(p.focus.source)
        assert choice and choice.comparison and choice.choice == label
        offer = choice.comparison.options[label]
        offers.append(offer)
        assert offer.contact == k and gift in choice.causes and gift in offer.basis
        assert "Inn" in offer.reason and not choice.for_viewer(k)
        walk = w.tasks[n]
        assert walk.item == "Inn" and walk.walking and walk.due - w.at == 720
        assert p.coins == before and not walk.holds and not walk.locks
        assert not w.economy.occupied
        w = World.model_validate_json(w.model_dump_json())
        p = w.people[n]
        clock.advance(w, walk.due)
        assert p.site == "Inn" and p.focus
        if moved:
            assert n not in w.tasks and p.focus.status == "blocked"
            assert p.focus.awaiting == {label: k} and p.coins == before and not p.readings
            assert "Yard" not in p.focus.obstacle
            assert "person:" + k not in p.directions[p.town].destinations
            [lost] = [e for e in w.events if e.kind == "journey impeded" and e.actor == n]
            assert lost.journey_result and lost.journey_result.elapsed == 720
            assert not any(e.kind == action for e in w.events)
            clock.begin(w, Task(actor=k, verb="move", item="Inn"))
            clock.advance(w, w.tasks[k].due)
            [seen] = [e for e in w.events if e.kind == "opportunity" and e.actor == n]
            again = w.current_event(p.focus.source)
            assert again and again.choice == label and seen.number in again.causes
            assert again.at == w.at and not p.focus.awaiting
        step = w.tasks[n]
        assert step.decision == p.focus.source and step.due - w.at == seconds
        if action == "document":
            assert step.locks == ["record:Hugh:pasture"] and k not in w.tasks
        else:
            assert (
                w.tasks[k].attending == "repay"
                and w.tasks[k].target == n
                and step.holds == {n: {"coins": before - 5}}
            )
        clock.advance(w, step.due - 1)
        assert not any(e.kind == action for e in w.events)
        clock.advance(w, step.due)
        [receipt] = [e for e in w.events if e.kind == action and e.actor == n]
        assert receipt.resolution and receipt.resolution.elapsed == seconds
        assert receipt.resolution.decision == p.focus.source
        if action == "document":
            assert p.readings["pasture"] == w.civic.records["pasture"] and not w.economy.occupied
        else:
            assert p.coins == 5 and p.debts[k] == 2 and receipt.resolution.participants == [n, k]
        w.check()
    assert offers[0] == offers[1]


def test_a_known_closure_can_rule_out_the_trip_until_the_person_comes_here() -> None:
    n, k = "Harri", "Odo"
    w, gift = meeting(n, k, moved=False)
    p = w.people[n]
    w.ways[p.town]["Inn"].closed_until = 8 * H
    plans.review(w, n, decisions.disabled, submit=clock.begin)
    assert p.focus and p.focus.awaiting == {"repay a creditor": k}
    choice = w.current_event(p.focus.source)
    assert choice and choice.comparison and choice.comparison.outcome == "no alternative"
    rejected = choice.comparison.options["repay a creditor"]
    assert gift in rejected.basis
    assert rejected.excluded == "unreachable" and rejected.score is None and n not in w.tasks
    clock.begin(w, Task(actor=k, verb="move", item="Square"))
    clock.advance(w, w.tasks[k].due)
    assert w.tasks[n].verb == "repay" and w.tasks[k].attending == "repay" and w.tasks[k].target == n
    assert not p.focus.awaiting
    w.check()


@pytest.mark.parametrize("transferred", ["held", "elsewhere", "here"])
def test_a_player_can_follow_the_same_old_lead_without_learning_of_a_transfer(
    transferred: str,
) -> None:
    n, k = "Giles", "Hugh"
    w, _ = meeting(n, k, moved=False)
    if transferred != "held":
        w.people["Odo"].site = "Fields" if transferred == "elsewhere" else "Square"
        w.civic.custody["pasture"] = "Odo"
    w.player = n
    job = play.parse(w, "travel for inspect pasture", "", decisions.disabled)
    clock.begin(w, job)
    if transferred == "here":
        assert w.tasks[n].verb == "inspect" and w.tasks[n].proof == "Odo"
        clock.advance(w, w.tasks[n].due)
        assert (
            w.people[n].site == "Square"
            and w.people[n].readings["pasture"] == w.civic.records["pasture"]
        )
        w.check()
        return
    assert w.tasks[n].item == "Inn" and not w.tasks[n].locks
    clock.advance(w, w.tasks[n].due)
    assert w.people[n].site == "Inn"
    if transferred == "elsewhere":
        assert n not in w.tasks and "pasture" not in w.people[n].readings
        assert all(
            "Odo" not in e.text for e in w.events if n in e.audience and e.kind == "journey impeded"
        )
    else:
        task = w.tasks[n]
        assert task.verb == "inspect" and task.due - w.at == 900
        clock.advance(w, task.due)
        assert w.people[n].readings["pasture"] == w.civic.records["pasture"]
    w.check()


@pytest.mark.parametrize("remaining", [780, 779])
def test_a_deadline_can_arrive_during_rest_and_still_leave_time_to_act(remaining: int) -> None:
    n, k = "Harri", "Odo"
    w, gift = meeting(n, k, moved=False, debt=7)
    clock.begin(w, Task(actor=n, verb="rest"))
    awake = w.tasks[n].due
    due = awake + remaining
    w.economy.loan_due[n] = {k: due}
    clock.advance(w, due - H)
    [alarm] = [e for e in w.events if e.actor == n and e.kind == "payment due"]
    assert alarm.at == due - H and not alarm.for_viewer(k)
    assert w.reconsider[n].activities == [alarm.number] and n not in w.journeys
    w = World.model_validate_json(w.model_dump_json())
    p = w.people[n]
    before = p.coins
    clock.advance(w, awake)
    assert n not in w.reconsider and p.focus
    thought = w.current_event(p.focus.source)
    assert thought and thought.comparison and alarm.number in thought.causes and gift in thought.causes
    assert thought.at == awake and p.coins == before
    option = thought.comparison.options["repay a creditor"]
    if remaining == 780:
        assert thought.choice == "repay a creditor" and w.tasks[n].item == "Inn"
        assert w.journeys[n].due == due and k not in w.tasks
        clock.advance(w, due - 1)
        assert p.debts[k] == 7 and w.tasks[n].verb == "repay" and w.tasks[k].target == n
        clock.advance(w, due)
        assert not p.debts and not w.economy.defaulted.get(n)
        assert p.coins == before - 7
    else:
        assert option.excluded == "unreachable" and "too little time" in option.reason
        assert n not in w.tasks and thought.comparison.outcome == "no alternative"
        clock.advance(w, due)
        missed = w.current_event(w.economy.defaulted[n][k])
        assert missed and missed.at == due and not missed.for_viewer(k)
        assert p.debts[k] == 7 and p.coins == before
        late = w.current_event(p.focus.source)
        assert (
            late
            and late.at == due
            and missed.number in late.causes
            and late.choice == "repay a creditor"
        )
        clock.advance(w, due + 780)
        assert not p.debts and p.coins == before - 7
    [result] = [e for e in w.events if e.kind == "repayment"]
    assert result.resolution and result.resolution.elapsed == 60
    assert result.resolution.participants == [n, k] and result.resolution.decision == p.focus.source
    assert result.at == (due if remaining == 780 else due + 780)
    w.check()


def test_a_distant_bill_and_one_here_compete_for_the_same_purse() -> None:
    n, k = "Harri", "Odo"
    w, receipt = meeting(n, k, moved=False, debt=7)
    p = w.people[n]
    p.debts["Hugh"] = 4
    w.people["Hugh"].site = p.site
    before = p.coins
    deadline = w.at + H + 60
    w.economy.loan_due[n] = {k: deadline}
    w.ways[p.town]["Inn"].minutes = 61
    clock.advance(w, deadline - H)
    assert p.focus
    comparison = w.current_event(p.focus.source)
    assert comparison and comparison.comparison and comparison.choice == "repay Hugh"
    options = comparison.comparison.options
    assert options["repay Odo"].excluded == "unreachable" and receipt in options["repay Odo"].basis
    assert options["repay Hugh"].score and options["repay Hugh"].contact == "Hugh"
    assert w.tasks[n].target == "Hugh" and w.tasks[n].holds == {n: {"coins": 4}}
    clock.advance(w, w.tasks[n].due)
    assert p.coins == before - 4 and p.debts == {k: 7}
    assert not w.economy.defaulted.get(n)
    w.check()
