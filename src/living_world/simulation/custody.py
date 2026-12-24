"""Title, delivery to someone present and physically taking charge of a held load."""

from __future__ import annotations

from ..domain.accounts import available, close_store, open_store, transfer
from ..domain.presence import at_service, present
from ..domain.resources import PACK, Load
from ..domain.state import Invalid, Task, World
from ..domain.ties import Deposit


def deposit(w: World, town: str, owner: str, source: int, site: str, *, held: bool = False) -> str:
    """An attended handoff is part of delivery. Otherwise custody stays at the delivery site."""
    k = owner
    while k in w.people and not w.people[k].alive:
        k = w.society.estates.get(k, "")
    if not k:
        return town + " market"
    if not site or site not in w.ways[town]:
        raise Invalid("Identify a place to leave the goods.")
    if not held and present(w, k, town, site) and k not in w.civic.imprisoned:
        return k
    account = f"deposit {source} for {k} in {town} at {site}"
    if account not in w.society.deposits:
        open_store(w, account, monetary=True)
        w.society.deposits[account] = Deposit(town=town, site=site, owner=k, source=source)
    return account


def rent_account(w: World, town: str, actor: str, owner: str, *, premises: str = "") -> str:
    """At harvest the owner can be there. A standing charge stays at the premises."""
    site = premises or w.people[actor].site
    if not premises and owner not in w.civic.imprisoned and present(w, owner, town, site):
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


def accessible(w: World, n: str, d: Deposit) -> bool:
    return (
        n not in w.civic.imprisoned
        and present(w, n, d.town, d.site)
        and (d.owner == n or d.owner == d.town and w.economy.markets[d.town].delegate == n)
    )


def ready(w: World, n: str) -> str:
    return next(
        (
            k
            for k, d in w.society.deposits.items()
            if accessible(w, n, d) and k not in w.economy.occupied
        ),
        "",
    )


def bind(w: World, t: Task) -> None:

    key = ready(w, t.actor)
    if not key or t.item or t.units != 1 or t.target:
        raise Invalid("Use ‘collect’ where property is being held for you.")
    d = w.society.deposits[key]
    if d.owner == d.town and t.actor in w.economy.loads:
        raise Invalid("Return the earlier load first.")
    t.proof = key
    t.locks = [key]
    t.agreement = d.source
    left = PACK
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
        or d.source != t.agreement
        or not accessible(w, t.actor, d)
        or d.owner == d.town
        and t.actor in w.economy.loads
        or t.locks != [key]
        or len(t.equipment) != len(set(t.equipment))
        or any(
            name not in w.economy.assets or w.economy.assets[name].depot != key for name in t.equipment
        )
        or any(k not in w.workshop.pieces or w.workshop.pieces[k].holder != key for k in t.pieces)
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
        recover(w, t.actor, t.cause, key, items)
    for item, count in goods.items():
        if item == "coins" or not offsite:
            transfer(w, key, d.owner if item == "coins" else receiver, item, count)
    for k in t.pieces:
        w.workshop.pieces[k].holder = receiver
    for name in t.equipment:
        part = w.economy.assets[name]
        part.depot = ""
        if d.owner in w.people:
            w.economy.tools.setdefault(d.owner, name)
        else:
            part.site = d.site
    if (
        not any(w.economy.stock[key].values())
        and not any(a.depot == key for a in w.economy.assets.values())
        and not w.economy.cash[key]
        and not any(p.holder == key for p in w.workshop.pieces.values())
    ):
        close_store(w, key)
        del w.society.deposits[key]
    receipt = w.emit(
        t.actor,
        "estate collection",
        f"{t.actor} collected property held at {d.site} in {d.town} for {d.owner}.",
        changes=goods
        | ({"objects": len(t.pieces)} if t.pieces else {})
        | ({"equipment": len(t.equipment)} if t.equipment else {}),
        beneficiary=d.owner,
        causes=[d.source],
    )
    for k in t.pieces:
        w.workshop.pieces[k].source = receipt
    for name in t.equipment:
        w.economy.assets[name].source = receipt


def recover(w: World, n: str, source: int, storage: str, goods: dict[str, int]) -> None:

    town = w.people[n].town
    load = Load(
        town=town, source=source, author=n, authority=source, manifest=goods.copy(), capacity=PACK
    )
    w.economy.loads[n] = load
    open_store(w, load.account)
    for item, qty in goods.items():
        transfer(w, storage, load.account, item, qty)
