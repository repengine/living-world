"""Binding and completion of residence changes and passage outside the region."""

from ..domain.state import DAY, YEAR, H, Invalid, Task, World
from ..domain.ties import Lodging
from ..domain.ways import Party
from . import housing, lodging, parties, passage
from .biography import milestone


def admit(w: World, t: Task) -> None:
    """Record all admissions together, only after the last walk to the agreed home."""
    t.require_completion(w)
    group = parties.admission(w, t)
    terms = group.invitation
    assert terms
    seat = w.society.lodging[terms.guest]
    if seat.guardian:
        ward = w.people[terms.guest]
        ward.guardian = seat.host
        if seat.host not in ward.raised_by:
            ward.raised_by.append(seat.host)
    housing.release(w, group)
    for k in group.guests:
        housing.change_home(w, k, seat.home, cause=terms.consent.get(k, group.source))


def _departure(w: World, n: str, h: Lodging, companion: str = "") -> Party:

    group = parties.household(w, n, h, companion)
    terms = group.invitation
    assert terms
    leader = group.leader
    remote = w.people[leader].town != h.town
    if remote:
        for k in group.members:
            passage.check(w, k, h.town, departure=False)
    for k in terms.consent:
        w.society.lodging[k].moving = True
    for k in group.guests:
        w.people[k].seeking_home = h.town
    w.people[leader].labor -= 1
    w.emit(
        leader,
        "migration",
        f"{', '.join(group.members)} prepared to travel to {h.home} in {h.town}.",
        audience=group.members,
        causes=list(terms.consent.values()),
        changes={"travelers": len(group.members)},
    )
    return group


MOVES = {"relocate", "shelter", "send", "evacuate", "migrate", "leave", "return"}


VERBS = MOVES | {"host", "admit"}


def check_departure(w: World, t: Task) -> None:
    n = t.actor
    p = w.people[n]
    if not housing.adult(w, n) or p.danger_since >= 0:
        raise Invalid("Cannot relocate now")
    if any(q.alive and q.guardian == n for q in w.people.values()):
        raise Invalid("Arrange care and beds for dependents before departure.")
    if t.verb == "leave":
        if not 1 <= t.units <= YEAR or p.pregnancy or w.blocked.get("outside", 0) > w.day:
            raise Invalid("Arrange care and an open route before departure")
        if not passage.packed(w, n):
            raise Invalid("Pack a meal and no more than twelve units before leaving.")
    elif t.verb == "migrate":
        home = t.item or n + "'s lodging in " + p.town
        existing = w.economy.homes.get(home)
        if (
            home == p.home
            or existing
            and (
                existing.town != p.town
                or housing.residents(w, home) >= existing.capacity
                or n not in {existing.owner, existing.delegate}
                or ((roof := w.economy.assets.get(home + " roof")) and not roof.condition)
            )
            or not existing
            and t.item
        ):
            raise Invalid("No right or room to join that household")


def preparation(w: World, t: Task, *, starting: bool = False) -> int:
    """Bind the people, right to a bed and stores for the exact move proposed."""
    n, verb = t.actor, t.verb
    p = w.people[n]
    if verb in {"leave", "migrate"}:
        check_departure(w, t)
    member = t.item if verb == "send" else n
    bed = w.society.lodging.get(member)
    escort = t.target if verb == "evacuate" else ""
    party = [n]
    supplies: dict[str, dict[str, int]] = {}
    consent = 0
    destination = ""
    if verb in {"shelter", "send", "evacuate", "relocate"}:
        if verb == "shelter" or (not bed and not escort):
            lodging.request(w, member, t.target, n if member != n else "")
            destination = w.people[t.target].home
        else:
            if not bed or (not escort and bed.host != t.target) or (bed.guardian or member) != n:
                raise Invalid("Check the host's acceptance and the travel party.")
            group = parties.household(w, member, bed, escort)
            party = group.members
            consent = bed.consent
            destination = bed.home
            if p.town != bed.town:
                from .passage import packed

                if w.blocked.get("road", 0) > w.day:
                    raise Invalid("The road is closed.")
                if not all(packed(w, k) for k in party):
                    raise Invalid("Each traveler needs a meal and a portable load.")
                supplies = {person: {"food": 1} for person in party}
    elif verb == "leave":
        destination = w.services[p.town]["landing"]
        supplies[n] = {"food": 1}
    elif verb == "migrate":
        destination = t.item or n + "'s lodging in " + p.town
        if not t.item and destination not in w.economy.homes:
            supplies[n] = {"coins": 4}
    elif verb == "return" and p.away:
        if w.blocked.get("outside", 0) > w.day:
            raise Invalid("No open way back")
        consent = p.formation
        destination = w.services[p.town]["landing"]
    elif verb == "return" and not p.away:
        destination = p.former_home
        if destination in w.economy.homes and w.economy.homes[destination].town != p.town:
            supplies[n] = {"food": 1}
    if starting:
        if t.agreement and t.agreement != consent:
            raise Invalid("The original travel arrangement has changed.")
        t.effort = int(not p.away)
        t.proof = destination
        t.agreement = consent
        for k in party[1:]:
            t.involve(k, working=k == escort)
        t.holds = supplies
    elif (t.proof, t.agreement, t.participants, t.holds) != (destination, consent, party[1:], supplies):
        raise Invalid("The destination, party, supplies or permission changed.")
    if verb == "return" and p.away and w.at < p.return_at:
        return min(H, p.return_at - w.at)
    return H


