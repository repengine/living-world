"""An errand acquires goods first and offers them only after reaching the recipient."""

from collections.abc import Iterator
from dataclasses import dataclass

from ..domain import rations
from ..domain.accounts import available, room
from ..domain.participation import Delivery, Product
from ..domain.presence import at_service, can_answer, can_work, together
from ..domain.resources import PACK
from ..domain.state import Invalid, Journey, Stop, Task, World
from . import (
    access,
    agenda,
    attendance,
    carriage,
    directions,
    itineraries,
    methods,
    prices,
    production,
    request_news,
    timing,
)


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
    funds = available(w, n, "coins") - max(protected, rations.need(w, n))
    if item != "food":
        return {"buy": funds} if item != "coins" else {}
    return {
        "redeem": w.economy.owed(w.people[n].town + " market", n),
        "swap": available(w, n, "grain"),
        "buy": funds,
    }


@dataclass(frozen=True)
class Source:
    label: str
    task: Task
    cost: int
    evidence: tuple[int, ...] = ()


def making(n: str, skill: str, item: str, units: int, delivery: Delivery, *, routine: bool) -> Task:
    if not 1 <= units <= PACK:
        raise Invalid("Choose a portable load for one recipient.")
    promise = delivery.model_copy(update={"product": Product(item=item, units=units)})
    return Task(actor=n, verb="work", work_for="private", item=skill, delivery=promise, routine=routine)


def make_offers(
    w: World, n: str, item: str, amount: int, delivery: Delivery, *, routine: bool
) -> Iterator[Source]:
    if item in {"water", "coins"}:
        return
    for lead in methods.producing(w, n, item):
        b = lead.batch
        # The same-site care plan already includes making and handing over a meal.
        if delivery.method == "provide" and methods.here(w, b):
            continue
        qty = min(amount, b.outputs[item], PACK)
        job = making(n, b.skill, item, qty, delivery, routine=routine)
        yield Source(f"{b.skill} for {item}", job, 5 * b.hours, lead.evidence)


