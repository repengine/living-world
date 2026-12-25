"""Exercise actual clone detection, policy failures and the staged source boundary."""

import ast
import os
import subprocess
from pathlib import Path

import pytest
from duplication import JSCPD, inputs, main, matches, scan
from ownership import Audit, Source, sources
from review import Match, Span, enforce_reviews, python_matches, review_tests

from living_world.domain import accounts, counts


def source(name: str, code: str, layer: str = "simulation") -> Source:
    path = Path(f"src/living_world/{name.replace('.', '/')}.py")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(code)
    return Source(path, ast.parse(code), layer)


def test_shared_counts_preserve_both_key_types_and_the_original_table() -> None:
    assert accounts.increase is counts.increase
    receipts = {9: 4}
    counts.increase(receipts, 9, -1)
    counts.increase(receipts, 3, 7)
    assert receipts == {9: 3, 3: 7}
    supplies = {"grain": 5}
    accounts.increase(supplies, "grain", 3)
    assert supplies == {"grain": 8}


def test_actual_inventory_and_pinned_scanner() -> None:
    index = sources()
    files = set(inputs(index))
    assert {s.path for s in index.values() if s.layer != "reference"} == {
        p for p in files if p.suffix == ".py"
    }
    assert Path("web/src/main.tsx") in files and Path("web/src/types.ts") in files
    assert Path("scripts/community_branches.py") in files
    assert all("node_modules" not in p.parts and "tests" not in p.parts for p in files)
    main([])
    assert review_tests()


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    binary = JSCPD.resolve(strict=True)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("duplication.JSCPD", binary)
    Path("web/src").mkdir(parents=True)
    Path("web/src/app.ts").write_text("export const enabled = true;")
    Path("docs").mkdir()
    Path("docs/duplication.toml").write_text("[python]\n[jscpd]\n")


def test_an_added_file_cannot_copy_an_unchanged_original(project: None) -> None:
    body = "def total(values):\n" + "".join(
        f"    values[{i}] += values[{i + 1}] * {i}\n" for i in range(16)
    )
    index = {"simulation.a": source("simulation.a", body)}
    index["old"] = source("old", body, "reference")
    assert not list(matches(index))
    index["simulation.b"] = source("simulation.b", "# New route\n" + body)
    found = list(matches(index))
    large = next(m for m in found if m.mandatory)
    assert {s.path.name for s in large.sites} == {"a.py", "b.py"}
    Path("docs/duplication.toml").write_text(f"[python]\n[jscpd.{large.key()}]\n")
    with pytest.raises(ValueError, match="no exception"):
        enforce_reviews("jscpd", iter(found))


def test_browser_copies_and_renamed_work_are_checked(project: None) -> None:
    body = (
        "export function total(values: number[]) {\n"
        + "".join(f"  values[{i}] += values[{i + 1}] * {i};\n" for i in range(13))
        + "  return values;\n}\n"
    )
    Path("web/src/app.ts").write_text(body)
    other = Path("web/src/other.ts")
    other.write_text(body.replace("values", "items").replace("total", "calculate"))
    index = {"simulation.a": source("simulation.a", "pass")}
    assert any(m.kind == "similar" for m in matches(index))
    assert any(m.kind == "renamed" for m in scan(inputs(index), "--ignore-identifiers=consistent"))
    other.write_text(body)
    assert any(m.mandatory for m in matches(index))


def test_incomplete_or_suppressed_input_is_an_error(project: None) -> None:
    with pytest.raises(ValueError, match="Missing active"):
        inputs({})
    index = {"simulation.a": source("simulation.a", "# jscpd:ignore-start\npass")}
    with pytest.raises(ValueError, match="suppression"):
        inputs(index)
    with pytest.raises(subprocess.CalledProcessError):
        list(scan([index["simulation.a"].path], "--similarity=0.85"))


def test_renamed_compact_rule_below_token_threshold_needs_resolution(project: None) -> None:
    a = source("simulation.a", "def capacity(limit, used): return max(0, limit - used)")
    b = source("simulation.b", "def free(size, taken): return max(0, size - taken)")
    with pytest.raises(ValueError, match="Unreviewed.*logic"):
        enforce_reviews("python", python_matches({"a": a, "b": b}))
    c = source("simulation.c", "def free(size, taken): return capacity(size, taken)")
    enforce_reviews("python", python_matches({"a": a, "c": c}))


