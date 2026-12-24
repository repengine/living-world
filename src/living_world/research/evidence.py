"""Read clock receipts without inferring that a completed operation helped anyone."""

from __future__ import annotations

from ..domain.state import Event, Resolution

BLOCKED = {"obstacle", "blocked", "missed order"}


def execution(events: list[Event], number: int) -> str:
    """Scope execution to a single attempt. A downstream failure is a separate question."""
    for event in events:
        result = event.journey_result
        if result and result.journey == number:
            return "executed" if result.status == "completed" else result.status
    receipt = next(
        (e.resolution for e in events if e.resolution and e.resolution.attempt == number), None
    )
    if not receipt:
        if any(e.number == number and e.kind == "declined" and e.counterparty for e in events):
            return "declined"
        return "pending"
    if receipt.interrupted:
        return "interrupted"
    if not receipt.completed:
        return "blocked"
    if receipt.operation == "move" and any(
        e.number in receipt.results and e.kind == "turned back" for e in events
    ):
        return "setback"
    if any(e.number in receipt.results and e.changes.get("unfilled") for e in events):
        return "partial"
    return "executed"


def receipts(choice: Event, row: list[Event]) -> list[Resolution]:
    return [
        e.resolution
        for e in row
        if e.resolution
        and e.resolution.decision == choice.number
        and e.resolution.participants
        and e.resolution.participants[0] == choice.actor
    ]


def performance(choice: Event, row: list[Event]) -> str:
    """Keep reporting the original decision separately from later actors and follow-up."""
    same = [e for e in row if e.actor == choice.actor]
    owned = receipts(choice, row)
    attempts = {
        e.number for e in same if e.kind in {"attempt", "resumed"} and choice.number in e.causes
    }
    if owned:
        if owned[-1].interrupted:
            return "interrupted"
        complete = [r for r in owned if r.completed]
        if not complete:
            return "blocked"
        if any(not r.completed and not r.interrupted for r in owned):
            return "partial"
        if any(e.kind in BLOCKED and choice.number in e.causes for e in same):
            return "partial"
        if any(execution(row, r.attempt) == "partial" for r in complete):
            return "partial"
        if attempts and max(attempts) > max(r.attempt for r in owned):
            return "partial"
        return "completed"
    shared = [
        e.resolution for e in row if e.resolution and choice.actor in e.resolution.participants[1:]
    ]
    if shared:
        if shared[-1].interrupted:
            return "interrupted"
        return "participated" if shared[-1].completed else "blocked"
    if choice.choice in {
        "keep a reserve",
        "keep my present routine",
        "retain open use",
        "retain the usual arrangements",
    }:
        return "deferred"
    if any(e.kind in {"refusal", "declined"} for e in same):
        return "declined"
    if any(e.kind in BLOCKED for e in same):
        return "blocked"
    if any(e.changes.get("unfilled") for e in same):
        return "partial"
    if any(e.kind == "interruption" for e in same):
        return "interrupted"
    return "attempted" if attempts else "unverified"


class Trace:
    """Trace selected operational edges, allowing several sources for a shared activity."""

    def __init__(self) -> None:
        self.choices: dict[int, Event] = {}
        self.effects: dict[int, list[Event]] = {}
        self.follow: dict[int, set[int]] = {}

    def record(self, e: Event, mode: str = "all") -> None:
        # A new choice does not inherit attribution for its predecessor's work.
        if e.choice and not e.audience and e.choice in e.changes:
            if len(e.changes) > 1 and (
                mode == "all-choices"
                or mode == e.kind
                or mode == "all"
                and e.kind in {"decision", "deliberation"}
            ):
                self.choices[e.number] = e
                self.effects[e.number] = []
                self.follow[e.number] = {e.number}
            return
        sources = set(e.causes)
        if r := e.resolution:
            sources.update([r.decision, r.attempt])
        roots: set[int] = set()
        for source in sources:
            roots.update(self.follow.get(source, ()))
        if not roots:
            return
        for root in roots:
            self.effects[root].append(e)
        if e.kind in {
            "supply decision",
            "grain order",
            "dispatch",
            "attempt",
            "resumed",
            "interruption",
            "instruction request",
            "application",
            "apprenticeship",
            "appointment",
            "petition",
            "testimony",
            "ballot",
            "lesson",
            "work",
        }:
            self.follow[e.number] = roots


def facts(choice: Event, row: list[Event]) -> dict[str, object]:
    owned = receipts(choice, row)
    participated = [
        e.resolution for e in row if e.resolution and choice.actor in e.resolution.participants[1:]
    ]
    performed = {number for r in owned + participated if r.completed for number in r.results}
    direct = [e for e in row if e.number in performed]
    return {
        "performance": performance(choice, row),
        "activities": [r.model_dump() for r in owned],
        "participated": [r.model_dump() for r in participated],
        "results": [e.number for e in direct],
        "changes": [
            {"event": e.number, "kind": e.kind, "actor": e.actor, "changes": e.changes}
            for e in direct
            if e.changes
        ],
        "outcomes": [
            {"event": e.number, "result": e.check.result, "delta": e.check.delta}
            for e in direct
            if e.check
        ],
        "learned": [e.number for e in direct if e.kind == "learned" and e.actor == choice.actor],
        "fulfilled": [
            e.number for e in direct if e.kind == "ambition fulfilled" and e.actor == choice.actor
        ],
        "deliveries": [e.number for e in row if e.kind == "delivery"],
        "other_activities": [
            e.resolution.model_dump()
            for e in row
            if e.resolution and e.resolution not in owned + participated
        ],
        "benefit": None,
    }
