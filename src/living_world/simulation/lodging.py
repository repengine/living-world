"""Ask for accommodation, receive a reply and keep a dated invitation."""

from ..domain.invariants import ADULT, related
from ..domain.presence import together as near
from ..domain.state import DAY, Invalid, World, timestamp
from ..domain.ties import Lodging
from ..domain.ways import Move
from . import housing, postage


def hosts(w: World, n: str) -> list[str]:
    """Possible contacts from this person's experience, never a remote vacancy search."""
    p = w.people[n]
    book = {
        *p.parents,
        p.former_host,
        p.known_partner,
        *p.known_children,
        *p.bonds,
        *p.contacts,
        *p.host_directory,
    }
    book.difference_update({"", n, *p.losses})

    def eligible(k: str) -> bool:
        if p.reputation.get(k, 0) < -10:
            return False
        if near(w, n, k):
            q = w.people[k]
            return q.age >= ADULT and q.home != p.home
        # The sender knows who is in their own care.
        return k not in p.known_children or w.people[k].guardian != n

    return sorted(filter(eligible, book))


def decide(w: World, n: str, h: Lodging, grant: bool) -> None:
    k = h.host
    requester = h.guardian or n
    local = near(w, requester, k)
    if not local and (not h.return_town or w.people[k].town != h.town):
        raise Invalid("The requester is no longer here to hear your response.")
    capacity = housing.adult(w, k) and housing.room(w, h, [n, *h.companions])
    allowed = grant and capacity
    if allowed:
        h.site = w.economy.homes[h.home].site
    h.consent = w.emit(
        k,
        "lodging offer" if allowed else "lodging refused" if capacity else "lodging unavailable",
        f"{k} offers {n} a place at {h.home}."
        if allowed
        else (
            f"{k} declined to host {n}."
            if capacity
            else f"{k} has no available place at {h.home} for {n}."
        ),
        audience=[k, requester] if local else [k],
        causes=[h.source],
        urgent=True,
    )
    h.declined = not allowed
    h.obstacle = (
        "declined" if capacity and not allowed else "" if allowed else "could not offer a place"
    )
    h.posted = 0 if local else w.at
    h.due = 0 if local else postage.round_day(w, h.town, h.return_town)
    if local and h.declined:
        housing.close(w, n, h)


def request(w: World, asker: str, n: str, k: str) -> Move:
    guardian = asker if n != asker else ""
    if (
        not housing.adult(w, asker)
        or not k
        or k not in w.people
        or k in {asker, n}
        or n in w.society.lodging
    ):
        raise Invalid("Ask one host at a time.")
    p = w.people[asker]
    local = near(w, asker, k)
    house = w.economy.homes.get(p.home)
    resident = bool(
        guardian
        and n in w.people
        and w.people[n].home != p.home
        and house
        and k in {house.owner, house.delegate}
    )
    if local:
        q = w.people[k]
        if q.age < ADULT or q.home not in w.economy.homes:
            raise Invalid("A resident adult must consider the request.")
        if k in w.tasks:
            raise Invalid("The intended host is occupied.")
        if resident and p.home != q.home:
            raise Invalid("Ask the person responsible for that home.")
        if not resident and q.home == p.home:
            raise Invalid("Ask a host outside your household.")
    elif not resident and k not in hosts(w, asker):
        raise Invalid("Ask a nearby adult or write to a known correspondent.")
    if guardian and (
        n not in w.people
        or w.people[n].guardian != guardian
        or not near(w, n, guardian)
        or n == w.player
        or not (resident or related(w, k, n) or related(w, k, guardian))
    ):
        raise Invalid("Only a guardian can arrange care with kin for a dependent here.")
    if local:
        home = w.people[k].home
        venue = w.economy.homes[home]
        return Move(
            kind="request",
            guest=n,
            host=k,
            home=home,
            town=venue.town,
            site=venue.site,
            continuing=resident,
        )
    town = house.town if resident and house else postage.address(w, asker, k)
    if p.town != town and w.blocked.get("road", 0) > w.day:
        raise Invalid("No open route to send the request.")
    return Move(kind="request", guest=n, host=k, home="", town=town, site="", continuing=resident)


