"""One subscription day, never a synthetic continuation of a live history."""

import json
from collections import Counter
from pathlib import Path
from sqlite3 import Row

from ...domain import Invalid
from ..meter import Allocation
from ..region.trial import Repeat, run_day
from .engine import Ledger
from .world import opening

LINE = "greyhaven-alderwick-c20"
LIMIT = Allocation(
    reviewed=True,
    name=LINE,
    requests=150,
    weekly_points=2,
    routes={"Character": "gpt-6-luna", "Adjudicator": "gpt-6-luna", "Reflection": "gpt-6-luna"},
)


def reconcile(a: Ledger, runner: Repeat) -> None:
    def identity(key: str, answer: str) -> tuple[str, str, str]:
        actor, role, _ = json.loads(key)
        return actor, role, answer

    with a.connect() as db:
        accepted = Counter(
            identity(k, v)
            for row in db.execute("SELECT replies FROM frames WHERE line=?", (LINE,))
            for k, v in json.loads(row[0]).items()
        )
        accepted.update(
            identity(*x) for x in db.execute("SELECT key,response FROM work WHERE line=?", (LINE,))
        )
    with runner.connect() as db:
        samples = Counter(
            tuple(x)
            for x in db.execute(
                "SELECT actor,role,answer FROM samples LEFT JOIN audit USING(slot) WHERE status='ok'"
            )
        )
    if accepted != samples:
        raise Invalid("Unreconciled live decisions. Stop for review.")


class DayTrial(Repeat):
    """Always pause on a different deadline. Recheck isolated rounding on explicit resume."""

    def same_window(self, history: list[Row]) -> bool:
        original = history[0]["reset"]
        for i, r in enumerate(history):
            if i and r["used"] < history[i - 1]["used"]:
                return False
            if r["reset"] == original:
                continue
            # No dispatch on an outlier. Both the exit observation and a later
            # fresh reading must independently return to the original deadline.
            if (
                abs(r["reset"] - original) != 1
                or i + 2 >= len(history)
                or r["observed"] >= original - 1
            ):
                return False
            if any(
                x["reset"] != original or x["used"] != r["used"]
                for x in (history[i - 1], history[i + 1], history[i + 2])
            ):
                return False
        return True


def trial(root: Path) -> None:
    a = Ledger(root)
    runner = DayTrial(root, LIMIT)
    reconcile(a, runner)
    try:
        run_day(a, runner, opening())
    finally:
        reconcile(a, runner)


def usage(root: Path) -> dict[str, object]:
    runner = DayTrial(root, LIMIT)
    data = runner.usage()
    with runner.connect() as db:
        rows = db.execute(
            "SELECT actor,role,status,credits,elapsed FROM samples LEFT JOIN audit USING(slot)"
        ).fetchall()
        obs = db.execute("SELECT used FROM observations ORDER BY seq").fetchall()
    data["by_person"] = Counter(x["actor"] for x in rows)
    data["by_role"] = Counter(x["role"] for x in rows)
    data["by_status"] = Counter(x["status"] for x in rows)
    data["weekly_change"] = obs[-1][0] - obs[0][0] if obs else None
    if rows:
        data["sensitivity_30_days"] = [
            dict(
                attempts=round(len(rows) * scale),
                service_seconds=round(sum(x["elapsed"] or 0 for x in rows) * scale),
                estimated_credits=round(sum(x["credits"] or 0 for x in rows) * scale, 2),
            )
            for scale in (15, 30, 60)
        ]
        data["basis"] = (
            "Half, equal or double this sample each day. Partial days undercount. Credits are proxies. Weekly points are shared and rounded."
        )
    return data
