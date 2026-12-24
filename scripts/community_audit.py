"""Read only the chosen history. Follow decision edges before sampling for review."""

import argparse
import json
import zlib
from collections import Counter
from pathlib import Path

from living_world.application.journal import EVENTS, Ledger
from living_world.application.library import home as campaign_home
from living_world.domain.state import Event


def performance(choice: Event, row: list[Event]) -> str:
    """Report evidence of the immediate activity. Causal edges alone cannot prove benefit."""
    same = [e for e in row if e.actor == choice.actor]
    receipts = [
        e.resolution
        for e in row
        if e.resolution
        and e.resolution.decision == choice.number
        and e.resolution.participants[0] == choice.actor
    ]
    if choice.choice in {
        "keep a reserve",
        "keep my present routine",
        "retain open use",
        "retain the usual arrangements",
    }:
        return "deferred"
    if any(e.kind in {"refusal", "declined"} for e in same):
        return "declined"
    blocked = any(e.kind in {"obstacle", "blocked", "missed order"} for e in same)
    if receipts:
        if receipts[-1].interrupted:
            return "interrupted"
        receipts = [r for r in receipts if not r.interrupted]
        performed = any(r.completed for r in receipts)
        blocked = blocked or any(not r.completed for r in receipts)
        if performed and (blocked or any(e.changes.get("unfilled") for e in same)):
            return "partial"
        if not performed:
            return "blocked"
        # A second stage still in flight is not completed with the first.
        attempts = {e.number for e in same if e.kind in {"attempt", "resumed"}}
        resolved = {r.attempt for r in receipts}
        if attempts and max(attempts) > max(resolved):
            return "partial"
        return "completed"
    if any(e.kind == "interruption" for e in same):
        return "interrupted"
    performed = any(
        e.kind
        in {
            "gift",
            "purchase",
            "sale",
            "livelihood",
            "repayment",
            "will",
            "carry",
            "grain order",
            "water order",
            "dispatch",
            "aid",
            "assistance",
            "pledge kept",
        }
        for e in same
    )
    if (blocked and performed) or any(e.changes.get("unfilled") for e in same):
        return "partial"
    if blocked:
        return "blocked"
    if performed:
        return "completed"
    return (
        "attempted"
        if any(e.kind in {"attempt", "petition", "nomination"} for e in same)
        else "unverified"
    )


def panel(ledger: Ledger, line: str, count: int, mode: str = "all") -> list[dict[str, object]]:
    choices: dict[int, Event] = {}
    effects: dict[int, list[Event]] = {}
    follow: dict[int, int] = {}
    ledger.replay(line)
    with ledger.connect() as db:
        for (raw,) in db.execute("SELECT events FROM frames WHERE line=? ORDER BY rev", (line,)):
            for e in EVENTS.validate_json(zlib.decompress(raw)):
                if e.kind in {"deliberation", "decision"}:
                    if len(e.changes) > 1 and mode in ("all", e.kind):
                        choices[e.number] = e
                        effects[e.number] = []
                else:
                    roots = {follow.get(src, src) for src in e.causes}
                    if e.resolution:
                        roots.add(e.resolution.decision)
                    for root in roots & effects.keys():
                        effects[root].append(e)
                        if e.kind in {
                            "supply decision",
                            "grain order",
                            "dispatch",
                            "attempt",
                            "resumed",
                            "interruption",
                        }:
                            follow[e.number] = root
    ids = list(choices)
    if count < 1:
        raise ValueError("Select a positive sample size")
    count = min(count, len(ids))
    rows: list[dict[str, object]] = []
    previous: dict[str, tuple[Event, str]] = {}
    selected = {ids[((2 * i + 1) * len(ids)) // (2 * count)] for i in range(count)}
    for key, choice in choices.items():
        option = choice.choice
        assert option in choice.changes and not choice.audience
        last = previous.get(choice.actor)
        previous[choice.actor] = (choice, option)
        if key not in selected:
            continue
        row = effects[key]
        rows.append(
            dict(
                id=key,
                year=1 + choice.at // (365 * 86400),
                actor=choice.actor,
                mode=choice.kind,
                same_choice=bool(last and last[1] == option),
                same_options=bool(last and last[0].changes.keys() == choice.changes.keys()),
                days_since_previous=(choice.at - last[0].at) // 86400 if last else None,
                direct_link=any(choice.number in e.causes and e.actor == choice.actor for e in row),
                performance=performance(choice, row),
                activities=[
                    e.resolution.model_dump()
                    for e in row
                    if e.resolution and e.resolution.decision == key
                ],
                outcomes=[
                    {"event": e.number, "result": e.check.result, "delta": e.check.delta}
                    for e in row
                    if e.check
                ],
                learned=[e.number for e in row if e.kind == "learned" and e.actor == choice.actor],
                fulfilled=[
                    e.number for e in row if e.kind == "ambition fulfilled" and e.actor == choice.actor
                ],
                deliveries=[e.number for e in row if e.kind == "delivery"],
                options=choice.changes,
                choice=option,
                goal=choice.text.split("Priority was ")[-1],
                outcome=[e.kind for e in row],
                result=[e.text for e in row],
                highest=None
                if set(choice.changes.values()) == {0, 1}
                else choice.changes[option] == max(choice.changes.values()),
            )
        )
    return rows


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--home", type=Path, default=campaign_home())
    p.add_argument("--line", default="e-generations")
    p.add_argument("--count", type=int, default=200)
    p.add_argument("--mode", choices=("decision", "deliberation", "all"), default="all")
    args = p.parse_args()
    a = Ledger(args.home)
    rows = panel(a, args.line, args.count, args.mode)
    print(
        json.dumps(
            dict(
                requested=args.count, available_sample=len(rows), actors=len({r["actor"] for r in rows})
            )
        )
    )
    for r in rows:
        print(json.dumps(r))
    print(
        json.dumps(
            {
                k: Counter(str(r[k]) for r in rows)
                for k in [
                    "mode",
                    "choice",
                    "outcome",
                    "highest",
                    "same_choice",
                    "same_options",
                    "direct_link",
                    "performance",
                ]
            }
        )
    )


if __name__ == "__main__":
    main()
