"""Finite supplies and the standing rights that govern withdrawals."""

from ..domain.accounts import consume, free_cistern, free_jar, free_water, increase, spring_water
from ..domain.resources import Resource
from ..domain.state import Invalid, Task, World
from . import households

available = free_water


def withdraw(pool: Resource, amount: int) -> None:
    if amount <= 0 or pool.stock < amount:
        raise Invalid("The reserve cannot supply that much")
    pool.stock -= amount
    pool.drawn += amount


def priority(w: World, town: str) -> int:
    until = w.economy.water_until.get(town, 0)
    if until and w.day >= until:
        return 0
    return w.civic.service.get("water " + town, 0)


def collect(w: World, town: str, units: int, purpose: str = "drink") -> None:
    """Keep reserve sources covered while the spring can supply a trip."""
    e = w.economy
    if units <= 0 or units > available(w, town):
        raise Invalid("The local sources cannot fill that order")
    if purpose == "drink":
        e.collected += units
    increase(e.water_used, town + " " + purpose, units)
    spring = e.land[town].resources["water"]
    draw = min(spring_water(w, town) if purpose in {"drink", "bake", "hearth"} else spring.stock, units)
    if draw:
        withdraw(spring, draw)
        units -= draw
    if units:
        for kind in ("well", "cistern"):
            works = e.projects.get(town + " " + kind)
            if works:
                draw = min(units, works.stored)
                works.stored -= draw
                works.drawn += draw
                units -= draw
                if not units:
                    break


def use_held(w: World, n: str, units: int, purpose: str) -> None:
    """A previous withdrawal already charged the source. Only empty the jar here."""
    if not 0 < units <= free_jar(w, n):
        raise Invalid("Not enough water here for this work.")
    w.economy.jar[n] -= units
    w.economy.consumed_water += units
    w.emit(n, "water used", f"{n} used water from a jar for {purpose}.", changes={"water": -units})


def stored(w: World, n: str) -> str:
    if free_jar(w, n) > 0:
        return n
    if (home := households.table(w, n)) and free_cistern(w, home) > 0:
        return home
    return ""


def reserve_drink(w: World, t: Task, *, starting: bool = False) -> None:
    source = stored(w, t.actor)
    if (
        t.routine
        and not w.manages_needs(t.actor)
        or t.units != 1
        or t.item not in ("", "water")
        or w.economy.drink_credit.get(t.actor)
        or not source
        or not starting
        and source != t.proof
    ):
        raise Invalid("Collect a drink first or wait for the next day.")
    t.proof = source


def from_store(w: World, n: str) -> bool:
    e = w.economy
    source = stored(w, n)
    if not source:
        return False
    if source == n:
        e.jar[n] -= 1
    else:
        e.cisterns[source] -= 1
    e.consumed_water += 1
    return True


def depart(w: World, n: str) -> None:
    """Credit the travel portion and drink to the next settlement of needs."""
    e = w.economy
    p = w.people[n]
    food = int(p.inventory.get("food", 0) > 0 and e.eaten.get(n, 0) < 4)
    if food:
        consume(w, n, "food", food)
        increase(e.eaten, n, food)
    drink = 0
    if not e.drink_credit.get(n):
        if from_store(w, n):
            drink = 1
        if drink:
            e.drink_credit[n] = 1
    e.travelers[n] = w.emit(
        n,
        "travel stores",
        f"{n} left with {food} portion and {drink} drink for the road.",
        changes={"food": food, "drink": drink},
    )


def claims(w: World, town: str) -> int:
    pending = {n for task in w.tasks.values() if task.verb == "fetch" for n in task.clients}
    return sum(
        1
        for k, p in w.people.items()
        if p.alive
        and not p.away
        and p.town == town
        and k not in w.travel
        and not w.economy.drink_credit.get(k)
        and not free_jar(w, k)
        and k not in pending
    )


def permitted(w: World, n: str, name: str, household: bool, units: int, shared: int) -> bool:
    """Under priority, actually cover a claim or draw only from surplus.

    Count uncovered drinks after the transfer, including a donor who empties
    a jar and the people already served by their shared household store.
    """
    town = w.people[n].town
    source = available(w, town)
    left = source - (units - shared)
    if left < 0:
        return False
    if not priority(w, town):
        return True
    e = w.economy

    pending = {k for t in w.tasks.values() if t.verb == "fetch" for k in t.clients}

    def uncovered(adjusted: bool) -> int:
        stores = {h: free_cistern(w, h) for h in e.cisterns}
        if adjusted and household:
            increase(stores, name, units)
        missing = 0
        for k, p in w.people.items():
            if (
                k in pending
                or not p.alive
                or p.away
                or p.town != town
                or k in w.travel
                or e.drink_credit.get(k)
            ):
                continue
            saved = free_jar(w, k)
            if adjusted:
                if k == n:
                    saved -= shared
                if not household and k == name:
                    saved += units
            if saved:
                continue
            home = households.table(w, k)
            if stores.get(home, 0):
                stores[home] -= 1
            else:
                missing += 1
        return missing

    return uncovered(True) - left <= max(0, uncovered(False) - source)
