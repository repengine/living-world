"""Read clock receipts without inferring that a completed operation helped anyone."""

from __future__ import annotations

from ..domain.state import Event, Resolution

BLOCKED = {"obstacle", "blocked", "missed order"}


def attempts_at(events: list[Event], actor: str, at: int) -> list[Event]:
    """An operation inside another attempt is not a second intervention."""
    roots = []
    started: set[int] = set()
    for e in events:
        if e.actor != actor or e.at != at or e.kind not in {"attempt", "journey"}:
            continue
        parent = e.engagement.trigger if e.engagement else 0
        if parent not in started or parent not in e.causes:
            roots.append(e)
        started.add(e.number)
    return roots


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


class Progress:
    """Reconstruct purpose from explicit bindings, including searches and unfinished attempts."""

    def __init__(self, choice: Event, row: list[Event]) -> None:
        self.journeys: dict[int, dict[str, object]] = {}
        self.pending: set[int] = set()
        self.declarations: list[Resolution] = []
        self.activities: list[Resolution] = []
        self.participated: list[Resolution] = []
        self.other: list[Resolution] = []
        open_trips: set[int] = set()
        initiated = {choice.number}
        for e in row:
            plan = e.journey_intent
            if plan and choice.number in plan.decisions and e.actor == choice.actor:
                self.journeys[e.number] = {
                    "event": e.number,
                    "inquiry": plan.inquiry,
                    "status": plan.status,
                }
                if plan.status == "pending":
                    open_trips.add(e.number)
            if (end := e.journey_result) and end.journey in open_trips:
                self.journeys[end.journey].update(end.model_dump())
                open_trips.remove(end.journey)
            if start := e.engagement:
                if (e.actor == choice.actor and start.decision == choice.number) or (
                    start.trigger in initiated and choice.actor in start.roles
                ):
                    self.pending.add(e.number)
            if not (r := e.resolution):
                continue
            self.pending.discard(r.attempt)
            if r.journey and r.journey in self.journeys and r.journey not in open_trips:
                # A walk after the required purpose ended cannot change its outcome.
                continue
            if (
                r.participants
                and r.participants[0] == choice.actor
                and (r.decision == choice.number or r.journey in open_trips)
            ):
                initiated.add(r.attempt)
                if r.declaration:
                    self.declarations.append(r)
                else:
                    self.activities.append(r)
            elif r.trigger in initiated and choice.actor in r.attended:
                self.participated.append(r)
            else:
                self.other.append(r)

    def status(self, choice: Event, row: list[Event]) -> str:
        if not self.journeys:
            return _individual(choice, row, self)
        trips = list(self.journeys.values())
        if any(j["status"] == "pending" for j in trips):
            return "pending"
        main = [j for j in trips if not j["inquiry"]]
        if not main:
            # A successful lookup does not mean the rest was possible.
            return "pending" if trips[-1]["status"] == "completed" else str(trips[-1]["status"])
        outcomes = {j["status"] for j in main}
        if len(outcomes) > 1:
            return "partial"
        if main[-1]["status"] != "completed":
            return str(main[-1]["status"])
        if any(execution(row, r.attempt) == "partial" for r in self.activities):
            return "partial"
        return "completed"


def performance(choice: Event, row: list[Event]) -> str:
    return Progress(choice, row).status(choice, row)


def _individual(choice: Event, row: list[Event], progress: Progress) -> str:
    """Keep reporting the original decision separately from later actors and follow-up."""
    same = [e for e in row if e.actor == choice.actor]
    owned = progress.activities
    attempts = {
        e.number for e in same if e.kind in {"attempt", "resumed"} and choice.number in e.causes
    }
    if progress.pending:
        return "pending"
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
    shared = progress.participated
    if shared:
        if shared[-1].interrupted:
            return "interrupted"
        return "participated" if shared[-1].completed else "blocked"
    if progress.declarations:
        if not progress.declarations[-1].completed:
            return "blocked"
        requests = {d.attempt for d in progress.declarations}
        for e in row:
            if requests.intersection(e.causes):
                if e.kind == "declined":
                    return "declined"
                if e.kind == "instruction unavailable":
                    return "unavailable"
        return "declared"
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
        self.trips: dict[int, set[int]] = {}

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
        # Journeys have their own lineage. In particular, the next search
        # can be motivated by prior work without being performance of it.
        if intent := e.journey_intent:
            bound = {
                key
                for key in intent.decisions
                if key in self.choices and self.choices[key].actor == e.actor
            }
            if bound and intent.status == "pending":
                self.trips[e.number] = bound
            for key in bound:
                self.effects[key].append(e)
            return
        sources = set(e.causes)
        if start := e.engagement:
            sources.update([start.decision, start.trigger])
        sources.update(item.performance for item in e.settlements)
        if r := e.resolution:
            sources.update([r.decision, r.attempt, r.trigger])
        roots: set[int] = set()
        if e.resolution and e.resolution.journey:
            roots.update(self.trips.get(e.resolution.journey, ()))
        if e.journey_result:
            roots.update(self.trips.pop(e.journey_result.journey, ()))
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
            "mentoring request",
            "mentorship",
            "appointment",
            "petition",
            "testimony",
            "ballot",
            "lesson",
            "work",
        }:
            self.follow[e.number] = roots


def facts(choice: Event, row: list[Event]) -> dict[str, object]:
    progress = Progress(choice, row)
    owned, participated = progress.activities, progress.participated
    performed = {number for r in owned + participated if r.completed for number in r.results}
    # A till can discharge old claims during today's transaction. Only
    # changes to the identified entitlement belong to its performance.
    direct = [e for e in row if e.number in performed and e.kind != "paid arrears"]
    received = {e.number for e in direct if e.settlements}
    settlements = [
        {"event": e.number, **s.model_dump()}
        for e in row
        for s in e.settlements
        if s.performance in performed or e.number in received
    ]
    return {
        "performance": progress.status(choice, row),
        "journeys": list(progress.journeys.values()),
        "settlements": settlements,
        "pending": sorted(progress.pending),
        "declarations": [r.model_dump() for r in progress.declarations],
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
        "other_activities": [r.model_dump() for r in progress.other],
        "benefit": None,
    }
