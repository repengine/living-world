"""The history of a purpose can outlast a refusal or a failed journey."""

import pytest
from test_correspondence import apart

from living_world.domain import DAY, Invalid
from living_world.domain.state import H, World
from living_world.simulation import ambitions, clock, decisions


@pytest.mark.parametrize("welcoming", [False, True])
def test_an_invitation_can_lead_to_a_meeting_or_a_pause_in_pursuit(welcoming: bool) -> None:
    w = apart()
    n, k = "Alys", "Ruan"
    w.people[k].site = w.people[n].site
    w.people[k].reputation[n] = 80 if welcoming else -80
    clock.advance(w, 41 * DAY + 15 * H)
    d = w.people[n].development
    a = d.aims["companionship"]
    study = d.aims["mastery"]
    assert study.stage == "deferred" and a.stage == "active" and a.subject == k
    [invitation] = a.attempt_sources
    assert a.origin == study.origin < invitation and not a.progress
    clock.advance(w, 43 * DAY)
    [formed, change] = a.transitions
    assert formed.event == a.origin and formed.reason == a.motive
    result = w.current_event(change.event)
    assert result and change.day == 42 and change.reason
    assert not result.for_viewer("Hal")
    assert d.priority == "mastery" and study.transitions[-1].stage == "active"
    assert study.transitions[-1].event > result.number
    if welcoming:
        assert change.stage == "fulfilled" and change.event == a.end
        performance = w.current_event(a.proof)
        assert performance and performance.kind == "visit" and {n, k} == set(performance.met)
        assert a.proof in result.causes and performance.at == 42 * DAY + H // 2
    else:
        assert change.stage == "suspended" and not a.progress and not a.end
        assert result.kind == "declined" and result.actor == k and invitation in result.causes
        assert a.next_step == w.people[n].refusal_until[k] and a.next_step > w.day
        assert d.review and a.wish not in d.review.scores
        option = d.review.options[a.wish]
        assert option.excluded == a.obstacle and result.number in option.basis
        assert not any(e.kind == "visit" and e.actor == n for e in w.events)
    w.check()
    change.event = invitation
    with pytest.raises(Invalid):
        w.check()


@pytest.mark.parametrize("reopens", [41, 42])
def test_an_interrupted_purpose_needs_a_new_review_before_retrying(reopens: int) -> None:
    w = apart()
    n, k = "Alys", "Ruan"
    p = w.people[n]
    p.addresses[k] = w.people[k].town = "Alderwick"
    w.services[p.town]["post"] = "Harbor"
    w.at += 14 * H - 1
    clock.block(w, "road", reopens - w.day)
    ambitions.assess(w, n, decisions.disabled)
    a = p.development.aims["companionship"]
    clock.advance(w, 40 * DAY + 15 * H)
    assert p.site == "Harbor" and not a.attempts and a.paused(w.day)
    assert a.next_step == 41
    [formed, stopped] = a.transitions
    blocked = w.current_event(stopped.event)
    assert blocked and blocked.kind == "journey impeded" and a.obstacle in blocked.text
    assert p.development.trigger == stopped.event
    resumed = World.model_validate_json(w.model_dump_json())
    clock.advance(w, 42 * DAY + 16 * H)
    if reopens == 42:
        assert a.stage == "suspended" and a.next_step == 43
        assert w.blocked.get("road", 0) <= w.day and not a.attempts
    clock.advance(w, 43 * DAY + 16 * H)
    clock.advance(resumed, w.at)
    assert w.model_dump() == resumed.model_dump()
    assert [r.stage for r in a.transitions] == ["active", "suspended"] * (reopens - 40) + ["active"]
    assert a.origin == formed.event
    review = w.current_event(a.transitions[-1].event)
    sent = w.current_event(a.attempt_sources[0])
    assert review and review.choice == a.wish and a.transitions[-2].event in review.causes
    assert sent and sent.kind == "letter sent" and sent.counterparty == k
    assert review.at // DAY == sent.at // DAY == (41 if reopens == 41 else 43)
    assert not a.proof
    w.check()
