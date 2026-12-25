"""Move to the first physical, social or personal boundary, independent of wall time."""

from __future__ import annotations

from ..domain import agreements
from ..domain.agreements import open_business
from ..domain.presence import at_service, present, witness
from ..domain.state import DAY, Crossing, H, Invalid, Stop, Task, World, draw
from ..domain.ways import Party
from . import (
    activities,
    ambitions,
    appeals,
    appointments,
    arrivals,
    assistance,
    attendance,
    attribution,
    bargains,
    carriage,
    commerce,
    conflict,
    contributions,
    conversation,
    correspondence,
    dependents,
    dining,
    directions,
    disclosures,
    discovery,
    drinking,
    economy,
    errands,
    exchange,
    freight,
    geography,
    intake,
    journeys,
    kin,
    letterwriting,
    livelihoods,
    maintenance,
    making,
    meals,
    needs,
    occupation,
    outcomes,
    parties,
    passage,
    payments,
    plans,
    politics,
    preservation,
    procurement,
    provision,
    reconsideration,
    recovery,
    reflection,
    relationships,
    relief,
    replies,
    residence,
    shipping,
    social,
    staffing,
    stays,
    survival,
    tenders,
    timing,
    visits,
    water,
    ways,
)
from . import notebook as journal
from .decisions import Ask, disabled
from .proposals import Arrival


def travel(
    w: World,
    n: str,
    town: str,
    *,
    journey: int = 0,
    cause: int = 0,
    decision: int = 0,
) -> Crossing:
    """Validate everyone at the crossing before spending a single travel portion."""
    group = parties.current(w, Task(actor=n, verb="travel", item=town, journey=journey))
    if group:
        parties.check(w, group)
        if group.destination != town:
            raise Invalid("That is not the agreed crossing.")
    people = group.members if group else [n]
    for traveler in people:
        passage.check(w, traveler, town)
    hours = passage.duration(w, n) // H
    for traveler in people:
        p = w.people[traveler]
        t = Crossing(
            actor=traveler,
            verb="travel",
            town=p.town,
            origin=p.site,
            item=town,
            started=w.at,
            due=w.at + hours * H,
            agreement=journey if group else 0,
            journey=journey if traveler == n else 0,
            decision=decision,
        )
        t.cause = w.emit(
            traveler,
            "journey",
            f"{traveler} leaves for {town}. The road will take {hours} hours.",
            until=t.due,
            causes=[cause, decision, journey],
            engagement=t.engagement(),
        )
        w.travel[traveler] = t
        w.economy.travelers[traveler] = t.cause
        t.stopover = passage.refreshment(w, t)
        if t.stopover:
            begin(w, t.stopover)
    return w.travel[n]


