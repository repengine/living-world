"""Access to public postings and the papers kept at an office."""

from ..domain import DAY, knowledge
from ..domain.presence import at_service, witness
from ..domain.state import Hearing, World, timestamp


def market_board(w: World, n: str) -> bool:
    """Routine trade terms are posted at both ends of the local delivery route."""
    return at_service(w, n, "market") or at_service(w, n, "landing")


def board_order(w: World, town: str, kind: str) -> tuple[int, int]:
    """Authoritative record for someone at the posting or processing a filing."""
    if kind == "water":
        from .sources import priority

        return priority(w, town), w.economy.water_until.get(town, 0) * DAY
    key = "grain " + town
    end = (w.civic.service.get("expiry " + key, -1) + 1) * DAY
    return w.civic.service.get(key, 0) if not end or w.at < end else 0, end


def readable(w: World, n: str, kind: str) -> bool:
    if kind == "grain":
        return market_board(w, n)
    return at_service(w, n, "water") or (
        w.civic.leaders.get(w.people[n].town) == n and at_service(w, n, "council")
    )


def known_order(w: World, n: str, kind: str) -> bool:
    """A preview may consult the posting here, but cannot create a memory."""
    p = w.people[n]
    if readable(w, n, kind):
        return bool(board_order(w, p.town, kind)[0])
    report = p.order_reports.get(kind + " " + p.town)
    return bool(report and report.current(w.at))


def inspect_orders(w: World, n: str) -> None:
    p = w.people[n]
    for kind in ("water", "grain"):
        if not readable(w, n, kind):
            continue
        order, end = board_order(w, p.town, kind)
        previous = p.order_reports.get(kind + " " + p.town)
        if (
            previous
            and not previous.reporter
            and previous.active == bool(order)
            and (not order or previous.source >= order and previous.until == end)
        ):
            continue
        record(w, n, kind, order, end)


def record(w: World, n: str, kind: str, order: int, end: int) -> None:
    status = "in effect" if order else "absent"
    w.emit(
        n,
        "order inspection",
        f"{n} checked the {kind} order. It was {status}.",
        audience=[n],
        channel="notice",
        causes=[order],
        until=end if order else 0,
    )
    knowledge.record_order(w, n, kind, w.events[-1], bool(order), end if order else 0)


def recollection(w: World, n: str, kind: str) -> str:
    p = w.people[n]
    report = p.order_reports.get(kind + " " + p.town)
    if not report or report.reporter or report.active and not report.current(w.at):
        return ""
    status = "in force" if report.active else "absent"
    deadline = f" It was due to end at {timestamp(report.until)}." if report.until else ""
    return f" I saw the {kind} order was {status} at {timestamp(report.at)}.{deadline}"


def heard(w: World, n: str, speaker: str, answer: str) -> None:
    """Transfer only the dated account actually given, never the current remote status."""
    listener, teller = w.people[n], w.people[speaker]
    reply = w.events[-1]
    if reply.kind != "reply" or n not in reply.audience or reply.actor != speaker:
        return
    for kind in ("grain", "water"):
        words = recollection(w, speaker, kind)
        if not words or not answer.endswith(words):
            continue
        key = kind + " " + teller.town
        report = teller.order_reports[key]
        old = listener.order_reports.get(key)
        if not old or old.at < report.at:
            knowledge.record_order(
                w, n, kind, reply, report.active, report.until, witness=report, reporter=speaker
            )


def at_office(w: World, n: str, town: str) -> bool:
    return w.people[n].town == town and at_service(w, n, "council")


def hearing_known(w: World, n: str, case: Hearing) -> bool:
    """The initial audience and later readers know the filing, not the future result."""
    return n in case.informed or at_office(w, n, case.town)


def visit(w: World, n: str, source: int) -> None:
    """Read active public postings at arrival. Private books still require inspection."""
    inspect_orders(w, n)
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
