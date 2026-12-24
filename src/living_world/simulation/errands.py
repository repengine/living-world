"""An errand acquires goods first and offers them only after reaching the recipient."""

from dataclasses import dataclass

from ..domain.accounts import available, room
from ..domain.participation import Delivery
from ..domain.presence import can_answer, can_work, together
from ..domain.resources import PACK
from ..domain.state import Invalid, Journey, Stop, Task, World
from . import access, agenda, attendance, directions, itineraries, needs, prices, timing


@dataclass(frozen=True)
class Offer:
    task: Task
    value: int
    cost: int
    duration: int
    evidence: tuple[int, ...]

    @property
    def score(self) -> int:
        return self.value - self.cost


def means(w: World, n: str, item: str, protected: int) -> dict[str, int]:
    if item == "water":
        return {"carry": room(w, n)}
    # A known price can rule a purchase out. A missing quote leaves only
    # a spending limit until the buyer actually reaches a seller.
    funds = available(w, n, "coins") - max(protected, needs.need(w, n))
    if item != "food":
        return {"buy": funds} if item != "coins" else {}
    return {
        "redeem": w.economy.owed(w.people[n].town + " market", n),
        "swap": available(w, n, "grain"),
        "buy": funds,
    }


def options(
    w: World, n: str, item: str, amount: int, delivery: Delivery, *, value: int, protected: int = 0
) -> dict[str, Offer]:
    """Compare what the carrier could obtain, without reserving another person's stock."""
    if not can_work(w, n) or item != "water" and prices.sold_out(w, n, item):
        return {}
    opportunities: dict[str, Offer] = {}
    calendar = agenda.Agenda(w, n)
    for verb, budget in means(w, n, item, protected).items():
        price = max(1, prices.estimate(w, n, item)) if verb in {"buy", "redeem"} else 1
        qty = min(amount, 4 if verb in {"redeem", "swap"} else PACK, budget // price)
        if qty <= 0:
            continue
        request = delivery.model_copy(update={"budget": budget if verb == "buy" else 0})
        task = Task(actor=n, verb=verb, item=item, units=qty, routine=True, delivery=request)
        try:
            plan = itineraries.prospect(w, n, stops(w, task), due=request.deadline)
        except Invalid:
            continue
        merit = value + qty * 5 - (5 if verb == "buy" else 0)
        label = "draw water" if verb == "carry" else f"{verb} at the stalls"
        opportunities[label] = Offer(
            task, merit - calendar.displaced(plan).value, plan.cost, plan.duration, plan.sources
        )
    return opportunities


def stops(w: World, t: Task) -> list[Stop]:
    """Plan from an encounter. Walking neither reserves the supply nor takes a listener's time."""
    n = t.actor
    request = t.delivery
    if not request or t.collected or t.target or type(t.units) is not int or not 1 <= t.units <= PACK:
        raise Invalid("Choose a portable load for one recipient.")
    k = request.recipient
    if not together(w, n, k):
        raise Invalid("Agree where to meet before setting out.")
    if request.method == "provide" and (t.item != "food" or not access.duty(w, n, k)):
        raise Invalid("Choose a dependent in your care.")
    if request.method == "answer" and (
        not (a := w.appeals.get(k))
        or a.source != request.agreement
        or a.item != t.item
        or t.units > a.amount
        or not can_answer(w, a, n)
        or n in a.refused
        or n in a.informed
        or not w.at < request.deadline <= a.due
    ):
        raise Invalid("There is no outstanding request.")
    if t.verb == "carry":
        if request.method not in {"carry", "answer"} or t.item != "water" or room(w, n) < t.units:
            raise Invalid("Choose an amount that fits your jar.")
        destination = "water"
    elif t.verb in {"buy", "redeem", "swap"} and request.method != "carry":
        if t.verb == "buy" and not request.budget:
            raise Invalid("Set a spending limit before buying on an errand.")
        if t.verb != "buy" and t.item != "food":
            raise Invalid("Choose food for this exchange.")
        destination = "market"
    else:
        raise Invalid("Choose how to obtain the supplies.")
    directions.learn(w, n, encounter=k)
    first = t.model_copy(deep=True, update={"due": 0, "cause": 0})
    last = Task(
        actor=n,
        verb=request.method,
        item=t.item,
        target=k,
        units=t.units,
        agreement=request.agreement,
        decision=t.decision,
        routine=t.routine,
    )
    return [
        timing.labor(destination, 1, first),
        attendance.handoff(w.people[n].site, last),
    ]


def validate(w: World, t: Task) -> None:
    """Recheck the intended recipient, purchase terms and time while the pickup is held."""
    delivery = t.delivery
    if not delivery and not t.collected:
        return
    trip = w.journeys.get(t.actor)
    if not trip or trip.source != t.journey or not trip.matches_errand(t):
        raise Invalid("The collection and delivery must match the journey.")
    if not delivery:
        return
    if len(trip.stops) < 2:
        raise Invalid("The collection needs a planned delivery.")
    next_task = trip.stops[1].task
    if not next_task or (next_task.verb, next_task.target, next_task.item, next_task.units) != (
        delivery.method,
        delivery.recipient,
        t.item,
        t.units,
    ):
        raise Invalid("The delivery terms have changed.")
    if delivery.deadline and w.at + attendance.HANDOFF > delivery.deadline:
        raise Invalid("There is no time left to deliver.")
    if delivery.method == "provide":
        c = access.active(w, delivery.recipient)
        if (
            not access.duty(w, t.actor, delivery.recipient)
            or delivery.agreement
            and (not c or c.carer != t.actor or c.decision != delivery.agreement)
        ):
            raise Invalid("The care agreement has ended.")
    if delivery.method == "answer":
        a = w.appeals.get(delivery.recipient)
        if (
            not a
            or a.source != delivery.agreement
            or a.item != t.item
            or a.amount < t.units
            or t.actor in a.refused
        ):
            raise Invalid("The request has changed.")
    if t.verb == "buy" and (not t.quote or t.quote.amount * t.quote.price > delivery.budget):
        raise Invalid("The order exceeds the spending limit.")
    amount = quantity(t)
    if not amount or amount < t.units and not delivery.partial:
        raise Invalid("The agreed quantity is unavailable.")


def quantity(t: Task) -> int:
    if t.quote:
        return t.quote.amount
    if t.parcel:
        return t.parcel.amount()
    if t.water:
        return t.water.draw
    return 0


def acquired(j: Journey, t: Task, event: int) -> None:
    """Bind only the units actually acquired. They remain the buyer's until handoff."""
    last = j.stops[1].task
    assert last
    last.units = quantity(t)
    last.collected = event


def reconsider(w: World, t: Task, source: int) -> int:
    """After returning, inspect current need before proposing to hand anything over."""
    if not t.collected or t.verb != "provide" or not t.agreement:
        return 0
    c = access.active(w, t.target)
    if not c or t.actor != c.carer or t.agreement != c.decision:
        return 0
    seen = access.check_in(w, c, cause=source)
    return seen if seen and not c.short else 0
