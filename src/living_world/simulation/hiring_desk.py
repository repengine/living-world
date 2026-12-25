"""Where business with an employer can be conducted, and who has seen the paper."""

from ..domain.employment import ShiftProposal
from ..domain.presence import at_service, can_address
from ..domain.state import Application, H, Invalid, Post, Task, World
from .mandates import signer

SHIFTS = {"propose paid", "approve shift", "decline shift", "withdraw shift"}
PAPERS = {"apply", "appoint", "reject"} | SHIFTS
DECLARATIONS = {"withdrawal", "quit"}
BUSINESS = PAPERS | DECLARATIONS


def name(w: World, town: str, label: str) -> Post:
    r = next((r for r in w.civic.posts if r.town == town and r.name == label), None)
    if not r:
        raise Invalid("Name a posted position here.")
    return r


def venue(w: World, t: Task) -> str:
    n = t.actor
    town = w.people[n].town
    if t.verb in SHIFTS:
        return "market"
    if t.verb in {"withdrawal", "appoint", "reject"}:
        form = w.civic.applications.get(n if t.verb == "withdrawal" else t.target)
        if not form or not form.known(n) or form.town != town:
            raise Invalid("No current application addressed to you.")
        return form.office
    return name(w, town, t.item).office


def here(w: World, n: str, paper: Application) -> bool:
    p = w.people[n]
    return (p.town, p.site) == (paper.town, paper.site) and at_service(w, n, paper.office)


def authorized(w: World, a: Application) -> bool:
    n = a.recipient
    return (
        here(w, n, a)
        and n not in w.civic.imprisoned
        and signer(
            w, a.town, a.payer == a.town if isinstance(a, ShiftProposal) else a.office == "council"
        )
        == n
    )


def answerable(w: World, n: str, a: Application) -> bool:
    return n == a.recipient and bool(a.received) and authorized(w, a) and can_address(w, n, a.applicant)


def review_due(w: World, a: Application) -> bool:
    """Filing at an empty desk requires a later reading by the signer."""
    first_read = not a.received and authorized(w, a)
    if first_read:
        kind = "shift proposal" if isinstance(a, ShiftProposal) else "application"
        pay = f" at {a.pay} coins" if isinstance(a, ShiftProposal) else ""
        a.received = w.emit(
            a.recipient,
            kind + " read",
            f"{a.recipient} read {a.applicant}’s {kind} for {a.role}{pay}.",
            audience=[a.recipient],
            causes=[a.event],
            until=a.expiry,
            urgent=a.recipient == w.player,
        )
    if first_read or a.reconsider <= w.at:
        a.reconsider = w.at + H
        return True
    return False


def update(w: World, n: str, source: int, why: str) -> None:
    p = w.people[n]
    if p.focus:
        p.focus.next_review = w.day + 1
        p.focus.obstacle = why
    if why:
        from ..domain.ties import remember

        remember(w, n, source, "employment response", why)
