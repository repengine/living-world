"""Caregivers observe a ward's circumstances, choose a remedy and see what actually arrived."""

from ..domain import Invalid
from ..domain.accounts import transfer
from ..domain.presence import together
from ..domain.resources import Access
from ..domain.state import DAY, CarePlan, H, Task, World
from . import appeals, exchange, kin, meals, production, provision
from .decisions import Ask, Question, decide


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
    if c.choice == "provide":
        book.guardian += c.delivered
    if hears:
        p = w.people[c.carer]
        if missed and p.focus:
            p.focus.next_review = w.day


def supply(w: World, t: Task) -> None:
    """Only owned food and the carer's own purse can be promised here."""
    actor, ward = t.actor, t.target
    if (
        not responsible(w, actor, ward)
        or ward == w.player
        or not production.can_work(w, actor)
        or t.item != "food"
        or not 1 <= t.units <= 4
    ):
        raise Invalid("Supply one to four meals to a dependent in your care here.")
    p = w.people[actor]
    c = w.care_plans.get(ward)
    if t.agreement and (not c or c.decision != t.agreement or c.settled):
        raise Invalid("That care arrangement has ended.")
    need = min(t.units, provision.need(w, ward)) if t.agreement else t.units
    if not need:
        raise Invalid("The dependent already has today's meals.")
    give = min(need, p.inventory.get("food", 0))
    if give:
        transfer(w, actor, ward, "food", give)
    bought = (
        exchange.spot(w, ward, "food", need - give, True, payer=actor, routine=True)
        if need > give
        else 0
    )
    p.labor -= 1
    total = give + bought
    if not total:
        raise Invalid("No portions could be obtained.")
    if c and not c.choice:
        c.choice = "provide"
        c.decision = t.cause
    event = w.emit(
        actor,
        "food aid",
        f"{actor} provided {total} of {need} portions for {ward}.",
        audience=[actor, ward],
        causes=[t.agreement, c.source if c else 0],
        movement=w.assistance(actor, ward, "food", total),
        changes={"food": total, "from stores": give, "purchased": bought, "hours": -1},
    )
    credit(w, ward, total, event)


def options(w: World, c: CarePlan) -> dict[str, int]:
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
    stock = w.economy.stock[seller]["food"]
    unit = m.prices["food"]
    free = max(0, p.inventory.get("food", 0) - int(p.hunger > 0) * 3)
    supply = free + min(stock, p.coins // unit)
    if supply:
        scores["provide"] = 40 + concern + 5 * min(c.need, supply)
    if stock and w.economy.arrears.get(seller, {}).get(guardian, 0) >= unit:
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
    if n not in w.appeals and w.at % DAY < 6 * H:
        scores["ask for help"] = (
            32
            + concern
            - p.traits.get("pride", 50) // 5
            + int(bool(appeals.preferred(w, guardian))) * 14
        )
    return scores


def decide_care(w: World, c: CarePlan, ask: Ask) -> None:
    from .clock import begin

    guardian, n = c.carer, c.ward
    p = w.people[guardian]
    q = w.people[n]
    if not production.can_work(w, guardian) or guardian in w.suspended:
        c.obstacle = "Already occupied" if guardian in w.tasks else "Unavailable"
        return
    choices = options(w, c)
    ranked = sorted(choices, key=lambda k: -choices[k])
    c.options = ranked
    previous = c.decision
    difficult = len(ranked) > 1 and (
        q.hunger > 0 or p.hunger > 0 or choices[ranked[0]] - choices[ranked[1]] <= 5
    )
    if difficult and w.local:
        price = w.economy.markets[p.town].prices["food"]
        question = Question(
            actor=guardian,
            role="judgment",
            facts=[
                f"I care for {n}. They lack {c.need} portions today. They have missed {q.hunger} portions net.",
                f"I have {p.coins} coins, {p.inventory.get('food', 0)} portions and {p.labor} hours left. A meal costs {price}.",
                "Providing or asking takes an hour. Working takes at least two hours. Help may fail.",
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
    if choice == "provide":
        begin(
            w,
            Task(
                actor=guardian,
                verb="provide",
                item="food",
                units=provision.need(w, n),
                target=n,
                cause=c.decision,
                agreement=c.decision,
            ),
        )
    elif choice == "work for food":
        if not meals.prepare(w, guardian, n, cause=c.decision):
            c.obstacle = "No available work"
    elif choice == "ask for help":
        begin(
            w,
            Task(
                actor=guardian,
                verb="seek meals",
                item="food",
                target=n,
                units=provision.need(w, n),
                cause=c.decision,
                agreement=c.decision,
            ),
        )
    elif choice == "defer":
        c.obstacle = "Deferred"


def request(w: World, t: Task) -> None:
    c = w.care_plans.get(t.target)
    if (
        not c
        or c.settled
        or c.carer != t.actor
        or c.decision != t.agreement
        or not responsible(w, t.actor, t.target)
        or t.target == w.player
        or not production.can_work(w, t.actor)
    ):
        raise Invalid("The earlier care arrangement is unavailable.")
    appeals.open_request(w, t.target, "food", t.units, representative=t.actor, source=c.decision)
    w.people[t.actor].labor -= 1


def review(w: World, ask: Ask) -> None:
    """One early look and a chance to respond to a failed plan before the household eats."""
    for n in w.living():
        p = w.people[n]
        g = p.guardian
        if not g or n == w.player or not responsible(w, g, n):
            continue
        if not (short := meals.forecast(w, n)):
            continue
        home = w.economy.homes.get(p.home)
        if home and home.pooled and home.town == p.town:
            pantry = p.home + " pantry"
            share = (
                w.economy.stock[pantry].get("food", 0)
                + w.economy.cash[pantry] // w.economy.markets[p.town].prices["food"]
            )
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
        elif (
            c.attempts >= 2
            or g in w.tasks
            or n in w.appeals
            or c.choice == "redeem earnings"
            or c.attempts
            and w.at % DAY < 16 * H
        ):
            continue
        c.need = short
        if g != w.player:
            decide_care(w, c, ask)


def rounds(w: World) -> None:
    """People who can see a need make room for nursing before other duties."""
    from .clock import begin

    present = [n for n in w.living() if n not in w.travel and n not in w.civic.imprisoned]
    for n in present:
        p = w.people[n]
        if (
            p.care_day == w.day
            or n in w.tasks
            or not w.manages_needs(n)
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
                    kin.patient(w, task)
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
                begin(w, task)
                break
    for n in present:
        p = w.people[n]
        if p.guardian and p.age < 18 and (w.at % DAY == H or p.age < 6):
            kin._dependent(w, n, w.day - p.born)
