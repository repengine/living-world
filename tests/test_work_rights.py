"""Who controls this job? A posted vacancy does not license an entire trade."""

import pytest
from operations import complete_activity
from test_opportunities import trade_post

from living_world.domain import DAY, accounts
from living_world.domain.state import H, Post, Task, World
from living_world.settings.coast import opening
from living_world.simulation import clock, mandates, production


@pytest.mark.parametrize("n,skill,item", [("Ewan", "fish", "fish"), ("Ruan", "gather", "food")])
def test_the_market_can_exclude_a_worker_from_its_payroll_but_not_from_personal_production(
    n: str, skill: str, item: str
) -> None:
    w = opening()
    role = trade_post(w, skill)
    p = w.people[n]
    assert not mandates.authorized(w, n, skill)
    assert production.plan(w, n, skill, role.town + " market") is None
    before = p.inventory.get(item, 0)
    coins = p.coins
    task = Task(actor=n, verb="work", item=skill, work_for="private")
    clock.begin(w, task)
    assert task.batch and not task.batch.appointment and not task.batch.payer
    clock.advance(w, task.due - 1)
    assert p.inventory.get(item, 0) == before
    role.capacity = 0
    clock.advance(w, task.due)
    assert p.inventory.get(item, 0) == before + task.batch.outputs[item]
    assert p.coins == coins and not w.economy.wages.get(n)
    assert p.practice[skill].hours == task.batch.hours
    w.check()


@pytest.mark.parametrize("scope", ["office", "payroll"])
@pytest.mark.parametrize("b", ["Odo", "Ari"])
def test_a_separate_employer_cannot_hire_around_a_restricted_duty(scope: str, b: str) -> None:
    w = opening()
    a = "Hugh"
    role = Post(
        town=w.people[a].town,
        name="colliery",
        skill="mine",
        wage=4,
        capacity=1,
        minimum=5,
        public=False,
    )
    if scope == "office":
        role.scope = "office"
    w.civic.posts.append(role)
    accounts.endow(w, a, 20, {})
    complete_activity(w, a, "hire", "mine", b, 6)
    contract = w.economy.contracts[0]
    clock.advance(w, DAY + 6 * H)
    assert b not in role.members
    if scope == "office" or b == "Odo":
        failed = next(
            e for e in w.events if e.kind == "lapsed contract" and contract.source in e.causes
        )
        assert (
            "requires an appointment" if scope == "office" else "too little working time"
        ) in failed.text
        if b == "Odo":
            assert w.people[b].labor == 4
        assert not w.people[a].inventory.get("ore")
        assert (mandates.authorization(w, b, "mine", b) is None) == (scope == "office")
    else:
        job = w.tasks[b]
        assert job.verb == "employment" and job.batch and job.batch.payer == a
        assert not job.batch.appointment and job.batch.wage == 6 and job.agreement == contract.source
        earned = w.economy.wages.get(b, 0)
        clock.advance(w, job.due)
        assert w.people[a].inventory["ore"] == job.batch.outputs["ore"] > 0
        assert w.economy.wages[b] - earned == 6
    w.check()


@pytest.mark.parametrize("change", ["replacement", "other member", "removed", "offer"])
def test_a_shift_belongs_to_one_appointment_while_it_lasts(change: str) -> None:
    w = opening(both=False)
    n = "Ewan"
    role = trade_post(w, "fish")
    role.members[n] = 0
    role.capacity = 2
    task = Task(actor=n, verb="work", item="fish", work_for="paid")
    clock.begin(w, task)
    assert task.batch and task.batch.appointment and task.batch.wage >= role.wage
    old = task.batch.wage
    clock.advance(w, task.due - 1)
    w = World.model_validate_json(w.model_dump_json())
    role = w.civic.posts[-1]
    if change == "replacement":
        role.members[n] = w.emit("Mira", "appointment", "Reappointed.", audience=["Mira", n])
    elif change == "other member":
        role.members["Ruan"] = w.emit("Mira", "appointment", "Hired another person.")
    elif change == "removed":
        role.members.pop(n)
    else:
        role.wage += 1
    clock.advance(w, task.due)
    done = change in {"offer", "other member"}
    result = next(e.resolution for e in w.events if e.resolution and e.resolution.attempt == task.cause)
    assert result.completed == done and result.elapsed == task.due
    assert ("fish" in w.people[n].practice) == done
    assert w.economy.wages.get(n, 0) == (old if done else 0)
    assert not w.economy.occupied
    w.check()
