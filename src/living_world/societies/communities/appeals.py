"""A request stays open in the world, whether witnessed, answered or ignored."""

from __future__ import annotations

from . import kin, social
from .accounts import available, transfer
from .state import Appeal, H, Invalid, World, timestamp


def present(w: World, a: Appeal, n: str) -> bool:
    return (
        n in a.witnesses and n != a.person and kin.near(w, n, a.person) and w.people[n].town == a.town
    )


def open_request(w: World, n: str, item: str, amount: int, peer: str = "") -> None:
    p = w.people[n]
    if n in w.appeals or n in w.travel or p.away or not p.alive:
        raise Invalid("One local request at a time.")
    if item not in {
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
    }:
        raise Invalid("Name a tradable supply.")
    if peer and (peer not in w.people or not kin.near(w, n, peer)):
        raise Invalid("You need a listener nearby.")
    if not peer:
        # Inhabitants ask their own contacts first. An open appeal reaches the local market.
        contacts = [
            k for k, b in p.bonds.items() if kin.near(w, n, k) and b.trust > 5 and b.resentment < 15
        ]
        if contacts and p.traits.get("pride", 50) > 55:
            peer = max(contacts, key=lambda k: p.bonds[k].trust + p.bonds[k].affection)
    deadline = w.at + 18 * H
    evidence = p.danger_event if item == "food" else p.formation
    src = w.emit(
        n,
        "appeal",
        f"{n} asks {'you' if peer == w.player and peer else peer or 'the market'} for {amount} {item} by {timestamp(deadline)}.",
        audience=[n, peer] if peer else [n],
        public=not peer,
        urgent=bool(peer),
        until=deadline,
        causes=[evidence],
    )
    w.appeals[n] = Appeal(
        person=n,
        item=item,
        amount=amount,
        town=p.town,
        source=src,
        due=deadline,
        witnesses=w.events[-1].audience,
    )
    w.next_appeal[n] = w.day + 7


def act(w: World, n: str, verb: str, item: str, target: str, units: int) -> bool:
    if verb == "request":
        open_request(w, n, item, units, target)
        return True
    if verb not in {"answer", "refuse", "volunteer"}:
        return False
    a = w.appeals.get(target)
    if not a or not present(w, a, n) or n in a.refused:
        raise Invalid("There is no current request you can answer.")
    if item and item != a.item:
        raise Invalid("That is not what was requested.")
    if verb == "answer":
        quantity = min(a.amount, units)
        transfer(w, n, target, a.item, quantity)
        a.amount -= quantity
        src = w.emit(
            n,
            "assistance",
            f"{n} brings {target} {quantity} {a.item}.",
            audience=[n, target],
            changes={a.item: quantity},
            causes=[a.source, *a.causes],
        )
        social.react(w, target, n, "aid", src)
        a.causes.append(src)
        if not a.amount:
            del w.appeals[target]
            w.emit(
                target,
                "resolved",
                f"{target}'s request for {a.item} has been met.",
                audience=[k for k in a.witnesses if k == target or kin.near(w, k, target)],
                causes=a.causes,
            )
    elif verb == "refuse":
        a.refused.append(n)
        src = w.emit(
            n, "refusal", f"{n} declines to help {target}.", audience=[n, target], causes=[a.source]
        )
        social.react(w, target, n, "betrayal" if n in a.pledged else "refusal", src)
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
    return True


def request_help(w: World) -> None:
    # Harm, depletion and a broken tool create needs. No appeal calendar or required crisis.
    for n in w.living():
        p = w.people[n]
        if (
            n == w.player
            or n in w.travel
            or n in w.appeals
            or p.age < 12
            or w.next_appeal.get(n, 0) > w.day
            or n in w.civic.imprisoned
        ):
            continue
        if p.hunger >= 2 and p.inventory.get("food", 0) < 2:
            open_request(w, n, "food", 2)
        elif w.economy.tools.get(n):
            gear = w.economy.assets[w.economy.tools[n]]
            if (
                gear.owner == n
                and gear.condition <= 1
                and gear.original
                and not p.inventory.get("parts", 0)
                and not w.economy.stock[p.town + " market"].get("parts", 0)
            ):
                open_request(w, n, "parts", 1)


def settle(w: World, a: Appeal) -> None:
    # Freeze offers first. Never presume access to the player's time or property.
    willing = []
    for k in a.witnesses:
        if k == w.player or not present(w, a, k) or k in a.refused or w.people[k].age < 14:
            continue
        p = w.people[k]
        reserve = {"food": 3, "coins": 8}.get(a.item, 0)
        spare = available(w, k, a.item) - reserve
        b = p.bonds.get(a.person)
        reason = p.traits.get("empathy", 50) + (b.obligation * 8 + b.trust - b.resentment if b else 0)
        if spare > 0 and reason >= 50:
            willing.append((reason, k, spare))
    for _, k, spare in sorted(willing, reverse=True):
        act(w, k, "answer", a.item, a.person, spare)
        if a.person not in w.appeals:
            return
    del w.appeals[a.person]
    for k in a.pledged:
        if k not in a.refused and w.people[k].alive:
            src = w.emit(
                a.person,
                "unkept word",
                f"{k} failed to bring the promised {a.item}.",
                audience=[k, a.person],
                causes=[a.source, *a.causes],
            )
            social.react(w, a.person, k, "betrayal", src)
    w.emit(
        a.person,
        "unmet",
        f"{a.person} still lacks {a.amount} {a.item}.",
        audience=[k for k in a.witnesses if k == a.person or kin.near(w, k, a.person)],
        causes=[a.source, *a.causes],
    )
