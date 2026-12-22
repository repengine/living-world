"""Durable attempt accounting. A missing observation fails closed."""

import asyncio
import json
import math
import statistics
import tempfile
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from pydantic import Field, ValidationError

from ..domain import Record
from ..persistence import Database
from ..providers import LIMIT, Tokens, Unavailable, codex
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


def run_client(prompt: str, usage: list[Tokens]) -> str:
    async def send(folder: str) -> str:
        async with asyncio.timeout(120):
            return await codex(folder, MODEL, "low", prompt, usage=usage, limits=not prompt)

    with LIMIT, tempfile.TemporaryDirectory() as folder:
        return asyncio.run(send(folder))


def weekly() -> Window:
    meta = json.loads(run_client("", []))["rateLimits"]
    for key in ("primary", "secondary"):
        x = meta.get(key)
        if x and x["windowDurationMins"] == 10080:
            return Window(used=x["usedPercent"], reset=x["resetsAt"])
    raise Unavailable("Weekly allowance unavailable")


def credits(t: Tokens) -> float:
    return (2.5 * (t.input - t.cached) + 0.25 * t.cached + 12.5 * t.output) / 1_000_000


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


def sample_ok(task: Task, answer: Proposal | Ruling) -> bool:
    if isinstance(answer, Ruling):
        return not answer.uncertain or bool(answer.cost and answer.setback)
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

    def one(self, slot: int, c: Case, queued: float, send: Callable[[str, list[Tokens]], str]) -> None:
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
        except ValidationError:
            if not usage:
                raise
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
                        credits(tokens) if tokens else None,
                        answer,
                        slot,
                    ),
                )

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
        for r in rows:
            if r["tokens"]:
                t = Tokens.model_validate_json(r["tokens"])
                r["tokens"] = t.model_dump()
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
            mean_by_task={k: statistics.mean(v) for k, v in by.items()},
        )
        if cost:
            estimates = {
                "day": 4.4,
                "week": 31,
                "month": 132,
                "year": 1605,
                "town_month": 440,
                "250_month": 1100,
                "two_campaigns_minimum": 600,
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
