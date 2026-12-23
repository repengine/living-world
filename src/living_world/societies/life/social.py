"""Speech, private impressions and mutually reserved time."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ...domain import DAY, Invalid, Record
from ..living.economy import rooms
from ..region.state import H, schedule
from .contracts import Intention, Opportunity

if TYPE_CHECKING:
    from .world import World


class Bond(Record):
    familiarity: int = 0
    affection: int = 0
    respect: int = 0
    resentment: int = 0
    trust: int = 0
    last: int = -1
    shared: int = 0
    memory: str = ""


class Turn(Record):
    actor: str
    action: Intention
    sent: int
    delivery: int
    expires: int
    event: int
    delivered: int = 0
    resolved: int = 0
    status: str = "waiting"
    considered: bool = False
    proposer: str = ""


class Agreement(Record):
    inviter: str
    terms: Intention
    accepted: int
    attended: dict[str, int] = {}
    state: str = "reserved"
    result: int = 0


class Social(Record):
    bonds: dict[str, dict[str, Bond]] = {}
    turns: list[Turn] = []
    agreements: list[Agreement] = []


SPEECH = {
    "follow up",
    "ask",
    "reply",
    "decline",
    "close",
    "propose",
    "accept",
    "counter",
    "letter",
    "confide",
}
RESPONSES = {"follow up", "accept", "decline", "counter", "close", "reply"}


def awake(w: World, n: str) -> bool:
    p = w.people[n]
    a = w.activities.get(n)
    return (
        p.alive and not p.destination and not (a and (a.status == "travel" or a.action.kind == "sleep"))
    )


def present(w: World, n: str) -> list[str]:
    if not awake(w, n):
        return []
    return sorted(
        k for k, p in w.people.items() if k != n and p.place == w.people[n].place and awake(w, k)
    )


def impression(w: World, n: str, other: str) -> Bond:
    """Reading a social impression never creates an acquaintance."""
    return w.social.bonds.get(n, {}).get(other) or Bond()


def contact(w: World, n: str, peer: str, kind: str, event: int) -> None:
    """One directed impression of actual contact; a witness is not a participant."""
    m = w.minds[n]
    b = w.social.bonds.setdefault(n, {}).setdefault(peer, Bond())
    b.last = event
    b.memory = kind
    b.familiarity = min(100, b.familiarity + 1)
    if kind == "absence":
        b.resentment = min(100, b.resentment + 3 + m.traits.pride // 20)
        b.trust = max(-100, b.trust - 5)
        m.needs["recognition"] = min(100, m.needs["recognition"] + 10)
        return
    shared = kind in {"work", "meet", "gather"}
    if shared:
        b.shared += 1
        b.respect = min(100, b.respect + (2 if kind == "work" else 1))
        if kind == "meet":
            b.trust = min(100, b.trust + 4)
            b.resentment = max(0, b.resentment - 2)
    pleasant = kind in {"meet", "reply", "accept", "gather"} and b.resentment < 10
    if pleasant and (b.shared > 1 or b.familiarity > 2):
        b.affection = min(100, b.affection + 1 + m.traits.empathy // 60)
    m.last_contact = w.at
    for need, change in {
        "belonging": 14 if shared else 8,
        "recognition": 6,
        "attachment": 10 if b.affection or peer in w.people[n].ties else 1,
        "solitude": -4,
    }.items():
        m.needs[need] = max(0, min(100, m.needs[need] - change))


def inbox(w: World, n: str) -> Turn | None:
    return next(
        (
            t
            for t in w.social.turns
            if t.action.target == n
            and t.status == "open"
            and not t.considered
            and t.expires > w.at
            and t.actor in present(w, n)
        ),
        None,
    )


def paired(a: Agreement, n: str) -> str:
    if a.inviter == n:
        return a.terms.target
    if a.terms.target == n:
        return a.inviter
    return ""


def appointments(w: World, n: str) -> list[Agreement]:
    return [a for a in w.social.agreements if a.state == "reserved" and paired(a, n)]


def _available(w: World, n: str, due: int, hours: int) -> bool:
    return all(
        a.terms.due + H * a.terms.hours <= due or a.terms.due >= due + H * hours
        for a in appointments(w, n)
    )


def _same_terms(a: Intention, b: Intention) -> bool:
    return (a.site, a.due, a.hours, a.item, a.price, a.units) == (
        b.site,
        b.due,
        b.hours,
        b.item,
        b.price,
        b.units,
    )


def _question(words: str) -> str:
    # A reply may include an answer before a question. Compare the question itself.
    before, sep, _ = words.rpartition("?")
    words = before.replace("!", ".").rsplit(".", 1)[-1] if sep else ""
    parts = words.casefold().split()
    return " ".join(parts) if len(parts) >= 3 else ""


def _fresh(w: World, t: Turn) -> bool:
    question = _question(t.action.text)
    return bool(question) and all(
        question != _question(x.action.text)
        for x in w.social.turns
        if x.event != t.event
        and x.sent + DAY > w.at
        and {x.actor, x.action.target} == {t.actor, t.action.target}
    )


def _deliver(w: World, t: Turn) -> None:
    from .knowledge import tell

    a = t.action
    if a.kind == "letter":
        if not w.people[a.target].alive or "common" not in w.literacy[a.target]:
            t.status = "undelivered"
            t.resolved = w.emit(t.actor, "undelivered", "No reader took this letter.", [], [t.event])
            return
        t.delivered = w.emit(t.actor, "received", f"{t.actor} wrote: {a.text}", [a.target], [t.event])
    else:
        t.delivered = t.event
        contact(w, t.actor, a.target, a.kind, t.event)
    contact(w, a.target, t.actor, a.kind, t.delivered)
    if a.kind == "confide":
        tell(w, t.actor, a.target, f"confidence from {t.actor}", a.text, t.delivered, confidential=True)
    elif a.kind in {"letter", "reply"} or (a.kind == "ask" and not a.text.rstrip().endswith("?")):
        tell(w, t.actor, a.target, a.item or f"word from {t.actor}", a.text, t.delivered)
    if a.kind == "follow up":
        answer = a.text.replace("!", ".").rpartition(".")[0].strip()
        if answer:
            tell(w, t.actor, a.target, a.item or f"word from {t.actor}", answer, t.delivered)
    if a.kind in {"ask", "propose", "counter"} or (a.kind == "follow up" and _fresh(w, t)):
        t.status = "open"
    else:
        t.status = "closed"
        t.resolved = t.delivered


def _validate(w: World, n: str, a: Intention) -> Turn | None:
    peer = a.target
    if (
        n == peer
        or peer not in w.people
        or not awake(w, n)
        or not a.text.strip()
        or a.kind not in SPEECH
    ):
        raise Invalid("Missing words, speaker or listener")
    if a.kind == "letter":
        if (
            peer not in w.people[n].ties
            and peer not in w.people[n].promises
            and not impression(w, n, peer).familiarity
            or "common" not in w.literacy[n]
        ):
            raise Invalid("No known correspondent or cannot write")
        return None
    if peer not in present(w, n):
        raise Invalid("No listener here")
    t = inbox(w, n)
    if a.kind in RESPONSES:
        if not t or t.actor != peer or (a.cause and a.cause != t.event):
            raise Invalid("No matching conversation")
        if a.kind == "follow up" and t.action.kind != "ask":
            raise Invalid("Reply or close this exchange")
        if a.kind in {"accept", "counter"}:
            if a.kind == "counter" and not can_counter(w, t):
                raise Invalid("Respond to the alternative or make a fresh proposal later")
            if a.kind == "counter" and a.item != t.action.item:
                raise Invalid("A different purpose needs a new proposal")
            if t.action.kind not in {"propose", "counter"} or (a.kind == "accept") != _same_terms(
                t.action, a
            ):
                raise Invalid("Terms changed or missing")
    elif a.kind in {"ask", "propose"} and any(
        x.status == "open" and {x.actor, x.action.target} == {peer, n} and x.expires > w.at
        for x in w.social.turns
    ):
        raise Invalid("Question already open")
    if a.kind in {"propose", "counter", "accept"}:
        if (
            a.site not in w.sites
            or not a.item.strip()
            or a.due <= w.at
            or a.due % H
            or not _available(w, n, a.due, a.hours)
        ):
            raise Invalid("No time, place or purpose for this arrangement")
        if a.kind == "accept" and not _available(w, peer, a.due, a.hours):
            raise Invalid("Conflicting commitment")
    return t if a.kind in RESPONSES else None


def speak(w: World, n: str, action: Intention) -> None:
    t = _validate(w, n, action)
    a = Intention.model_validate(
        action.model_dump(include=set(Intention.model_fields), exclude={"reason"})
    )
    peer = a.target
    letter = a.kind == "letter"
    delay = (
        (w.config.road_journey if w.people[n].residence != w.people[peer].residence else H)
        if letter
        else 0
    )
    detail = (
        f" · {a.hours}h at {a.site} on day {a.due // DAY + 1} at {a.due % DAY // H}:00 for {a.item} ({a.units}, price {a.price})"
        if a.kind in {"propose", "accept", "counter"}
        else ""
    )
    event = w.emit(
        n,
        a.kind,
        f"{n} to {peer}: {a.text}{detail}",
        [n] if letter else [n, peer],
        [t.event] if t else [],
    )
    if t:
        t.resolved = event
        t.status = a.kind
    proposer = t.proposer if t else n
    if a.kind == "accept" and t:
        # Changing the time or price cannot turn a lender into a borrower.
        guest = peer if proposer == n else n
        terms = t.action.model_copy(update={"target": guest})
        w.social.agreements.append(Agreement(inviter=proposer, terms=terms, accepted=event))
    until = a.due if a.kind in {"propose", "counter"} else w.at + 2 * H
    turn = Turn(
        actor=n,
        action=a,
        sent=w.at,
        event=event,
        delivery=w.at + delay,
        expires=until,
        proposer=proposer,
    )
    w.social.turns.append(turn)
    if not letter:
        _deliver(w, turn)


def _meeting(w: World, n: str, a: Agreement) -> Opportunity | None:
    t = a.terms
    place = w.people[n].place
    travel = (
        0
        if place == t.site
        else w.config.local_walk
        if w.sites[place] == w.sites[t.site]
        else w.config.road_journey
    )
    if n in a.attended or not travel <= t.due - w.at <= max(H, travel):
        return None
    return Opportunity(
        kind="meet",
        target=paired(a, n),
        due=t.due,
        site=t.site,
        item=t.item,
        hours=t.hours,
        price=t.price,
        units=t.units,
        cause=a.accepted,
        familiar=True,
    )


POSTS = {
    "sentry post": "Keep",
    "apprenticeship": "Yard",
    "lodging at Inn": "Inn",
    "lodging at Lodge": "Lodge",
}


def recruiter(w: World, n: str, aim: str) -> str:
    """An applicant can ask a public officeholder or innkeeper who is actually here."""
    if POSTS.get(aim) != w.people[n].place:
        return ""
    if aim.startswith("lodging"):
        authority = w.goods["guest rooms" if POSTS[aim] == "Inn" else "road rooms"].keeper
    else:
        authority = w.offices["Garrison" if aim == "sentry post" else "Shipyard"].chair
    return authority if authority in present(w, n) else ""


def _admit(w: World, a: Agreement) -> bool:
    from . import material

    n, t = a.inviter, a.terms
    p = w.people[n]
    if p.age < 18 or recruiter(w, n, t.item) != t.target or t.price or t.units != 1:
        return False
    if t.item.startswith("lodging"):
        if p.home == t.site or not rooms(w, t.site):
            return False
        p.previous_home, p.home = p.home, t.site
        p.residence = w.sites[t.site]
        p.bed = t.site
    else:
        if p.employment or n in w.material.withdrawn:
            return False
        if t.item == "sentry post":
            if not material.equip(w, n):
                return False
            p.employment = "Garrison"
            p.work = "sentry"
            if n not in w.offices["Garrison"].members:
                w.offices["Garrison"].members.append(n)
        else:
            if w.goods["slip"].keeper != t.target or not w.titles["slip"].condition:
                return False
            p.work = "apprentice"
            if n not in w.titles["slip"].users:
                w.titles["slip"].users.append(n)
        p.vocation = p.work
        p.shift = t.site
        p.shift_since = w.at
        p.habits = schedule(p.work, p.age)
        w.material.hours[n] = 0
    w.emit(
        n, "admitted", f"{t.target} and {n} finalized {t.item} at {t.site}.", [n, t.target], [a.result]
    )
    return True


def can_counter(w: World, t: Turn) -> bool:
    # An automatic next-day alternative must not keep moving a negotiated date.
    return w.config.edition == 4 or t.action.kind == "propose"


def options(w: World, n: str, private: bool = True) -> list[Opportunity]:
    menu = [x for a in appointments(w, n) if (x := _meeting(w, n, a))]
    if not private:
        return menu
    t = inbox(w, n)
    if t:
        a = t.action
        responses = [
            Opportunity(kind=k, target=t.actor, cause=t.event, owner="social")
            for k in ("decline", "close")
        ]
        if a.kind in {"ask", "follow up"}:
            if a.kind == "ask":
                responses.insert(
                    0,
                    Opportunity(
                        kind="follow up",
                        target=t.actor,
                        item=a.item,
                        cause=t.event,
                        owner="social",
                        reason="Answer and ask one new question",
                    ),
                )
            responses.insert(
                0, Opportunity(kind="reply", target=t.actor, item=a.item, cause=t.event, owner="social")
            )
        else:
            for kind, due in (("counter", a.due + DAY), ("accept", a.due)):
                if kind == "counter" and not can_counter(w, t):
                    continue
                if _available(w, n, due, a.hours):
                    responses.insert(
                        0,
                        Opportunity(
                            kind=kind,
                            due=due,
                            target=t.actor,
                            item=a.item,
                            price=a.price,
                            units=a.units,
                            site=a.site,
                            hours=a.hours,
                            cause=t.event,
                            owner="social",
                        ),
                    )
        return responses + menu
    m = w.minds[n]
    p = w.people[n]
    plan = next((x for x in w.lives[n].plans if x.stage == "open" and x.peer and x.due <= w.at), None)
    nearby = present(w, n)
    if p.age >= 18:
        for aim, site in POSTS.items():
            if site != p.place or (
                site == p.home if aim.startswith("lodging") else (p.employment or p.shift == site)
            ):
                continue
            authority = recruiter(w, n, aim)
            start = (w.at // H + 2) * H
            if authority and _available(w, n, start, 1):
                menu.append(
                    Opportunity(
                        kind="propose",
                        site=site,
                        due=start,
                        item=aim,
                        target=authority,
                        owner="social",
                        score=40 if m.seeking == aim else 0,
                    )
                )
    if (
        plan
        and plan.peer not in nearby
        and (plan.peer in p.ties or plan.peer in p.promises)
        and w.literacy[n]
    ):
        menu.append(Opportunity(kind="letter", target=plan.peer, item=plan.aim, owner="social"))

    def preference(peer: str) -> int:
        b = impression(w, n, peer)
        return (
            (100 if plan and plan.peer == peer else 0)
            + 10 * int(peer in p.ties)
            + b.affection
            + b.trust
            - b.resentment
        )

    for peer in sorted(nearby, key=preference, reverse=True)[:2]:
        if any(
            (x.status == "open" or x.sent + DAY > w.at) and {x.actor, x.action.target} == {n, peer}
            for x in w.social.turns
        ):
            continue
        familiar = peer in p.ties or impression(w, n, peer).shared > 0
        topic = (
            plan.aim
            if plan and plan.peer == peer
            else "the next meal"
            if p.food <= 1
            else "unpaid wages"
            if p.wage_due
            else "today's chores"
            if p.place == p.home and m.traits.diligence > 80
            else "the day's work"
            if p.place == p.shift and familiar
            else m.pastime
            if familiar
            else "their interests"
        )
        menu.append(
            Opportunity(
                kind="ask",
                target=peer,
                item=topic,
                score=12 if familiar else 6,
                owner="social",
            )
        )
        due = w.at // DAY * DAY + 19 * H
        if due < w.at + 2 * H:
            due += DAY
        if not _available(w, n, due, 1):
            continue
        # An introduction need not prompt an invitation or financial offer.
        if not familiar or (p.place == p.home and not impression(w, n, peer).shared and p.age < 18):
            continue
        # Only the owner's surplus and public local prices enter an offer.
        if len(menu) == 1 and p.age >= 18:
            spare = next(
                (k for k, v in sorted(w.inventories[n].items()) if v >= 2),
                "food" if p.food >= 7 else "",
            )
            if spare:
                price = w.material.prices.get(w.sites[p.place], {}).get(spare, 1)
                menu.append(
                    Opportunity(
                        kind="propose",
                        target=peer,
                        site=p.place,
                        due=due,
                        item="trade " + spare,
                        price=price,
                        owner="social",
                    )
                )
            elif p.coins >= 20 and peer in p.ties:
                menu.append(
                    Opportunity(
                        kind="propose",
                        target=peer,
                        site=p.place,
                        due=due,
                        item="loan",
                        units=3,
                        owner="social",
                    )
                )
        skills = w.material.skills[n]
        topic = (
            ("lesson " + next(iter(sorted(skills))))
            if skills and m.traits.diligence > 80
            else m.pastime
        )
        menu.append(
            Opportunity(kind="propose", target=peer, site=p.place, due=due, item=topic, owner="social")
        )
    return menu


def attend(w: World, n: str, action: Intention) -> None:
    a = next((x for x in appointments(w, n) if x.accepted == action.cause), None)
    if (
        not a
        or n in a.attended
        or paired(a, n) != action.target
        or not _same_terms(a.terms, action)
        or w.at != action.due + H * action.hours
        or w.people[n].place != action.site
        or not awake(w, n)
    ):
        raise Invalid("No matching completed reservation")
    a.attended[n] = w.emit(
        n, "attended", f"{n} kept the appointment for {action.item}.", causes=[a.accepted]
    )
    if len(a.attended) < 2:
        return
    host, guest = a.inviter, a.terms.target
    if not all(awake(w, k) and w.people[k].place == action.site for k in (host, guest)):
        return
    a.result = w.emit(
        host,
        "kept",
        f"{host} and {guest} met for {action.item}.",
        [host, guest],
        list(a.attended.values()),
    )
    a.state = "kept"
    for k, other in ((host, guest), (guest, host)):
        contact(w, k, other, "meet", a.result)
    success = True
    if action.item in POSTS:
        success = _admit(w, a)
    elif action.item.startswith("lesson "):
        from .assets import lesson

        success = lesson(w, host, guest, action.item.removeprefix("lesson "), a.result, action.hours)
    elif action.item == "loan" or action.item.startswith("trade "):
        from .economy import exchange

        success = exchange(
            w, host, guest, action.item.removeprefix("trade "), action.units, action.price, a.result
        )
    if not success:
        w.emit(
            host,
            "unfulfilled",
            "The appointment took place but the promised exchange did not.",
            [host, guest],
            [a.result],
        )


def tick(w: World) -> None:
    """Deliver due messages and settle appointments after activity completion."""
    for t in w.social.turns:
        if t.status == "waiting" and t.delivery <= w.at:
            _deliver(w, t)
        if t.status == "open" and t.expires <= w.at:
            t.status = "expired"
            t.resolved = w.emit(t.actor, "lapsed", "No answer arrived.", causes=[t.event])
    for a in w.social.agreements:
        if a.state == "reserved" and a.terms.due + a.terms.hours * H <= w.at:
            a.state = "missed"
            a.result = w.emit(
                a.inviter,
                "missed appointment",
                f"The meeting for {a.terms.item} did not take place.",
                list(a.attended),
                [a.accepted, *a.attended.values()],
            )
            for n in a.attended:
                contact(w, n, paired(a, n), "absence", a.result)
    # The journal preserves old outcomes; keep the live decision context bounded.
    cutoff = w.at - 3 * DAY
    w.social.turns[:] = [
        t for t in w.social.turns if t.sent >= cutoff or t.status in {"waiting", "open"}
    ]
    w.social.agreements[:] = [
        a for a in w.social.agreements if a.state == "reserved" or a.terms.due >= cutoff
    ]
