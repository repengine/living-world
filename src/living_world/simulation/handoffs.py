"""Consequences of accepted personal deliveries independent of how goods were obtained."""

from ..domain.state import World
from ..domain.ties import bond, remember
from . import relationships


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
    from . import dependents, procurement

    if item == "food":
        book = procurement.book(w, k)
        if not earned:
            if dependents.responsible(w, n, k):
                book.guardian += units
            else:
                book.given += units
        if event not in book.requests:
            book.requests.append(event)
        c = w.care_plans.get(k)
        if c and c.carer == n and not c.settled and not c.choice:
            c.choice = "provide"
            c.decision = w.cause or event
        dependents.credit(w, k, units, event)
        w.economy.aid_source[k] = event
    if not partial:
        b = bond(w.people[n], k)
        b.obligation = max(0, b.obligation - 1)
        relationships.react(w, k, n, "kept" if promised else "aid", event)
    text = next(e.text for e in reversed(w.events) if e.number == event)
    remember(w.people[n], w.at, event, "gift", text, k)