def deliver(w: World, t: Task, ask: Ask = disabled) -> Party | None:
    n = t.actor
    if t.verb not in timing.POSTURES:
        t.require_completion(w)
    p = w.people[n]
    if not p.alive or (n in w.travel and not w.during_crossing(t)) or (p.away and t.verb != "return"):
        raise Invalid("This action cannot be completed here.")
    if n in w.civic.imprisoned and t.verb not in {"resist", "yield", "petition", "rest"}:
        raise Invalid("You are still in custody.")
    if t.verb in stays.VERBS:
        stays.complete(w, t)
        return None
    if t.verb == "quote":
        bargains.complete(w, t)
        return None
    if t.verb in residence.VERBS:
        return residence.complete(w, t)
    if t.verb in staffing.VERBS:
        staffing.deliver(w, t, ask, submit=begin)
        return None
    if t.verb == "study":
        from .instruction import request_lesson

        request_lesson(w, t, ask, submit=begin)
        return None
    if t.verb == "collect":
        from .custody import deliver as collect

        collect(w, t)
        return None
    if t.verb == "fetch":
        water.fetch(w, t)
        return None
    if t.verb == "speak":
        conversation.speak(w, t, ask)
        return None
    if t.verb == "repair road" or t.commission:
        from .publicworks import complete

        complete(w, t)
    elif t.verb == "meet":
        social.meet(w, t)
    elif t.verb == "teach":
        from .instruction import lesson

        lesson(w, t)
    elif t.verb == "donate":
        from ..domain.accounts import transfer

        transfer(w, n, p.town + " market", "coins", t.units)
        w.emit(
            n,
            "gift",
            f"{n} puts {t.units} coins towards the market stores.",
            public=True,
            changes={"coins": -t.units},
        )
    elif t.verb in making.ACTIONS:
        making.deliver(w, t)
    elif t.verb == "move":
        ways.arrive(w, t)
        occupation.account_time(w, t, final=True)
    elif t.verb in ways.PERMISSIONS:
        ways.decide(w, t)
    elif t.verb == "express":
        from ..domain.ways import expressive

        if not expressive(t.item):
            raise Invalid("Clarify what you intend.")
        w.emit(
            n,
            "expression",
            f"{n} took time to {t.item}.",
            audience=[
                k for k in w.living() if w.people[k].site == p.site and w.people[k].town == p.town
            ],
        )
    elif t.verb == "rest":
        recovery.complete(w, t)
    elif t.verb == "record":
        journal.write(w, t)
    elif t.verb == "consult":
        journal.consult(w, t)
    else:
        if t.verb == "ask about harm":
            reflection.ask_about_harm(w, t)
            return None
        if t.verb == "write":
            correspondence.post(w, t)
            return None
        if t.verb == "intercept":
            correspondence.intercept(w, t)
            return None
        if t.verb in {"supervise", "care"}:
            kin.care(w, t)
            return None
        if t.verb == "seek meals":
            dependents.request(w, t, submit=begin)
            return None
        if t.verb in carriage.HANDLING:
            carriage.deliver(w, t)
            return None
        if t.verb in geography.CONSIGNMENTS:
            shipping.finish(w, t)
            return None
        if t.verb == "claim":
            relief.pickup(w, t)
            return None
        if t.verb in procurement.ORDERS:
            procurement.supply(w, t)
            return None
        if t.verb == "prepare":
            meals.finish(w, t)
            return None
        if t.verb in {"buy", "sell"}:
            exchange.trade(w, t)
            return None
        if t.verb in geography.EXCHANGES:
            exchange.complete(w, t)
            return None
        if t.verb == "employment":
            exchange.finish(w, t)
            return None
        if t.verb == "lease":
            livelihoods.lease(w, t)
            return None
        if t.verb == "work":
            livelihoods.perform_shift(w, t)
            return None
        if t.verb in politics.VERBS:
            politics.perform(w, t, submit=begin)
            return None
        if t.verb in appeals.VERBS:
            appeals.act(w, t, submit=begin)
        elif t.verb in economy.VERBS:
            economy.perform(w, t)
        elif t.verb in social.VERBS:
            social.perform(w, t, submit=begin)
        else:
            raise Invalid("That method needs clarification.")
    return None


def turn_back(w: World, n: str, *, cause: int = 0) -> None:
    trip = w.travel.get(n)
    if not trip or trip.interrupted:
        raise Invalid("You are not on the outward journey.")
    party = [
        k for k, t in w.travel.items() if k == n or trip.agreement and t.agreement == trip.agreement
    ]
    for k in party:
        leg = w.travel[k]
        if leg.stopover:
            occupation.stop(w, k, source=leg.cause)
        elapsed = w.at - leg.started
        leg.due = w.at + elapsed
        leg.interrupted = w.emit(
            k,
            "return journey",
            f"{k} turns back. Retracing the road will take {elapsed // 60} minutes.",
            until=leg.due,
            causes=[leg.cause, leg.agreement, cause],
        )
    if w.at == trip.started:
        _arrival(w, n)


