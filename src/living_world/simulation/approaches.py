"""Compare the travel, work and time a person expects a proposal to require."""

from ..domain.deliberation import Alternative
from ..domain.presence import together
from ..domain.state import Invalid, Stop, Task, World
from . import itineraries, journeys
from .attendance import free_until
from .decisions import Ask, disabled
from .proposals import Opportunity, Submit


def assess(
    w: World, action: Task, option: Alternative, stops: list[Stop], *, by: int = 0, grounds: str = ""
) -> Opportunity:
    """Quote from personal evidence. The stops authorize no work and hold no resources."""
    n = action.actor
    if option.score is not None:
        try:
            quote = itineraries.estimate(w, n, stops, due=by, preview=True)
            if free_until(w, n, w.at + quote.duration) < w.at + quote.duration:
                option.excluded = "prior commitment"
                option.score = None
            else:
                if quote.walking:
                    if option.stake:
                        option.stake.minutes += quote.walking // 60
                    option.reason += f" The walk would take {quote.walking // 60} minutes."
                elif len(stops) == 1 and not stops[0].review:
                    stops = []
                option.score -= quote.cost
                if stops or not option.contact:
                    option.basis = sorted(set(option.basis).union(quote.sources))
                if grounds:
                    grounds = repr((grounds, quote.path, quote.cost))
        except Invalid as exc:
            option.reason += " " + str(exc)
            option.excluded = "unreachable"
            option.score = None
    return Opportunity(action, option, grounds, tuple(stops), by)


def action(
    w: World, actions: list[Task], value: int, reason: str, basis: list[int], *, by: int = 0
) -> Opportunity:
    task = actions[0]
    option = Alternative(reason=reason, action=task.verb, score=value, basis=sorted(set(basis) - {0}))
    if len(actions) == 1 and not journeys.destination_key(w, task):
        return Opportunity(task, option, "", by=by)
    stops = [journeys.destination(w, a) for a in actions]
    if len(stops) == 1 and stops[0].destination.startswith("person:"):
        return encounter(w, task, option, stops[0], by=by)
    return assess(w, task, option, stops, by=by)


def encounter(
    w: World,
    task: Task,
    option: Alternative,
    stop: Stop,
    *,
    by: int = 0,
    grounds: str = "",
    local_attempt: bool = True,
) -> Opportunity:
    """Seek a person at the last encounter. Seeing them here overrides an old lead."""
    n = task.actor
    p = w.people[n]
    k = option.contact = stop.destination.removeprefix("person:")
    chart = p.directions.get(p.town)
    site = chart.destinations.get(stop.destination) if chart else ""
    here = together(w, n, k)
    if not here and not local_attempt and (not site or site == p.site):
        option.excluded = "unavailable"
        option.score = None
        return Opportunity(task, option, grounds, by=by)
    if here or not site or site == p.site:
        # A local attempt can fail immediately. It still needs time if it succeeds.
        stop = stop.model_copy(update={"destination": "site:" + p.site})
        return assess(w, task, option, [stop], by=by, grounds=grounds)
    assert chart
    option.basis = sorted({*option.basis, chart.sources[stop.destination]})
    option.reason += f" I last saw {k} at {site}."
    return assess(w, task, option, [stop], by=by, grounds=grounds)


def pursue(
    w: World, label: str, offer: Opportunity, source: int, *, submit: Submit, ask: Ask = disabled
) -> None:
    """The same choice authorizes only an approach or an immediate local attempt."""
    if offer.assessment.score is None:
        raise Invalid(offer.assessment.reason)
    n = offer.action.actor
    if offer.stops:
        journeys.embark(
            w, n, label, list(offer.stops), decision=source, due=offer.by, ask=ask, submit=submit
        )
    else:
        offer.action.decision = source
        submit(w, offer.action, ask=ask)
