"""Committed paid lots travel on the same routes as shortages, storms and tolls."""

from __future__ import annotations

from dataclasses import dataclass

from ..domain.accounts import cash
from ..domain.presence import at_service, capable_adult
from ..domain.resources import TradeReview
from ..domain.shipments import FreightReport
from ..domain.state import DAY, H, Invalid, Task, World, timestamp
from . import custody
from .proposals import Submit

BASE = {
    "food": 1,
    "grain": 1,
    "flour": 2,
    "fish": 2,
    "fuel": 1,
    "wood": 1,
    "ore": 2,
    "parts": 3,
    "scrap": 1,
    "boards": 3,
    "cloth": 4,
    "wool": 2,
}
STAPLES = {"flour": 150, "parts": 14, "fuel": 36, "grain": 360}
BIDS = {"grain": 1, "fish": 2, "wool": 2, "boards": 3, "cloth": 4, "parts": 3}


TRADE_PERIOD = 4


def customary(w: World) -> dict[str, int]:
    return BASE | {item: spec.price for item, spec in w.economy.implements.items()}


def replacement_days(w: World, town: str) -> int:
    """The next regular order still needs a crossing after the books reopen."""
    return TRADE_PERIOD + w.economy.land[town].travel_days


def post(w: World, town: str, population: int) -> None:
    e = w.economy
    m = e.markets[town]
    # No closing statement can still arrive after the posting and the reply both expire.
    m.inbound = {
        source: entry
        for source, entry in m.inbound.items()
        if entry.status == "sent" or w.at - entry.observed <= 2 * TRADE_PERIOD * DAY
    }
    m.production = [x for x in m.production if x.at // DAY >= w.day - TRADE_PERIOD]
    oldest = w.day - replacement_days(w, town)
    m.issues = {day: goods for day, goods in m.issues.items() if day >= oldest}
    stock = e.stock[town + " market"]
    m.needs = {
        "food": max(6, population * 4),
        "fish": 24,
        "wood": 16,
        "wool": 8,
        "ore": 8,
        "boards": 6,
        "cloth": 6,
        "scrap": 4,
        **STAPLES,
        **{item: max(1, spec.market) for item, spec in e.implements.items()},
    }
    for k, base in customary(w).items():
        reserve = m.needs[k]
        opening = stock.get(k, 0)
        misses = m.unfilled.get(k, 0)
        pressure = int(opening < reserve // 4 or misses > population // 3) + int(
            opening == 0 and misses > population
        )
        glut = int(opening > reserve * 3 and base > 1)
        m.prices[k] = max(1, base + pressure - glut + min(2, w.civic.issued // 600))
        m.bids[k] = max(1, m.prices[k] - 1)
    m.last = m.traded
    m.traded = {}
    m.unmet = m.unfilled
    m.unfilled = {}


def closed(w: World, route: str, item: str = "") -> bool:
    return max(w.blocked.get(item, 0), w.blocked.get(route, 0)) > w.day


ROAD_CAPACITY = 36


def trading_routes(w: World, town: str) -> bool:
    """Published closures and local transport links are known before reading the books."""
    coastal = w.economy.land[town].capacity > 0 and not closed(w, "outside")
    inland = len(w.towns) > 1 and not closed(w, "road")
    return coastal or inland


def load(w: World, route: str, day: int | None = None) -> int:
    """Pending loads claim space on the day the carrier will actually leave."""
    when = w.day if day is None else day
    in_transit = w.economy.route_load.get(route, 0) if when == w.economy.route_day else 0
    return in_transit + sum(
        lot.units
        for task in w.tasks.values()
        if task.due // DAY == when
        for lot in task.loads
        if task.town + " " + lot.route == route
    )


def capacity(w: World, town: str, route: str) -> int:
    """The published limit, before bookings for a particular departure."""
    return w.economy.land[town].capacity if route == "outside" else ROAD_CAPACITY


def space(w: World, town: str, route: str, departure: int) -> int:
    """Unclaimed room on the carrier's books at the landing."""
    return max(0, capacity(w, town, route) - load(w, town + " " + route, departure))


def private_space(w: World, town: str) -> int:
    """One person can load one private consignment in an hour."""
    return min(ROAD_CAPACITY, space(w, town, "outside", (w.at + H) // DAY))


def promised(w: World, buyer: str, item: str) -> int:
    return sum(
        lot.units
        for t in w.tasks.values()
        for lot in t.loads
        if lot.buyer == buyer and lot.item == item
    )


def authorized(w: World, town: str) -> str:
    n = w.economy.markets[town].delegate
    return n if capable_adult(w, town, n) and at_service(w, n, "market") else ""


def grain_target(w: World, town: str) -> int:
    # Four measures of cereal for each portion in the local daily market target.
    return w.economy.markets[town].needs.get("food", 0) * 4


def commission(w: World, n: str, enabled: bool, source: int = 0) -> None:
    p = w.people[n]
    town = p.town
    if (
        w.economy.markets[town].delegate != n
        or not capable_adult(w, town, n)
        or not at_service(w, n, "market")
    ):
        raise Invalid("Only the local merchant can sign a market order. Try ‘petition grain’.")
    key = "grain " + town
    previous = w.civic.service.get(key, 0)
    if bool(previous) == enabled:
        raise Invalid("This order is already in that state.")
    expiry = w.day + 30
    text = (
        "authorizes up to 30 daily grain purchases from the market purse, including travel and one hour at the landing per 36 units"
        if enabled
        else "cancels future grain purchases"
    )
    event = w.emit(
        n,
        "grain order",
        f"{n} {text} in {town}.",
        changes={"signed" if enabled else "cancelled": 1},
        site=w.services[town]["market"],
        public=True,
        causes=[previous, source],
        until=expiry * DAY if enabled else 0,
    )
    if enabled:
        w.economy.markets[town].standing_loads = 0
        w.civic.service[key] = event
        w.civic.service["expiry " + key] = expiry
        w.signatures[key] = n
    else:
        _clear(w, key)


def _clear(w: World, key: str) -> None:
    del w.civic.service[key], w.civic.service["expiry " + key], w.signatures[key]


def standing(w: World, town: str) -> int:
    """Close lapsed authority even if its signatory is nowhere near the shop."""
    key = "grain " + town
    source = w.civic.service.get(key)
    if not source:
        return 0
    n = w.signatures[key]
    e = w.economy
    p = w.people[n]
    if (
        w.day > w.civic.service["expiry " + key]
        or e.markets[town].standing_loads >= 30
        or not p.alive
        or p.town != town
        or p.away
        or e.markets[town].delegate != n
    ):
        w.emit(
            n,
            "grain order",
            f"The grain order in {town} has lapsed.",
            changes={"lapsed": 1},
            site=w.services[town]["market"],
            public=True,
            audience=[],
            town=town,
            causes=[source],
        )
        _clear(w, key)
        return 0
    return source


def draw_grain(w: World, town: str, *, submit: Submit) -> None:
    """A signed instruction buys only the shortfall. Existing lots stay in transit."""
    source = standing(w, town)
    if not source:
        return
    n = w.signatures["grain " + town]
    e = w.economy
    if not capable_adult(w, town, n):
        w.emit(
            n,
            "unfilled order",
            "The signatory is unavailable.",
            town=town,
            site=w.services[town]["market"],
            public=True,
            causes=[source],
        )
        return
    buyer = town + " market"
    if e.markets[town].last_loading == w.day:
        return
    if at_service(w, n, "market") and grain_target(w, town) <= e.stock[buyer]["grain"] + market_supply(
        w, town, "grain"
    ):
        return

    try:
        submit(
            w,
            Task(actor=n, verb="dispatch", item="grain", agreement=source, cause=source, routine=True),
        )
    except Invalid as exc:
        w.emit(
            n,
            "unfilled order",
            str(exc),
            town=town,
            site=w.services[town]["market"],
            public=True,
            causes=[source],
        )


def import_price(item: str, qty: int) -> int:
    return max(1, (qty * BASE[item] + 2) // 3)


def routine_import(w: World, town: str, item: str) -> int:
    """Ordinary restocking mandate. A second reason for buying the same input shares the gap."""
    shop = town + " market"
    reserve = STAPLES.get(item, 0)
    held = w.economy.stock[shop].get(item, 0)
    supply = held + market_supply(w, town, item)
    if supply < reserve * 2 // 3 and (cash(w, shop) > 180 or not held):
        return reserve - supply
    return 0


def orders(
    w: World, town: str, *, submit: Submit, trade: TradeReview | None = None, decision: int = 0
) -> None:

    n = authorized(w, town)
    if not n or not active(w, town) or n in w.tasks or n in w.suspended:
        return
    try:
        submit(
            w,
            Task(
                actor=n,
                verb="dispatch",
                routine=True,
                cause=w.economy.markets[town].mandate_source,
                trade=trade,
                decision=decision,
            ),
        )
    except Invalid as exc:
        w.emit(n, "unfilled order", str(exc), audience=[n], causes=[decision])


def active(w: World, town: str) -> bool:
    return mandated(w, town) and capable_adult(w, town, w.economy.markets[town].delegate)


def mandated(w: World, town: str) -> bool:
    """The charter can survive temporary absence. It does not put anyone on site."""
    market = w.economy.markets[town]
    n = market.delegate
    return (
        bool(n)
        and not market.suspended
        and (
            n != w.player
            or (
                market.mandate_author == n
                and market.mandate_source > 0
                and w.signatures.get("trade " + town) == n
            )
        )
    )


def handover(w: World, town: str, delegate: str, source: int) -> None:
    m = w.economy.markets[town]
    if delegate and not capable_adult(w, town, delegate):
        raise Invalid("The delegate must be present and able to serve.")
    if w.civic.service.get("grain " + town):
        w.emit(
            m.delegate,
            "grain order",
            f"The outgoing mandate in {town} ended. Paid cargo remains in transit.",
            changes={"cancelled": 1},
            site=w.services[town]["market"],
            public=True,
            town=town,
            causes=[source, w.civic.service["grain " + town]],
        )
        _clear(w, "grain " + town)
    w.signatures.pop("meal offer " + town, None)
    m.meal_offer = 0
    w.signatures.pop("trade " + town, None)
    m.delegate = delegate
    m.mandate_author = delegate
    m.mandate_source = source
    m.suspended = not delegate
    m.posting = None
    if delegate:
        inspect(w, delegate, source)


def incoming(w: World, town: str, item: str) -> int:
    return sum(
        lot.units for lot in w.economy.freight if lot.buyer == town + " market" and lot.item == item
    )


def expected(w: World, town: str, item: str) -> int:
    """Includes pending reservations. Incoming alone is the quantity actually in transit."""
    return (
        incoming(w, town, item) + promised(w, town + " market", item) + custody.awaiting(w, town, item)
    )


@dataclass(frozen=True)
class Assessment:
    """Quantities the observer has grounds to expect. None of them are stock."""

    loading: int
    awaiting: int
    dispatched: tuple[FreightReport, ...]
    evidence: tuple[int, ...]

    @property
    def pending(self) -> int:
        return self.loading + self.awaiting + sum(x.units for x in self.dispatched)

    def due_by(self, at: int, until: int) -> int:
        return sum(x.units for x in self.dispatched if x.due is not None and at <= x.due <= until)

    def describe(self, at: int, item: str) -> str:
        facts = []
        if self.loading:
            facts.append(f"{self.loading} {item} being loaded.")
        if self.awaiting:
            facts.append(f"{self.awaiting} {item} awaiting collection or return to the counter.")
        for entry in self.dispatched:
            when = (
                "No arrival date reported."
                if entry.due is None
                else "Overdue."
                if entry.due < at
                else f"Expected {timestamp(entry.due)}."
            )
            facts.append(f"{entry.units} {item} dispatched. {when}")
        return " ".join(facts) or f"No confirmed {item} shipment."


def report_loss(w: World, viewer: str, source: int, loss: FreightReport) -> None:
    """Only a witness or the addressee can bring a loss to the books."""
    town = loss.buyer.removesuffix(" market")
    if authorized(w, town) == viewer:
        w.economy.markets[town].inbound[source] = loss
    else:
        w.people[viewer].freight_reports[source] = loss


def inspect(w: World, n: str, source: int) -> None:
    """Compare outstanding shipments with the local register while entitled to read it."""
    p = w.people[n]
    if not p.freight_reports or authorized(w, p.town) != n:
        return
    desk = w.economy.markets[p.town]
    for key, report in list(p.freight_reports.items()):
        if report.buyer != p.town + " market":
            continue
        entry = desk.inbound.get(key)
        if entry and entry.status != "sent":
            w.emit(
                n,
                "freight receipt",
                f"The register shows {entry.units} {entry.item} {entry.status} for {entry.buyer}.",
                channel="account",
                audience=[n],
                causes=[report.evidence, entry.evidence, source],
            )
            del p.freight_reports[key]
        elif report.status == "lost":
            report_loss(w, n, key, p.freight_reports.pop(key))


def _reports(w: World, town: str, observer: str) -> dict[int, FreightReport]:
    reports: dict[int, FreightReport] = {}
    if town and (not observer or authorized(w, town) == observer):
        reports.update(w.economy.markets[town].inbound)
    if observer:
        for key, report in w.people[observer].freight_reports.items():
            # A dated personal report can add an ETA, but cannot undo a receipt.
            if key not in reports or reports[key].status == "sent":
                reports[key] = report
    return reports


def outstanding(w: World, n: str) -> list[FreightReport]:
    """The notebook uses the same visible records as procurement, without changing them."""
    p = w.people[n]
    load = w.economy.loads.get(n)
    return [
        report
        for key, report in _reports(w, p.town, n).items()
        if report.status == "sent" and key not in p.pickups and not (load and load.authority == key)
    ]


def assess(w: World, buyer: str, item: str, *, observer: str = "") -> Assessment:
    """Read the desk alone, or supplement a person's own evidence with authorized books."""
    town = buyer.removesuffix(" market")
    desk = w.economy.markets.get(town) if buyer.endswith(" market") else None
    reports = _reports(w, town if desk else "", observer)
    sources: set[int] = set()
    loading = awaiting = 0
    if observer:
        p = w.people[observer]
        if task := w.tasks.get(observer):
            loading = sum(q.units for q in task.loads if q.buyer == buyer and q.item == item)
            if loading:
                sources.add(task.cause)
        for key, pickup in p.pickups.items():
            d = pickup.deposit
            if pickup.item == item and d.owner == town and (not desk or d.town == town):
                reports.pop(key, None)
                awaiting += pickup.amount
                sources.add(pickup.evidence)
        load = w.economy.loads.get(observer)
        if desk and load and load.town == town and not load.order and not load.outbound:
            if carried := load.manifest.get(item, 0):
                reports.pop(load.authority, None)
                awaiting += carried
                sources.add(load.source)
    sent = []
    for entry in reports.values():
        if entry.buyer != buyer or entry.item != item or entry.status == "received":
            continue
        sources.add(entry.evidence)
        if entry.status == "sent":
            sent.append(entry)
    return Assessment(loading, awaiting, tuple(sent), tuple(sorted(sources)))


def market_supply(w: World, town: str, item: str, evidence: set[int] | None = None) -> int:
    supply = assess(w, town + " market", item, observer=w.economy.markets[town].delegate)
    if evidence is not None:
        evidence.update(supply.evidence)
    return supply.pending


def reserve_floor(w: World, town: str) -> int:
    """Use the expected harvest and a conservative one grain per resident-day."""
    m = w.economy.markets[town]
    people = max(1, m.needs["food"] // 4)
    until = (182 - w.day % 365) % 365
    uncertainty = 7 + w.people[m.delegate].traits.get("independence", 50) // 10 if m.delegate else 17
    return people * (until + uncertainty)


def forecast_use(w: World, town: str, item: str) -> int:
    """Reserve against both current demand and intermittent withdrawals.

    A quiet trading period can be shorter than the wait for a replacement.
    Keep at least one comparable interval of observed withdrawals. A recent
    surge can raise that estimate, without counting either issue twice.
    """
    elapsed = min(TRADE_PERIOD, w.day)
    if not elapsed:
        return 0
    issues = w.economy.markets[town].issues
    horizon = replacement_days(w, town)
    recent = observed = 0
    for day, goods in issues.items():
        if w.day - horizon <= day < w.day:
            observed += goods.get(item, 0)
            if day >= w.day - elapsed:
                recent += goods.get(item, 0)
    return max(observed, (recent * horizon + elapsed - 1) // elapsed)


def surplus(w: World, town: str, item: str, *, carried: int = 0) -> int:
    """One stock and one local reserve across every destination and transport route."""
    keep = w.economy.markets[town].needs[item] + forecast_use(w, town, item)
    if item == "grain":
        keep = max(keep, grain_target(w, town), reserve_floor(w, town))
    return max(0, w.economy.stock[town + " market"].get(item, 0) + carried - keep)


def willing(w: World, town: str) -> bool:
    e = w.economy
    n = authorized(w, town)
    shop = town + " market"
    return (
        bool(n)
        and n != w.player
        and not closed(w, "outside", "grain")
        and e.cash[shop] > w.civic.toll.get(town, 0)
        and e.stock[shop]["grain"] + market_supply(w, town, "grain") < grain_target(w, town)
    )


def purchase(w: World, chair: str, source: int, *, submit: Submit) -> None:

    submit(w, Task(actor=chair, verb="purchase", item="grain", agreement=source, cause=source))