def _arrival(w: World, n: str) -> None:
    """Arrival, reversal and death each close exactly one accepted crossing."""
    t = w.travel[n]
    dest = t.destination
    if not t.interrupted and w.blocked.get("road", 0) > w.day:
        src = w.emit(
            n,
            "delay",
            f"The road to {dest} is blocked. {n} must turn back.",
            urgent=True,
            causes=[t.cause],
        )
        turn_back(w, n, cause=src)
        return
    # Publish the whole arrival before anyone can start an onward walk.
    members = [
        k for k, leg in w.travel.items() if k == n or t.agreement and leg.agreement == t.agreement
    ]
    finished = [passage.close(w, k) for k in members]
    for leg in finished:
        freight.inspect(w, leg.actor, leg.cause)
        if leg.journey and not leg.interrupted:
            journeys.advance(w, leg, True, w.serial, disabled, submit=begin)


def begin(w: World, t: Task | Arrival, *, ask: Ask = disabled, then: tuple[Task, ...] = ()) -> None:
    """Submit work or request a new choice at the end of an approach."""
    if isinstance(t, Arrival):
        if then:
            raise Invalid("An arrival requires a fresh decision.")
        appointments.arrive(w, t, ask, submit=begin)
        return
    n = t.actor
    if n not in w.people:
        raise Invalid("Choose a resident.")
    on_road = w.during_crossing(t)
    if (n in w.tasks and not activities.responding(w, t)) or (n in w.travel and not on_road):
        raise Invalid("Finish the current activity first.")
    if then:
        methods = [t, *then]
        purpose = " then ".join(f"{step.verb} {step.item}".strip() for step in methods)
        undertaking = journeys.sequence(w, n, purpose, methods, decision=t.decision, submit=begin)
        t.cause = undertaking.source
        return
    if t.travel_to:
        replies.identify(w, t, delayed=True)
    if (
        not t.journey
        and (t.verb == "dispatch" or t.verb == "purchase" and (t.travel_to or t.agreement))
        and not at_service(w, n, "landing")
    ):
        commerce.arrange(w, t, ask, submit=begin)
        return
    if not errands.confirmed(w, t):
        return
    if t.delivery and not t.journey:
        steps = errands.stops(w, t)
        j = journeys.embark(
            w,
            n,
            f"bring {t.handoff_item} to {t.delivery.recipient}",
            steps,
            decision=t.decision or t.cause,
            directed=n == w.player,
            due=t.delivery.deadline,
            ask=ask,
            submit=begin,
        )
        t.cause = j.source
        return
    if t.verb == "travel":
        if t.agreement:
            raise Invalid("A crossing with others needs an agreed journey.")
        if t.units != 1:
            raise Invalid("Choose one crossing at a time.")
        if not t.journey:
            passage.check(w, n, t.item, departure=False)
    if t.verb == "work" and t.travel_to:
        visits.start_work(w, t, ask, submit=begin)
        return
    if not t.journey and (t.travel_to or t.verb in {"travel", "leave", "migrate"}):
        if t.verb in {"leave", "migrate"}:
            residence.check_departure(w, t)
        if journeys.approach(w, t, ask, submit=begin):
            return
    if t.verb == "travel":
        trip = travel(w, n, t.item, cause=t.cause, decision=t.decision, journey=t.journey)
        t.cause, t.due = trip.cause, trip.due
        return
    if t.verb == "accompany":
        endpoint = "site:" + t.item
        if t.journey or t.item == w.people[n].site or t.item not in directions.known_sites(w, n):
            raise Invalid("Choose a different, known local destination.")
        group = parties.escort(w, n, {t.target: t.cause}, endpoint)
        if not group:
            t.cause = w.serial
            return
        trip_plan = journeys.embark(
            w,
            n,
            f"accompany {t.target} to {t.item}",
            [Stop(destination=endpoint)],
            party=group,
            decision=group.source,
            directed=n == w.player,
            ask=ask,
            submit=begin,
        )
        t.cause = trip_plan.source
        return
    if t.verb == "move" and not t.journey:
        route = w.ways[w.people[n].town].get(t.item)
        if route and route.origins and w.people[n].site not in route.origins:
            trip_plan = journeys.embark(
                w,
                n,
                f"reach {t.item}",
                [Stop(destination="site:" + t.item)],
                decision=t.cause,
                directed=n == w.player,
                ask=ask,
                submit=begin,
            )
            t.cause = trip_plan.source
            return
    try:
        seconds = activities.bind(w, t)
    except attendance.Declined as exc:
        t.cause = exc.record(w, t)
        return
    if t.verb == "move":
        directions.depart(w, n)
    # A nested activity can be the answer to this very request. An older
    # agreement may also be a cause, but cannot own every later session.
    t.trigger = w.travel[n].cause if on_road else w.cause
    t.started = w.at
    t.due = w.at + seconds
    if t.verb in timing.POSTURES:
        # Movement in a fight is resolved by the exchanges on the combat clock.
        first = len(w.events)
        deliver(w, t)
        outcomes.receipt(w, t, first, True)
        return
    t.cause = w.emit(
        n,
        "attempt",
        f"{'You' if n == w.player else n} {'set' if n == w.player else 'sets'} out to {t.verb} {t.item} {t.target}.".replace(
            "  ", " "
        ).replace(" .", "."),
        until=t.due,
        causes=[
            t.cause,
            t.decision,
            t.agreement,
            t.citation,
            t.collected,
            t.batch.approval if t.batch else 0,
        ],
        engagement=t.engagement(),
        audience=[n, *t.participants],
    )
    if not seconds:
        posted = discovery.advertised(w)
        first = len(w.events)
        _execute(w, t, ask)
        discovery.publish(w, posted, w.events[first:])
        return
    if not on_road:
        w.tasks[n] = t
        attendance.join(w, t)


