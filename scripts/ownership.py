"""Check source ownership without importing or executing any game or study code."""

import ast
import re
import sys
from dataclasses import dataclass
from importlib.util import resolve_name
from pathlib import Path

ROOT = Path("src/living_world")
LAYERS = {
    "": set(),
    "domain": {"domain", "mechanics"},
    "mechanics": {"domain"},
    "infrastructure": {"domain", "infrastructure"},
    "simulation": {"simulation", "domain", "mechanics"},
    "settings": {"settings", "simulation", "domain"},
    "application": {"application", "domain", "simulation", "infrastructure"},
    "browser": {"browser", "application", "domain", "simulation", "settings"},
    "research": {
        "research",
        "browser",
        "application",
        "domain",
        "simulation",
        "settings",
        "infrastructure",
    },
    "scripts": {
        "scripts",
        "research",
        "browser",
        "application",
        "domain",
        "simulation",
        "settings",
        "infrastructure",
    },
}
SHARED = {
    "domain": set("DAY ROOT Record Check Rules Invalid Conflict digest content_digest".split()),
    "mechanics": {"attempt", "draw", "outcome", "Source"},
}
HISTORICAL = set(
    """community_reference life_confidence life_models_fit life_models_grounding
life_models_setup life_review life_single_role life_soak live_campaigns living_review living_soak
region_soak soak""".split()
)
TOOLS = {"check", "ownership", "review", "duplication"}
DIRECTORIES = {".", "societies", "societies/region", "societies/living", "societies/life"}


def references(document: str) -> set[Path]:
    remaining = DIRECTORIES.copy()
    paths: set[Path] = set()
    for line in document.splitlines():
        if not line.startswith("|") or line.startswith(("| Directory ", "| --- ")):
            continue
        directory, files, destination, scenario, test, condition = (
            cell.strip() for cell in line.strip("|").split("|")
        )
        if directory not in remaining or not all((files, scenario, condition)):
            raise ValueError(f"Missing or duplicate reference entry: {line}")
        remaining.remove(directory)
        owner = ROOT / destination.replace(".", "/")
        if not (owner.with_suffix(".py").is_file() or (owner / "__init__.py").is_file()):
            raise ValueError(f"Missing destination: {destination}")
        if not re.fullmatch(r"tests/test_\w+\.py", test) or not Path(test).is_file():
            raise ValueError(f"Missing reference test: {test}")
        for name in files.split():
            path = ROOT / directory / f"{name}.py"
            if not name.isidentifier() or path in paths or not path.is_file():
                raise ValueError(f"Duplicate or missing reference: {path}")
            paths.add(path)
    if remaining:
        raise ValueError(f"Missing reference groups: {sorted(remaining)}")
    return paths


def module(path: Path) -> str:
    parts = path.with_suffix("").parts
    return ".".join(parts[:-1] if parts[-1] == "__init__" else parts)


@dataclass
class Source:
    path: Path
    tree: ast.Module
    layer: str


def sources() -> dict[str, Source]:
    old = references(Path("docs/ownership.md").read_text())
    result: dict[str, Source] = {}
    for path in sorted([*Path("src").rglob("*.py"), *Path("scripts").rglob("*.py")]):
        if path.is_relative_to("scripts"):
            if path.stem in TOOLS and path.parent == Path("scripts"):
                continue
            name = module(path)
            layer = "reference" if name.removeprefix("scripts.") in HISTORICAL else "scripts"
        else:
            name = module(path.relative_to(ROOT))
            layer = "reference" if path in old else name.split(".")[0]
            if layer != "reference" and (
                layer not in LAYERS
                or layer == "scripts"
                or (path.parent == ROOT and name not in {"", "mechanics"})
            ):
                raise ValueError(f"Unclassified source: {path}")
        if name in result:
            raise ValueError(f"Ambiguous module: {path}")
        result[name] = Source(path, ast.parse(path.read_text(), str(path)), layer)
    return result


Import = ast.Import | ast.ImportFrom


