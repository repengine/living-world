"""Occupied houses and clothing weather. Protection, purchases and repairs each have costs."""

from ..domain.accounts import consume, free_cistern, increase
from ..domain.presence import at_home, at_service
from ..domain.resources import Asset, Batch
from ..domain.state import DAY, Invalid, Task, World
from .production import can_work, learn
from .proposals import Submit


def build(w: World, label: str, n: str) -> None:
    if w.edition != "E2":
        return
    e = w.economy
    home = e.homes[label]
    rank = w.people[n].skills.get("build", 0)
    life = 30 + rank * 5
    e.assets[label + " roof"] = Asset(
        town=home.town,
        owner=home.owner,
        tool="roof",
        maker=n,
        quality=rank,
        original=life,
        condition=12 + sum(map(ord, label)) % (life - 11),
    )


def roof_access(w: World, n: str, place: str) -> int:
    from .ways import authorized, inn

    home = place.removesuffix(" roof")
    p = w.people[n]
    if home == at_home(w, n):
        return 0
    if not home or home != inn(w, p.town) or p.site != w.economy.homes[home].site:
        raise Invalid("Visit the inn to work on its roof.")
    return authorized(w, n, "mend", home)


def mend(w: World, n: str, *, batch: Batch | None = None, charged: int = 0) -> None:
    p = w.people[n]
    e = w.economy
    place = batch.station if batch else p.home + " roof"
    roof_access(w, n, place)
    home = place.removesuffix(" roof")
    roof = e.assets.get(place)
    if (
        w.edition != "E2"
        or roof is None
        or roof.town != p.town
        or roof.condition >= roof.original
        or not can_work(w, n)
        or p.labor < 2 - charged
    ):
        raise Invalid("Choose a damaged roof where you live and leave two hours free")
    item, qty = next(iter(batch.inputs.items())) if batch else roofing(w, n)
    consume(w, n, item, qty)
    p.labor -= 2 - charged
    skill = max(p.skills.get("build", 0), p.skills.get("repair", 0))
    previous = roof.condition
    from .making import covering

    if cover := covering(w, home):
        cover.installed = ""
        cover.source = w.emit(
            n,
            "cover removed",
            f"{n} took down the {cover.design.name} when patching {home}.",
            audience=[n, cover.holder] if cover.holder in w.people else [n],
            causes=[cover.source],
        )
    roof.quality = skill + (2 if item == "boards" else 0)
    roof.maker = n
    roof.condition = roof.original = max(previous + 1, 20 + 5 * roof.quality)
    increase(e.work, "roof", 2)
    members = [k for k in w.living() if at_home(w, k) == home]
    roof.source = w.emit(
        n,
        "roof repair",
        f"{n} patched the roof at {home} with {qty} {'board' if item == 'boards' and qty == 1 else item}.",
        audience=[n, *members],
        causes=[roof.source],
        skill="repair",
        changes={item: -qty, "hours": -2, "condition": roof.condition - previous},
    )
    learn(w, n, "repair", "roof with " + item, 2, cause=roof.source)


def weather(w: World, groups: dict[str, list[str]]) -> None:
    if w.edition != "E2":
        return
    e = w.economy
    for label, members in groups.items():
        home = e.homes[label]
        sky = w.weather[home.town]
        roof = e.assets[label + " roof"]
        roof.owner = home.owner
        if sky not in {"rain", "storm"} and roof.condition > 4:
            continue
        present = [k for k in members if at_home(w, k) == label]
        witness = present[0] if present else ""
        if sky == "storm" and roof.condition:
            roof.condition -= 1
            if roof.condition in {4, 0}:
                urgent = roof.condition == 0
                message = (
                    "Rain can reach stored meals and disturb rest."
                    if urgent
                    else "Loose shingles could let the rain in."
                )
                roof.source = w.emit(
                    witness,
                    "roof leak" if urgent else "roof warning",
                    f"{label}. {message} Repair the roof with one board or two wood.",
                    town=home.town,
                    audience=present,
                    causes=[roof.source],
                    until=w.at + DAY,
                    urgent=urgent,
                    changes={"condition": roof.condition},
                )
        elif sky in {"storm", "rain"} and not roof.condition:
            from .making import covering

            if cover := covering(w, label):
                cover.condition -= 1
                cover.source = w.emit(
                    witness,
                    "shelter",
                    f"The {cover.design.name} kept the rain out of {label}."
                    + (" It needs replacing." if not cover.condition else ""),
                    town=home.town,
                    audience=present,
                    causes=[cover.source, roof.source],
                    changes={"condition": -1},
                )
                continue
            pantry = e.stock[label + " pantry"]
            waste = min(pantry.get("food", 0), 2 if sky == "storm" else 1)
            if waste:
                pantry["food"] -= waste
                increase(e.spoiled, "food", waste)
            storage = min(free_cistern(w, label), 1)
            if storage:
                e.cisterns[label] -= storage
                e.spilled += storage
            hours = 0
            for k in present:
                if w.people[k].labor:
                    w.people[k].labor -= 1
                    hours += 1
            roof.source = w.emit(
                witness,
                "rain damage",
                f"Rain came through at {label}. The household lost rest and {waste} portions.",
                town=home.town,
                audience=present,
                causes=[roof.source],
                changes={"food": -waste, "water": -storage, "hours": -hours},
            )


