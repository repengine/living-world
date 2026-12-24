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
from . import attendance, households, itineraries, sources, timing
from .needs import drink_value
from .production import learn
from .proposals import Submit
from .sources import collect as collect
from .sources import permitted, withdraw
from .sources import priority as priority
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
        if not permitted(w, n, name, household, units, shared):
            raise Invalid("Leave each resident a drink before filling spare jars")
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


def distribute(
    w: World,
    town: str,
    names: list[str],
    groups: dict[str, list[str]],
    *,
    submit: Submit,
    spare: bool = False,
    stores_only: bool = False,
) -> None:
    """Book actual one-jar trips in claim order. A place in line is no guarantee of supply."""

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
    ordered = queue[start:] + queue[:start]
    # Use a held measure on the same clock as a direct request. A carer
    # already drinking cannot simultaneously set out to carry for others.
    for n in ordered:
        if n in pending or e.drink_credit.get(n) or not w.manages_needs(n) or not stored(w, n):
            continue
        p = w.people[n]
        if (
            n in w.tasks
            or n in w.travel
            or n in w.suspended
            or n in w.civic.imprisoned
            or not p.alive
            or p.away
        ):
            continue
        submit(w, Task(actor=n, verb="drink", item="water", routine=True))
    for i, n in enumerate(ordered):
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
        if stored(w, n):
            from .visits import defer

            e.water_limits[n] = "unable to drink from storage"
            defer(w, n, "drink")
            continue
        if stores_only:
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
    # Only the early, fully supplied round permits additional requests.
    # Fill a spare place after the selected residents, never at their expense.
    if spare and available(w, town) >= w.population().get(town, 0):
        for k, clients in trips.items():
            if k in queue or k in pending or e.drink_credit.get(k) or stored(w, k):
                continue
            capacity = JAR if at_service(w, k, "water") else room(w, k)
            if loads[k] < capacity:
                clients[k] = len(queue) + w.people[k].claim_order
                increase(loads, k, 1)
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
            submit(w, t)
            continue
        from . import journeys

        p = w.people[k]
        others = set(clients) - {k}
        steps = [timing.labor("water", 1, t)]
        if k in clients:
            steps[0].seeks = "drink"
        if others:
            t.proof = "bring"
            steps.append(
                attendance.handoff(p.site, t.model_copy(update={"proof": "jar"}), *sorted(others))
            )
        steps.append(itineraries.home(w, k))
        why = journeys.consider(
            w,
            k,
            "fetch drinking water",
            steps,
            decision=source,
            household=True,
            due=(w.day + 1) * DAY,
            value=drink_value(w, k) + int(bool(others)) * p.traits.get("loyalty", 50) // 5,
            reason="I need a drink." if not others else "People here are waiting for me.",
            submit=submit,
        )
        if why:
            for client in clients:
                e.water_limits[client] = why


def morning(w: World, names: list[str]) -> list[str]:
    """With enough water for everyone, anticipate a busy day from the household's own duties."""
    early = set()
    for n in names:
        p = w.people[n]
        if (
            stored(w, n)
            or p.thirst
            or (p.age >= 12 and (0 < p.labor <= 5 or p.recover_until > w.day or p.sick_until > w.day))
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


def before_work(w: World, town: str, names: list[str], *, submit: Submit) -> None:
    """An occupied carer can reconsider when free. Never jump a queue for scarce water."""
    e = w.economy
    affected = [
        n
        for n in names
        if not e.drink_credit.get(n)
        and e.water_limits.get(n) in {"no able carrier", "no willing carrier", "carrier unavailable"}
    ]
    retry(w, town, names, affected, submit=submit)


def retry(w: World, town: str, names: list[str], affected: list[str], *, submit: Submit) -> None:
    """Reopen the household round without bypassing those waiting for scarce water."""
    if not affected:
        return
    limited = w.at % DAY < timing.DRINKS[-1] * H and available(w, town) < len(names)
    if limited and not any(stored(w, k) for k in affected):
        return
    groups: dict[str, list[str]] = {}
    for n in names:
        if home := inside(w, n):
            groups.setdefault(home, []).append(n)
    # Someone with a free hour now can choose water ahead of another paid shift.
    distribute(w, town, affected, groups, submit=submit, stores_only=limited)


def rounds(w: World, early: bool, *, submit: Submit) -> None:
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
        ahead = early and not priority(w, town)
        limited = ahead and available(w, town) < len(names)
        if ahead:
            names = morning(w, names)
        if names:
            distribute(
                w, town, names, groups, submit=submit, spare=ahead and not limited, stores_only=limited
            )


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