def schedule(w: World, t: Task, delay: int, words: str) -> None:
    """Defer an explicit instruction without reserving goods, time or another person."""
    if not w.player or t.actor != w.player or delay <= 0:
        raise Invalid("Choose your own activity and a later time.")
    if t.verb == "clarify" or t.verb in timing.POSTURES:
        raise Invalid("Choose an explicit activity outside an immediate confrontation.")
    replies.identify(w, t, delayed=True)
    t.scheduled = True
    t.due = w.at + delay
    t.cause = w.emit(t.actor, "authorized", words, until=t.due, causes=[t.agreement])
    w.orders.append(t)


def _start_order(w: World, t: Task, ask: Ask) -> None:
    n = t.actor
    p = w.people[n]
    w.orders.remove(t)
    if (
        n != w.player
        or not p.alive
        or p.away
        and t.verb != "return"
        or n in w.travel
        or n in w.tasks
        or n in w.civic.imprisoned
    ):
        w.emit(
            n,
            "missed order",
            f"You could not begin {t.verb} {t.item} while unavailable. No supplies changed hands.",
            causes=[t.cause],
            urgent=True,
        )
        return
    try:
        begin(w, t, ask=ask)
    except Invalid as exc:
        w.emit(n, "missed order", f"You could not begin {t.verb}. {exc}", causes=[t.cause], urgent=True)


