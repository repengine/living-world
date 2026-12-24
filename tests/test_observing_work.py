"""A demonstration is evidence of a way to learn. It grants nothing to the witness."""

import pytest
from test_opportunities import trade_post

from living_world.domain import Invalid
from living_world.domain.perception import Boundary
from living_world.domain.state import Task, World
from living_world.settings.coast import opening
from living_world.simulation import clock, discovery, play, staffing


@pytest.mark.parametrize("actor,skill", [("Ewan", "fish"), ("Jon", "till")])
@pytest.mark.parametrize(
    "condition", ["together", "across", "wall", "distant", "asleep", "missed", "withdrawn"]
)
def test_an_unmet_requirement_can_draw_attention_to_other_peoples_actual_work(
    actor: str, skill: str, condition: str
) -> None:
    w = opening(both=False)
    post = trade_post(w, skill)
    post.capacity = 2
    post.members[actor] = 0
    n = "Nell"
    p = w.people[n]
    if condition != "missed":
        discovery.inspect(w, n)
        lead = p.development.discoveries[staffing.vacancy(w, post).key()]
        assert lead.interested and p.skills.get(skill, 0) < post.minimum
    if condition in {"across", "wall", "distant"}:
        p.site = "Harbor"
        w.ways[p.town]["Square"].lines[p.site] = Boundary(
            metres=w.reach.recognition + int(condition == "distant"), sight=condition != "wall"
        )
    elif condition == "withdrawn":
        post.capacity = 1
        discovery.inspect(w, n)
    elif condition == "asleep":
        clock.begin(w, Task(actor=n, verb="rest", units=8))
    shift = Task(actor=actor, verb="work", item=skill, work_for="paid")
    clock.begin(w, shift)
    clock.advance(w, shift.due - 1)
    assert not p.examples and not p.practice
    clock.advance(w, shift.due)
    source = w.current_event(w.people[actor].routine.outcome)
    completed = next(
        e.resolution for e in w.events if e.resolution and e.resolution.attempt == shift.cause
    )
    assert completed.completed and source and source.number in completed.results
    assert completed.elapsed == shift.due and source.changes["hours"] < 0
    visible = source.for_viewer(n)
    assert not p.practice and actor not in p.contacts and not p.skills.get(skill)
    if condition in {"together", "across"}:
        learned = p.examples[actor][skill]
        assert visible and learned.event == source.number and not learned.shared
        assert visible.skill == skill and visible.actor == actor and visible.channel == "sight"
        assert not visible.changes and not visible.resolution and not visible.beneficiary
        assert not visible.met and not visible.causes
        assert source.for_viewer("Bess") is None
    else:
        assert not visible and actor not in p.examples
    World.model_validate_json(w.model_dump_json()).check()


def test_a_players_watch_uses_the_same_evidence_without_any_appointment() -> None:
    w = opening(both=False)
    play.enter(w, "Sela", "")
    w.watches = ["fish work"]
    shift = Task(actor="Ewan", verb="work", item="fish", work_for="paid")
    clock.begin(w, shift)
    clock.advance(w, shift.due + 1)
    p = w.people["Sela"]
    glimpse = p.examples["Ewan"]["fish"]
    assert glimpse.event == w.stopping and w.at == shift.due
    assert glimpse.text in str(play.notebook(w)["Trades I know about"])
    assert "fish" not in p.practice and "fish" not in p.skills
    w.check()
    glimpse.shared = True
    with pytest.raises(Invalid):
        w.check()
