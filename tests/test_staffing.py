"""An appointment follows a voiced application and a decision by a different person."""

import pytest

from living_world.domain import accounts
from living_world.domain.state import Command, H, Invalid, Post, Task, World
from living_world.settings.coast import opening
from living_world.simulation import activities, clock, mandates, plans, play, production, staffing
from living_world.simulation.decisions import disabled


def interested() -> World:
    w = opening()
    p = w.people["Ari"]
    p.goal = "guard duty"
    p.traits["risk"] = 92
    return w


def test_a_career_requires_opportunity_personal_choice_and_someone_willing_to_hire() -> None:
    w = interested()
    novice = w.model_copy(deep=True)
    w.people["Ari"].skills["guard"] = 3
    full = w.model_copy(deep=True)
    post = staffing.name(full, "Alderwick", "watch")
    post.capacity = len(post.members)
    refusal = w.model_copy(deep=True)
    refusal.people["Hugh"].reputation["Ari"] = -75
    unfunded = w.model_copy(deep=True)
    accounts.transfer(unfunded, "Alderwick", "outside", "coins", unfunded.treasury["Alderwick"])
    for z in (w, novice, refusal, full, unfunded):
        p = z.people["Ari"]
        plans.review(z, p.name, disabled, submit=clock.begin)
        if z is full or z is unfunded:
            assert "apply for watch" not in plans.alternatives(z, p.name)
            assert not z.civic.applications and not mandates.member(z, p.name, "guard")
            continue
        assert p.focus and p.focus.chosen == "apply for watch"
        assert p.work == "farmer" and z.tasks[p.name].verb == "apply"
        clock.advance(z, 300)
        assert not mandates.member(z, p.name, "guard") and p.name in z.civic.applications
        reply = z.tasks["Hugh"]
        assert reply.target == p.name and reply.due == 420
        assert reply.verb == ("reject" if z is refusal else "appoint")
        assert next(e for e in z.events if e.number == reply.decision).actor == "Hugh"
        clock.advance(z, 420)
        assert mandates.member(z, p.name, "guard") == (z is not refusal)
        assert p.work == "farmer" and p.name not in z.economy.days_worked
        if z is refusal:
            assert p.focus.obstacle and p.focus.next_review == z.day + 1 and not p.preferred_trade
        z.check()
    assert not production.plan(refusal, "Ari", "guard", "Alderwick market")
    assert w.people["Ari"].preferred_trade == "guard"
    clock.advance(novice, 6 * H)
    assert novice.tasks["Ari"].item == "till" and "guard" in novice.people["Ari"].routine.considered
    assert novice.people["Ari"].work == "farmer"
    start = w.people["Ari"].coins
    clock.advance(w, 6 * H)
    shift = w.tasks["Ari"]
    assert shift.batch and shift.batch.skill == "guard" and shift.batch.payer == "Alderwick"
    assert w.people["Ari"].coins == start and w.people["Ari"].work == "farmer"
    clock.advance(w, shift.due)
    assert w.people["Ari"].coins == start + shift.batch.wage
    assert w.people["Ari"].work == "guard"
    assert next(e for e in w.events if e.kind == "livelihood" and e.actor == "Ari").at == shift.due
    w.check()


def test_private_application_neither_grants_tool_access_nor_binds_a_player_to_hire() -> None:
    w = opening()
    p = w.people["Vera"]
    town = p.town
    w.civic.posts.append(
        Post(town=town, name="loom", skill="weave", wage=6, capacity=1, minimum=1, public=False)
    )
    p.work = "weaver"
    p.skills["weave"] = 0
    with pytest.raises(Invalid, match="requirements"):
        clock.begin(w, Task(actor=p.name, verb="apply", item="loom"))
    p.skills["weave"] = 2
    assert not production.plan(w, p.name, "weave", town + " market")
    play.enter(w, "Mira", "")
    clock.begin(w, Task(actor=p.name, verb="apply", item="loom"))
    clock.advance(w, 300)
    assert "appoint Vera" in play.suggestions(w) and "Mira" not in w.tasks
    assert "Vera" in str(play.notebook(w)["Staffing"])
    denied = w.model_copy(deep=True)
    play.step(denied, Command(kind="action", text="reject Vera"), disabled)
    assert p.name not in denied.civic.applications and not mandates.member(denied, p.name, "weave")
    play.step(w, Command(kind="action", text="appoint Vera"), disabled)
    assert mandates.member(w, p.name, "weave") and p.preferred_trade == "weave"
    accounts.endow(w, town + " market", 0, {"wool": 4})
    clock.begin(w, Task(actor=p.name, verb="work", item="weave"))
    shift = w.tasks[p.name]
    assert shift.batch and shift.batch.wage == 6 and shift.batch.employer == "Mira"
    clock.advance(w, shift.due)
    assert w.economy.wages[p.name] == 6
    clock.begin(w, Task(actor=p.name, verb="quit", item="loom"))
    assert not mandates.authorized(w, p.name, "weave")
    w.check()


def test_withdrawal_office_and_funding_change_during_review() -> None:
    w = interested()
    play.enter(w, "Ari", "")
    play.step(w, Command(kind="action", text="apply watch"), disabled)
    assert w.at == 300 and "withdrawal" in play.suggestions(w)
    for variant in ("withdraw", "funding", "authority", "delay", "unchanged"):
        z = World.model_validate_json(w.model_dump_json())
        if variant == "withdraw":
            play.step(z, Command(kind="action", text="withdrawal"), disabled)
        elif variant == "funding":
            accounts.transfer(z, "Alderwick", "outside", "coins", z.treasury["Alderwick"])
        elif variant == "authority":
            z.civic.leaders["Alderwick"] = "Gret"
        elif variant == "delay":
            activities.stop(z, "Hugh", suspend=True)
            z.civic.applications["Ari"].expiry = z.at + 60
        clock.advance(z, 420)
        if variant == "delay":
            assert "Ari" not in z.civic.applications
            with pytest.raises(Invalid, match="current application"):
                activities.resume(z, "Hugh")
        assert mandates.member(z, "Ari", "guard") == (variant == "unchanged")
        z.check()


def test_no_quiet_assignment_on_unknown_action_or_personal_preference() -> None:
    w = opening()
    p = w.people["Ari"]
    assert plans.implement(w, p.name, "declare myself steward", submit=clock.begin)
    assert p.work == "farmer" and not w.people["Ari"].preferred_trade
    p.skills.update(forge=4, guard=5)
    assert not plans.implement(w, p.name, "use my strongest trade", submit=clock.begin)
    assert (
        p.work == "farmer" and p.preferred_trade == "forge" and not mandates.member(w, p.name, "guard")
    )
    w.check()
