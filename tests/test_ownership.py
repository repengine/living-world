"""Exercise the guardrails against small trees independent of the actual exceptions."""

import ast
from pathlib import Path

import pytest
from ownership import (
    DEBT,
    ROOT,
    Audit,
    Owner,
    Source,
    active_files,
    check_entries,
    check_owners,
    enforce,
    references,
    sources,
)
from review import active_graph, cycles, python_matches


def tree(**files: str) -> dict[str, Source]:
    result = {}
    for name, code in files.items():
        layer = name.split(".")[0]
        path = ROOT / (name.replace(".", "/") + ".py")
        if layer == "scripts":
            path = path.relative_to(ROOT)
        if layer in {"campaign", "providers", "game", "institutions", "societies", "persistence"}:
            layer = "reference"
        result[name] = Source(path, ast.parse(code), layer)
    return result


@pytest.mark.parametrize(
    "code",
    [
        "import living_world.research.browser",
        "from .. import game",
        "from ..campaign import World",
        "def leak():\n from ..institutions import civic as decide",
        "import living_world as lw\nlw.persistence.Store()",
        "from living_world import domain as d\nd.World()",
        "from ..domain import World as State",
        "from ..domain import *",
        "from ..providers import codex",
        "from living_world.mechanics import resolve",
        "import dnd_dm_engine.v3",
        "import community_audit",
        "import living_world.unknown",
        "import random",
    ],
)
def test_player_boundaries(code: str) -> None:
    index = tree(
        **{
            "browser.view": code,
            "research.browser": "",
            "scripts.community_audit": "",
            "game": "",
            "campaign": "",
            "institutions": "",
            "domain": "",
            "providers": "",
            "mechanics": "",
            "persistence": "",
        }
    )
    assert any(
        key.startswith("browser.view ->") or key.startswith("browser.view.leak ->")
        for key in Audit(index).findings
    )


def test_transitive_import_and_earlier_runtime_isolation() -> None:
    index = tree(
        **{
            "browser.view": "from ..application import proxy",
            "application.proxy": "from ..game import play as start",
            "game": "import dnd_dm_engine",
            "scripts.study": "from living_world.societies import engine",
            "societies": "",
        }
    )
    assert set(Audit(index).findings) == {
        "application.proxy -> forbidden dependency living_world.game.play",
        "scripts.study -> forbidden dependency living_world.societies.engine",
        "game -> older engine dnd_dm_engine",
    }


def test_owner_requires_a_unique_concrete_definition_and_real_claim() -> None:
    owner = Owner("publish", "19A", "application.history.Book.save", "application.history")
    index = tree(**{"application.history": "class Book:\n def save(self): write()"})
    check_owners(index, {"19A"}, (owner,))
    for claims, owners in [({"19B"}, (owner,)), ({"19A"}, (owner, owner))]:
        with pytest.raises(ValueError, match="Duplicate operation or unknown"):
            check_owners(index, claims, owners)
    for code in [
        "",
        "class Book: pass",
        "class Book:\n def save(self): ...",
        "class Book:\n def save(self): publish()\n def save(self): publish()",
    ]:
        with pytest.raises(ValueError, match="owner|definition"):
            check_owners(tree(**{"application.history": code}), {"19A"}, (owner,))


def test_protected_references_resolve_local_aliases_and_exports() -> None:
    index = tree(
        **{
            "domain.accounts": "",
            "simulation.economy": "from ..domain.accounts import transfer as move",
            "simulation.clock": "",
            "simulation.exchange": "",
            "simulation.helper": "def act():\n from .clock import _execute as go\n go()",
            "research.control": """
from ..simulation.economy import move as pay
from ..simulation import exchange as x
def bad():
    pay()
    schedule(x.complete)
def unrelated(pay):
    pay()
""",
        }
    )
    assert set(Audit(index).findings) == {
        "simulation.helper.act -> simulation.clock._execute",
        "research.control.bad -> domain.accounts.transfer",
        "research.control.bad -> simulation.exchange.complete",
    }


