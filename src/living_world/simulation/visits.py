"""Seeking an opportunity and choosing among the offers actually seen are different decisions."""

from ..domain.presence import at_service, present
from ..domain.state import DAY, Appointment, H, Need, Revisit, Stop, World
from . import directions, journeys, needs, timing
from .decisions import Ask
from .proposals import Submit


def employment(w: World, n: str, ask: Ask, *, submit: Submit) -> None:
    from .production import intention

    p = w.people[n]
    r = p.routine
    role = intention(p)
    diligence = p.traits.get("diligence", 50)
    income = 12 * int(p.coins < 9) + min(24, 4 * p.hunger)
    value = 22 + diligence // 5 + min(12, p.skills.get(role, 0) * 3) + income
    reserve = 12 + max(0, p.arrears // 2) + (100 - diligence) // 6 + int(p.age >= 65) * 28
    former = r.outcome
    why = journeys.consider(
        w,
        n,
        "look for work",
        [Stop(destination="market", review="work")],
        value=value,
        alternatives=reserve,
        decision=former,
        due=(w.day + 1) * DAY - H,
        reason="I need to earn." if income else f"I can offer my experience in {role}.",
        ask=ask,
        submit=submit,
    )
    if why:
        r.blocked = why
        if why == "chose to stay":
            r.day = w.day
            r.choice = "rest"
            r.reason = "keep the time the trip would take"
            r.source = w.serial
            r.considered = ["rest", "look for work"]
            r.eligible = r.considered.copy()
            r.disposition = "chose"
            r.unavailable = []
            r.chosen_by = "policy"
        return
    r.search = w.journeys[n].source


def supplies(w: World, n: str, need: int, *, submit: Submit) -> bool:
    if not (value := needs.provision_value(w, n, need)):
        return False
    why = journeys.consider(
        w,
        n,
        "look for provisions",
        [Stop(destination="market", review="provisions", seconds=H, effort=1)],
        value=value,
        due=(w.day + 1) * DAY,
        household=True,
        reason=f"I am short by {need} portions.",
        submit=submit,
    )
    return not why


def arrive(
    w: World, n: str, stop: Stop, arrival: int, decision: int, ask: Ask, *, submit: Submit
) -> None:
    """A visit makes observation possible. It cannot commit the person to a transaction."""
    from . import livelihoods, procurement, production

    p = w.people[n]
    town = p.town
    care = stop.review == "provisions"
    source = w.emit(
        n,
        "market visit",
        f"{n} looked for {stop.review} at the market.",
        causes=[arrival, decision],
        audience=[n],
    )
    prior = w.cause
    w.cause = source
    try:
        if at_service(w, n, "market") and production.can_work(w, n):
            if care:
                missing = needs.need(w, n)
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


def plan_ahead(w: World) -> None:
    """After going short, consider leaving in time for a regular collection."""
    e = w.economy
    schedules: tuple[tuple[Need, dict[str, int], str, tuple[int, ...]], ...] = (
        ("drink", e.dehydrated, "water", timing.DRINKS),
        ("food", e.danger, "market", timing.MEALS),
    )
    for topic, alerts, destination, rounds in schedules:
        for n, alert in alerts.items():
            p = w.people[n]
            if (
                not w.manages_needs(n)
                or p.age < 12
                or not present(w, n, p.town)
                or n in w.civic.imprisoned
                or at_service(w, n, destination)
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
                    causes=[alert, *route.evidence],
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
    assert meeting
    if not present(w, n, meeting.town) or not w.manages_needs(n):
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
            [Stop(destination=meeting.destination, effort=1)],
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


def defer(w: World, person: str, topic: Need) -> None:
    """A missed opportunity wakes a review when the conflicting activity is due."""
    p = w.people[person]
    actor = person if person in w.tasks or p.age >= 12 else p.guardian
    if actor not in w.tasks or any(q.person == person and q.topic == topic for q in w.revisit):
        return
    t = w.tasks[actor]
    if not w.at < t.due < (w.day + 1) * DAY:
        return
    source = w.emit(
        actor,
        "deferred",
        f"{actor} is occupied and must reconsider {topic} for {person} later.",
        causes=[t.cause],
        until=t.due,
        audience=[actor],
    )
    w.revisit.append(Revisit(actor=actor, person=person, topic=topic, source=source, due=t.due))


def reconsider(w: World, *, submit: Submit) -> None:
    """The prior deferral authorizes no new purchase, collection or participation."""
    from . import procurement, production, water

    queues: dict[str, dict[str, int]] = {}
    for q in sorted(w.revisit, key=lambda q: q.topic):
        if q.due > w.at:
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
        if not w.manages_needs(n) or not present(w, n, town) or k in w.tasks or k in w.suspended:
            continue
        if n != k and (p.guardian != k or not present(w, k, town, p.site)):
            continue
        if q.topic == "drink" and w.economy.drink_credit.get(n):
            continue
        short = needs.need(w, n)
        if q.topic == "food" and not short:
            continue
        prior = w.cause
        w.cause = w.emit(
            k,
            "reconsidered",
            f"{k} now has time to reconsider {q.topic} for {n}.",
            causes=[q.source],
            audience=[k],
        )
        try:
            if q.topic == "drink":
                queues.setdefault(town, {})[n] = w.cause
            elif n == k and production.can_work(w, n) and (w.day + 1) * DAY - w.at >= H:
                if at_service(w, n, "market"):
                    if task := procurement.personal(w, n, short, False):
                        task.decision = w.cause
                        journeys.with_return(w, task, "collect food", household=True, submit=submit)
                else:
                    supplies(w, n, short, submit=submit)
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
            water.retry(w, town, residents, list(claims), submit=submit)
        finally:
            w.cause = prior
