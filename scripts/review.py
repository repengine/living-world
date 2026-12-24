"""Advisory candidates for source review. Similarity alone never rejects a change."""

import ast
from collections import defaultdict
from collections.abc import Iterator
from itertools import combinations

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


def review(index: dict[str, Source], graph: dict[str, set[str]]) -> list[str]:
    active = active_graph(index, graph)
    warnings = cycles(active)
    copies: dict[str, dict[tuple[str, int], int]] = defaultdict(dict)
    records: dict[str, set[str]] = {}
    for name in sorted(active):
        for node in ast.walk(index[name].tree):
            if isinstance(node, ast.ClassDef) and any(
                ast.unparse(base).split(".")[-1] in {"Record", "BaseModel"} for base in node.bases
            ):
                records[f"{name}.{node.name}"] = {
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
            for window in blocks(node):
                if window[-1].end_lineno and window[-1].end_lineno - window[0].lineno >= 3:
                    match = copies[normalized(window, local)]
                    if all(
                        other != name or end < window[0].lineno for (other, _), end in match.items()
                    ):
                        match[name, window[0].lineno] = window[-1].end_lineno
    for group in copies.values():
        if len(group) > 1:
            warnings.append("similar code: " + ", ".join(f"{m}:{n}" for m, n in sorted(group)))
    for a, b in combinations(records, 2):
        overlap = records[a] & records[b]
        if len(overlap) >= 4 and len(overlap) >= 0.8 * min(len(records[a]), len(records[b])):
            warnings.append(f"similar records: {a}, {b} ({len(overlap)} fields)")
    return warnings
