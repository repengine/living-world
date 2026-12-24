"""Requests, private commitments and the actual capacity to help."""

from __future__ import annotations

from ..domain.accounts import available, transfer
from ..domain.presence import at_service, can_address, together, tool_here
from ..domain.state import DAY, Appeal, H, Invalid, Task, World, timestamp
from ..domain.ties import remember
from . import attendance, needs, politics, relationships, water
from .access import responsible
from .handoffs import acknowledge
from .proposals import Submit

VERBS = {"request", "answer", "delay", "explain", "refuse", "volunteer"}


def present(w: World, a: Appeal, n: str) -> bool:
    return (
        n in a.witnesses
        and n != a.person
        and together(w, n, a.person)
        and w.people[n].town == a.town
        and n not in w.civic.imprisoned
        and a.person not in w.civic.imprisoned
    )


def preferred(w: World, n: str, *, avoid: str = "") -> str:
    """Return a known, credible supplier. Current stocks remain private."""
    p = w.people[n]
    from .reflection import reserve

    options: dict[str, int] = {}
    for k, b in p.bonds.items():
        if k == avoid or not can_address(w, n, k) or w.people[k].age < 14:
            continue
        score = (
            b.trust
            + b.gratitude
            + b.affection // 4
            - b.resentment
            + p.reputation.get(k, 0)
            - reserve(w, n, k)
        )
        if score > 5 and (p.traits.get("pride", 50) > 55 or b.gratitude or score >= 25):
            options[k] = score
    return max(options, key=options.__getitem__) if options else ""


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
    if not addressed and not peer and n != w.player:
        peer = preferred(w, representative or n, avoid=_unmet_contact(w, n, item))
        if peer == n:
            peer = ""
    deadline = w.at + 18 * H
    evidence = {
        "food": w.economy.danger.get(n, p.danger_event),
        "water": w.economy.dehydrated.get(n, 0),
    }.get(item, p.formation)
    causes = [source, evidence, p.last_appeal]
    if item == "food":
        causes.append(politics.unfunded_relief(w, n))
    if peer:
        if peer in p.bonds:
            causes.append(p.bonds[peer].last)
        causes.extend(r.corrected or r.heard for r in p.gossip if r.subject == peer)
    author = representative or n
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
        else [author, *(k for k in w.living() if together(w, author, k))],
        channel="observation" if peer else "notice",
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
    w.next_appeal[n] = w.day + 7
    p.last_appeal = src
    p.appeal_item = item
    p.appeal_pressure = max(p.hunger, p.thirst)
    if peer and peer != w.player:
        _consider(w, w.appeals[n], peer, submit=submit)


def _response(w: World, a: Appeal, event: int, kind: str, helper: str = "") -> None:
    p = w.people[a.person]
    p.last_appeal = event
    if p.focus:
        p.focus.next_review = w.day
    remember(p, w.at, event, kind, w.events[-1].text, helper)


def _obstacle(w: World, n: str, a: Appeal) -> str:
    p = w.people[n]
    hauling = a.item == "water" and not water.free_jar(w, n)
    if n in w.tasks or hauling and (p.labor < 1 or p.health <= 15):
        return "no available working time"
    if a.item == "water":
        if not water.room(w, a.person):
            return "no free space in the recipient's jar"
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
        audience=[a.person, n],
        causes=[a.source, *a.causes],
        urgent=a.person == w.player,
        until=a.due,
    )
    a.blocked[n] = src
    a.causes.append(src)
    _response(w, a, src, "explanation", n)


def _delay(w: World, a: Appeal, n: str) -> None:
    if n not in a.blocked or a.revised or not present(w, a, n) or n in a.refused:
        raise Invalid("A single extension is available after an explanation.")
    a.revised = True
    a.dispatched = False
    a.due += 12 * H
    src = w.emit(
        a.person,
        "extension",
        f"{a.person} gives {n} until {timestamp(a.due)} to help.",
        audience=[k for k in a.witnesses if k == a.person or present(w, a, k)],
        causes=[a.source, a.blocked[n]],
        until=a.due,
    )
    a.causes.append(src)
    _response(w, a, src, "extension", n)


