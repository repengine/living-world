"""There is a difference between continuing, having nothing else to do and liking a routine."""

import pytest

from living_world.domain import DAY, Invalid, accounts
from living_world.domain.deliberation import Alternative, Comparison
from living_world.domain.state import World
from living_world.settings.coast import opening
from living_world.simulation import ambitions
from living_world.simulation.decisions import MODEL, Reply, disabled


def test_no_second_plan_gives_no_leisure_preference() -> None:
    w = opening()
    w.at = 7 * DAY
    n = "Giles"
    p = w.people[n]
    accounts.transfer(w, p.town, n, "coins", 12)
    ambitions.assess(w, n, disabled)
    d = p.development
    assert d.review and d.review.outcome == "no alternative"
    assert d.choice == ambitions.NO_PROPOSAL and d.review.judgment == "policy"
    assert d.settled_since == w.day and not d.aims
    options = {"rest": (16, "spare time")}
    ambitions.preferences(w, p, options, "till")
    assert options["rest"][0] == 16
    e = w.current_event(d.source)
    assert e and not e.audience and e.comparison == d.review and e.choice == d.choice
    assert e.for_viewer(n) is None
    w.check()


def test_a_deliberate_choice_to_keep_a_routine_is_distinct_from_urgency() -> None:
    w = opening()
    w.local, w.model = True, MODEL
    w.at = 7 * DAY
    n = "Ruan"
    d = w.people[n].development
    ambitions.assess(w, n, lambda q: Reply(choice=q.options.index(ambitions.QUIET) + 1))
    assert d.review and len(d.review.scores) > 1 and d.review.outcome == "preferred routine"
    assert d.review.judgment == "local" and not d.aims
    w.people[n].thirst = 3
    w.at += DAY
    ambitions.assess(w, n, disabled)
    latest = w.current_event(d.source)
    assert latest and latest.comparison and latest.comparison.outcome == "urgent"
    assert latest.choice == ambitions.URGENT and latest.choice in latest.changes and d.settled_since < 0
    World.model_validate_json(w.model_dump_json()).check()


@pytest.mark.parametrize("full", [False, True])
@pytest.mark.parametrize("short", [False, True])
def test_existing_intentions_limit_pursuit_without_hiding_an_alternative(
    full: bool, short: bool
) -> None:
    """Two planning instants. The clock between them is isolated to test competition alone."""
    w = opening()
    n = "Ruan"
    p = w.people[n]
    if full:
        p.debts["Mira"] = 3
    w.at = 7 * DAY
    ambitions.assess(w, n, disabled)
    d = p.development
    assert len(d.aims) == 2 + full and all(a.stage == "active" for a in d.aims.values())
    earlier = {a.interest: a.origin for a in d.aims.values()}
    if short:
        accounts.transfer(w, n, "outside", "coins", p.coins - 2)
    w.at = d.due * DAY
    ambitions.assess(w, n, disabled)
    assert all(d.aims[k].origin == i for k, i in earlier.items())
    assert d.review
    assert any("reserve" in label for label in d.review.scores) == short
    assert (d.priority == "savings") == short and sum(a.stage == "active" for a in d.aims.values()) <= 3
    if short:
        assert d.aims["savings"].origin == d.source
        assert any(a.stage == "deferred" and a.reconsidered == d.source for a in d.aims.values())
        w.at += DAY
        p.hunger = 4
        ambitions.assess(w, n, disabled)
        assert len(d.review.scores) == 1 and d.review.urgent
        assert all(d.review.options[a.wish].excluded == "urgent needs" for a in d.aims.values())
    else:
        assert len(d.aims) == len(earlier)
    w.check()


def test_a_private_comparison_cannot_be_public_or_score_a_filtered_option() -> None:
    w = opening()
    item = Alternative(reason="I lack the equipment.", excluded="missing tool", score=1)
    review = Comparison(options={"try": item}, choice="try")
    with pytest.raises(Invalid, match="eligible proposal"):
        review.check(1)
    item.excluded = ""
    with pytest.raises(Invalid, match="private comparison"):
        w.emit("Ewan", "plan", "Mine.", choice="try", changes={"try": 1}, comparison=review)
    item.basis = [1]
    with pytest.raises(Invalid, match="eligible proposal"):
        review.check(1)
