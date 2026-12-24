"""Finite supplies and the standing rights that govern withdrawals."""

from ..domain.accounts import free_cistern, free_jar, free_water, increase, spring_water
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


def drink(w: World, t: Task, served: list[str]) -> None:
    """One debit and one credit per drink, from a serving, a jar or a household store."""
    t.require_completion(w)
    e = w.economy
    n = t.actor
    if not served or len(set(served)) != len(served) or any(e.drink_credit.get(k) for k in served):
        raise Invalid("Each person needs one drink.")
    if t.verb == "drink":
        reserve_drink(w, t)
        if served != [n]:
            raise Invalid("That is a personal drink.")
        if t.proof == n:
            e.jar[n] -= 1
        else:
            e.cisterns[t.proof] -= 1
    elif t.verb == "fetch" and t.water and t.proof in {"", "jar"} and set(served) <= t.clients.keys():
        if t.water.shared:
            if free_jar(w, n) < len(served):
                raise Invalid("The jar is short.")
            e.jar[n] -= len(served)
        else:
            collect(w, t.town, len(served))
    else:
        raise Invalid("There is no drinking service.")
    e.consumed_water += len(served)
    for k in served:
        e.drink_credit[k] = 1
        e.water_limits.pop(k, None)
        e.water_obstacles.pop(k, None)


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


def rotating(w: World, town: str) -> bool:
    """At the collection point, preserve enough places for the ordinary round."""
    return not priority(w, town) and available(w, town) < claims(w, town)


def restriction(w: World, n: str, name: str, household: bool, units: int, shared: int) -> str:
    """Under priority, actually cover a claim or draw only from surplus.

    Count uncovered drinks after the transfer, including a donor who empties
    a jar and the people already served by their shared household store.
    """
    town = w.people[n].town
    source = available(w, town)
    left = source - (units - shared)
    if left < 0:
        return "Not enough unclaimed drinking water remains at this source."
    if not priority(w, town):
        return ""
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

    if uncovered(True) - left > max(0, uncovered(False) - source):
        return "Leave each resident a drink before filling spare jars"
    return ""