def _execute(w: World, t: Task, ask: Ask = disabled) -> None:
    prior = w.cause
    w.cause = t.cause
    attendees = [w.tasks.pop(k) for k in t.participants]
    prior_issue = w.issuing
    w.issuing = t.reserved_dates
    occupation.release(w, t)
    first = len(w.events)
    completed = False
    group = None
    try:
        activities.validate(w, t)
        group = deliver(w, t, ask)
        completed = True
        outcomes.receipt(w, t, first, True)
        if (
            t.decision
            and not t.journey
            and (focus := w.people[t.actor].focus)
            and focus.source == t.decision
        ):
            focus.status = "acted"
            if t.verb in {"build", "prospect", "buy"}:
                focus.next_review = w.day + 1
    except Invalid as exc:
        occupation.account_time(w, t, final=True)
        event = w.emit(
            t.actor,
            "blocked",
            f"{t.verb} could not go ahead. {exc}",
            audience=[t.actor, *t.participants],
            urgent=True,
            causes=[t.decision, t.agreement],
        )
        outcomes.receipt(w, t, first, False)
        outcomes.abandon(w, t, str(exc))
        reflection.missed(w, t, event)
        if t.agreement and t.verb == "contribute":
            offer = relationships.find(w, t.actor, t.target)
            if offer and offer.accepted == t.agreement:
                offer.impediments[t.actor] = event
                agreements.update(w, t.agreement, event)
                relationships.react(w, t.actor, t.target, "impeded", event)
    finally:
        w.issuing = prior_issue
        for attendee in attendees:
            occupation.account_time(w, attendee, final=True)
        w.cause = prior
    if completed and t.verb == "rest":
        freight.inspect(w, t.actor, w.serial)
        if w.society.deposits:
            from .custody import look

            look(w, t.actor)
    if completed and t.verb in {"answer", "carry"}:
        drinking.received(w, t, submit=begin)
    if completed and t.verb == "consult":
        conversation.disclose(w, t, ask, submit=begin)
    if completed and t.verb == "speak" and not t.address_only:
        journal.reconsider(w, t, ask, submit=begin)
    if completed and t.verb == "teach":
        from .instruction import reconsider

        reconsider(w, w.events[first], ask)
    result = w.serial
    if t.journey and t.delivery and completed:
        result = errands.receipt(w, t, first)
    if t.verb == "move" and (completed or t.journey) and present(w, t.actor, t.town):
        if completed:
            for traveler in t.participants:
                if present(w, traveler, t.town):
                    directions.observe(w, traveler, result)
            result = directions.observe(w, t.actor, result)
        else:
            directions.learn(w, t.actor)
    for participant in attendees:
        if participant.journey:
            journeys.advance(w, participant, completed, w.events[first].number, ask, submit=begin)
    if t.journey:
        prior_trip = w.journeys.get(t.actor)
        journeys.advance(w, t, completed, result, ask, submit=begin)
        if (
            prior_trip
            and prior_trip.result
            and prior_trip.result.status == "blocked"
            and prior_trip.stops
        ):
            appointments.setback(w, t.actor, prior_trip.stops[-1], w.serial, submit=begin)
    if group:
        journeys.relocate(w, group, w.events[first].number, submit=begin)


def outlook(w: World) -> dict[str, str]:
    """What can be seen now. Exclude private stores, absent officials' plans and distant stock."""
    n = w.player
    if not witness(w, n):
        return {}
    p = w.people[n]
    t = p.town
    e = w.economy
    stores = e.stock[t + " market"]
    notes: dict[str, str] = {}
    water = e.land[t].resources["water"]
    if at_service(w, n, "water") and water.stock < water.limit // 4:
        level = "dry" if not water.stock else "below a quarter"
        notes["water"] = (
            f"The spring is {level}. Fields and workshops compete with households for drinking water. Ask about water before the next day."
        )
    target = freight.grain_target(w, t)
    if at_service(w, n, "market") and stores["grain"] < target:
        merchant = e.markets[t].delegate
        holder = f"{merchant} runs the market." if merchant else "The market has no delegate."
        level = (
            "empty"
            if not stores["grain"]
            else "nearly empty"
            if stores["grain"] < target // 4
            else "below reserve"
        )
        notes["grain"] = (
            f"The grain stall is {level}. {holder} Flour may run short before new grain arrives. Ask about grain."
        )
    for item, minimum in (("food", 15), ("fuel", 2), ("parts", 1)):
        if at_service(w, n, "market") and stores.get(item, 0) < minimum:
            level = "empty" if not stores.get(item) else "almost bare"
            notes[item] = f"The market stall for {item} is {level}. The next delivery could take days."
    if at_service(w, n, "crossing") and w.blocked.get("road", 0) > w.day:
        notes["road"] = "Carters are turning back from the pass. Deliveries may be late."
    return notes


