"""Seeking an opportunity and choosing among the offers actually seen are different decisions."""

from ..domain.state import DAY, H, Need, Revisit, Stop, World
from . import journeys, needs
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