@pytest.mark.parametrize(
    "code, detail",
    [
        ("w.at += 1", "write .at"),
        ("w.tasks.pop(n)", "write .tasks"),
        ("w.orders.append(t)", "write .orders"),
        ("w.civic.hearings.clear()", "write .hearings"),
        ("w.orders.extend([t])", "write .orders"),
        ("w.orders.insert(0, t)", "write .orders"),
        ("w.civic.hearings.remove(case)", "write .hearings"),
        ("w.people[n].inventory.update(items)", "write .inventory"),
        ("del w.travel[n]", "write .travel"),
        ("w.economy.stock[name][item] -= 1", "write .stock"),
        ("w.streams[k] = 2", "write .streams"),
        ("setattr(w, 'coins', 5)", "write .coins"),
        ("ledger._write()", "Ledger._write"),
        ("db.execute('INSERT OR REPLACE INTO frames VALUES(?)')", "write frames"),
        ("db.execute('delete from frames')", "write frames"),
        ("class World(Record): pass", "duplicate state World"),
    ],
)
def test_reject_unauthorized_changes(code: str, detail: str) -> None:
    audit = Audit(tree(**{"scripts.study": code}))
    assert any(key.endswith(detail) for key in audit.findings)


def test_authorized_writes_read_only_queries_and_local_names() -> None:
    index = tree(
        **{
            "domain": "",
            "domain.accounts": "def transfer(w): w.people[n].coins += 1",
            "simulation.clock": "def advance(w): w.at = 10",
            "simulation.water": "def deliver(w): pass",
            "application.journal": "class Ledger:\n def _write(self): db.execute('INSERT INTO frames VALUES(?)')",
            "browser": "",
            "research.study": """
from .. import browser
from ..domain import DAY
from ..simulation.water import deliver
deliver(w)
print(w.at, w.tasks[n], w.people[n].inventory.get(k), db.execute('SELECT * FROM frames'))
""",
        }
    )
    assert not Audit(index).findings


def test_exceptions_expire_and_cannot_mask_another_occurrence() -> None:
    known = {"one": ["a.py:1"]}
    enforce(known, {"one"}, False)
    with pytest.raises(ValueError, match="a.py:1"):
        enforce(known, {"one"}, True)
    with pytest.raises(ValueError, match="stale"):
        enforce({}, {"one"}, False)
    with pytest.raises(ValueError, match="a.py:2"):
        enforce({"one": ["a.py:1", "a.py:2"]}, {"one"}, False)
    with pytest.raises(ValueError, match="other"):
        enforce({"other": ["a.py:2"]}, set(), False)


def test_active_dependency_graph_stays_acyclic() -> None:
    index = sources()
    assert cycles(active_graph(index, Audit(index).graph)) == []


def test_inventory_and_consolidated_coverage_use_the_same_files() -> None:
    assert not DEBT
    index = sources()
    earlier = references(Path("docs/ownership.md").read_text())
    files = set(active_files(index))
    assert {ROOT / "campaign.py", ROOT / "providers.py"} <= earlier
    assert index["providers"].layer == index["campaign"].layer == "reference"
    assert {
        str(ROOT / name)
        for name in (
            "domain/__init__.py",
            "domain/inference.py",
            "mechanics.py",
            "application/answers.py",
            "infrastructure/inference.py",
            "simulation/decisions.py",
        )
    } <= files
    assert files == {str(p) for p in ROOT.rglob("*.py") if p not in earlier}
    with pytest.raises(ValueError, match="entry point"):
        check_entries(Path("Makefile").read_text().replace("browser.server:create", "api:app"))


@pytest.mark.parametrize(
    "before,after",
    [
        ("api campaign_clock", "api api"),
        ("tests/test_play.py", "tests/test_unknown.py"),
        ("application.journal", "application.missing"),
        ("| societies |", "| . |"),
    ],
)
def test_retirement_needs_a_current_inventory(before: str, after: str) -> None:
    with pytest.raises(ValueError):
        references(Path("docs/ownership.md").read_text().replace(before, after))


def test_unclassified_files_fail_closed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    Path("docs").mkdir()
    Path("docs/ownership.md").touch()
    with pytest.raises(ValueError, match="Missing reference groups"):
        sources()
    monkeypatch.setattr("ownership.references", lambda _: set())
    ROOT.mkdir(parents=True)
    (ROOT / "shadow.py").touch()
    with pytest.raises(ValueError, match="Unclassified"):
        sources()


