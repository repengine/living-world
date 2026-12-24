"""Personal reviews triggered by arrival, a missed round or an appointment."""

from ..domain import rations
from ..domain.deliberation import remind
from ..domain.presence import at_service, can_work, present, witness
from ..domain.state import DAY, Appointment, H, Meeting, Need, Revisit, Stop, World
from . import (
    access,
    assistance,
    attendance,
    commerce,
    contributions,
    dependents,
    directions,
    drinking,
    journeys,
    livelihoods,
    needs,
    procurement,
    timing,
    visits,
)
from .decisions import Ask
from .proposals import Arrival, Submit


def arrive(w: World, visit: Arrival, ask: Ask, *, submit: Submit) -> None:
    """A visit makes observation possible. It cannot commit the person to a transaction."""
    n, stop = visit.actor, visit.stop

    if meeting := stop.meeting:
        if meeting.purpose == "promise":
            assistance.follow(w, n, meeting, visit.event, submit=submit, arrived=True)
        else:
            dependents.returned(w, n, meeting, visit.event, ask, submit=submit)
        return
    if stop.review == "personal":
        # A review after the other arrivals can still lead to declining or looking elsewhere.
        source = w.emit(
            n,
            "inquiry",
            f"I came to check the terms at the {stop.destination}.",
            audience=[n],
            causes=[visit.event, visit.decision],
        )
        remind(w, n, source)
        return
    if stop.review == "shelter":
        from . import recovery

        if stop.sleep:
            recovery.choose(w, n, stop.sleep, visit.event, submit=submit)
        return
    if stop.review == "materials":
        from . import maintenance

        if damage := stop.mending:
            seen = w.emit(
                n,
                "supply visit",
                f"{n} looked for materials for {damage.item}.",
                audience=[n],
                causes=[visit.event, visit.decision, damage.source],
            )
            if not maintenance.undertake(w, n, damage, source=seen, submit=submit):
                journeys.return_home(w, n, cause=w.serial, submit=submit)
        return
    if stop.review == "trade":
        if not at_service(w, n, "market"):
            w.emit(n, "unfilled order", "The market has moved.", audience=[n], causes=[visit.event])
            return
        commerce.review(w, w.people[n].town, n, visit.event, ask, submit=submit)
        return
    if stop.review == "relief":
        if not at_service(w, n, "market"):
            w.emit(
                n,
                "relief unavailable",
                "The meal table has moved.",
                audience=[n],
                causes=[visit.event, visit.decision],
            )
            return
        for k in (n, *visit.companions):
            if at_service(w, k, "market"):
                access.book(w, k).inquiry = w.emit(
                    k,
                    "relief visit",
                    f"{k} reached the stalls to look for relief.",
                    audience=[k],
                    causes=[visit.event, visit.decision],
                )
        return
    if stop.review == "household":
        contributions.consider(w, n, arrival=visit.event, submit=submit)
        return
    p = w.people[n]
    town = p.town
    care = stop.review == "provisions"
    source = w.emit(
        n,
        "market visit",
        f"{n} looked for {stop.review} at the market.",
        causes=[visit.event, visit.decision],
        audience=[n],
    )
    prior = w.cause
    w.cause = source
    try:
        if at_service(w, n, "market") and can_work(w, n):
            if care:
                missing = rations.need(w, n)
                if missing and (task := procurement.personal(w, n, missing, False)):
                    task.decision = source
                    journeys.with_return(w, task, "collect provisions", household=True, submit=submit)
                    return
            elif p.routine.day != w.day and w.economy.days_worked.get(n) != w.day:
                view = livelihoods.forecast(w, town)
                p.routine.reported = source
                livelihoods.choose(
                    w,
                    n,
                    livelihoods.notice(w, town, w.population()[town], view),
                    ask,
                    view,
                    submit=submit,
                )
                if n in w.tasks:
                    return
        event = w.emit(
            n, "left market", f"{n} left without taking up an offer for {stop.review}.", audience=[n]
        )
        journeys.return_home(w, n, cause=event, household=care, submit=submit)
    finally:
        w.cause = prior


