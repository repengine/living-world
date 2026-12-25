"""Run standalone governance and runtime boundary checks."""

import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

from ownership import DEBT, Audit, check_entries, check_owners, enforce, sources
from review import active_graph, cycles, enforce_reviews, python_matches

# The release and research archives are snapshots of earlier builds.
REQUIRED_DOCUMENTS = (
    "AGENTS.md",
    "DESIGN.md",
    "ROADMAP.md",
    "docs/capabilities.md",
    "docs/architecture.md",
    "docs/ownership.md",
    "docs/development.md",
    "docs/acceptance/consolidation.md",
)
LEVELS = frozenset("SMIBLP")
LINK = re.compile(r"\]\(([^)]+)\)")


def require(ok: bool, message: str) -> None:
    if not ok:
        raise ValueError(message)


def check_phases(roadmap: str, phases: int) -> set[int]:
    sections = re.split(r"^## Phase ", roadmap, flags=re.M)[1:]
    require(len(sections) == phases, f"Expected {phases} phases")
    complete: set[int] = set()
    active = "[Active]"
    pending = False
    for n, section in enumerate(sections):
        title, body = section.split("\n", 1)
        require(title.startswith(f"{n} — "), f"Out of order: {title}")
        tasks = re.findall(r"^- \[(.)\] .+", body, re.M)
        require(bool(tasks) and set(tasks) <= {" ", "x"}, f"Missing or invalid tasks: {title}")
        if title.endswith("[Complete]"):
            require(not pending and " " not in tasks, f"Premature completion: {title}")
            complete.add(n)
        elif pending:
            allowed = ("[Provisional]", "[Planned]")
            require(title.endswith(allowed), f"Unexpected later phase status: {title}")
        else:
            require(title.endswith(active), f"First unfinished phase must be active: {title}")
            pending = True
        if n not in complete:
            require(" " in tasks, f"Record what remains open: {title}")
    require(roadmap.count(active) == int(pending), "Only one phase can be active")
    return complete


def levels(cell: str, label: str) -> set[str]:
    codes = cell.split()
    require(
        bool(codes) and set(codes) <= LEVELS and len(set(codes)) == len(codes),
        f"Invalid evidence levels for {label}: {cell}",
    )
    return set(codes)


@dataclass
class Capability:
    phase: int
    minimum: set[str]
    pending: set[str] = field(default_factory=set)


def check_scope(design: str, roadmap: str) -> dict[str, Capability]:
    """Track each design obligation independently of task order and additional findings."""
    scope: dict[str, Capability] = {}
    sections = re.split(r"^### \d+ — ", design, flags=re.M)[1:]
    plans = re.split(r"^## Phase ", roadmap, flags=re.M)[1:]
    work_sections = [
        "Architecture",
        "Implementation",
        "Integration",
        "Behavioral acceptance",
    ]
    for n, (section, plan) in enumerate(zip(sections, plans, strict=True)):
        if n < 4:
            continue
        expected: set[str] = set()
        for key, last, minimum in re.findall(
            r"^- `(\d+[A-Z])\.1–([1-9]\d*)` .+? · (.+)$", section, re.M
        ):
            require(
                key[:-1] == str(n) and key not in scope,
                f"Misplaced or duplicate design capability: {key}",
            )
            scope[key] = Capability(n, levels(minimum, key))
            require(int(last) <= len(plan.splitlines()), f"Invalid design range for {key}")
            expected.update(f"{key}.{i}" for i in range(1, int(last) + 1))
        require(bool(expected), f"Missing design obligations in phase {n}")
        introduction, *bodies = re.split(r"^### .+$", plan, flags=re.M)
        headings = re.findall(r"^### (.+)$", plan, re.M)
        require(
            bool(re.search(r"^\*\*Objective\.\*\* \S", introduction, re.M)),
            f"Missing objective in phase {n}",
        )
        require(
            headings == [*work_sections, "Insufficient evidence"] and bool(bodies[-1].strip()),
            f"Check review sections in phase {n}",
        )
        seen: set[str] = set()
        task_line = re.compile(r"^- \[([ x])\] `(\d+[A-Z]\.\d+)` \S", re.M)
        require(not task_line.search(introduction + bodies[-1]), f"Misplaced design work in phase {n}")
        for heading, body in zip(work_sections, bodies[:-1], strict=True):
            items = task_line.findall(body)
            require(bool(items), f"Missing design work in phase {n}: {heading}")
            for mark, task in items:
                require(
                    task in expected and task not in seen, f"Unexpected or duplicate obligation: {task}"
                )
                seen.add(task)
                if mark == " ":
                    scope[task.split(".")[0]].pending.add(task)
        require(seen == expected, f"Missing roadmap obligations: {sorted(expected - seen)}")
    return scope


