"""A merchant can take dated tenders, and sometimes actual goods, to the landing."""

from ..domain.presence import at_service
from ..domain.state import DAY, Invalid, Stop, Task, World
from . import attendance, carriage, freight, journeys, shipping, timing
from .decisions import Ask
from .proposals import Submit


def arrange(w: World, t: Task, ask: Ask, *, submit: Submit) -> None:
    n = t.actor
    p = w.people[n]
    t.town = p.town
    if t.verb == "dispatch" and not t.agreement:
        shipping.propose(w, t)
    else:
        t.tenders = [shipping.grain_request(w, t, loading=False)]
    if not t.tenders:
        raise Invalid("No current trade is available.")
    stops: list[Stop] = []
    outbound = shipping.outgoing(t)
    if outbound:
        collection = Task(actor=n, verb=shipping.CONSIGN, proof=t.proof, tenders=t.tenders)
        stops.append(Stop(destination="market", task=collection, seconds=attendance.HANDOFF))
    hours = shipping.handling(t.tenders)
    loading = t.model_copy(deep=True, update={"travel_to": False, "due": 0, "cause": 0})
    stops.append(timing.labor("landing", hours, loading))
    if outbound:
        stops.append(
            Stop(
                destination="market",
                task=Task(actor=n, verb=carriage.RETURN),
                seconds=attendance.HANDOFF,
            )
        )
    elif t.routine and at_service(w, n, "market"):
        stops.append(Stop(destination="market", optional=True))
    purpose = "arrange freight for " + ", ".join(dict.fromkeys(q.item for q in t.tenders))
    source = t.decision or t.cause
    if n == w.player or not t.routine:
        journey = journeys.embark(
            w, n, purpose, stops, decision=source, directed=n == w.player, ask=ask, submit=submit
        )
        t.cause = journey.source
        return
    volume = sum(q.units for q in t.tenders)
    why = journeys.consider(
        w,
        n,
        purpose,
        stops,
        value=12 + p.traits.get("diligence", 50) // 5 + min(volume, freight.ROAD_CAPACITY) // 2,
        decision=source,
        due=(w.day + 1) * DAY,
        ask=ask,
        reason=f"The books show offers for up to {volume} units. Loading would take {hours} hours.",
        submit=submit,
    )
    if why:
        raise Invalid(why)
    t.cause = w.serial
