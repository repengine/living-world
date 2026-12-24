"""Personal offers to collect drinking water and the order of competing claims."""

from dataclasses import dataclass, field

from ..domain.accounts import free_jar, room
from ..domain.accounts import free_water as available
from ..domain.presence import at_home as inside
from ..domain.presence import at_service, can_address, can_work, together
from ..domain.resources import JAR
from ..domain.state import DAY, H, Invalid, Stop, Task, World
from . import attendance, directions, itineraries, journeys, support, surveys, timing, visits
from .needs import drink_value
from .proposals import Submit
from .sources import priority, rotating, stored


def able(w: World, n: str) -> bool:
    return n not in w.suspended and can_work(w, n) and w.manages_needs(n)


@dataclass
class Trip:
    actor: str
    clients: dict[str, int] = field(default_factory=dict)
    choices: list[int] = field(default_factory=list)
    held: bool = False

    def task(self, *, cause: int = 0) -> Task:
        return Task(
            actor=self.actor,
            verb="fetch",
            item="water",
            routine=True,
            proof="jar" if self.held else "",
            clients=self.clients.copy(),
            cause=cause,
            decision=self.choices[-1] if self.choices else 0,
        )

    def stops(self, w: World, t: Task) -> list[Stop]:
        """If another person is waiting, return to the meeting before going home."""
        other = sorted(self.clients.keys() - {self.actor})
        draw = timing.labor("water", 1, t)
        if self.actor in self.clients:
            draw.seeks = "drink"
        stops = [draw]
        if other:
            t.proof = "bring"
            stops.append(
                attendance.handoff(
                    w.people[self.actor].site, t.model_copy(update={"proof": "jar"}), *other
                )
            )
        stops.append(itineraries.home(w, self.actor))
        return stops

    def begin(self, w: World, queue: int, *, ahead: bool, submit: Submit) -> str:
        k = self.actor
        evidence = []
        if ahead and not self.held and not at_service(w, k, "water"):
            directions.learn(w, k)
            observation = surveys.current_service(w, k, "water")
            if observation:
                evidence.append(observation.source)
                if observation.rationed:
                    w.emit(
                        k,
                        "queue deferred",
                        f"{k} decided to wait after seeing the shortage.",
                        audience=[k],
                        causes=[queue, *self.choices, *evidence],
                    )
                    return "waiting for the ordinary round"
        source = w.emit(
            k,
            "water plan",
            f"{k} plans to supply {len(self.clients)} drinks.",
            audience=[k],
            causes=[queue, *self.choices, *evidence],
        )
        t = self.task(cause=source)
        if self.held or at_service(w, k, "water"):
            submit(w, t)
            return ""
        others = self.clients.keys() - {k}
        return journeys.consider(
            w,
            k,
            "fetch drinking water",
            self.stops(w, t),
            decision=source,
            household=True,
            due=attendance.free_until(w, k, (w.day + 1) * DAY),
            value=drink_value(w, k) + int(bool(others)) * w.people[k].traits.get("loyalty", 50) // 5,
            reason="People here are waiting for me." if others else "I need a drink.",
            submit=submit,
        )


def obstacle(w: World, k: str, n: str, trip: Trip) -> str:
    """A reason for absence is different from what a prospective helper values."""
    p = w.people[k]
    if k == w.player:
        return "under player control"
    if not together(w, k, n):
        return "absent"
    if k in w.tasks or k in w.suspended:
        return "occupied"
    if p.age < 12 or p.health <= 15 or k in w.civic.imprisoned or not can_address(w, k, n):
        return "unavailable"
    if not trip.held and not p.labor:
        return "exhausted"
    capacity = free_jar(w, k) if trip.held else JAR if at_service(w, k, "water") else room(w, k)
    if capacity <= len(trip.clients):
        return "jar full"
    return ""


def invite(w: World, n: str, trip: Trip, members: list[str]) -> tuple[int, str]:
    """Check the outward and return legs, including reaching an earlier commitment."""
    k = trip.actor
    if why := obstacle(w, k, n, trip):
        return 0, why
    seconds = attendance.HANDOFF if trip.held else H
    effort = int(not trip.held)
    prior: tuple[int, ...] = ()
    if effort and not at_service(w, k, "water"):
        proposed = Trip(k, {**trip.clients, n: 0})
        try:
            plan = itineraries.prospect(w, k, proposed.stops(w, proposed.task()), due=(w.day + 1) * DAY)
        except Invalid as exc:
            return 0, str(exc)
        seconds = plan.duration
        effort = max(1, plan.effort)
        prior = plan.sources

    if not support.available(w, k, n, seconds, effort):
        return 0, "not enough time"
    q = w.people[k]
    tie = q.bonds.get(n)
    if (
        not support.supervisor(w, k, n)
        and not (k in members and w.economy.donate.get(k))
        and (not tie or tie.trust + tie.affection <= tie.resentment)
    ):
        w.emit(
            k,
            "water decision",
            f"{k} kept their time for their own household.",
            audience=[],
            counterparty=n,
            choice="decline",
            causes=list(prior),
        )
        return 0, "declined"
    choice = support.decide(
        w,
        k,
        n,
        "water decision",
        "bring water",
        seconds=seconds,
        effort=effort,
        urgent=bool(w.people[n].thirst),
        causes=prior,
        needed=1,
    )
    return choice, "" if choice else "declined"


