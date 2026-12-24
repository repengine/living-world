"""Consequences of accepted personal deliveries independent of how goods were obtained."""

from ..domain.accounts import transfer
from ..domain.perception import Signal
from ..domain.state import World
from ..domain.ties import bond, remember
from . import access, relationships


def acknowledge(
    w: World,
    n: str,
    k: str,
    item: str,
    units: int,
    event: int,
    *,
    promised: bool = False,
    partial: bool = False,
    earned: bool = False,
) -> None:

    if item == "food":
        book = access.book(w, k)
        if not earned:
            access.donated(w, n, k, units)
        if event not in book.requests:
            book.requests.append(event)
        c = access.active(w, k)
        if c and c.carer == n and not c.choice:
            c.choice = "provide"
            c.decision = w.cause or event
        access.credit(w, k, units, event, n)
        w.economy.aid_source[k] = event
    if not partial:
        b = bond(w.people[n], k)
        b.obligation = max(0, b.obligation - 1)
        relationships.react(w, k, n, "kept" if promised else "aid", event)
    text = next(e.text for e in reversed(w.events) if e.number == event)
    remember(w.people[n], w.at, event, "gift", text, k)


def give(
    w: World,
    n: str,
    k: str,
    item: str,
    units: int,
    source: int = 0,
    *,
    remaining: int = 0,
    initial: int = 0,
) -> int:
    transfer(w, n, k, item, units)
    text = f"{n} gave {k} {units} {item}." + (f" Still owed {remaining} {item}." if remaining else "")
    actor = bond(w.people[n], k)
    event = w.emit(
        n,
        "part delivery" if remaining else "pledge kept" if source else "aid",
        text,
        movement=w.assistance(n, k, item, units),
        audience=[n, k],
        signal=Signal(f"{n} handed something to {k}."),
        counterparty=k,
        causes=[source, initial, actor.last],
        changes={item: units},
    )
    acknowledge(w, n, k, item, units, event, promised=bool(source), partial=bool(remaining))
    if source and not remaining:
        w.society.kept += 1
    return event
