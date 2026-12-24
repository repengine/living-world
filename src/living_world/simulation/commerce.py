"""A merchant can take dated tenders, and sometimes actual goods, to the landing."""

from ..domain.presence import at_service, capable_adult
from ..domain.resources import TradeReview
from ..domain.state import DAY, Invalid, Stop, Task, World
from . import (
    attendance,
    bargaining,
    carriage,
    freight,
    journeys,
    plans,
    shipping,
    tenders,
    timing,
    visits,
)
from .decisions import Ask, disabled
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


def review(
    w: World, town: str, n: str = "", cause: int = 0, ask: Ask = disabled, *, submit: Submit
) -> None:
    """Book a fresh review of an opening missed during other work, never a late execution."""
    m = w.economy.markets[town]
    if n and m.delegate != n:
        return
    n = m.delegate
    grain = freight.standing(w, town)
    regular = (
        freight.mandated(w, town)
        and m.trading_day != w.day
        and w.day % freight.TRADE_PERIOD in {0, 1}
        and freight.trading_routes(w, town)
    )
    mail = n != w.player and freight.mandated(w, town) and bool(bargaining.pending(w, town))
    if not regular and not grain and not mail:
        return
    if n in w.suspended or n in w.travel:
        return
    if n in w.tasks:
        visits.defer(w, n, "trade")
        return
    if not capable_adult(w, town, n):
        if grain:
            freight.draw_grain(w, town, submit=submit)
        return
    if n in w.economy.loads:
        visits.return_load(w, n, submit=submit)
        if n in w.tasks:
            visits.defer(w, n, "trade")
        return
    if not at_service(w, n, "market"):
        _visit(w, n, cause or grain or m.mandate_source, ask, submit=submit)
        return
    if cause:
        previous = w.cause
        w.cause = w.emit(
            n, "market visit", f"{n} reviewed the market books.", causes=[cause], audience=[n]
        )
        try:
            plans.supply_review(w, town, ask, submit=submit)
        finally:
            w.cause = previous
    if regular and w.day % freight.TRADE_PERIOD == 0:
        tenders.publish(w, town)
        m.trading_day = w.day
    freight.draw_grain(w, town, submit=submit)
    trading = regular and w.day % freight.TRADE_PERIOD == 1
    if not trading and not mail:
        return
    if n in w.tasks:
        visits.defer(w, n, "trade")
        return
    trade = TradeReview(regular=trading)
    if mail:
        bargaining.letters(w, town, trade, submit=submit)
    choices = [m.considered[source] for source in [*trade.approvals, *trade.replacements]]
    if trading:
        m.trading_day = w.day
        if posting := tenders.current(w, town):
            choices.append(bargaining.sales(w, posting, submit=submit))
    if trading or choices:
        decision = bargaining.combine(w, n, choices)
        freight.orders(w, town, submit=submit, trade=trade, decision=decision)


def read_mail(w: World, town: str, ask: Ask, *, submit: Submit) -> None:
    """A delivery can arrive between rounds. An occupied person may miss the deadline."""
    if w.economy.markets[town].delegate != w.player and bargaining.pending(w, town):
        review(w, town, ask=ask, submit=submit)


def _visit(w: World, n: str, source: int, ask: Ask, *, submit: Submit) -> None:
    """The books are not visible until the official reaches the shop."""
    p = w.people[n]
    stops = [Stop(destination="market", review="trade")]
    purpose = "review today's orders"
    due = (w.day + 1) * DAY
    if n == w.player:
        try:
            journeys.embark(
                w, n, purpose, stops, decision=source, directed=True, due=due, ask=ask, submit=submit
            )
        except Invalid as exc:
            w.emit(n, "unfilled order", str(exc), audience=[n], causes=[source])
    else:
        journeys.consider(
            w,
            n,
            purpose,
            stops,
            decision=source,
            due=due,
            ask=ask,
            reason="I am responsible for checking the books before signing any orders.",
            value=12 + p.traits.get("diligence", 50) // 5,
            submit=submit,
        )
