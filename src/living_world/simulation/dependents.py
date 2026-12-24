"""Caregivers observe a ward's circumstances, choose a remedy and see what actually arrived."""

from dataclasses import dataclass

from ..domain import Invalid
from ..domain.accounts import available
from ..domain.participation import Delivery
from ..domain.presence import at_home, at_service, together
from ..domain.resources import Access
from ..domain.state import DAY, CarePlan, H, Task, World
from . import appeals, errands, journeys, kin, meals, migration, needs, production
from .decisions import Ask, Question, decide
from .proposals import Submit


def responsible(w: World, n: str, ward: str) -> bool:
    if n not in w.people or ward not in w.people or not together(w, n, ward):
        return False
    q = w.people[ward]
    return (
        q.age < 18
        and n == q.guardian
        and n not in w.civic.imprisoned
        and ward not in w.civic.imprisoned
    )


def credit(w: World, ward: str, units: int, source: int) -> None:
    c = w.care_plans.get(ward)
    if c and not c.settled and c.day == w.day:
        c.delivery = source
        c.delivered += units
        c.obstacle = ""
        w.economy.aid_source[ward] = source


def settle(w: World, ward: str, consumed: int, missed: int, book: Access) -> None:
    c = w.care_plans.get(ward)
    if not c or c.settled:
        return
    c.eaten, c.missed = consumed, missed
    hears = responsible(w, c.carer, ward)
    c.settled = w.emit(
        ward,
        "dependent meal",
        f"{ward} ate {consumed} portions and missed {missed}.",
        causes=[c.source, c.decision, c.delivery, *book.requests],
        audience=[ward, c.carer] if hears else [ward],
        changes={"eaten": consumed, "missed": missed, "delivered": c.delivered},
    )
    book.requests.append(c.settled)
    if hears:
        p = w.people[c.carer]
        if missed and p.focus:
            p.focus.next_review = w.day


@dataclass(frozen=True)
class Errand:
    task: Task
    value: int
    cost: int


def errands_for(w: World, c: CarePlan, concern: int) -> dict[str, Errand]:
    n = c.carer
    p = w.people[n]
    if at_service(w, n, "market") or not production.can_work(w, n) or surplus(w, n) >= c.need:
        return {}
    wallet = available(w, n, "coins")
    # Preserve enough to look after myself. Only the price on arrival can
    # show what this budget will actually buy.
    margin = max(0, wallet - needs.need(w, n))
    means = {
        "redeem": w.economy.owed(p.town + " market", n),
        "swap": available(w, n, "grain"),
        "buy": margin,
    }
    opportunities: dict[str, Errand] = {}
    for verb, qty in means.items():
        if qty <= 0:
            continue
        task = Task(
            actor=n,
            verb=verb,
            item="food",
            units=min(c.need, qty),
            routine=True,
            delivery=Delivery(
                method="provide",
                recipient=c.ward,
                partial=True,
                budget=qty if verb == "buy" else 0,
                deadline=(w.day + 1) * DAY,
            ),
        )
        try:
            steps = errands.stops(w, task)
            plan = journeys.prospect(w, n, steps, due=(w.day + 1) * DAY)
        except Invalid:
            continue
        value = 40 + concern + task.units * 5 - (5 if verb == "buy" else 0)
        opportunities[f"{verb} at the stalls"] = Errand(task, value, plan.cost)
    return opportunities


def surplus(w: World, n: str) -> int:
    return max(0, available(w, n, "food") - (needs.requirement(w, n) if w.people[n].hunger else 0))


