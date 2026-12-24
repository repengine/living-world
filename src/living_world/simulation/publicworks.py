"""A grant can fund an undertaking. Only a worker can carry it out."""

from __future__ import annotations

from dataclasses import dataclass

from ..domain.accounts import available, consume, transfer
from ..domain.presence import at_service, present
from ..domain.state import DAY, H, Invalid, Task, WorkOrder, World
from . import freight, water
from .decisions import Ask, weigh
from .proposals import Submit


@dataclass(frozen=True)
class Specification:
    material: str
    quantity: int
    hours: int
    skill: str
    station: str
    service: str


def specification(town: str, operation: str, item: str) -> Specification:
    if operation == "repair road" and not item:
        return Specification("wood", 1, 2, "build", "crossing", "crossing")
    if operation == "repair" and item in {"well", "cistern"}:
        material, qty = next(iter(water.materials(operation).items()))
        return Specification(material, qty, water.PROJECT_HOURS, "build", town + " " + item, "water")
    raise Invalid("That work has no public specification.")


def upkeep(w: World, town: str, ask: Ask, *, submit: Submit) -> None:
    """Discretionary spending requires a known defect and a present officeholder."""
    issuer = w.civic.leaders.get(town, "")
    if (
        not freight.present(w, town, issuer)
        or issuer == w.player
        or issuer in w.tasks
        or not at_service(w, issuer, "council")
        or w.treasury[town] <= 360
    ):
        return
    needs: list[tuple[str, str, int, int]] = []
    for item in ("well", "cistern"):
        works = w.economy.projects.get(town + " " + item)
        if works and not works.remaining and works.condition <= 5 and at_service(w, issuer, "water"):
            needs.append(("repair", item, 5 - works.condition, works.source))
    if (days := w.blocked.get("road", 0) - w.day) > 0 and at_service(w, issuer, "crossing"):
        needs.append(("repair road", "", min(days, 5), 0))
    for operation, item, severity, cause in needs:
        spec = specification(town, operation, item)
        if spec.station in w.economy.occupied:
            continue
        price = w.economy.markets[town].prices[spec.material] * spec.quantity + 4 * spec.hours
        if price > w.treasury[town] - 360:
            continue
        decision, source = weigh(
            w,
            issuer,
            f"The {spec.station} needs work. Supplies and labor would cost {price} public coins.",
            {
                "keep the money in reserve": 50,
                "seek a worker": w.people[issuer].traits.get("diligence", 50) + severity * 10,
            },
            ask,
            kind="upkeep decision",
            causes=(cause,),
        )
        if decision == "seek a worker":
            response = commission(w, issuer, source, operation, ask, item=item, submit=submit)
            w.emit(issuer, "upkeep", response, causes=[source], public=True)


def commission(
    w: World, issuer: str, mandate: int, operation: str, ask: Ask, *, item: str = "", submit: Submit
) -> str:

    from .politics import eligible

    chair = w.people[issuer]
    town = chair.town
    spec = specification(town, operation, item)
    if (
        not 0 < mandate <= w.serial
        or w.civic.leaders.get(town) != issuer
        or not freight.present(w, town, issuer)
        or not at_service(w, issuer, "council")
    ):
        return "A serving chair must authorize the work."
    supplier = town + " market"
    market = w.economy.markets[town]
    if not freight.active(w, town):
        return "No authorized supplier can release the materials."
    if available(w, supplier, spec.material) < spec.quantity:
        return f"The market lacks {spec.material}."
    price = market.prices[spec.material] * spec.quantity
    wage = 4 * spec.hours
    if available(w, town, "coins") < price + wage:
        return "The treasury cannot fund both wages and supplies."
    if spec.station in w.economy.occupied:
        return "The site is already in use."
    # Approach people who can hear the offer. A trade title is neither a
    # qualification nor consent. A refusal leaves the offer open to others.
    source = w.emit(
        issuer,
        "work offer",
        f"{issuer} offers {wage} coins for {spec.hours} hours of work at the {spec.station}.",
        causes=[mandate],
        public=True,
        urgent=bool(w.player and present(w, w.player, town, chair.site)),
    )
    for n in eligible(w, town):
        p = w.people[n]
        if (
            n in {w.player, issuer}
            or not at_service(w, n, spec.service)
            or not at_service(w, n, "market")
            or n in w.tasks
            or n in w.suspended
            or p.site != chair.site
            or p.labor < spec.hours
            or p.health <= 15
        ):
            continue
        accept = f"work at the {spec.station}"
        choice, decision = weigh(
            w,
            n,
            f"{issuer} offered me {wage} coins for {spec.hours} hours of work at the {spec.station}.",
            {
                "keep my time free": 40 + p.hunger * 10 + p.thirst * 25 + max(0, 4 - p.labor) * 8,
                accept: p.traits.get("diligence", 50)
                + p.skills.get(spec.skill, 0) * 3
                + max(0, wage - p.coins),
            },
            ask,
            kind="work decision",
            causes=(source,),
        )
        if choice != accept:
            continue
        order = WorkOrder(
            mandate=mandate,
            issuer=issuer,
            payer=town,
            worker=n,
            operation=operation,
            station=spec.station,
            supplier=supplier,
            delegate=market.delegate,
            material=spec.material,
            quantity=spec.quantity,
            price=price,
            wage=wage,
            expires=w.at + DAY,
        )
        key = "contract " + spec.station
        previous = w.civic.service.get(key)
        w.civic.service[key] = mandate
        try:
            submit(
                w,
                Task(
                    actor=n,
                    verb=operation,
                    item=item,
                    commission=order,
                    agreement=mandate,
                    cause=source,
                    decision=decision,
                ),
            )
        except Invalid as exc:
            if previous is not None:
                w.civic.service[key] = previous
            else:
                del w.civic.service[key]
            w.emit(n, "obstacle", str(exc), causes=[decision])
            continue
        return f"{n} agreed to the work for {wage} coins. Supplies will cost {price}."
    return "No willing worker had the time available."


