"""What the writer can address and where a carrier can actually deliver."""

from ..domain.accounts import transfer
from ..domain.presence import at_service, can_work, crossing_time, together, witness
from ..domain.state import DAY, H, Invalid, World
from . import routes


def address(w: World, n: str, k: str) -> str:
    p = w.people[n]
    if not k or k == n or k not in w.people:
        raise Invalid("Choose one recipient.")
    if together(w, n, k):
        return p.town
    if k in p.addresses:
        return p.addresses[k]
    if k == p.former_host and p.former_town:
        return p.former_town
    if town := p.host_directory.get(k):
        return town
    if (
        k in {p.known_partner, p.former_host}
        or k in p.bonds
        or k in p.contacts
        or k in p.parents
        or k in p.known_children
    ):
        return p.town
    raise Invalid("You need an address or a prior contact to send a letter.")


def transit(origin: str, destination: str) -> int:
    """The regular local round takes six hours. Across the pass there is a daily bag."""
    return 6 * H if origin == destination else DAY


def connection(w: World, origin: str, destination: str, posted: int, site: str = "") -> bool:
    """Can a regular carrier reach the desk or a local stop on this round?

    Check the actual paths within the elapsed interval. A round can wait for a link
    to open. It cannot enter on a resident's private permit or borrow a later round.
    """
    if origin not in w.services or destination not in w.services or posted > w.at:
        return False
    start = max(posted, w.at - transit(origin, destination))
    current = w.services[origin]["post"]

    def arrival(town: str, here: str, there: str, at: int) -> int:
        if at <= w.at:
            leg = routes.search(w.ways[town], here, there, at, limit=w.at - at, wait=True)
            if leg:
                return at + leg.seconds
        return w.at + 1

    if origin != destination:
        if w.blocked.get("road", 0) > w.day:
            return False
        depart = arrival(origin, current, w.services[origin]["crossing"], start)
        start = arrival(
            destination,
            w.services[destination]["crossing"],
            w.services[destination]["post"],
            depart + crossing_time(w, origin),
        )
        current = w.services[destination]["post"]
    return start <= w.at and (not site or arrival(destination, current, site, start) <= w.at)


def reachable(w: World, recipient: str, origin: str, destination: str, posted: int) -> bool:
    """An addressed bag goes to one town. A sealed official circular can reach any serving desk."""
    p = w.people[recipient]
    town = destination or p.town
    return witness(w, recipient, town) and connection(w, origin, town, posted, p.site)


def check_desk(w: World, n: str) -> None:
    if not at_service(w, n, "post") or not can_work(w, n):
        raise Invalid("The sorting desk is out of reach.")


def fee(*, answer: bool = False) -> int:
    return 1 + int(answer)


def terms(w: World, n: str, destination: str, *, answer: bool = False) -> dict[str, dict[str, int]]:
    """Reserve each leg before writing. The recipient owes no fee for a paid reply."""
    check_desk(w, n)
    p = w.people[n]
    amount = fee(answer=answer)
    if not destination or p.coins < amount:
        raise Invalid(f"Set aside {amount} for postage at the sorting desk.")
    if destination != p.town and w.blocked.get("road", 0) > w.day:
        raise Invalid("Post across the pass is suspended.")
    return {n: {"coins": amount}}


def pay(w: World, n: str, *, answer: bool = False) -> None:
    transfer(w, n, w.people[n].town + " market", "coins", fee(answer=answer))


def round_day(w: World, origin: str, destination: str) -> int:
    """First nightly call on a return circuit after the carrier could reach the door."""
    delay = transit(origin, destination) if origin == destination else crossing_time(w, origin)
    return (w.at + delay + DAY - 1) // DAY
