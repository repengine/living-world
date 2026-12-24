"""Finite drinking supplies and field work compete at a shared source."""

from ..domain.accounts import consume, free_cistern, free_water, increase
from ..domain.accounts import free_jar as free_jar
from ..domain.accounts import room as room
from ..domain.presence import at_home, at_service, can_work, together
from ..domain.resources import JAR as JAR
from ..domain.resources import PANTRY as PANTRY
from ..domain.resources import Batch, WaterClaim, Waterworks
from ..domain.state import DAY, H, Invalid, Task, World
from ..mechanics import attempt
from . import attendance, households, needs, sources
from .production import learn
from .sources import collect as collect
from .sources import priority as priority
from .sources import restriction, withdraw
from .sources import stored as stored

available = free_water
inside = at_home

VERBS = {"carry", "drink", "conserve", "prospect", "build"}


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
                site=w.services[town]["water"],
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
                    site=w.services[town]["water"],
                    public=True,
                    causes=[works.source],
                    changes={"condition": works.condition},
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
    if room(w, n) and at_service(w, n, "water") and not restriction(w, n, n, False, 1, 0):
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
            "You choose when to drink. Use ‘drink’ with stored water, ‘fetch water’ to drink at the source, or authorize meals and water."
        )
    if label := households.table(w, n):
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
        and not w.during_crossing(t)
        or n in w.civic.imprisoned
        or (verb not in {"drink", "carry", "conserve"} and not can_work(w, n))
    ):
        raise Invalid("No local access or working time")
    if units != 1 and verb != "carry":
        raise Invalid("Complete one operation at a time")
    if verb == "drink":
        sources.drink(w, t, [n])
        event = w.emit(n, "drink", f"{n} drank stored water.", changes={"drink": 1})
        needs.intake(w, n, "water", n, event)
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
        counterparty=name if not claim.household and n != name else "",
        changes={"water": units, "shared": claim.shared, "hours": -int(bool(claim.draw))},
        movement=w.assistance(n, name, "water", units) if not claim.household and n != name else None,
    )
    if not claim.household:
        e.aid_source[name] = event


def carrying(w: World, n: str, item: str, target: str, units: int) -> WaterClaim:
    if item != "water" or not 1 <= units <= JAR:
        raise Invalid("Carry one to three measures of water")
    household = target == "home"
    name = households.table(w, n) if household else target or n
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
        if why := restriction(w, n, name, household, units, shared):
            raise Invalid(why)
    return WaterClaim(draw=units - shared, shared=shared, recipient=name, household=household)


def requests_drink(w: World, t: Task, k: str) -> bool:
    return (k == t.actor and not t.routine) or w.manages_needs(k)


def _drinkers(w: World, t: Task, *, starting: bool) -> None:
    if not t.routine:
        if starting:
            if t.clients or t.proof or t.target and t.target not in w.people:
                raise Invalid("Choose whom to offer a drink.")
            k = t.target or t.actor
            t.clients = {k: w.people[k].claim_order}
            if k != t.actor and free_jar(w, t.actor):
                t.proof = "jar"
            if w.economy.drink_credit.get(k):
                raise Invalid("That person has had a drink.")
        if t.clients.keys() != {t.target or t.actor} or t.item != "water":
            raise Invalid("A single serving is for one person.")
    if (
        (t.routine and not t.cause)
        or not 1 <= len(t.clients) <= JAR
        or t.units != 1
        or t.item not in {"", "water"}
    ):
        raise Invalid("No authorized water trip.")
    if t.routine and starting and not w.manages_needs(t.actor):
        raise Invalid("The carrier cannot collect here.")
    if any(
        t.clients.keys() & other.clients.keys() for other in w.tasks.values() if other.verb == "fetch"
    ):
        raise Invalid("Water is already on its way.")
    if t.proof not in {"", "bring", "jar"} or any(k not in w.people for k in t.clients):
        raise Invalid("The drinking round has no agreed method.")
    if t.proof == "bring":
        j = w.journeys.get(t.actor)
        if (
            not j
            or len(j.stops) < 2
            or not j.stops[1].task
            or j.stops[1].task.proof != "jar"
            or j.stops[1].task.clients != t.clients
        ):
            raise Invalid("Plan a return to the same drinkers.")


def _service(w: World, t: Task, *, starting: bool) -> WaterClaim:
    _drinkers(w, t, starting=starting)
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
            not requests_drink(w, t, k) or k != t.actor and not together(w, t.actor, k)
            for k in t.clients
        ):
            raise Invalid("The drinkers must be here and expecting water.")
        claim = WaterClaim(draw=len(t.clients), recipient=t.actor if t.proof == "bring" else "")
        if available(w, t.town) < claim.draw:
            raise Invalid("The local sources cannot fill that order.")
    claim.servings = t.clients.copy()

    return claim


def trip(w: World, t: Task, *, starting: bool = False) -> int:
    """A collection trip costs an hour. Passing along a held drink costs the handoff alone."""
    if t.verb == "fetch":
        claim = _service(w, t, starting=starting)
    else:
        claim = carrying(w, t.actor, t.item, t.target, t.units)
        if t.collected and claim.draw:
            raise Invalid("The collected water is no longer in the jar.")
    if starting:
        if t.verb == "fetch":
            if t.proof != "bring":
                for k in t.clients:
                    t.receive(k, "provision", optional=t.routine)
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


def fetch(w: World, t: Task) -> None:
    """Deliver a reserved round. A lost client cannot silently be replaced by someone else."""
    t.require_completion(w)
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
            or not requests_drink(w, t, n)
            or e.drink_credit.get(n)
        ):
            if not e.drink_credit.get(n):
                role = t.roles.get(n)
                e.water_limits[n] = (
                    "drink declined" if role and role.declined else "delivery unavailable"
                )
            continue
        served.append(n)
    if served:
        sources.drink(w, t, served)
    source = w.emit(
        k,
        "collection" if drawing else "drinks delivered",
        f"{k} {'collected' if drawing else 'brought'} {len(served)} of {len(t.clients)} drinks.",
        audience=[k],
        changes={"hours": -int(drawing), "water": len(served), "missed": len(t.clients) - len(served)},
    )
    for n in served:
        e.delivered_by[n] = k
        if k != n:
            e.aid_source[n] = w.emit(
                k,
                "water aid",
                f"{k} brought water to {n}.",
                movement=w.assistance(k, n, "water", 1),
                counterparty=n,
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
        needs.intake(w, n, "water", k, source if n == k else e.aid_source[n])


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
                site=w.services[town]["water"],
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
