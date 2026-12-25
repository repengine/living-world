"""Access to public postings and the papers kept at an office."""

from ..domain.presence import at_service, witness
from ..domain.state import Hearing, World


def market_board(w: World, n: str) -> bool:
    """Routine trade terms are posted at both ends of the local delivery route."""
    return at_service(w, n, "market") or at_service(w, n, "landing")


def at_office(w: World, n: str, town: str) -> bool:
    return w.people[n].town == town and at_service(w, n, "council")


def hearing_known(w: World, n: str, case: Hearing) -> bool:
    """The initial audience and later readers know the filing, not the future result."""
    return n in case.informed or at_office(w, n, case.town)


def visit(w: World, n: str, source: int) -> None:
    """Read active public postings at arrival. Private books still require inspection."""
    if not at_service(w, n, "council"):
        return
    for case in w.civic.hearings:
        if case.town != w.people[n].town or n in case.informed or case.due < w.at:
            continue
        case.informed[n] = w.emit(
            n,
            "posting",
            f"{n} read {case.person}'s request for a hearing about {case.subject}.",
            causes=[source, case.source],
            channel="notice",
            until=case.due,
        )


def accessible(w: World, n: str, key: str) -> bool:
    """A fixed archive stays in its office. A portable record travels with its custodian."""
    town = w.civic.archives.get(key)
    if town and not at_office(w, n, town):
        return False
    owner = w.civic.custody.get(key, "")
    p = w.people[n]
    return owner not in w.civic.imprisoned and witness(w, owner, p.town, p.site)


def archives(w: World, n: str) -> list[str]:
    """The office index is visible where the papers can actually be consulted."""
    return [key for key in w.civic.archives if key in w.civic.records and accessible(w, n, key)]


def lead(w: World, n: str, key: str) -> str:
    """Where to ask about a portable paper. Custody itself may have changed."""
    if key not in w.civic.records:
        return ""
    p = w.people[n]
    if accessible(w, n, key):
        return "site:" + p.site
    survey = w.civic.surveys.get(key)
    if survey and (n == survey.prior or key in p.readings):
        return "person:" + survey.recorded
    return ""
