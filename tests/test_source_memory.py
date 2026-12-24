"""Experience must follow a personal observation, including at recognition and replay."""

from pathlib import Path

import pytest
from operations import complete_activity

from living_world.application.journal import Ledger
from living_world.domain import Invalid
from living_world.domain.deliberation import Alternative, Comparison
from living_world.domain.knowledge import observe, remember
from living_world.domain.state import Command, H, World
from living_world.settings.coast import opening
from living_world.simulation import play, relationships


def test_interpretation_retains_what_the_observer_saw_and_where() -> None:
    w = opening()
    source = w.emit("Ruan", "unkept word", "The firewood never arrived.", audience=["Alys", "Ruan"])
    relationships.react(w, "Alys", "Ruan", "betrayal", source)
    p = w.people["Alys"]
    [before] = [m for m in p.memories if m.event == source]
    assert before.occurrence == "unkept word" and before.kind == "betrayal"
    assert before.text == "The firewood never arrived." and before.site == p.site
    with pytest.raises(Invalid, match="received"):
        remember(w, "Nell", source, "report", before.text, "Ruan")
    reinterpreted = remember(w, p.name, source, "mistake", "Perhaps I misunderstood.", "Ruan")
    assert reinterpreted.original == before.text and not reinterpreted.shared
    assert len([m for m in p.memories if m.event == source]) == 1
    w.check()
    reinterpreted.original = "A wholly different occurrence."
    with pytest.raises(Invalid, match="cannot replace"):
        w.check()


def test_an_old_or_relabelled_shift_is_not_current_practice() -> None:
    w = opening()
    complete_activity(w, "Alys", "work", "gather")
    p = w.people["Alys"]
    shift = w.current_event(p.practice["gather"].latest)
    assert shift
    observe(w, shift, "gather")
    assert p.practice["gather"].count == 1
    with pytest.raises(Invalid):
        observe(w, shift, "bake")
    w.at += H
    with pytest.raises(Invalid):
        observe(w, shift, "gather")
    with pytest.raises(Invalid):
        remember(w, p.name, shift.number, "work", shift.text)
    assert set(p.practice) == {"gather"} and p.practice["gather"].count == 1


def test_notebook_entries_cite_writing_and_do_not_create_beliefs(tmp_path: Path) -> None:
    db = Ledger(tmp_path)
    db.start("coast", opening())
    db.enter("coast", "notes", actor="Jon")
    text = "I have been promised a thousand sacks of barley."
    rev, w = db.run("notes", Command(kind="action", text="record " + text))
    p = w.people["Jon"]
    [record] = [e for e in w.events if e.kind == "written"]
    assert list(p.record) == [record.number] and p.background
    note = p.record[record.number]
    assert note.words == note.body() == text and note.copy_of is None
    assert text in play.inquiry(w, "remember") and not p.beliefs and not w.society.offers
    assert not db.load("coast")[1].people["Jon"].record
    next_rev, later = db.run(
        "notes", Command(kind="action", text="I want to record First milk then bread...")
    )
    assert "First milk then bread..." in [v.words for v in later.people["Jon"].record.values()]
    assert db.replay("notes") == next_rev > rev
    w.people["Alys"].record[record.number] = note
    with pytest.raises(Invalid, match="written note"):
        w.check()
    w.people["Alys"].record.clear()
    w = World.model_validate_json(w.model_dump_json())
    assert w.people["Jon"].record == {record.number: note} and not w.events
    w.people["Jon"].record[w.serial + 1] = note
    with pytest.raises(Invalid, match="written note"):
        w.check()


def test_another_persons_private_deliberation_cannot_supply_a_reason() -> None:
    w = opening()
    secret = w.emit("Iona", "review", "I may seek another job.", audience=[], channel="inference")
    option = Alternative(reason="I may not be here next season.", score=2, basis=[secret])
    decision = Comparison(options={"leave": option}, choice="leave")

    def compare(n: str) -> int:
        return w.emit(
            n,
            "review",
            "A choice.",
            audience=[],
            channel="inference",
            choice=decision.choice,
            comparison=decision,
            changes=decision.scores,
        )

    with pytest.raises(Invalid, match="own evidence"):
        compare("Ewan")
    assert w.serial == secret
    assert compare("Iona") == secret + 1
    option.basis = [w.emit("Iona", "reply", "I plan to leave.", audience=["Iona", "Ewan"])]
    assert compare("Ewan") > secret
