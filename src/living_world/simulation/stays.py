"""Signed overnight access confers a place to sleep, never title or store access."""

import re

from ..domain.accounts import transfer
from ..domain.presence import capable_adult, present
from ..domain.resources import RoomOffer
from ..domain.state import DAY, Invalid, Task, World, timestamp
from ..domain.ties import Stay
from ..domain.ways import RoomReport
from . import accommodation, directions

VERBS = {"lodge", "check out", "list rooms"}


def booking(n: str, label: str, seen: RoomReport) -> Task:
    return Task(
        actor=n,
        verb="lodge",
        item=label,
        target=seen.offer.host,
        room=seen,
        agreement=seen.offer.source,
        anchored=True,
    )


def parse(w: World, n: str, text: str) -> Task | None:
    if text == "check out":
        return Task(actor=n, verb=text)
    if text.startswith("lodge at "):
        name = text.removeprefix("lodge at ")
        options = [
            booking(n, label, r)
            for label, r in directions.preview(w, n).rooms.items()
            if name and name in {label.casefold(), r.sign.casefold()}
        ]
        if len(options) != 1:
            raise Invalid("Choose one place from the room notices.")
        return options[0]
    if match := re.fullmatch(r"(?:list rooms for ([1-9]\d{0,6})|withdraw rooms)(?: at (.+))?", text):
        p = w.people[n]
        owned = [
            label
            for label, h in w.economy.homes.items()
            if h.owner == n
            and h.town == p.town
            and (label.casefold() == match[2] if match[2] else label == p.home)
        ]
        if len(owned) != 1:
            raise Invalid("Name a property you own here.")
        return Task(actor=n, verb="list rooms", item=owned[0], limit=int(match[1] or 0))
    return None


def status(w: World, n: str) -> str:
    if stay := w.society.stays.get(n):
        return f"You have a place at {stay.home} until {timestamp(stay.until)}. Check out early to give it up."
    return ""


def notices(w: World, n: str) -> str:
    p = w.people[n]
    lines = [status(w, n)] if n in w.society.stays else []
    for label, seen in sorted(directions.preview(w, n).rooms.items()):
        vacancy = "Ask at the door about space."
        if seen.places is not None:
            vacancy = (
                f"{seen.places} free when seen at {timestamp(seen.at)}."
                if seen.dry
                else f"The roof was leaking at {timestamp(seen.at)}. No dry beds."
            )
        lines.append(
            f"{label} at {seen.site}. {seen.offer.host} asks {seen.offer.fee} coins for a day. {vacancy} "
            f"{'Lodge' if p.site == seen.site else 'Travel for lodge'} at {label}."
        )
    if any(h.owner == n and h.town == p.town for h in w.economy.homes.values()):
        lines.append(
            "At your property you can list rooms for a price or withdraw rooms. Name the property after 'at'."
        )
    return " ".join(lines) or "You have seen no notices offering rooms here."


def bind(w: World, t: Task, *, starting: bool = False) -> None:
    n, k, label = t.actor, t.target, t.item
    h = w.economy.homes.get(label)
    if (
        not h
        or not t.room
        or not h.offer
        or t.room.offer != h.offer
        or t.room.site != h.site
        or h.owner != k
        or h.offer.host != k
        or k == n
        or not capable_adult(w, h.town, k)
        or not present(w, k, h.town, h.site)
        or not present(w, n, h.town, h.site)
    ):
        raise Invalid("The advertised terms or the host are unavailable here.")
    if t.units != 1 or n in w.society.stays or w.people[n].home == label:
        raise Invalid("Choose one overnight place away from your own household.")
    if not accommodation.vacant(w, label, [n]):
        raise Invalid("There is no dry bed available.")
    due = {n: {"coins": h.offer.fee}}
    if starting:
        if k == w.player and w.signatures.get("rooms " + label) != str(h.offer.source):
            raise Invalid("The host must confirm this offer.")
        t.receive(k, "obligation")
        t.holds = due
    elif t.holds != due or t.participants != [k]:
        raise Invalid("The handoff requires the host and the agreed payment.")


def _advertise(w: World, t: Task) -> None:
    n, label = t.actor, t.item
    h = w.economy.homes.get(label)
    if (
        not h
        or h.owner != n
        or not capable_adult(w, h.town, n)
        or not present(w, n, h.town, h.site)
        or t.limit < 0
        or not (t.limit or h.offer)
    ):
        raise Invalid("Only the owner here can change the room notice.")
    text = (
        f"{n} offers spare beds at {label} for {t.limit} coins a day."
        if t.limit
        else f"{n} took down the room notice at {label}."
    )
    source = w.emit(n, "room notice", text, public=True, causes=[h.offer.source] if h.offer else [])
    h.offer = RoomOffer(host=n, fee=t.limit, source=source) if t.limit else None
    w.signatures.pop("rooms " + label, None)
    if n == w.player and t.limit:
        w.signatures["rooms " + label] = str(source)
    directions.learn(w, n)


def _end(w: World, n: str) -> None:
    s = w.society.stays.pop(n)
    w.emit(n, "room released", f"The stay at {s.home} ended.", audience=[n], causes=[s.source])


def expire(w: World) -> None:
    for n in sorted(w.society.stays):
        if w.society.stays[n].until <= w.at:
            _end(w, n)


def complete(w: World, t: Task) -> None:
    t.require_completion(w)
    n = t.actor
    if t.verb == "list rooms":
        _advertise(w, t)
    elif t.verb == "check out":
        if n not in w.society.stays:
            raise Invalid("There is no current stay to end.")
        _end(w, n)
    elif t.verb == "lodge" and t.room:
        bind(w, t)
        offer = t.room.offer
        k = offer.host
        until = w.at + DAY
        transfer(w, n, k, "coins", offer.fee)
        source = w.emit(
            n,
            "room let",
            f"{n} paid {k} {offer.fee} coins to stay at {t.item} until {timestamp(until)}.",
            audience=[n, k],
            counterparty=k,
            changes={"coins": -offer.fee, "beds": 1},
            until=until,
            causes=[offer.source, t.room.source],
            movement=w.assistance(n, k, "coins", offer.fee),
        )
        w.society.stays[n] = Stay(
            home=t.item, site=t.room.site, offer=offer, source=source, admitted=w.at, until=until
        )
    else:
        raise Invalid("Choose a room notice.")
