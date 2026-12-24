"""Revisit one continuing request using only what the person asking could hear or miss."""

from dataclasses import dataclass

from ..domain import rations
from ..domain.judgments import grounds
from ..domain.presence import can_address, present
from ..domain.state import Appeal, Invalid, Task, World, timestamp
from . import access, attendance, needs, request_news, timing
from .proposals import Submit


@dataclass(frozen=True)
class Contacts:
    preferred: str
    scores: dict[str, int]
    evidence: tuple[int, ...]


def reasons(w: World, n: str, k: str) -> tuple[int, ...]:
    p = w.people[n]
    bond = p.bonds.get(k)
    concern = p.concerns.get(k)
    return tuple(
        src
        for src in (bond.last if bond else 0, concern.last_review if concern else 0, *grounds(p, k))
        if src
    )


def compare(w: World, n: str, *, avoid: str = "", already: frozenset[str] = frozenset()) -> Contacts:
    """The person asking knows their own history, including reasons to pass someone over."""
    p = w.people[n]
    from .reflection import reserve

    scores: dict[str, int] = {}
    evidence: list[int] = []
    chosen = ""
    for k, b in p.bonds.items():
        if k == avoid or k in already or not can_address(w, n, k) or w.people[k].age < 14:
            continue
        score = (
            b.trust
            + b.gratitude
            + b.affection // 4
            - b.resentment
            + p.reputation.get(k, 0)
            - reserve(w, n, k)
        )
        scores[k] = score
        evidence.extend(reasons(w, n, k))
        if (
            score > 5
            and (p.traits.get("pride", 50) > 55 or b.gratitude or score >= 25)
            and (not chosen or score > scores[chosen])
        ):
            chosen = k
    return Contacts(chosen, scores, tuple(dict.fromkeys(evidence)))


def preferred(w: World, n: str, *, avoid: str = "", already: frozenset[str] = frozenset()) -> str:
    return compare(w, n, avoid=avoid, already=already).preferred


def active(w: World, t: Task) -> Appeal | None:
    """A representative must be addressing this earlier request for this person."""
    if not t.agreement:
        return w.appeals.get(t.actor)
    return next(
        (a for a in w.appeals.values() if a.source == t.agreement and a.author == t.actor),
        None,
    )


def _available(w: World, a: Appeal) -> bool:
    if a.intake or not present(w, a.person, a.town) or a.person in w.civic.imprisoned:
        return False
    if a.representative and (
        a.person == w.player or not access.responsible(w, a.representative, a.person)
    ):
        return False
    return not a.contingent or not needs.satisfied(w, a.person, a.item)


def supply(w: World, n: str, item: str, amount: int) -> None:
    """The setting's traded goods can be requested even when a particular stall is empty."""
    if (
        amount <= 0
        or item not in {"water", "coins"}
        and item not in w.economy.markets[w.people[n].town].prices
    ):
        raise Invalid("Name a tradable supply and a positive amount.")


def check(w: World, t: Task, *, starting: bool = False) -> Appeal | None:
    supply(w, t.actor, t.item, t.units)
    if t.target and not can_address(w, t.actor, t.target):
        raise Invalid("You need a listener nearby.")
    a = active(w, t)
    if not t.agreement:
        if a:
            raise Invalid("One local request at a time.")
        return None
    remaining = timing.remaining(w, t, starting=starting)
    if (
        not a
        or not _available(w, a)
        or not t.target
        or t.target in a.witnesses
        or t.target == a.person
        or (t.item, t.units) != (a.item, a.amount)
        or w.at + remaining + attendance.HANDOFF > a.due
    ):
        raise Invalid(
            "Ask a new listener about the same outstanding need while there is time to deliver."
        )
    return a


def extend(w: World, a: Appeal, t: Task) -> None:
    """Another hearing, with the same unresolved amount and deadline."""
    author = t.actor
    guest = f" for {a.person}" if a.representative else ""
    event = w.emit(
        author,
        "further request",
        f"{author} asks {t.target} for {a.description()}{guest} by {timestamp(a.due)}.",
        audience=a.listeners(t.target),
        changes={a.item: a.amount},
        causes=[a.source, t.decision],
        until=a.due,
        urgent=True,
    )
    a.causes.append(event)
    request_news.receive(w, a, event)


def _shortfall(w: World, a: Appeal) -> int:
    """The reason to ask again can disappear without settling an agreement."""
    if a.representative:
        c = access.active(w, a.person)
        if a.item == "food" and c and c.carer == a.author and c.report:
            return min(a.amount, c.report.missing)
        return a.amount
    if a.contingent and a.item == "food":
        return min(a.amount, rations.need(w, a.person))
    return needs.shortage(w, a.author, a.item, a.amount)


def reconsider(w: World, a: Appeal, source: int, *, submit: Submit, missed: str = "") -> None:
    """Try a different trusted listener, never broadcast a private need."""
    n = a.author
    if (
        n == w.player
        or n not in a.witnesses
        or source in a.received
        and not a.heard(n, source)
        or not a.peer
        or not _available(w, a)
        or n in w.tasks
        or n in w.travel
        or n in w.suspended
        or n in w.journeys
        or w.at + timing.MINUTES["request"] * 60 + attendance.HANDOFF > a.due
    ):
        return
    expected = attendance.expected(w, a.person)
    if any(k in a.witnesses and parcel.item == a.item for k, parcel in expected.items()):
        return
    waiting = next(
        (
            k
            for k in a.pledged
            if k != missed
            and a.heard(n, a.promises[k])
            and not a.heard(n, a.refusals.get(k, 0))
            and not a.heard(n, a.blocked.get(k, 0))
            and not a.heard(n, a.attempts.get(k, 0))
            and can_address(w, n, k)
        ),
        "",
    )
    short = _shortfall(w, a)
    peer = ""
    choices = Contacts("", {}, ())
    if not short:
        why = f"{n} sees no shortfall in {a.item} that calls for another request."
    elif waiting:
        why = f"{n} will wait for {waiting}, who still has time to bring {a.item}."
    else:
        choices = compare(w, n, avoid=a.person, already=frozenset(a.witnesses))
        peer = choices.preferred
        why = (
            f"{n} will ask {peer} about the outstanding {a.item}."
            if peer
            else f"{n} knows no other nearby contact to ask for {a.item} now."
        )
    decision = w.emit(
        n,
        "help review",
        why,
        choice=peer,
        audience=[n],
        causes=[source, a.source, *choices.evidence],
        changes={
            **choices.scores,
            "shortfall": short,
            "outstanding": a.amount,
            "seconds left": a.due - w.at,
        },
    )
    a.causes.append(decision)
    if not peer:
        return
    try:
        submit(
            w,
            Task(
                actor=n,
                verb="request",
                item=a.item,
                target=peer,
                units=a.amount,
                agreement=a.source,
                decision=decision,
                cause=decision,
            ),
        )
    except Invalid as exc:
        w.emit(n, "blocked", f"{n} could not ask {peer}. {exc}", audience=[n], causes=[decision])