def sources(
    w: World, n: str, item: str, amount: int, delivery: Delivery, protected: int
) -> Iterator[Source]:
    yield from make_offers(w, n, item, amount, delivery, routine=True)
    if (
        delivery.method == "provide"
        and at_service(w, n, "market")
        or item != "water"
        and prices.sold_out(w, n, item)
    ):
        return
    for verb, budget in means(w, n, item, protected).items():
        price = max(1, prices.estimate(w, n, item)) if verb in {"buy", "redeem"} else 1
        qty = min(amount, 4 if verb in {"redeem", "swap"} else PACK, budget // price)
        if qty <= 0:
            continue
        request = delivery.model_copy(update={"budget": budget if verb == "buy" else 0})
        task = Task(actor=n, verb=verb, item=item, units=qty, routine=True, delivery=request)
        label = "draw water" if verb == "carry" else f"{verb} at the stalls"
        yield Source(label, task, 5 if verb == "buy" else 0)


def options(
    w: World, n: str, item: str, amount: int, delivery: Delivery, *, value: int, protected: int = 0
) -> dict[str, Offer]:
    """Compare what the carrier could obtain, without reserving another person's stock."""
    if not can_work(w, n) or n in w.suspended:
        return {}
    opportunities: dict[str, Offer] = {}
    calendar = agenda.Agenda(w, n)
    for proposal in sources(w, n, item, amount, delivery, protected):
        task = proposal.task
        try:
            plan = itineraries.prospect(w, n, stops(w, task), due=delivery.deadline)
        except Invalid:
            continue
        merit = value + task.handoff_units * 5 - proposal.cost
        loss = calendar.displaced(plan)
        opportunities[proposal.label] = Offer(
            task,
            merit - loss.value,
            plan.cost,
            plan.duration,
            (*proposal.evidence, *plan.sources, *loss.sources),
        )
    return opportunities


def producing(w: World, t: Task, *, preview: bool = False) -> list[Stop]:
    """Use an ordinary private shift. A need never grants an employer's supplies or output."""
    request = t.delivery
    if (
        not request
        or not request.product
        or request.budget
        or request.method == "carry"
        or t.work_for != "private"
        or t.units != 1
    ):
        raise Invalid("Choose one private shift and the product to deliver.")
    b = production.quote(w, t.actor, t.item, t.actor, anticipate=True)
    qty = b.outputs.get(t.handoff_item, 0)
    if not qty or qty < t.handoff_units and not request.partial:
        raise Invalid("The proposed work cannot supply that delivery.")
    chart = directions.preview(w, t.actor) if preview else None
    stages = carriage.route(w, b, routine=t.routine, decision=t.decision, chart=chart)
    job = stages[-1].task
    assert job and job.verb == "work"
    job.delivery = request.model_copy(deep=True)
    return stages


def stops(w: World, t: Task, *, preview: bool = False) -> list[Stop]:
    """Plan from an encounter. Walking neither reserves the supply nor takes a listener's time."""
    n = t.actor
    request = t.delivery
    if (
        not request
        or t.collected
        or t.target
        or type(t.units) is not int
        or not 1 <= t.handoff_units <= PACK
        or (t.verb == "work") != bool(request.product)
    ):
        raise Invalid("Choose a portable load for one recipient.")
    k = request.recipient
    if not together(w, n, k):
        raise Invalid("Agree where to meet before setting out.")
    if request.method == "provide":
        if t.handoff_item != "food":
            raise Invalid("Choose food for a dependent.")
        access.require_care(w, n, k, request.agreement)
    if (
        not preview
        and request.method == "answer"
        and (
            not (a := w.appeals.get(k))
            or a.source != request.agreement
            or a.item != t.handoff_item
            or t.handoff_units > a.amount
            or not can_answer(w, a, n)
            or n in a.refused
            or n in a.informed
            or not w.at < request.deadline <= a.due
        )
    ):
        raise Invalid("There is no outstanding request.")
    if not preview:
        directions.learn(w, n, encounter=k)
    if t.verb == "work":
        stages = producing(w, t, preview=preview)
    else:
        stages = [collect(w, t, request)]
    last = Task(
        actor=n,
        verb=request.method,
        item=t.handoff_item,
        target=k,
        units=t.handoff_units,
        agreement=request.agreement,
        decision=t.decision,
        routine=t.routine,
    )
    return [*stages, attendance.handoff(w.people[n].site, last)]


def collect(w: World, t: Task, request: Delivery) -> Stop:
    if t.verb == "carry":
        if request.method not in {"carry", "answer"} or t.item != "water" or room(w, t.actor) < t.units:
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
    first = t.model_copy(deep=True, update={"due": 0, "cause": 0})
    return timing.labor(destination, 1, first)


def confirmed(w: World, t: Task) -> bool:
    """A proposal can become obsolete before it starts, including under a standing order."""
    if t.journey or t.travel_to:
        return True
    if t.verb != "answer" and not (t.delivery and t.delivery.method == "answer"):
        return True
    if changed := request_news.check_in(w, t, t.cause):
        t.cause = changed
        return False
    return True


def validate(w: World, t: Task) -> None:
    """The buyer obtains their own goods on agreed terms. No remote check of the recipient."""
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
    if (
        not next_task
        or next_task.actor != t.actor
        or next_task.verb != delivery.method
        or next_task.target != delivery.recipient
        or next_task.agreement != delivery.agreement
        or next_task.item != t.handoff_item
        or next_task.units != t.handoff_units
    ):
        raise Invalid("The delivery terms have changed.")
    if delivery.deadline and w.at + attendance.HANDOFF > delivery.deadline:
        raise Invalid("There is no time left to deliver.")
    if t.verb == "buy" and (not t.quote or t.quote.amount * t.quote.price > delivery.budget):
        raise Invalid("The order exceeds the spending limit.")
    amount = quantity(t)
    if not amount or amount < t.handoff_units and not delivery.partial:
        raise Invalid("The agreed quantity is unavailable.")


def quantity(t: Task) -> int:
    if t.verb == "work":
        b = t.batch
        if (
            not b
            or b.worker != t.actor
            or b.account != t.actor
            or b.payer
            or t.work_for != "private"
            or b.skill != t.item
            or not t.delivery
            or not t.delivery.product
        ):
            raise Invalid("Only the worker's own output can be promised.")
        return min(t.handoff_units, b.outputs.get(t.handoff_item, 0))
    if t.quote:
        return t.quote.amount
    if t.parcel:
        return t.parcel.amount()
    if t.water:
        return t.water.draw
    return 0


def receipt(w: World, t: Task, first: int) -> int:
    """A draw from a jar or an equipment change may precede the actual yield."""
    if t.verb == "work":
        return w.people[t.actor].routine.outcome
    return w.events[first].number


def acquired(j: Journey, t: Task, event: int) -> None:
    """Bind only the units actually acquired. They remain the buyer's until handoff."""
    last = j.stops[1].task
    assert last
    last.units = quantity(t)
    last.collected = event


def reconsider(w: World, t: Task, source: int) -> int:
    """After returning, inspect current need before proposing to hand anything over."""
    if not t.collected or not t.agreement:
        return 0
    if t.verb == "answer":
        return request_news.check_in(w, t, source)
    if t.verb != "provide":
        return 0
    c = access.active(w, t.target)
    if not c or t.actor != c.carer or t.agreement != c.decision:
        return 0
    seen = access.check_in(w, c, cause=source)
    return seen if seen and not c.short else 0
