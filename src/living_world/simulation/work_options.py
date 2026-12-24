"""Compare complete shift proposals and retain reasons for not considering one."""

from collections.abc import Callable
from dataclasses import dataclass, field

from ..domain import Invalid
from ..domain.deliberation import Alternative
from ..domain.resources import Batch
from ..domain.state import Stop, World
from . import agenda, carriage, geography, itineraries, methods, production, timing
from .shifts import offer


@dataclass
class Proposals:
    """Only feasible quotes become candidates. No person or goods are reserved here."""

    options: dict[str, Alternative] = field(default_factory=dict)
    shifts: dict[str, tuple[Batch, list[Stop]]] = field(default_factory=dict)
    conflicts: dict[str, list[str]] = field(default_factory=dict)

    quotes: dict[str, Batch] = field(default_factory=dict)

    def read_terms(self, w: World, n: str) -> None:
        """The worker sees the terms offered here, regardless of where payroll was authorized."""
        if not self.quotes:
            return
        text = [
            f"{b.payer} offers {b.wage} coins for {b.hours} hours of {skill}."
            for skill, b in self.quotes.items()
        ]
        source = w.emit(
            n,
            "shift quote",
            " ".join(text),
            causes=[b.authority for b in self.quotes.values()],
            changes={k: b.wage for k, b in self.quotes.items()},
            audience=[n],
        )
        for skill in self.quotes:
            self.options[skill].basis.append(source)

    def assess(
        self,
        w: World,
        n: str,
        calendar: agenda.Agenda,
        sufficient: Callable[[Batch], bool],
        option: str,
        value: int,
        reason: str,
    ) -> None:
        earlier = self.options.get(option)
        evidence = set(earlier.basis) if earlier else set()
        possible = Alternative(reason=reason, score=value)
        self.options[option] = possible
        if option == "rest":
            return
        try:
            if option == "lease":
                trip = itineraries.estimate(
                    w, n, [timing.labor("market", timing.LEASE_HOURS)], due=calendar.due
                )
            else:
                b, steps, trip = _consider(w, n, option, calendar, sufficient, evidence, self.quotes)
                possible.action = "work"
                possible.method = b.skill
                self.shifts[option] = (b, steps)
        except Invalid as exc:
            possible.excluded = str(exc)
            possible.score = None
            possible.basis = sorted(evidence)
            return
        if trip.walking:
            value -= trip.cost
            possible.reason += f" with {trip.walking // 60} minutes of walking"
        loss = calendar.displaced(trip)
        possible.basis = sorted(evidence.union(loss.sources))
        if loss.forgone:
            self.conflicts[option] = list(loss.forgone)
            possible.reason += " at the risk of missing " + " and ".join(loss.forgone)
        possible.score = value - loss.value


def _consider(
    w: World,
    n: str,
    option: str,
    calendar: agenda.Agenda,
    sufficient: Callable[[Batch], bool],
    evidence: set[int],
    quotes: dict[str, Batch],
) -> tuple[Batch, list[Stop], itineraries.Estimate]:
    p = w.people[n]
    private = option.startswith("own ")
    skill = option.removeprefix("own ")
    account = n if private else p.town + " market"
    if private and (example := methods.familiar(w, n).get(skill)):
        evidence.add(example)
    b = production.quote(w, n, skill, account, anticipate=True, evidence=evidence)
    if not private and not offer(w, b):
        raise Invalid("No authorized paid shift is available.")
    if b.payer:
        quotes[option] = b
    steps: list[Stop] = []
    if geography.at_workplace(w, b):
        if not sufficient(b):
            raise Invalid("Water needed for this work has other claims.")
        proposed = [timing.labor("site:" + p.site, b.hours), itineraries.home(w, n)]
    else:
        steps = carriage.route(w, b, routine=True)
        steps.append(itineraries.home(w, n))
        proposed = steps
    trip = itineraries.estimate(w, n, proposed, due=calendar.due)
    evidence.update(trip.sources)
    return b, steps, trip
