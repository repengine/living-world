"""Exercise the real documents and the ways an unsupported claim could be accepted."""

from pathlib import Path

import pytest
from check import check_documents, check_evidence, check_imports, check_links, check_phases, check_scope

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
    with pytest.raises(ValueError):
        check_phases(old, 3)


def test_missing_documents_are_reported_together(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ValueError, match="Missing current documents") as error:
        check_documents()
    for name in (
        "capabilities",
        "architecture",
        "ownership",
        "development",
        "acceptance/consolidation",
    ):
        assert f"docs/{name}.md" in str(error.value)


def test_live_links_still_require_files_after_archival(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    Path("plans").mkdir()
    Path("plans/old.md").write_text("[Archived](old-report.md)")
    Path("docs/acceptance").mkdir(parents=True)
    Path("README.md").write_text("[History](plans/old.md)")
    check_links()
    Path("README.md").write_text("[History](old.md)")
    Path("docs/acceptance/record.md").write_text("Evidence\n[Case](absent.csv)")
    with pytest.raises(ValueError) as error:
        check_links()
    assert "README.md:1: missing old.md" in str(error.value)
    assert "docs/acceptance/record.md:2: missing absent.csv" in str(error.value)


def test_acceptance_requires_every_capability_and_record() -> None:
    complete = check_phases(ROADMAP, 3)
    check_evidence(REGISTER, REVIEW, 3, complete, {})
    with pytest.raises(ValueError, match="acceptance review"):
        check_evidence(REGISTER, "", 3, complete, {})
    with pytest.raises(ValueError, match="Open capability"):
        check_evidence(REGISTER, REVIEW, 3, {0, 1}, {})
    with pytest.raises(ValueError, match="Missing required"):
        check_evidence(REGISTER.replace("Verify reach.", "—"), REVIEW, 3, complete, {})


@pytest.mark.parametrize(
    "before,after",
    [
        ("| 2 |", "| 3 |"),
        ("| S | S |", "| S | Z |"),
        ("| S | S |", "| S S | S |"),
        ("| Privacy |", "| Access |"),
        ("[Map](acceptance/map.md)", "looks good"),
        ("acceptance/map.md", "../plans/archive.md"),
        ("../tests/test_access.py", "acceptance/../../plans/archive.md"),
        ("../tests/test_access.py", "../src/access.py"),
        ("| Later |", "| |"),
    ],
)
def test_reject_incomplete_or_unsupported_register(before: str, after: str) -> None:
    with pytest.raises(ValueError):
        check_evidence(REGISTER.replace(before, after), REVIEW, 3, {0}, {})


# Small documents keep these controls independent of the current active phase.
DESIGN = (
    "".join(f"### {i} — Prior\n" for i in range(4))
    + """### 4 — Survival
- `4A.1–3` Exposure · M I
- `4B.1–2` Access · M P
"""
)
PLAN = (
    ROADMAP
    + """## Phase 3 — Physical [Planned]
- [ ] Reach.

## Phase 4 — Survival [Planned]
**Objective.** Survive.
### Architecture
- [x] `4A.1` Separate need and harm.
### Implementation
- [x] `4A.2` Track need.
- [ ] `4B.1` Establish access.
### Integration
- [ ] `4A.3` Apply injury.
### Behavioral acceptance
- [ ] `4B.2` Obtain help.
### Insufficient evidence
A purchase alone cannot establish intake.
"""
)
CLAIMS = (
    REGISTER
    + """| 3 | Reach | M | — | Awaiting tests | Verify travel. |
| 4 | `4A` Exposure · survival | M I | M I | [Cold](../tests/test_access.py) | Verify harm. |
| 4 | `4B` Access · households | M P | — | Awaiting tests | Verify help. |
"""
)


@pytest.mark.parametrize(
    "before,after,problem",
    [
        ("- [x] `4A.2` Track need.", "", "Missing roadmap obligations"),
        ("`4A.2`", "`4A.1`", "duplicate obligation"),
        ("`4A.2`", "`5A.2`", "Unexpected"),
        ("**Objective.** Survive.", "", "objective"),
        ("### Integration", "### Applications", "review sections"),
        ("A purchase alone", "- [x] `4A.2` A purchase alone", "Misplaced design work"),
        ("A purchase alone cannot establish intake.", "", "review sections"),
        ("- [ ] `4B.2` Obtain help.", "- [ ] Show something.", "Missing design work"),
    ],
)
def test_keep_each_design_obligation(before: str, after: str, problem: str) -> None:
    with pytest.raises(ValueError, match=problem):
        check_scope(DESIGN, PLAN.replace(before, after))


@pytest.mark.parametrize(
    "before,after,problem",
    [
        ("4A.1–3", "4A.1–4", "Missing roadmap obligations"),
        ("4A.1–3", "4A.1–9999999999", "Invalid design range"),
        ("4B.1–2", "4A.1–2", "duplicate design capability"),
        ("4B.1–2", "5B.1–2", "Misplaced"),
    ],
)
def test_validate_design_ranges(before: str, after: str, problem: str) -> None:
    with pytest.raises(ValueError, match=problem):
        check_scope(DESIGN.replace(before, after), PLAN)


@pytest.mark.parametrize(
    "before,after,problem",
    [
        (CLAIMS.splitlines()[-1], "", "Missing design capabilities"),
        ("`4B`", "`4A`", "duplicate capability"),
        ("| 4 | `4B`", "| 5 | `4B`", "misplaced"),
        ("| M P |", "| M |", "Reduced design evidence"),
        ("Verify harm.", "—", "Unchecked obligations for 4A"),
    ],
)
def test_register_cannot_drop_or_close_pending_work(before: str, after: str, problem: str) -> None:
    with pytest.raises(ValueError, match=problem):
        check_evidence(CLAIMS.replace(before, after), REVIEW, 5, {0}, check_scope(DESIGN, PLAN))


def test_close_one_capability_with_another_pending_and_new_work() -> None:
    plan = PLAN.replace("- [ ] `4A.3`", "- [ ] Check another route.\n- [x] `4A.3`")
    completed = check_phases(plan, 5)
    check_evidence(CLAIMS.replace("Verify harm.", "—"), REVIEW, 5, completed, check_scope(DESIGN, plan))
