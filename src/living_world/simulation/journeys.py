"""Chosen local journeys are interrupted, resumed and completed on the ordinary clock."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from ..domain.presence import enough_effort
from ..domain.state import H, Inquiry, Invalid, Journey, JourneyResult, Stop, Task, World
from . import directions
from .decisions import Ask, disabled
from .proposals import Submit


@dataclass(frozen=True)
class Estimate:
    path: tuple[str, ...]
    walking: int
    duration: int
    cost: int
    effort: int
    sources: tuple[int, ...]


def home(w: World, n: str) -> Stop:
    return Stop(destination="home:" + w.people[n].home, optional=True)


def estimate(
    w: World, n: str, stops: list[Stop], *, due: int = 0, avoid: tuple[str, ...] = ()
) -> Estimate:
    p = w.people[n]
    current = p.site
    path: list[str] = []
    evidence: list[int] = []
    walking = duration = hazards = work = 0
    for stop in stops:
        try:
            way = directions.route(
                w, n, stop.destination, origin=current, start=w.at + duration, avoid=avoid
            )
        except (directions.Unknown, directions.Inaccessible):
            if stop.optional:
                continue
            raise
        if due and w.at + duration + way.seconds + stop.seconds > due:
            if stop.optional:
                continue
            raise directions.Inaccessible("There is too little time to arrive and finish.")
        if not enough_effort(p, walking + way.seconds, work + stop.effort):
            if stop.optional:
                continue
            raise directions.Inaccessible("Too little strength for the walk and the activity.")
        work += stop.effort
        current = directions.known(w, n, stop.destination)
        walking += way.seconds
        duration += way.seconds + stop.seconds
        hazards += way.hazards
        path.extend(way.legs)
        evidence.extend(way.evidence)
    return Estimate(
        tuple(path),
        walking,
        duration,
        directions.burden(w, n, walking, hazards),
        work + (p.on_foot + walking) // H,
        tuple(dict.fromkeys(evidence)),
    )


def _finish(
    w: World,
    n: str,
    j: Journey,
    status: Literal["completed", "blocked", "declined", "interrupted"],
    last: int,
    reason: str = "",
) -> None:
    if j.result:
        return
    j.result = JourneyResult(
        journey=j.source, decision=j.decision, elapsed=w.at - j.started, status=status, last=last
    )
    kind = {
        "completed": "journey completed",
        "blocked": "journey impeded",
        "declined": "journey declined",
        "interrupted": "journey ended",
    }[status]
    w.emit(
        n,
        kind,
        f"{n} finished the journey to {j.purpose}."
        if status == "completed"
        else f"{n} stopped trying to {j.purpose}. {reason}",
        audience=[] if status == "completed" else [n],
        causes=[j.source, j.decision, last],
        urgent=status in {"blocked", "declined"} and n == w.player,
    )
    w.events[-1].journey_result = j.result


def conclude(
    w: World, n: str, reason: str, source: int, *, cancelled: bool = False, declined: bool = False
) -> None:
    j = w.journeys.pop(n)
    if j.result:
        return
    p = w.people[n]
    if not cancelled:
        if p.focus and p.focus.source == j.decision:
            p.focus.status = "blocked"
            p.focus.obstacle = reason
            p.focus.next_review = w.day + 1
        for stop in j.intended():
            if not stop.task:
                continue
            task = stop.task
            if task.routine and task.verb == "work":
                p.routine.blocked = reason
            if task.verb == "fetch":
                for client in task.clients:
                    if not w.economy.drink_credit.get(client):
                        w.economy.water_limits[client] = reason
            if task.target in w.care_plans and w.care_plans[task.target].carer == n:
                w.care_plans[task.target].obstacle = reason
    _finish(
        w, n, j, "interrupted" if cancelled else "declined" if declined else "blocked", source, reason
    )


def _select(w: World, n: str, source: int, ask: Ask, *, review: bool = False, submit: Submit) -> bool:
    """Rebuild each leg from personal evidence. Bind the proposed action only upon arrival."""

    j = w.journeys[n]
    p = w.people[n]
    while j.stops:
        stop = j.stops[0]
        if stop.optional and all(s.optional for s in j.stops):
            _finish(w, n, j, "completed", source)
        try:
            if j.town != p.town:
                raise Invalid("I have left the settlement.")
            # Recheck the immediate destination even for an optional return.
            route = directions.route(w, n, stop.destination, avoid=tuple(j.unwilling))
            if j.due and w.at + route.seconds + stop.seconds > j.due:
                raise directions.Inaccessible("There is too little time left.")
            if not enough_effort(p, route.seconds, stop.effort):
                raise directions.Inaccessible("Too little strength to continue.")
            if review or list(route.legs) != j.expected[: len(route.legs)]:
                # An unexpected closure or a changed notice can make the rest
                # of the trip infeasible even if the first leg is still open.
                remaining = estimate(w, n, j.stops, due=j.due, avoid=tuple(j.unwilling))
                j.reconsiderations += 1
                j.expected = list(remaining.path)
                source = w.emit(
                    n,
                    "route revised",
                    f"{n} reconsidered the way to {j.purpose}. "
                    + (
                        "Now via " + ", ".join(route.legs) + "."
                        if route.legs
                        else "The destination is here."
                    ),
                    changes={"walk": remaining.walking},
                    causes=[j.source, source, *remaining.sources],
                    audience=[n],
                )
                review = False
            if route.legs:
                task = Task(actor=n, verb="move", item=route.legs[0])
            else:
                if stop.review:
                    if stop.task or len(j.stops) > 1:
                        raise Invalid("A review must precede a fresh choice.")
                    from .visits import arrive

                    w.journeys.pop(n)
                    _finish(w, n, j, "completed", source)
                    arrive(w, n, stop, source, j.decision, ask, submit=submit)
                    return True
                if stop.task is None:
                    j.stops.pop(0)
                    continue
                task = stop.task.model_copy(deep=True)
                if task.verb in {"work", "fetch", "carry"}:
                    source = directions.inspect(w, n, source)
                if task.travel_for_work:
                    # Only here can the traveler inspect the actual board. Expand
                    # the same purpose without declaring the approach a success.
                    from .carriage import work_stops

                    j.stops[:1] = work_stops(w, task)
                    review = True
                    continue
            task.journey = j.source
            task.cause = source
            if task.verb != "move":
                task.decision = task.decision or j.decision
            submit(w, task, ask=ask)
            if j is w.journeys.get(n) and n not in w.tasks and n not in w.travel:
                declined = bool(w.events and w.events[-1].kind == "declined")
                conclude(
                    w, n, "The next step did not secure participation.", w.serial, declined=declined
                )
                return False
            return True
        except Invalid as exc:
            if stop.optional:
                j.stops.pop(0)
                w.emit(n, "journey deferred", str(exc), causes=[source, j.source], audience=[n])
                continue
            conclude(w, n, str(exc), source)
            return False
    w.journeys.pop(n)
    _finish(w, n, j, "completed", source)
    if inquiry := j.inquiry:
        # Recompute the real cost, proximity, access and alternatives after reading
        # the sign. The first decision authorized only the search.
        why = consider(
            w,
            n,
            inquiry.purpose,
            inquiry.stops,
            value=inquiry.value,
            alternatives=inquiry.alternatives,
            reason=inquiry.reason,
            due=j.due,
            decision=w.serial,
            household=j.household,
            ask=ask,
            seek=False,
            submit=submit,
        )
        if why:
            for wanted in inquiry.stops:
                if wanted.task and wanted.task.verb == "fetch":
                    for client in wanted.task.clients:
                        w.economy.water_limits[client] = why
            return False
    return True


def embark(
    w: World,
    n: str,
    purpose: str,
    stops: list[Stop],
    *,
    decision: int = 0,
    due: int = 0,
    directed: bool = False,
    household: bool = False,
    ask: Ask = disabled,
    inquiry: Inquiry | None = None,
    submit: Submit,
) -> Journey:
    """Register the intended sequence, never future consent, tools or yields."""
    if n in w.journeys or n in w.tasks or n in w.travel or n in w.suspended:
        raise Invalid("Finish or cancel the earlier activity first.")
    if any(stop.task and stop.task.verb == "travel" for stop in stops[:-1]):
        raise Invalid("Check the new surroundings after crossing.")
    if any(stop.review and (stop.task or index != len(stops) - 1) for index, stop in enumerate(stops)):
        raise Invalid("Reconsider before planning more work.")
    if not stops or any(
        s.task
        and (
            s.task.actor != n
            or s.task.verb == "move"
            or s.task.roles
            or s.task.started
            or s.task.journey
        )
        for s in stops
    ):
        raise Invalid("Choose uncommitted work for one traveler.")
    if n == w.player and not (directed or w.routines or household and w.provisions):
        raise Invalid("The traveler must decide.")
    directions.learn(w, n)
    quote = estimate(w, n, stops, due=due)
    source = w.emit(
        n,
        "travel decision",
        f"{n} intends to {purpose}." + (" Via " + ", ".join(quote.path) + "." if quote.path else ""),
        causes=[decision, *quote.sources],
        changes={
            "walk": quote.walking,
            "time": quote.duration,
            "burden": quote.cost,
            "effort": quote.effort,
        },
        until=w.at + quote.duration,
        audience=[n],
    )
    j = w.journeys[n] = Journey(
        town=w.people[n].town,
        started=w.at,
        inquiry=inquiry,
        purpose=purpose,
        source=source,
        decision=decision,
        stops=stops,
        expected=list(quote.path),
        due=due,
        directed=directed,
        household=household,
    )
    _select(w, n, source, ask, submit=submit)
    return j


def advance(
    w: World,
    t: Task,
    completed: bool,
    source: int,
    ask: Ask,
    *,
    interrupted: bool = False,
    submit: Submit,
) -> None:
    n = t.actor
    j = w.journeys.get(n)
    if not j or not t.journey or j.source != t.journey:
        return
    if interrupted:
        conclude(w, n, "The crossing was interrupted.", source, cancelled=True)
        return
    if n == w.player and not (j.directed or w.routines or j.household and w.provisions):
        conclude(w, n, "You have control of the next step.", source, cancelled=True)
        return
    review = False
    if t.verb == "move":
        if j.expected and t.item == j.expected[0]:
            j.expected.pop(0)
        if not completed or w.people[n].site != t.item:
            # A setback consumes the crossing. Never repeat it for another draw.
            if t.item not in j.unwilling:
                j.unwilling.append(t.item)
            review = True
    elif completed:
        j.stops.pop(0)
    else:
        conclude(w, n, "The planned activity could not be completed.", source)
        return
    _select(w, n, source, ask, review=review, submit=submit)


def consider(
    w: World,
    n: str,
    purpose: str,
    stops: list[Stop],
    *,
    value: int,
    due: int = 0,
    decision: int = 0,
    household: bool = False,
    ask: Ask = disabled,
    alternatives: int = 0,
    reason: str = "",
    seek: bool = True,
    inquiry: Inquiry | None = None,
    submit: Submit,
) -> str:
    """Weigh a particular journey against staying. Absence of a route is not a refusal."""
    p = w.people[n]
    if n in w.tasks or n in w.suspended or n in w.travel or n in w.journeys or n in w.civic.imprisoned:
        return "currently occupied"
    if n == w.player and not (w.routines or household and w.provisions):
        return "under player control"
    try:
        directions.learn(w, n)
        plan = estimate(w, n, stops, due=due)
    except (directions.Inaccessible, directions.Unknown) as exc:
        why = str(exc)
        known = p.directions.get(p.town)
        w.emit(
            n,
            "no directions" if isinstance(exc, directions.Unknown) else "route unavailable",
            f"{n} cannot set out to {purpose}. {why}",
            audience=[n],
            causes=[decision, known.seen if known else 0],
        )
        if seek and isinstance(exc, directions.Unknown) and (site := directions.directory(w, n)):
            search = Inquiry(
                purpose=purpose, stops=stops, value=value, alternatives=alternatives, reason=reason
            )
            return consider(
                w,
                n,
                f"look for directions to {purpose}",
                [Stop(destination="site:" + site)],
                value=value,
                due=due,
                decision=w.serial,
                household=household,
                ask=ask,
                alternatives=alternatives,
                reason=f"There is a directory at {site}.",
                seek=False,
                inquiry=search,
                submit=submit,
            )
        return why
    # Value, including duties to others, belongs to the person considering
    # this activity. Reserves, risk and travel time belong to the whole trip.
    stay = alternatives + max(0, 50 - p.health) // 2 + max(0, 2 - p.labor) * 3
    leaving = value - plan.cost
    depart = leaving > stay
    review = w.emit(
        n,
        "journey considered",
        (
            f"{n} is willing to {purpose}."
            if depart
            else f"{n} chose to stay instead of setting out to {purpose}."
        )
        + (f" {reason}" if reason else ""),
        choice="go" if depart else "stay",
        audience=[n],
        changes={"go": leaving, "stay": stay, "walk": plan.walking, "burden": plan.cost},
        causes=[decision, *plan.sources],
    )
    if not depart:
        return "chose to stay"
    journey = embark(
        w,
        n,
        purpose,
        stops,
        due=due,
        household=household,
        decision=review,
        ask=ask,
        inquiry=inquiry,
        submit=submit,
    )
    return "could not start" if journey.result and journey.result.status != "completed" else ""


def return_home(w: World, n: str, *, cause: int = 0, household: bool = False, submit: Submit) -> None:
    """Consider shelter after finishing, losing or declining the purpose of a trip."""
    from ..domain.presence import at_home, present
    from ..domain.state import DAY

    p = w.people[n]
    if at_home(w, n) or not present(w, n, p.town) or p.home not in w.economy.homes:
        return
    shelter = w.economy.homes[p.home]
    if shelter.town != p.town:
        return
    need = (
        12
        + int(w.weather[p.town] in {"rain", "frost", "storm"}) * 15
        + int(p.age < 18 or bool(p.known_children)) * 10
    )
    consider(
        w,
        n,
        "return home",
        [Stop(destination="home:" + p.home)],
        value=need,
        due=(w.day + 1) * DAY,
        decision=cause,
        household=household,
        reason="My household and shelter are there.",
        submit=submit,
    )


def with_return(
    w: World, t: Task, purpose: str, *, household: bool = False, ask: Ask = disabled, submit: Submit
) -> None:
    """Do the same work here, recording a proposed return when away from home."""
    from ..domain.presence import at_home

    n = t.actor
    if at_home(w, n) or n == w.player or n in w.suspended:
        submit(w, t, ask=ask)
        return
    p = w.people[n]
    embark(
        w,
        n,
        purpose,
        [Stop(destination="site:" + p.site, task=t), home(w, n)],
        decision=t.decision or t.cause,
        ask=ask,
        household=household,
        submit=submit,
    )
