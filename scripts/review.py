"""Locate repeated logic and require evidence for each distinct responsibility."""

import ast
import hashlib
import re
import tomllib
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path

from ownership import Source


def cycles(graph: dict[str, set[str]]) -> list[str]:
    def reachable(start: str) -> set[str]:
        seen: set[str] = set()
        pending = {start}
        while pending:
            node = pending.pop()
            seen.add(node)
            pending.update(graph[node] - seen)
        return seen

    paths = {name: reachable(name) for name in graph}
    groups = []
    remaining = set(graph)
    while remaining:
        name = min(remaining)
        group = {other for other in paths[name] if name in paths[other]}
        remaining -= group
        if len(group) > 1:
            groups.append(f"import cycle ({len(group)}): " + ", ".join(sorted(group)))
    return groups


def normalized(stmts: list[ast.stmt], local: set[str]) -> str:
    # Parse a copy so comparison cannot mutate the tree used for governance.
    tree = ast.parse(ast.unparse(ast.Module(body=stmts, type_ignores=[])))
    names: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id in local:
            node.id = names.setdefault(node.id, f"_{len(names)}")
    return ast.dump(tree)


def blocks(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> Iterator[list[ast.stmt]]:
    """Include nested branches and context-managed work, even inside a long function."""
    for node in ast.walk(fn):
        if isinstance(node, ast.With):
            yield [node]
        for _, body in ast.iter_fields(node):
            if not isinstance(body, list) or not body or not isinstance(body[0], ast.stmt):
                continue
            if node is fn and ast.get_docstring(fn) is not None:
                body = body[1:]
            if 2 <= len(body) < 4:
                yield body
            for i in range(len(body) - 3):
                yield body[i : i + 4]


def active_graph(index: dict[str, Source], graph: dict[str, set[str]]) -> dict[str, set[str]]:
    active = {name for name, source in index.items() if source.layer != "reference"}
    return {name: graph[name] & active for name in active}


@dataclass(frozen=True, order=True)
class Span:
    path: Path
    start: int
    end: int

    def __str__(self) -> str:
        return f"{self.path}:{self.start}-{self.end}"

    def overlaps(self, other: "Span") -> bool:
        return self.path == other.path and self.end >= other.start and other.end >= self.start

    def text(self) -> str:
        return "\n".join(self.path.read_text().splitlines()[self.start - 1 : self.end])


@dataclass(frozen=True)
class Match:
    kind: str
    sites: tuple[Span, ...]
    mandatory: bool = False

    def key(self) -> str:
        # Ignore line shifts and report order. Changing either side or adding a copy reopens it.
        inputs = sorted((str(site.path), site.text()) for site in self.sites)
        digest = hashlib.sha256(repr(inputs).encode()).hexdigest()[:20]
        return f"{self.kind}-{digest}"

    def __str__(self) -> str:
        return f"{self.kind}: " + ", ".join(map(str, self.sites))


def python_matches(index: dict[str, Source]) -> Iterator[Match]:
    copies: dict[str, list[Span]] = defaultdict(list)
    records: dict[Span, set[str]] = {}
    for source in index.values():
        if source.layer == "reference":
            continue
        for node in ast.walk(source.tree):
            if isinstance(node, ast.ClassDef) and any(
                ast.unparse(base).split(".")[-1] in {"Record", "BaseModel"} for base in node.bases
            ):
                records[Span(source.path, node.lineno, node.end_lineno or node.lineno)] = {
                    n.target.id
                    for n in node.body
                    if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name)
                }
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            local = {x.arg for x in ast.walk(node) if isinstance(x, ast.arg)}
            local.update(
                x.id for x in ast.walk(node) if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Store)
            )
            body = node.body[1:] if ast.get_docstring(node) is not None else node.body
            # Include compact rules that fit below token and statement-window thresholds.
            if (
                1 <= len(body) <= 4
                and sum(isinstance(x, ast.expr) for stmt in body for x in ast.walk(stmt)) >= 6
            ):
                group = copies[normalized(body, local)]
                site = Span(source.path, node.lineno, node.end_lineno or node.lineno)
                if not any(site.overlaps(other) for other in group):
                    group.append(site)
            for window in blocks(node):
                start, end = window[0].lineno, window[-1].end_lineno
                if end and end - start >= 3:
                    group = copies[normalized(window, local)]
                    site = Span(source.path, start, end)
                    if not any(site.overlaps(other) for other in group):
                        group.append(site)
    for sites in copies.values():
        if len(sites) > 1:
            yield Match("logic", tuple(sites))
    for a, b in combinations(records, 2):
        overlap = records[a] & records[b]
        if len(overlap) >= 4 and len(overlap) >= 0.8 * min(len(records[a]), len(records[b])):
            yield Match("records", (a, b))


def evidence(test: str) -> bool:
    if not re.fullmatch(r"tests/test_\w+\.py::test_\w+", test):
        return False
    path, name = test.split("::")
    return Path(path).is_file() and any(
        isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef))
        and fn.name == name
        and not any(
            isinstance(node, ast.Attribute) and node.attr in {"skip", "skipif", "xfail"}
            for node in ast.walk(fn)
        )
        and any(
            isinstance(node, ast.Assert) and not isinstance(node.test, ast.Constant)
            for node in ast.walk(fn)
        )
        for fn in ast.parse(Path(path).read_text()).body
    )


def read_reviews() -> dict[str, dict[str, dict[str, str]]]:
    reviews: dict[str, dict[str, dict[str, str]]] = tomllib.loads(
        Path("docs/duplication.toml").read_text()
    )
    if set(reviews) != {"python", "jscpd"} or not all(
        isinstance(table, dict) for table in reviews.values()
    ):
        raise ValueError("Expected python and jscpd reviews in docs/duplication.toml")
    return reviews


def review_tests() -> list[str]:
    return sorted({entry["test"] for group in read_reviews().values() for entry in group.values()})


def enforce_reviews(section: str, matches: Iterator[Match]) -> None:
    pending = read_reviews()[section]
    errors = []
    count = 0
    for match in matches:
        if match.mandatory:
            errors.append(f"Consolidate at one owner (no exception): {match}")
            continue
        key = match.key()
        entry = pending.pop(key, None)
        if not entry:
            errors.append(f"Unreviewed [{section}.{key}] {match}")
        elif (
            not isinstance(entry, dict)
            or set(entry) != {"reason", "test"}
            or not isinstance(entry["reason"], str)
            or len(entry["reason"].split()) < 8
            or not isinstance(entry["test"], str)
            or not evidence(entry["test"])
        ):
            errors.append(f"Missing distinction or regression test for {key}: {match}")
        else:
            count += 1
    errors.extend(f"Remove stale review: {key}" for key in sorted(pending))
    if errors:
        errors.append(
            "Trace both callers and effects. Share the rule or document distinct responsibilities with a test in docs/duplication.toml."
        )
        raise ValueError("\n".join(errors))
    print(f"DRY ({section}): {count} reviewed distinctions, no unresolved matches.")
