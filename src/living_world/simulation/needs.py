"""Personal intake, shortfalls and the value of seeking supplies."""

from ..domain.accounts import available, free_jar
from ..domain.requests import witnessed_intake
from ..domain.state import Need, World
from . import households, prices, sources


def requirement(w: World, n: str) -> int:
    return 2 if w.people[n].age < 8 else 3


def assisted(w: World, n: str) -> bool:
    """An infant or a person too weak for physical activity needs help to eat."""
    p = w.people[n]
    return p.age < 2 or p.health <= 15


def remaining(w: World, n: str) -> int:
    goal = w.economy.rations.get(n, requirement(w, n))
    return max(0, goal - w.economy.eaten.get(n, 0))


def need(w: World, n: str) -> int:
    task = w.tasks.get(n)
    if task and task.verb == "attend" and task.attending == "feed":
        task = w.tasks.get(task.target)
    held = task.units if task and task.diner == n else 0
    return max(0, remaining(w, n) - held - w.people[n].inventory.get("food", 0))


def shortage(w: World, n: str, item: str, quantity: int) -> int:
    """How much of a desired supply this person cannot cover from their own hands."""
    stock = free_jar(w, n) if item == "water" else available(w, n, item)
    return max(0, quantity - stock)


def drink_value(w: World, n: str) -> int:
    return 20 + min(40, w.people[n].thirst * 10)


def meal_value(w: World, n: str, need: int) -> int:
    return 12 + need * 6 + w.people[n].hunger * 8 if need > 0 else 0


def provision_value(w: World, n: str, need: int) -> int:
    p = w.people[n]
    if need <= 0 or not (p.coins or p.arrears or p.inventory.get("grain")):
        return 0
    return 0 if prices.sold_out(w, n, "food") else meal_value(w, n, need)


def need_to_travel(w: World, n: str, topic: Need) -> int:
    """Value the need from the person's own means and experience, without remote stock."""

    e = w.economy
    if topic == "drink":
        if e.drink_credit.get(n) or sources.stored(w, n):
            return 0
        return drink_value(w, n)
    short = need(w, n)
    if short:
        short -= households.prospect(w, n)
    return provision_value(w, n, short)


def home_value(w: World, n: str) -> int:
    p = w.people[n]
    return (
        12
        + int(w.weather[p.town] in {"rain", "frost", "storm"}) * 15
        + int(p.age < 18 or bool(p.known_children)) * 10
    )


def satisfied(w: World, n: str, item: str) -> bool:
    if item == "water":
        return bool(w.economy.drink_credit.get(n))
    return item == "food" and w.economy.eaten.get(n, 0) >= requirement(w, n)


def intake(w: World, n: str, item: str, provider: str, event: int) -> None:
    """Only the diner and someone who served them can attest to this intake.

    Do not retract the request at a distance. A traveler can still arrive
    with the promised goods and learn the news at the meeting.
    """
    a = w.appeals.get(n)
    if not a or not a.contingent or a.item != item or a.intake:
        return
    if not satisfied(w, n, item):
        return
    a.intake = event
    witnessed_intake(w, a, n, event)
    if provider != n and provider in a.witnesses:
        witnessed_intake(w, a, provider, event)
