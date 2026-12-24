"""Durable attempt accounting. A missing observation fails closed."""

import asyncio
import json
import math
import re
import statistics
import tempfile
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from sqlite3 import Row
from typing import Literal

from pydantic import Field, ValidationError

from ..domain import Record
from ..domain.inference import Unavailable
from ..persistence import Database
from ..providers import LIMIT, Tokens, codex
from .archive import reply
from .minds import Task, perspective, thinking
from .model import Memory, Proposal, Ruling, create

MODEL = "gpt-6-luna"
RATE = "Standard 2026-12-22"
SCHEMA = """
CREATE TABLE IF NOT EXISTS observations(seq INTEGER PRIMARY KEY,observed REAL,used INTEGER,reset INTEGER);
CREATE TABLE IF NOT EXISTS samples(slot INTEGER PRIMARY KEY,category TEXT,role TEXT,batch INTEGER,
 model TEXT,effort TEXT,status TEXT,queued REAL,elapsed REAL,tokens TEXT,credits REAL,answer TEXT);
"""


class Window(Record):
    used: int = Field(ge=0, le=100)
    reset: int = Field(gt=0)


def run_client(prompt: str, usage: list[Tokens], model: str = MODEL, effort: str = "low") -> str:
    async def send(folder: str) -> str:
        async with asyncio.timeout(120):
            return await codex(folder, model, effort, prompt, usage=usage, limits=not prompt)

    with LIMIT, tempfile.TemporaryDirectory() as folder:
        return asyncio.run(send(folder))


def weekly() -> Window:
    meta = json.loads(run_client("", []))["rateLimits"]
    for key in ("primary", "secondary"):
        x = meta.get(key)
        if x and x["windowDurationMins"] == 10080:
            return Window(used=x["usedPercent"], reset=x["resetsAt"])
    raise Unavailable("Weekly allowance unavailable")


def credits(t: Tokens, model: str = MODEL) -> float:
    rate, cache, output = {MODEL: (2.5, 0.25, 12.5), "gpt-6.2-sol": (50.0, 2.5, 250.0)}[model]
    return (rate * (t.input - t.cached) + cache * t.cached + output * t.output) / 1_000_000


class Case(Record):
    category: str
    task: Task
    compact: bool = True