def check_evidence(
    register: str, record: str, phases: int, complete: set[int], scope: dict[str, Capability]
) -> None:
    """Check the declared scope of acceptance. Human review judges the evidence."""
    _, start, table = register.partition("## Current claims\n")
    require(bool(start), "Missing capability register")
    seen: set[tuple[int, str]] = set()
    remaining = scope.copy()
    for row in table.splitlines():
        if not row.strip() or row.startswith(("| Phase |", "| --- |")):
            continue
        cells = [value.strip() for value in row.strip("|").split("|")]
        require(
            row.startswith("|") and row.endswith("|") and len(cells) == 6 and all(cells),
            f"Malformed capability row: {row}",
        )
        phase, name, required, shown, evidence, gap = cells
        n = int(phase)
        require((n, name) not in seen, f"Duplicate capability: {name}")
        seen.add((n, name))
        needed = levels(required, name)
        if n >= 4:
            key = name.split()[0].strip("`")
            claim = remaining.pop(key, None)
            if claim is None or claim.phase != n:
                raise ValueError(f"Unknown, misplaced or duplicate capability: {name}")
            require(claim.minimum <= needed, f"Reduced design evidence for {key}")
            if gap == "—":
                require(not claim.pending, f"Unchecked obligations for {key}: {sorted(claim.pending)}")
        have = set() if shown == "—" else levels(shown, name)
        links = [
            path
            for path in LINK.findall(evidence)
            if not (Path("docs") / path).resolve().is_relative_to(Path("plans").resolve())
        ]
        if have:
            require(bool(links), f"Missing current evidence link: {name}")
        if have - {"S"}:
            require(
                any(path.startswith(("acceptance/", "../tests/", "../web/")) for path in links),
                f"Source alone cannot demonstrate behavior: {name}",
            )
        if gap == "—":
            require(needed <= have, f"Missing required evidence: {name}")
        else:
            require(n not in complete, f"Open capability in completed phase {n}: {name}")
    require(not remaining, f"Missing design capabilities: {sorted(remaining)}")
    require({n for n, _ in seen} == set(range(phases)), "Register must cover exactly the design phases")
    for n in complete:
        heading = rf"^### Acceptance {n} — [0-9a-f]{{7,40}}\n\n[^#\s]"
        require(bool(re.search(heading, record, re.M)), f"Missing acceptance review for phase {n}")


def check_documents() -> None:
    missing = [name for name in REQUIRED_DOCUMENTS if not Path(name).is_file()]
    require(not missing, f"Missing current documents: {', '.join(missing)}")
    phases = 20
    design = Path("DESIGN.md").read_text()
    require(
        re.findall(r"^### (\d+) — ", design, re.M) == [str(n) for n in range(phases)],
        "Design must describe all twenty phases in order",
    )
    roadmap = Path("ROADMAP.md").read_text()
    complete = check_phases(roadmap, phases)
    check_evidence(
        Path("docs/capabilities.md").read_text(),
        Path("docs/acceptance/consolidation.md").read_text(),
        phases,
        complete,
        check_scope(design, roadmap),
    )
    instructions = Path("AGENTS.md").read_text()
    for term in (
        "90%",
        "mypy",
        "Ruff",
        "Direction",
        "replay",
        "one owner",
        "make ci",
        "(DESIGN.md)",
        "(ROADMAP.md)",
        "(docs/capabilities.md)",
        "(docs/architecture.md)",
    ):
        require(term.lower() in instructions.lower(), f"Missing from AGENTS.md: {term}")
    check_links()


def check_links() -> None:
    """Check all live references together. Old plans have their own historical context."""
    errors: list[str] = []
    for path in sorted([*Path("docs").rglob("*.md"), *Path(".").glob("*.md")]):
        for number, line in enumerate(path.read_text().splitlines(), 1):
            for link in LINK.findall(line):
                if not link.startswith("https://") and not (path.parent / link).is_file():
                    errors.append(f"{path}:{number}: missing {link}")
    require(not errors, "\n".join(errors))


def check_imports(*, strict: bool = False) -> None:
    index = sources()
    check_entries(Path("Makefile").read_text())
    claims = check_scope(Path("DESIGN.md").read_text(), Path("ROADMAP.md").read_text())
    check_owners(index, set(claims))
    audit = Audit(index)
    enforce(audit.findings, DEBT, strict)
    loops = cycles(active_graph(index, audit.graph))
    require(not loops, "\n".join(loops))
    enforce_reviews("python", python_matches(index))


if __name__ == "__main__":
    try:
        check_documents()
        check_imports(strict="--strict" in sys.argv)
    except ValueError as exc:
        sys.exit(str(exc))