def validate(w: World, t: Task) -> None:
    spec = specification(t.town, t.verb, t.item)
    station = t.batch.places() if t.batch else t.locks
    if (
        t.units != 1
        or t.effort != spec.hours
        or station != [spec.station]
        or not at_service(w, t.actor, spec.service)
    ):
        raise Invalid("The work requirements or site changed.")
    if order := t.commission:
        if (
            not 0 < order.mandate == t.agreement <= w.serial
            or t.actor != order.worker
            or order.operation != t.verb
            or order.station != spec.station
            or w.civic.service.get("contract " + order.station) != order.mandate
            or not at_service(w, t.actor, "market")
            or w.at > order.expires
            or order.payer != t.town
            or order.supplier != t.town + " market"
            or order.material != spec.material
            or order.quantity != spec.quantity
            or not freight.active(w, t.town)
            or order.delegate != w.economy.markets[t.town].delegate
        ):
            raise Invalid("The work or supply authorization is no longer valid.")
    elif t.agreement:
        raise Invalid("A public contract needs an accepted offer.")


def quote(w: World, t: Task) -> int:
    spec = specification(t.town, t.verb, t.item)
    t.effort = spec.hours
    order = t.commission
    if order:
        t.holds = {order.payer: {"coins": order.wage + order.price}}
    if t.verb == "repair":
        if not order or order.supplier != t.town + " market":
            raise Invalid("Missing supply authority.")
        t.batch = water.project_plan(w, t)
    else:
        t.locks = [spec.station]
        t.holds[order.supplier if order else t.actor] = {spec.material: spec.quantity}
    validate(w, t)
    return H * t.effort


def complete(w: World, t: Task) -> None:
    spec = specification(t.town, t.verb, t.item)
    if t.due != w.at or t.elapsed + w.at - t.started != spec.hours * H:
        raise Invalid("Work is incomplete.")
    validate(w, t)
    order = t.commission
    if t.verb == "repair":
        water.project(w, t)
    else:
        consume(w, order.supplier if order else t.actor, spec.material, spec.quantity)
        w.people[t.actor].labor -= spec.hours - t.charged
    w.civic.construction[t.town] += 1
    if order:
        if order.price:
            transfer(w, order.payer, order.supplier, "coins", order.price)
        transfer(w, order.payer, t.actor, "coins", order.wage)
        del w.civic.service["contract " + order.station]
        w.emit(
            t.actor,
            "public payment",
            f"{order.payer} paid {order.wage} coins to {t.actor} and {order.price} for supplies.",
            causes=[order.mandate, t.decision],
            public=True,
            changes={"wage": order.wage, "supplies": order.price},
        )
    if t.verb == "repair":
        return
    changes = {spec.material: -spec.quantity, "hours": -spec.hours}
    before = w.blocked.get("road", 0)
    w.blocked["road"] = max(w.day, before - 2)
    changes["days saved"] = max(0, before - w.blocked["road"])
    w.emit(
        t.actor,
        "road",
        f"{t.actor} reinforces the bank by the crossing.",
        public=True,
        causes=[t.agreement, t.decision],
        changes=changes,
        skill=spec.skill,
        beneficiary=t.town,
    )
