"""What the writer can address and where a carrier can actually deliver."""

from ..domain.accounts import transfer
from ..domain.presence import asleep, at_service, can_work, crossing_time, present, together
from ..domain.state import DAY, H, Invalid, World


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


def reachable(w: World, recipient: str, origin: str, destination: str) -> bool:
    """A carrier uses the town on the envelope, even if the recipient moved."""
    p = w.people[recipient]
    return (
        present(w, recipient, destination or p.town)
        and not asleep(w, recipient)
        and (origin == p.town or w.blocked.get("road", 0) <= w.day)
    )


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
    delay = 6 * H if origin == destination else crossing_time(w, origin)
    return (w.at + delay + DAY - 1) // DAY
