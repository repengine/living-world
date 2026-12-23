"""Finite drinking supplies and field work compete at a shared source."""

from ...mechanics import attempt
from .accounts import consume, increase
from .production import can_work, learn, withdraw
from .resources import Waterworks
from .state import Invalid, World

JAR = 3
PANTRY = 8
VERBS = {"carry", "drink", "conserve", "prospect", "build"}


def priority(w: World, town: str) -> int:
    until = w.economy.water_until.get(town, 0)
    if until and w.day >= until:
        return 0
    return w.civic.service.get("water " + town, 0)


def renewable(w: World, town: str) -> None:
    e = w.economy
    expiry = e.water_until.get(town, 0)
    if expiry and w.day >= expiry:
        src = w.civic.service.pop("water " + town, 0)
        del e.water_until[town]
        if src:
            w.emit(
                "",
                "water rights",
                "Drinking priority expired. Work may use the spring first.",
                town=town,
                public=True,
                causes=[src],
            )
    for kind in ("well", "cistern"):
        works = e.projects.get(town + " " + kind)
        if not works or works.remaining or not works.condition:
            continue
        rain = w.weather[town] in {"rain", "storm"}
        if kind == "well":
            ground = e.land[town].resources["groundwater"]
            amount = min(works.flow, ground.stock, 2 * works.flow - works.stored)
            if amount:
                withdraw(ground, amount)
        else:
            amount = min(works.flow, 120 - works.stored) if rain else 0
            if not rain and works.stored and w.weather[town] == "dry":
                works.stored -= 1
                works.lost += 1
        if amount:
            works.stored += amount
            works.captured += amount
            works.condition -= 1
            if works.condition in {5, 0}:
                text = (
                    "needs attention soon"
                    if works.condition
                    else "needs repair before it can collect more water"
                )
                works.source = w.emit(
                    works.owner,
                    "waterworks",
                    f"The {kind} {text}.",
                    town=town,
                    public=True,
                    causes=[works.source],
                    changes={"condition": works.condition},
                )


def available(w: World, town: str) -> int:
    e = w.economy
    total = e.land[town].resources["water"].stock
    if e.projects:
        for kind in ("well", "cistern"):
            works = e.projects.get(town + " " + kind)
            if works:
                total += works.stored
    return total


def collect(w: World, town: str, units: int, purpose: str = "drink") -> None:
    """Keep reserve sources covered while the spring can supply a trip."""
    e = w.economy
    if units <= 0 or units > available(w, town):
        raise Invalid("The local sources cannot fill that order")
    if purpose == "drink":
        e.collected += units
    increase(e.water_used, town + " " + purpose, units)
    spring = e.land[town].resources["water"]
    draw = min(spring.stock, units)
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


def inside(w: World, n: str) -> str:
    p = w.people[n]
    home = w.economy.homes.get(p.home)
    if home and home.town == p.town and n not in w.travel and not p.away:
        return p.home
    return ""


def from_store(w: World, n: str) -> bool:
    e = w.economy
    if e.jar.get(n, 0) > 0:
        e.jar[n] -= 1
    elif e.cisterns and (label := inside(w, n)) and e.cisterns.get(label, 0) > 0:
        e.cisterns[label] -= 1
    else:
        return False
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
        elif can_work(w, n) and available(w, p.town):
            collect(w, p.town, 1)
            e.consumed_water += 1
            p.labor -= 1
            increase(e.work, "water", 1)
            drink = 1
        if drink:
            e.drink_credit[n] = 1
    e.travelers[n] = w.emit(
        n,
        "travel stores",
        f"{n} left with {food} portion and {drink} drink for the road.",
        changes={"food": food, "drink": drink},
    )


def site_for(w: World, n: str) -> str:
    p = w.people[n]
    return next((k for k, f in w.economy.fields.items() if f.owner == n and f.town == p.town), "")


