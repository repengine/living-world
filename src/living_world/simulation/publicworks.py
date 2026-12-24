"""A grant can fund an undertaking. Only a worker can carry it out."""

from __future__ import annotations

from dataclasses import dataclass

from ..domain.accounts import available, consume, transfer
from ..domain.presence import present
from ..domain.state import DAY, H, Invalid, Task, WorkOrder, World
from . import freight
from .decisions import Ask, weigh


@dataclass(frozen=True)
class Specification:
    material: str
    quantity: int
    hours: int
    skill: str
    station: str


WORKS = {"repair road": Specification("wood", 1, 2, "build", "crossing")}


def commission(w: World, issuer: str, mandate: int, operation: str, ask: Ask) -> str:
    from .clock import begin
    from .politics import eligible

    spec = WORKS[operation]
    chair = w.people[issuer]
    town = chair.town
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
            n == w.player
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
            supplier=supplier,
            delegate=market.delegate,
            material=spec.material,
            quantity=spec.quantity,
            price=price,
            wage=wage,
            expires=w.at + DAY,
        )
        try:
            begin(
                w,
                Task(
                    actor=n,
                    verb=operation,
                    commission=order,
                    agreement=mandate,
                    cause=source,
                    decision=decision,
                ),
            )
        except Invalid as exc:
            w.emit(n, "obstacle", str(exc), causes=[decision])
            continue
        return f"{n} agreed to the work for {wage} coins. Supplies will cost {price}."
    return "No willing worker had the time available."


def validate(w: World, t: Task) -> None:
    spec = WORKS[t.verb]
    if t.units != 1 or t.effort != spec.hours or t.locks != [spec.station]:
        raise Invalid("The work requirements changed.")
    if order := t.commission:
        if (
            not 0 < order.mandate == t.agreement <= w.serial
            or t.actor != order.worker
            or order.operation != t.verb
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
    spec = WORKS[t.verb]
    t.locks = [spec.station]
    t.effort = spec.hours
    validate(w, t)
    if order := t.commission:
        t.holds = {
            order.payer: {"coins": order.wage + order.price},
            order.supplier: {order.material: order.quantity},
        }
    else:
        t.holds = {t.actor: {spec.material: spec.quantity}}
    return H * t.effort


def complete(w: World, t: Task) -> None:
    spec = WORKS[t.verb]
    if t.due != w.at or t.elapsed + w.at - t.started != spec.hours * H:
        raise Invalid("Work is incomplete.")
    validate(w, t)
    changes = {spec.material: -spec.quantity, "hours": spec.hours}
    if order := t.commission:
        consume(w, order.supplier, order.material, order.quantity)
        if order.price:
            transfer(w, order.payer, order.supplier, "coins", order.price)
        transfer(w, order.payer, t.actor, "coins", order.wage)
        changes.update(wage=order.wage, supplies=order.price)
    else:
        consume(w, t.actor, spec.material, spec.quantity)
    w.people[t.actor].labor -= spec.hours - t.charged
    before = w.blocked.get("road", 0)
    w.blocked["road"] = max(w.day, before - 2)
    changes["days saved"] = max(0, before - w.blocked["road"])
    w.civic.construction[t.town] += 1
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
