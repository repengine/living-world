"""One transfer boundary for purses, stores, treasuries, imports and written-off stock."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator
from typing import TYPE_CHECKING

from ..domain import Invalid
from . import lots
from .calendar import H
from .lots import inventory as inventory
from .resources import JAR, PACK, PANTRY, ProductionEntry

if TYPE_CHECKING:
    from .state import Task, World


def unclaimed(w: World, town: str, resource: str) -> int:
    """Additional units a visitor can actually take at a particular source."""
    if resource == "water":
        # Drink and cooking claims can use the cistern or well. They only
        # restrict access to the spring once that alternative runs out.
        return min(spring_water(w, town), free_water(w, town))
    return _after_work(w, town, resource)


def _after_work(w: World, town: str, resource: str) -> int:
    """Net of work orders only. A pooled balance still requires its stores."""
    resource_pool = w.economy.land[town].resources[resource]
    return resource_pool.stock - sum(
        t.batch.raw.get(resource, 0) - (t.batch.carried_water if resource == "water" else 0)
        for t in w.tasks.values()
        if t.town == town and t.batch
    )


def spring_water(w: World, town: str) -> int:
    """Field and pasture work require spring water. Kitchens and drinkers can use stores."""
    spring = w.economy.land[town].resources["water"].stock
    return spring - sum(
        t.batch.raw.get("water", 0) - t.batch.carried_water
        for t in w.tasks.values()
        if t.town == town and t.batch and t.batch.skill not in {"bake", "hearth"}
    )


def free_water(w: World, town: str) -> int:
    e = w.economy
    total = _after_work(w, town, "water")
    if e.projects:
        for kind in ("well", "cistern"):
            works = e.projects.get(town + " " + kind)
            if works:
                total += works.stored
    claimed = sum(t.water.draw for t in w.tasks.values() if t.water and t.town == town)
    return total - claimed


def free_jar(w: World, n: str) -> int:
    # The donor cannot consume the same water while a handoff is pending.
    trip = w.tasks.get(n)
    if (crossing := w.travel.get(n)) and crossing.stopover and crossing.stopover.due > w.at:
        trip = crossing.stopover
    pending = trip.water.shared if trip and trip.water else 0
    if trip and trip.batch:
        pending += trip.batch.carried_water
    if trip and trip.verb == "drink" and trip.proof == n:
        pending += 1
    return w.economy.jar.get(n, 0) - pending


def free_cistern(w: World, home: str) -> int:
    stored = w.economy.cisterns.get(home, 0)
    if not stored:
        return 0
    return stored - sum(t.verb == "drink" and t.proof == home for t in w.tasks.values())


def room(w: World, name: str, household: bool = False) -> int:
    container = w.economy.cisterns if household else w.economy.jar
    incoming = sum(
        t.water.draw + t.water.shared
        for t in w.tasks.values()
        if t.water and t.water.recipient == name and t.water.household == household
    )
    return (PANTRY if household else JAR) - container.get(name, 0) - incoming


def open_store(w: World, name: str, *, monetary: bool = False) -> None:
    """Establish an empty temporary account without inventing goods or money."""
    e = w.economy
    if not name or name in e.stock or name in e.cash or name in w.people:
        raise Invalid("A new store needs a distinct name.")
    e.stock[name] = {}
    if monetary:
        e.cash[name] = 0


def close_store(w: World, name: str) -> None:
    """Only a fully settled temporary account may disappear."""
    e = w.economy
    if (
        name not in e.stock
        or possessed(w, name)
        or e.cash.get(name)
        or any(name in claims(t) for t in w.tasks.values())
        or any(piece.holder == name for piece in w.workshop.pieces.values())
    ):
        raise Invalid("The store has unsettled claims.")
    e.cash.pop(name, None)
    del e.stock[name]


def cash(w: World, owner: str) -> int:
    if owner in w.people:
        return w.people[owner].coins
    if owner in w.treasury:
        return w.treasury[owner]
    if owner in w.economy.cash:
        return w.economy.cash[owner]
    raise Invalid(f"No purse for {owner}")


def _change(w: World, owner: str, delta: int) -> None:
    if owner in w.people:
        w.people[owner].coins += delta
    elif owner in w.treasury:
        w.treasury[owner] += delta
    else:
        w.economy.cash[owner] += delta


def owned_coins(w: World, owner: str) -> int:
    """A hold blocks a second use without changing title to the money."""
    return cash(w, owner) + sum(claims(task).get(owner, {}).get("coins", 0) for task in reservations(w))


def _spend(w: World, owner: str, amount: int) -> None:
    _change(w, owner, -amount)
    if owner in w.people and (reserve := w.people[owner].development.aims.get("savings")):
        # Spending can deplete the reserve. Releasing a hold cannot.
        reserve.kept = min(reserve.kept, owned_coins(w, owner))


def available(w: World, owner: str, item: str) -> int:
    return cash(w, owner) if item == "coins" else inventory(w, owner).get(item, 0)


def increase(table: dict[str, int], item: str, delta: int) -> None:
    table[item] = table.get(item, 0) + delta


def selected(task: Task, owner: str, item: str) -> int:
    return task.collected if task.actor == owner and item == task.item else 0


def reservable(w: World, task: Task, owner: str, item: str) -> int:
    """An errand can promise a particular batch even while older ingredients remain."""
    receipt = selected(task, owner, item)
    if receipt and lots.marked(w, item):
        return sum(lots.quantities(lots.identified(w, owner, item, receipt)).values())
    return available(w, owner, item)


def set_aside(w: World, task: Task, owner: str, item: str, units: int) -> None:
    """Holds take specific goods. Release restores the original dates."""
    if units > available(w, owner, item):
        raise Invalid(f"Insufficient {item}")
    if item == "coins":
        _change(w, owner, -units)
    elif units > 0:
        if dates := lots.take(w, owner, item, units, receipt=selected(task, owner, item)):
            task.reserved_dates.setdefault(owner, {})[item] = dates
    else:
        lots.put(w, owner, item, -units, task.reserved_dates.get(owner, {}).get(item, {}))


def record_output(
    w: World, town: str, before: dict[str, int], event: int, *, returned: dict[str, int] | None = None
) -> None:
    """Book only the net goods the market has received from this performance."""
    market = w.economy.markets[town]
    store = w.economy.stock[town + " market"]
    restored = returned or {}
    received = {
        k: added
        for k, qty in store.items()
        if (added := qty - before.get(k, 0) - restored.get(k, 0)) > 0
    }
    if received:
        market.production.append(ProductionEntry(event=event, at=w.at, received=received))
        for item, qty in received.items():
            increase(market.output, item, qty)


def record_issue(w: World, owner: str, item: str, units: int) -> None:
    """Record a local withdrawal only when the goods leave market ownership for local use."""
    if item != "coins" and owner.endswith(" market"):
        town = owner.removesuffix(" market")
        if market := w.economy.markets.get(town):
            increase(market.issues.setdefault(w.day, {}), item, units)


def transfer(
    w: World, source: str, destination: str, item: str, units: int, *, receipt: int = 0
) -> lots.Flow | None:
    """Both account lookups and the balance check precede any mutation."""
    if type(units) is not int or units <= 0 or source == destination or not item:
        raise Invalid("A transfer needs distinct accounts and a positive quantity")
    received = None
    if item == "coins":
        if cash(w, source) < units or cash(w, destination) < 0:
            raise Invalid("Insufficient funds")
        _spend(w, source, units)
        _change(w, destination, units)
    else:
        inventory(w, destination)
        dates = lots.take(w, source, item, units, receipt=receipt)
        received = lots.put(w, destination, item, units, dates)
        if destination in w.people:
            record_issue(w, source, item, units)
    increase(w.economy.flows, item, units)
    return received


def endow(w: World, n: str, coins: int, goods: dict[str, int]) -> None:
    """An explicit external addition. Never use for ordinary wages, freight or sales."""
    amounts = goods | {"coins": coins}
    if "coins" in goods or any(not k or type(v) is not int or v < 0 for k, v in amounts.items()):
        raise Invalid("Invalid endowment")
    cash(w, n)
    if goods:
        inventory(w, n)
    for item, qty in amounts.items():
        if not qty:
            continue
        if item == "coins":
            _change(w, n, qty)
        else:
            lots.put(w, n, item, qty)
        increase(w.economy.endowed, item, qty)


def consume(w: World, n: str, item: str, units: int) -> lots.Flow | None:
    if units <= 0 or available(w, n, item) < units:
        raise Invalid("Invalid consumption")
    issued = None
    if item == "coins":
        _spend(w, n, units)
    else:
        if dates := lots.take(w, n, item, units):
            lots.retire(w, item, dates)
            issued = lots.Flow("", item, dates)
        record_issue(w, n, item, units)
    increase(w.economy.consumed, item, units)
    return issued


def make(w: World, n: str, item: str, units: int) -> lots.Flow | None:
    if item == "coins" or units <= 0:
        raise Invalid("Invalid output")
    received = lots.put(w, n, item, units)
    increase(w.economy.produced, item, units)
    return received


def claims(t: Task) -> dict[str, dict[str, int]]:
    goods = {n: row.copy() for n, row in t.holds.items()}
    if t.batch:
        for owner, row in t.batch.supplies().items():
            for item, amount in row.items():
                increase(goods.setdefault(owner, {}), item, amount)
    return goods


def reservations(w: World) -> Iterator[Task]:
    yield from w.tasks.values()
    for trip in w.travel.values():
        if trip.stopover:
            yield trip.stopover


def possessed(w: World, owner: str) -> dict[str, int]:
    """Goods still belonging to this store, including inputs pledged to pending operations."""
    goods = inventory(w, owner).copy()
    for t in reservations(w):
        for item, qty in claims(t).get(owner, {}).items():
            if item != "coins":
                increase(goods, item, qty)
    return {k: v for k, v in goods.items() if v}


def totals(w: World) -> dict[str, int]:
    stock: Counter[str] = Counter()
    for p in w.people.values():
        stock.update(p.inventory)
    reserved = 0
    for t in reservations(w):
        for goods in claims(t).values():
            for item, amount in goods.items():
                if item == "coins":
                    reserved += amount
                else:
                    stock[item] += amount
    for store in w.economy.stock.values():
        stock.update(store)
    for lot in w.economy.freight:
        stock[lot.item] += lot.units
    if w.workshop.pieces:
        stock["handmade objects"] += len(w.workshop.pieces)
    if "coins" in stock:
        raise Invalid("Coin belongs in a purse")
    stock["coins"] = (
        reserved
        + sum(w.treasury.values())
        + sum(w.economy.cash.values())
        + sum(p.coins for p in w.people.values())
    )
    return dict(stock)


def matching_collection(w: World, task: Task) -> bool:
    key = task.proof
    depot = w.society.deposits.get(key)
    if not depot or task.agreement != depot.source or depot.town != task.town:
        return False
    capacity = PACK
    load = w.economy.loads.get(task.actor)
    if task.cart:
        if (
            depot.owner != depot.town
            or not load
            or load.order
            or load.outbound
            or load.manifest
            or task.cart != load.cart
            or load.authority != depot.source
            or load.town != depot.town
            or w.economy.markets[load.town].carts.get(task.cart) != load.capacity
        ):
            return False
        capacity = load.capacity
    elif depot.owner == depot.town and load:
        return False
    size = sum(q for k, q in task.holds.get(key, {}).items() if k != "coins")
    return bool(
        task.locks == [key]
        and task.holds.keys() <= {key}
        and (task.holds or task.pieces or task.equipment)
        and size + len(task.pieces) + len(task.equipment) <= capacity
        and len(set(task.pieces)) == len(task.pieces)
        and len(set(task.equipment)) == len(task.equipment)
        and all(k in w.workshop.pieces and w.workshop.pieces[k].holder == key for k in task.pieces)
        and all(k in w.economy.assets and w.economy.assets[k].depot == key for k in task.equipment)
    )


def verify(w: World) -> None:
    e = w.economy
    if any(
        payer not in w.treasury
        and payer not in e.cash
        or h.author not in w.people
        or not 0 <= h.signed <= w.serial
        or not 0 <= h.committed <= h.limit
        for payer, h in e.hiring.items()
    ):
        raise Invalid("Invalid payroll authorization")
    for town, fund in e.relief_authority.items():
        if (
            town not in w.towns
            or fund.author not in w.people
            or fund.agent not in w.people
            or not 0 < fund.signed <= w.serial
            or not 0 <= fund.committed <= fund.limit
            or fund.limit <= 0
        ):
            raise Invalid("Invalid authority to release public meals.")
    for label, h in e.homes.items():
        if not h.tenant:
            if h.rent_fund or h.next_rent:
                raise Invalid("Missing tenant.")
            continue
        if (
            h.tenant not in w.people
            or not h.rent
            or not h.next_rent
            or h.rent_fund not in e.cash
            or h.rent_fund not in {label + " pantry", label + " rent"}
            or h.owner not in w.people
            and h.owner not in w.towns
        ):
            raise Invalid("Invalid rental agreement.")
    occupied: dict[str, str] = {}
    for n, task in w.tasks.items():
        if task.verb == "confrontation":
            a = w.civic.army
            if (
                not a
                or a.due != task.due
                or n not in a.party + a.defenders
                or n in a.withdrawn
                or task.agreement != a.origin
            ):
                raise Invalid("Unmatched conflict attendance")
        if task.verb == "attend":
            lead = w.tasks.get(task.target)
            if (
                not lead
                or n not in lead.participants
                or lead.due != task.due
                or lead.started != task.started
                or task.attending != lead.verb
                or task.cause != lead.cause
                or task.elapsed + lead.roles[n].after != lead.elapsed
                or task.effort != lead.share(n)
            ):
                raise Invalid("Unmatched participant.")
        if (
            n in task.roles
            or any(
                k not in w.people
                or not r.valid_basis()
                or r.state == "missed"
                and not r.optional
                or r.role != "recipient"
                and (r.after or r.state != "present" or r.optional)
                or r.role == "recipient"
                and (
                    not task.handoff or r.after + task.handoff != task.due - task.started + task.elapsed
                )
                or r.state == "expected"
                and task.started + r.after - task.elapsed <= w.at
                or r.state == "present"
                and task.elapsed < r.after
                for k, r in task.roles.items()
            )
            or any(
                k not in w.tasks or w.tasks[k].target != n or w.tasks[k].verb != "attend"
                for k in task.participants
            )
        ):
            raise Invalid("Missing participant.")
        if task.verb == "collect" and not matching_collection(w, task):
            raise Invalid("Unmatched collection.")
        for owner, goods in task.holds.items():
            for item, qty in goods.items():
                if qty < 1 or available(w, owner, item) < 0:
                    raise Invalid("Invalid material hold.")
        for key in task.locks:
            if key in occupied:
                raise Invalid("Conflicting reservations.")
            occupied[key] = n
        if task.verb == "fetch" and (
            not 1 <= len(task.clients) <= 3
            or not task.clients.keys() <= w.people.keys()
            or min(task.clients.values()) < 0
        ):
            raise Invalid("Invalid water collection")
        if not (order := task.batch):
            continue
        if (
            order.worker != n
            or order.account not in w.people
            and order.account not in e.stock
            or order.town != task.town
            or order.hours < 1
            or task.due - task.started + task.elapsed != order.hours * H
            or not 0 <= task.charged <= task.elapsed // H
            or order.carried_water not in (0, order.raw.get("water", 0))
            or free_jar(w, n) < 0
            or order.container
            and (n not in e.loads or e.loads[n].account != order.container or e.loads[n].performance)
            or order.wage < 0
            or not order.providers.keys() <= order.inputs.keys()
            or any(k not in w.people and k not in e.stock for k in order.providers.values())
            or bool(order.payer) != bool(order.wage)
            or task.charged > order.hours
            or any(amount <= 0 for receipt in order.supplies().values() for amount in receipt.values())
        ):
            raise Invalid("Invalid work order")
        if any(
            qty < 1
            or item not in e.land[order.town].resources
            or (
                spring_water(w, order.town) < 0
                if item == "water"
                else unclaimed(w, order.town, item) < 0
            )
            for item, qty in order.raw.items()
        ):
            raise Invalid("Work claims exceed the available natural reserve.")
        for site in order.places():
            if site in occupied:
                raise Invalid("Workspace already in use")
            occupied[site] = n
    if occupied != e.occupied:
        raise Invalid("Unaccounted workspace")
    if w.people.keys() & (e.stock.keys() | e.cash.keys() | w.treasury.keys()):
        raise Invalid("A private purse cannot also be an institutional account")
    if any(x < 0 for x in (*e.cash.values(), *w.treasury.values())) or any(
        p.coins < 0 for p in w.people.values()
    ):
        raise Invalid("Negative coin balance")
    for store in (*e.stock.values(), *(p.inventory for p in w.people.values())):
        if any(x < 0 for x in store.values()):
            raise Invalid("Negative stores")
    if any(
        x.units <= 0
        or x.paid < 0
        or x.due <= x.sent
        or not x.source
        or x.site not in w.ways.get(x.destination, {})
        for x in e.freight
    ):
        raise Invalid("Invalid freight")
    expected = Counter(e.opening)
    expected.update(e.endowed)
    expected.update(e.produced)
    expected.subtract(e.consumed)
    expected.subtract(e.spoiled)
    if expected != Counter(totals(w)):
        raise Invalid("Unbalanced coin or goods")
    for m in e.markets.values():
        prior = 0
        for entry in m.production:
            if not prior < entry.event <= w.serial or entry.at > w.at or not entry.received:
                raise Invalid("Invalid production entry.")
            prior = entry.event
    lots.verify(w, ((claims(t), t.reserved_dates) for t in reservations(w)))
    seen: set[int] = set()
    totals_due: Counter[str] = Counter()
    for payer, creditors in e.payables.items():
        cash(w, payer)
        for person, debts in creditors.items():
            if person not in w.people or person == payer or not debts:
                raise Invalid("Unknown payroll creditor")
            for source, balance in debts.items():
                if (
                    not 0 < source <= w.serial
                    or source in seen
                    or balance.amount <= 0
                    or (balance.worker and balance.worker not in w.people)
                ):
                    raise Invalid("Invalid or duplicate unpaid performance")
                seen.add(source)
                totals_due[person] += balance.amount
    for n, p in w.people.items():
        if p.arrears != totals_due[n]:
            raise Invalid("Unbalanced outstanding wages")
