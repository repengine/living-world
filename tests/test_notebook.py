"""Writing a claim does not make it an attested copy of an encounter."""

from pathlib import Path

import pytest
from operations import complete_activity, through

from living_world.application.journal import Ledger
from living_world.domain import DAY, Invalid
from living_world.domain.state import Command, H, Task, World
from living_world.settings.coast import opening
from living_world.simulation import activities, clock, notebook, play


def test_an_observed_handover_and_a_free_note_stay_distinct(tmp_path: Path) -> None:
    db = Ledger(tmp_path)
    db.start("parent", opening())
    db.enter("parent", "case", actor="Alys")
    _, before = db.run("case", Command(kind="action", text="give 1 food Ruan"))
    [event] = [e for e in before.events if e.kind == "aid"]
    assert event.met and "Nell" not in event.met
    with pytest.raises(Invalid, match="shared encounter"):
        notebook.excerpt(before, "Nell", "Ruan")
    with pytest.raises(Invalid):
        clock.begin(before, Task(actor="Nell", verb="record", agreement=event.number))
    _, written = db.run("case", Command(kind="action", text="copy last encounter with Ruan"))
    [record] = [e for e in written.events if e.kind == "written"]
    assert record.at == event.at + 60 and event.number in record.causes and record.audience == ["Alys"]
    assert record.resolution and record.resolution.elapsed == 60
    note = written.people["Alys"].record[record.number]
    assert note.copy_of and note.copy_of.shared and note.copy_of.event == event.number
    assert event.text in note.body() and note.body() in play.inquiry(written, "remember")
    assert not written.people["Ruan"].record
    rev, after = db.run("case", Command(kind="action", text="record " + note.body()))
    original, copy = after.people["Alys"].record.values()
    assert original.body() == copy.body() and copy.copy_of is None
    assert db.replay("case") == rev and not db.load("parent")[1].people["Alys"].record
    copy.words = "Somebody signed a document."
    with pytest.raises(Invalid, match="written note"):
        after.check()


def test_copying_again_after_an_interruption_requires_the_original_memory() -> None:
    w = opening()
    complete_activity(w, "Ruan", "give", "food", "Alys")
    t = notebook.excerpt(w, "Alys", "Ruan")
    clock.begin(w, t)
    clock.advance(w, w.at + 30)
    activities.stop(w, "Alys", suspend=True)
    assert not w.people["Alys"].record
    w = World.model_validate_json(w.model_dump_json())
    later = w.model_copy(deep=True)
    activities.resume(w, "Alys")
    clock.advance(w, w.at + 30)
    p = w.people["Alys"]
    [note] = p.record.values()
    assert note.copy_of and note.copy_of.other == "Ruan" and note.copy_of.event == t.agreement
    with pytest.raises(Invalid, match="already"):
        clock.begin(w, notebook.excerpt(w, "Alys", "Ruan"))
    later.at += DAY
    with pytest.raises(Invalid, match="clear enough"):
        activities.resume(later, "Alys")
    assert not later.people["Alys"].record
    w.check()


@pytest.mark.parametrize(
    ("actor", "reader", "message", "subject"),
    [
        ("Alys", "Ruan", "give 1 food Ruan", "aid"),
        ("Nell", "Bess", "pledge 2 coins Bess", "agreement"),
    ],
)
@pytest.mark.parametrize("confident", [False, True])
def test_a_resident_can_prefer_memory_or_choose_to_keep_a_record(
    tmp_path: Path,
    actor: str,
    reader: str,
    message: str,
    subject: str,
    confident: bool,
) -> None:
    w = opening()
    if confident:
        w.people[reader].development.faculties.memory = 100
    db = Ledger(tmp_path)
    db.start("base", w)
    db.enter("base", "visit", actor=actor)
    db.run("visit", Command(kind="action", text=message))
    _, started = through(db, "visit", 14 * H)
    person = started.people[reader]
    [memory] = [m for m in person.episodes[actor] if m.kind == subject]
    [choice] = [e for e in started.events if e.kind == "notebook decision" and e.actor == reader]
    assert memory.event in choice.causes and not choice.audience and not person.record
    assert choice.choice == ("rely on memory" if confident else "make an entry")
    assert (reader in started.tasks) != confident
    rev, end = through(Ledger(tmp_path), "visit", 14 * H + 60)
    entries = end.people[reader].record
    if confident:
        assert not entries
    else:
        assert started.tasks[reader].agreement == memory.event
        [written] = [e for e in end.events if e.kind == "written" and e.actor == reader]
        assert written.resolution and written.resolution.decision == choice.number
        assert entries[written.number].copy_of == memory and written.audience == [reader]
        assert memory.event in written.causes and written.text not in end.trail
    assert not end.people[actor].record
    assert Ledger(tmp_path).replay("visit") == rev
