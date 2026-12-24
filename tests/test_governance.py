"""Exercise the real documents and the ways an unsupported claim could be accepted."""

import pytest
from check import check_documents, check_evidence, check_imports, check_phases

ROADMAP = """## Phase 0 — Inventory [Complete]
- [x] Map ownership.

## Phase 1 — Access [Active]
- [ ] Verify reach.

## Phase 2 — Later [Provisional]
- [x] Implemented.
- [ ] Awaiting evidence.
"""
REGISTER = """## Current claims

| 0 | Inventory | S | S | [Map](acceptance/map.md) | — |
| 1 | Access | M I P | M | [Control](../tests/test_access.py) | Verify reach. |
| 1 | Privacy | M I | — | Awaiting review | Check audience. |
| 2 | Later | B L | — | Awaiting review | Check behavior. |
"""
REVIEW = "### Acceptance 0 — a95cab7\n\nCompared the inventory with tracked modules."


def test_repository_contract() -> None:
    check_documents()
    check_imports()


@pytest.mark.parametrize(
    "before,after",
    [
        ("[Active]", "[Planned]"),
        ("[Provisional]", "[Complete]"),
        ("[Provisional]", "[Active]"),
        ("[x] Map", "[ ] Map"),
        ("[x] Map", "[x] Map\n- [?] Unknown"),
        ("[ ] Verify", "[x] Verify"),
        ("Phase 1", "Phase 2"),
    ],
)
def test_reject_skipped_or_unfinished_phases(before: str, after: str) -> None:
    with pytest.raises(ValueError):
        check_phases(ROADMAP.replace(before, after), 3)


def test_archived_phases_cannot_direct_current_work() -> None:
    old = ROADMAP.replace("[Active]", "[Active at archive]").replace(
        "[Provisional]", "[In progress at archive]"
    )
    assert check_phases(old, 3, historical=True) == {0}
    with pytest.raises(ValueError):
        check_phases(old, 3)
    with pytest.raises(ValueError):
        check_phases(ROADMAP, 3, historical=True)


def test_acceptance_requires_every_capability_and_record() -> None:
    complete = check_phases(ROADMAP, 3)
    check_evidence(REGISTER, REVIEW, 3, complete)
    with pytest.raises(ValueError, match="acceptance review"):
        check_evidence(REGISTER, "", 3, complete)
    with pytest.raises(ValueError, match="Open capability"):
        check_evidence(REGISTER, REVIEW, 3, {0, 1})
    with pytest.raises(ValueError, match="Missing required"):
        check_evidence(REGISTER.replace("Verify reach.", "—"), REVIEW, 3, complete)


@pytest.mark.parametrize(
    "before,after",
    [
        ("| 2 |", "| 3 |"),
        ("| S | S |", "| S | Z |"),
        ("| S | S |", "| S S | S |"),
        ("| Privacy |", "| Access |"),
        ("[Map](acceptance/map.md)", "looks good"),
        ("../tests/test_access.py", "../src/access.py"),
        ("| Later |", "| |"),
    ],
)
def test_reject_incomplete_or_unsupported_register(before: str, after: str) -> None:
    with pytest.raises(ValueError):
        check_evidence(REGISTER.replace(before, after), REVIEW, 3, {0})