def cases() -> list[Case]:
    w = create()
    people = list(w.people)
    tests = []
    for i in range(8):
        tests.append(
            Case(
                category="compact" if i % 2 else "schema",
                task=thinking(w, people[i // 2]),
                compact=bool(i % 2),
            )
        )
    for i, n in enumerate(people[:10]):
        w.people[n].recent = [
            Memory(
                at=j, event=j, source="Ada", kind="report", text=f"Delivery {j + 1} remains uncertain."
            )
            for j in range(i)
        ]
        tests.append(Case(category="planning", task=thinking(w, n)))
    for n in people[8:14]:
        peer = next(iter(w.people[n].ties))
        tests.append(
            Case(
                category="conversation",
                task=thinking(
                    w, n, f"{peer} asks for help before winter. Reply directly via speech and target."
                ),
            )
        )
    for title, body in list(w.groups.items())[:4]:
        tests.append(
            Case(
                category="institution",
                task=Task(
                    role="Faction",
                    actor=title,
                    view=body.model_dump_json(),
                    question="Propose a policy within this mandate.",
                ),
            )
        )
    for i, n in enumerate(people[:6]):
        tests.append(
            Case(
                category="referee",
                task=Task(
                    role="Adjudicator",
                    actor=n,
                    view=perspective(w, n),
                    question="Attempt a difficult crossing in a storm, with risk of lost equipment."
                    if i % 2
                    else "Hang a chalk sign on my door.",
                ),
            )
        )
    for n in people[-6:]:
        tests.append(Case(category="concurrent", task=thinking(w, n)))
    return tests


def resolved_stakes(r: Ruling) -> bool:
    if not r.uncertain:
        return True
    lines = [x.strip().lower() for x in (r.ordinary, r.cost, r.setback)]
    return len(set(lines)) == 3 and all(
        x and not re.search(r"\b(may|might|could|unresolved|attempts|possibly)\b", x) for x in lines
    )


def sample_ok(task: Task, answer: Proposal | Ruling) -> bool:
    if isinstance(answer, Ruling):
        return resolved_stakes(answer)
    if "Reply directly" in task.question:
        return bool(answer.target and answer.speech)
    return bool(answer.intent.strip())


class Meter(Database):
    def __init__(self, root: Path) -> None:
        super().__init__(root / "societies", "pilot.sqlite3", SCHEMA)

    def observe(self, read: Callable[[], Window]) -> bool:
        x = read()
        with self.connect() as db:
            db.execute(
                "INSERT INTO observations(observed,used,reset) VALUES(?,?,?)",
                (time.time(), x.used, x.reset),
            )
            first = db.execute("SELECT * FROM observations ORDER BY seq LIMIT 1").fetchone()
            return not db.execute(
                "SELECT 1 FROM observations WHERE used!=? OR reset!=? OR used>=99 OR reset<=observed",
                (first["used"], first["reset"]),
            ).fetchone()

    def one(
        self,
        slot: int,
        c: Case,
        queued: float,
        send: Callable[[str, list[Tokens]], str],
        model: str = MODEL,
        diagnostics: list[str] | None = None,
    ) -> Proposal | Ruling | None:
        usage: list[Tokens] = []
        start = time.monotonic()
        status = "unknown"
        answer = ""
        try:
            raw = send(c.task.prompt(c.compact), usage)
            if not usage:
                raise Unavailable("Missing usage")
            status = "rejected"
            result = reply(c.task, raw)
            if sample_ok(c.task, result):
                answer = result.model_dump_json(exclude_defaults=True)
                status = "ok"
                return result
        except ValidationError as exc:
            if not usage:
                raise
            if diagnostics is not None:
                for err in exc.errors(include_url=False, include_input=False, include_context=False)[
                    :4
                ]:
                    field = str(err["loc"][0]) if err["loc"] else "object"
                    diagnostics.append(
                        (
                            field
                            if field in Proposal.model_fields
                            or field in {"act", "response", "evidence", "import_units", "deal"}
                            else "field"
                        )
                        + " "
                        + err["type"]
                    )
        finally:
            tokens = usage[-1] if usage else None
            with self.connect() as db:
                db.execute(
                    "UPDATE samples SET status=?,queued=?,elapsed=?,tokens=?,credits=?,answer=? WHERE slot=?",
                    (
                        status,
                        start - queued,
                        time.monotonic() - start,
                        tokens.model_dump_json() if tokens else None,
                        credits(tokens, model) if tokens else None,
                        answer,
                        slot,
                    ),
                )

        return None

    def benchmark(
        self,
        *,
        send: Callable[[str, list[Tokens]], str] = run_client,
        read: Callable[[], Window] = weekly,
    ) -> dict[str, object]:
        suite = cases()
        with self.writer("pilot"):
            with self.connect() as db:
                if db.execute(
                    "SELECT 1 FROM samples WHERE status NOT IN ('ok','rejected') OR tokens IS NULL"
                ).fetchone():
                    raise Unavailable("Unaccounted attempt. Review before continuing.")
                count = int(db.execute("SELECT COUNT(*) FROM samples").fetchone()[0])
            while self.observe(read) and count < min(40, len(suite)):
                size = 2 if count == 34 else 4 if count == 36 else 1
                batch = list(enumerate(suite[count : min(count + size, 40)], count))
                with self.connect() as db:
                    db.executemany(
                        "INSERT INTO samples(slot,category,role,batch,model,effort,status) VALUES(?,?,?,?,?,?,'reserved')",
                        [(i, c.category, c.task.role, size, MODEL, "low") for i, c in batch],
                    )
                with ThreadPoolExecutor(size) as pool:
                    jobs = [pool.submit(self.one, i, c, time.monotonic(), send) for i, c in batch]
                    for job in jobs:
                        job.result()
                count += len(batch)
        return self.report()

    def report(self) -> dict[str, object]:
        with self.connect() as db:
            rows = [
                dict(r)
                for r in db.execute(
                    "SELECT slot,category,role,batch,model,effort,status,queued,elapsed,tokens,credits FROM samples ORDER BY slot"
                )
            ]
            windows = [dict(r) for r in db.execute("SELECT * FROM observations ORDER BY seq")]
        times = []
        sizes = []
        cost = []
        by: dict[str, list[float]] = {}
        ok = 0
        incoming = cached = outgoing = reasoning = 0
        for r in rows:
            if r["tokens"]:
                t = Tokens.model_validate_json(r["tokens"])
                r["tokens"] = t.model_dump()
                incoming += t.input
                cached += t.cached
                outgoing += t.output
                reasoning += t.reasoning
                times.append(r["elapsed"])
                sizes.append(t.input + t.output)
                cost.append(r["credits"])
                by.setdefault(r["category"], []).append(r["credits"])
                ok += int(r["status"] == "ok")
        summary: dict[str, object] = dict(
            rate=RATE,
            attempts=len(rows),
            accepted=ok,
            observations=windows,
            samples=rows,
            credits=sum(cost),
            totals=dict(input=incoming, cached=cached, output=outgoing, reasoning=reasoning),
            unknown=sum(not r["tokens"] for r in rows),
            accepted_credits=sum(r["credits"] or 0 for r in rows if r["status"] == "ok"),
            rejected_credits=sum(r["credits"] or 0 for r in rows if r["status"] != "ok"),
            mean_by_task={k: statistics.mean(v) for k, v in by.items()},
        )
        if cost:
            estimates = {
                "day": 4.4,
                "week": 31,
                "month": 132,
                "year_low_activity": 1605,
                "year_weekly_plans_plus_referee": 3650,
                "year_daily_plans_plus_referee": 22200,
                "town_year": 5350,
                "250_year": 13375,
                "town_month": 440,
                "250_month": 1100,
                "two_campaigns_at_three_calls_per_turn": 600,
            }
            summary.update(
                median_tokens=statistics.median(sizes),
                p95_tokens=sorted(sizes)[math.ceil(0.95 * len(sizes)) - 1],
                median_time=statistics.median(times),
                p95_time=sorted(times)[math.ceil(0.95 * len(times)) - 1],
                accepted_per_1k=1000 * ok / sum(sizes),
                projections={
                    k: [round(x * n, 3) for x in (min(cost), statistics.mean(cost), max(cost))]
                    for k, n in estimates.items()
                },
            )
        return summary


class Allocation(Record):
    """No default authorization. The trial file is supplied after joint review."""

    reviewed: Literal[True]
    name: str = Field(pattern=r"^[a-z0-9-]{1,48}$")
    requests: int = Field(gt=0)
    weekly_points: int = Field(gt=0, lt=99)
    routes: dict[str, Literal["gpt-6-luna", "gpt-6.2-sol"]]


class Trial(Meter):
    """Shared allocation across resumes and branches, including rejected requests."""

    def __init__(self, root: Path, allocation: Allocation) -> None:
        Database.__init__(self, root / "societies", f"run-{allocation.name}.sqlite3", SCHEMA)
        self.allocation = allocation
        with self.connect() as db:
            db.execute("CREATE TABLE IF NOT EXISTS approval(id INTEGER PRIMARY KEY,record TEXT)")
            db.execute("INSERT OR IGNORE INTO approval VALUES(1,?)", (allocation.model_dump_json(),))
            if (
                Allocation.model_validate_json(db.execute("SELECT record FROM approval").fetchone()[0])
                != allocation
            ):
                raise Unavailable("Changed allocation")

    def same_window(self, history: list[Row]) -> bool:
        return all(x["reset"] == history[0]["reset"] for x in history)

    def __call__(self, t: Task) -> Proposal | Ruling:
        model = self.allocation.routes.get(t.role)
        if not model:
            raise Unavailable("Role requires an explicit subscription model")
        issues: list[str] = []
        for attempt_no in range(3):
            queued = time.monotonic()
            x = weekly()
            with self.connect() as db:
                db.execute("BEGIN IMMEDIATE")
                db.execute(
                    "INSERT INTO observations(observed,used,reset) VALUES(?,?,?)",
                    (time.time(), x.used, x.reset),
                )
                history = db.execute(
                    "SELECT used,reset,observed FROM observations ORDER BY seq"
                ).fetchall()
                baseline = history[0]
                stop = any(
                    r["used"] >= min(99, baseline["used"] + self.allocation.weekly_points)
                    or r["used"] < baseline["used"]
                    or min(r["reset"], baseline["reset"]) <= r["observed"]
                    for r in history
                ) or not self.same_window(history)
                slot = int(db.execute("SELECT COUNT(*) FROM samples").fetchone()[0])
                blocked = db.execute("SELECT 1 FROM samples WHERE status='unknown'").fetchone()
                if not stop and not blocked and slot < self.allocation.requests:
                    db.execute(
                        "INSERT INTO samples(slot,category,role,batch,model,effort,status) VALUES(?,?,?,?,?,?,'reserved')",
                        (slot, ["first", "repair", "fresh"][attempt_no], t.role, 1, model, "low"),
                    )
            if stop or blocked or slot >= self.allocation.requests:
                raise Unavailable("Paused for budget or telemetry review")
            task = (
                t
                if not attempt_no
                else t.model_copy(
                    update={
                        "question": t.question
                        + " Return only valid schema fields. Check required fields and bounds. Previous format errors: "
                        + ", ".join(issues)
                    }
                )
            )
            issues.clear()
            r = self.one(
                slot,
                Case(category=t.role, task=task, compact=attempt_no == 0),
                queued,
                lambda prompt, usage: run_client(prompt, usage, model),
                model,
                issues,
            )
            if issues:
                with self.connect() as db:
                    db.execute(
                        "CREATE TABLE IF NOT EXISTS format_errors(slot INTEGER PRIMARY KEY,issues TEXT)"
                    )
                    db.execute("INSERT INTO format_errors VALUES(?,?)", (slot, json.dumps(issues)))
            if r:
                return r
        raise Unavailable("Invalid proposal after correction. Pending review.")
