"""Keep a loss, a person's response and an attempt with an uncertain return distinct."""

from pathlib import Path

import pytest
from test_opportunities import trade_post

from living_world.application.journal import Ledger
from living_world.domain import accounts
from living_world.domain.state import DAY, Command, H, World
from living_world.settings.coast import opening
from living_world.simulation import clock, kin


def bereaved(n: str, skill: str, material: str, affection: int, *, risk: int = 15) -> World:
    w = opening(42, False)
    p = w.people[n]
    partner = p.partner
    p.bonds[partner].affection = affection
    p.traits.update(risk=risk, loyalty=60, curiosity=61, ambition=20)
    p.development.faculties.perception = 99
    p.aptitude[skill] = 30
    if material:
        accounts.endow(w, n, 0, {material: 2})
    else:
        trade_post(w, skill)
    kin.death(w, partner, "illness")
    assert p.losses[partner] and not p.focus
    return w


@pytest.mark.parametrize("worker,skill,sample", [("Corin", "chop", "wood"), ("Dain", "bake", "flour")])
@pytest.mark.parametrize("application", [False, True])
def test_loss_can_change_the_use_of_time_even_when_the_method_and_terms_hold(
    tmp_path: Path,
    worker: str,
    skill: str,
    sample: str,
    application: bool,
) -> None:
    book = Ledger(tmp_path)
    material = "" if application else sample
    label = "apply for assistant" if application else "try improving " + skill
    costs = []
    for affection, risk in [(0, 15), (50, 15), (50, 96)]:
        name = f"case-{affection}-{risk}"
        w = bereaved(worker, skill, material, affection, risk=risk)
        p = w.people[worker]
        event = p.development.outlook["bereavement"].event
        book.start(name, w)
        end = 300 if application else 3 * H
        _, before = book.run(name, Command(kind="advance", until=end - 1))
        q = before.people[worker]
        assert q.focus
        decision = before.current_event(q.focus.source)
        assert decision and decision.comparison and event in decision.causes
        assert not decision.for_viewer("Ewan")
        [effect] = decision.influences[label]
        assert effect.issue == "bereavement" and effect.sources == [event]
        costs.append(effect.points)
        offer = decision.comparison.options[label]
        assert offer.stake and offer.stake.minutes * 60 == end
        assert offer.stake.materials == ({material: 1} if material else {})
        assert offer.score is not None and not offer.excluded
        taking = affection == 0 or risk > 15
        assert (decision.choice == label) == taking
        assert (worker in before.tasks) == taking
        assert not any(e.actor == worker and e.kind in {"trial", "application"} for e in before.events)
        if not taking:
            assert decision.choice == decision.comparison.routine
            assert q.focus.next_review <= q.development.outlook["bereavement"].until
        rev, after = Ledger(tmp_path).run(name, Command(kind="advance", until=end))
        done = [e for e in after.events if e.actor == worker and e.kind in {"trial", "application"}]
        assert len(done) == int(taking)
        if done:
            [result] = done
            assert result.kind == ("application" if application else "trial")
            assert result.resolution and result.resolution.elapsed == end
            assert result.resolution.decision == decision.number
        if application:
            assert (worker in after.civic.applications) == taking
        else:
            assert after.people[worker].inventory[material] == 2 - int(taking)
        assert after.people[worker].skills == p.skills
        assert book.replay(name) == rev
    assert costs[1] < costs[0] < 0 and costs[1] < costs[2] < 0


@pytest.mark.parametrize(
    "worker,skill,material", [("Corin", "chop", "wood"), ("Dain", "bake", "flour")]
)
def test_the_same_supplies_can_be_worth_using_when_a_concern_eases(
    worker: str, skill: str, material: str
) -> None:
    w = bereaved(worker, skill, material, 50)
    p = w.people[worker]
    loss = p.development.outlook["bereavement"]
    label = "try improving " + skill
    change = loss.until * DAY
    clock.advance(w, change - 1)
    assert p.inventory[material] == 2
    assert not any(e.kind == "trial" and e.actor == worker for e in w.events)
    [first] = [e for e in w.events if e.actor == worker and label in e.influences and e.at == 0]
    assert first.choice == "keep my present routine"
    [cost] = first.influences[label]
    assert cost.immediate < 0 and not cost.lasting and cost.sources == [loss.event]
    clock.advance(w, change + 3 * H)
    [trial] = [e for e in w.events if e.kind == "trial" and e.actor == worker]
    assert trial.resolution and trial.at == change + 3 * H
    later = w.current_event(trial.resolution.decision)
    assert later and later.at == change and later.choice == label and label not in later.influences
    assert later.changes[label] == first.changes[label] - cost.immediate
    assert later.comparison and first.comparison
    assert later.comparison.options[label].stake == first.comparison.options[label].stake
    assert p.inventory[material] == 1 and p.grief
    w.check()
