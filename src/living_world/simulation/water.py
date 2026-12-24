"""Finite drinking supplies and field work compete at a shared source."""

from ..domain.accounts import consume, free_cistern, free_water, increase, spring_water
from ..domain.accounts import free_jar as free_jar
from ..domain.accounts import room as room
from ..domain.presence import at_home, at_service, together
from ..domain.resources import JAR as JAR
from ..domain.resources import PANTRY as PANTRY
from ..domain.resources import Batch, WaterClaim, Waterworks
from ..domain.state import DAY, H, Invalid, Stop, Task, World
from ..mechanics import attempt
from . import attendance
from .production import can_work, learn, withdraw

available = free_water
inside = at_home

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
            if not rain and works.stored and available(w, town) > 0 and w.weather[town] == "dry":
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
    if (home := inside(w, n)) and free_cistern(w, home) > 0:
        return home
    return ""


def reserve_drink(w: World, t: Task, *, starting: bool = False) -> None:
    source = stored(w, t.actor)
    if (
        t.units != 1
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


def site_for(w: World, n: str) -> str:
    p = w.people[n]
    return next((k for k, f in w.economy.fields.items() if f.owner == n and f.town == p.town), "")


PROJECT_HOURS = 2


def materials(verb: str) -> dict[str, int]:
    return {} if verb == "prospect" else {"parts" if verb == "repair" else "boards": 1}


def water_options(w: World, n: str, charged: int = 0, *, supplier: str = "") -> list[str]:
    p = w.people[n]
    e = w.economy
    if not p.alive or p.away or n in w.travel:
        return []
    options = []
    if not e.drink_credit.get(n) and stored(w, n):
        options.append("drink")
    if not can_work(w, n):
        return options
    if room(w, n) and at_service(w, n, "water") and permitted(w, n, n, False, 1, 0):
        options.append("carry water")
    options.append("conserve")
    if p.labor + charged >= PROJECT_HOURS and at_service(w, n, "water"):
        stock = e.stock[supplier] if supplier else p.inventory
        busy = {
            a.item
            for a in w.tasks.values()
            if a.town == p.town and a.verb in {"prospect", "build", "repair"}
        }
        if "well" not in busy and p.town + " well" not in e.projects and site_for(w, n):
            options.append("prospect well")
        for kind in ("well", "cistern"):
            if kind in busy:
                continue
            works = e.projects.get(p.town + " " + kind)
            if works and not works.remaining and works.condition <= 5 and stock.get("parts", 0):
                options.append("repair " + kind)
            if stock.get("boards", 0) and (
                (not works and kind == "cistern" and inside(w, n))
                or (works and works.flow > 0 and works.remaining > 0 and works.last_work < w.day)
            ):
                options.append("build " + kind)
    return options


def water_view(w: World, n: str) -> str:
    p = w.people[n]
    e = w.economy
    info = [f"Your jar holds {e.jar.get(n, 0)} of {JAR} drinks. Thirst {p.thirst}."]
    if n == w.player and not w.manages_needs(n) and not e.drink_credit.get(n):
        info.append(
            "You choose when to drink. Use ‘drink’ with stored water, or authorize meals and water."
        )
    if label := inside(w, n):
        info.append(f"At {label} the household has {free_cistern(w, label)} of {PANTRY} available.")
    if at_service(w, n, "water"):
        for kind in ("well", "cistern"):
            works = e.projects.get(p.town + " " + kind)
            if works:
                info.append(
                    f"The {kind} has {works.stored} ready, {works.remaining} shifts outstanding and condition {works.condition}."
                )
    return " ".join(info)


def project_plan(w: World, t: Task) -> Batch:
    supplier = t.commission.supplier if t.commission else ""
    if (
        t.units != 1
        or t.item not in {"well", "cistern"}
        or t.verb + " " + t.item not in water_options(w, t.actor, t.charged, supplier=supplier)
    ):
        raise Invalid("That site or shift is unavailable. Check the survey, labor and supplies.")
    p = w.people[t.actor]
    key = p.town + " " + t.item
    works = w.economy.projects.get(key)
    site = works.site if works else site_for(w, t.actor) if t.verb == "prospect" else inside(w, t.actor)
    return Batch(
        worker=t.actor,
        account=supplier or t.actor,
        town=p.town,
        skill="waterworks",
        detail=site,
        station=key,
        plot=site if t.verb == "prospect" else "",
        hours=PROJECT_HOURS,
        rank=0,
        improvised=False,
        inputs=materials(t.verb),
        equipment_source=works.source if works else 0,
    )


def project(w: World, t: Task) -> None:
    n, verb, item, charged = t.actor, t.verb, t.item, t.charged
    p = w.people[n]
    e = w.economy
    key = p.town + " " + item
    plan = project_plan(w, t)
    if t.batch and t.batch != plan:
        raise Invalid("The agreed work changed.")
    if verb == "prospect":
        site = plan.detail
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
        p.labor -= plan.hours - charged
        increase(e.work, "prospect", 2)
        event = w.emit(
            n,
            "prospect",
            f"{n} surveyed {site} for a shared well. Result was {test.delta}.",
            public=True,
            check=test,
            skill="mine",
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
    part = next(iter(plan.inputs))
    consume(w, plan.account, part, plan.inputs[part])
    p.labor -= plan.hours - charged
    increase(e.work, item, plan.hours)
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
        causes=[works.source, t.agreement, t.decision],
        skill="build",
        changes={
            "hours": -plan.hours,
            part: -plan.inputs[part],
            "remaining": works.remaining,
            "condition": works.condition,
        },
    )
    learn(w, n, "build", verb + " " + item, 2, cause=works.source)


def perform(w: World, t: Task) -> None:
    t.require_completion(w)
    n, verb, item, units = t.actor, t.verb, t.item, t.units
    p = w.people[n]
    e = w.economy
    if (
        type(units) is not int
        or units <= 0
        or p.away
        or not p.alive
        or n in w.travel
        or n in w.civic.imprisoned
        or (verb not in {"drink", "carry", "conserve"} and not can_work(w, n))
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
        handover(w, t)
    else:
        project(w, t)


def handover(w: World, t: Task) -> None:
    """Settle the single quoted draw and handoff, whether promised, requested or offered."""
    t.require_completion(w)
    n, units, claim = t.actor, t.units, t.water
    if not claim or claim.draw + claim.shared != units:
        raise Invalid("The carrier needs an agreed load.")
    e, p = w.economy, w.people[n]
    jar = e.cisterns if claim.household else e.jar
    if claim.draw:
        collect(w, p.town, claim.draw)
        p.labor -= 1
        increase(e.work, "water", 1)
        increase(e.trips, n, 1)
    if claim.shared:
        e.jar[n] -= claim.shared
    name = claim.recipient
    increase(jar, name, units)
    witnesses = [k for k in w.living() if inside(w, k) == name] if claim.household else [n, name]
    event = w.emit(
        n,
        "carry",
        f"{n} filled a jar with {units} "
        + ("measure" if units == 1 else "measures")
        + ("." if n == name else f" for {name}."),
        audience=witnesses,
        changes={"water": units, "shared": claim.shared, "hours": -int(bool(claim.draw))},
        movement=w.assistance(n, name, "water", units) if not claim.household and n != name else None,
    )
    if not claim.household:
        e.aid_source[name] = event


def carrying(w: World, n: str, item: str, target: str, units: int) -> WaterClaim:
    if item != "water" or not 1 <= units <= JAR:
        raise Invalid("Carry one to three measures of water")
    household = target == "home"
    name = inside(w, n) if household else target or n
    if not name or (
        not household and name != n and (not together(w, n, name) or name in w.civic.imprisoned)
    ):
        raise Invalid("The recipient is not available")
    if room(w, name, household) < units:
        raise Invalid("Not enough room in that jar")
    shared = min(units, free_jar(w, n)) if name != n else 0
    if units > shared:
        if not at_service(w, n, "water") or not can_work(w, n):
            raise Invalid("No local access or working time")
        if not permitted(w, n, name, household, units, shared):
            raise Invalid("Leave each resident a drink before filling spare jars")
    return WaterClaim(draw=units - shared, shared=shared, recipient=name, household=household)


def trip(w: World, t: Task, *, starting: bool = False) -> int:
    """A collection trip costs an hour. Passing along a held drink costs the handoff alone."""
    if t.verb == "fetch":
        if not t.cause or not 1 <= len(t.clients) <= JAR or not t.routine:
            raise Invalid("No authorized water trip.")
        if starting and not w.manages_needs(t.actor):
            raise Invalid("The carrier cannot collect here.")
        if any(
            t.clients.keys() & other.clients.keys()
            for other in w.tasks.values()
            if other.verb == "fetch"
        ):
            raise Invalid("Water is already on its way.")
        if t.proof not in {"", "bring", "jar"} or any(k not in w.people for k in t.clients):
            raise Invalid("The drinking round has no agreed method.")
        if t.proof == "jar":
            claim = WaterClaim(draw=0, shared=len(t.clients))
            if free_jar(w, t.actor) < claim.shared:
                raise Invalid("The carrier no longer has the water.")
        else:
            if not at_service(w, t.actor, "water") or not can_work(w, t.actor):
                raise Invalid("The carrier cannot collect here.")
            if t.proof == "bring":
                if room(w, t.actor) < len(t.clients):
                    raise Invalid("There is not enough room to carry that drinking water.")
            elif starting and any(
                not w.manages_needs(k) or k != t.actor and not together(w, t.actor, k)
                for k in t.clients
            ):
                raise Invalid("The drinkers must be here and expecting water.")
            claim = WaterClaim(draw=len(t.clients), recipient=t.actor if t.proof == "bring" else "")
            if available(w, t.town) < claim.draw:
                raise Invalid("The local sources cannot fill that order.")
    else:
        claim = carrying(w, t.actor, t.item, t.target, t.units)
    if starting:
        if t.verb == "fetch":
            if t.proof != "bring":
                for k in t.clients:
                    t.receive(k, "provision", optional=True)
                    if (
                        k != t.actor
                        and t.proof == "jar"
                        and (not together(w, t.actor, k) or k in w.tasks or not w.manages_needs(k))
                    ):
                        t.roles[k].state = "missed"
        elif not claim.household:
            t.receive(
                claim.recipient,
                "request" if authorized_delivery(w, t.actor, claim.recipient, t.units) else "offer",
            )
        t.water = claim
        t.effort = int(bool(claim.draw))
    elif t.water != claim:
        raise Invalid("The source, recipient or agreed load has changed.")
    return H if claim.draw else attendance.HANDOFF


def able(w: World, n: str) -> bool:
    return n not in w.suspended and can_work(w, n) and w.manages_needs(n)


def helper(w: World, n: str, members: list[str], loads: dict[str, int]) -> tuple[str, str]:
    p = w.people[n]
    refused = False
    blocks = []
    if not p.labor and p.health > 15 and p.age >= 12:
        blocks.append("exhausted before collection")
    if n in w.tasks:
        blocks.append("occupied during collection")
    for k in dict.fromkeys([p.guardian, *p.parents, *members, *p.bonds]):
        if not k or k == n or k not in w.people:
            continue
        q = w.people[k]
        if (
            k == w.player
            or not together(w, n, k)
            or q.age < 12
            or not able(w, k)
            or loads.get(k, 0) >= JAR
        ):
            if k == p.guardian:
                if k == w.player:
                    blocks.append("guardian under player control")
                elif not together(w, n, k):
                    blocks.append("guardian absent")
                elif k in w.tasks:
                    blocks.append("guardian occupied")
                elif loads.get(k, 0) >= JAR:
                    blocks.append("guardian jar full")
                elif q.health <= 15 or k in w.civic.imprisoned:
                    blocks.append("guardian unavailable")
                elif not q.labor:
                    blocks.append("guardian exhausted")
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
    w.economy.water_obstacles[n] = blocks
    return "", "no willing carrier" if refused else "no able carrier"


def distribute(w: World, town: str, names: list[str], groups: dict[str, list[str]]) -> None:
    """Book actual one-jar trips in claim order. A place in line is no guarantee of supply."""
    from .clock import begin

    e = w.economy
    left = available(w, town)
    mark = e.water_line.get(town, 0)
    queue = sorted(names, key=lambda k: w.people[k].claim_order)
    start = next((i for i, k in enumerate(queue) if w.people[k].claim_order > mark), 0)
    loads: dict[str, int] = {}
    trips: dict[str, dict[str, int]] = {}
    pending = {n for t in w.tasks.values() if t.verb == "fetch" for n in t.clients}
    pending.update(
        n
        for j in w.journeys.values()
        for stop in j.intended()
        if stop.task and stop.task.verb == "fetch"
        for n in stop.task.clients
    )
    for i, n in enumerate(queue[start:] + queue[:start]):
        p = w.people[n]
        if (
            n in pending
            or e.drink_credit.get(n)
            or n in w.travel
            or not p.alive
            or p.away
            or n in w.tasks
            and w.tasks[n].verb == "drink"
        ):
            continue
        if not w.manages_needs(n):
            e.water_limits[n] = "no collection order"
            continue
        if from_store(w, n):
            e.drink_credit[n] = 1
            continue
        local = at_service(w, n, "water")
        if local and not left:
            e.water_limits[n] = "empty source"
            continue
        k = n
        if not able(w, n) or loads.get(n, 0) >= JAR:
            k, reason = helper(w, n, groups.get(p.home, []), loads)
            if not k:
                e.water_limits[n] = reason
                from .visits import defer

                defer(w, n, "drink")
                continue
        if not local and loads.get(k, 0) >= room(w, k):
            e.water_limits[n] = "carrier jar full"
            continue
        trips.setdefault(k, {})[n] = i
        increase(loads, k, 1)
        if local:
            left -= 1
    if not trips:
        return
    source = w.emit(
        "",
        "water queue",
        f"{len(trips)} carriers set out to fetch drinking water in {town}.",
        town=town,
        audience=[],
        until=w.at + H,
        causes=[priority(w, town)],
        changes={"trips": len(trips), "claims": sum(loads.values())},
    )
    for k, clients in trips.items():
        t = Task(actor=k, verb="fetch", item="water", routine=True, clients=clients, cause=source)
        if at_service(w, k, "water"):
            begin(w, t)
            continue
        from . import journeys

        p = w.people[k]
        others = set(clients) - {k}
        steps = [Stop(destination="water", task=t, seconds=H, effort=1)]
        if others:
            t.proof = "bring"
            steps.append(
                Stop(
                    destination="site:" + p.site,
                    task=t.model_copy(update={"proof": "jar"}),
                    seconds=attendance.HANDOFF,
                )
            )
        steps.append(journeys.home(w, k))
        why = journeys.consider(
            w,
            k,
            "fetch drinking water",
            steps,
            decision=source,
            household=True,
            due=(w.day + 1) * DAY,
            value=20 + min(40, p.thirst * 10) + int(bool(others)) * p.traits.get("loyalty", 50) // 5,
            reason="I need a drink." if not others else "People here are waiting for me.",
        )
        if why:
            for client in clients:
                e.water_limits[client] = why


def morning(w: World, names: list[str]) -> list[str]:
    """With enough water for everyone, anticipate a busy day from the household's own duties."""
    early = set()
    for n in names:
        p = w.people[n]
        if p.thirst or (
            p.age >= 12 and (0 < p.labor <= 5 or p.recover_until > w.day or p.sick_until > w.day)
        ):
            early.add(n)
        if p.guardian and (p.age < 6 or p.thirst or p.sick_until > w.day):
            early.add(n)
            if p.guardian != w.player:
                early.add(p.guardian)
            for parent in p.parents:
                if (
                    parent != w.player
                    and n in w.people[parent].known_children
                    and w.people[parent].home == p.home
                ):
                    early.add(parent)
        if p.care_day == w.day and p.care_hours:
            early.add(n)
    return [n for n in names if n in early]


def before_work(w: World, town: str, names: list[str]) -> None:
    """An occupied carer can reconsider when free. Never jump a queue for scarce water."""
    e = w.economy
    affected = [
        n
        for n in names
        if not e.drink_credit.get(n)
        and e.water_limits.get(n) in {"no able carrier", "no willing carrier", "carrier unavailable"}
    ]
    retry(w, town, names, affected)


def retry(w: World, town: str, names: list[str], affected: list[str]) -> None:
    """Reopen the household round without bypassing those waiting for scarce water."""
    if not affected or w.at % DAY < 20 * H and available(w, town) < len(names):
        return
    groups: dict[str, list[str]] = {}
    for n in names:
        if home := inside(w, n):
            groups.setdefault(home, []).append(n)
    # Someone with a free hour now can choose water ahead of another paid shift.
    distribute(w, town, affected, groups)


def rounds(w: World, early: bool) -> None:
    e = w.economy
    if early:
        e.delivered_by.clear()
        e.water_limits.clear()
        e.water_obstacles.clear()
    places: dict[str, list[str]] = {t: [] for t in w.towns}
    groups: dict[str, list[str]] = {}
    for n in w.living():
        if n in w.travel:
            continue
        p = w.people[n]
        places[p.town].append(n)
        if home := inside(w, n):
            groups.setdefault(home, []).append(n)
    for town, names in places.items():
        if early and not priority(w, town):
            names = morning(w, names) if available(w, town) >= len(names) else []
        if names:
            distribute(w, town, names, groups)


def fetch(w: World, t: Task) -> None:
    """Deliver a reserved round. A lost client cannot silently be replaced by someone else."""
    e, k = w.economy, t.actor
    drawing = t.proof != "jar"
    if drawing:
        increase(e.work, "water", 1)
        increase(e.trips, k, 1)
        w.people[k].labor -= 1
    if t.proof == "bring":
        count = len(t.clients)
        collect(w, t.town, count)
        increase(e.jar, k, count)
        w.emit(
            k,
            "water collected",
            f"{k} filled a jar to take back.",
            changes={"hours": -1, "water": count},
            audience=[k],
        )
        return
    served = []
    for n in sorted(t.clients, key=t.clients.__getitem__):
        if (
            (n != k and (n not in t.participants or not together(w, k, n)))
            or not w.manages_needs(n)
            or e.drink_credit.get(n)
        ):
            e.water_limits[n] = "delivery declined or unavailable"
            continue
        served.append(n)
    if served:
        if drawing:
            collect(w, t.town, len(served))
        else:
            e.jar[k] -= len(served)
        e.consumed_water += len(served)
    source = w.emit(
        k,
        "collection" if drawing else "drinks delivered",
        f"{k} {'collected' if drawing else 'brought'} {len(served)} of {len(t.clients)} drinks.",
        audience=[k],
        changes={"hours": -int(drawing), "water": len(served), "missed": len(t.clients) - len(served)},
    )
    for n in served:
        e.drink_credit[n] = 1
        e.delivered_by[n] = k
        e.water_limits.pop(n, None)
        e.water_obstacles.pop(n, None)
        if k != n:
            e.aid_source[n] = w.emit(
                k,
                "water aid",
                f"{k} brought water to {n}.",
                movement=w.assistance(k, n, "water", 1),
                audience=[k, n],
                causes=[source, e.dehydrated.get(n, 0)],
                changes={"water": 1},
            )
        elif n == w.player:
            w.emit(
                k,
                "drink",
                "You fetched and drank a measure of water.",
                causes=[source],
                changes={"drink": 1},
            )


def settle_queue(w: World, trips: list[Task], delivered: dict[str, list[str]]) -> None:
    """Rotate by the last claimant actually served, even if a jar served distant queue positions."""
    for town in dict.fromkeys(t.town for t in trips):
        line = sorted(
            (t.clients[n], n) for t in trips if t.town == town for n in delivered.get(t.actor, [])
        )
        if not line:
            continue
        w.economy.water_line[town] = w.people[line[-1][1]].claim_order
        policy = priority(w, town)
        if policy and w.at % DAY <= 6 * H and available(w, town) < len(line):
            w.emit(
                "",
                "drinking reserve",
                f"People in {town} fetched {len(line)} measures before work.",
                town=town,
                public=True,
                causes=[policy],
                changes={"set aside": len(line), "hours": -sum(t.town == town for t in trips)},
            )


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
            home = inside(w, k)
            if stores.get(home, 0):
                stores[home] -= 1
            else:
                missing += 1
        return missing

    return uncovered(True) - left <= max(0, uncovered(False) - source)
