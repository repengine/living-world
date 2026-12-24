"""Title, delivery to someone present and physically taking charge of a held load."""

from __future__ import annotations

from ..domain import agreements
from ..domain.accounts import (
    available,
    close_store,
    matching_collection,
    open_store,
    possessed,
    transfer,
)
from ..domain.presence import at_service, witness
from ..domain.state import Invalid, Task, World
from ..domain.ties import Deposit, Pickup
from . import transport


def deposit(w: World, town: str, owner: str, source: int, site: str, *, held: bool = False) -> str:
    """An attended handoff is part of delivery. Otherwise custody stays at the delivery site."""
    k = owner
    while k in w.people and not w.people[k].alive:
        k = w.society.estates.get(k, "")
    if not k:
        return town + " market"
    if not site or site not in w.ways[town]:
        raise Invalid("Identify a place to leave the goods.")
    if not held and witness(w, k, town, site) and k not in w.civic.imprisoned:
        return k
    account = f"deposit {source} for {k} in {town} at {site}"
    if account not in w.society.deposits:
        open_store(w, account, monetary=True)
        w.society.deposits[account] = Deposit(town=town, site=site, owner=k, source=source)
    return account


def rent_account(w: World, town: str, actor: str, owner: str, *, premises: str = "") -> str:
    """At harvest the owner can be there. A standing charge stays at the premises."""
    site = premises or w.people[actor].site
    if not premises and owner not in w.civic.imprisoned and witness(w, owner, town, site):
        return owner
    for name, store in w.society.deposits.items():
        if store.owner == owner and store.town == town and store.site == site:
            return name
    event = w.emit(
        actor if not premises else "",
        "rent held",
        f"The rent due to {owner} awaits collection in {town}.",
        town=town,
        site=site,
        audience=[actor] if not premises else [],
    )
    return deposit(w, town, owner, event, site, held=True)


def bequeath(w: World, n: str, heir: str, destination: str, site: str, source: int) -> None:
    """Transfer title without moving equipment from another place or depot."""
    e = w.economy
    e.tools.pop(n, None)
    for name, asset in e.assets.items():
        if asset.owner != n:
            continue
        asset.owner = heir or asset.town
        if asset.tool == "roof":
            continue
        asset.source = source
        if asset.carried:
            if destination in w.society.deposits:
                asset.depot = destination
            elif not heir:
                asset.site = site
            else:
                e.tools.setdefault(heir, name)


def claimant(w: World, d: Deposit) -> str:
    return d.owner if d.owner in w.people else w.economy.markets[d.town].delegate


def awaiting(w: World, town: str, item: str) -> int:
    """Count held property once when ordering. It cannot yet supply anyone at the shop."""
    stores = sum(
        possessed(w, key).get(item, 0)
        for key, d in w.society.deposits.items()
        if d.owner == town and d.town == town
    )
    return stores + sum(
        load.manifest.get(item, 0)
        for load in w.economy.loads.values()
        if load.town == town and not load.order and not load.outbound
    )


def accessible(w: World, n: str, d: Deposit) -> bool:
    return n not in w.civic.imprisoned and witness(w, n, d.town, d.site) and claimant(w, d) == n


def ready(w: World, n: str, source: int = 0) -> str:
    return next(
        (
            k
            for k, d in w.society.deposits.items()
            if (not source or source == d.source)
            and accessible(w, n, d)
            and k not in w.economy.occupied
        ),
        "",
    )


def look(w: World, n: str) -> None:
    """On arrival or waking the holder can recognize a deposit here."""
    for key, d in w.society.deposits.items():
        if claimant(w, d) == n:
            observe(w, key)


def observe(w: World, key: str) -> None:
    """Only an entitled person here can discover property without a letter."""
    d = w.society.deposits[key]
    n = claimant(w, d)
    if not n or not accessible(w, n, d) or n in w.tasks or key in w.economy.occupied:
        return
    p = w.people[n]
    if d.source in p.pickups:
        return
    goods = {k: v for k, v in w.economy.stock[key].items() if v}
    item = next(iter(goods)) if len(goods) == 1 else "property"
    size = max(1, sum(goods.values()))
    seen = w.emit(
        n,
        "property located",
        f"{n} found property awaiting collection at {d.site}.",
        audience=[n],
        causes=[d.source],
    )
    agreements.update(w, d.source, seen)
    p.freight_reports.pop(d.source, None)
    p.pickups[d.source] = Pickup(deposit=d.model_copy(), item=item, amount=size, evidence=seen)


