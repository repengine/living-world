"""Delivery to a particular place and communication to the interested people."""

from ..domain import lots
from ..domain.accounts import increase
from ..domain.presence import witness
from ..domain.resources import Cargo
from ..domain.shipments import FreightReport
from ..domain.state import DAY, World
from ..domain.ties import Notice, Pickup
from . import custody
from .freight import closed, report_loss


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
    goods = lots.put(w, owner, lot.item, lot.units, lot.dates)
    increase(w.economy.shipments.between(lot.sender, lot.buyer).received, lot.item, lot.units)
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
        stock=(goods,),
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
    town = lot.destination
    market = w.economy.markets[town]
    claimant = custody.claimant(w, d) if d else ""
    loss = None
    if lot.buyer == town + " market" and not d:
        result = FreightReport(
            buyer=lot.buyer,
            item=lot.item,
            units=lot.units or -event.changes[lot.item],
            route=lot.route,
            observed=w.at,
            evidence=event.number,
            status="received" if owner else "lost",
        )
        if owner:
            market.inbound[lot.source] = result
        else:
            loss = result
            claimant = market.delegate
    for viewer in event.audience:
        w.people[viewer].freight_reports.pop(lot.source, None)
        if viewer == claimant and loss:
            report_loss(w, viewer, lot.source, loss)
        if viewer == claimant and report:
            w.people[viewer].pickups[lot.source] = report
    for viewer, person in w.people.items():
        if viewer in event.audience or viewer != claimant and lot.source not in person.freight_reports:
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
                loss=loss if viewer == claimant else None,
            )
        )


def receive(w: World) -> None:
    pending = []
    for lot in w.economy.freight:
        if lot.due > w.at:
            pending.append(lot)
            continue
        if lost := lots.expired(lot.dates, w.day):
            increase(w.economy.spoiled, lot.item, lost)
            increase(w.economy.shipments.between(lot.sender, lot.buyer).spoiled, lot.item, lost)
            expired = {due: lot.dates.pop(due) for due in list(lot.dates) if due <= w.day}
            lots.retire(w, lot.item, expired)
            lot.units -= lost
            w.emit(
                lot.agent,
                "cargo spoiled",
                f"{lost} {lot.item} for {lot.buyer} spoiled en route.",
                audience=[lot.agent] if _witness(w, lot, lot.agent) else [],
                town=lot.destination,
                site=lot.site,
                causes=[lot.source],
                changes={lot.item: -lost},
                stock=(lots.Flow("", lot.item, expired),),
            )
            if not lot.units:
                _notify(w, lot)
                continue
        if closed(w, lot.route, lot.item):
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
