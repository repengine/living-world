"""Run a scripted request through the real scheduler and require its own receipt."""

from living_world.application.journal import Ledger
from living_world.domain.participation import Tender
from living_world.domain.state import Command, Invalid, Task, World
from living_world.settings.coast import opening
from living_world.simulation import clock, dining, relief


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
        for house in w.economy.homes.values():
            if house.sign == "inn":
                house.site = w.services[house.town]["market"]
    w.check()
    return w


def resident_baker(central: bool, learner: str) -> World:
    """Isolate a first experiment from having to be hired into a trade first."""
    w = inn_layout(central)
    w.people[learner].skills["bake"] = 1
    w.check()
    return w


def serve(w: World, names: list[str]) -> None:
    """Exercise the actual pickup and eating intervals in an isolated clock slice."""
    relief.rounds(w, names, submit=clock.begin)
    issued = [t.due for n, t in w.tasks.items() if n in names and t.verb == "claim"]
    if issued:
        clock.advance(w, max(issued))
    dining.seat(w, names, submit=clock.begin)
    eating = [t.due for t in w.tasks.values() if t.diner in names]
    if eating:
        clock.advance(w, max(eating))


def through(db: Ledger, line: str, until: int) -> tuple[int, World]:
    revision, state = db.load(line)
    while state.at < until:
        before = state.at
        revision, state = db.run(line, Command(kind="wait", until=until))
        assert state.at > before
    return revision, state


def unidentified_loss(contacts: tuple[str, ...] = ("Ruan",), *, initial: World | None = None) -> World:
    w = initial or opening(2)
    w.people["Ada"].traits["risk"] = 90
    for n in ("Nell", "Hale"):
        w.people[n].skills["watch"] = 2
    for name in contacts:
        complete_activity(w, "Ada", "give", "food", name)
    complete_activity(w, "Mira", "steal", "food", "Ada")
    return w
