"""Negotiate one price and quantity without giving away another market's purse.

A lower quantity at the agreed rate is allowed. An increase, a different
rate or a different recipient needs a fresh agreement.
"""

import re
from dataclasses import dataclass

from pydantic import TypeAdapter

from ..domain.resources import Circular, Posting, Quotation, Revision
from ..domain.state import DAY, Invalid, Task, World
from . import freight, tenders


@dataclass(frozen=True)
class Limit:
    units: int
    receipt: int
    amendment: int = 0
    rate: int = 0


def exchange(w: World, sale: Posting, request: Posting, item: str) -> list[Circular]:
    """Outgoing proposals and the replies actually delivered to this seller."""
    return [
        letter
        for letter in w.economy.markets[sale.town].correspondence
        if letter.expires > w.at
        and {letter.terms.town, letter.destination} == {sale.town, request.town}
        and (line := letter.revision)
        and (line.sale, line.request, line.item) == (sale.source, request.source, item)
    ]


def limit(w: World, sale: Posting, request: Posting, item: str) -> Limit | None:
    market = w.economy.markets[sale.town]
    notice = market.news.get(request.town)
    if (
        not notice
        or notice.terms.source != request.source
        or not notice.receipt
        or notice.expires <= w.at
    ):
        return None
    units = min(sale.surplus.get(item, 0), request.demand.get(item, 0))
    if not units:
        return None
    letters = exchange(w, sale, request, item)
    if not letters:
        return Limit(units, notice.receipt)
    proposed = letters[0].revision
    answer = letters[-1]
    reply = answer.revision
    if not (
        reply
        and proposed
        and proposed.reply == "counter"
        and reply.reply == "accept"
        and answer.receipt
        and answer.destination == sale.town
        and reply.answers == proposed.source
        and reply.price == proposed.price
        and reply.tariff == proposed.tariff == w.civic.toll.get(sale.town, 0)
        and reply.units <= proposed.units
    ):
        return None
    left = reply.units - market.filled.get(reply.source, 0)
    return Limit(min(units, left), answer.receipt, reply.source, reply.price) if left > 0 else None


def _send(w: World, author: Posting, recipient: str, revision: Revision) -> None:
    packet = Circular(
        terms=author.model_copy(deep=True), destination=recipient, revision=revision, due=w.at + DAY
    )
    w.economy.markets[author.town].correspondence.append(packet)
    w.economy.circulars.append(packet.model_copy(deep=True))


def _check(w: World, author: Posting, expires: int) -> None:
    if (
        tenders.current(w, author.town) != author
        or freight.authorized(w, author.town) != author.author
        or author.author in w.tasks
        or author.author in w.suspended
    ):
        raise Invalid("A free signatory must review the current terms at the market.")
    if w.at + DAY >= expires:
        raise Invalid("The terms would expire before the answer reached the other market.")


def _counter(
    w: World,
    sale: Posting,
    request: Posting,
    item: str,
    units: int,
    price: int,
    decision: int,
    *,
    refuse: bool = False,
) -> None:
    expires = min(sale.expires, request.expires)
    _check(w, sale, expires)
    desk = w.economy.markets[sale.town]
    report = desk.news.get(request.town)
    if (
        not report
        or report.terms != request
        or exchange(w, sale, request, item)
        or not 0 < units <= min(sale.surplus.get(item, 0), request.demand.get(item, 0))
        or price < 1
        or not refuse
        and (units > freight.surplus(w, sale.town, item) or w.at + 2 * DAY >= expires)
    ):
        raise Invalid("There is no current opening for these terms.")
    text = (
        f"{sale.author} declined to release {units} {item}."
        if refuse
        else f"{sale.author} would release up to {units} {item} for {price} coins each."
    )
    source = w.emit(
        sale.author,
        "trade withdrawal" if refuse else "counteroffer",
        text,
        changes={"units": units, "price": price},
        until=expires,
        causes=[decision, sale.source, report.receipt],
        audience=[sale.author],
        counterparty=request.author,
    )
    _send(
        w,
        sale,
        request.town,
        Revision(
            item=item,
            reply="withdraw" if refuse else "counter",
            request=request.source,
            sale=sale.source,
            units=units,
            price=price,
            sent=w.at,
            expires=expires,
            source=source,
            tariff=w.civic.toll.get(sale.town, 0),
        ),
    )


def outstanding(w: World, town: str) -> list[Circular]:
    """Find messages for this office without opening the other party's records."""
    market = w.economy.markets[town]
    answered = {
        x.revision.answers for x in market.correspondence if x.terms.town == town and x.revision
    }
    current = market.posting
    return [
        x
        for x in market.correspondence
        if x.destination == town
        and x.receipt
        and x.expires > w.at
        and current
        and x.revision
        and x.revision.request == current.source
        and x.revision.reply == "counter"
        and x.source not in answered
    ]