def imports(node: Import, source: Source) -> dict[str, str]:
    if isinstance(node, ast.Import):
        return {
            a.asname or a.name.split(".")[0]: a.name if a.asname else a.name.split(".")[0]
            for a in node.names
        }
    package = ".".join(source.path.parent.parts[int(source.path.is_relative_to("src")) :])
    owner = resolve_name("." * node.level + (node.module or ""), package)
    return {a.asname or a.name: f"{owner}.{a.name}" for a in node.names}


def internal(raw: str, index: dict[str, Source]) -> str | None:
    head, _, rest = raw.partition(".")
    if head == "living_world":
        return rest
    if head == "scripts":
        return raw
    if f"scripts.{head}" in index:
        return f"scripts.{raw}"
    return None


def split_target(target: str, index: dict[str, Source]) -> tuple[str, str]:
    name = target
    while name and name not in index:
        name = name.rpartition(".")[0]
    return name, target[len(name) :].lstrip(".")


def boundary(layer: str, raw: str, index: dict[str, Source]) -> str:
    if raw.split(".")[0] == "dnd_dm_engine":
        return "older engine"
    if layer == "reference":
        return ""
    if raw.split(".")[0] == "random" and layer != "mechanics":
        return "unowned randomness"
    target = internal(raw, index)
    if target is None:
        return ""
    name, symbol = split_target(target, index)
    if "*" in symbol:
        return "wildcard"
    if not name:
        return "unknown module" if target else ""
    if index[name].layer not in LAYERS[layer]:
        return "forbidden dependency"
    if name in SHARED and symbol and symbol.split(".")[0] not in SHARED[name]:
        return "legacy symbol"
    return ""


@dataclass(frozen=True)
class Owner:
    operation: str
    claim: str
    symbol: str
    callers: str