def roofing(w: World, n: str) -> tuple[str, int]:
    return ("boards", 1) if w.people[n].inventory.get("boards", 0) else ("wood", 2)


def _can_clothe(w: World, n: str, who: str) -> bool:
    from ..domain.presence import together as near

    return who == n or (
        who in w.people
        and who != w.player
        and w.people[who].age < 18
        and w.people[who].guardian == n
        and near(w, n, who)
        and who not in w.civic.imprisoned
    )


def repair_plan(w: World, t: Task) -> Batch:
    n = t.actor
    p = w.people[n]
    if not can_work(w, n) or p.labor < 2 - t.charged:
        raise Invalid("Set aside two hours for repairs.")
    if t.item == "clothes":
        who = t.target or n
        if not _can_clothe(w, n, who):
            raise Invalid("Choose your clothes or those of a dependent here.")
        garment = w.people[who].clothing
        if garment.condition == garment.original:
            raise Invalid("These clothes are still in good order.")
        place = "clothing:" + who
        materials = {"cloth": 1}
        rank = max(p.skills.get("weave", 0), p.skills.get("sew", 0))
    else:
        place = t.item if t.item.endswith(" roof") else p.home + " roof"
        permit = roof_access(w, n, place)
        if t.batch and t.agreement != permit:
            raise Invalid("Permission to repair this roof changed.")
        t.agreement = permit
        roof = w.economy.assets.get(place)
        if not roof or roof.town != p.town or roof.condition >= roof.original:
            raise Invalid("Choose a damaged roof where you live.")
        item, units = next(iter(t.batch.inputs.items())) if t.batch else roofing(w, n)
        if t.target in {"wood", "boards"}:
            item, units = t.target, 2 if t.target == "wood" else 1
        materials = {item: units}
        rank = max(p.skills.get("build", 0), p.skills.get("repair", 0))
    return Batch(
        worker=n,
        skill="repair",
        account=n,
        town=p.town,
        hours=2,
        rank=rank,
        improvised=False,
        detail=t.item,
        inputs=materials,
        station=place,
        equipment_source=w.people[t.target or n].clothing.source if t.item == "clothes" else 0,
    )


def clothe(w: World, n: str, who: str, batch: Batch | None, charged: int) -> None:
    p = w.people[n]
    if (
        not batch
        or batch.station != "clothing:" + who
        or not _can_clothe(w, n, who)
        or p.labor < 2 - charged
    ):
        raise Invalid("Clothing, time or recipient is unavailable.")
    garment = w.people[who].clothing
    if garment.condition >= garment.original:
        raise Invalid("The garment has already been renewed.")
    consume(w, n, "cloth", 1)
    p.labor -= 2 - charged
    previous = garment.condition
    garment.maker = n
    garment.condition = garment.original = max(previous + 1, 180 + 30 * batch.rank)
    garment.obstacle = ""
    increase(w.economy.work, "sew", 2)
    garment.source = w.emit(
        n,
        "clothing repair",
        f"{n} lined and patched clothing for {who}.",
        audience=[n, who],
        changes={"cloth": -1, "hours": -2, "condition": garment.condition - previous},
        causes=[garment.source, garment.warning],
        skill="sew",
    )
    learn(w, n, "sew", "patch and line clothing", 2, cause=garment.source)


