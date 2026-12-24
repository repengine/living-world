"""Unpaid offers of time to meet demand visible at the market."""

from collections.abc import Callable

from ..domain.deliberation import Alternative
from ..domain.presence import at_service, can_work
from ..domain.resources import Batch
from ..domain.state import World
from . import agenda, methods
from .decisions import Ask, weigh
from .mandates import authority
from .proposals import Submit
from .work_options import Proposals, rest_value


def shortage(w: World, town: str, expected: dict[str, int], provisions: int) -> dict[str, int]:
    """Include unfilled orders for any product and the day's meal reserve."""
    if not authority(w, town):
        return {}
    wants = dict(w.economy.markets[town].unfilled)
    wants["food"] = max(wants.get("food", 0), provisions)
    return {k: missing for k, v in sorted(wants.items()) if (missing := v - expected.get(k, 0)) > 0}


def request(shortage: dict[str, int]) -> str:
    wants = ", ".join(f"{q} {k}" for k, q in shortage.items())
    return f"The market is asking for volunteers to help supply {wants}."


def consider(
    w: World,
    n: str,
    demand: dict[str, int],
    sufficient: Callable[[Batch], bool],
    ask: Ask,
    *,
    submit: Submit,
) -> Batch | None:
    """Compare feasible contributions with keeping the time. No one takes a second wage."""
    p = w.people[n]
    grant = authority(w, p.town)
    if (
        not grant
        or not demand
        or n == w.player
        or not at_service(w, n, "market")
        or not can_work(w, n)
        or n in w.journeys
        or n in w.suspended
    ):
        return None
    appeal = request(demand)
    source = w.emit(n, "market request", appeal, changes=demand, audience=[n], causes=[grant.signed])
    calendar = agenda.Agenda(w, n)
    offers = Proposals()
    keep = "keep my time"
    reserve = rest_value(p) + p.hunger * 5 + p.thirst * 8 + p.grief // 3
    offers.options[keep] = Alternative(
        reason="Keep time for myself and my household.", score=reserve, basis=[source]
    )
    regard = p.traits.get("empathy", 50) + p.customs.get("sharing", 50)
    for skill, example in methods.familiar(w, n).items():
        reason = f"I could volunteer for {skill} without pay"
        offers.options[skill] = Alternative(
            reason=reason, basis=[example, source] if example else [source]
        )
        offers.assess(w, n, calendar, sufficient, skill, regard // 5, reason, unpaid=True)
        option = offers.options[skill]
        if option.score is None:
            continue
        b, _ = offers.shifts[skill]
        use = {
            item: min(amount, b.outputs.get(item, 0))
            for item, amount in demand.items()
            if b.outputs.get(item)
        }
        if not use:
            option.score = None
            option.excluded = "This would not supply the goods being requested."
            option.action = ""
            continue
        option.score += sum(use.values()) + 2 * b.rank - 2 * b.hours
        benefit = ", ".join(f"{qty} {item}" for item, qty in use.items())
        option.reason += f". I could provide {benefit} in {b.hours} hours of work."
    values = {k: v.score for k, v in offers.options.items() if v.score is not None}
    choice, decision = weigh(
        w,
        n,
        appeal,
        values,
        ask,
        kind="volunteer decision",
        causes=(source, p.routine.source if p.routine.day == w.day else 0),
        reasons_for=offers.options,
        routine=keep,
    )
    if choice == keep:
        return None
    return offers.undertake(w, n, choice, decision, ask, submit=submit)