RULES = "domain.accounts simulation"
DELIVERY = "simulation.clock.deliver"
PUBLICATION = "application.journal.Ledger._write"
OWNERS = (
    Owner("player entry", "17B", "browser.server.create", ""),
    Owner("research entry", "19B", "research.__main__.main", "research.__main__"),
    Owner(
        "publish",
        "19A",
        PUBLICATION,
        "application.journal.Ledger._create application.journal.Ledger._fork application.journal.Ledger.enter application.journal.Ledger.run",
    ),
    Owner("advance", "17D", "simulation.clock.advance", "simulation.play research scripts"),
    Owner(
        "start",
        "10C",
        "simulation.clock.begin",
        "simulation.clock simulation.play research.interventions",
    ),
    Owner(
        "bind", "10C", "simulation.activities.bind", "simulation.clock.begin simulation.activities.bind"
    ),
    Owner(
        "execute", "10C", "simulation.clock._execute", "simulation.clock.begin simulation.clock.advance"
    ),
    Owner("deliver", "10C", DELIVERY, "simulation.clock.begin simulation.clock._execute"),
    Owner("residence", "4E", "simulation.residence.complete", DELIVERY),
    Owner("water collection", "4C", "simulation.water.fetch", DELIVERY),
    Owner(
        "drinking", "4C", "simulation.sources.drink", "simulation.water.fetch simulation.water.perform"
    ),
    Owner(
        "need satisfied",
        "4D",
        "simulation.needs.intake",
        "simulation.water.fetch simulation.water.perform simulation.dining.eat",
    ),
    Owner("meal", "4B", "simulation.dining.eat", "simulation.economy.perform"),
    Owner("meal pickup", "4B", "simulation.relief.pickup", DELIVERY),
    Owner("provisions", "4C", "simulation.procurement.supply", DELIVERY),
    Owner("exchange", "11C", "simulation.exchange.complete", DELIVERY),
    Owner("trade", "11C", "simulation.exchange.trade", DELIVERY),
    Owner(
        "wage",
        "11D",
        "simulation.payroll.wage",
        "simulation.carriage.deliver simulation.carriage.leave simulation.exchange.finish simulation.provision.output",
    ),
    Owner(
        "settle",
        "11D",
        "simulation.payroll.settle",
        "simulation.payroll.collect simulation.procurement.supply",
    ),
    Owner("shift", "10C", "simulation.livelihoods.perform_shift", DELIVERY),
    Owner(
        "reserve",
        "11D",
        "domain.accounts.set_aside",
        "simulation.activities.reserve simulation.occupation.release",
    ),
    Owner("transfer", "11D", "domain.accounts.transfer", RULES + " scripts.community_grain.scenario"),
    Owner("consume", "4A", "domain.accounts.consume", RULES + " scripts.community_grain.scenario"),
    Owner("draw", "14B", "mechanics.draw", "mechanics simulation"),
    Owner("resolve", "14B", "mechanics.attempt", "mechanics simulation"),
)
CALLERS = {owner.symbol: owner.callers for owner in OWNERS} | {
    "application.frames.encode": PUBLICATION,
    "application.frames.verify": "application.frames application.journal",
    "simulation.passage.close": "simulation.clock._arrival simulation.kin.death",
    "simulation.clock.schedule": "simulation.play.command",
    "simulation.replies.identify": (
        "simulation.clock.schedule simulation.clock.begin"
        " simulation.activities.bind simulation.activities.validate"
    ),
    "simulation.clock.travel": "simulation.clock.begin",
    "simulation.exchange.counterpart": "",
    "simulation.outcomes.receipt": "simulation.clock.begin simulation.clock._execute simulation.passage.close simulation.occupation.stop",
    "simulation.occupation.release": "simulation.activities.bind simulation.occupation.stop simulation.clock._execute",
    "simulation.handoffs.give": "simulation.exchange.complete simulation.social._contribute",
    "simulation.handoffs.acknowledge": "simulation.handoffs.give simulation.appeals.act simulation.meals.finish simulation.procurement.supply",
    "simulation.access.credit": "simulation.handoffs.acknowledge",
    "simulation.access.settle": "simulation.provision.settle_meals",
    "simulation.payroll.inherit": "simulation.kin.inherit",
    "simulation.kin.inherit": "simulation.kin._estate",
    "simulation.offices.succession": "simulation.kin.death",
    "simulation.offices.handover": "simulation.offices.elect simulation.politics.hearing",
    "simulation.offices.elect": "simulation.offices.succession simulation.politics.hearing simulation.politics.perform simulation.politics.daily",
    "simulation.payroll.claim": "simulation.economy.daily",
    "simulation.payroll.pay_old_claims": "simulation.economy.daily",
    "simulation.payroll.collect": "simulation.payroll",
    "simulation.payroll._pay": "simulation.payroll",
    "simulation.payroll._credit": "simulation.payroll",
    "simulation.payroll._record": "simulation.payroll",
    "simulation.payroll.commission": "simulation.publicworks.complete",
    "simulation.shifts.accept": "simulation.activities.bind",
    "simulation.cargo.finish": "simulation.livelihoods.perform_shift",
    "simulation.carriage.deliver": DELIVERY,
    "simulation.carriage.leave": "simulation.kin.death",
    "simulation.recovery.elapse": "simulation.clock.advance",
    "simulation.recovery.settle": "simulation.clock._day",
    "simulation.recovery.complete": DELIVERY,
    "simulation.instruction.lesson": DELIVERY,
    "simulation.instruction.request_lesson": DELIVERY,
    "simulation.instruction.reconsider": "simulation.clock._execute",
    "simulation.custody.bequeath": "simulation.kin._estate",
    "simulation.custody.recover": "simulation.custody.deliver",
    "simulation.mandates.founding_terms": "simulation.economy.initialize settings.coast.authorities",
    "simulation.mandates.renew": "simulation.politics.perform",
    "simulation.mandates.revoke": "simulation.politics.perform",
    "simulation.mandates.meals": "simulation.politics.perform",
    "simulation.relief.bind": "simulation.activities._terms",
    "simulation.dining.bind": "simulation.activities._terms",
    "simulation.provision.nourish": "simulation.economy.daily",
    "simulation.provision.settle_meals": "simulation.economy.daily simulation.provision.nourish",
    "simulation.residence._retained": "simulation.residence.complete",
    "simulation.residence._departure": "simulation.residence.complete",
    "simulation.residence.admit": "simulation.residence.complete",
    "simulation.residence._arrival": "simulation.residence.complete simulation.residence.returns",
    "simulation.residence.returns": "simulation.kin.daily simulation.clock.advance",
    "simulation.housing.change_home": "simulation.residence.admit simulation.residence.complete",
    "simulation.housing.register": (
        "simulation.housing.change_home simulation.economy.initialize simulation.kin._birth simulation.play.enter"
    ),
    "simulation.lodging.ask": "simulation.residence.complete",
    "simulation.lodging.decide": "simulation.residence.complete simulation.lodging.ask simulation.lodging.deliver",
    "simulation.proposals.Arrival": (
        "simulation.journeys._select simulation.proposals.Submit.__call__ "
        "simulation.clock.begin simulation.appointments.arrive"
    ),
    "simulation.appointments.arrive": "simulation.clock.begin",
    "simulation.appointments.plan_ahead": "simulation.clock._day",
    "simulation.appointments.reconsider": "simulation.clock.advance",
    "simulation.journeys.relocate": "simulation.clock._execute",
    "simulation.economy.perform": DELIVERY,
    "simulation.social.perform": DELIVERY,
    "simulation.appeals.act": DELIVERY,
    "simulation.politics.perform": DELIVERY,
    "simulation.water.perform": "simulation.economy.perform",
    "simulation.water.handover": "simulation.water.perform simulation.appeals.act",
    "domain.accounts._change": "domain.accounts",
    "domain.accounts._spend": "domain.accounts.transfer domain.accounts.consume",
    # A shipment leaves and arrives separately. Disposal never credits a recipient.
    "domain.lots.take": (
        "domain.accounts.transfer domain.accounts.consume domain.accounts.set_aside "
        "simulation.shipping._depart simulation.preservation.waste"
    ),
    "domain.lots.put": (
        "domain.accounts.transfer domain.accounts.make domain.accounts.endow "
        "domain.accounts.set_aside simulation.arrivals._receipt"
    ),
    "domain.counts.increase": RULES + " domain.lots domain.making domain.resources domain.state",
    "domain.accounts.endow": RULES,
    "domain.accounts.make": RULES,
}
FOUNDING = "domain.accounts simulation.economy.initialize"
STORES = FOUNDING + " simulation.housing.register simulation.custody.deposit simulation.custody.deliver"
WRITERS = {
    "at": "simulation.clock.advance scripts.community_testimony.fixture",
    "orders": (
        "simulation.clock.schedule simulation.clock._start_order"
        " simulation.play.enter simulation.play.command simulation.kin.death"
    ),
    "hearings": "simulation.politics.petition simulation.politics.hearing",
    "tasks": (
        "simulation.clock.begin simulation.clock._execute simulation.clock.advance"
        " simulation.occupation.separate simulation.occupation.stop simulation.activities.resume"
        " simulation.attendance.join simulation.conflict._release simulation.conflict._occupy"
        " simulation.conflict.incident"
    ),
    "travel": "simulation.clock.travel simulation.clock.turn_back simulation.passage.close",
    "occupied": "simulation.activities.reserve simulation.occupation.release",
    "streams": "mechanics.draw",
    "payables": "simulation.payroll",
    "arrears": "simulation.payroll",
    "coins": FOUNDING,
    "treasury": "domain.accounts",
    "inventory": FOUNDING + " domain.lots.take domain.lots.put",
    "flows": "domain.accounts.transfer simulation.making._share",
    "endowed": "domain.accounts.endow",
    "produced": "domain.accounts.make simulation.making._make",
    "consumed": "domain.accounts.consume",
    "cash": STORES,
    # Stock also names the natural resource pool and a projected supply.
    "stock": (
        STORES + " simulation.projects.settle simulation.social._response"
        " simulation.production.renew simulation.sources.withdraw"
        " simulation.livelihoods.Outlook.accept simulation.livelihoods.forecast"
    ),
}
MUTATORS = {
    "append",
    "extend",
    "insert",
    "remove",
    "reverse",
    "sort",
    "__iadd__",
    "__imul__",
    "__ior__",
    "pop",
    "popitem",
    "clear",
    "update",
    "setdefault",
    "__setitem__",
    "__delitem__",
}
FRAME_WRITE = re.compile(
    r'\b(?:insert(?:\s+or\s+\w+)?\s+into|replace\s+into|update|delete\s+from)\s+["\x60\[]?(?:main\.)?frames\b',
    re.I,
)
Definition = ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef


