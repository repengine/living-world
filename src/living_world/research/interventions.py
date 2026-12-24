"""Impose a hypothetical choice, never its result. For disposable research controls only."""

from __future__ import annotations

from ..domain.state import Command, Invalid, Task, World
from ..simulation import clock, decisions, play
from .evidence import execution


def submit(w: World, task: Task, *continuation: Task) -> str:
    """Log the assignment separately from what it is possible to do at this instant."""
    if w.player or w.local:
        raise Invalid("Use a fresh, unentered offline control.")
    n = task.actor
    source = w.emit(
        "",
        "control",
        f"Imposed attempt by {n or 'vacant office'} to {task.verb} {task.item}.",
        audience=[],
    )
    if n not in w.people:
        return "vacant"
    task.cause = source
    try:
        clock.begin(w, task, then=continuation)
    except Invalid as exc:
        w.emit(n, "failed control", str(exc), audience=[], causes=[source])
        return "blocked"
    return execution(w.events, task.cause)


def establish(w: World, task: Task) -> None:
    """Prepare a scripted situation for a question about an observed event."""
    outcome = submit(w, task)
    if outcome == "pending" and not task.obstacle:
        if task.actor in w.journeys:
            play.follow_route(w, task.actor, decisions.disabled)
        elif task.due > w.at:
            clock.advance(w, task.due)
        outcome = execution(w.events, task.cause)
    if outcome != "executed":
        raise Invalid(f"Cannot use {task.verb} as prior evidence ({outcome}).")


def readiness(w: World, n: str, action: str) -> tuple[str, str]:
    """Screen a single registered intervention without advancing, publishing or calling a model."""
    if n in w.tasks or n in w.travel:
        return "unavailable", "already occupied or travelling"
    if w.player and w.player != n:
        raise Invalid("Different registered viewpoint.")
    # Keep the current snapshot and every hold. Earlier journal rows cannot be
    # used to justify a new action. Never run a time step on this copy.
    scratch = w.model_copy(update={"events": []}).model_copy(deep=True)
    try:
        if not scratch.player:
            play.enter(scratch, n, "")
            play.command(scratch, Command(kind="order", text="authorize routines"), decisions.disabled)
        task = play.parse(scratch, action, "", decisions.disabled, interpret=False)
        if task.verb == "clarify":
            return "unavailable", "unrecognized method"
        clock.begin(scratch, task)
    except Invalid as exc:
        return "unavailable", str(exc)
    if task.obstacle:
        return "blocked", task.obstacle
    disposition = execution(scratch.events, task.cause)
    if disposition in {"declined", "blocked"}:
        return disposition, scratch.events[-1].text
    return "ready", ""
