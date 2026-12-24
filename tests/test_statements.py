"""Only an explicit instruction can disclose a speaker's private purpose."""

from pathlib import Path

import pytest

from living_world.application.journal import Ledger
from living_world.domain import Invalid
from living_world.domain.state import Command
from living_world.settings.coast import opening
from living_world.simulation import play, politics


@pytest.mark.parametrize(
    "act,withdrawal", [("assert", "withdraw"), ("invent", "withdraw"), ("invent", "admit inventing")]
)
def test_the_listener_cannot_read_an_intention(tmp_path: Path, act: str, withdrawal: str) -> None:
    db = Ledger(tmp_path)
    db.start("base", opening())
    db.enter("base", "speaker", actor="Alys")
    text = " tampering by Sela to Ruan"
    _, w = db.run("speaker", Command(kind="action", text=act + text))
    assert w.at == 300
    [a] = w.people["Ruan"].beliefs["Sela / tampering"].sources()
    assert a.statement == "Alys reported Sela in connection with tampering."
    assert not a.invented and not a.admitted
    assert w.people["Ruan"].reputation["Sela"] < 0 and not politics.fresh_evidence(w, "Ruan", "Sela")
    assert not w.people["Hale"].reports
    [note] = play.notebook(w)["Accounts I have given"]
    assert ("invented" in note) == (act == "invent")
    assert not any("invent" in e.text for e in db.history("speaker", viewer="Ruan"))
    if act == "assert":
        with pytest.raises(Invalid):
            db.run("speaker", Command(kind="action", text="admit inventing" + text))
    rev, after = Ledger(tmp_path).run("speaker", Command(kind="action", text=withdrawal + text))
    listener = after.people["Ruan"]
    assert after.at == 600 and not listener.beliefs["Sela / tampering"].sources()
    assert listener.reputation["Sela"] == 0 and listener.bonds["Alys"].trust < 0
    admitted = withdrawal == "admit inventing"
    assert ("Alys" in listener.concerns) == admitted
    assert any("invent" in e.text for e in db.history("speaker", viewer="Ruan")) == admitted
    assert db.replay("speaker") == rev


def test_a_disputed_activity_can_be_unfamiliar_and_carries_no_automatic_praise(tmp_path: Path) -> None:
    db = Ledger(tmp_path)
    db.start("base", opening())
    db.enter("base", "speaker", actor="Alys")
    tail = " skiff racing by Sela to Ruan"
    _, w = db.run("speaker", Command(kind="action", text="assert" + tail))
    assert w.people["Ruan"].reputation.get("Sela", 0) == 0
    _, opposed = db.run("speaker", Command(kind="action", text="dispute" + tail))
    assert opposed.people["Ruan"].beliefs["Sela / skiff racing"].status == "contested"
    with pytest.raises(Invalid):
        db.run("speaker", Command(kind="action", text="withdraw theft by Sela to Ruan"))
    assert "theft" not in opposed.counters