def check_owners(
    index: dict[str, Source], claims: set[str], owners: tuple[Owner, ...] = OWNERS
) -> None:
    operations: set[str] = set()
    permissions: dict[str, str] = {}
    for owner in owners:
        if owner.operation in operations or owner.claim not in claims:
            raise ValueError(f"Duplicate operation or unknown requirement: {owner}")
        if permissions.setdefault(owner.symbol, owner.callers) != owner.callers:
            raise ValueError(f"Conflicting callers for {owner.symbol}")
        operations.add(owner.operation)
        name, symbol = split_target(owner.symbol, index)
        if not name or not symbol or index[name].layer in {"reference", "scripts"}:
            raise ValueError(f"Invalid owner: {owner.symbol}")
        body = index[name].tree.body
        for part in symbol.split("."):
            matches = [n for n in body if isinstance(n, Definition) and n.name == part]
            if len(matches) != 1:
                raise ValueError(f"Missing or duplicate definition: {owner.symbol}")
            body = matches[0].body
        if isinstance(matches[0], ast.ClassDef) or all(
            isinstance(n, (ast.Pass, ast.Raise))
            or isinstance(n, ast.Expr)
            and isinstance(n.value, ast.Constant)
            or isinstance(n, ast.Return)
            and (n.value is None or isinstance(n.value, ast.Constant))
            for n in body
        ):
            raise ValueError(f"Empty owner: {owner.symbol}")