def delivery(w: World, t: Task, *, starting: bool = False) -> int:
    a = w.appeals.get(t.target)
    if (
        not a
        or not present(w, a, t.actor)
        or t.actor in a.refused
        or a.due < w.at
        or t.agreement
        and t.agreement != a.source
    ):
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
    remaining = duration if starting else t.due if w.suspended.get(t.actor) is t else 0
    if w.at + remaining > a.due:
        raise Invalid("There is no time to reach the recipient before this request closes.")
    return duration


def explanation(w: World, t: Task, *, starting: bool = False) -> None:
    from .timing import MINUTES

    a = w.appeals.get(t.target)
    remaining = MINUTES[t.verb] * 60 if starting else t.due if w.suspended.get(t.actor) is t else 0
    if (
        not a
        or not present(w, a, t.actor)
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


def check_request(w: World, t: Task) -> None:
    if t.actor in w.appeals:
        raise Invalid("One local request at a time.")
    if t.target and not can_address(w, t.actor, t.target):
        raise Invalid("You need a listener nearby.")


def act(w: World, task: Task, *, submit: Submit) -> None:
    task.require_completion(w)
    n, verb, item, target, units = task.actor, task.verb, task.item, task.target, task.units
    if verb not in VERBS:
        raise Invalid("Unknown request activity.")
    if verb == "request":
        open_request(w, n, item, units, target, addressed=True, contingent=task.routine, submit=submit)
        return
    if verb == "delay" and n in w.appeals:
        _delay(w, w.appeals[n], target)
        return
    a = w.appeals.get(target)
    if not a or not present(w, a, n) or n in a.refused:
        raise Invalid("There is no current request you can answer.")
    if item and item != a.item:
        raise Invalid("That is not what was requested.")
    if verb == "explain":
        _explain(w, n, a)
    elif verb == "delay":
        raise Invalid("The person requesting help must grant an extension.")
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
            # The carrier already recorded a water transfer. This is its acknowledgment.
            movement=None if a.item == "water" else w.assistance(n, target, a.item, quantity),
            audience=[n, target],
            changes={a.item: quantity},
            causes=[a.source, *a.causes],
        )
        a.attempts[n] = src
        a.causes.append(src)
        acknowledge(w, n, target, a.item, quantity, src)
        if not a.amount:
            del w.appeals[target]
            outcome = w.emit(
                target,
                "resolved",
                f"{target}'s request for {a.item} has been met.",
                audience=[k for k in a.witnesses if k == target or present(w, a, k)],
                causes=a.causes,
            )
            _response(w, a, outcome, "resolved", n)
    elif verb == "refuse":
        a.refused.append(n)
        src = w.emit(
            n,
            "refusal",
            f"{n} declines to help {target}.",
            audience=[n, target],
            causes=[a.source, *a.causes],
        )
        a.causes.append(src)
        _response(w, a, src, "refusal", n)
        relationships.react(w, target, n, "betrayal" if n in a.pledged else "refusal", src)
    else:
        if n in a.pledged:
            raise Invalid("Already promised.")
        a.pledged.append(n)
        a.causes.append(
            w.emit(
                n,
                "volunteer",
                f"{n} promises help before {timestamp(a.due)}.",
                audience=[target, n],
                causes=[a.source],
                until=a.due,
            )
        )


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
        if p.thirst and not w.economy.jar.get(n) and not needs.satisfied(w, n, "water"):
            item = "water"
        elif p.hunger >= 2 and p.inventory.get("food", 0) < 2 and not needs.satisfied(w, n, "food"):
            item = "food"
        elif w.economy.tools.get(n):
            gear = w.economy.assets[w.economy.tools[n]]
            if (
                gear.owner == n
                and tool_here(w, n, gear)
                and gear.condition <= 1
                and not p.inventory.get("parts", 0)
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
        peer = preferred(w, n, avoid=_unmet_contact(w, n, item))
        source = w.emit(
            n,
            "appeal decision",
            f"{n} intends to ask {peer or 'nearby people'} for {item}.",
            audience=[],
            causes=[p.last_appeal, p.danger_event],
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


def _offer(w: World, a: Appeal, k: str) -> tuple[int, int]:
    p = w.people[k]
    reserve = {"food": needs.remaining(w, k), "coins": 8}.get(a.item, 0)
    spare = (
        min(
            water.free_jar(w, k) + (water.available(w, p.town) if p.labor and p.health > 15 else 0),
            water.JAR,
            water.room(w, a.person),
        )
        if a.item == "water"
        else available(w, k, a.item) - reserve
    )
    b = p.bonds.get(a.person)
    score = p.traits.get("empathy", 50) + p.reputation.get(a.person, 0)
    if b:
        score += b.obligation * 8 + b.trust - b.resentment
    if k in a.pledged:
        score += 25
    return score, spare


def _consider(w: World, a: Appeal, k: str, *, submit: Submit) -> None:
    """A known neighbor can answer in advance. Being unable to act is not a refusal."""
    p = w.people[k]
    if p.age < 14 or not present(w, a, k) or a.person not in p.bonds or _obstacle(w, k, a):
        return

    score, spare = _offer(w, a, k)
    if score >= 75 and spare >= a.amount:
        submit(w, Task(actor=k, verb="volunteer", target=a.person, decision=a.source))
    elif score < 25 and spare > 0:
        submit(w, Task(actor=k, verb="refuse", target=a.person, decision=a.source))


def dispatch(w: World, a: Appeal, *, submit: Submit) -> None:

    if a.dispatched or w.at != a.due - H:
        raise Invalid("The delivery window is not open.")
    a.dispatched = True
    # Freeze offers before choosing a helper. Never use the player's labor or property.
    willing = []
    for k in a.witnesses:
        if (
            k in {a.representative, w.player}
            or k in a.informed
            or not present(w, a, k)
            or k in a.refused
            or w.people[k].age < 14
        ):
            continue
        if _obstacle(w, k, a):
            if (
                k in a.pledged
                and k not in a.blocked
                and k not in a.attempts
                and k not in w.tasks
                and k not in w.suspended
            ):
                submit(w, Task(actor=k, verb="explain", target=a.person, cause=a.source))
            continue
        score, spare = _offer(w, a, k)
        if spare > 0 and score >= 50:
            willing.append((score, k, spare))
    remaining = a.amount
    for _, k, spare in sorted(willing, reverse=True):
        quantity = min(remaining, spare)
        offer = Task(
            actor=k, verb="answer", target=a.person, item=a.item, units=quantity, cause=a.source
        )
        try:
            submit(w, offer)
        except Invalid as exc:
            w.emit(k, "blocked", f"{k} could not set out. {exc}", audience=[k], causes=[a.source])
            continue
        remaining -= offer.units
        if remaining <= 0:
            break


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
        _response(w, a, event, "request lapsed")
        return
    if (
        not a.revised
        and a.person != w.player
        and a.person not in w.tasks
        and a.person not in w.civic.imprisoned
        and max(requester.hunger, requester.thirst) < 3
    ):
        for k in a.blocked:
            if present(w, a, k) and k not in a.refused and requester.reputation.get(k, 0) >= 0:
                submit(w, Task(actor=a.person, verb="delay", target=k, cause=a.blocked[k]))
                return
    del w.appeals[a.person]
    for k in a.pledged:
        if k in a.refused or not w.people[k].alive or k in a.attempts:
            continue
        explained = k in a.blocked
        src = w.emit(
            a.person,
            "missed delivery" if explained else "unkept word",
            f"{k} failed to bring the promised {a.item}.",
            audience=[a.person, k] if present(w, a, k) else [a.person],
            causes=[a.source, *a.causes],
        )
        relationships.react(w, a.person, k, "impeded" if explained else "betrayal", src)
        a.causes.append(src)
    src = w.emit(
        a.person,
        "unmet",
        f"{a.person} still lacks {a.amount} {a.item}.",
        audience=[k for k in a.witnesses if k == a.person or present(w, a, k)],
        causes=[a.source, *a.causes],
    )
    _response(w, a, src, "unmet", a.peer)
