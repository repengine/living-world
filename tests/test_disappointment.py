"""Two people can react differently without changing what the other person consented to."""

import pytest
from operations import complete_activity
from test_correspondence import apart
from test_reconciliation import grievance

from living_world.domain import DAY, Invalid
from living_world.domain.deliberation import PendingReview
from living_world.domain.state import H, World
from living_world.settings.coast import opening
from living_world.simulation import clock, decisions, reflection


@pytest.mark.parametrize("empathy", [12, 95])
def test_the_same_refusal_can_change_an_existing_aim_without_reopening_the_offer(empathy: int) -> None:
    w = apart()
    n, k = "Alys", "Ruan"
    p = w.people[n]
    p.traits.update(pride=99, empathy=empathy)
    w.people[k].site = p.site
    w.people[k].reputation[n] = -80
    clock.advance(w, 43 * DAY)
    d = p.development
    a = d.aims["companionship"]
    c = p.concerns[k]
    refused = w.current_event(c.event)
    assert refused and refused.kind == "declined" and refused.actor == k
    [overture] = a.attempt_sources
    assert a.subject == k and a.paused(w.day) and overture in refused.causes
    first = w.current_event(a.origin)
    assert first and first.choice == a.wish
    feeling = d.outlook["relationship with " + k]
    assert feeling.feeling == "embarrassed" and feeling.event == c.event and c.due > feeling.until
    assert p.bonds[k].resentment and not c.alleged_harm and not c.questions
    # Follow the first private reconsideration after the acute feeling has faded.
    clock.advance(w, c.due * DAY + 3 * H)
    thought = w.current_event(c.last_review)
    assert thought and thought.causes == [c.event] and thought.comparison
    assert not thought.for_viewer(k) and not thought.for_viewer("Hale")
    assert set(thought.comparison.options) == {"keep my distance", "let it rest", "wait and see"}
    assert d.reviewed == w.day and w.day < p.refusal_until[k] and not a.proof
    reassessed = w.current_event(d.source)
    assert reassessed and thought.number in reassessed.causes
    with pytest.raises(Invalid, match="own evidence"):
        PendingReview(aims=[thought.number]).check(w, k)
    if empathy == 12:
        assert c.response == "keep my distance" and p.bonds[k].resentment and not c.settled
        end = w.current_event(a.end)
        assert a.stage == "abandoned" and end and thought.number in end.causes
        assert a.review_event == thought.number and "distance" in a.transitions[-1].reason
    else:
        assert c.response == "let it rest" and c.settled and not p.bonds[k].resentment
        assert a.stage == "suspended" and p.refusal_until[k] == a.next_step
    assert not any(
        e.kind in {"request for explanation", "forgave", "invitation"}
        and e.actor == n
        and e.counterparty == k
        and e.number > c.event
        for e in w.events
    )
    assert d.priority == "mastery"
    w.check()


def test_the_end_of_a_partnership_can_matter_differently_to_each_person() -> None:
    w = opening(42, False)
    n, k = "Alys", "Ruan"
    p, q = w.people[n], w.people[k]
    p.traits.update(pride=98, empathy=2)
    q.traits.update(pride=81, empathy=95)
    # Isolate the consequences of the same event on both sides.
    complete_activity(w, n, "partner", target=k)
    complete_activity(w, k, "accept", target=n)
    complete_activity(w, k, "separate", target=n)
    former = p.concerns[k]
    other = q.concerns[n]
    assert former.kind == other.kind == "separation" and former.event == other.event
    assert p.development.outlook["relationship with " + k].event == former.event
    assert q.development.outlook["relationship with " + n].event == former.event
    w.at = max(former.due, other.due) * DAY
    reflection.review(w, decisions.disabled, submit=clock.begin)
    assert former.response == "keep my distance" and not former.settled and p.bonds[k].resentment
    assert other.response == "let it rest" and other.settled and not q.bonds[n].resentment
    assert not w.tasks and not p.partner and not q.partner
    assert min(p.court_after, q.court_after) > w.day
    w.check()


def test_a_refusal_cannot_displace_unresolved_harm() -> None:
    w = grievance()
    n, k = "Alys", "Ruan"
    prior = w.people[n].concerns[k].model_copy()
    complete_activity(w, n, "visit", target=k)
    complete_activity(w, k, "decline", target=n)
    assert w.people[n].concerns[k] == prior and prior.alleged_harm
    z = World.model_validate_json(w.model_dump_json())
    z.at = prior.due * DAY
    reflection.review(z, decisions.disabled, submit=clock.begin)
    r = z.current_event(z.people[n].concerns[k].last_review)
    assert r and r.comparison and "seek an explanation" in r.comparison.scores
    assert r.causes == [prior.event]
    z.check()