def permitted(caller: str, allowed: str) -> bool:
    return any(caller == p or caller.startswith(p + ".") for p in allowed.split())


def bindings(nodes: list[ast.stmt], source: Source) -> dict[str, str]:
    return {
        alias: name
        for n in nodes
        if isinstance(n, Import)
        for alias, name in imports(n, source).items()
    }


class Audit(ast.NodeVisitor):
    def __init__(self, index: dict[str, Source]) -> None:
        self.submitting = False
        self.index = index
        self.exports = {name: bindings(s.tree.body, s) for name, s in index.items()}
        self.findings: dict[str, list[str]] = {}
        self.graph: dict[str, set[str]] = {name: set() for name in index}
        for self.name, self.source in index.items():
            self.scope = self.name
            self.aliases: dict[str, str] = {}
            self.names = self.exports[self.name].copy()
            self.runtime = True
            if self.source.layer == "reference":
                for node in ast.walk(self.source.tree):
                    if isinstance(node, Import):
                        self.visit_Import(node)
            else:
                self.visit(self.source.tree)

    def report(self, node: ast.expr | ast.stmt, detail: str) -> None:
        self.findings.setdefault(f"{self.scope} -> {detail}", []).append(
            f"{self.source.path}:{node.lineno}"
        )

    def visit_If(self, node: ast.If) -> None:
        if ast.unparse(node.test) in {"TYPE_CHECKING", "typing.TYPE_CHECKING"}:
            runtime = self.runtime
            self.runtime = False
            for stmt in node.body:
                self.visit(stmt)
            self.runtime = runtime
            for stmt in node.orelse:
                self.visit(stmt)
        else:
            self.generic_visit(node)

    def visit_Import(self, node: Import) -> None:
        names = imports(node, self.source)
        self.names.update(names)
        for raw in [a.name for a in node.names] if isinstance(node, ast.Import) else names.values():
            problem = boundary(self.source.layer, raw, self.index)
            if problem:
                self.report(node, f"{problem} {raw}")
            target = internal(raw, self.index)
            if self.runtime and target is not None:
                name, _ = split_target(target, self.index)
                if name:
                    self.graph[self.name].add(name)

    visit_ImportFrom = visit_Import

    def visit_FunctionDef(self, node: Definition) -> None:
        if (
            isinstance(node, ast.ClassDef)
            and node.name in {"World", "Person", "Event", "Command", "Task", "Pursuit"}
            and self.name not in {"domain", "domain.state"}
        ):
            self.report(node, f"duplicate state {node.name}")
        prior = self.submitting
        self.submitting = False
        scope, names, aliases = self.scope, self.names, self.aliases
        self.aliases = aliases.copy()
        self.scope = f"{scope}.{node.name}"
        self.names = names | bindings(node.body, self.source)
        if not isinstance(node, ast.ClassDef):
            if self.source.layer == "simulation":
                if any(arg.arg == "submit" for arg in (*node.args.args, *node.args.posonlyargs)):
                    self.report(node, "positional submit")
                for param, default in zip(node.args.kwonlyargs, node.args.kw_defaults, strict=True):
                    if param.arg == "submit":
                        self.submitting = (
                            isinstance(param.annotation, ast.Name)
                            and self.target(param.annotation) == "simulation.proposals.Submit"
                            and default is None
                        )
                        if not self.submitting:
                            self.report(node, "untyped or optional submit")
            for arg in (*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs):
                self.names.pop(arg.arg, None)
                self.aliases.pop(arg.arg, None)
        self.generic_visit(node)
        self.scope, self.names, self.aliases = scope, names, aliases
        self.submitting = prior

    visit_AsyncFunctionDef = visit_FunctionDef
    visit_ClassDef = visit_FunctionDef

    def target(self, node: ast.expr, *, inspect: bool = True) -> str:
        parts: list[str] = []
        while isinstance(node, ast.Attribute):
            parts.insert(0, node.attr)
            node = node.value
        if not isinstance(node, ast.Name):
            if inspect:
                self.visit(node)
            return ""
        if node.id not in self.names:
            return ".".join([self.name, node.id, *parts])
        raw = self.names[node.id]
        if parts:
            dotted = ".".join([raw, *parts])
            if inspect and not boundary(self.source.layer, raw, self.index):
                issue = boundary(self.source.layer, dotted, self.index)
                if issue:
                    self.report(node, f"{issue} {dotted}")
            raw = dotted
        target = internal(raw, self.index)
        seen: set[str] = set()
        while target and target not in seen:
            seen.add(target)
            name, symbol = split_target(target, self.index)
            first, _, rest = symbol.partition(".")
            exported = self.exports.get(name, {}).get(first)
            if exported is None:
                return target
            raw = exported + ("." + rest if rest else "")
            issue = boundary(self.source.layer, raw, self.index)
            if inspect and issue:
                self.report(node, f"re-export of {raw} through {target}")
            target = internal(raw, self.index)
        return ""

    def field(self, target: ast.expr) -> str:
        while isinstance(target, ast.Subscript):
            target = target.value
        if isinstance(target, ast.Name):
            return self.aliases.get(target.id, "")
        if (
            isinstance(target, ast.Call)
            and self.target(target.func, inspect=False) == "domain.lots.inventory"
        ):
            return "inventory"
        return target.attr if isinstance(target, ast.Attribute) else ""

    def visit_Assign(self, node: ast.Assign | ast.AnnAssign | ast.NamedExpr) -> None:
        # A normal read is legal. Follow the table if a local later writes through it.
        key = self.field(node.value) if node.value else ""
        self.generic_visit(node)
        for target in node.targets if isinstance(node, ast.Assign) else [node.target]:
            if isinstance(target, ast.Name) and key in WRITERS:
                self.aliases[target.id] = key

    visit_AnnAssign = visit_Assign
    visit_NamedExpr = visit_Assign

    def write(self, node: ast.expr, target: ast.expr) -> None:
        if (
            self.scope == "scripts.community_lineage.Evidence.append"
            and ast.unparse(target) == "self.at"
        ):
            return  # Last observed timestamp in a read-only event index.
        key = self.field(target)
        if key in WRITERS and not permitted(self.scope, WRITERS[key]):
            self.report(node, f"write .{key}")

    def visit_Call(self, node: ast.Call) -> None:
        if self.target(node.func, inspect=False) == "domain.counts.increase":
            if node.args:
                self.write(node, node.args[0])
            for arg in node.keywords:
                if arg.arg == "table":
                    self.write(node, arg.value)
        for keyword in node.keywords:
            if keyword.arg != "submit":
                continue
            injected = (
                self.name == "simulation.clock"
                and self.target(keyword.value) == "simulation.clock.begin"
            )
            forwarded = (
                self.submitting and isinstance(keyword.value, ast.Name) and keyword.value.id == "submit"
            )
            if not (injected or forwarded):
                self.report(node, "unowned submission")
        if (
            isinstance(node.func, ast.Name)
            and node.func.id in {"setattr", "delattr"}
            and len(node.args) >= 2
        ):
            key = node.args[1]
            if (
                isinstance(key, ast.Constant)
                and isinstance(key.value, str)
                and key.value in WRITERS
                and not permitted(self.scope, WRITERS[key.value])
            ):
                self.report(node, f"write .{key.value}")
        if isinstance(node.func, ast.Attribute):
            if node.func.attr in MUTATORS:
                self.write(node, node.func.value)
            if node.func.attr == "_write" and not permitted(self.scope, CALLERS[PUBLICATION]):
                self.report(node, PUBLICATION)
        self.generic_visit(node)

    def visit_Constant(self, node: ast.Constant) -> None:
        if isinstance(node.value, str) and FRAME_WRITE.search(node.value) and self.scope != PUBLICATION:
            self.report(node, "write frames")

    def visit_Subscript(self, node: ast.Subscript) -> None:
        if isinstance(node.ctx, (ast.Store, ast.Del)):
            self.write(node, node)
        self.generic_visit(node)

    def visit_Attribute(self, node: ast.Attribute | ast.Name) -> None:
        if isinstance(node.ctx, (ast.Store, ast.Del)):
            if self.submitting and isinstance(node, ast.Name) and node.id == "submit":
                self.report(node, "replaced submit")
            if isinstance(node, ast.Name):
                self.aliases.pop(node.id, None)
            else:
                self.write(node, node)
            self.generic_visit(node)
        else:
            target = self.target(node)
            if target in CALLERS and (
                self.name == "simulation.decisions"
                or self.scope == "simulation.play.parse"
                or not permitted(self.scope, CALLERS[target])
            ):
                self.report(node, target)

    visit_Name = visit_Attribute