def arrange(
    w: World,
    n: str,
    position: int,
    members: list[str],
    planned: dict[str, Trip],
    tried: set[str],
    *,
    draw: bool,
) -> Trip | None:
    """A resident can ask another helper if the first is unable or unwilling."""
    p = w.people[n]
    e = w.economy
    if draw and n not in tried and able(w, n) and (not planned.get(n) or len(planned[n].clients) < JAR):
        tried.add(n)
        planned.setdefault(n, Trip(n)).clients[n] = position
        return planned[n]
    blocks = e.water_obstacles.setdefault(n, [])
    if draw and not p.labor and p.health > 15 and p.age >= 12:
        blocks.append("exhausted before collection")
    if draw and n in w.tasks:
        blocks.append("occupied during collection")
    declined = False
    for k in dict.fromkeys([p.guardian, *p.parents, *members, *p.bonds]):
        if not k or k == n or k not in w.people or k in tried:
            continue
        tried.add(k)
        trip = planned.get(k) or Trip(k, held=free_jar(w, k) > int(not e.drink_credit.get(k)))
        if not draw and not trip.held:
            continue
        choice, why = invite(w, n, trip, members)
        if choice:
            trip.choices.append(choice)
            trip.clients[n] = position
            planned[k] = trip
            return trip
        if why == "declined":
            declined = True
        elif k == p.guardian:
            blocks.append("guardian " + why)
    if declined or draw:
        e.water_limits[n] = "no willing carrier" if declined else "no able carrier"
    elif at_service(w, n, "water") and not available(w, w.people[n].town):
        e.water_limits[n] = "empty source"
    visits.defer(w, n, "drink")
    return None


def pending(w: World) -> set[str]:
    committed = {n for t in w.tasks.values() if t.verb == "fetch" for n in t.clients}
    # An announced return is known to the people who heard it. An unseen
    # intention alone provides no reason to put off seeking another drink.
    committed.update(
        q.person for q in w.revisit if q.topic == "drink" and q.waiting_for and q.due > w.at
    )
    return committed


def received(w: World, t: Task, *, submit: Submit) -> None:
    """New access after a missed round is a chance to drink, not evidence of intake."""
    if not t.water or t.water.household or t.actor == t.water.recipient:
        return
    k = t.water.recipient
    if not attendance.timely_drink(w, k, w.at):
        return
    personal(w, k, cause=w.economy.aid_source.get(k, 0), submit=submit)


def personal(w: World, n: str, *, cause: int = 0, submit: Submit) -> None:
    p = w.people[n]
    if (
        not w.manages_needs(n)
        or not stored(w, n)
        or w.economy.drink_credit.get(n)
        or n in w.tasks
        or n in w.travel
        or n in w.suspended
        or n in w.civic.imprisoned
        or not p.alive
        or p.away
    ):
        return

    submit(w, Task(actor=n, verb="drink", item="water", routine=True, cause=cause))


def line(w: World, town: str, names: list[str], *, submit: Submit) -> list[str]:
    e = w.economy
    mark = e.water_line.get(town, 0)
    booked = pending(w)
    order = sorted(names, key=lambda n: (w.people[n].claim_order <= mark, w.people[n].claim_order))
    queue = [
        n
        for n in order
        if n not in booked
        and not e.drink_credit.get(n)
        and n not in w.travel
        and w.people[n].alive
        and not w.people[n].away
    ]
    for n in queue:
        personal(w, n, submit=submit)
    result = []
    for n in queue:
        if n in w.tasks and w.tasks[n].verb == "drink":
            continue
        if not w.manages_needs(n):
            e.water_limits[n] = "no collection order"
        elif stored(w, n):
            e.water_limits[n] = "unable to drink from storage"
            visits.defer(w, n, "drink")
        else:
            result.append(n)
    return result


def spare_places(w: World, planned: dict[str, Trip], order: list[str]) -> None:
    """An extra place offers no right to preempt the next claimant."""
    booked = pending(w)
    for k, trip in planned.items():
        if k in order or k in booked or w.economy.drink_credit.get(k) or stored(w, k) or trip.held:
            continue
        capacity = JAR if at_service(w, k, "water") else room(w, k)
        if len(trip.clients) < capacity:
            trip.clients[k] = len(order) + w.people[k].claim_order


