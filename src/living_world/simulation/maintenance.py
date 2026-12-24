"""A household member observes damage, looks for supplies and judges the actual offers."""

from ..domain import rations
from ..domain.presence import at_home, at_service, can_work
from ..domain.state import DAY, Invalid, Task, World
from ..domain.ways import RepairNeed
from . import attendance, directions, exchange, journeys, needs, prices, shelter, timing
from .proposals import Submit


def _available(w: World, n: str) -> bool:
    return (
        n != w.player
        and can_work(w, n)
        and n not in w.suspended
        and n not in w.journeys
        and w.people[n].labor >= timing.MENDING_HOURS
    )


def _materials(damage: RepairNeed) -> dict[str, int]:
    return shelter.ROOFING if damage.home else shelter.LINING


def _repair(n: str, damage: RepairNeed, material: str) -> Task:
    return Task(
        actor=n, verb="repair", item=damage.item, target=material if damage.home else damage.who
    )


def _notice(w: World, n: str, item: str, who: str) -> RepairNeed:
    request = Task(actor=n, verb="repair", item=item, target=who if item == "clothes" else "")
    terms = shelter.repair_plan(w, request)
    if terms.station in w.economy.occupied:
        raise Invalid("Another repair is under way.")
    if item == "clothes":
        garment = w.people[who].clothing
        return RepairNeed(
            who=who, source=garment.warning or garment.source, condition=garment.condition
        )
    roof = w.economy.assets[terms.station]
    return RepairNeed(
        home=terms.station.removesuffix(" roof"), who=n, condition=roof.condition, source=roof.source
    )


def _spare(w: World, n: str) -> int:
    """Retain the means of buying the meals still missing from personal stores."""
    return w.people[n].coins - rations.need(w, n) * prices.estimate(w, n, "food")


def _offer(w: World, n: str, damage: RepairNeed) -> Task | None:
    """Compare adequate lots at the stalls. Use carried goods before buying more."""
    options = []
    for material, amount in _materials(damage).items():
        short = amount - w.people[n].inventory.get(material, 0)
        if short <= 0:
            continue
        offer = exchange.quote(w, n, material, short, True, budget=_spare(w, n))
        if offer.amount == short:
            options.append(offer)
    if not options:
        return None
    best = min(options, key=lambda q: (q.price * q.amount, q.amount))
    return Task(actor=n, verb="buy", item=best.item, units=best.amount, limit=best.price)


def undertake(w: World, n: str, damage: RepairNeed, *, source: int, submit: Submit) -> bool:
    if not _available(w, n):
        return False
    p = w.people[n]
    method = next((k for k, qty in _materials(damage).items() if p.inventory.get(k, 0) >= qty), "")
    hours = timing.MENDING_HOURS
    tasks: list[Task] = []
    expense = 0
    if not method:
        if not at_service(w, n, "market") or not (buy := _offer(w, n, damage)):
            w.emit(
                n,
                "materials unavailable",
                f"{n} could not obtain enough for {damage.item} with the money to spare.",
                causes=[source, damage.source],
                audience=[n],
            )
            return False
        method = buy.item
        hours += 1
        expense = buy.limit * buy.units
        tasks.append(buy)
    work = _repair(n, damage, method)
    tasks.append(work)
    why = w.emit(
        n,
        "household decision",
        f"{n} set aside time to repair {damage.item} using {method}.",
        choice=damage.item,
        causes=[source, damage.source],
        audience=[],
        changes={"hours": hours, "cost": expense, "condition": damage.condition},
    )
    try:
        if len(tasks) > 1:
            journey = journeys.sequence(
                w, n, "obtain materials and repair " + damage.item, tasks, decision=why, submit=submit
            )
            return not journey.result or journey.result.status == "completed"
        work.decision = why
        submit(w, work)
        return True
    except Invalid as exc:
        w.emit(n, "repair deferred", f"{n} could not start the work. {exc}", causes=[why], audience=[n])
        return False


def arrange(w: World, n: str, item: str, who: str, *, submit: Submit) -> bool:
    if not _available(w, n):
        return False
    try:
        damage = _notice(w, n, item, who)
    except Invalid:
        return False
    p = w.people[n]
    materials = _materials(damage)
    if at_service(w, n, "market") or any(p.inventory.get(k, 0) >= v for k, v in materials.items()):
        return undertake(w, n, damage, source=0, submit=submit)
    directions.learn(w, n, encounter=who if who != n else "")
    if p.coins <= 0 or all(prices.sold_out(w, n, k) for k in materials):
        return False
    value = needs.home_value(w, n) + p.traits.get("diligence", 50) // 5 + int(not damage.condition) * 12
    if who != n:
        value += p.traits.get("empathy", 50) // 5
    hours = timing.MENDING_HOURS + 1
    visit = timing.labor("market", hours)
    visit.review = "materials"
    visit.mending = damage
    reason = journeys.consider(
        w,
        n,
        "look for supplies for " + damage.item,
        [visit],
        value=value,
        decision=damage.source,
        due=attendance.free_until(w, n, (w.day + 1) * DAY),
        reason="I need " + " or ".join(f"{units} {k}" for k, units in materials.items()) + ".",
        submit=submit,
    )
    return not reason


def _roofs(w: World, *, submit: Submit) -> None:
    for label, home in w.economy.homes.items():
        station = label + " roof"
        roof = w.economy.assets.get(station)
        if not roof or roof.condition > 4 or station in w.economy.occupied:
            continue
        present = [n for n in w.living() if at_home(w, n) == label and w.people[n].age >= 18]
        for n in sorted(present, key=lambda k: (k != home.delegate, w.people[k].claim_order)):
            p = w.people[n]
            diligence = p.traits.get("diligence", 50)
            if diligence >= 10 * roof.condition and arrange(w, n, "roof", n, submit=submit):
                break


def upkeep(w: World, *, submit: Submit) -> None:
    _roofs(w, submit=submit)
    for n in w.living():
        p = w.people[n]
        garment = p.clothing
        if n == w.player or garment.condition > 30 or n in w.travel or n in w.civic.imprisoned:
            continue
        k = p.guardian if p.age < 18 and p.guardian else n
        if not shelter.can_clothe(w, k, n) or k == w.player:
            garment.obstacle = "awaiting a caregiver"
            continue
        q = w.people[k]
        reserve = 15 if w.season in {"winter", "autumn"} else 6
        threshold = reserve + q.traits.get("diligence", 50) // 7
        if garment.condition > threshold:
            continue
        if not arrange(w, k, "clothes", n, submit=submit):
            garment.obstacle = (
                "no free time" if not _available(w, k) else "cloth or the means to buy it unavailable"
            )
        else:
            garment.obstacle = ""