def setback(w: World, n: str, last: Stop, source: int, *, submit: Submit) -> None:
    """A lost opportunity can require a new choice before the next regular review."""
    if last.sleep:
        from . import recovery

        last.sleep.tried.append(last.destination)
        recovery.choose(w, n, last.sleep, source, submit=submit)
        return
    p = w.people[n]
    t = last.task
    if (
        not t
        or not t.agreement
        or t.collected
        or n == w.player
        or t.verb not in {"provide", "answer"}
        or not last.destination.startswith("site:")
    ):
        return
    k = t.target
    site = last.destination.removeprefix("site:")
    if p.site == site:
        return
    if t.verb == "provide":
        plan = w.care_plans.get(k)
        if not plan or plan.carer != n or plan.decision != t.agreement or not plan.report:
            return
        meeting = Meeting(person=k, purpose="care", source=plan.decision)
        due = (plan.day + 1) * DAY
        value = 40 + dependents.concern_for(w, n, plan.report.hunger)
        stay = dependents.self_care(w, n)
    else:
        view = p.requests.get(k)
        if not view or view.source != t.agreement or not view.promised or not view.may_answer(w.at):
            return
        meeting = Meeting(person=k, purpose="promise", source=view.promised)
        due = view.due
        value = assistance.interest(w, view, n)
        stay = assistance.KEEP_TIME
    journeys.consider(
        w,
        n,
        f"check with {k} after the failed collection",
        [attendance.meeting(site, meeting)],
        value=value,
        alternatives=stay,
        decision=source,
        due=due,
        reason=f"We agreed to meet at {site}.",
        submit=submit,
    )


def plan_ahead(w: World) -> None:
    """Open the new day's collection rounds to those who went short."""
    _rounds(w)


def _rounds(w: World, later: Revisit | None = None) -> None:
    """At a review only the remaining rounds and the person's own sightings matter."""
    e = w.economy
    schedules: tuple[tuple[Need, dict[str, int], str, tuple[int, ...]], ...] = (
        ("drink", e.dehydrated, "water", timing.DRINKS),
        ("food", e.danger, "market", timing.MEALS),
    )
    for topic, alerts, destination, rounds in schedules:
        for n, alert in alerts.items():
            if later and later.person != n:
                continue
            p = w.people[n]
            if not w.manages_needs(n) or p.age < 12 or n in w.civic.imprisoned:
                continue
            if not witness(w, n):
                visits.defer(w, n, "departures")
                continue
            if (
                at_service(w, n, destination)
                or not needs.need_to_travel(w, n, topic)
                or any(q.person == n and q.topic == topic for q in w.revisit)
            ):
                continue
            directions.learn(w, n)
            for hour in rounds:
                by = w.day * DAY + hour * H
                try:
                    due, route = directions.departure(w, n, destination, by)
                except (directions.Unknown, directions.Inaccessible):
                    continue
                if not route.seconds:
                    break
                source = w.emit(
                    n,
                    "appointment",
                    f"{n} wants to arrive in time for the next {topic} collection.",
                    audience=[n],
                    until=due,
                    causes=[alert, *route.evidence, later.source if later else 0],
                    changes={"walk": route.seconds, "arrival": by},
                )
                w.revisit.append(
                    Revisit(
                        person=n,
                        actor=n,
                        topic=topic,
                        source=source,
                        due=due,
                        appointment=Appointment(town=p.town, destination=destination, by=by),
                    )
                )
                break