def complete(w: World, t: Task) -> Party | None:
    """A reply is immediate. Packing or asking takes the quoted time."""
    t.require_completion(w)
    n, verb, item, target, days = t.actor, t.verb, t.item, t.target, t.units
    p = w.people[n]
    if verb == "admit":
        admit(w, t)
        return None
    if verb == "host":
        h = w.society.lodging.get(target)
        if not h or h.host != n or h.due or h.consent or not housing.room(w, h, 1 + len(h.companions)):
            raise Invalid("There must be room and a pending request from this guest.")
        lodging.decide(w, target, h, True)
        return None
    if verb not in MOVES:
        raise Invalid("Choose a change of residence.")
    if verb in {"shelter", "send", "evacuate", "relocate"}:
        member = item if verb == "send" else n
        bed = w.society.lodging.get(member)
        if not bed:
            lodging.ask(w, member, target, n if member != n else "")
            return None
        return _departure(w, member, bed, target if verb == "evacuate" else "")
    if verb == "return" and not p.away:
        if p.former_home not in w.economy.homes or not housing.adult(w, n):
            raise Invalid("There is no earlier home you can return to.")
        former = w.economy.homes[p.former_home]
        if former.owner == n or former.delegate == n:
            if p.name in w.society.lodging or housing.residents(w, p.former_home) >= former.capacity:
                raise Invalid("No vacant place in that home.")
            src = w.emit(n, "return plan", f"{n} returns to a home they still hold at {p.former_home}.")
            w.society.lodging[n] = Lodging(
                host=n,
                home=p.former_home,
                town=former.town,
                site=former.site,
                source=src,
                consent=src,
                expires=w.day + 7,
            )
            try:
                return _departure(w, n, w.society.lodging[n])
            except Invalid:
                w.society.lodging.pop(n, None)
                raise
        elif former.delegate:
            offer = w.society.lodging.get(n)
            if offer:
                if offer.host != former.delegate or offer.home != p.former_home or offer.guardian:
                    raise Invalid("Name the host who offered you a bed.")
                return _departure(w, n, offer)
            lodging.ask(w, n, former.delegate)
        else:
            raise Invalid("No one can offer lodging there.")
        return None
    if verb == "return":
        if w.blocked.get("outside", 0) > w.day:
            raise Invalid("No open way back")
        _arrival(w, n)
        return None
    if verb == "leave":
        from .sources import depart

        depart(w, n)
        p.labor = 0
        p.away = True
        p.return_at = w.at + days * DAY
        p.formation = milestone(
            w,
            n,
            "departure",
            f"{n} left for {days} days outside the region. Conditions beyond the border are unknown.",
            causes=[p.formation],
        )
        w.society.departures += 1
        return None
    home = t.proof
    existing = w.economy.homes.get(home)
    if not existing:
        from ..domain.accounts import transfer

        transfer(w, n, p.town, "coins", 4)
        p.formation = w.emit(
            n,
            "lodging fee",
            f"{n} rents an empty room in {p.town}.",
            causes=[p.formation],
            changes={"coins": -4},
        )
    p.labor -= 1
    housing.change_home(w, n, home, cause=p.formation)

    return None


def _arrival(w: World, n: str) -> None:
    p = w.people[n]
    p.away = False
    p.return_at = 0
    p.site = w.services[p.town]["landing"]
    p.formation = milestone(
        w,
        n,
        "return",
        f"{n} reached {p.site} in {p.town} from outside. Conditions away were unobserved.",
        causes=[p.formation],
    )
    w.society.arrivals += 1


def returns(w: World) -> None:
    """A journey agreed at departure ends on its own clock, after any closure."""
    if w.blocked.get("outside", 0) > w.day:
        return
    for n, p in w.people.items():
        if p.return_at and p.away and p.alive and n not in w.tasks and w.at >= p.return_at:
            if n in w.suspended and w.suspended[n].verb == "return":
                from .occupation import stop

                stop(w, n, paused=True, reason="The scheduled passage has arrived.")
            _arrival(w, n)
