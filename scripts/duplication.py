"""Run the pinned local jscpd against all active code, including unchanged originals."""

import ast
import json
import re
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from tempfile import TemporaryDirectory

from ownership import Source, sources
from review import Match, Span, enforce_reviews, review_tests

JSCPD = Path("web/node_modules/.bin/jscpd")
WEB = Path("web/src")
WEB_EXTENSIONS = {".ts", ".tsx", ".js", ".jsx", ".mts", ".cts", ".mjs", ".cjs"}


def inputs(index: dict[str, Source]) -> list[Path]:
    paths = [s.path for s in index.values() if s.layer != "reference"]
    web = [p for p in WEB.rglob("*") if p.suffix in WEB_EXTENSIONS]
    if not paths or not web:
        raise ValueError("Missing active Python or web sources")
    for path in paths + web:
        if re.search(r"\b(?:jscpd|cpd)\s*[:\-]\s*(?:ignore|disable)", path.read_text(), re.I):
            raise ValueError(f"Remove inline duplication suppression in {path}")
    return sorted(paths + web)


def declarations(source: Source) -> set[int]:
    """Renamed import lists and sequences of typed record fields carry no executable rule."""
    lines = {
        i
        for i, line in enumerate(source.path.read_text().splitlines(), 1)
        if not line.strip() or line.lstrip().startswith("#")
    }
    tree = source.tree
    if ast.get_docstring(tree) is not None:
        lines.update(range(1, (tree.body[0].end_lineno or 1) + 1))
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            lines.update(range(node.lineno, (node.end_lineno or node.lineno) + 1))
        if isinstance(node, ast.ClassDef):
            for field in node.body:
                if isinstance(field, ast.AnnAssign) and (
                    field.value is None
                    or isinstance(field.value, (ast.Constant, ast.Dict, ast.List))
                    or isinstance(field.value, ast.Call)
                    and isinstance(field.value.func, ast.Name)
                    and field.value.func.id == "Field"
                ):
                    lines.update(range(field.lineno, (field.end_lineno or field.lineno) + 1))
    return lines


def scan(paths: list[Path], option: str) -> Iterator[Match]:
    with TemporaryDirectory() as directory:
        output = Path(directory)
        config = output / "config.json"
        config.write_text("{}")
        subprocess.run(
            [
                str(JSCPD),
                "--silent",
                "--config",
                str(config),
                "--no-gitignore",
                "--fail-on-empty",
                "--mode",
                "weak",
                "--min-lines",
                "5",
                "--min-tokens",
                "50",
                "--max-lines",
                "1000000",
                "--max-size",
                "32mb",
                option,
                "--reporters",
                "json",
                "--output",
                directory,
                *map(str, paths),
            ],
            stderr=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            check=True,
        )
        report = json.loads((output / "jscpd-report.json").read_text())
        clones = report["duplicates"]
        if not isinstance(clones, list) or len(clones) != report["statistics"]["total"]["clones"]:
            raise ValueError("Incomplete jscpd results")
        for clone in clones:
            sites = tuple(
                Span(Path(item["name"]), item["start"], item["end"])
                for item in (clone["firstFile"], clone["secondFile"])
            )
            if any(s.path not in paths or s.start < 1 or s.end < s.start for s in sites):
                raise ValueError(f"Unexpected jscpd source locations: {sites}")
            yield Match(
                clone["kind"],
                sites,
                clone["kind"] == "exact" and clone["tokens"] >= 100 and clone["lines"] >= 10,
            )


def matches(index: dict[str, Source]) -> Iterator[Match]:
    paths = inputs(index)
    ignored = {s.path: declarations(s) for s in index.values() if s.layer != "reference"}
    # Renaming changes token matching. Run exact detection independently so that
    # a broader overlapping pair cannot hide a mandatory exact match.
    exact = list(scan(paths, "--similarity=0.85"))
    yield from exact
    seen = {tuple(sorted(m.sites)) for m in exact}
    for match in scan(paths, "--ignore-identifiers=consistent"):
        first, second = match.sites
        if tuple(sorted(match.sites)) in seen or first.overlaps(second):
            continue
        if all(set(range(s.start, s.end + 1)) <= ignored.get(s.path, set()) for s in match.sites):
            continue
        yield match


def main(args: list[str]) -> None:
    try:
        if args == ["--tests"]:
            print(*review_tests())
        elif args:
            raise ValueError("Usage: duplication.py [--tests]")
        else:
            enforce_reviews("jscpd", matches(sources()))
    except subprocess.CalledProcessError as exc:
        sys.exit(f"jscpd failed ({exc.returncode}): {exc.stderr.decode()}")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        sys.exit(f"DRY check failed: {exc}")


if __name__ == "__main__":
    main(sys.argv[1:])