def arrange(w: World, n: str, item: str, who: str, *, submit: Submit) -> bool:

    p = w.people[n]
    if n == w.player or n in w.suspended or not can_work(w, n) or p.labor < 2:
        return False
    t = Task(actor=n, verb="repair", item=item, target=who if item == "clothes" else "")
    b = repair_plan(w, t)
    if b.station in w.economy.occupied:
        return False
    material, amount = next(iter(b.inputs.items()))
    short = max(0, amount - p.inventory.get(material, 0))
    if short:
        price = w.economy.markets[p.town].prices[material]
        if (
            not at_service(w, n, "market")
            or p.labor < 3
            or p.coins - short * price < 6
            or w.economy.stock[p.town + " market"][material] < short
        ):
            return False
        t = Task(
            actor=n,
            verb="buy",
            target=t.target,
            item=material,
            units=short,
            limit=price,
            follow="repair",
            follow_item=item,
            follow_target=t.target,
        )
    evidence = (
        w.people[who].clothing.warning if item == "clothes" else w.economy.assets[b.station].source
    )
    t.cause = w.emit(
        n,
        "household decision",
        f"{n} set aside time to repair {item}.",
        audience=[],
        choice=item,
        causes=[evidence],
        changes={"hours": 2 + int(bool(short)), "cost": t.limit * short},
    )
    submit(w, t)
    return True


def upkeep(w: World, *, submit: Submit) -> None:
    """A resident responds to a known shortage before damage next falls due."""
    e = w.economy
    for label, home in e.homes.items():
        roof = e.assets.get(label + " roof")
        if not roof or roof.condition > 4 or label + " roof" in e.occupied:
            continue
        for n in w.living():
            p = w.people[n]
            if (
                at_home(w, n) == label
                and p.age >= 18
                and (n == home.delegate or e.extra_shift.get(n, False))
                and p.traits.get("diligence", 50) >= 10 * roof.condition
                and arrange(w, n, "roof", n, submit=submit)
            ):
                break
    for n in w.living():
        p = w.people[n]
        garment = p.clothing
        if n == w.player or garment.condition > 30 or n in w.travel or n in w.civic.imprisoned:
            continue
        k = p.guardian if p.age < 18 and p.guardian else n
        if not _can_clothe(w, k, n) or k == w.player:
            garment.obstacle = "awaiting a caregiver"
            continue
        q = w.people[k]
        reserve = 15 if w.season in {"winter", "autumn"} else 6
        threshold = reserve + q.traits.get("diligence", 50) // 7
        if garment.condition > threshold:
            continue
        if not arrange(w, k, "clothes", n, submit=submit):
            garment.obstacle = (
                "no free time"
                if not can_work(w, k) or q.labor < 2
                else "cloth or the means to buy it unavailable"
            )
        else:
            garment.obstacle = ""


def exposure(w: World) -> None:
    """Distinguish wear, the actual night's conditions and their effect on rest."""
    e = w.economy
    covered = {x.installed for x in w.workshop.pieces.values() if x.installed}
    for n in w.living():
        p = w.people[n]
        if p.born_today(w.day):
            continue
        garment = p.clothing
        roof = e.assets.get(p.home + " roof")
        home = e.homes.get(p.home)
        sheltered = (
            bool(
                home
                and at_home(w, n)
                and (not roof or roof.condition or p.home in covered)
                and n not in w.travel
            )
            or n in w.civic.imprisoned
        )
        sky = w.weather[p.town]
        before = garment.condition
        wear = 1 + int(n in w.travel or sky == "storm" or p.age < 3)
        garment.condition = max(0, before - wear)
        garment.sheltered = sheltered
        audience = [n]
        if p.guardian:
            from ..domain.presence import together as near

            if near(w, n, p.guardian):
                audience.append(p.guardian)
        if before > 30 >= garment.condition or before and not garment.condition:
            garment.warning = w.emit(
                n,
                "worn clothes",
                f"{n}'s clothing is {'worn through' if not garment.condition else 'wearing thin'}. One length of cloth and two hours would mend it.",
                audience=audience,
                causes=[garment.source],
                changes={"condition": garment.condition},
                urgent=not garment.condition,
                until=w.at + DAY,
            )
        chill = int(sky == "frost") * (int(not sheltered) + int(not garment.condition))
        if not sheltered and sky in {"rain", "storm"} and not garment.condition:
            chill += 1
        garment.fatigue = min(p.labor, chill)
        if chill:
            p.labor -= garment.fatigue
            increase(e.work_lost, n, garment.fatigue)
            garment.nights += 1
            reason = "without a dry roof" if not sheltered else "in worn clothing"
            garment.exposed = w.emit(
                n,
                "cold night",
                f"{n} lost sleep {reason}.",
                audience=audience,
                causes=[
                    garment.warning,
                    roof.source if roof and not sheltered and n not in w.travel else 0,
                    garment.exposed,
                ],
                changes={
                    "hours": -garment.fatigue,
                    "sheltered": int(sheltered),
                    "clothing": garment.condition,
                },
                urgent=garment.nights == 1,
                until=w.at + DAY,
            )
        else:
            garment.nights = max(0, garment.nights - 1)
    for cover in w.workshop.pieces.values():
        if cover.installed and not cover.condition:
            cover.installed = ""
