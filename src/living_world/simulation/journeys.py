"""Chosen local journeys are interrupted, resumed and completed on the ordinary clock."""

from __future__ import annotations

from ..domain.presence import enough_effort
from ..domain.state import DAY, H, Inquiry, Invalid, Journey, JourneyIntent, Stop, Task, World
from ..domain.ways import Party
from . import (
    agenda,
    attendance,
    directions,
    errands,
    geography,
    housing,
    notices,
    parties,
    passage,
    surveys,
    timing,
)
from .decisions import Ask, disabled
from .itineraries import estimate, home
from .needs import home_value
from .outcomes import conclude, finish_journey
from .proposals import Arrival, Submit


def destination_key(w: World, t: Task) -> str:
    """A search can begin on a personal lead without predicting access on arrival."""
    if key := geography.venue(w, t):
        return key
    if t.verb == "inspect":
        return notices.lead(w, t.actor, t.item)
    return ""


def destination(w: World, t: Task) -> Stop:
    """Estimate the visit before seeing local terms. No distant reservations."""
    if t.verb in {"shelter", "relocate", "send", "return"}:
        from .residence import proposal

        move = proposal(w, t)
        if move.kind != "request":
            raise Invalid("Complete preparations with the traveling party before setting out.")
        t = t.model_copy(update={"move": move})
    key = destination_key(w, t)
    if not key:
        raise Invalid("There is no known destination for that activity.")
    intent = t.model_copy(deep=True, update={"travel_to": False, "due": 0, "cause": 0})
    seconds = timing.MINUTES.get(t.verb, 0) * 60
    if t.verb == "travel":
        seconds = passage.duration(w, t.actor)
    elif t.requested_work or t.verb in {
        "leave",
        "migrate",
        "shelter",
        "relocate",
        "send",
        "return",
        "redeem",
        "swap",
        "teach",
        "care",
        "carry",
        "fetch",
        "supervise",
    }:
        return timing.labor(key, t.units if t.verb == "supervise" else 1, intent)
    elif t.verb in {"prospect", "build", "repair"}:
        from .water import PROJECT_HOURS

        return timing.labor(key, PROJECT_HOURS if key == "water" else timing.MENDING_HOURS, intent)
    elif t.verb in {"give", "aid", "repay", "fulfill", "claim", "lodge"}:
        seconds = attendance.HANDOFF
    elif t.verb in geography.CONSIGNMENTS or t.verb in {
        "write",
        "intercept",
        "buy",
        "sell",
        "store",
        "retrieve",
    }:
        return timing.labor(key, 1, intent)
    return Stop(destination=key, task=intent, seconds=seconds)


def sequence(
    w: World, n: str, purpose: str, tasks: list[Task], *, decision: int, submit: Submit
) -> Journey:
    """A decision to undertake several steps confers no rights on the next one."""
    stops = [destination(w, t) for t in tasks]
    for stop in stops:
        if stop.destination.startswith("person:"):
            directions.learn(w, n, encounter=stop.destination.removeprefix("person:"))
    return embark(
        w,
        n,
        purpose,
        stops,
        decision=decision,
        antecedents=[t.cause for t in tasks if t.cause],
        submit=submit,
    )


def approach(w: World, t: Task, ask: Ask, *, submit: Submit) -> bool:
    """A directed attempt may authorize finding its venue. Staying local is still possible."""
    n = t.actor
    step = destination(w, t)
    if step.destination.startswith("person:"):
        directions.learn(w, n, encounter=step.destination.removeprefix("person:"))
        # Public directories cannot locate a particular person.
        directions.known(w, n, step.destination)
    if geography.address(w, w.people[n].town, step.destination) == w.people[n].site:
        return False
    trip = embark(
        w,
        n,
        t.verb,
        [step],
        decision=t.decision or t.cause,
        directed=n == w.player,
        ask=ask,
        submit=submit,
    )
    t.cause = trip.source
    return True


