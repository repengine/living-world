"""Binding and completion of residence changes and passage outside the region."""

from ..domain.state import DAY, YEAR, H, Invalid, Task, World
from ..domain.ties import Lodging
from ..domain.ways import Move, Party
from . import accommodation, housing, lodging, parties, passage
from .biography import milestone


def admit(w: World, t: Task) -> None:
    """Record all admissions together, only after the last walk to the agreed home."""
    t.require_completion(w)
    group = parties.admission(w, t)
    terms = group.invitation
    assert terms
    seat = w.society.lodging[terms.guest]
    if seat.guardian and not seat.continuing:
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
        passage.require_pack(w, n)
    elif t.verb == "migrate":
        home = t.item or n + "'s lodging in " + p.town
        existing = w.economy.homes.get(home)
        if (
            home == p.home
            or existing
            and (
                existing.town != p.town
                or not accommodation.vacant(w, home, [n])
                or n not in {existing.owner, existing.delegate}
            )
            or not existing
            and t.item
        ):
            raise Invalid("No right or room to join that household")


def _request(w: World, n: str, guest: str, host: str) -> Move:
    lodging.request(w, guest, host, n if guest != n else "")
    home = w.people[host].home
    address = w.economy.homes[home]
    return Move(
        kind="request",
        guest=guest,
        host=host,
        home=home,
        town=address.town,
        site=address.site,
        continuing=guest != n and w.people[n].home == home,
    )


def _invited(w: World, n: str, guest: str, host: str, escort: str = "") -> Move:
    bed = w.society.lodging.get(guest)
    if not bed or bed.host != host or (bed.guardian or guest) != n:
        raise Invalid("Check the host's acceptance and the travel party.")
    party = parties.household(w, guest, bed, escort)
    return Move(
        kind="invited",
        guest=guest,
        host=host,
        home=bed.home,
        town=bed.town,
        site=bed.site,
        party=party,
        continuing=bed.continuing,
    )


def _return(w: World, n: str) -> Move:
    p = w.people[n]
    home = p.former_home
    former = w.economy.homes.get(home)
    if not former or home == p.home or not housing.adult(w, n):
        raise Invalid("There is no earlier home you can return to.")
    if n in w.society.lodging:
        if w.society.lodging[n].home != home:
            raise Invalid("Name the host who offered you a bed.")
        return _invited(w, n, n, w.society.lodging[n].host)
    if n in {former.owner, former.delegate}:
        if not accommodation.vacant(w, home, [n]):
            raise Invalid("No vacant place in that home.")
        if any(q.alive and q.guardian == n for q in w.people.values()):
            raise Invalid("Arrange accommodation for remaining dependents first.")
        return Move(kind="return", guest=n, home=home, host=n, town=former.town, site=former.site)
    if not p.former_host or former.delegate != p.former_host or w.people[p.former_host].home != home:
        raise Invalid("The last known host can no longer offer that place.")
    return _request(w, n, n, p.former_host)


def _terms(w: World, t: Task) -> Move:
    n, verb = t.actor, t.verb
    p = w.people[n]
    if verb in {"leave", "migrate"}:
        check_departure(w, t)
    if verb == "leave" or (verb == "return" and p.away):
        if w.blocked.get("outside", 0) > w.day:
            raise Invalid("No open way back")
        return Move(
            kind="outside" if verb == "leave" else "arrival",
            guest=n,
            home=p.home,
            town=p.town,
            site=w.services[p.town]["landing"],
        )
    if verb == "return":
        return _return(w, n)
    if verb == "migrate":
        home = t.item or n + "'s lodging in " + p.town
        old = w.economy.homes.get(home)
        return Move(
            kind="title" if old else "rental",
            guest=n,
            home=home,
            host=n,
            town=p.town,
            site=old.site if old else w.services[p.town]["rooms"],
        )
    guest = t.item if verb == "send" else n
    bed = w.society.lodging.get(guest)
    if verb == "send" and not bed and n == t.target:
        return housing.admission(w, n, guest)
    if verb == "shelter" or not bed and verb != "evacuate":
        return _request(w, n, guest, t.target)
    if verb == "evacuate":
        return _invited(w, n, n, bed.host if bed else "", t.target)
    return _invited(w, n, guest, t.target)