def water_options(w: World, n: str) -> list[str]:
    p = w.people[n]
    e = w.economy
    if not p.alive or p.away or n in w.travel:
        return []
    options = []
    if not e.drink_credit.get(n) and (e.jar.get(n, 0) or e.cisterns.get(inside(w, n))):
        options.append("drink")
    if not can_work(w, n):
        return options
    if e.jar.get(n, 0) < JAR and permitted(w, n, n, False, 1, 0):
        options.append("carry water")
    options.append("conserve")
    if p.labor >= 2:
        if p.town + " well" not in e.projects and site_for(w, n):
            options.append("prospect well")
        for kind in ("well", "cistern"):
            works = e.projects.get(p.town + " " + kind)
            if works and not works.remaining and works.condition <= 5 and p.inventory.get("parts", 0):
                options.append("repair " + kind)
            if p.inventory.get("boards", 0) and (
                (not works and kind == "cistern" and inside(w, n))
                or (works and works.flow > 0 and works.remaining > 0 and works.last_work < w.day)
            ):
                options.append("build " + kind)
    return options


def water_view(w: World, n: str) -> str:
    p = w.people[n]
    e = w.economy
    info = [f"Your jar holds {e.jar.get(n, 0)} of {JAR} drinks. Thirst {p.thirst}."]
    if label := inside(w, n):
        info.append(f"At {label} the household has {e.cisterns.get(label, 0)} of {PANTRY} stored.")
    if n not in w.travel and not p.away:
        for kind in ("well", "cistern"):
            works = e.projects.get(p.town + " " + kind)
            if works:
                info.append(
                    f"The {kind} has {works.stored} ready, {works.remaining} shifts outstanding and condition {works.condition}."
                )
    return " ".join(info)


def project(w: World, n: str, verb: str, item: str) -> None:
    p = w.people[n]
    e = w.economy
    key = p.town + " " + item
    if verb + " " + item not in water_options(w, n):
        raise Invalid("That site or shift is unavailable. Check the survey, labor and supplies.")
    if verb == "prospect":
        site = site_for(w, n)
        rank = max(p.skills.get("mine", 0), p.skills.get("till", 0))
        test = attempt(
            w,
            "water survey",
            rank,
            2,
            ("flowing seam", "thin seep", "dry bore"),
            stream=f"survey:{p.town}",
        )
        flow = {"success": 10, "cost": 3, "setback": 0}[test.result]
        p.labor -= 2
        increase(e.work, "prospect", 2)
        event = w.emit(
            n,
            "prospect",
            f"{n} surveyed {site} for a shared well. Result was {test.delta}.",
            public=True,
            check=test,
            changes={"potential": flow, "hours": -2},
        )
        if flow:
            e.projects[key] = Waterworks(
                site=site, owner=n, town=p.town, flow=flow, remaining=6, source=event, last_work=w.day
            )
        learn(w, n, "mine", "survey " + test.delta, 3, cause=event)
        return
    works = e.projects.get(key)
    if works is None:
        works = Waterworks(site=inside(w, n), owner=n, town=p.town, flow=24, remaining=3, source=0)
        e.projects[key] = works
    part = "parts" if verb == "repair" else "boards"
    consume(w, n, part, 1)
    p.labor -= 2
    increase(e.work, item, 2)
    if verb == "build":
        works.remaining -= 1
    if not works.remaining:
        works.condition = 30 + p.skills.get("build", 0) * 5
    works.last_work = w.day
    if n not in works.maintainers:
        works.maintainers.append(n)
    works.source = w.emit(
        n,
        "waterworks",
        f"{n} spent two hours on the {item} at {works.site}. {works.remaining} shifts remain.",
        public=True,
        causes=[works.source],
        changes={"hours": -2, part: -1, "remaining": works.remaining, "condition": works.condition},
    )
    learn(w, n, "build", verb + " " + item, 2, cause=works.source)


