"""Ask for accommodation, receive a reply and keep a dated invitation."""

from ..domain.invariants import ADULT, related
from ..domain.presence import together as near
from ..domain.state import DAY, Invalid, World, timestamp
from ..domain.ties import Lodging
from . import accommodation, housing


def hosts(w: World, n: str) -> list[str]:
    """Contacts, kin and the posted innkeepers are possible correspondents."""
    p = w.people[n]
    return sorted(
        (
            k
            for k in dict.fromkeys(
                [
                    *p.parents,
                    p.former_host,
                    p.partner,
                    *p.children,
                    *p.bonds,
                    *p.contacts,
                    *accommodation.directory(w),
                ]
            )
            if k
            and k != n
            and w.people[k].home != p.home
            and w.people[k].age >= ADULT
            and p.reputation.get(k, 0) >= -10
        ),
        key=lambda k: (
            w.people[k].town == p.town,
            k not in p.contacts and k not in p.bonds,
            -p.reputation.get(k, 0),
            k,
        ),
    )


def decide(w: World, n: str, h: Lodging, grant: bool) -> None:
    k = h.host
    requester = h.guardian or n
    local = near(w, requester, k)
    capacity = housing.room(w, h, [n, *h.companions])
    allowed = grant and capacity and housing.adult(w, k)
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
    h.due = 0 if local else w.day + 1
    if local and h.declined:
        housing.close(w, n, h)


def request(w: World, n: str, k: str, guardian: str = "") -> bool:
    asker = guardian or n
    if (
        not housing.adult(w, asker)
        or not k
        or k not in w.people
        or k in {asker, n}
        or n in w.society.lodging
    ):
        raise Invalid("Ask one host at a time.")
    q = w.people[k]
    p = w.people[asker]
    resident = guardian and p.home == q.home and n in w.people and w.people[n].home != p.home
    if resident:
        if p.home not in w.economy.homes or k not in {
            w.economy.homes[p.home].owner,
            w.economy.homes[p.home].delegate,
        }:
            raise Invalid("Ask the person responsible for that home.")
    elif q.home == p.home or (not near(w, asker, k) and k not in hosts(w, asker)):
        raise Invalid("Ask a nearby adult or write to a known correspondent.")
    if q.home not in w.economy.homes or not q.alive or q.away or q.age < ADULT or k in w.travel:
        raise Invalid("A living adult must be available to consider the request.")
    if guardian and (
        n not in w.people
        or w.people[n].guardian != guardian
        or not near(w, n, guardian)
        or n == w.player
        or not (resident or related(w, k, n) or related(w, k, guardian))
    ):
        raise Invalid("Only a guardian can arrange care with kin for a dependent here.")
    if p.town != q.town and w.blocked.get("road", 0) > w.day:
        raise Invalid("No open route to send the request.")
    return not near(w, asker, k)


def ask(w: World, n: str, k: str, guardian: str = "", source: int = 0) -> None:
    remote = request(w, n, k, guardian)
    asker = guardian or n
    q = w.people[k]
    p = w.people[asker]
    src = w.emit(
        asker,
        "lodging request",
        f"{asker} asks {k} about shelter for {n}."
        + (" The lodging notice lists the host." if k in accommodation.directory(w) else ""),
        audience=[asker] if remote else [asker, k],
        causes=[source, p.about_move, p.formation, w.economy.injury.get(asker, 0)],
        urgent=True,
    )
    p.labor -= 1
    children = (
        []
        if guardian
        else [r.name for r in w.people.values() if r.alive and r.guardian == n and near(w, n, r.name)]
    )
    h = Lodging(
        host=k,
        home=q.home,
        town=w.economy.homes[q.home].town,
        source=src,
        guardian=guardian,
        continuing=bool(guardian and p.home == q.home),
        companions=children,
        expires=w.day + 7,
        due=w.day + 1 if remote else 0,
    )
    w.society.lodging[n] = h
    if not remote and k != w.player:
        if not housing.adult(w, k):
            h.due = w.day + 1
        else:
            decide(w, n, h, housing.accepts(w, k, asker))


def deliver(w: World) -> None:
    for n, h in list(w.society.lodging.items()):
        k = h.host
        actor = h.guardian or n
        if h.moving:
            continue
        if w.day >= h.expires or not w.people[actor].alive or not w.people[n].alive:
            w.emit(
                actor,
                "lodging lapsed",
                f"The request for {n}'s accommodation has lapsed.",
                causes=[h.source, h.consent],
            )
            housing.close(w, n, h)
            continue
        if (
            not h.due
            or w.day < h.due
            or (w.people[actor].town != h.town and w.blocked.get("road", 0) > w.day)
        ):
            continue
        recipient = actor if h.consent else k
        if not h.consent and k != w.player and not housing.adult(w, k):
            continue
        if not w.people[recipient].alive or w.people[recipient].away or recipient in w.travel:
            continue
        h.due = 0
        if h.consent:
            reply = h.obstacle if h.declined else "offered a bed"
            h.consent = w.emit(
                actor,
                "lodging reply",
                f"Word arrived that {k} {reply} for {n}.",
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
                causes=[h.source],
                urgent=True,
            )
            if k != w.player:
                decide(w, n, h, housing.accepts(w, k, actor))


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