def _situation(w: World) -> None:
    if not witness(w, w.player):
        return
    t = w.people[w.player].town
    current = outlook(w)
    for item, text in current.items():
        if w.player_notices.get(item) != t + text:
            w.emit(
                w.player, "shortage", text, until=w.at + DAY, urgent=item in {"water", "grain", "food"}
            )
    w.player_notices = {key: t + text for key, text in current.items()}
    intake.warn(w, w.player)


def _day(w: World, ask: Ask) -> None:
    for t in w.towns:
        roll = draw(w, "weather:" + t, 100)
        weather = "fair"
        if roll <= 7:
            weather = "storm"
        elif roll <= 45:
            weather = {"spring": "rain", "summer": "dry", "autumn": "rain", "winter": "frost"}[w.season]
        w.weather[t] = weather
        if weather == "storm" and draw(w, "washout:" + t, 15) == 1 and len(w.towns) > 1:
            w.blocked["road"] = max(w.day + 2, w.blocked.get("road", 0))
            w.emit(
                "",
                "washout",
                "Water has carried part of the road away at the ford.",
                town=t,
                site=w.services[t]["crossing"],
                public=True,
                until=(w.day + 2) * DAY,
            )
    for task in w.tasks.values():
        occupation.account_time(w, task)
    survival.marker(w, close=True)
    for p in w.people.values():
        if p.alive:
            p.on_foot = 0
            p.labor = 0 if p.name in w.civic.imprisoned else 8
            provision.fatigue(w, p.name)
    # Close consumption at the residence in which the day ended, before
    # a midnight lodging reply, return from absence or birth starts a new day.
    economy.daily(w, lambda sim: plans.market_review(sim, ask, submit=begin), submit=begin)
    recovery.settle(w)
    kin.daily(w, ask, submit=begin)
    social.daily(w, submit=begin)
    appeals.request_help(w, submit=begin)
    politics.daily(w, ask, submit=begin)
    for n in w.living():
        p = w.people[n]
        reconsideration.due(w, n)
        ambitions.assess(w, n, ask)
        if (
            n != w.player
            and p.age >= 18
            and p.focus
            and p.focus.next_review > w.day
            and n not in w.tasks
            and n not in w.travel
            and n not in w.civic.imprisoned
        ):
            discovery.inspect(w, n, alert=True)
        if (
            p.focus is None
            or p.focus.next_review <= w.day
            or w.edition == "E2"
            and (p.hunger >= 5 or p.thirst > 0)
            and w.day > p.focus.reviewed + 1
            or p.arrears >= 15
            and p.focus.reviewed + 7 < w.day
        ):
            plans.review(w, n, ask, submit=begin)
    appointments.plan_ahead(w)
    if w.player:
        for obligation in open_business(w.people[w.player], w.at):
            terms = obligation.terms
            if terms.before == (w.day + 1) * DAY and obligation.expects_action(w.player):
                w.emit(
                    w.player,
                    "due",
                    f"Today is the last day to keep your {terms.kind} agreement with {obligation.meeting.other}.",
                    urgent=True,
                    until=terms.before,
                    causes=[obligation.meeting.event],
                )


def deadlines(w: World) -> list[int]:
    """Specific commitments, arrivals and reviews in addition to the daily rounds."""
    c = w.civic
    return [
        *(a.dispatch_at for a in w.appeals.values() if not a.dispatched and w.at < a.dispatch_at),
        *(m.due for m in w.society.notices if m.due > w.at),
        *(t.stopover.due if t.stopover else t.due for t in w.travel.values()),
        *(p.return_at for p in w.people.values() if p.return_at > w.at),
        *c.imprisoned.values(),
        *(a.next_attendance() for a in w.tasks.values()),
        *(lot.due for lot in w.economy.freight if lot.due > w.at),
        *(s.until for s in w.society.stays.values()),
        *(min(a.expiry, a.reconsider) for a in c.applications.values()),
        *(a.expiry if a.approved else min(a.expiry, a.reconsider) for a in c.shifts.values()),
        *(o.due for o in c.hearings),
        *(politics.closing(o) for o in c.hearings if w.at < politics.closing(o)),
        *(a.due for a in w.appeals.values()),
        *(o.due for o in w.orders),
        *(q.due for q in w.revisit),
        *([c.army.due] if c.army else []),
    ]