def perform(w: World, n: str, verb: str, item: str, target: str, units: int) -> None:
    p = w.people[n]
    e = w.economy
    if (
        type(units) is not int
        or units <= 0
        or p.away
        or not p.alive
        or n in w.travel
        or (verb != "drink" and not can_work(w, n))
    ):
        raise Invalid("No local access or working time")
    if units != 1 and verb != "carry":
        raise Invalid("Complete one operation at a time")
    if verb == "drink":
        if item not in ("", "water") or e.drink_credit.get(n) or not from_store(w, n):
            raise Invalid("Collect a drink first or wait for the next day")
        e.drink_credit[n] = 1
        w.emit(n, "drink", f"{n} drank stored water.", changes={"drink": 1})
    elif verb == "conserve":
        if item not in ("", "water"):
            raise Invalid("Only discretionary watering can be changed")
        e.conserved[n] = not e.conserved.get(n)
        action = "will skip" if e.conserved[n] else "will resume"
        w.emit(n, "conserve", f"{n} {action} watering the crops when it would draw from the spring.")
    elif verb == "carry":
        if item != "water" or units > JAR:
            raise Invalid("Carry one to three measures of water")
        household = target == "home"
        name = inside(w, n) if household else target or n
        if not name or (
            not household
            and name != n
            and (
                name not in w.living()
                or (name == w.player and not authorized_delivery(w, n, name, units))
                or w.people[name].town != p.town
                or name in w.travel
            )
        ):
            raise Invalid("The recipient is not available")
        jar = e.cisterns if household else e.jar
        room = (PANTRY if household else JAR) - jar.get(name, 0)
        if room < units:
            raise Invalid("Not enough room in that jar")
        shared = min(units, e.jar.get(n, 0)) if name != n else 0
        if units > shared:
            draw = units - shared
            if not permitted(w, n, name, household, units, shared):
                raise Invalid("Leave each resident a drink before filling spare jars")
            collect(w, p.town, draw)
        if shared:
            e.jar[n] -= shared
        increase(jar, name, units)
        p.labor -= 1
        increase(e.work, "water", 1)
        witnesses = [k for k in w.living() if inside(w, k) == name] if household else [n, name]
        event = w.emit(
            n,
            "carry",
            f"{n} filled a jar with {units} "
            + ("measure" if units == 1 else "measures")
            + ("." if n == name else f" for {name}."),
            audience=witnesses,
            changes={"water": units, "shared": shared, "hours": -1},
            movement=w.assistance(n, name, "water", units) if not household and n != name else None,
        )
        if not household:
            e.aid_source[name] = event
    else:
        project(w, n, verb, item)


def able(w: World, n: str) -> bool:
    return n not in w.tasks and can_work(w, n) and (n != w.player or w.routines)


def helper(w: World, n: str, members: list[str], loads: dict[str, int]) -> tuple[str, str]:
    p = w.people[n]
    refused = False
    for k in dict.fromkeys([p.guardian, *members, *p.bonds]):
        if not k or k == n or k == w.player or k not in w.people:
            continue
        q = w.people[k]
        if q.town != p.town or q.age < 12 or (not able(w, k) and not loads.get(k, 0) % JAR):
            continue
        if k == p.guardian or (k in members and w.economy.donate.get(k)):
            return k, ""
        relation = q.bonds.get(n)
        if (
            relation
            and relation.trust + relation.affection - relation.resentment >= 30
            and q.traits.get("empathy", 50) >= 45
        ):
            return k, ""
        refused = True
    return "", "no willing carrier" if refused else "no able carrier"


