"""Compare the travel, work and time a person expects a proposal to require."""

from ..domain.deliberation import Alternative
from ..domain.state import Invalid, Stop, Task, World
from . import itineraries
from .attendance import free_until
from .proposals import Opportunity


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
                    option.reason += f" The walk would take {quote.walking // 60} minutes."
                elif len(stops) == 1 and not stops[0].review:
                    stops = []
                option.score -= quote.cost
                option.basis = sorted(set(option.basis).union(quote.sources))
                if grounds:
                    grounds = repr((grounds, quote.path, quote.cost))
        except Invalid as exc:
            option.reason += " " + str(exc)
            option.excluded = "unreachable"
            option.score = None
    return Opportunity(action, option, grounds, tuple(stops), by)
