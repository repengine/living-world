"""Requests, private commitments and the actual capacity to help."""

from __future__ import annotations

from ..domain.accounts import available, transfer
from ..domain.presence import at_service, can_address, can_answer, tool_here
from ..domain.state import DAY, Appeal, H, Invalid, Task, World, timestamp
from . import (
    assistance,
    attendance,
    needs,
    outreach,
    politics,
    relationships,
    request_news,
    timing,
    water,
)
from .access import responsible
from .handoffs import acknowledge
from .outreach import preferred as preferred
from .proposals import Submit

VERBS = {"request", "answer", "delay", "explain", "refuse", "volunteer"}


def _unmet_contact(w: World, n: str, item: str) -> str:
    """Silence is evidence about this request, not a judgment of character."""
    p = w.people[n]
    if item != p.appeal_item or item not in {"food", "water"}:
        return ""
    for m in reversed(p.memories):
        if m.kind in {"unmet", "resolved"}:
            if m.kind == "unmet" and m.at + 7 * DAY >= w.at:
                return m.other
            break
    return ""


def open_request(
    w: World,
    n: str,
    item: str,
    amount: int,
    peer: str = "",
    *,
    representative: str = "",
    source: int = 0,
    addressed: bool = False,
    contingent: bool = False,
    submit: Submit,
) -> None:
    if representative:
        if not responsible(w, representative, n) or item not in {"water", "food"} or n == w.player:
            raise Invalid("Only a present caregiver may ask on behalf of a dependent.")
    p = w.people[n]
    if n in w.appeals or n in w.travel or p.away or not p.alive or n in w.civic.imprisoned:
        raise Invalid("One local request at a time.")
    if (
        item
        not in {
            "food",
            "coins",
            "fuel",
            "grain",
            "parts",
            "wood",
            "flour",
            "cloth",
            "ore",
            "scrap",
            "water",
        }
        or amount <= 0
    ):
        raise Invalid("Name a tradable supply and a positive amount.")
    if peer and not can_address(w, representative or n, peer):
        raise Invalid("You need a listener nearby.")
    author = representative or n
    if not addressed and not peer and author != w.player:
        peer = preferred(w, author, avoid=n if representative else _unmet_contact(w, n, item))
        if peer == n:
            peer = ""
    deadline = w.at + 18 * H
    evidence = {
        "food": w.economy.danger.get(n, p.danger_event),
        "water": w.economy.dehydrated.get(n, 0),
    }.get(item, p.formation)
    causes = [source] if representative else [source, evidence, p.last_appeal]
    if not representative and item == "food":
        causes.append(politics.unfunded_relief(w, n))
    if peer:
        causes.extend(outreach.reasons(w, author, peer))
    beneficiary = f" on behalf of {n}" if representative else ""
    contingent = contingent and item in {"food", "water"}
    if contingent and needs.satisfied(w, n, item):
        raise Invalid("The need has already been met.")
    terms = Appeal.terms(amount, item, contingent)
    src = w.emit(
        author,
        "appeal",
        f"{author} asks {peer or 'the market'} for {terms}{beneficiary} by {timestamp(deadline)}.",
        audience=[author, n, peer]
        if peer
        else [author, *(k for k in w.living() if can_address(w, author, k))],
        channel="observation" if peer else "notice",
        changes={item: amount},
        urgent=bool(peer),
        until=deadline,
        causes=causes,
    )
    w.appeals[n] = Appeal(
        representative=representative,
        person=n,
        item=item,
        amount=amount,
        town=p.town,
        source=src,
        due=deadline,
        witnesses=w.events[-1].audience,
        peer=peer,
        contingent=contingent,
    )
    request_news.receive(w, w.appeals[n], src)
    if peer and peer != w.player:
        assistance.invited(w, w.appeals[n], peer, submit=submit)


def _obstacle(w: World, n: str, a: Appeal) -> str:
    p = w.people[n]
    hauling = a.item == "water" and not water.free_jar(w, n)
    if n in w.tasks or hauling and (p.labor < 1 or p.health <= 15):
        return "no available working time"
    if a.item == "water":
        if not water.room(w, a.person):
            return "no free space in the recipient's jar"
        if hauling and not at_service(w, n, "water"):
            return "no local supply to draw from"
        if hauling and not water.available(w, a.town):
            return "no water left to carry"
    elif not available(w, n, a.item):
        return "nothing left to bring"
    return ""


def _explain(w: World, n: str, a: Appeal) -> None:
    why = _obstacle(w, n, a)
    if n not in a.pledged or not why or n in a.blocked:
        raise Invalid("Only an impeded volunteer can explain a failed delivery.")
    src = w.emit(
        n,
        "explanation",
        f"{n} reported a delivery problem to {a.person} — {why}.",
        audience=a.listeners(n),
        causes=[a.source, *a.causes],
        urgent=a.person == w.player,
        until=a.due,
    )
    a.blocked[n] = src
    a.causes.append(src)
    request_news.receive(w, a, src, n)