def distribute(w: World, town: str, names: list[str], groups: dict[str, list[str]]) -> None:
    """Resume at the next claimant after the last actual drink, not the next name."""
    e = w.economy
    start = available(w, town)
    mark = e.water_line.get(town, 0)
    queue = sorted(names, key=lambda k: w.people[k].claim_order)
    at = next((i for i, k in enumerate(queue) if w.people[k].claim_order > mark), 0)
    pending = []
    for n in queue[at:] + queue[:at]:
        if e.drink_credit.get(n):
            continue
        if from_store(w, n):
            e.water_line[town] = w.people[n].claim_order
            e.drink_credit[n] = 1
            continue
        pending.append(n)
    left = start
    delivered = hours = 0
    # A carrier can use the same three-measure jar as a manual trip. Decide each
    # claim in queue order so a shared trip never reserves someone else's water.
    loads: dict[str, int] = {}
    for n in pending:
        p = w.people[n]
        if left == 0:
            e.water_limits[n] = "empty source"
            continue
        if n == w.player and not w.routines:
            e.water_limits[n] = "no collection order"
            continue
        k = n
        if not able(w, n) and not loads.get(n, 0) % JAR:
            k, reason = helper(w, n, groups.get(p.home, []), loads)
            if not k:
                e.water_limits[n] = reason
                continue
        trip = int(loads.get(k, 0) % JAR == 0)
        if trip:
            w.people[k].labor -= 1
            hours += 1
            increase(e.trips, k, 1)
        increase(loads, k, 1)
        e.delivered_by[n] = k
        e.drink_credit[n] = 1
        delivered += 1
        left -= 1
        e.water_line[town] = p.claim_order
        if k != n and (p.thirst or p.health < 50 or start < len(names)):
            e.aid_source[n] = w.emit(
                k,
                "water aid",
                f"{k} brought water to {n}.",
                movement=w.assistance(k, n, "water", 1),
                audience=[k, n],
                causes=[e.dehydrated.get(n, 0)],
                changes={"water": 1, "hours": -trip},
            )
    if delivered:
        collect(w, town, delivered)
        e.consumed_water += delivered
        increase(e.work, "water", hours)
    policy = priority(w, town)
    if policy and delivered and start < 2 * len(names):
        w.emit(
            "",
            "drinking reserve",
            f"People in {town} fetched {delivered} measures before work.",
            town=town,
            public=True,
            causes=[policy],
            changes={"set aside": delivered, "hours": -hours},
        )


def verify(w: World) -> None:
    e = w.economy
    if (
        e.collected != sum(e.jar.values()) + sum(e.cisterns.values()) + e.spilled + e.consumed_water
        or any(n not in w.people or not 0 <= v <= JAR for n, v in e.jar.items())
        or any(h not in e.homes or not 0 <= v <= PANTRY for h, v in e.cisterns.items())
    ):
        raise Invalid("Unbalanced drinking stores")
    if e.collected != sum(e.water_used.get(t + " drink", 0) for t in w.towns):
        raise Invalid("Missing water collection record")
    for town in w.towns:
        taken = sum(v for k, v in e.water_used.items() if k.startswith(town + " "))
        sources = e.land[town].resources["water"].drawn + sum(
            j.drawn for j in e.projects.values() if j.town == town
        )
        if taken > sources:
            raise Invalid("Water use exceeds withdrawals")
    for job in e.projects.values():
        if (
            job.stored != job.captured - job.drawn - job.lost
            or min(job.stored, job.drawn, job.condition, job.remaining) < 0
            or job.source > w.serial
        ):
            raise Invalid("Unbalanced collection project")


def authorized_delivery(w: World, n: str, name: str, units: int) -> bool:
    request = w.appeals.get(name)
    return bool(
        request
        and request.item == "water"
        and request.amount >= units
        and n in request.witnesses
        and request.due >= w.at
    )


def claims(w: World, town: str) -> int:
    return sum(
        1
        for k, p in w.people.items()
        if p.alive
        and not p.away
        and p.town == town
        and k not in w.travel
        and not w.economy.drink_credit.get(k)
        and not w.economy.jar.get(k)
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

    def uncovered(adjusted: bool) -> int:
        stores = e.cisterns.copy()
        if adjusted and household:
            increase(stores, name, units)
        missing = 0
        for k, p in w.people.items():
            if not p.alive or p.away or p.town != town or k in w.travel or e.drink_credit.get(k):
                continue
            saved = e.jar.get(k, 0)
            if adjusted:
                if k == n:
                    saved -= shared
                if not household and k == name:
                    saved += units
            if saved:
                continue
            home = inside(w, k)
            if stores.get(home, 0):
                stores[home] -= 1
            else:
                missing += 1
        return missing

    return uncovered(True) - left <= max(0, uncovered(False) - source)
