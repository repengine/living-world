"""Observed access to food and the outcomes of care, independent of purchasing policy."""

from ..domain.presence import ADULT, at_service, can_work, together
from ..domain.resources import Access, MarketVisit
from ..domain.state import World


def observe_stall(w: World, n: str, record: Access) -> None:
    if (
        record.market is None
        and n not in w.tasks
        and n not in w.civic.imprisoned
        and at_service(w, n, "market")
    ):
        p = w.people[n]
        e = w.economy
        record.market = MarketVisit(
            town=p.town,
            site=p.site,
            at=w.at,
            price=e.markets[p.town].prices["food"],
            stock=e.stock[p.town + " market"]["food"],
            funds=p.coins,
            private=p.inventory.get("food", 0),
            consumed=e.eaten.get(n, 0),
        )


def ledger(w: World, n: str) -> Access:
    return Access(
        funds=w.people[n].coins,
        willing=w.manages_needs(n),
        able=can_work(w, n),
    )


def book(w: World, n: str) -> Access:
    access = w.economy.access
    if n not in access:
        access[n] = ledger(w, n)
    observe_stall(w, n, access[n])
    return access[n]


def responsible(w: World, n: str, ward: str) -> bool:
    if n not in w.people or ward not in w.people or not together(w, n, ward):
        return False
    q = w.people[ward]
    return (
        q.age < ADULT
        and n == q.guardian
        and n not in w.civic.imprisoned
        and ward not in w.civic.imprisoned
    )


def credit(w: World, ward: str, units: int, source: int) -> None:
    c = w.care_plans.get(ward)
    if c and not c.settled and c.day == w.day:
        c.delivery = source
        c.delivered += units
        c.obstacle = ""
        w.economy.aid_source[ward] = source


def settle(w: World, ward: str, consumed: int, missed: int, book: Access) -> None:
    c = w.care_plans.get(ward)
    if not c or c.settled:
        return
    c.eaten, c.missed = consumed, missed
    hears = responsible(w, c.carer, ward)
    c.settled = w.emit(
        ward,
        "dependent meal",
        f"{ward} ate {consumed} portions and missed {missed}.",
        causes=[c.source, c.decision, c.delivery, *book.requests],
        audience=[ward, c.carer] if hears else [ward],
        changes={"eaten": consumed, "missed": missed, "delivered": c.delivered},
    )
    book.requests.append(c.settled)
    if hears:
        p = w.people[c.carer]
        if missed and p.focus:
            p.focus.next_review = w.day
