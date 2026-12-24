"""Signed market terms, the exchange courier and the copy available at each counter."""

from ..domain.presence import at_service, capable_adult
from ..domain.resources import Circular, Market, Posting, Revision
from ..domain.shipments import FreightReport
from ..domain.state import DAY, Invalid, World
from . import freight


def mandate(w: World, n: str, enabled: bool) -> None:
    town = w.people[n].town
    m = w.economy.markets[town]
    if m.delegate != n or not capable_adult(w, town, n) or not at_service(w, n, "market"):
        raise Invalid("Only the serving merchant may set the purchasing mandate.")
    text = (
        "authorizes four-day purchases and sales within current offers, including travel and one hour at the landing per 36 units"
        if enabled
        else "suspends routine trade"
    )
    m.mandate_source = w.emit(
        n, "market mandate", f"{n} {text} in {town}.", public=True, causes=[m.mandate_source]
    )
    m.suspended = not enabled
    m.mandate_author = n
    w.signatures["trade " + town] = n if enabled else ""
    m.posting = None
    if enabled:
        publish(w, town)


def publish(w: World, town: str, *, founding: bool = False) -> None:
    m = w.economy.markets[town]
    if not freight.active(w, town) or not freight.authorized(w, town):
        return
    # The merchant can now file loss notices received away from the counter.
    reports = w.people[m.delegate].freight_reports
    for key, report in list(reports.items()):
        if report.buyer == town + " market" and report.status == "lost":
            freight.report_loss(w, m.delegate, key, reports.pop(key))
    if not m.mandate_author:
        m.mandate_author = m.delegate
    stock = w.economy.stock[town + " market"]
    evidence: set[int] = set()
    demand: dict[str, int] = {}
    surplus: dict[str, int] = {}
    for item, floor in freight.STAPLES.items():
        target = freight.grain_target(w, town) if item == "grain" else floor
        need = max(0, target - stock[item] - freight.market_supply(w, town, item, evidence))
        demand[item] = min(freight.ROAD_CAPACITY, need)
        surplus[item] = min(freight.ROAD_CAPACITY, freight.surplus(w, town, item))
    expires = w.at + freight.TRADE_PERIOD * DAY
    source = (
        0
        if founding
        else w.emit(
            m.delegate,
            "trade posting",
            f"{m.delegate} posted the market's terms in {town}.",
            audience=[m.delegate],
            until=expires,
            causes=[m.mandate_source, *sorted(evidence)],
            changes={
                **{"demand " + k: v for k, v in demand.items()},
                **{"supply " + k: v for k, v in surplus.items()},
            },
        )
    )
    m.posting = Posting(
        town=town,
        author=m.delegate,
        mandate=m.mandate_source,
        source=source,
        sent=w.at,
        expires=expires,
        demand=demand,
        surplus=surplus,
        bids=m.bids.copy(),
    )
    for destination in w.towns:
        if town != destination:
            w.economy.circulars.append(
                Circular(destination=destination, terms=m.posting.model_copy(deep=True), due=w.at + DAY)
            )


def send(w: World, author: Posting, recipient: str, revision: Revision) -> None:
    packet = Circular(
        terms=author.model_copy(deep=True, update={"committed": {}}),
        destination=recipient,
        revision=revision,
        due=w.at + DAY,
    )
    w.economy.markets[author.town].correspondence.append(packet)
    w.economy.circulars.append(packet.model_copy(deep=True))


def boundary(w: World) -> int:
    """Nightly clearance, each delivery, and any earlier closing of an agreed sale."""
    return min(
        [
            (w.day + 1) * DAY,
            *(letter.due for letter in w.economy.circulars if letter.due > w.at),
            *(
                letter.expires
                for m in w.economy.markets.values()
                for letter in m.correspondence
                if letter.expires > w.at
                and letter.receipt
                and letter.revision
                and letter.revision.reply == "accept"
            ),
        ]
    )