def _delay(w: World, t: Task) -> None:
    a = request_news.extension(w, t)
    if not a:
        raise Invalid("Only the requester may extend the deadline after hearing an explanation.")
    n = t.target
    a.revised = True
    a.dispatched = False
    a.due += 12 * H
    src = w.emit(
        a.author,
        "extension",
        f"{a.author} gives {n} until {timestamp(a.due)} to help.",
        audience=[k for k in a.witnesses if k == a.author or can_address(w, a.author, k)],
        causes=[a.source, a.blocked[n]],
        until=a.due,
    )
    a.causes.append(src)
    request_news.receive(w, a, src, n)


def delivery(w: World, t: Task, *, starting: bool = False) -> int:
    a = w.appeals.get(t.target)
    if a and not can_answer(w, a, t.actor):
        raise Invalid("The requested meeting is unavailable.")
    if not a or t.actor in a.refused or a.due < w.at or t.agreement and t.agreement != a.source:
        raise Invalid("That request has ended.")
    if t.item and t.item != a.item:
        raise Invalid("That is not what was requested.")
    if starting:
        t.item = a.item
        t.units = min(a.amount, t.units)
        t.agreement = a.source
    if t.units > a.amount:
        raise Invalid("Some of that request has already been met.")
    if t.item == "water":
        if starting:
            t.units = min(t.units, water.room(w, t.target))
        duration = water.trip(w, t, starting=starting)
    else:
        duration = attendance.HANDOFF
        if starting:
            t.holds = {t.actor: {t.item: t.units}}
            t.receive(t.target, "request")
    remaining = duration if starting else t.remaining(w)
    if w.at + remaining > a.due:
        raise Invalid("There is no time to reach the recipient before this request closes.")
    return duration


def explanation(w: World, t: Task, *, starting: bool = False) -> None:
    a = w.appeals.get(t.target)
    remaining = timing.remaining(w, t, starting=starting)
    if (
        not a
        or not can_answer(w, a, t.actor)
        or w.at + remaining > a.due
        or t.actor not in a.pledged
        or t.actor in a.blocked
        or t.actor in a.refused
        or not _obstacle(w, t.actor, a)
        or t.agreement
        and t.agreement != a.source
    ):
        raise Invalid("Only an impeded volunteer can explain a failed delivery.")
    t.agreement = a.source


def act(w: World, task: Task, *, submit: Submit) -> None:
    task.require_completion(w)
    n, verb, item, target, units = task.actor, task.verb, task.item, task.target, task.units
    if verb not in VERBS:
        raise Invalid("Unknown request activity.")
    if verb == "request":
        if existing := outreach.check(w, task):
            outreach.extend(w, existing, task)
            assistance.invited(w, existing, target, submit=submit)
            return
        open_request(w, n, item, units, target, addressed=True, contingent=task.routine, submit=submit)
        return
    if verb == "delay":
        _delay(w, task)
        return
    a = w.appeals.get(target)
    if not a or not can_answer(w, a, n) or n in a.refused:
        raise Invalid("There is no current request you can answer.")
    if item and item != a.item:
        raise Invalid("That is not what was requested.")
    if verb == "explain":
        _explain(w, n, a)
        outreach.reconsider(w, a, a.blocked[n], submit=submit)
    elif verb == "answer":
        if why := _obstacle(w, n, a):
            raise Invalid("Cannot deliver with " + why + ".")
        quantity = units
        if a.item == "water":
            water.handover(w, task)
            a.causes.append(w.serial)
        else:
            transfer(w, n, target, a.item, quantity)
        a.amount -= quantity
        src = w.emit(
            n,
            "assistance",
            f"{n} brings {target} {quantity} {a.item}.",
            counterparty=target,
            # The carrier already recorded a water transfer. This is its acknowledgment.
            movement=None if a.item == "water" else w.assistance(n, target, a.item, quantity),
            audience=a.listeners(n),
            changes={a.item: quantity},
            causes=[a.source, *a.causes],
        )
        request_news.receive(w, a, src, n)
        a.attempts[n] = src
        a.causes.append(src)
        acknowledge(w, n, target, a.item, quantity, src)
        if not a.amount:
            del w.appeals[target]
            outcome = w.emit(
                target,
                "resolved",
                f"{target}'s request for {a.item} has been met.",
                audience=[k for k in a.witnesses if k == target or can_answer(w, a, k)],
                causes=a.causes,
            )
            request_news.receive(w, a, outcome, n)
            w.revisit[:] = [
                q
                for q in w.revisit
                if q.topic != "appeal" or q.person != target or not a.heard(q.actor, outcome)
            ]
    elif verb == "refuse":
        src = w.emit(
            n,
            "refusal",
            f"{n} declines to help {target}.",
            audience=a.listeners(n),
            causes=[a.source, *a.causes],
        )
        a.refusals[n] = src
        a.causes.append(src)
        request_news.receive(w, a, src, n)
        for listener in dict.fromkeys([a.author, target]):
            if listener in a.witnesses and a.heard(listener, src):
                promised = a.heard(listener, a.promises.get(n, 0))
                relationships.react(w, listener, n, "betrayal" if promised else "refusal", src)
        outreach.reconsider(w, a, src, submit=submit)
    else:
        if n in a.pledged:
            raise Invalid("Already promised.")
        a.promises[n] = w.emit(
            n,
            "volunteer",
            f"{n} promises help before {timestamp(a.due)}.",
            audience=a.listeners(n),
            causes=[a.source],
            until=a.due,
        )
        a.causes.append(a.promises[n])
        request_news.receive(w, a, a.promises[n], n)


