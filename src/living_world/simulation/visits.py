"""Seeking an opportunity and choosing among the offers actually seen are different decisions."""

from ..domain.presence import at_service, witness
from ..domain.state import DAY, H, Invalid, ReviewTopic, Revisit, Stop, Task, World
from . import attendance, itineraries, journeys, needs, production, timing
from .carriage import RETURN, work_stops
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
            r.conflicts = {}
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
        [timing.labor("market", 1).model_copy(update={"review": "provisions", "seeks": "food"})],
        value=value,
        due=w.day * DAY + timing.LAST_MEAL,
        household=True,
        reason=f"I am short by {need} portions.",
        submit=submit,
    )
    return not why


def defer(w: World, person: str, topic: ReviewTopic, *, occupied: str = "") -> None:
    """A missed opportunity wakes a review when the conflicting activity is due."""
    p = w.people[person]
    actor = occupied or (person if person in w.tasks or p.age >= 12 else p.guardian)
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
        audience=[] if topic == "care" or not witness(w, actor) else [actor],
    )
    w.revisit.append(Revisit(actor=actor, person=person, topic=topic, source=source, due=t.due))


def start_work(w: World, t: Task, ask: Ask, *, submit: Submit) -> None:
    """An advertised shift requires observing terms at the market before accepting."""
    from .production import work_account

    n = t.actor
    if t.units != 1:
        raise Invalid("Choose one journey for your own work.")
    t.item = t.item or production.intention(w.people[n])
    if not t.work_for:
        t.work_for = "private" if work_account(w, n, t.item) == n else "paid"
    if t.work_for != "private" and not at_service(w, n, "market"):
        proposal = t.model_copy(update={"due": 0, "cause": 0})
        steps = [Stop(destination="market", task=proposal)]
    else:
        steps = work_stops(w, t)
        if len(steps) == 1 and steps[0].destination == "site:" + w.people[n].site:
            t.travel_to = False
            submit(w, t, ask=ask)
            return
    trip = journeys.embark(
        w,
        n,
        f"work on {t.item}",
        steps,
        decision=t.decision or t.cause,
        directed=n == w.player,
        ask=ask,
        submit=submit,
    )
    t.cause = trip.source


def return_load(w: World, n: str, *, submit: Submit) -> None:

    if n == w.player or n in w.tasks or n in w.journeys or n in w.suspended:
        return
    load = w.economy.loads[n]
    steps = [
        Stop(destination="market", task=Task(actor=n, verb=RETURN), seconds=attendance.HANDOFF),
        itineraries.home(w, n),
    ]
    p = w.people[n]
    journeys.consider(
        w,
        n,
        "bring back the load",
        steps,
        value=12 + p.traits.get("honesty", 50) // 5 + (load.order.wage * 2 if load.order else 0),
        decision=load.performance or load.source,
        reason="I took responsibility for these supplies.",
        submit=submit,
    )