# The last ten mixed imports have been separated. No migration exceptions remain.
DEBT: set[str] = set()


def enforce(findings: dict[str, list[str]], expected: set[str], strict: bool) -> None:
    errors = [f"Remove stale exception: {key}" for key in sorted(expected - findings.keys())]
    for key, locations in sorted(findings.items()):
        detail = f"{key} ({', '.join(locations)})"
        if strict or key not in expected or len(locations) != 1:
            errors.append(detail)
    if errors:
        raise ValueError("Ownership violations:\n" + "\n".join(errors))
    print(f"Ownership: {len(findings)} known exceptions. Run make compliance for details.")


def check_entries(makefile: str) -> None:
    for target, entry in (
        ("play", "uvicorn living_world.browser.server:create"),
        ("community", "living_world.research"),
    ):
        if not re.search(rf"^{target}:\n\t@?\$\(P\) -m {re.escape(entry)} ", makefile, re.M):
            raise ValueError(f"Check production entry point: {target}")


def active_files(index: dict[str, Source]) -> list[str]:
    return [str(s.path) for s in index.values() if s.layer not in {"reference", "scripts"}]


if __name__ == "__main__":
    if sys.argv[1:] != ["--files"]:
        raise SystemExit("Usage: ownership.py --files")
    print(",".join(active_files(sources())))
