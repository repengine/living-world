"""Seasonal holdings, physical work and learning. No feedstocks are implicitly available."""

from __future__ import annotations

from typing import Final

from ..domain import development
from ..domain.accounts import consume, increase, inventory, make, spring_water, transfer, unclaimed
from ..domain.presence import at_service, tool_here
from ..domain.resources import Asset, Batch, Field, Resource, Territory
from ..domain.state import TOWNS, YEAR, Invalid, Person, Task, World
from ..mechanics import attempt
from .mandates import authorized
from .sources import withdraw as withdraw

# Work names are cultural labels. Economic operations and skill names are independent.
_GROUPS: Final = {
    "till": "grower,gardener,tenant,farmer,orchardist",
    "fish": "skipper,fisher,deckhand",
    "repair": "net maker,wheelwright",
    "trade": "merchant,clerk,factor,fish seller,grain dealer,draper,wool buyer,salt seller,broker",
    "build": "shipwright,apprentice,designer",
    "haul": "carter,porter",
    "graze": "herder",
    "bake": "baker,cook",
    "grind": "miller",
    "chop": "sawyer",
    "forge": "smith",
    "weave": "weaver",
    "guard": "captain,recruiter,sergeant,scout,quartermaster,sentry,guard,soldier",
    "home": "student,traveler",
}
JOBS = {job: skill for skill, group in _GROUPS.items() for job in group.split(",")}
EMPLOYED = frozenset({"guard", "service", "trade", "haul"})
TASKS = frozenset(_GROUPS) | {"mine", "hearth", "gather", "service", "roast"}
TOOLS = frozenset(
    {
        "till",
        "fish",
        "graze",
        "forge",
        "grind",
        "bake",
        "chop",
        "build",
        "mine",
        "weave",
        "guard",
        "haul",
    }
)
MATERIALS = {
    "till": "plough",
    "fish": "nets",
    "grind": "millstone",
    "chop": "axe",
    "guard": "sword",
    "haul": "cart",
    "forge": "hammer",
    "mine": "pick",
    "weave": "loom",
}
# Trial feedstocks are consumed even if the sample proves useless.
TRIALS = {
    "till": "grain",
    "fish": "cloth",
    "chop": "wood",
    "grind": "grain",
    "forge": "ore",
    "weave": "wool",
    "bake": "flour",
    "repair": "scrap",
    "hearth": "grain",
    "build": "wood",
}


def trade(occupation: str) -> str:
    if occupation == "job seeker":
        return "home"
    if occupation in TASKS:
        return occupation
    return "home" if occupation.startswith("retired") else JOBS.get(occupation, "service")


def intention(p: Person) -> str:
    return p.preferred_trade or trade(p.work)


def can_work(w: World, n: str) -> bool:
    p = w.people[n]
    return (
        p.alive
        and not p.away
        and p.age >= 12
        and p.health > 15
        and p.labor > 0
        and n not in w.tasks
        and n not in w.travel
        and n not in w.civic.imprisoned
    )


def chart(town: str, site: str) -> Territory:
    """Perennial reserves have a capacity and a maximum recovery, ore does not regrow."""
    coast = town == TOWNS[0]

    def pool(name: str, feature: str, limit: int, growth: int) -> Resource:
        service = "water" if name in {"water", "groundwater"} else ""
        return Resource(
            name=name,
            feature=feature,
            location=site if not service else "",
            service=service,
            stock=limit,
            limit=limit,
            growth=growth,
        )

    return Territory(
        waterway="Tidewater" if coast else "Upper river",
        harbor="Breakwater" if coast else "",
        travel_days=3 if coast else 5,
        capacity=72 if coast else 48,
        farmland=45 if coast else 62,
        resources={
            "fish": pool(
                "fish", "Banks" if coast else "River", 900 if coast else 240, 17 if coast else 3
            ),
            "wood": pool("wood", "Oak wood", 2600 if coast else 3900, 8 if coast else 12),
            "water": pool("water", "Spring", 2200, 175),
            "groundwater": pool("groundwater", "Aquifer", 6400 if coast else 8800, 0),
            "pasture": pool("pasture", "Commons", 540, 6),
            "herd": pool("herd", "Grazing pens", 12, 1),
            "ore": pool("ore", "Beach seams" if coast else "Hill mine", 1300 if coast else 19000, 0),
            "wild": pool("wild", "Shore" if coast else "Hedgerow", 200, 7),
        },
    )


