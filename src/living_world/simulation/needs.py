"""Personal intake, shortfalls and the value of seeking supplies."""

from ..domain.presence import at_home
from ..domain.state import Need, World
from . import sources


def requirement(w: World, n: str) -> int:
    return 2 if w.people[n].age < 8 else 3


def need(w: World, n: str) -> int:
    goal = w.economy.rations.get(n, requirement(w, n))
    return max(0, goal - w.economy.eaten.get(n, 0) - w.people[n].inventory.get("food", 0))


def drink_value(w: World, n: str) -> int:
    return 20 + min(40, w.people[n].thirst * 10)


def provision_value(w: World, n: str, need: int) -> int:
    p = w.people[n]
    if need <= 0 or not (p.coins or p.arrears or p.inventory.get("grain")):
        return 0
    return 12 + need * 6 + p.hunger * 8


def need_to_travel(w: World, n: str, topic: Need) -> int:
    """Value the need from the person's own means and experience, without remote stock."""

    e = w.economy
    if topic == "drink":
        if e.drink_credit.get(n) or sources.stored(w, n):
            return 0
        return drink_value(w, n)
    short = need(w, n)
    home = at_home(w, n)
    if home and e.homes[home].pooled:
        short -= e.stock[home + " pantry"].get("food", 0)
    return provision_value(w, n, short)


def home_value(w: World, n: str) -> int:
    p = w.people[n]
    return (
        12
        + int(w.weather[p.town] in {"rain", "frost", "storm"}) * 15
        + int(p.age < 18 or bool(p.known_children)) * 10
    )