def advance(w: World, until: int, ask: Ask = disabled) -> None:
    if until <= w.at:
        raise Invalid("Time must advance.")
    if w.ended or w.player and not w.people[w.player].alive:
        raise Invalid("Choose how this story continues.")
    if not w.economy.morning:
        survival.marker(w)
    reconsideration.ready(w, ask, submit=begin)
    posted = discovery.advertised(w)
    opportunities = timing.rounds(attendance.HANDOFF)
    while w.at < until and not w.stopping:
        midnight = (w.day + 1) * DAY
        shift = next(
            (w.day * DAY + hour * H for hour in livelihoods.HOURS if w.at % DAY < hour * H), midnight
        )
        collection = next(
            (w.day * DAY + second for second in opportunities if w.at % DAY < second),
            midnight,
        )
        c = w.civic
        debt_times = payments.boundaries(w)
        exchange_at = tenders.boundary(w)
        at = min(
            [
                until,
                midnight,
                shift,
                collection,
                *debt_times,
                exchange_at,
                *deadlines(w),
            ]
        )
        if at <= w.at:
            raise Invalid("Event did not advance the clock.")
        first = len(w.events)
        recovery.elapse(w, at - w.at)
        w.at = at
        # Expiration precedes arrivals, work, hearings and the new day's roster.
        politics.release(w)
        if w.society.stays:
            stays.expire(w)
        if at == midnight:
            preservation.age(w)
        for n in sorted(w.travel.copy()):
            if leg := w.travel.get(n):
                stop = leg.stopover
                if stop and stop.due == at:
                    _execute(w, stop, ask)
                    leg.stopover = passage.refreshment(w, leg, after=stop.verb)
                    if leg.stopover:
                        begin(w, leg.stopover)
                if leg.due == at:
                    _arrival(w, n)
        if at == midnight or any(lot.due == at for lot in w.economy.freight):
            arrivals.receive(w)
        mail = tenders.receive(w) if at == exchange_at else []
        rounds = sorted(
            (t for t in w.tasks.values() if t.due == at and t.verb == "fetch"),
            key=lambda trip: (trip.town, min(trip.clients.values()), w.people[trip.actor].claim_order),
        )
        if rounds:
            delivered: dict[str, list[str]] = {}
            for t in rounds:
                outstanding = [k for k in t.clients if not w.economy.drink_credit.get(k)]
                _execute(w, w.tasks.pop(t.actor), ask)
                delivered[t.actor] = [
                    k
                    for k in outstanding
                    if w.economy.drink_credit.get(k) and w.economy.delivered_by.get(k) == t.actor
                ]
            water.settle_queue(w, rounds, delivered)
        # Honor reservations in acceptance order. A household's place in the
        # next round must not depend on the alphabetical order of its members.
        for n in sorted(w.tasks, key=lambda name: w.tasks[name].cause):
            if (
                n in w.tasks
                and w.tasks[n].due == at
                and w.tasks[n].verb not in {"attend", "confrontation"}
            ):
                _execute(w, w.tasks.pop(n), ask)
        for task in sorted(w.tasks.values(), key=lambda a: a.cause):
            if task.roles and task.next_attendance() == at and w.tasks.get(task.actor) is task:
                attendance.convene(w, task)
        if c.applications or c.shifts:
            staffing.reviews(w, ask, submit=begin)
            livelihoods.reconsider(w, ask, submit=begin)
        if at != midnight:
            residence.returns(w)
        if at in debt_times:
            payments.review(w)
        if w.society.notices and at != midnight:
            correspondence.deliver(w)
        for o in list(w.orders):
            if o.due == at:
                _start_order(w, o, ask)
        for a in list(w.appeals.values()):
            if a.due == at:
                appeals.settle(w, a, submit=begin)
            elif a.dispatch_at == at and not a.dispatched:
                assistance.dispatch(w, a, submit=begin)
        for case in list(c.hearings):
            if case.due == at:
                politics.hearing(w, case, ask, submit=begin)
            elif politics.closing(case) == at:
                politics.statements(w, case, ask, submit=begin)
        if c.army and c.army.due == at:
            conflict.combat(w, c.army, submit=begin)
        if w.revisit:
            appointments.reconsider(w, ask, submit=begin)
        if at != midnight:
            for town in mail:
                commerce.read_mail(w, town, ask, submit=begin)
        if at == midnight:
            _day(w, ask)
            survival.marker(w)
        elif at == collection:
            if at % DAY in {H, 14 * H}:
                social.attend_offers(w, answers_only=True, submit=begin)
                dependents.rounds(w, submit=begin)
                if at % DAY == 14 * H:
                    letterwriting.respond(w, ask, submit=begin)
                    for person in w.living():
                        if "companionship" in w.people[person].development.aims:
                            ambitions.contact(w, person, submit=begin, ask=ask)
            elif at % DAY == 3 * H:
                from . import publicworks

                maintenance.upkeep(w, submit=begin)
                appeals.request_help(w, submit=begin)
                if w.day and w.day % 7 == 0:
                    for town in w.towns:
                        publicworks.upkeep(w, town, ask, submit=begin)
                reflection.review(w, ask, submit=begin)
            elif at % DAY in {4 * H, 16 * H}:
                dependents.review(w, ask, submit=begin)
                patients = [n for n in w.living() if needs.assisted(w, n) and w.people[n].hunger]
                if patients:
                    dining.seat(w, patients, submit=begin)
            elif at % DAY == 18 * H:
                if (w.day + 1) % 7 == 0:
                    contributions.weekly(w, submit=begin)
            elif at % DAY in timing.sittings(attendance.HANDOFF):
                if at % DAY == timing.MEALS[0] * H:
                    survival.before_meals(w)
                for town in w.towns:
                    relief.open_table(w, town)
                if at % DAY <= timing.LAST_SHOP:
                    procurement.rounds(w, submit=begin)
                if timing.LAST_SHOP < at % DAY < timing.LAST_MEAL:
                    relief.rounds(w, w.living(), submit=begin)
                dining.seat(w, w.living(), submit=begin)
                relief.approach(w, submit=begin)
            elif at % DAY // H in timing.DRINKS:
                drinking.rounds(w, at % DAY == timing.DRINKS[0] * H, submit=begin)
        elif at == shift:
            if at % DAY == 6 * H:
                exchange.contracts(w, submit=begin)
            if at % DAY == 17 * H:
                meals.evening(w, submit=begin)
            livelihoods.day(w, ask, submit=begin)
        if at == collection and at != midnight:
            if at % DAY in {3 * H, 14 * H}:
                attribution.review(w)
                disclosures.discuss(w, ask, submit=begin)
            recovery.consider(w, submit=begin)
            if at % DAY == 14 * H:
                journal.consider(w, ask, submit=begin)
        if len(w.events) > first:
            posted = discovery.publish(w, posted, w.events[first:])
            reconsideration.after(w, first, ask, submit=begin)
        if w.player and not w.people[w.player].alive:
            break
        _situation(w)
    if w.stopping and until > w.at and w.waiting <= w.at:
        w.waiting = until
        w.waiting_watch = w.until_watch


def block(w: World, what: str, days: int) -> None:
    if (what not in {"outside", "road", "harvest"} and what not in freight.customary(w)) or days <= 0:
        raise Invalid("Choose a route, commodity or harvest and a positive duration.")
    w.blocked[what] = w.day + days
    w.emit("", "control", f"The {what} interruption will last {days} days.", audience=[])