def _respond(w: World, request: Posting, letter: Circular, units: int, decision: int) -> None:
    _check(w, request, letter.expires)
    original = letter.revision
    if not original or letter not in outstanding(w, request.town):
        raise Invalid("No unanswered offer has reached this desk.")
    item, price = original.item, original.price
    if not 0 <= units <= min(request.demand.get(item, 0), original.units):
        raise Invalid("That quantity is outside the negotiated terms.")
    who = request.author
    text = (
        f"{who} accepted up to {units} {item} for {price} coins each."
        if units
        else f"{who} declined the proposed price for {item}."
    )
    source = w.emit(
        who,
        "trade acceptance" if units else "trade refusal",
        text,
        changes={"units": units, "price": price},
        until=letter.expires,
        causes=[decision, request.source, letter.receipt],
        audience=[who],
        counterparty=letter.terms.author,
    )
    _send(
        w,
        request,
        letter.terms.town,
        Revision(
            item=item,
            reply="accept" if units else "decline",
            request=request.source,
            sale=original.sale,
            units=units or original.units,
            price=price,
            sent=w.at,
            expires=letter.expires,
            source=source,
            answers=original.source,
            tariff=original.tariff,
        ),
    )


def subject(w: World, t: Task) -> Circular:
    """Bind both our posting and the message we actually saw, even on a future order."""
    town = w.people[t.actor].town
    posting = tenders.current(w, town)
    if not posting or freight.authorized(w, town) != t.actor:
        raise Invalid("Only the serving merchant at this market can sign a response.")
    if not t.quotation or t.target == town or t.target not in w.towns or not t.item:
        raise Invalid("Specify a reply, an item and a trading partner.")
    if t.proof and t.proof != str(posting.source):
        raise Invalid("The original posting has been replaced.")
    if t.quotation in {"counter", "withdraw"}:
        report = w.economy.markets[town].news.get(t.target)
        if report and not report.terms.demand.get(t.item, 0):
            report = None
    else:
        report = next(
            (
                m
                for m in outstanding(w, town)
                if m.terms.town == t.target and m.revision and m.revision.item == t.item
            ),
            None,
        )
    if (
        not report
        or not report.receipt
        or report.expires <= w.at
        or t.anchored
        and t.agreement != report.receipt
    ):
        raise Invalid("No matching current request has arrived at this market.")
    t.proof = str(posting.source)
    return report


def complete(w: World, t: Task) -> None:
    t.require_completion(w)
    message = subject(w, t)
    own = tenders.current(w, t.town)
    assert own
    if t.quotation in {"counter", "withdraw"}:
        _counter(
            w,
            own,
            message.terms,
            t.item,
            t.units,
            t.limit,
            t.decision,
            refuse=t.quotation == "withdraw",
        )
    else:
        _respond(w, own, message, t.units if t.quotation == "accept" else 0, t.decision)


_RESPONSE: TypeAdapter[Quotation] = TypeAdapter(Quotation)


def parse(w: World, n: str, text: str) -> Task | None:
    match = re.fullmatch(
        r"(counter|withdraw) (\d+) ([\w -]+?) to (.+?) at (\d+)(?: each)?|(accept|decline) (\d+) ([\w -]+?) from (.+)",
        text,
    )
    if not match:
        return None
    town = next((town for town in w.towns if town.casefold() == (match[4] or match[9])), None)
    if not town:
        raise Invalid("Name the market that sent the offer.")
    choice = match.group(1) or match.group(6)
    return Task(
        actor=n,
        verb="quote",
        quotation=_RESPONSE.validate_python(choice),
        units=int(match[2] or match[7]),
        item=match[3] or match[8],
        target=town,
        limit=int(match[5] or 0),
    )


def register(w: World, town: str) -> list[str]:
    notes: list[str] = []
    for message in w.economy.markets[town].correspondence:
        line = message.revision
        if not line or message.expires <= w.at:
            continue
        status = {
            "withdraw": "withdrew",
            "accept": "accepted",
            "decline": "declined",
            "counter": "proposed",
        }[line.reply]
        notes.append(
            f"{message.terms.author} {status} up to {line.units} {line.item} at {line.price} coins each."
        )
    for pending in outstanding(w, town):
        line = pending.revision
        assert line
        target = f"{line.units} {line.item} from {pending.terms.town}"
        notes.append(
            f"You can ‘accept {target}’ for up to that quantity or ‘decline {target}’. Allow a day for the reply before loading."
        )
    return notes