def test_review_finds_renamed_blocks_fields_and_cycles() -> None:
    code = """
class Group(Record):
    a: int
    b: str
    c: int
    d: str
def create(amount):
    total = amount + 1
    charge(total)
    record(total)
    return total
"""
    index = tree(
        **{
            "simulation.a": "from . import b\n" + code,
            "simulation.b": "from . import a\n"
            + code.replace("create", "other")
            .replace("amount", "size")
            .replace("total", "count")
            .replace("    count =", "    log()\n    count ="),
            "simulation.c": "if TYPE_CHECKING:\n from . import a",
            "game": code,
        }
    )
    audit = Audit(index)
    assert not audit.findings and not audit.graph["simulation.c"]
    assert cycles(active_graph(index, audit.graph))
    assert cycles(active_graph(index, audit.graph)) == ["import cycle (2): simulation.a, simulation.b"]
    notes = list(python_matches(index))
    assert [note.kind for note in notes] == ["logic", "records"]
    assert all("game" not in str(note) for note in notes)


def test_provider_transport_cannot_be_laundered_through_a_shared_module() -> None:
    index = tree(
        **{
            "providers": "",
            "simulation.decisions": "from ..providers import Unavailable",
            "browser.view": "from ..simulation.decisions import Unavailable as error\nraise error()",
        }
    )
    audit = Audit(index)
    assert (
        "browser.view -> re-export of living_world.providers.Unavailable through simulation.decisions.Unavailable"
        in audit.findings
    )


def test_scope_restricts_writers_and_rule_callers_within_simulation() -> None:
    index = tree(
        **{
            "domain.accounts": "",
            "simulation.clock": "def sneak(): w.tasks.clear()",
            "simulation.play": "from ..domain.accounts import transfer\ndef parse(): transfer(w)",
            "simulation.decisions": "from ..domain.accounts import transfer\ndef plan(): transfer(w)",
        }
    )
    assert set(Audit(index).findings) == {
        "simulation.clock.sneak -> write .tasks",
        "simulation.play.parse -> domain.accounts.transfer",
        "simulation.decisions.plan -> domain.accounts.transfer",
    }


def test_review_reports_repeated_nested_work_and_ignores_overlapping_windows() -> None:
    index = tree(
        **{
            "scripts.study": """
def read(flag):
    a = Counter()
    b = Counter()
    c = Counter()
    d = Counter()
    e = Counter()
    if flag:
        with open(path) as f:
            data = f.read()
            record(data)
            use(data)
    else:
        with open(path) as g:
            value = g.read()
            record(value)
            use(value)
"""
        }
    )
    assert [str(note) for note in python_matches(index)] == [
        "logic: scripts/study.py:9-12, scripts/study.py:14-17"
    ]


@pytest.mark.parametrize(
    "source,symbol",
    [
        ("clock", "schedule"),
        ("replies", "identify"),
        ("appeals", "act"),
        ("politics", "perform"),
        ("economy", "perform"),
        ("social", "perform"),
        ("water", "fetch"),
        ("sources", "drink"),
        ("needs", "intake"),
        ("water", "perform"),
        ("water", "handover"),
        ("shifts", "accept"),
        ("carriage", "deliver"),
        ("carriage", "leave"),
        ("cargo", "finish"),
        ("custody", "recover"),
        ("custody", "bequeath"),
        ("recovery", "elapse"),
        ("recovery", "settle"),
        ("recovery", "complete"),
        ("instruction", "lesson"),
        ("instruction", "reconsider"),
        ("instruction", "request_lesson"),
        ("handoffs", "give"),
        ("handoffs", "acknowledge"),
        ("access", "credit"),
        ("access", "settle"),
        ("kin", "inherit"),
        ("offices", "handover"),
        ("offices", "elect"),
        ("offices", "succession"),
        ("mandates", "founding_terms"),
        ("mandates", "renew"),
        ("mandates", "revoke"),
        ("mandates", "meals"),
        ("relief", "bind"),
        ("relief", "pickup"),
        ("dining", "bind"),
        ("dining", "eat"),
        ("procurement", "supply"),
        ("provision", "nourish"),
        ("provision", "settle_meals"),
        ("residence", "complete"),
        ("residence", "admit"),
        ("residence", "_arrival"),
        ("lodging", "ask"),
        ("housing", "change_home"),
        ("payroll", "wage"),
        ("payroll", "claim"),
        ("payroll", "collect"),
        ("payroll", "settle"),
        ("payroll", "commission"),
        ("exchange", "complete"),
        ("exchange", "trade"),
        ("livelihoods", "perform_shift"),
    ],
)
def test_routine_must_schedule_instead_of_applying_a_completion(source: str, symbol: str) -> None:
    index = tree(
        **{
            "simulation." + source: "",
            "simulation.routine": f"from .{source} import {symbol} as bypass\ndef run(w,t): bypass(w,t)",
        }
    )
    assert set(Audit(index).findings) == {f"simulation.routine.run -> simulation.{source}.{symbol}"}


