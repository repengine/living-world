"""Consequences and receipts for an accepted attempt and for its wider purpose."""

from ..domain import agreements
from ..domain.presence import free_listener
from ..domain.state import Journey, JourneyEnd, JourneyResult, Resolution, Task, World
from . import access, housing
from .timing import DECLARATIONS


def receipt(w: World, t: Task, first: int, completed: bool, *, interrupted: bool = False) -> None:
    """Attach actual output references to the historical frame, never to a character's view."""
    if first == len(w.events):
        w.emit(t.actor, "finished", f"{t.actor} completed {t.verb}.", audience=[])
    history = w.events[first:]
    resolution = Resolution(
        **t.engagement().model_dump(),
        declaration=t.verb in DECLARATIONS,
        attempt=t.cause,
        journey=t.journey or (t.agreement if t.verb == "travel" else 0),
        participants=[t.actor, *t.participants],
        elapsed=t.elapsed + w.at - t.started,
        attended={
            k: t.elapsed + w.at - t.started - role.after
            for k, role in t.roles.items()
            if role.state == "present"
        },
        completed=completed,
        interrupted=interrupted,
        results=[
            row.number
            for row in history
            if (t.cause in row.causes or row.number == history[0].number)
            and row.kind not in {"attempt", "resumed"}
        ],
    )
    history[0].resolution = resolution


def lapse(w: World, n: str, employer: str, skill: str, source: int, reason: str) -> None:
    event = w.emit(
        n,
        "lapsed contract",
        f"{skill} for {employer} could not go ahead. {reason}",
        audience=[employer, n],
        causes=[source],
        urgent=w.player in {employer, n},
    )
    agreements.update(w, source, event)


def finish_journey(
    w: World,
    n: str,
    j: Journey,
    status: JourneyEnd,
    last: int,
    reason: str = "",
) -> None:
    if j.result:
        return
    if (focus := w.people[n].focus) and j.decision and focus.source == j.decision:
        focus.status = "acted" if status == "completed" else "blocked"
        focus.obstacle = reason
        focus.next_review = w.day + 1
        if status == "blocked" and j.stops and j.stops[0].destination.startswith("person:"):
            contact = j.stops[0].destination.removeprefix("person:")
            if contact not in w.people[n].losses and not free_listener(w, n, contact):
                focus.awaiting[focus.chosen] = contact
    j.result = JourneyResult(
        journey=j.source, decision=j.decision, elapsed=w.at - j.started, status=status, last=last
    )
    kind = {
        "completed": "journey completed",
        "superseded": "journey superseded",
        "blocked": "journey impeded",
        "declined": "journey declined",
        "interrupted": "journey ended",
    }[status]
    w.emit(
        n,
        kind,
        f"{n} finished the journey to {j.purpose}."
        if status == "completed"
        else f"{n} stopped trying to {j.purpose}. {reason}",
        audience=[] if status == "completed" else [n],
        causes=[j.source, j.decision, last],
        urgent=status in {"blocked", "declined"} and n == w.player,
    )
    w.events[-1].journey_result = j.result


def conclude(
    w: World, n: str, reason: str, source: int, *, cancelled: bool = False, declined: bool = False
) -> None:
    j = w.journeys.pop(n)
    if j.result:
        return
    p = w.people[n]
    if not cancelled:
        for stop in j.intended():
            if not stop.task:
                continue
            task = stop.task
            if task.routine and task.verb == "work":
                p.routine.blocked = reason
            if task.verb == "fetch":
                for client in task.clients:
                    if not w.economy.drink_credit.get(client):
                        w.economy.water_limits[client] = reason
            if (plan := access.active(w, task.target)) and plan.carer == n:
                plan.obstacle = reason
    finish_journey(
        w, n, j, "interrupted" if cancelled else "declined" if declined else "blocked", source, reason
    )
    if not cancelled:
        for stop in j.intended():
            if stop.task:
                p.development.impeded(stop.task.decision, stop.task.target, reason, w.day, w.serial)
    if j.party:
        housing.release(w, j.party, failure=w.serial if not cancelled else 0)
    elif not cancelled:
        for stop in j.intended():
            if stop.task and (move := stop.task.move) and move.kind == "request":
                housing.contact_failed(w, n, move.host, w.serial)
                break


def abandon(w: World, t: Task, why: str) -> None:
    """Release promised capacity without erasing earned wages or recording a second failure."""
    if t.commission:
        key = "contract " + t.commission.station
        if w.civic.service.get(key) == t.commission.mandate:
            del w.civic.service[key]
    if t.verb == "fetch":
        for k in t.clients:
            w.economy.water_limits[k] = "carrier unavailable"
    if t.verb == "employment":
        lapse(w, t.actor, t.target, t.item, t.agreement, why)
    elif t.verb == "work" and (b := t.batch) and b.payer:
        h = w.economy.hiring.get(b.payer)
        if h and h.author == b.employer and h.signed == b.authority:
            h.committed -= b.wage
    p = w.people[t.actor]
    if (
        t.verb in {"provide", "redeem", "prepare", "seek meals"}
        and (plan := access.active(w, t.target))
        and plan.carer == t.actor
    ):
        plan.obstacle = why
    if t.decision and p.focus and p.focus.source == t.decision:
        p.focus.status = "blocked"
        p.focus.obstacle = why
        p.focus.next_review = w.day + 1
    if t.routine:
        p.routine.blocked = why