def bind(w: World, t: Task) -> None:

    attached = w.economy.loads.get(t.actor)
    agreement = t.agreement
    if attached and not attached.order and attached.cart and not attached.manifest:
        agreement = agreement or attached.authority
    key = ready(w, t.actor, agreement)
    if not key or t.item or t.units != 1 or t.target:
        raise Invalid("Use ‘collect’ where property is being held for you.")
    d = w.society.deposits[key]
    t.proof = key
    t.locks = [key]
    t.agreement = d.source
    if d.owner == d.town and attached:
        if not attached.cart or attached.manifest or attached.order or attached.authority != d.source:
            raise Invalid("Return the earlier load first.")
        t.cart = attached.cart
    left = transport.capacity(w, t)
    load: dict[str, int] = {}
    if coins := w.economy.cash[key]:
        load["coins"] = coins
    for item, units in sorted(w.economy.stock[key].items()):
        if left and units:
            load[item] = min(units, left)
            left -= load[item]
    t.pieces = [k for k, piece in w.workshop.pieces.items() if piece.holder == key][:left]
    left -= len(t.pieces)
    t.equipment = [name for name, a in w.economy.assets.items() if a.depot == key][:left]
    if load:
        t.holds = {key: load}
    if not load and not t.pieces and not t.equipment:
        raise Invalid("There is nothing left to take.")


def check(w: World, t: Task) -> None:
    key = t.proof
    d = w.society.deposits.get(key)
    if (
        not d
        or not accessible(w, t.actor, d)
        or not matching_collection(w, t)
        or any(available(w, key, item) < units for item, units in t.holds.get(key, {}).items())
    ):
        raise Invalid("The property is no longer held here for you.")


def deliver(w: World, t: Task) -> None:
    key = t.proof
    d = w.society.deposits[key]
    receiver = d.owner if d.owner in w.people else d.town + " market"
    goods = t.holds.get(key, {})
    offsite = d.owner == d.town and not at_service(w, t.actor, "market")
    if offsite and (items := {k: q for k, q in goods.items() if k != "coins"}):
        if t.cart:
            transport.pack(w, w.economy.loads[t.actor], {key: items})
        else:
            transport.entrust(w, t, {key: items}, t.cause, author=t.actor, authority=d.source)
    received = []
    for item, count in goods.items():
        if item == "coins" or not offsite:
            received.append(transfer(w, key, d.owner if item == "coins" else receiver, item, count))
    for k in t.pieces:
        w.workshop.pieces[k].holder = receiver
    for name in t.equipment:
        part = w.economy.assets[name]
        part.depot = ""
        if d.owner in w.people:
            w.economy.tools.setdefault(d.owner, name)
        else:
            part.site = d.site
    clear_empty(w, key)
    receipt = w.emit(
        t.actor,
        "property collection" if d.owner == d.town else "estate collection",
        f"{t.actor} collected property held at {d.site} in {d.town} for {d.owner}.",
        stock=received,
        changes=goods
        | ({"objects": len(t.pieces)} if t.pieces else {})
        | ({"equipment": len(t.equipment)} if t.equipment else {}),
        beneficiary=d.owner,
        causes=[d.source],
    )
    agreements.update(w, d.source, receipt)
    w.people[t.actor].freight_reports.pop(d.source, None)
    if report := w.people[t.actor].pickups.get(d.source):
        if outstanding := w.economy.stock.get(key, {}).get(report.item, 0):
            report.amount, report.evidence = outstanding, receipt
        else:
            del w.people[t.actor].pickups[d.source]
    for m in w.society.notices:
        if m.recipient == t.actor and m.shipment == d.source and m.pickup:
            # The letter still arrives. A first-hand collection supersedes its invitation.
            if outstanding := w.economy.stock.get(key, {}).get(m.pickup.item, 0):
                m.pickup.amount = outstanding
            else:
                m.pickup = None
    for k in t.pieces:
        w.workshop.pieces[k].source = receipt
    for name in t.equipment:
        w.economy.assets[name].source = receipt


def clear_empty(w: World, key: str) -> None:
    if (
        not any(w.economy.stock[key].values())
        and not any(a.depot == key for a in w.economy.assets.values())
        and not w.economy.cash[key]
        and not any(p.holder == key for p in w.workshop.pieces.values())
    ):
        close_store(w, key)
        del w.society.deposits[key]
