"""Run a scripted request through the real scheduler and require its own receipt."""

from living_world.domain.participation import Tender
from living_world.domain.state import Invalid, Task, World
from living_world.settings.coast import opening
from living_world.simulation import clock


def complete_activity(
    w: World,
    n: str,
    verb: str,
    item: str = "",
    target: str = "",
    units: int = 1,
    *,
    in_return: Tender | None = None,
) -> Task:
    # A new scripted request acknowledges an earlier warning, as a new command does.
    w.stopping = 0
    w.stop_reason = ""
    start = len(w.events)
    task = Task(actor=n, verb=verb, item=item, target=target, units=units, in_return=in_return)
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


def inn_layout(central: bool) -> World:
    """Keep the original gathering point as a physical control alongside the separate inn."""
    w = opening(42)
    if central:
        for town, keeper in w.society.inn_register.items():
            w.economy.homes[w.people[keeper].home].site = w.services[town]["market"]
    w.check()
    return w
