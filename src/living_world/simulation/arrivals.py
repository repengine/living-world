"""Delivery to a particular place and communication to the interested people."""

from ..domain.accounts import increase, inventory
from ..domain.knowledge import witness
from ..domain.resources import Cargo
from ..domain.state import DAY, World
from ..domain.ties import Notice, Pickup
from . import custody
from .freight import closed


def _witness(w: World, lot: Cargo, n: str) -> bool:
    return witness(w, n, lot.destination, lot.site) and n not in w.civic.imprisoned


def _receipt(w: World, lot: Cargo) -> None:
    town, site = lot.destination, lot.site
    m = w.economy.markets[town]
    owner = lot.buyer
    if owner in w.people:
        owner = custody.deposit(w, town, owner, lot.source, site)
    if owner == town + " market" and site != w.services[town]["market"]:
        owner = custody.deposit(w, town, town, lot.source, site, held=True)
    increase(inventory(w, owner), lot.item, lot.units)
    increase(w.economy.deliveries, lot.item, lot.units)
    d = w.society.deposits.get(owner)
    audience = [lot.agent] if _witness(w, lot, lot.agent) else []
    if owner in w.people:
        audience.append(owner)
    if lot.buyer == town + " market" and m.delegate and _witness(w, lot, m.delegate):
        audience.append(m.delegate)
    text = (
        f"{lot.units} {lot.item} left at {site} in {town} for {d.owner}."
        if d
        else f"{owner} received {lot.units} {lot.item}."
    )
    w.emit(
        lot.agent,
        "delivery",
        text,
        town=town,
        site=site,
        audience=audience,
        causes=[lot.source],
        changes={lot.item: lot.units},
    )
    _notify(w, lot, owner)


def _notify(w: World, lot: Cargo, owner: str = "") -> None:
    event = w.events[-1]
    d = w.society.deposits.get(owner)
    report = (
        Pickup(deposit=d.model_copy(), item=lot.item, amount=lot.units, evidence=event.number)
        if d
        else None
    )
    claimant = custody.claimant(w, d) if d else ""
    for viewer in event.audience:
        w.people[viewer].expecting.pop(lot.source, None)
        if viewer == claimant and report:
            w.people[viewer].pickups[lot.source] = report
    for viewer in dict.fromkeys((lot.agent, lot.buyer, lot.sender, claimant)):
        if viewer not in w.people or viewer in event.audience:
            continue
        if viewer != claimant and lot.source not in w.people[viewer].expecting:
            continue
        w.society.notices.append(
            Notice(
                town=lot.destination,
                posted=w.at,
                recipient=viewer,
                subject=viewer,
                source=event.number,
                shipment=lot.source,
                kind="consignment",
                text=event.text,
                due=w.at + DAY,
                pickup=report if viewer == claimant else None,
            )
        )


def receive(w: World) -> None:
    pending = []
    for lot in w.economy.freight:
        if lot.due > w.at:
            pending.append(lot)
            continue
        if lot.item in {"food", "fish"} and w.at - lot.sent > 4 * DAY:
            increase(w.economy.spoiled, lot.item, lot.units)
            w.emit(
                lot.agent,
                "cargo spoiled",
                f"The {lot.item} consignment for {lot.buyer} spoiled en route.",
                audience=[lot.agent] if _witness(w, lot, lot.agent) else [],
                town=lot.destination,
                site=lot.site,
                causes=[lot.source],
                changes={lot.item: -lot.units},
            )
            _notify(w, lot)
        elif closed(w, lot.route, lot.item):
            pending.append(lot)
            if not lot.held:
                lot.held = True
                w.emit(
                    lot.agent,
                    "cargo held",
                    f"The {lot.item} shipment cannot pass.",
                    audience=[lot.agent] if _witness(w, lot, lot.agent) else [],
                    town=lot.destination,
                    site=lot.site,
                    causes=[lot.source],
                )
        else:
            _receipt(w, lot)
    w.economy.freight = pending