def distribute(
    w: World,
    town: str,
    names: list[str],
    groups: dict[str, list[str]],
    *,
    submit: Submit,
    spare: bool = False,
    ahead: bool = False,
    missed: dict[str, str] | None = None,
) -> None:
    """A place in line is no guarantee that someone agrees or that the water holds out."""
    queue = line(w, town, names, submit=submit)
    can_share = any(w.economy.jar.values())
    remaining = {n: i for i, n in enumerate(queue)}
    tried = {n: {missed[n]} if missed and n in missed else set[str]() for n in queue}
    while remaining:
        planned: dict[str, Trip] = {}
        left = 0 if ahead and rotating(w, town) else available(w, town)
        for n, i in remaining.items():
            local = at_service(w, n, "water")
            draw = not local or left > 0
            if not draw and not can_share:
                if local and not left and not available(w, town):
                    w.economy.water_limits[n] = "empty source"
                continue
            trip = arrange(w, n, i, groups.get(w.people[n].home, []), planned, tried[n], draw=draw)
            if local and trip and not trip.held:
                left -= 1
        if not planned:
            break
        if spare:
            spare_places(w, planned, names)
        event = w.emit(
            "",
            "water queue",
            f"{len(planned)} proposed trips for drinking water in {town}.",
            town=town,
            audience=[],
            until=w.at + H,
            causes=[priority(w, town)],
            changes={"trips": len(planned), "claims": sum(len(t.clients) for t in planned.values())},
        )
        remaining = {}
        for trip in planned.values():
            why = trip.begin(w, event, ahead=ahead, submit=submit)
            if not why:
                continue
            for n, index in trip.clients.items():
                e = w.economy
                e.water_limits[n] = why
                if n != trip.actor:
                    e.water_obstacles.setdefault(n, []).append("carrier " + why)
                    remaining[n] = index
        # No candidate gets asked twice in the same round. A later visit
        # can change what the household has reason to believe or offer.


def morning(w: World, names: list[str]) -> list[str]:
    """With enough water for everyone, anticipate a busy day from the household's own duties."""
    early = set()
    for n in names:
        p = w.people[n]
        if (
            stored(w, n)
            or p.thirst
            or (p.age >= 12 and (0 < p.labor <= 5 or p.recover_until > w.day or p.sick_until > w.day))
        ):
            early.add(n)
        if p.guardian and (p.age < 6 or p.thirst or p.sick_until > w.day):
            early.add(n)
            if p.guardian != w.player and can_address(w, n, p.guardian):
                early.add(p.guardian)
            for parent in p.parents:
                if (
                    parent != w.player
                    and can_address(w, n, parent)
                    and n in w.people[parent].known_children
                    and w.people[parent].home == p.home
                ):
                    early.add(parent)
        if p.care_day == w.day and p.care_hours:
            early.add(n)
    return [n for n in names if n in early]


def before_work(w: World, town: str, names: list[str], *, submit: Submit) -> None:
    """An occupied carer can reconsider when free. Never jump a queue for scarce water."""
    e = w.economy
    affected = [
        n
        for n in names
        if not e.drink_credit.get(n)
        and e.water_limits.get(n) in {"no able carrier", "no willing carrier", "carrier unavailable"}
    ]
    retry(w, town, names, affected, submit=submit)


def retry(
    w: World,
    town: str,
    names: list[str],
    affected: list[str],
    *,
    submit: Submit,
    missed: dict[str, str] | None = None,
) -> None:
    """Reopen the household round without bypassing those waiting for scarce water."""
    if not affected:
        return
    ahead = w.at % DAY < timing.DRINKS[-1] * H
    groups: dict[str, list[str]] = {}
    for n in names:
        if home := inside(w, n):
            groups.setdefault(home, []).append(n)
    # Someone with a free hour now can choose water ahead of another paid shift.
    distribute(w, town, affected, groups, submit=submit, ahead=ahead, missed=missed)


def rounds(w: World, early: bool, *, submit: Submit) -> None:
    places: dict[str, list[str]] = {t: [] for t in w.towns}
    groups: dict[str, list[str]] = {}
    for n in w.living():
        if n in w.travel:
            continue
        p = w.people[n]
        places[p.town].append(n)
        if home := inside(w, n):
            groups.setdefault(home, []).append(n)
    for town, names in places.items():
        ahead = early and not priority(w, town)
        if ahead:
            names = morning(w, names)
        if names:
            distribute(w, town, names, groups, submit=submit, spare=ahead, ahead=ahead)