def approach(w: World, q: Revisit, *, submit: Submit) -> None:
    n = q.actor
    meeting = q.appointment
    assert meeting and (q.topic == "drink" or q.topic == "food")
    if not witness(w, n) and n in w.tasks and w.manages_needs(n):
        visits.defer(w, n, "departures")
        return
    if not witness(w, n, meeting.town) or not w.manages_needs(n):
        why = "no longer available"
    elif at_service(w, n, meeting.destination):
        why = "already there"
    elif not (value := needs.need_to_travel(w, n, q.topic)):
        why = "no further need to travel"
    else:
        why = journeys.consider(
            w,
            n,
            f"join the {q.topic} queue on time",
            [Stop(destination=meeting.destination, effort=1, seeks=q.topic)],
            due=meeting.by,
            decision=q.source,
            household=True,
            value=value,
            reason="I went short before.",
            seek=False,
            submit=submit,
        )
        if not why:
            return
    w.emit(
        n,
        "appointment reviewed",
        f"{n} did not leave for the {q.topic} round. {why}.",
        audience=[n],
        causes=[q.source],
    )


def reconsider(w: World, ask: Ask, *, submit: Submit) -> None:
    """The prior deferral authorizes no new purchase, collection or participation."""

    queues: dict[str, dict[str, int]] = {}
    missed: dict[str, str] = {}
    for q in sorted(w.revisit, key=lambda q: q.topic):
        if q.due > w.at or q not in w.revisit:
            continue
        if q.appointment:
            w.revisit.remove(q)
            approach(w, q, submit=submit)
            continue
        n, k = q.person, q.actor
        p = w.people[n]
        town = p.town
        if k in w.tasks and w.at < w.tasks[k].due < (w.day + 1) * DAY:
            q.due = w.tasks[k].due
            continue
        w.revisit.remove(q)
        if q.topic == "departures":
            _rounds(w, q)
            continue
        if q.topic == "promise":
            assistance.follow(
                w, k, Meeting(person=n, purpose="promise", source=q.source), q.source, submit=submit
            )
            continue
        if q.topic == "appeal":
            from . import outreach

            a = w.appeals.get(n)
            if a and a.source < q.source and q.waiting_for in a.witnesses:
                outreach.reconsider(w, a, q.source, submit=submit, missed=q.waiting_for)
            continue
        if q.topic == "trade":
            commerce.review(w, town, n, q.source, ask, submit=submit)
            continue
        if q.topic == "care":
            dependents.consider(w, n, ask, after=q.source, submit=submit)
            continue
        if not w.manages_needs(n) or not present(w, n, town) or k in w.tasks or k in w.suspended:
            continue
        if n != k and (p.guardian != k or not present(w, k, town, p.site)):
            continue
        if q.topic == "drink" and w.economy.drink_credit.get(n):
            continue
        if q.waiting_for:
            missed[n] = q.waiting_for
        short = rations.need(w, n)
        if q.topic == "food" and not short:
            continue
        prior = w.cause
        w.cause = w.emit(
            k,
            "reconsidered",
            f"{n} went without the expected drink from {q.waiting_for}."
            if q.waiting_for
            else f"{k} now has time to reconsider {q.topic} for {n}.",
            causes=[q.source],
            audience=[k],
        )
        try:
            if q.topic == "household":
                contributions.consider(w, n, arrival=w.cause, submit=submit)
            elif q.topic == "drink":
                queues.setdefault(town, {})[n] = w.cause
            elif n == k and can_work(w, n) and w.at % DAY <= timing.LAST_SHOP:
                if at_service(w, n, "market"):
                    if task := procurement.personal(w, n, short, False):
                        task.decision = w.cause
                        journeys.with_return(w, task, "collect food", household=True, submit=submit)
                else:
                    visits.supplies(w, n, short, submit=submit)
        finally:
            w.cause = prior

    # Restore the same queue and household grouping as a regular water
    # round. Multiple dependents can share a carrier's single trip.
    for town, claims in queues.items():
        residents = [n for n in w.living() if w.people[n].town == town and n not in w.travel]
        prior = w.cause
        w.cause = w.emit(
            "",
            "collection review",
            "Time has opened up for a drinking round.",
            town=town,
            causes=list(claims.values()),
            audience=[],
        )
        try:
            drinking.retry(w, town, residents, list(claims), missed=missed, submit=submit)
        finally:
            w.cause = prior