def _select(w: World, n: str, source: int, ask: Ask, *, review: bool = False, submit: Submit) -> bool:
    """Rebuild each leg from personal evidence. Bind the proposed action only upon arrival."""

    j = w.journeys[n]
    p = w.people[n]
    companions = tuple(j.party.others) if j.party else ()
    while j.stops:
        stop = j.stops[0]
        if stop.optional and all(s.optional for s in j.stops):
            finish_journey(w, n, j, "completed", source)
        try:
            if j.town != p.town:
                raise Invalid("I have left the settlement.")
            # Recheck the immediate destination even for an optional return.
            if j.party:
                parties.check(w, j.party)
            try:
                route = directions.route(
                    w, n, stop.destination, avoid=tuple(j.unwilling), companions=companions
                )
            except directions.Unknown as exc:
                if stop.destination.startswith("person:"):
                    person = stop.destination.removeprefix("person:")
                    raise Invalid(f"I cannot find {person} here.") from exc
                if (
                    not j.onward
                    and j.party
                    and j.party.invitation
                    and (board := directions.directory(w, n))
                ):
                    j.stops.insert(0, Stop(destination="site:" + board))
                    # The remainder is unknown until arrival at the directory.
                    j.expected = list(
                        directions.route(w, n, j.stops[0].destination, companions=companions).legs
                    )
                    review = False
                    continue
                raise
            if j.due and w.at + route.seconds + stop.seconds > j.due:
                raise directions.Inaccessible("There is too little time left.")
            if not enough_effort(p, route.seconds, stop.effort):
                raise directions.Inaccessible("Too little strength to continue.")
            if review or list(route.legs) != j.expected[: len(route.legs)]:
                # An unexpected closure or a changed notice can make the rest
                # of the trip infeasible even if the first leg is still open.
                remaining = estimate(
                    w, n, j.stops, due=j.due, avoid=tuple(j.unwilling), companions=companions
                )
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
                    w.journeys.pop(n)
                    finish_journey(w, n, j, "completed", source)
                    submit(w, Arrival(n, stop, source, j.decision, companions), ask=ask)
                    return True
                if stop.task is None:
                    j.stops.pop(0)
                    review = True
                    continue
                task = stop.task.model_copy(deep=True)
                if seen := errands.reconsider(w, task, source):
                    w.journeys.pop(n)
                    finish_journey(
                        w, n, j, "superseded", seen, "The original delivery is no longer needed."
                    )
                    return False
                if task.verb in {"work", "fetch", "carry"}:
                    source = surveys.inspect(w, n, source)
                if (
                    task.verb == "fetch"
                    and task.routine
                    and task.proof != "jar"
                    and w.at % DAY < timing.DRINKS[-1] * H
                    and (observation := surveys.current_service(w, n, "water"))
                    and observation.rationed
                ):
                    raise Invalid("The supply is short. Wait for the ordinary drinking round.")
                if task.verb == "work" and task.travel_to:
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
                declined = bool(w.events and w.events[-1].kind in {"declined", "unneeded delivery"})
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
    finish_journey(w, n, j, "completed", source)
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
            party=j.party,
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