def test_a_review_binds_both_sites_and_a_real_test(project: None) -> None:
    path = Path("web/src/app.ts")
    path.write_text("first\nsecond\n")
    pair = Match("renamed", (Span(path, 1, 1), Span(path, 2, 2)))
    review = f"""[python]
[jscpd.{pair.key()}]
reason = "The observer displays the claim while the ledger checks authority to pay."
test = "tests/test_example.py::test_claim"
"""
    register = Path("docs/duplication.toml")
    register.write_text(review)
    with pytest.raises(ValueError, match="Missing distinction"):
        enforce_reviews("jscpd", iter([pair]))
    Path("tests").mkdir()
    test = Path("tests/test_example.py")
    for code in (
        "def test_claim(): pass",
        "def test_claim(): assert True",
        "@pytest.mark.skip\ndef test_claim(): assert claim()",
    ):
        test.write_text(code)
        with pytest.raises(ValueError, match="Missing distinction"):
            enforce_reviews("jscpd", iter([pair]))
    test.write_text("def test_claim(): assert claim() == 2")
    enforce_reviews("jscpd", iter([pair]))
    with pytest.raises(ValueError, match="Unreviewed"):
        enforce_reviews("jscpd", iter([pair, pair]))
    path.write_text("intro\nfirst\nsecond\n")
    moved = Match("renamed", (Span(path, 3, 3), Span(path, 2, 2)))
    enforce_reviews("jscpd", iter([moved]))
    path.write_text("intro\nfirst\nchanged\n")
    with pytest.raises(ValueError, match="Unreviewed"):
        enforce_reviews("jscpd", iter([moved]))
    with pytest.raises(ValueError, match="stale"):
        enforce_reviews("jscpd", iter([]))
    register.write_text("[wrong]")
    with pytest.raises(ValueError, match="Expected"):
        enforce_reviews("jscpd", iter([]))


@pytest.mark.parametrize(
    "body, violation",
    [
        ("before = w.economy.cash; other = before; other[n] -= 1", "write .cash"),
        ("entries: dict = w.tasks; entries.clear()", "write .tasks"),
        ("bag = goods(w,n); bag.pop(item)", "write .inventory"),
        ("add(goods(w,n), item, 2)", "write .inventory"),
        ("add(table=w.economy.flows, item=item, delta=1)", "write .flows"),
        ("w.economy.consumed[item] = 5", "write .consumed"),
        ("amount = debit(w, n, item, 1)", "domain.lots.take"),
        ("credit(w, n, item, 1)", "domain.lots.put"),
        ("spend(w, n, 5)", "domain.accounts._spend"),
    ],
)
def test_independent_reimplementations_cannot_apply_protected_effects(
    project: None, body: str, violation: str
) -> None:
    index = {
        "domain.lots": source("domain.lots", "", "domain"),
        "domain.counts": source("domain.counts", "", "domain"),
        "domain.accounts": source(
            "domain.accounts", "from .lots import inventory\nfrom .counts import increase", "domain"
        ),
        "simulation.competing": source(
            "simulation.competing",
            f"""
from ..domain.accounts import inventory as goods, increase as add, _spend as spend
from ..domain.lots import take as debit, put as credit
def grant(w, n, item):
    {body}
def preview(w, n, item):
    store = goods(w,n)
    remaining = store.get(item, 0)
    store = store.copy()
    store[item] = remaining + 1
    return store
""",
        ),
    }
    assert set(Audit(index).findings) == {f"simulation.competing.grant -> {violation}"}


def test_command_never_silently_skips_scanning(
    project: None, capsys: pytest.CaptureFixture[str]
) -> None:
    main(["--tests"])
    assert not capsys.readouterr().out.strip()
    with pytest.raises(SystemExit, match="Usage"):
        main(["--skip"])
    with pytest.raises(SystemExit, match="DRY check failed"):
        main([])


def test_hook_checks_the_index_and_preserves_existing_hooks(tmp_path: Path) -> None:
    root = tmp_path / "temporary repository"
    scripts = root / "scripts"
    scripts.mkdir(parents=True)
    for name in ("pre-commit", "install-hooks"):
        (scripts / name).write_bytes((Path("scripts") / name).read_bytes())
    # Isolate Git even when this test is itself invoked by a hook or a linked worktree.
    env = {"PATH": os.environ["PATH"], "HOME": str(tmp_path), "GIT_CONFIG_NOSYSTEM": "1"}

    def run(*args: str) -> int:
        return subprocess.run(args, cwd=root, env=env, check=False).returncode

    assert run("git", "init", "-q") == 0
    hook = root / ".git/hooks/pre-commit"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text("existing hook")
    assert run("sh", "scripts/install-hooks") != 0
    assert hook.read_text() == "existing hook"
    hook.unlink()
    assert run("sh", "scripts/install-hooks") == 0
    assert run("sh", "scripts/install-hooks") == 0
    (root / "Makefile").write_text("verify-commit:\n\tgrep -Fx clean sample\n")
    (root / "web").mkdir()
    (root / "web/package.json").write_text("{}")
    sample = root / "sample"
    sample.write_text("clean")
    assert run("git", "add", ".") == 0
    assert run(str(hook)) != 0  # Missing local tools must block even the initial commit.
    for name in (".venv/bin/python", "web/node_modules/.bin/jscpd"):
        tool = root / name
        tool.parent.mkdir(parents=True)
        tool.touch(mode=0o755)
    assert run(str(hook)) == 0
    sample.write_text("duplicate")
    assert run("git", "add", "sample") == 0
    sample.write_text("clean")
    assert run(str(hook)) != 0
    assert run("git", "add", "sample") == 0
    sample.write_text("duplicate")
    assert run(str(hook)) == 0
    assert sample.read_text() == "duplicate"
    assert run("git", "rm", "--cached", "scripts/pre-commit") == 0
    assert run(str(hook)) != 0
