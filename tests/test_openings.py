"""A person can react to changes between reviews, where and when they learn of them."""

import pytest
from test_opportunities import trade_post

from living_world.domain.state import Command, Task, World
from living_world.settings.coast import opening
from living_world.simulation import clock, decisions, discovery, plans, play, staffing


def initial(n: str, skill: str, site: str = "Square") -> World:
    w = opening(both=False)
    role = trade_post(w, skill)
    role.members["Ewan"] = 0
    p = w.people[n]
    p.skills[skill] = 2
    p.site = site
    plans.review(w, n, decisions.disabled, submit=clock.begin)
    assert p.focus and p.focus.next_review > w.day and p.focus.chosen == "keep my present routine"
    assert not w.tasks and role not in staffing.board(w, n)
    play.enter(w, "Ewan", "")
    return w


def resign(w: World) -> None:
    play.step(w, Command(kind="action", text="quit assistant"), decisions.disabled)
    assert w.at == 0 and not w.civic.posts[-1].members


@pytest.mark.parametrize(("n", "skill"), [("Nell", "weave"), ("Alys", "bake")])
def test_an_immediate_resignation_can_prompt_an_application_before_tomorrow(n: str, skill: str) -> None:
    w = initial(n, skill)
    ordinary = w.model_copy(deep=True)
    clock.advance(ordinary, 420)
    assert n not in ordinary.civic.applications and list(ordinary.civic.posts[-1].members) == ["Ewan"]
    resign(w)
    p = w.people[n]
    key = staffing.vacancy(w, w.civic.posts[-1]).key()
    record = p.development.discoveries[key]
    assert w.reconsider[n] == record.source and record.interested and record.at == w.at
    assert n not in w.tasks and n not in w.civic.applications
    assert "Ewan" not in w.reconsider
    resumed = World.model_validate_json(w.model_dump_json())
    clock.advance(w, 420)
    clock.advance(resumed, 1)
    press = resumed.tasks[n]
    assert press.verb == "apply" and press.started == 0 and press.due == 300
    clock.advance(resumed, 420)
    assert resumed.model_dump() == w.model_dump()
    decision = w.current_event(press.decision)
    assert decision and decision.choice == "apply for assistant" and record.source in decision.causes
    assert not decision.for_viewer(w.player)
    awarded = w.civic.posts[-1].members[n]
    appointment = w.current_event(awarded)
    assert appointment and appointment.actor not in {n, w.player}
    assert record.withdrawn > awarded and p.preference_source == awarded and p.preferred_trade == skill
    assert p.work == ordinary.people[n].work
    w.check()


@pytest.mark.parametrize("occupied", ["elsewhere", "asleep", "working"])
def test_an_opening_waits_for_perception_and_action_waits_for_an_actual_break(occupied: str) -> None:
    n = "Nell"
    w = initial(n, "weave", "Inn" if occupied == "elsewhere" else "Square")
    if occupied != "elsewhere":
        task = (
            Task(actor=n, verb="rest")
            if occupied == "asleep"
            else Task(actor=n, verb="work", item="gather")
        )
        clock.begin(w, task)
    resign(w)
    if occupied == "elsewhere":
        clock.begin(w, Task(actor=n, verb="move", item="Square"))
    end = w.tasks[n].due
    clock.advance(w, end - 1)
    key = staffing.vacancy(w, w.civic.posts[-1]).key()
    known = w.people[n].development.discoveries
    assert (key in known) == (n in w.reconsider) == (occupied == "working")
    assert n not in w.civic.applications and not any(
        e.actor == n and e.kind == "decision" for e in w.events
    )
    clock.advance(w, end)
    assert known[key].at == (0 if occupied == "working" else end)
    task = w.tasks[n]
    assert task.verb == "apply" and task.started == end
    choice = w.current_event(task.decision)
    assert choice and known[key].source in choice.causes and choice.at == end
    w.check()


@pytest.mark.parametrize("noticed", [False, True])
def test_expiry_of_an_uninteresting_notice_alone_cannot_trigger_unrelated_business(
    noticed: bool,
) -> None:
    w = opening(both=False)
    post = trade_post(w)
    n = "Nell"
    p = w.people[n]
    p.development.faculties.perception = 99 if noticed else 1
    p.traits.update(risk=1, loyalty=99)
    p.skills[post.skill] = 2
    plans.review(w, n, decisions.disabled, submit=clock.begin)
    focus = p.focus
    assert focus and focus.chosen == "keep my present routine"
    source, due = focus.source, focus.next_review
    prior = w.current_event(source)
    assert prior and prior.comparison
    offer = prior.comparison.options["apply for assistant"]
    assert (offer.excluded == "overlooked") != noticed
    post.capacity = 0
    discovery.inspect(w, n, alert=True)
    assert (n in w.reconsider) == noticed
    lost = next(d.withdrawn for d in p.development.discoveries.values() if d.offer.subject == post.name)
    assert lost
    plans.review(w, n, decisions.disabled, submit=clock.begin)
    if noticed:
        review = w.current_event(focus.source)
        assert review and lost in review.causes and review.number != source
    else:
        assert (source, due) == (focus.source, focus.next_review)
    w.check()