def preparation(w: World, t: Task, *, starting: bool = False) -> int:
    """Bind the visit, its authority and every traveler before spending the time."""
    n = t.actor
    p = w.people[n]
    move = _terms(w, t)
    members = move.party.members if move.party else [n]
    if move.kind == "ward":
        members.append(move.guest)
    consent = move.party.source if move.party else p.formation if move.kind == "arrival" else 0
    supplies: dict[str, dict[str, int]] = {}
    if move.kind == "outside":
        supplies[n] = {"food": 1}
    elif move.kind == "rental":
        supplies[n] = {"coins": 4}
    elif move.kind in {"return", "invited"} and p.town != move.town:
        if w.blocked.get("road", 0) > w.day:
            raise Invalid("The road is closed.")
        if not all(passage.packed(w, k) for k in members):
            raise Invalid("Each traveler needs a meal and a portable load.")
        supplies = {k: {"food": 1} for k in members}
    if starting:
        if t.agreement and t.agreement != consent:
            raise Invalid("The original travel arrangement has changed.")
        t.effort = int(not p.away)
        t.move = move
        t.agreement = consent
        for k in members[1:]:
            t.involve(k, working=t.verb == "evacuate" and k == t.target)
        t.holds = supplies
    elif (t.move, t.agreement, t.participants, t.holds) != (move, consent, members[1:], supplies):
        raise Invalid("The destination, party, supplies or permission changed.")
    if move.kind == "arrival" and w.at < p.return_at:
        return min(H, p.return_at - w.at)
    return H


def _retained(w: World, n: str, move: Move) -> Lodging:
    """Create the travel document from the right confirmed at completion."""
    ward = move.kind == "ward"
    label = (
        f"{n} will accompany {move.guest} to {move.home}."
        if ward
        else f"{n} returns to a home they still hold at {move.home}."
    )
    src = w.emit(n, "return plan", label, audience=[n, move.guest])
    ticket = w.society.lodging[move.guest] = Lodging(
        host=n,
        home=move.home,
        town=move.town,
        site=move.site,
        source=src,
        consent=src,
        expires=w.day + 7,
        guardian=n if ward else "",
        continuing=ward,
    )
    return ticket


def complete(w: World, t: Task) -> Party | None:
    """A reply is immediate. Packing or asking takes the quoted time."""
    t.require_completion(w)
    n, verb, target, days = t.actor, t.verb, t.target, t.units
    p = w.people[n]
    if verb == "admit":
        admit(w, t)
        return None
    if verb == "host":
        h = w.society.lodging.get(target)
        if (
            not h
            or h.host != n
            or h.due
            or h.consent
            or t.item not in {"", "decline"}
            or not t.item
            and not housing.room(w, h, [target, *h.companions])
        ):
            raise Invalid("There must be room and a pending request from this guest.")
        lodging.decide(w, target, h, not t.item)
        return None
    move = t.move
    if verb not in MOVES or not move:
        raise Invalid("Choose a change of residence.")
    if move.kind == "request":
        lodging.ask(w, move.guest, move.host, n if n != move.guest else "")
        return None
    if move.kind == "invited":
        return _departure(
            w, move.guest, w.society.lodging[move.guest], target if verb == "evacuate" else ""
        )
    if move.kind in {"return", "ward"}:
        ticket = _retained(w, n, move)
        try:
            return _departure(w, move.guest, ticket)
        except Invalid:
            w.society.lodging.pop(move.guest)
            raise
    if move.kind == "arrival":
        _arrival(w, n)
        return None
    if verb == "leave":
        from ..domain.accounts import transfer

        # The booked passage takes the reserved ration out of the region.
        # We cannot witness an intake beyond the border.
        transfer(w, n, "outside", "food", 1)
        w.emit(
            n, "travel stores", f"{n} took one packed portion out of the region.", changes={"food": -1}
        )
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
    home = move.home
    if move.kind == "rental":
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