def options(w: World, c: CarePlan) -> tuple[dict[str, int], dict[str, Errand]]:
    guardian, n = c.carer, c.ward
    p = w.people[guardian]
    child = w.people[n]
    concern = (
        p.customs.get("care", 50) // 3 + p.traits.get("empathy", 50) // 3 + min(50, child.hunger * 6)
    )
    duty = max(0, p.hunger * 5 + max(0, 50 - p.health))
    scores = {"defer": 12 + duty}
    m = w.economy.markets[p.town]
    seller = p.town + " market"
    stock = (
        w.economy.stock[seller]["food"]
        if at_service(w, guardian, "market") and production.can_work(w, guardian)
        else 0
    )
    unit = m.prices["food"] if at_service(w, guardian, "market") else 0
    free = surplus(w, guardian)
    supply = free + (min(stock, p.coins // unit) if unit else 0)
    if supply:
        scores["provide"] = 40 + concern + 5 * min(c.need, supply)
    if stock and w.economy.owed(seller, guardian) >= unit:
        scores["redeem earnings"] = 44 + concern
    if (
        p.labor >= 2
        and guardian == child.guardian
        and (
            meals.offer(w, guardian, n, c.need)
            or any(production.plan(w, guardian, k, guardian) for k in ("gather", "hearth", "roast"))
        )
    ):
        scores["work for food"] = 30 + concern + int(p.coins < unit) * 6
    offers = errands_for(w, c, concern)
    for label, offer in offers.items():
        scores[label] = offer.value - offer.cost
    if n not in w.appeals and w.at % DAY < 6 * H:
        scores["ask for help"] = (
            32
            + concern
            - p.traits.get("pride", 50) // 5
            + int(bool(appeals.preferred(w, guardian))) * 14
        )
    return scores, offers


def decide_care(w: World, c: CarePlan, ask: Ask, *, submit: Submit) -> None:

    guardian, n = c.carer, c.ward
    p = w.people[guardian]
    q = w.people[n]
    if guardian in w.tasks or guardian in w.suspended or not responsible(w, guardian, n):
        c.obstacle = "Already occupied" if guardian in w.tasks else "Unavailable"
        return
    choices, offers = options(w, c)
    ranked = sorted(choices, key=lambda k: -choices[k])
    c.options = ranked
    previous = c.decision
    difficult = len(ranked) > 1 and (
        q.hunger > 0 or p.hunger > 0 or choices[ranked[0]] - choices[ranked[1]] <= 5
    )
    if difficult and w.local:
        price = (
            f"A meal costs {w.economy.markets[p.town].prices['food']}."
            if at_service(w, guardian, "market")
            else "Travel to check the price and available supply."
        )
        question = Question(
            actor=guardian,
            role="judgment",
            facts=[
                f"I care for {n}. They lack {c.need} portions today. They have missed {q.hunger} portions net.",
                f"I have {p.coins} coins, {p.inventory.get('food', 0)} portions and {p.labor} hours left. {price}",
                "A handoff takes a minute, a request five minutes and collecting purchases or wages an hour. Work takes at least two hours. Help may fail.",
                *([f"Earlier obstacle: {c.obstacle}"] if c.obstacle else []),
            ],
            options=ranked,
            goal=f"Decide how to feed {n} while judging my own needs.",
            seed=w.seed,
        )
        choice = ranked[decide(w, ask, question).choice - 1]
    else:
        choice = ranked[0]
    c.choice = choice
    c.attempts += 1
    c.decision = w.emit(
        guardian,
        "care decision",
        f"{guardian} chose to {choice} for {n}.",
        audience=[],
        choice=choice,
        changes=choices,
        causes=[c.source, previous, c.delivery],
    )
    c.obstacle = ""
    if choice in offers:
        t = offers[choice].task
        assert t.delivery
        t.delivery.agreement = t.decision = c.decision
        why = journeys.consider(
            w,
            guardian,
            f"bring food to {n}",
            errands.stops(w, t),
            value=offers[choice].value,
            alternatives=choices["defer"],
            decision=c.decision,
            due=t.delivery.deadline,
            reason=f"{n} needs food.",
            submit=submit,
            ask=ask,
        )
        if why:
            c.obstacle = why
    elif choice in {"provide", "redeem earnings"}:
        submit(
            w,
            Task(
                actor=guardian,
                routine=True,
                verb="provide" if choice == "provide" else "redeem",
                item="food",
                units=min(c.need, needs.need(w, n)),
                target=n,
                cause=c.decision,
                agreement=c.decision,
            ),
        )
    elif choice == "work for food":
        if not meals.prepare(w, guardian, n, cause=c.decision, submit=submit):
            c.obstacle = "No available work"
    elif choice == "ask for help":
        submit(
            w,
            Task(
                actor=guardian,
                verb="seek meals",
                item="food",
                target=n,
                units=needs.need(w, n),
                cause=c.decision,
                agreement=c.decision,
            ),
        )
    elif choice == "defer":
        c.obstacle = "Deferred"


def check_request(w: World, t: Task) -> CarePlan:
    c = w.care_plans.get(t.target)
    if (
        not c
        or c.settled
        or c.carer != t.actor
        or c.decision != t.agreement
        or not responsible(w, t.actor, t.target)
        or t.target == w.player
        or t.target in w.appeals
        or t.item != "food"
        or t.units > needs.need(w, t.target)
    ):
        raise Invalid("The earlier care arrangement is unavailable.")
    return c


def request(w: World, t: Task, *, submit: Submit) -> None:
    c = check_request(w, t)
    appeals.open_request(
        w, t.target, "food", t.units, representative=t.actor, source=c.decision, submit=submit
    )


def review(w: World, ask: Ask, *, submit: Submit) -> None:
    """One early look and a chance to respond to a failed plan before the household eats."""
    for n in w.living():
        p = w.people[n]
        g = p.guardian
        if not g or n == w.player or not responsible(w, g, n):
            continue
        if not (short := meals.forecast(w, n)):
            continue
        home = w.economy.homes.get(p.home)
        if home and home.pooled and at_home(w, n):
            pantry = p.home + " pantry"
            share = w.economy.stock[pantry].get("food", 0)
            if at_service(w, g, "market"):
                share += w.economy.cash[pantry] // w.economy.markets[p.town].prices["food"]
            occupants = sum(
                person.home == p.home and person.alive and not person.away and person.town == p.town
                for person in w.people.values()
            )
            if share >= short * occupants:
                continue
        c = w.care_plans.get(n)
        if not c or c.settled or c.day != w.day or c.carer != g:
            source = w.emit(
                g,
                "dependent need",
                f"{n} may be short {short} portions today.",
                audience=[g, n],
                causes=[p.care_root, p.last_appeal, c.settled if c else 0],
                urgent=g == w.player,
                until=(w.day + 1) * DAY,
                changes={"need": short},
            )
            c = w.care_plans[n] = CarePlan(ward=n, carer=g, source=source, day=w.day, need=short)
        elif c.attempts >= 2 or g in w.tasks or n in w.appeals or c.attempts and w.at % DAY < 16 * H:
            continue
        c.need = short
        if g != w.player:
            try:
                decide_care(w, c, ask, submit=submit)
            except Invalid as exc:
                c.obstacle = str(exc)
                w.emit(
                    g,
                    "blocked",
                    f"The care plan could not begin. {exc}",
                    audience=[g],
                    causes=[c.decision, c.source],
                )


def rounds(w: World, *, submit: Submit) -> None:
    """People who can see a need make room for nursing before other duties."""

    present = [n for n in w.living() if n not in w.travel and n not in w.civic.imprisoned]
    for n in present:
        p = w.people[n]
        if (
            p.care_day == w.day
            or n in w.tasks
            or n == w.player
            and not w.routines
            or f"care:{n}" in w.economy.occupied
        ):
            continue
        if p.danger_since >= 0 or p.sick_until > w.day or (p.age >= 70 and (w.day - p.born) % 15 == 0):
            for helper in present:
                q = w.people[helper]
                if (
                    helper == n
                    or helper == w.player
                    or helper in w.suspended
                    or not production.can_work(w, helper)
                    or not together(w, n, helper)
                    or (
                        not (q.home and q.home == p.home)
                        and helper not in p.parents
                        and helper not in p.children
                        and helper != p.partner
                    )
                ):
                    continue
                if q.customs.get("care", 50) + q.reputation.get(n, 0) < 40:
                    continue
                task = Task(actor=helper, verb="care", target=n)
                try:
                    kin.patient(w, task, starting=True)
                except Invalid:
                    continue
                task.cause = w.emit(
                    helper,
                    "nursing plan",
                    f"{helper} will look in on {n}.",
                    choice="nurse",
                    audience=[],
                    causes=[p.danger_event, p.illness_source, p.care_root],
                )
                submit(w, task)
                break
    for n in present:
        p = w.people[n]
        if p.guardian and p.age < 18 and p.home != w.people[p.guardian].home:
            migration.reunite(w, n, submit=submit)
        if p.guardian and p.age < 18 and (w.at % DAY == H or p.age < 6):
            kin._dependent(w, n, w.day - p.born, submit=submit)
