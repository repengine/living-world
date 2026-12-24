"""Run standalone governance and runtime boundary checks."""

import ast
import re
from importlib.util import resolve_name
from pathlib import Path

HISTORICAL = {
    "FIRST_PLAYABLE.md": 21,
    "SOCIETIES.md": 17,
    "REALITY.md": 17,
    "LIVING_SOCIETY.md": 22,
    "AUTONOMOUS_LIFE.md": 29,
    "COMMUNITIES.md": 11,
}
LEVELS = frozenset("SMIBLP")
LINK = re.compile(r"\]\(([^)]+)\)")


def require(ok: bool, message: str) -> None:
    if not ok:
        raise ValueError(message)


def check_phases(roadmap: str, phases: int, *, historical: bool = False) -> set[int]:
    sections = re.split(r"^## Phase ", roadmap, flags=re.M)[1:]
    require(len(sections) == phases, f"Expected {phases} phases")
    complete: set[int] = set()
    active = "[Active at archive]" if historical else "[Active]"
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
            allowed = ("[In progress at archive]",) if historical else ("[Provisional]", "[Planned]")
            require(title.endswith(allowed), f"Unexpected later phase status: {title}")
        else:
            require(title.endswith(active), f"First unfinished phase must be active: {title}")
            pending = True
        if not historical and n not in complete:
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


def check_evidence(register: str, record: str, phases: int, complete: set[int]) -> None:
    """Check the declared scope of acceptance. Human review judges the evidence."""
    _, start, table = register.partition("## Current claims\n")
    require(bool(start), "Missing capability register")
    seen: set[tuple[int, str]] = set()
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
        have = set() if shown == "—" else levels(shown, name)
        links = LINK.findall(evidence)
        if have:
            require(bool(links), f"Missing evidence link: {name}")
        if have - {"S"}:
            require(
                any(path.startswith(("acceptance/", "../tests/", "../web/")) for path in links),
                f"Source alone cannot demonstrate behavior: {name}",
            )
        if gap == "—":
            require(needed <= have, f"Missing required evidence: {name}")
        else:
            require(n not in complete, f"Open capability in completed phase {n}: {name}")
    require({n for n, _ in seen} == set(range(phases)), "Register must cover exactly the design phases")
    for n in complete:
        heading = rf"^### Acceptance {n} — [0-9a-f]{{7,40}}\n\n[^#\s]"
        require(bool(re.search(heading, record, re.M)), f"Missing acceptance review for phase {n}")


def check_documents() -> None:
    phases = 20
    design = Path("DESIGN.md").read_text()
    require(
        re.findall(r"^### (\d+) — ", design, re.M) == [str(n) for n in range(phases)],
        "Design must describe all twenty phases in order",
    )
    complete = check_phases(Path("ROADMAP.md").read_text(), phases)
    check_evidence(
        Path("docs/capabilities.md").read_text(),
        Path("docs/acceptance/consolidation.md").read_text(),
        phases,
        complete,
    )
    for name, count in HISTORICAL.items():
        check_phases(Path(name).read_text(), count, historical=True)
    for name in [*HISTORICAL, "ADAPTATION.md"]:
        require("**Historical reference" in Path(name).read_text()[:400], f"Unmarked old plan: {name}")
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
    for path in [*Path("docs").rglob("*.md"), *Path(".").glob("*.md")]:
        for link in LINK.findall(path.read_text()):
            if not link.startswith("https://"):
                require((path.parent / link).is_file(), f"{path}: missing {link}")


def check_imports() -> None:
    layers = {
        "domain": {"simulation", "settings", "application", "infrastructure", "research", "providers"},
        "infrastructure": {"simulation", "application", "settings", "research"},
        "simulation": {"application", "research", "settings"},
        "settings": {"application", "research"},
        "application": {"research"},
        "research": set(),
    }
    for path in Path("src").rglob("*.py"):
        parts = path.relative_to("src").parts
        package = ".".join(parts[:-1])
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Import | ast.ImportFrom):
                names = (
                    [node.module or ""]
                    if isinstance(node, ast.ImportFrom)
                    else [a.name for a in node.names]
                )
                require(not any(n.startswith("dnd_dm_engine") for n in names), str(path))
                if parts[1] not in layers:
                    continue
                if isinstance(node, ast.ImportFrom):
                    owner = resolve_name("." * node.level + (node.module or ""), package)
                    names = [owner + "." + alias.name for alias in node.names]
                forbidden = layers[parts[1]] | {"societies", "campaign_clock", "game", "persistence"}
                for name in names:
                    if name.startswith("living_world."):
                        require(name.split(".")[1] not in forbidden, f"{path}: {name}")


if __name__ == "__main__":
    check_documents()
    check_imports()
