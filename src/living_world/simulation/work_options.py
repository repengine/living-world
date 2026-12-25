"""Compare complete shift proposals and retain reasons for not considering one."""

from collections.abc import Callable
from dataclasses import dataclass, field

from ..domain import Invalid
from ..domain.deliberation import Alternative
from ..domain.expectations import Expectation
from ..domain.resources import Batch
from ..domain.state import DAY, Person, Stop, Task, World
from . import agenda, carriage, geography, itineraries, methods, production, timing
from .decisions import Ask
from .proposals import Submit
from .shifts import contribution, offer


def rest_value(p: Person) -> int:
    """The appeal of keeping time free, before accounting for other commitments."""
    wear = max(0, 60 - p.health) + max(0, p.arrears // 2)
    return 12 + wear + (100 - p.traits.get("diligence", 50)) // 6 + int(p.age >= 65) * 28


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
        *,
        unpaid: bool = False,
    ) -> None:
        earlier = self.options.get(option)
        evidence = set(earlier.basis) if earlier else set()
        possible = Alternative(reason=reason, score=value)
        self.options[option] = possible
        if option == "rest":
            return
        try:
            if option.startswith("propose paid "):
                possible.action = "propose paid"
                possible.method = option.removeprefix("propose paid ")
                trip = itineraries.estimate(
                    w,
                    n,
                    [Stop(destination="market", seconds=timing.MINUTES["propose paid"] * 60)],
                    due=calendar.due,
                )
            elif option == "lease":
                trip = itineraries.estimate(
                    w, n, [timing.labor("market", timing.LEASE_HOURS)], due=calendar.due
                )
            else:
                b, steps, trip = _consider(
                    w, n, option, calendar, sufficient, evidence, self.quotes, unpaid=unpaid
                )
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

    def undertake(
        self,
        w: World,
        n: str,
        choice: str,
        source: int,
        ask: Ask,
        *,
        expectation: Expectation | None = None,
        submit: Submit,
    ) -> Batch | None:
        """Start the chosen terms. Only work begun here enters the local supply forecast."""
        from . import journeys

        b, steps = self.shifts[choice]
        purpose = f"work on {b.skill}"
        if steps:
            for stop in steps:
                if stop.task and stop.task.verb == "work":
                    stop.task.decision = source
                    stop.task.expectation = expectation
            journeys.embark(
                w, n, purpose, steps, due=(w.day + 1) * DAY, decision=source, ask=ask, submit=submit
            )
            return None
        task = Task(
            actor=n,
            verb="work",
            item=b.skill,
            batch=b,
            routine=True,
            decision=source,
            expectation=expectation,
        )
        if b.account != n and not b.payer:
            task.work_for = "voluntary"
        journeys.with_return(w, task, purpose, ask=ask, submit=submit)
        started = w.tasks.get(n)
        return b if started and started.verb == "work" and started.decision == source else None


def _consider(
    w: World,
    n: str,
    option: str,
    calendar: agenda.Agenda,
    sufficient: Callable[[Batch], bool],
    evidence: set[int],
    quotes: dict[str, Batch],
    *,
    unpaid: bool,
) -> tuple[Batch, list[Stop], itineraries.Estimate]:
    p = w.people[n]
    private = option.startswith("own ")
    skill = option.removeprefix("own ")
    account = n if private else p.town + " market"
    if private and (example := methods.familiar(w, n).get(skill)):
        evidence.add(example)
    b = production.quote(w, n, skill, account, anticipate=True, evidence=evidence)
    if unpaid:
        if private or not contribution(w, n, b):
            raise Invalid("The market has not authorized this contribution.")
    elif not private and not offer(w, b):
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