def request_help(w: World, *, submit: Submit) -> None:

    for n in w.living():
        p = w.people[n]
        if (
            n == w.player
            or n in w.tasks
            or n in w.suspended
            or n in w.travel
            or n in w.appeals
            or p.age < 12
            or n in w.civic.imprisoned
        ):
            continue
        item = ""
        if p.thirst and needs.shortage(w, n, "water", 1) and not needs.satisfied(w, n, "water"):
            item = "water"
        elif p.hunger >= 2 and needs.shortage(w, n, "food", 2) and not needs.satisfied(w, n, "food"):
            item = "food"
        elif w.economy.tools.get(n):
            gear = w.economy.assets[w.economy.tools[n]]
            if (
                gear.owner == n
                and tool_here(w, n, gear)
                and gear.condition <= 1
                and needs.shortage(w, n, "parts", 1)
                and not (
                    at_service(w, n, "market") and w.economy.stock[p.town + " market"].get("parts", 0)
                )
            ):
                item = "parts"
        if not item:
            continue
        urgent = p.appeal_pressure < 3 <= max(p.thirst, p.hunger)
        changed = item != p.appeal_item and item in {"food", "water"}
        # One early change of channel after a personal appeal goes unanswered.
        # A second failure or a public appeal still observes the normal interval.
        redirect = (
            (p.thirst >= 1 or p.hunger >= 3)
            and bool(_unmet_contact(w, n, item))
            and sum(m.kind == "unmet" and m.at + 7 * DAY >= w.at for m in p.memories) == 1
            and any(
                m.kind == "unmet" and m.event == p.last_appeal and m.at // DAY < w.day
                for m in p.memories
            )
        )
        if w.next_appeal.get(n, 0) > w.day and not (changed or urgent or redirect):
            continue
        choices = outreach.compare(w, n, avoid=_unmet_contact(w, n, item))
        peer = choices.preferred
        source = w.emit(
            n,
            "appeal decision",
            f"{n} intends to ask {peer or 'nearby people'} for {item}.",
            audience=[],
            causes=[p.last_appeal, p.danger_event, *choices.evidence],
            changes=choices.scores,
            choice=item,
        )
        submit(
            w,
            Task(
                actor=n,
                verb="request",
                routine=True,
                item=item,
                target=peer,
                units=2 if item == "food" else 1,
                cause=source,
                decision=source,
            ),
        )


def settle(w: World, a: Appeal, *, submit: Submit) -> None:
    if w.at != a.due or w.appeals.get(a.person) is not a:
        raise Invalid("Only the outstanding request can expire at its deadline.")
    requester = w.people[a.person]
    if a.intake:
        del w.appeals[a.person]
        event = w.emit(
            a.person,
            "request lapsed",
            f"{a.person} no longer needed the requested {a.item}.",
            audience=a.informed,
            causes=[a.source, *a.causes, a.intake],
        )
        request_news.receive(w, a, event)
        return
    if (
        a.author != w.player
        and a.author not in w.tasks
        and a.author not in w.suspended
        and max(requester.hunger, requester.thirst) < 3
    ):
        for k, explanation in a.blocked.items():
            if request_news.can_extend(w, a, k) and w.people[a.author].reputation.get(k, 0) >= 0:
                submit(
                    w,
                    Task(actor=a.author, verb="delay", target=k, cause=explanation, agreement=a.source),
                )
                return
    del w.appeals[a.person]
    observers = request_news.present_parties(w, a)
    for k, promise in a.promises.items():
        if k in a.refused or not w.people[k].alive or k in a.attempts:
            continue
        explained = k in a.blocked
        aware = [n for n in observers if a.heard(n, promise)]
        src = w.emit(
            a.person,
            "missed delivery" if explained else "unkept word",
            f"{k} failed to bring the promised {a.item}.",
            audience=aware,
            causes=[a.source, promise, *a.causes],
        )
        for n in aware:
            knows_why = explained and a.heard(n, a.blocked[k])
            relationships.react(w, n, k, "impeded" if knows_why else "betrayal", src)
        a.causes.append(src)
    src = w.emit(
        a.person,
        "unmet",
        f"{a.person} did not receive the remaining {a.amount} {a.item} requested.",
        audience=observers,
        causes=[a.source, *a.causes],
    )
    request_news.receive(w, a, src, a.peer)
