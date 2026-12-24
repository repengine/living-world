"""Practice follows work across a change of setting, not a label in a schedule."""

import pytest
from operations import complete_activity

from living_world.domain import Invalid
from living_world.domain.knowledge import observe, recall
from living_world.domain.recollection import situation
from living_world.domain.state import DAY, World
from living_world.settings.coast import opening
from living_world.simulation import decisions, play, relationships


def shifts() -> World:
    w = opening()
    n = "Alys"
    play.enter(w, n, "")
    p = w.people[n]
    for _ in range(2):
        complete_activity(w, n, "work", "gather")
    w.economy.land[p.town].resources["wild"].location = "Wood"
    with pytest.raises(Invalid):
        complete_activity(w, n, "work", "gather")
    complete_activity(w, n, "move", "Wood")
    complete_activity(w, n, "work", "gather")
    p.work = "weaver"
    complete_activity(w, n, "work", "gather")
    return w


def test_a_move_and_a_different_livelihood_leave_distinct_examples() -> None:
    w = shifts()
    n = "Alys"
    actual = [e for e in w.events if e.actor == n and e.skill == "gather" and e.kind == "work"]
    assert len(actual) == 4
    for _ in range(3):
        observe(w, actual[-1], "gather")
    w.check()
    loaded = World.model_validate_json(w.model_dump_json())
    loaded.check()
    work = loaded.people[n].practice["gather"]
    assert (work.first, work.latest, work.count, work.hours) == (
        actual[0].number,
        actual[-1].number,
        4,
        8,
    )
    first, second, third = work.settings
    assert first.count == 2 and first.hours == 4 and first.start.site == "Square"
    assert first.last.event == actual[1].number
    assert first.trade == second.trade == "fish seller" and third.trade == "weaver"
    assert second.start.site == third.start.site == "Wood"
    assert second.start.event == actual[2].number and third.start.event == actual[3].number
    assert all(m.last.skill == "gather" for m in work.settings)
    with pytest.raises(Invalid, match="counted again"):
        work.add(first.start, first.trade, 2)
    loaded.people["Ruan"].practice["gather"] = work
    with pytest.raises(Invalid, match="named person"):
        loaded.check()


def conversation(w: World, n: str, k: str) -> None:
    for i in range(20):
        w.emit(n, "speech", f"Bread {i}", audience=[n, k], company=[n, k])


def test_the_present_workplace_recalls_a_different_setting_after_recent_detail_is_gone() -> None:
    w = shifts()
    n = "Alys"
    conversation(w, n, "Ruan")
    w = World.model_validate_json(w.model_dump_json())
    p = w.people[n]
    assert all(m.kind == "speech" for m in p.memories)
    work = frozenset({"work"})
    recent = recall(p, w.at, kinds=work)
    assert [r.site for r in recent[:2]] == ["Wood", "Square"]
    assert recent[0].event == p.practice["gather"].latest
    assert recent[1].event == p.practice["gather"].settings[0].last.event
    complete_activity(w, n, "move", "Square")
    returned = recall(p, w.at, kinds=work)
    assert returned[0] == recent[1]
    assert len({m.event for m in returned}) == len(returned)
    assert returned[0].text in " ".join(decisions.personal(w, n))
    assert returned[0].text not in " ".join(decisions.personal(w, n, observed=True))
    w.check()


def test_a_shared_obligation_outlasts_repetition_but_is_not_a_bystanders_experience() -> None:
    w = opening()
    n, k = "Alys", "Ruan"
    complete_activity(w, k, "project", "gather", n)
    complete_activity(w, n, "accept", "", k)
    accepted = w.society.offers[0].accepted
    conversation(w, n, k)
    w = World.model_validate_json(w.model_dump_json())
    for party in (n, k):
        p = w.people[party]
        assert all(m.event != accepted for m in p.memories)
        [most] = recall(p, w.at, context=situation(w, party), limit=1)
        assert most.event == accepted and most.kind == "agreement" and most.shared
        assert most.text in " ".join(decisions.personal(w, party))
        assert most.text.startswith("Alys accepted Ruan's project proposal.")
        assert "each work one gather shift" in most.text and "odd unit" in most.text
    assert accepted not in situation(w, "Nell").events
    assert not recall(w.people["Nell"], w.at, person=k, mutual=True)
    play.enter(w, n, "")
    [commitment] = [m for m in w.people[n].episodes[k] if m.event == accepted]
    assert commitment.text in play.notebook(w)["What comes to mind"][0]
    w.check()


def test_unresolved_harm_draws_attention_without_naming_a_person_or_kind() -> None:
    w = opening()
    n, k = "Alys", "Ruan"
    p = w.people[n]
    conversation(w, n, k)
    before = w.emit(k, "unkept word", "No firewood arrived.", audience=[n, k])
    relationships.react(w, n, k, "betrayal", before)
    conversation(w, n, k)
    conversation(w, n, "Hale")
    assert before not in [m.event for m in p.memories]
    [relevant] = recall(p, w.at + 90 * DAY, limit=1)
    assert relevant.event == before and relevant.other == k
    assert relevant not in recall(p, w.at, person=k, mutual=True)
    assert relevant not in recall(w.people["Hale"], w.at, limit=15)
    assert not recall(p, w.at, person=k, limit=0)
    w.check()
