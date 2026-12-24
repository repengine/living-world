"""What the writer can address and where a carrier can actually deliver."""

from ..domain.presence import asleep, present, together
from ..domain.state import Invalid, World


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
