"""Occupation and release. Interrupting work never requires a second start."""

from ..domain.accounts import claims, set_aside
from ..domain.state import H, Invalid, Task, World
from .outcomes import abandon, conclude, receipt


def places(t: Task) -> list[str]:
    return t.locks + (t.batch.places() if t.batch else [])


def release(w: World, t: Task) -> None:
    for owner, items in claims(t).items():
        for item, qty in items.items():
            set_aside(w, t, owner, item, -qty)
    t.reserved_dates = {}
    for key in places(t):
        del w.economy.occupied[key]


def separate(w: World, t: Task, *, final: bool = True) -> list[str]:
    travelers = []
    for k in t.participants:
        partner = w.tasks.pop(k)
        account_time(w, partner, final=final)
        if partner.journey:
            travelers.append(k)
    return travelers


def account_time(w: World, task: Task, *, final: bool = False) -> None:
    """Charge elapsed effort, preserving the unspent part when a task is paused."""
    elapsed = w.at - task.started
    if task.walking:
        p = w.people[task.actor]
        hours, p.on_foot = divmod(p.on_foot + elapsed, H)
        p.labor = max(0, p.labor - hours)
    task.elapsed += elapsed
    task.started = w.at
    if task.effort:
        spent = min(task.effort, (task.elapsed + (H - 1 if final else 0)) // H)
        p = w.people[task.actor]
        p.labor = max(0, p.labor - (spent - task.charged))
        task.charged = spent


def stop(
    w: World, n: str, *, suspend: bool = False, paused: bool = False, reason: str = "", source: int = 0
) -> Task:
    travelers: list[str] = []
    if suspend and n in w.suspended:
        raise Invalid("Finish your earlier interrupted task or cancel this one.")
    if not paused and (leg := w.travel.get(n)) and leg.stopover:
        if suspend:
            raise Invalid("Cancel this stop or turn back. A stop cannot outlast the crossing.")
        task = leg.stopover
        leg.stopover = None
        release(w, task)
        account_time(w, task, final=True)
        task.due -= w.at
    elif paused or n not in w.tasks:
        if suspend or n not in w.suspended:
            raise Invalid("Nothing is in progress.")
        task = w.suspended.pop(n)
        task.started = w.at
        # Charge a final incomplete hour once, never the intervening idle time.
        partial = int(bool(task.effort and task.elapsed % H and task.charged < task.effort))
        if partial:
            for person in [n, *task.participants]:
                p = w.people[person]
                if task.share(person):
                    p.labor = max(0, p.labor - 1)
            task.charged += 1
    else:
        if w.tasks[n].verb == "attend":
            if suspend:
                raise Invalid("You can leave the appointment with cancel, or wait until free.")
            lead = w.tasks[w.tasks[n].target]
            if lead.roles[n].optional:
                attendee = w.tasks.pop(n)
                account_time(w, attendee, final=True)
                lead.roles[n].state = "missed"
                w.emit(
                    n,
                    "interruption",
                    reason or f"{n} left the handoff.",
                    causes=[source, lead.cause],
                    audience=[n, lead.actor],
                )
                return attendee
            n = lead.actor
        task = w.tasks.pop(n)
        travelers = separate(w, task, final=not suspend)
        release(w, task)
        account_time(w, task, final=not suspend)
        task.due -= w.at
    first = len(w.events)
    description = reason or f"{n} {'paused' if suspend else 'cancelled'} {task.verb}."
    task.interrupted = w.emit(
        n,
        "interruption",
        description,
        causes=[source, task.cause, task.interrupted],
        changes=task.rest.record() if task.rest else {},
        audience=[n, *task.participants],
        urgent=bool(reason),
    )
    receipt(w, task, first, False, interrupted=True)
    for person in travelers:
        conclude(w, person, description, task.interrupted, cancelled=True)
    if suspend:
        w.suspended[n] = task
    else:
        abandon(w, task, description)
        if task.journey:
            conclude(w, n, description, task.interrupted, cancelled=True)
    return task
