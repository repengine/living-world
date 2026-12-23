"""Run standalone governance and runtime boundary checks."""

import ast
import re
from importlib.util import resolve_name
from pathlib import Path


def check_phases(roadmap: str, phases: int = 21) -> None:
    sections = re.split(r"^## Phase ", roadmap, flags=re.M)[1:]
    assert len(sections) == phases
    pending = False
    for n, section in enumerate(sections):
        title, body = section.split("\n", 1)
        assert title.startswith(f"{n} — ")
        tasks = re.findall(r"^- \[([x ])\] .+", body, re.M)
        assert tasks, title
        if title.endswith("[Complete]"):
            assert not pending and all(mark == "x" for mark in tasks), title
        elif pending:
            assert title.endswith("[In progress]"), title
        else:
            assert title.endswith("[Active]"), title
            pending = True
    assert roadmap.count("[Active]") == int(pending)


def validate() -> None:
    check_phases(Path("ROADMAP.md").read_text(), 20)
    check_phases(Path("FIRST_PLAYABLE.md").read_text())
    check_phases(Path("SOCIETIES.md").read_text(), 17)
    check_phases(Path("REALITY.md").read_text(), 17)
    check_phases(Path("LIVING_SOCIETY.md").read_text(), 22)
    check_phases(Path("AUTONOMOUS_LIFE.md").read_text(), 29)
    check_phases(Path("COMMUNITIES.md").read_text(), 11)
    instructions = Path("AGENTS.md").read_text()
    for term in ("90%", "mypy", "Ruff", "Direction", "replay", "one owner"):
        assert term.lower() in instructions.lower(), term
    for path in [*Path("docs").rglob("*.md"), *Path(".").glob("*.md")]:
        for link in re.findall(r"\]\(([^)]+)\)", path.read_text()):
            if link.startswith("https://"):
                continue
            assert (path.parent / link).is_file(), link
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
                assert not any(n.startswith("dnd_dm_engine") for n in names), path
                if parts[1] not in layers:
                    continue
                if isinstance(node, ast.ImportFrom):
                    owner = resolve_name("." * node.level + (node.module or ""), package)
                    names = [owner + "." + alias.name for alias in node.names]
                forbidden = layers[parts[1]] | {"societies", "campaign_clock", "game", "persistence"}
                for name in names:
                    if name.startswith("living_world."):
                        assert name.split(".")[1] not in forbidden, (path, name)


if __name__ == "__main__":
    validate()
