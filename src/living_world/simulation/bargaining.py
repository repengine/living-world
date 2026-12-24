"""Merchant decisions at the local desk, using delivered terms and actual market books."""

from dataclasses import dataclass

from ..domain.accounts import cash, inventory
from ..domain.resources import Circular, Posting
from ..domain.state import DAY, Task, World
from . import bargains, directions, equipment, freight, recipes, tenders
from .proposals import Submit


@dataclass(frozen=True)
class Use:
    method: str
    product: str
    yield_: int
    inputs: dict[str, int]


def possible(w: World, n: str, stock: dict[str, int], evidence: set[int]) -> list[Use]:
    """Test ordinary batches, not the actual roster. Nobody has promised their time."""
    options: list[Use] = []
    for method in sorted(recipes.METHODS):
        batch = recipes.convert(method, 0, False, stock)
        if not batch:
            continue
        inputs, products, raw, detail = batch
        if any(
            stock.get(item, 0) < qty + inputs.get(item, 0)
            for item, qty in equipment.required(w, method).items()
        ):
            continue
        if any(directions.expected(w, n, item, evidence) < qty for item, qty in raw.items()):
            continue
        options.extend(Use(detail, k, amount, inputs) for k, amount in products.items())
    return options


def substitute(w: World, n: str, item: str, units: int, evidence: set[int]) -> Use | None:
    """Would this lot open a way to make something short that we cannot make now?"""
    town = w.people[n].town
    stock = inventory(w, town + " market")
    market = w.economy.markets[town]
    before = {use.product for use in possible(w, n, stock, evidence)}
    offered = stock | {item: stock.get(item, 0) + units}
    for use in possible(w, n, offered, evidence):
        product = use.product
        if (
            product not in before
            and item in use.inputs
            and stock.get(product, 0) + freight.expected(w, town, product)
            < market.needs.get(product, 0)
        ):
            return use
    return None


def pending(w: World, town: str) -> list[Circular]:
    """An addressed letter prompts a visit. It does not reveal the answer to the traveler."""
    market = w.economy.markets[town]
    return [
        x
        for x in market.correspondence
        if x.receipt and x.receipt not in market.considered and x.expires > w.at
    ]


def choice(w: World, n: str, action: str, reason: str, sources: list[int], *, other: str) -> int:
    p = w.people[n]
    p.considered["trade"] = action
    return w.emit(
        n,
        "trade decision",
        f"{n} chose to {action}. {reason}",
        choice=action,
        audience=[],
        causes=sources,
        counterparty=other,
    )


def _answer(w: World, own: Posting, message: Circular, *, submit: Submit) -> int:
    terms = message.revision
    assert terms
    n, town, item = own.author, own.town, terms.item
    e = w.economy
    shop = town + " market"
    market = e.markets[town]
    stock = inventory(w, shop)
    target = freight.grain_target(w, town) if item == "grain" else market.needs[item]
    wanted = max(0, target - stock.get(item, 0) - freight.expected(w, town, item))
    wages = sum(e.arrears.get(shop, {}).values())
    funds = cash(w, shop) - wages
    # The distant seller is responsible for the loading decision. Leave room
    # for the tariff named in the counteroffer.
    affordable = max(0, (funds - terms.tariff) // terms.price)
    units = min(terms.units, own.demand.get(item, 0), wanted, affordable)
    evidence = {message.receipt, own.source}
    use = substitute(w, n, item, units, evidence) if units else None
    shortage = market.unmet.get(item, 0) > 0 or bool(use)
    ceiling = market.bids.get(item, 0) if shortage else freight.BASE[item] // 2
    if shortage and w.people[n].traits.get("empathy", 50) > w.people[n].traits.get("risk", 50):
        ceiling = market.prices[item]
    willing = units > 0 and ceiling >= terms.price
    method = (
        f"A batch of {use.method} could make {use.yield_} {use.product} if someone takes the work."
        if use
        else "I found no new way to meet another shortage with this lot."
    )
    decision = choice(
        w,
        n,
        f"accept up to {units} {item}" if willing else f"decline the price for {item}",
        f"{message.terms.author} wants {terms.price} per unit plus {terms.tariff} toll. I can spare {funds} after {wages} in wage claims. My limit is {ceiling} each. {method}",
        sorted(evidence),
        other=message.terms.author,
    )
    submit(
        w,
        Task(
            actor=n,
            verb="quote",
            quotation="accept" if willing else "decline",
            target=message.terms.town,
            item=item,
            units=units if willing else terms.units,
            decision=decision,
            agreement=message.receipt,
        ),
    )
    return decision


def letters(w: World, own: Posting, *, submit: Submit) -> tuple[int, ...]:
    """A new assignment or a superseded posting cannot answer on the predecessor's behalf."""
    town, n = own.town, own.author
    market = w.economy.markets[town]
    receipts: list[int] = []
    for message in pending(w, town):
        terms = message.revision
        assert terms
        if n != w.player and message in bargains.outstanding(w, town) and w.at + DAY < message.expires:
            review = _answer(w, own, message, submit=submit)
        else:
            legal = (
                terms.reply == "accept"
                and terms.sale == own.source
                and not freight.closed(w, "road", terms.item)
            )
            if legal:
                receipts.append(message.receipt)
            if n == w.player:
                continue
            review = choice(
                w,
                n,
                "check the revised shipment" if legal else "leave this exchange unfilled",
                f"The letter from {message.terms.author} concerns {terms.item}. "
                + (
                    "The buyer accepted a limit. Our supplies may have changed."
                    if legal
                    else "No current authorization to dispatch has reached me in time."
                ),
                [message.receipt, own.source],
                other=message.terms.author,
            )
        market.considered[message.receipt] = review
    return tuple(receipts)


def sales(w: World, own: Posting, *, submit: Submit) -> int:
    """Consider local uses again when requests arrive. Protect the common replacement floor."""
    n, town = own.author, own.town
    if n == w.player:
        return 0
    p = w.people[n]
    market = w.economy.markets[town]
    sources: list[int] = []
    for request in tenders.known(w, town):
        for item, units in request.demand.items():
            lot = min(units, own.surplus.get(item, 0))
            if not lot or bargains.exchange(w, own, request, item) or freight.closed(w, "road", item):
                continue
            spare = freight.surplus(w, town, item)
            offer = min(spare, lot)
            exposure = freight.forecast_use(w, town, item) * p.traits.get("diligence", 50) // 100
            deadline = min(request.expires, own.expires)
            price = freight.BASE[item]
            ask_more = offer and spare - offer < exposure and w.at + 2 * DAY < deadline
            why = (
                f"The request from {request.author} is for {units} {item}. "
                f"We have {spare} above the reserve. I would prefer to leave a further {exposure} against delays."
            )
            action = (
                f"retain our {item}"
                if not offer
                else f"ask {price} each for {offer} {item}"
                if ask_more
                else f"offer {offer} {item} at the regular price"
            )
            selected = choice(
                w, n, action, why, [market.news[request.town].receipt, own.source], other=request.author
            )
            if (not offer or ask_more) and w.at + DAY < deadline:
                submit(
                    w,
                    Task(
                        actor=n,
                        verb="quote",
                        quotation="counter" if offer else "withdraw",
                        target=request.town,
                        item=item,
                        units=offer or lot,
                        limit=price,
                        decision=selected,
                    ),
                )
            elif offer:
                sources.append(selected)
    if len(sources) > 1:
        return w.emit(
            n, "orders selected", f"{n} considered the combined load.", causes=sources, audience=[]
        )
    return sources[0] if sources else 0