def _close(w: World, market: Market) -> None:
    """Return a register extract. This reports dispatch, never delivery or its private cause."""
    for approval in tuple(market.correspondence):
        terms = approval.revision
        if not approval.receipt or approval.expires > w.at or not terms or terms.reply != "accept":
            continue
        offer = next((x for x in market.correspondence if x.source == terms.answers), None)
        if not offer or offer.terms.source != terms.sale:
            raise Invalid("Accepted rates require the matching counteroffer.")
        town = offer.terms.town
        releases = market.filled.get(terms.source, {})
        expires = w.at + freight.TRADE_PERIOD * DAY
        source = w.emit(
            "",
            "trade statement",
            f"{town} closed the order. {sum(releases.values())} of {terms.units} {terms.item} dispatched.",
            town=town,
            site=w.services[town]["market"],
            channel="notice",
            audience=[],
            changes={"agreed": terms.units, "dispatched": sum(releases.values())},
            causes=[approval.receipt, *releases],
            until=expires,
        )
        send(
            w,
            offer.terms,
            approval.terms.town,
            Revision(
                item=terms.item,
                reply="statement",
                request=terms.request,
                sale=terms.sale,
                units=terms.units,
                price=terms.price,
                tariff=terms.tariff,
                releases=releases,
                answers=terms.source,
                sent=w.at,
                expires=expires,
                source=source,
            ),
        )


def receive(w: World) -> list[str]:
    """A market receives the dated terms even if nobody is available to read them."""
    e = w.economy
    wake: set[str] = set()
    for market in e.markets.values():
        _close(w, market)
        market.correspondence = [letter for letter in market.correspondence if letter.expires > w.at]
        market.considered = {
            note.receipt: market.considered[note.receipt]
            for note in market.correspondence
            if note.receipt in market.considered
        }
        market.filled = {
            letter.source: market.filled[letter.source]
            for letter in market.correspondence
            if letter.source in market.filled
        }
        market.news = {
            name: report for name, report in market.news.items() if report.terms.expires > w.at
        }
    pending: list[Circular] = []
    for packet in e.circulars:
        note = packet.terms
        if w.at >= packet.expires:
            continue
        if packet.due > w.at or freight.closed(w, "road"):
            if packet.due <= w.at:
                packet.due = min(w.at + DAY, packet.expires)
            pending.append(packet)
            continue
        desk = e.markets[packet.destination].news
        last = desk.get(note.town)
        if (
            packet.revision
            or not last
            or (last.terms.sent, last.terms.source) < (note.sent, note.source)
        ):
            packet.receipt = w.emit(
                "",
                "trade circular",
                f"Terms from {note.author} reached the market in {packet.destination}.",
                town=packet.destination,
                site=w.services[packet.destination]["market"],
                channel="notice",
                audience=[],
                causes=[packet.source],
                until=packet.expires,
            )
            if packet.revision:
                market = e.markets[packet.destination]
                market.correspondence.append(packet)
                if packet.revision.reply == "statement":
                    for source, units in packet.revision.releases.items():
                        market.inbound.setdefault(
                            source,
                            FreightReport(
                                item=packet.revision.item,
                                buyer=packet.destination + " market",
                                units=units,
                                route="road",
                                observed=w.at,
                                evidence=packet.receipt,
                            ),
                        )
                wake.add(packet.destination)
            else:
                desk[note.town] = packet
    e.circulars = pending
    return sorted(wake)


def current(w: World, town: str) -> Posting | None:
    """Live authority is checked when the agent attempts to bind a counterparty."""
    m = w.economy.markets[town]
    note = m.posting
    if (
        note
        and note.sent <= w.at < note.expires
        and freight.active(w, town)
        and (note.author, note.mandate) == (m.delegate, m.mandate_source)
    ):
        return note
    return None


def known(w: World, town: str) -> list[Posting]:
    """Dated requests from the local register. Delivery never reveals a remote revision."""
    return [
        packet.terms
        for packet in w.economy.markets[town].news.values()
        if packet.receipt and packet.terms.expires > w.at
    ]


def describe(note: Posting) -> str:
    sale = ", ".join(f"{qty} {item}" for item, qty in note.surplus.items() if qty) or "nothing"
    wanted = ", ".join(f"{qty} {item}" for item, qty in note.demand.items() if qty) or "nothing"
    return f"{note.author} in {note.town} offers {sale} and requests {wanted}."