def ask(w: World, asker: str, move: Move, source: int) -> None:
    n, k = move.guest, move.host
    guardian = asker if asker != n else ""
    remote = move.posted
    p = w.people[asker]
    due = 0
    if remote:
        postage.pay(w, asker, answer=True)
        due = postage.round_day(w, p.town, move.town)
    src = w.emit(
        asker,
        "lodging request",
        f"{asker} asks {k} about shelter for {n}."
        + (f" Sent to {move.town} with return postage." if remote else "")
        + (" The lodging notice lists the host." if k in p.host_directory else ""),
        audience=[asker] if remote else [asker, k],
        changes={"hours": -1, "coins": -postage.fee(answer=True)} if remote else {"hours": -1},
        until=due * DAY,
        causes=[source, p.about_move, p.formation, w.economy.injury.get(asker, 0)],
        urgent=True,
    )
    p.labor -= 1
    children = [] if guardian else [r.name for r in w.people.values() if r.alive and r.guardian == n]
    h = Lodging(
        host=k,
        home=move.home,
        town=move.town,
        request=src,
        return_town=p.town if remote else "",
        source=src,
        guardian=guardian,
        continuing=move.continuing,
        companions=children,
        expires=w.day + 7,
        due=due,
        posted=w.at if remote else 0,
    )
    w.society.lodging[n] = h
    if not remote and k != w.player:
        decide(w, n, h, housing.accepts(w, k, asker))


def deliver(w: World) -> None:
    for n, h in list(w.society.lodging.items()):
        k = h.host
        actor = h.guardian or n
        if h.moving:
            continue
        if w.day >= h.expires or not w.people[actor].alive or not w.people[n].alive:
            evidence = w.emit(
                actor,
                "lodging lapsed",
                f"The request for {n}'s accommodation has lapsed.",
                audience=[actor],
                causes=[h.request or h.source, h.consent if not h.due else 0],
            )
            housing.close(w, n, h, failure=evidence)
            continue
        if not h.due or w.day < h.due:
            continue
        if h.consent:
            if not postage.reachable(w, actor, h.town, h.return_town, h.posted):
                continue
        else:
            if not postage.reachable(w, k, h.return_town, h.town, h.posted):
                continue
            if k != w.player and not housing.adult(w, k):
                continue
            if not h.home:
                h.home = w.people[k].home
        h.due = 0
        if h.consent:
            reply = h.obstacle if h.declined else "offered a bed"
            h.consent = w.emit(
                actor,
                "lodging reply",
                f"Word arrived that {k} {reply} for {n}.",
                channel="letter",
                causes=[h.consent],
                urgent=True,
            )
            if h.declined:
                housing.close(w, n, h)
        else:
            h.source = w.emit(
                k,
                "lodging request",
                f"A letter from {actor} requests a bed for {n}.",
                channel="letter",
                causes=[h.source],
                urgent=True,
            )
            if k != w.player:
                decide(w, n, h, housing.accepts(w, k, actor))


def address_book(w: World, n: str) -> list[str]:
    p = w.people[n]
    if n in w.society.lodging or not p.alive or p.away or n in w.travel:
        return []
    known = [k for k in hosts(w, n) if not near(w, n, k)]
    if not known:
        return []
    return [
        "Addresses for lodging · "
        + ", ".join(f"{k} in {postage.address(w, n, k)}" for k in known)
        + ". "
        + f"Use ‘travel for shelter {known[0]}’ to visit the post. Allow an hour and {postage.fee(answer=True)} coins for the request and reply. A place depends on the host."
    ]


def notes(w: World, n: str) -> list[str]:
    """Correspondents see only their own side until the reply arrives."""
    lines = []
    for guest, h in w.society.lodging.items():
        if (h.guardian or guest) == n:
            if not h.consent or h.due:
                lines.append(f"Asked {h.host} about a place for {guest}. Waiting for word.")
            elif not h.declined:
                people = ", ".join([guest, *h.companions])
                lines.append(
                    f"Places for {people} at {h.home}, {h.site}, {h.town} until {timestamp(h.expires * DAY)}."
                )
        elif h.host == n and (not h.due or h.consent):
            who = h.guardian or guest
            purpose = (
                "a place with their guardian"
                if h.continuing
                else "a change of guardian"
                if h.guardian
                else "lodging"
            )
            if h.consent:
                lines.append(f"You {'declined' if h.declined else 'offered'} lodging for {guest}.")
            else:
                lines.append(
                    f"{who} asks for {purpose} for {guest} at {h.home}. Places requested · {len(h.companions) + 1}."
                )
    return lines


def options(w: World, n: str) -> list[str]:
    p = w.people[n]
    choices = []
    for guest, h in w.society.lodging.items():
        if h.due or h.moving or h.declined:
            continue
        if h.host == n and not h.consent:
            if housing.room(w, h, [guest, *h.companions]):
                choices.append("host " + guest)
            choices.append("decline lodging " + guest)
        elif (h.guardian or guest) == n and h.consent:
            choices.append(f"send {guest} to {h.host}" if h.guardian else "relocate " + h.host)
    house = w.economy.homes.get(p.home)
    if house:
        for guest, q in w.people.items():
            if (
                q.guardian != n
                or q.home == p.home
                or guest in w.society.lodging
                or not near(w, n, guest)
            ):
                continue
            if n in {house.delegate, house.owner}:
                choices.append(f"send {guest} home")
            elif house.delegate:
                choices.append(f"send {guest} to {house.delegate}")
    if p.former_home and n not in w.society.lodging:
        choices.append("return")
    return choices