def _intent(stops: list[Stop], inquiry: Inquiry | None, decision: int = 0) -> JourneyIntent:
    # In particular, looking for directions can advance an existing care
    # decision. Evidence motivating a fresh search is not an assignment.
    plans = inquiry.stops if inquiry else stops
    bindings = [s.task.decision for s in plans if s.task and not s.optional and s.task.decision]
    if decision:
        bindings.append(decision)
    return JourneyIntent(decisions=list(dict.fromkeys(bindings)), inquiry=bool(inquiry))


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
    party: Party | None = None,
    onward: Stop | None = None,
    antecedents: list[int] | None = None,
    submit: Submit,
) -> Journey:
    """Register the intended sequence, never future consent, tools or yields."""
    if n in w.journeys or n in w.tasks or n in w.travel or n in w.suspended:
        raise Invalid("Finish or cancel the earlier activity first.")
    if party:
        if party.leader != n or not party.local_stop and any(stop.review for stop in stops):
            raise Invalid("The company needs one agreed purpose.")
        if party.local_stop:
            purpose_stops = inquiry.stops if inquiry else stops
            if (
                len(purpose_stops) != 1
                or purpose_stops[0].destination != party.local_stop
                or purpose_stops[0].task
                or onward
                or inquiry
                and stops != [Stop(destination="site:" + directions.directory(w, n))]
            ):
                raise Invalid("The escort agreed only to walk to one local destination.")
        parties.check(w, party)
    if onward and (
        not party
        or not party.invitation
        or not stops
        or not stops[-1].task
        or stops[-1].task.verb != "travel"
        or not onward.task
        or onward.task.verb != "admit"
        or onward.task.actor != n
    ):
        raise Invalid("An onward visit needs a crossing and an invitation.")
    companions = tuple(party.others) if party else ()
    if any(
        stop.task and stop.task.verb in {"travel", "leave", "return", "relocate", "send", "evacuate"}
        for stop in stops[:-1]
    ):
        raise Invalid("Reconsider the surroundings after departure.")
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
    intent = _intent(stops, inquiry, decision)
    directions.learn(w, n)
    try:
        quote = estimate(w, n, stops, due=due, companions=companions)
    except directions.Unknown:
        # An explicit undertaking already authorizes seeking its source. It
        # cannot authorize guessing the address, bypassing a permit or
        # exploring an unknown endpoint named only as a place.
        directory = directions.directory(w, n)
        if not directory or inquiry or not party and stops[0].destination.startswith("site:"):
            raise
        waypoint = Stop(destination="site:" + directory)
        quote = estimate(w, n, [waypoint], due=due, companions=companions)
        stops = [waypoint, *stops]
        decision = w.emit(
            n,
            "seeking directions",
            f"{n} needs to check the directory at {directory} before continuing.",
            causes=[decision, *quote.sources],
            audience=[n],
        )
    source = w.emit(
        n,
        "travel decision",
        f"{n} intends to {purpose}." + (" Via " + ", ".join(quote.path) + "." if quote.path else ""),
        causes=[
            decision,
            party.source if party else 0,
            *quote.sources,
            *intent.decisions,
            *(antecedents or []),
        ],
        journey_intent=intent,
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
        party=party,
        onward=onward,
        purpose=purpose,
        source=source,
        decision=decision,
        stops=stops,
        expected=list(quote.path),
        due=due,
        directed=directed,
        household=household,
    )
    for offer, k, site, at in quote.meetings:
        attendance.expect(w, offer, k, site, at, source)
    _select(w, n, source, ask, submit=submit)
    return j


def relocate(w: World, group: Party, decision: int, *, submit: Submit) -> None:
    """Start the walk only after preparation has a receipt and everyone is released."""
    terms = group.invitation
    assert terms
    leader = group.leader
    remote = w.people[leader].town != group.destination
    home = Stop(
        destination="site:" + terms.site,
        task=Task(actor=leader, verb="admit", item=terms.home, agreement=group.source),
    )
    stops = (
        [
            Stop(
                destination="crossing",
                task=Task(actor=leader, verb="travel", item=group.destination),
                seconds=passage.duration(w, leader),
            )
        ]
        if remote
        else [home]
    )
    try:
        embark(
            w,
            leader,
            f"move to {terms.home}",
            stops,
            decision=decision,
            directed=leader == w.player,
            party=group,
            onward=home if remote else None,
            submit=submit,
        )
    except Invalid as exc:
        refusal = w.emit(
            leader,
            "lodging unavailable",
            f"The travelers cannot set out. {exc}",
            audience=group.members,
            causes=[decision],
            urgent=True,
        )
        housing.release(w, group, failure=refusal)


