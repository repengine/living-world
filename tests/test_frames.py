"""A valid recent checkpoint cannot vouch for a damaged earlier frame."""

from collections.abc import Callable
from pathlib import Path

import pytest
from community_audit import panel
from community_lineage import audit
from community_panel import Trial

from living_world.application.journal import Ledger
from living_world.domain import Invalid
from living_world.domain.resources import Totals
from living_world.domain.state import Command, H
from living_world.settings.coast import opening


def test_revisions_separate_checkpoint_verification_and_offline_replay(tmp_path: Path) -> None:
    ledger = Ledger(tmp_path)
    ledger.start("parent", opening(42, False))
    command = Command(kind="advance", until=9 * H)
    ledger.run("parent", command)
    ledger.run("parent", command.model_copy(update={"until": 10 * H}))
    initial, first, last = list(ledger.revisions("parent"))
    assert last.revision == 2 and first.command() == command
    with pytest.raises(Invalid, match="initial"):
        initial.command()
    assert first.events() and not first.replies()
    assert first.events() + last.events() == ledger.history("parent", limit=20000)
    assert ledger.replay("parent") == 2
    assert audit(tmp_path, "parent")["verified_frames"] == 3
    with ledger.connect() as db:
        db.execute("UPDATE frames SET hash='invalid' WHERE line='parent' AND rev=1")
    assert ledger.load("parent") == (2, last.state)
    reads: list[Callable[[], object]] = [
        lambda: ledger.read("parent", 1),
        lambda: list(ledger.revisions("parent")),
        lambda: ledger.history("parent", limit=20000),
        lambda: audit(tmp_path, "parent"),
        lambda: panel(ledger, "parent", 2),
        lambda: ledger.replay("parent"),
    ]
    for read in reads:
        with pytest.raises(Invalid, match="verification"):
            read()


def test_scan_cannot_skip_an_absent_revision(tmp_path: Path) -> None:
    ledger = Ledger(tmp_path)
    ledger.start("parent", opening())
    for at in (10, 20):
        ledger.run("parent", Command(kind="advance", until=at))
    with ledger.connect() as db:
        db.execute("DELETE FROM frames WHERE line='parent' AND rev=1")
    assert ledger.read("parent").revision == 2
    with pytest.raises(Invalid, match="Missing"):
        ledger.replay("parent")
    with pytest.raises(Invalid, match="Missing"):
        list(ledger.revisions("parent"))
    with ledger.connect() as db:
        db.execute("UPDATE frames SET events=NULL WHERE rev=2")
    with pytest.raises(Invalid, match="Unreadable checkpoint"):
        ledger.load("parent")


def test_archived_intake_requires_all_counters_even_when_zero() -> None:
    counters = Totals().model_dump()
    sample = {"seed": 42, "cohorts": {"home:x": counters}}
    assert Trial.model_validate(sample).cohorts["home:x"] == Totals()
    del counters["eaten"]
    with pytest.raises(ValueError, match="Missing intake"):
        Trial.model_validate(sample)
