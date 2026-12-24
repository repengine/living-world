"""What someone came to expect must be explainable from their own experiences."""

import pytest

from living_world.domain import DAY, Invalid, development
from living_world.domain.knowledge import recall
from living_world.domain.state import World
from living_world.settings.coast import opening


def encounter(w: World, kind: str, direction: int) -> int:
    text = "A boat reached the quay." if direction > 0 else "The boat turned back."
    e = w.emit("Ruan", kind, text, audience=["Ruan", "Hale"])
    development.interpret(
        w, "Hale", e, "using the river", direction, "hopeful" if direction > 0 else "wary", text
    )
    return e


def test_only_the_observer_can_give_meaning_to_a_new_experience() -> None:
    w = opening()
    first = encounter(w, "return", -1)
    with pytest.raises(Invalid, match="received"):
        development.interpret(
            w, "Nell", first, "using the river", -1, "anxious", "The boat turned back."
        )
    assert not w.people["Nell"].development.outlook
    w.player = "Ruan"
    with pytest.raises(Invalid, match="player control"):
        development.interpret(
            w, "Ruan", first, "using the river", -1, "anxious", "The boat turned back."
        )
    w.at += 1
    with pytest.raises(Invalid, match="current"):
        development.interpret(
            w, "Hale", first, "using the river", 1, "delighted", "I have not seen it."
        )
    w.check()


def test_different_days_and_opposite_outcomes_survive_consolidation() -> None:
    w = opening()
    first = encounter(w, "return", -1)
    impression = w.people["Hale"].development.outlook["using the river"]
    for _ in range(10):
        encounter(w, "return", -1)
    assert (impression.confidence, len(impression.sources)) == (0, 2)
    for day in (1, 2):
        w.at = day * DAY
        encounter(w, "return", -1)
    assert impression.confidence == -3
    first_arrival = encounter(w, "arrival", 1)
    assert (impression.confidence, impression.direction) == (0, 1)
    development.interpret(w, "Hale", first_arrival, "using the river", 1, "hopeful", "I saw it.")
    assert impression.sources.count(first_arrival) == 1
    for day in range(3, 19):
        w.at = day * DAY
        encounter(w, "arrival", 1)
    w.check()
    w = World.model_validate_json(w.model_dump_json())
    p = w.people["Hale"]
    impression = p.development.outlook["using the river"]
    assert len(impression.sources) == 14 and impression.confidence == 12
    assert impression.sources[:2] == [first, first_arrival]
    assert first not in [m.event for m in p.memories]
    [adverse] = recall(p, w.at, kinds=frozenset({"return"}), limit=1)
    assert adverse.event == first and adverse.text == "The boat turned back."
    assert not recall(p, w.at, person="Ruan", mutual=True)
    assert not recall(w.people["Nell"], w.at)
    w.check()
    impression.evidence.append(impression.evidence[0])
    with pytest.raises(Invalid, match="repeated"):
        w.check()


def test_personal_influence_cannot_be_borrowed_or_published() -> None:
    w = opening()
    source = encounter(w, "arrival", 1)
    issue = "using the river"
    view = w.people["Hale"].development.outlook[issue]
    effect = view.influence(issue, w.day)
    assert effect.sources == [source] and effect.immediate and not effect.lasting
    with pytest.raises(Invalid, match="private comparison"):
        w.emit("Hale", "consider", "A boat.", changes={"river": 5}, influences={"river": [effect]})
    with pytest.raises(Invalid, match="own expectation"):
        w.emit(
            "Ruan",
            "consider",
            "A boat.",
            audience=[],
            changes={"river": 5},
            influences={"river": [effect]},
        )
    effect.immediate += 1
    with pytest.raises(Invalid, match="own expectation"):
        w.emit(
            "Hale",
            "consider",
            "A boat.",
            audience=[],
            changes={"river": 5},
            influences={"river": [effect]},
        )
    assert w.serial == source