def advance(
    w: World,
    t: Task,
    completed: bool,
    source: int,
    ask: Ask,
    *,
    submit: Submit,
) -> None:
    n = t.actor
    j = w.journeys.get(n)
    if not j or not t.journey or j.source != t.journey:
        return
    # A declaration can initiate work led by the other participant.
    # Continue from the traveler's attendance receipt, not the request.
    if completed and t.requested_work:
        if (attending := w.tasks.get(n)) and attending.answers(t):
            attending.journey = j.source
            attending.decision = j.decision
        else:
            last = w.current_event(source)
            declined = last is not None and last.kind == "declined"
            conclude(w, n, "The request did not lead to shared work.", source, declined=declined)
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
        if t.delivery:
            errands.acquired(j, t, source)
        j.stops.pop(0)
        if t.verb == "travel" and j.onward:
            j.town = w.people[n].town
            j.stops.append(j.onward)
            j.onward = None
            j.expected.clear()
            j.unwilling.clear()
            directions.learn(w, n)
            review = True
    else:
        conclude(w, n, "The planned activity could not be completed.", source)
        return
    if n == w.player and not (j.directed or w.routines or j.household and w.provisions):
        # Taking control prevents further voluntary activity. Register an
        # already agreed arrival when the just-completed step reached the door.
        if j.stops and not (
            j.party
            and j.party.invitation
            and j.stops[0].task
            and j.stops[0].task.verb == "admit"
            and j.party.invitation.site == w.people[n].site
        ):
            conclude(w, n, "You have control of the next step.", source, cancelled=True)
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
    party: Party | None = None,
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
        companions = tuple(party.others) if party else ()
        plan = estimate(w, n, stops, due=due, companions=companions)
    except (directions.Inaccessible, directions.Unknown) as exc:
        why = str(exc)
        known = p.directions.get(p.town)
        site = directions.directory(w, n) if seek and isinstance(exc, directions.Unknown) else ""
        stopped = _intent(stops, inquiry)
        stopped.status = "blocked"
        w.emit(
            n,
            "no directions" if isinstance(exc, directions.Unknown) else "route unavailable",
            f"{n} cannot set out to {purpose}. {why}",
            audience=[n],
            causes=[decision, known.seen if known else 0, *stopped.decisions],
            journey_intent=None if site else stopped,
        )
        if site:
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
                party=party,
                submit=submit,
            )
        return why
    # Value, including duties to others, belongs to the person considering
    # this activity. Reserves, risk and travel time belong to the whole trip.
    stay = alternatives + max(0, 50 - p.health) // 2 + max(0, 2 - p.labor) * 3
    loss = agenda.Loss(0, ())
    if stops and (stops[0].review or stops[-1].optional or stops[0].seeks):
        loss = agenda.Agenda(w, n, seeking=stops[0].seeks).displaced(plan)
        if loss.forgone:
            reason += " I risk missing " + " and ".join(loss.forgone) + "."
    leaving = value - plan.cost - loss.value
    depart = leaving > stay
    refusal = _intent(stops, inquiry)
    refusal.status = "declined"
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
        changes={
            "go": leaving,
            "stay": stay,
            "walk": plan.walking,
            "burden": plan.cost,
            "opportunity cost": loss.value,
        },
        causes=[decision, *plan.sources, *refusal.decisions, *loss.sources],
        journey_intent=None if depart else refusal,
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
        party=party,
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
    need = home_value(w, n)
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
    if t.batch:
        hours = t.batch.hours
    elif t.verb in {"provision", "redeem", "swap"} and not t.target:
        hours = 1
    else:
        raise Invalid("Estimate the work or collection before planning the return.")
    work = timing.labor("site:" + w.people[n].site, hours, t)
    embark(
        w,
        n,
        purpose,
        [work, home(w, n)],
        decision=t.decision or t.cause,
        ask=ask,
        household=household,
        submit=submit,
    )