def test_policy_can_only_forward_the_required_start_capability() -> None:
    index = tree(
        **{
            "simulation.proposals": "class Submit: pass",
            "simulation.clock": "def begin(): ...\ndef advance(): policy(submit=begin)",
            "simulation.policy": """
from .proposals import Submit
from .clock import begin
def review(*, submit: Submit):
    check(submit=submit)
    submit(w, task)
def evade(*, submit: Submit):
    submit=some_other_handler
    check(submit=some_other_handler)
    begin(w, task)
def optional(*, submit: Submit=alternative):
    check(submit=submit)
def positional(submit): pass
def instance(*,submit):
    check(submit=submit)
""",
            "research.helper": "def launch(): do(submit=pretend)",
        }
    )
    assert set(Audit(index).findings) == {
        "simulation.policy.evade -> replaced submit",
        "simulation.policy.evade -> unowned submission",
        "simulation.policy.evade -> simulation.clock.begin",
        "simulation.policy.optional -> untyped or optional submit",
        "simulation.policy.optional -> unowned submission",
        "simulation.policy.instance -> untyped or optional submit",
        "simulation.policy.positional -> positional submit",
        "simulation.policy.instance -> unowned submission",
        "research.helper.launch -> unowned submission",
    }


def test_crossing_release_and_occupation_are_closed_only_by_their_owners() -> None:
    index = tree(
        **{
            "simulation.passage": "def close(): ...",
            "simulation.clock": "def travel(): ...",
            "simulation.occupation": "def release(): ...",
            "simulation.outcomes": "def receipt(): ...",
            "simulation.kin": """
from . import passage, clock, occupation, outcomes
def death(): passage.close()
def depart():
    clock.travel()
    passage.close()
    occupation.release()
    outcomes.receipt()
""",
            "simulation.activities": "def bind():\n from .occupation import release\n release()",
        }
    )
    assert set(Audit(index).findings) == {
        "simulation.kin.depart -> simulation." + target
        for target in ("clock.travel", "passage.close", "occupation.release", "outcomes.receipt")
    }


def test_a_policy_cannot_fabricate_an_arrival_or_run_the_arrival_review() -> None:
    index = tree(
        **{
            "simulation.proposals": "class Arrival: pass",
            "simulation.appointments": "def arrive(): ...",
            "simulation.routine": """
from .proposals import Arrival
from .appointments import arrive
def evade():
    trip = Arrival()
    arrive(trip)
""",
        }
    )
    assert set(Audit(index).findings) == {
        "simulation.routine.evade -> simulation.proposals.Arrival",
        "simulation.routine.evade -> simulation.appointments.arrive",
    }


def test_an_adoption_or_emergency_appointment_cannot_admit_a_person_directly() -> None:
    findings = Audit(
        tree(
            **{
                "simulation.housing": "def change_home(): ...",
                "simulation.kin": "from .housing import change_home\ndef join(): change_home()\ndef _guardian(): change_home()",
                "simulation.residence": "from .housing import change_home\ndef admit(): change_home()",
            }
        )
    ).findings
    assert set(findings) == {
        "simulation.kin.join -> simulation.housing.change_home",
        "simulation.kin._guardian -> simulation.housing.change_home",
    }