def renew(w: World, town: str) -> None:
    e = w.economy
    pools = e.land[town].resources
    season = w.season
    weather = w.weather[town]
    for kind, body in pools.items():
        if not body.growth or body.stock == body.limit:
            continue
        rate = body.growth
        if kind == "water":
            rate = (
                rate * 2
                if weather == "rain"
                else rate * 2 // 5
                if weather in {"dry", "frost"}
                else rate
            )
        elif kind == "herd":
            rate = int(
                w.day % 45 == 0
                and season != "winter"
                and pools["pasture"].stock > 100
                and body.stock >= 2
            )
        else:
            if season == "winter" or weather in {"dry", "frost"}:
                rate //= 2
            rate = min(rate, body.stock // 8)
        growth = min(rate, body.limit - body.stock)
        body.stock += growth
        body.recovered += growth
    if season == "winter":
        for key, field in e.fields.items():
            if field.town == town and field.sown:
                e.lost_crops += field.sown
                w.emit(
                    field.owner,
                    "crop lost",
                    f"The ground froze before {key} could be brought in.",
                    town=town,
                    changes={"strips": -field.sown},
                )
                field.sown = field.growth = field.tended = 0
                field.soil = max(25, field.soil - 3)


def equip(w: World, n: str) -> None:
    p = w.people[n]
    skill = trade(p.work)
    if skill not in TOOLS or n in w.economy.tools:
        return
    tool = MATERIALS.get(skill, "tools")
    name = n + " " + tool
    grade = 2 + p.skills.get(skill, 0)
    life = 14 + grade * 4
    # The opening includes existing, partly worn equipment.
    w.economy.assets[name] = Asset(
        town=p.town,
        owner=n,
        tool=tool,
        maker=n,
        quality=grade,
        condition=6 + sum(map(ord, n)) % (life - 6),
        original=life,
    )
    w.economy.tools[n] = name


def potential(aptitude: int) -> int:
    return 3 + int(aptitude >= 55) + int(aptitude >= 80)


def learn(
    w: World, n: str, skill: str, experience: str, challenge: int, ceiling: int = 5, *, cause: int
) -> None:
    """Diminishing returns are bounded by novelty, aptitude and the source of feedback."""
    e = w.economy
    if not w.events or not w.events[0].number <= cause <= w.events[-1].number:
        raise Invalid("Learning requires a current experience.")
    evidence = w.events[cause - w.events[0].number]
    if (
        evidence.number != cause
        or evidence.skill != skill
        or n not in evidence.audience
        or (evidence.counterparty if evidence.kind == "lesson" else evidence.actor) != n
        or evidence.kind
        not in {
            "work",
            "lesson",
            "trial",
            "repair",
            "salvage",
            "prospect",
            "waterworks",
            "roof repair",
            "clothing repair",
            "handiwork",
            "finishing",
        }
    ):
        raise Invalid("The activity must involve this learner and skill.")
    if e.last_experience.get(n, 0) >= cause:
        return
    e.last_experience[n] = cause
    p = w.people[n]
    level = p.skills.get(skill, 0)
    if level >= ceiling or challenge < level:
        return
    memory = w.economy.experience.setdefault(n, {})
    context = skill + "/" + experience
    seen = memory.get(context, 0)
    if seen >= 2:
        return
    memory[context] = seen + 1
    aptitude = p.aptitude.get(skill, 50)
    if level >= potential(aptitude):
        return
    score = memory.get(skill, 0) + (challenge * 2 + aptitude // 25 + 1) // (1 + seen)
    if score >= 6 + level * 6:
        p.skills[skill] = level + 1
        memory[skill] = 0
        source = w.emit(
            n,
            "learned",
            f"{n} improved at {skill} through {experience}.",
            causes=[cause],
            changes={"proficiency": level + 1},
            skill=skill,
        )
        if n != w.player:
            development.interpret(
                p,
                source,
                w.at,
                "skill in " + skill,
                1,
                "encouraged",
                f"improved at {skill} through {experience}",
            )
            development.progress(
                w, n, "mastery", skill, source, level + 1, "New experience raised my skill."
            )
    else:
        memory[skill] = score


def sample(w: World, n: str, skill: str, charged: int = 0) -> str:
    p = w.people[n]
    known = w.economy.methods.get(n, [])
    level = p.skills.get(skill, 0)
    if skill not in TRIALS or skill in known or level < 1 or p.labor + charged < 3:
        raise Invalid("Choose a familiar operation, a new trial and three available hours")
    return TRIALS[skill]


def experiment(w: World, n: str, skill: str, *, charged: int = 0) -> None:
    material = sample(w, n, skill, charged)
    p = w.people[n]
    level = p.skills[skill]
    consume(w, n, material, 1)
    p.labor -= 3 - charged
    test = attempt(
        w,
        skill + " trial",
        level,
        3,
        ("repeatable improvement", "useful failed trial", "ruined sample"),
        int(p.aptitude.get(skill, 50) >= 75),
        stream=f"trial:{n}:{skill}",
    )
    source = w.emit(
        n,
        "trial",
        f"{n} tried a different {skill} process with {material}. Result was a {test.delta}.",
        check=test,
        skill=skill,
        changes={material: -1, "hours": -3},
    )
    if n != w.player:
        inspired = test.result == "success" or (
            test.result != "setback" and p.development.faculties.creativity >= 60
        )
        development.interpret(
            p,
            source,
            w.at,
            "skill in " + skill,
            1 if inspired else -1,
            "intrigued" if inspired else "frustrated",
            f"My {skill} trial yielded {test.delta}.",
        )
    if test.result == "success":
        w.economy.methods.setdefault(n, []).append(skill)
    if test.result != "setback":
        learn(w, n, skill, "trial with " + material, 4, cause=source)


def repair_plan(
    w: World, n: str, name: str, stock: str, *, selected: str = "", charged: int = 0
) -> Batch:
    e = w.economy
    p = w.people[n]
    tool = e.assets.get(name)
    if (
        not tool
        or name in e.occupied
        or not tool_here(w, n, tool)
        or tool.condition >= tool.original
        or tool.owner != n
    ):
        raise Invalid("Select damaged equipment in your custody")
    skill = p.skills.get("repair", 0) + int("repair" in e.methods.get(n, []))
    parts = inventory(w, stock)
    for material, qty, result in (
        ("parts", 1, 3 + skill),
        ("scrap", 2, 2 + skill),
        ("wood", 2, 1 + skill // 2),
    ):
        if (not selected or selected == material) and parts.get(material, 0) >= qty:
            quality = result
            break
    else:
        raise Invalid("Missing parts, salvage or timber for improvisation")
    hours = 1 + int(material != "parts") + int(skill == 0)
    if p.labor + charged < hours:
        raise Invalid("Insufficient time to work on this tool")
    return Batch(
        worker=n,
        skill="repair",
        account=stock,
        town=p.town,
        hours=hours,
        rank=quality,
        station=name,
        equipment_source=tool.source,
        improvised=material != "parts",
        inputs={material: qty},
        detail=material,
    )


def mend(
    w: World, n: str, name: str, stock: str, *, batch: Batch | None = None, charged: int = 0
) -> None:
    current = repair_plan(w, n, name, stock, selected=batch.detail if batch else "", charged=charged)
    if batch and batch != current:
        raise Invalid("The equipment or repair requirements changed.")
    material = current.detail
    quality, hours, qty = current.rank, current.hours, current.inputs[material]
    e = w.economy
    p = w.people[n]
    tool = e.assets[name]
    consume(w, stock, material, qty)
    prior = tool.condition
    tool.maker = n
    tool.quality = quality
    tool.original = tool.condition = 4 + 4 * quality
    p.labor -= hours - charged
    if material == "parts":
        make(w, stock, "scrap", 1)
    tool.source = w.emit(
        n,
        "repair",
        f"{n} restored {name} with {material} for {hours} hours.",
        skill="repair",
        causes=[tool.source],
        changes={"hours": -hours, material: -qty, "condition": tool.condition - prior},
    )
    if material != "parts":
        increase(e.markets[p.town].fallback, "repair with " + material, 1)
    learn(
        w, n, "repair", tool.tool + " with " + material, 1 + int(material != "parts"), cause=tool.source
    )


def salvage_pair(
    w: World, n: str, name: str, target: str, charged: int = 0
) -> tuple[Asset, Asset | None]:
    """The owner can give up one durable tool for scrap or a patch to another."""
    e = w.economy
    p = w.people[n]
    old = e.assets.get(name)
    if (
        old is None
        or not tool_here(w, n, old)
        or old.owner != n
        or old.original == 0
        or name in e.occupied
        or p.labor + charged < 3
    ):
        raise Invalid("No available equipment to dismantle")
    patch = e.assets.get(target)
    if target and (
        not patch
        or target in e.occupied
        or patch is old
        or not tool_here(w, n, patch)
        or patch.owner == w.player
        and n != w.player
        or patch.condition >= patch.original
        or patch.owner not in w.people
        or not w.people[patch.owner].alive
        or not e.donate.get(patch.owner, False)
    ):
        raise Invalid("No permission to patch that equipment")
    return old, patch


def salvage(w: World, n: str, name: str, target: str, *, charged: int = 0) -> None:
    old, patch = salvage_pair(w, n, name, target, charged)
    p = w.people[n]
    quantity = 2 + int(old.condition > old.original // 2)
    old.condition = old.original = 0
    p.labor -= 3 - charged
    if patch:
        patch.maker = n
        patch.quality = 1 + p.skills.get("repair", 0)
        patch.original = patch.condition = 4 + 4 * patch.quality
        quantity -= 2
    if quantity:
        make(w, n, "scrap", quantity)
    src = w.emit(
        n,
        "salvage",
        f"{n} stripped {name}" + (f" to patch {target}." if patch else "."),
        audience=[n, patch.owner] if patch else [n],
        causes=[old.source, patch.source if patch else 0],
        skill="repair",
        changes={"scrap": quantity, "hours": -3, "lost tool": -1},
    )
    old.source = src
    if patch:
        patch.source = src
    learn(w, n, "repair", "salvage " + old.tool, 3, cause=src)


def workshop(t: Task) -> bool:
    return t.verb in {"experiment", "salvage"} or (
        t.verb == "repair"
        and t.item not in {"well", "cistern", "roof", "clothes"}
        and not t.item.endswith(" roof")
    )


def workshop_plan(w: World, t: Task, *, starting: bool = False) -> Batch:
    """Freeze a method, tool identity and sample. Better supplies cannot change a quote."""
    p = w.people[t.actor]
    if t.verb == "repair":
        account = p.town + " market" if t.routine else t.actor
        selected = t.batch.detail if t.batch else ""
        b = repair_plan(w, t.actor, t.item, account, selected=selected, charged=t.charged)
        if t.routine:
            from . import freight

            if not at_service(w, t.actor, "market") or not freight.active(w, p.town):
                raise Invalid("The market cannot supply this repair.")
            m = w.economy.markets[p.town]
            if starting:
                t.proof = m.delegate
                t.limit = m.prices[b.detail] * b.inputs[b.detail]
                t.holds = {t.actor: {"coins": t.limit}}
            if m.delegate != t.proof or t.limit < 1:
                raise Invalid("The supplier changed.")
        return b
    b = Batch(
        worker=t.actor,
        skill=t.verb,
        account=t.actor,
        town=p.town,
        hours=3,
        rank=0,
        improvised=False,
        detail=t.item,
    )
    if t.verb == "experiment":
        b.inputs = {sample(w, t.actor, t.item, t.charged): 1}
        b.rank = p.skills[t.item]
    else:
        old, patch = salvage_pair(w, t.actor, t.item, t.target, t.charged)
        b.station = t.item
        b.equipment_source = old.source
        if patch:
            if starting:
                t.locks = [t.target]
                t.agreement = patch.source
                if patch.carried:
                    t.receive(patch.owner, "offer")
            elif t.agreement != patch.source or set(t.roles) != (
                {patch.owner} if patch.carried and patch.owner != t.actor else set()
            ):
                raise Invalid("The intended patch has changed.")
    return b


def plot_for(w: World, n: str, requested: str = "", account: str = "") -> tuple[str, Field] | None:
    p = w.people[n]
    season = w.season
    options = [
        (name, pad)
        for name, pad in w.economy.fields.items()
        if pad.town == p.town
        and name not in w.economy.occupied
        and pad.tended_day != w.day
        and (not requested or name == requested)
        and (not account or account == p.town + " market" or pad.owner == account)
        and (
            season == "spring"
            or (season in {"summer", "autumn"} and pad.sown > 0)
            or (season in {"autumn", "winter"} and not pad.sown and pad.soil < 90)
        )
        and (
            pad.owner in {n, account}
            or pad.owner == p.town
            or (pad.owner != w.player and w.economy.cultivate.get(pad.owner, False))
        )
    ]
    return min(
        options,
        key=lambda x: (season == "autumn" and not x[1].sown, x[1].owner != n, x[1].tended, x[0]),
        default=None,
    )


def defer_watering(w: World, n: str, field: Field, draw: int) -> bool:
    """A worker can leave a discretionary trip undone at the cost of crop growth."""
    e = w.economy
    t = field.town
    stock = e.land[t].resources["water"].stock
    p = w.people[n]
    # Current headcount and spring level are visible. No future weather or harvest.
    residents = max(1, e.markets[t].needs["food"] // 4)
    if stock < draw or stock > residents * 10 or n == w.player:
        return False
    caution = p.traits.get("diligence", 50) + p.traits.get("empathy", 50)
    risk = 2 * int(field.owner == n) + int(field.growth < 60)
    reserve = max(1, 3 + caution // 25 - risk + int(p.thirst > 0))
    if stock - draw >= reserve * residents:
        return False
    # One record per person and day, even if another job is attempted later.
    key = "watering " + n
    if w.signatures.get(key) != str(w.day):
        w.signatures[key] = str(w.day)
        w.emit(
            n,
            "conservation",
            f"{n} passed up irrigation with {stock} at the spring for {residents} residents. The crop will need another worker or lose growth.",
            changes={"proposed draw": draw, "reserve days": reserve, "spring": stock},
        )
    return True


def supplied(w: World, b: Batch) -> bool:
    return all(
        inventory(w, account).get(k, 0) >= v
        for account, items in b.supplies().items()
        for k, v in items.items()
    )


def seed_cost(w: World, account: str, field: Field, rank: int) -> tuple[int, int]:
    town = field.town
    saved = w.economy.stock[town + " seed"].get("grain", 0) if account == town + " market" else 0
    grain = inventory(w, account).get("grain", 0)
    amount = 3 * min(1 + rank // 2, field.strips - field.sown, (saved + grain) // 3)
    return min(saved, amount), max(0, amount - saved)


def field_stage(w: World, field: Field) -> str:
    if w.season == "spring" and field.sown < field.strips:
        return "sow"
    if w.season in {"spring", "summer"} and field.sown:
        return "tend"
    if w.season == "autumn" and field.sown:
        return "harvest"
    return "restore"


def irrigation(w: World, field: Field) -> int:
    weather = w.weather[field.town]
    return 0 if weather == "rain" or field_stage(w, field) != "tend" else 2 + int(weather == "dry")


def crop(field: Field, rank: int) -> int:
    return field.sown * (120 + min(360, field.growth) + field.soil * 2) * (80 + rank * 5) // 100


def reserve_seed(w: World, town: str, store: str, amount: int) -> None:
    seed = town + " seed"
    room = w.economy.land[town].farmland * 3 - w.economy.stock[seed].get("grain", 0)
    if room > 0 and amount:
        transfer(w, store, seed, "grain", min(room, amount))


def tend(
    w: World,
    n: str,
    account: str,
    rank: int,
    requested: str,
    *,
    routine: bool = False,
    method: Batch,
) -> int:
    selected = plot_for(w, n, requested, account)
    if not selected:
        return -1
    name, field = selected
    town = field.town
    e = w.economy
    water = e.land[town].resources["water"]
    market = town + " market"
    stage = field_stage(w, field)
    weather = w.weather[town]
    store = method.store
    handled = 0
    if stage == "sow":
        seed = town + " seed"
        from_store, from_sack = method.seed, method.grain
        strips = (from_store + from_sack) // 3
        if strips <= 0 or strips > field.strips - field.sown:
            return -1
        if from_store:
            consume(w, method.container or seed, "grain", from_store)
        if from_sack:
            consume(w, store, "grain", from_sack)
        field.sown += strips
        field.rotation = w.day // YEAR
        w.emit(
            n,
            "sowing",
            f"{n} sowed {strips} strips of {name}.",
            changes={"grain": -strips * 3, "strips": strips},
        )
    elif stage == "tend":
        draw = irrigation(w, field)
        if draw and (
            e.conserved.get(n, False)
            or not method.carried_water
            and (
                (routine and defer_watering(w, n, field, draw))
                or not process_water(w, town, "irrigation", draw)
            )
        ):
            increase(e.denied_work, "irrigation " + town, 1)
            return -1
        if draw:
            if method.carried_water:
                from .sources import use_held

                use_held(w, n, draw, "irrigation")
            else:
                withdraw(water, draw)
                increase(e.water_used, town + " irrigation", draw)
        field.tended += 1
        field.growth += max(
            0, 1 + int(rank >= 1) + int(weather == "rain") - int(weather in {"storm", "dry", "frost"})
        )
    elif stage == "harvest":
        if w.blocked.get("harvest", 0) > w.day:
            return -1
        handled = crop(field, rank)
        make(w, store, "grain", handled)
        # Dried straw is less efficient than split timber. The harvest size
        # bounds this secondary output.
        make(w, store, "straw", handled // 5)
        rent = handled // 20
        receiver = field.owner
        if account == market and field.owner in w.people and rent:
            receiver = rent_account(w, town, n, field.owner)
            transfer(w, store, receiver, "grain", rent)
        if account == market:
            if method.container:
                e.loads[n].seed = field.sown * 3
            else:
                reserve_seed(w, town, store, field.sown * 3)
        e.last_harvest[name] = handled
        field.previous = handled
        field.last_crop = w.day
        field.sown = field.growth = field.tended = 0
        field.soil = max(25, field.soil - 12)
        field.harvest_event = w.emit(
            n,
            "harvest",
            f"{n} brought in {handled} grain from {name}.",
            audience=[n, receiver] if receiver in w.people else [n],
            changes={"grain": handled, "soil": field.soil},
        )
    elif w.season in {"autumn", "winter"} and field.soil < 90:
        field.soil += 1
    else:
        return -1
    field.tended_day = w.day
    return handled


def labor_cost(skill: str, rank: int, improvised: bool) -> int:
    if skill == "till":
        return 3 if rank >= 2 else 2
    return (2 if skill in {"gather", "hearth", "roast"} else 4) + int(improvised)


def plan(
    w: World,
    n: str,
    skill: str,
    account: str,
    requested: str = "",
    *,
    projected: dict[str, int] | None = None,
    volunteer: bool = False,
    anticipate: bool = False,
    evidence: set[int] | None = None,
) -> Batch | None:
    """Quote one feasible batch without spending stock, time, money or randomness."""
    e = w.economy
    p = w.people[n]
    town = p.town
    if skill not in TASKS or skill == "home" or not can_work(w, n) or not authorized(w, n, skill):
        return None
    station = e.tools.get(n, "")
    tool = e.assets.get(station)
    equipped = bool(
        tool
        and tool.condition
        and not tool.depot
        and tool.owner == n
        and tool.town == town
        and tool.tool == MATERIALS.get(skill, "tools")
        and (trade(p.work) == skill or skill in MATERIALS)
    )
    level = p.skills.get(skill, 0)
    rank = min(5, level + int(skill in e.methods.get(n, [])))
    # A working mill and communal oven can outlast their specialist. Novices
    # first learn by hand and must spend supplies to fit or refit shared tools.
    workshop = town + " " + skill
    price = {}
    if (
        not equipped
        and skill in {"grind", "bake", "till"}
        and rank >= 1
        and account == town + " market"
    ):
        shared_tool = e.assets.get(workshop)
        stock = projected if projected is not None else e.stock[account]
        if shared_tool and shared_tool.condition and workshop not in e.occupied:
            equipped = True
        elif volunteer:
            equipped = False
        elif workshop in e.occupied:
            return None
        elif stock["parts"] >= 2 and stock["wood"] >= 2:
            equipped = True
            price = {"parts": 2, "wood": 2}
        elif stock["wood"] >= 5:
            equipped = True
            price = {"wood": 5}
        if equipped:
            station = workshop
            tool = shared_tool
    if not equipped:
        station = ""
    if station and station in e.occupied:
        return None
    improvised = skill in TOOLS and not equipped
    hours = labor_cost(skill, rank, improvised)
    if p.labor < hours:
        return None
    weather = w.weather[town]
    res = e.land[town].resources

    def supply(key: str) -> int:
        if anticipate:
            from .directions import expected

            return expected(w, n, key, evidence)
        return unclaimed(w, town, key)

    inv = projected if projected is not None else inventory(w, account)
    inputs: dict[str, int] = {}
    raw: dict[str, int] = {}
    outputs: dict[str, int] = {}
    detail = skill
    plot = stage = ""
    seed = grain = 0
    if skill == "till":
        chosen = plot_for(w, n, requested, account)
        if not chosen:
            return None
        plot, field = chosen
        stage = field_stage(w, field)
        if draw := irrigation(w, field):
            raw["water"] = draw
        if stage == "sow":
            seed, grain = seed_cost(w, account, field, rank // 2 if improvised else rank)
            if not seed + grain:
                return None
    elif skill == "fish":
        if weather == "storm":
            return None
        fish = min(
            max(0, supply("fish") - res["fish"].limit // 5) // 6,
            (7 + 2 * rank) if equipped else (2 + rank),
        )
        if not fish:
            return None
        raw["fish"] = outputs["fish"] = fish
    elif skill == "graze":
        herd = supply("herd")
        if herd < 2:
            return None
        raw = {"pasture": 4, "water": 2}
        outputs = {"food": min(herd, 4 + 2 * rank) if equipped else 3, "wool": 1}
    elif skill == "chop":
        wood = res["wood"]
        amount = min(
            (8 + rank) if equipped else 3 + rank,
            max(0, supply("wood") - wood.limit // 6) // 3,
        )
        if amount < 2:
            return None
        raw["wood"] = amount
        outputs = {"wood": amount // 2, "fuel": amount - amount // 2}
    elif skill == "mine":
        raw["ore"] = outputs["ore"] = 2 + rank
    elif skill == "forge":
        material = "scrap" if inv.get("scrap", 0) >= 2 else "ore"
        inputs = {material: 2, "fuel": 1}
        outputs = {"parts": 2 + rank if equipped else 1}
        detail = "forge from " + material
    elif skill == "weave":
        inputs = {"wool": 2}
        outputs = {"cloth": 1 + int(equipped and rank >= 2)}
    elif skill in {"grind", "bake", "hearth", "roast"}:
        food_batch = recipe(skill, rank, equipped, inv)
        if not food_batch:
            return None
        inputs, outputs, raw, detail = food_batch
    elif skill == "gather":
        found = min(2 + int(rank >= 2), max(0, supply("wild") - 40) // 4)
        if not found:
            return None
        raw["wild"] = found
        outputs = {"food": found}
    elif skill == "build":
        inputs = {"wood": 2}
        outputs = {"boards": 2 + int(equipped and rank >= 2)}
    elif skill == "repair":
        if inv.get("scrap", 0) >= 2:
            inputs = {"scrap": 2}
            outputs = {"parts": 1}
        else:
            inputs = {"wood": 1}
            outputs = {"scrap": 1}
    if any(inv.get(k, 0) < v for k, v in inputs.items()) or any(
        supply(k) < v for k, v in raw.items() if k != "water"
    ):
        return None
    return Batch(
        worker=n,
        town=town,
        account=account,
        skill=skill,
        rank=rank,
        hours=hours,
        station=station,
        equipment_source=tool.source if station and tool else 0,
        plot=plot,
        stage=stage,
        seed=seed,
        grain=grain,
        price=price,
        improvised=improvised,
        inputs=inputs,
        raw=raw,
        requires={"herd": 2} if skill == "graze" else {},
        outputs=outputs,
        detail=detail,
    )


def sources(w: World, b: Batch) -> bool:
    if any(unclaimed(w, b.town, k) < v for k, v in b.requires.items()):
        return False
    if any(unclaimed(w, b.town, k) < v for k, v in b.raw.items() if k != "water"):
        return False
    draw = b.raw.get("water", 0)
    if b.skill == "till":
        field = w.economy.fields.get(b.plot)
        if not field or b.stage != field_stage(w, field) or irrigation(w, field) > draw:
            return False
        draw = irrigation(w, field)
    if b.carried_water:
        from ..domain.accounts import free_jar

        return b.carried_water == b.raw.get("water") and draw <= b.carried_water <= free_jar(
            w, b.worker
        )
    return not draw or process_water(w, b.town, b.skill, draw)


def workplace(w: World, b: Batch) -> bool:
    """Verify the bound method. A different tool or a different field would be a new job."""
    from .geography import at_workplace

    n, town = b.worker, b.town
    if (
        not at_workplace(w, b)
        or not can_work(w, n)
        or w.people[n].town != town
        or not authorized(w, n, b.skill)
        or b.skill == "fish"
        and w.weather[town] == "storm"
        or b.plot
        and not plot_for(w, n, b.plot, b.account)
    ):
        return False
    if not b.station:
        return True
    asset = w.economy.assets.get(b.station)
    shared = b.station == town + " " + b.skill
    if b.price:
        return shared and (not asset or not asset.condition and asset.source == b.equipment_source)
    return bool(
        asset
        and asset.condition > 0
        and not asset.depot
        and asset.town == town
        and asset.source == b.equipment_source
        and asset.owner == (town if shared else n)
        and (shared or w.economy.tools.get(n) == b.station)
    )


def produce(
    w: World,
    n: str,
    skill: str,
    account: str,
    *,
    routine: bool = False,
    requested: str = "",
    batch: Batch | None = None,
    charged: int = 0,
) -> int:
    """Commit the agreed batch at completion, rechecking control, presence and scarce inputs."""
    b = batch or plan(w, n, skill, account, requested)
    if not b or (b.worker, b.account, b.skill) != (n, account, skill) or not workplace(w, b):
        return 0
    p = w.people[n]
    e = w.economy
    town = p.town
    weather = w.weather[town]
    hours = b.hours
    if p.labor < hours - charged:
        return 0
    if any(site in e.occupied for site in b.places()) or not supplied(w, b):
        return 0
    price = b.price
    tool = e.assets.get(b.station)
    workshop = town + " " + skill
    equipped = bool(b.station)
    rank, improvised = b.rank, b.improvised
    raw, inputs, outputs, detail = b.raw, b.inputs, b.outputs, b.detail
    res = e.land[town].resources
    if not sources(w, b):
        return 0
    if (
        skill == "till"
        and tend(
            w,
            n,
            account,
            rank // 2 if improvised else rank,
            b.plot,
            routine=routine,
            method=b,
        )
        < 0
    ):
        return 0
    if price:
        for k, v in price.items():
            consume(w, b.store, k, v)
        life = 18 + 4 * rank if "parts" in price else 10
        src = w.emit(
            n,
            "workshop",
            f"{n} fitted a shared {skill} station for {town}.",
            changes={k: -v for k, v in price.items()},
        )
        e.assets[workshop] = tool = Asset(
            town=town,
            site=p.site,
            owner=town,
            tool=skill,
            maker=n,
            quality=rank,
            condition=life,
            original=life,
            source=src,
        )
    for k, v in raw.items():
        if skill == "till":
            continue  # irrigation is settled against the actual weather by tend
        if k == "water":
            from .sources import collect, use_held

            if b.carried_water:
                use_held(w, n, v, skill)
            else:
                collect(w, town, v, skill)
        else:
            withdraw(res[k], v)
    for k, v in inputs.items():
        consume(w, b.providers.get(k, b.store), k, v)
    for k, v in outputs.items():
        make(w, b.store, k, v)
    p.labor -= hours - charged
    if tool and equipped:
        tool.condition = max(
            0, tool.condition - 1 - int(weather == "storm" and skill in {"chop", "till", "haul"})
        )
    market = e.markets[town]
    increase(e.work, skill, hours)
    if account == town + " market" and not b.container:
        for k, v in outputs.items():
            increase(market.output, k, v)
    if price or improvised or skill != trade(p.work) or "straw" in inputs:
        increase(market.fallback, detail, 1)
    experience = detail + (" by hand" if improvised else " with equipment")
    if skill in {"till", "fish", "chop", "graze", "gather", "haul"}:
        experience += " in " + weather
    changes = {"hours": -hours, **{k: -v for k, v in inputs.items()}, **outputs}
    source = w.emit(
        n,
        "work",
        f"{n} spent {hours} hours on {experience}.",
        changes=changes,
        practice=skill,
        beneficiary=account,
    )
    if account == n and outputs:
        development.progress(
            w, n, "independence", skill, source, 1, "I produced goods on my own account."
        )
    p.routine.outcome = source
    p.routine.repetitions = p.routine.repetitions + 1 if p.routine.last_skill == skill else 1
    p.routine.last_skill = skill
    learn(
        w,
        n,
        skill,
        experience,
        1 + int(improvised) + int(weather in {"storm", "dry", "frost"}),
        cause=source,
    )
    return hours


def process_water(w: World, town: str, method: str, amount: int) -> bool:
    # A commitment at the day boundary cannot run ahead of protected drinking.
    from .sources import available, claims, priority

    e = w.economy
    need = claims(w, town) if priority(w, town) else 0
    supply = available(w, town)
    if supply - need < amount or method not in {"hearth", "bake"} and spring_water(w, town) < amount:
        increase(e.denied_work, town + " limited " + method, 1)
        return False
    return True


def recipe(
    skill: str, rank: int, equipped: bool, inv: dict[str, int]
) -> tuple[dict[str, int], dict[str, int], dict[str, int], str] | None:
    """The market coverage estimate and actual work must use identical batches."""
    detail = skill
    inputs: dict[str, int] = {}
    outputs: dict[str, int] = {}
    raw: dict[str, int] = {}
    if skill == "grind":
        amount = min(inv.get("grain", 0), 18 + rank * 3 if equipped else 5 + rank)
        if amount <= 0:
            return None
        inputs = {"grain": amount}
        outputs = {"flour": amount if equipped else max(1, amount * 3 // 4)}
    elif skill == "bake":
        # Fish is perishable. Protect seed grain and prefer the fresh catch.
        portions = 22 + rank * 2 if equipped else 6 + rank
        fish = min(portions, inv.get("fish", 0))
        flour = min(portions - fish, inv.get("flour", 0))
        if not fish + flour:
            return None
        if fish:
            inputs["fish"] = fish
        if flour:
            inputs["flour"] = flour
        inputs["fuel"] = 2 if equipped else 1
        raw["water"] = (fish + flour + 4) // 5
        outputs = {"food": (fish + flour) * (3 + int(equipped and rank >= 2))}
        detail = "bake " + ("mixed" if flour and fish else "fish" if fish else "flour")
    elif skill == "roast":
        # Direct heat cooks fresh fish without drawing on a household's drinking claim.
        qty = min(4 + rank, inv.get("fish", 0))
        if qty <= 0:
            return None
        inputs = {"fish": qty, "fuel": 1}
        outputs = {"food": qty * (2 + int(rank >= 2))}
        detail = "roast fish"
    elif skill == "hearth":
        ingredient = next((k for k in ("fish", "flour", "grain") if inv.get(k, 0)), "")
        if not ingredient:
            return None
        qty = min(3 + rank // 2, inv[ingredient])
        inputs = {ingredient: qty, "fuel": 1}
        raw["water"] = 1
        outputs = {"food": qty * (2 + int(rank > 1 or ingredient == "flour"))}
        detail = "hearth " + ingredient
    if (
        "fuel" in inputs
        and inv.get("fuel", 0) < inputs["fuel"]
        and skill in {"hearth", "bake", "roast"}
        and inv.get("straw", 0) >= 2 * inputs["fuel"]
    ):
        inputs["straw"] = inputs.pop("fuel") * 2
        detail += " burning straw"
    return inputs, outputs, raw, detail


def rent_account(w: World, town: str, actor: str, owner: str) -> str:
    """Rent follows the title. Physical goods stay in the producing settlement."""
    if owner not in w.people:
        return owner
    from ..domain.presence import together

    if (owner == actor or together(w, actor, owner)) and owner not in w.civic.imprisoned:
        return owner
    site = w.people[actor].site
    for name, store in w.society.deposits.items():
        if store.owner == owner and store.town == town and store.site == site:
            return name
    from .custody import deposit

    event = w.emit(actor, "rent held", f"The rent due to {owner} awaits collection in {town}.")
    return deposit(w, town, owner, event, site)


def work_account(w: World, n: str, skill: str) -> str:
    p = w.people[n]
    if skill == intention(p) and w.economy.days_worked.get(n) != w.day:
        return p.town + " market"
    return n
