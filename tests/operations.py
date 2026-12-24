"""Run a scripted request through the real scheduler and require its own receipt."""

from living_world.domain.state import Invalid, Task, World
from living_world.simulation import clock


def complete_activity(
    w: World, n: str, verb: str, item: str = "", target: str = "", units: int = 1
) -> Task:
    # A new scripted request acknowledges an earlier warning, as a new command does.
    w.stopping = 0
    w.stop_reason = ""
    start = len(w.events)
    task = Task(actor=n, verb=verb, item=item, target=target, units=units)
    clock.begin(w, task)
    if task.due > w.at:
        clock.advance(w, task.due)
    for e in w.events[start:]:
        r = e.resolution
        if r and r.attempt == task.cause and r.operation == task.verb:
            if not r.completed:
                raise Invalid(e.text)
            return task
    if any(e.kind == "declined" for e in w.events[start:]):
        raise Invalid("Recipient declined.")
    raise AssertionError(f"{verb} by {n} has no execution receipt at {w.at}.")
