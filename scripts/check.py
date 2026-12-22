"""Run standalone governance and runtime boundary checks."""

import ast
import re
from pathlib import Path


def validate() -> None:
    roadmap = Path("ROADMAP.md").read_text()
    assert [int(n) for n in re.findall(r"^## Phase (\d+)", roadmap, re.M)] == list(range(21))
    assert roadmap.count("[Active]") == 1
    instructions = Path("AGENTS.md").read_text()
    for term in ("90%", "mypy", "Ruff", "Direction", "replay", "one owner"):
        assert term.lower() in instructions.lower(), term
    for path in [*Path("docs").rglob("*.md"), Path("README.md")]:
        for link in re.findall(r"\]\(([^)]+)\)", path.read_text()):
            assert (path.parent / link).is_file(), link
    for path in Path("src").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Import | ast.ImportFrom):
                names = (
                    [node.module or ""]
                    if isinstance(node, ast.ImportFrom)
                    else [a.name for a in node.names]
                )
                assert not any(n.startswith("dnd_dm_engine") for n in names), path


if __name__ == "__main__":
    validate()
