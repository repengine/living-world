"""Separate the people involved in an encounter from anyone else who notices it."""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from pydantic import Field

from . import Invalid, Record, rations
from .claims import Occasion
from .presence import witness

if TYPE_CHECKING:
    from .state import Event, World


Volume = Literal["private", "conversational", "projected"]


class Reach(Record):
    """Maximum distances in metres under ordinary conditions in this setting."""

    recognition: int = Field(ge=1)
    conversation: int = Field(ge=1)
    call: int = Field(ge=1)


class Boundary(Record):
    """Line of sight and sound between places, independent of the walking route."""

    metres: int = Field(ge=1)
    sight: bool = True
    sound: bool = True


@dataclass(frozen=True)
class Signal:
    """The public part of an action. Neither an agreement nor a private balance belongs here."""

    visible: str
    words: str = ""
    volume: Volume = "private"
    unidentified: str = ""
    issue: str = ""
    affected: str = ""
    demonstration: str = ""
    products: tuple[str, ...] = ()

    def occasion(self, at: int, town: str, site: str) -> Occasion | None:
        if not self.issue:
            return None
        return Occasion(
            minute=at // 60, town=town, site=site, action=self.issue, affected=self.affected
        )


class Observation(Record):
    channel: Literal["sight", "sound"]
    actor: str = ""
    text: str
    viewers: list[str]
    skill: str = ""
    products: tuple[str, ...] = ()


def audience(
    w: World, actor: str, town: str, names: list[str] | None, public: bool, site: str = ""
) -> list[str]:
    explicit = set(names if names is not None else ([actor] if actor in w.people else []))
    if not explicit <= w.people.keys():
        raise Invalid("Missing source or witness")
    if public:
        # An entry may be public in the historical record without having a
        # known place of publication. That is no evidence of anyone seeing it.
        if not site:
            return []
        if site not in w.ways.get(town, {}):
            raise Invalid("A public observation needs a physical location.")
        explicit.update(w.people)
    return sorted(
        n
        for n in explicit
        if town
        and witness(w, n, town, site)
        or (
            n == actor
            and w.people[n].town == town
            and (not site or w.people[n].site == site)
            and (not public or not w.people[n].alive and names is not None and n in names)
        )
    )


def encounter(w: World, event: Event, company: list[str] | None) -> list[str]:
    """Name actual partners. Seeing a transaction or owning an account confers no contact."""
    if event.channel not in {"observation", "report"} or not event.site:
        return []
    if company is not None:
        named = company
    elif event.counterparty:
        named = [event.actor, event.counterparty]
    else:
        return []
    participants = [
        k for k in dict.fromkeys(named) if k in event.audience and witness(w, k, event.town, event.site)
    ]
    return participants if len(participants) > 1 else []


def boundary(w: World, town: str, here: str, there: str) -> Boundary | None:
    sites = w.ways.get(town, {})
    if here not in sites or there not in sites:
        return None
    return sites[here].lines.get(there) or sites[there].lines.get(here)


def visible(w: World, town: str, here: str, there: str) -> bool:
    if here == there:
        return True
    line = boundary(w, town, here, there)
    return bool(line and line.sight and line.metres <= w.reach.recognition)


def _perceive(w: World, event: Event, there: str, signal: Signal) -> Observation | None:
    near = event.site == there
    line = None if near else boundary(w, event.town, event.site, there)
    seen = visible(w, event.town, event.site, there)
    hearing = w.reach.call if signal.volume == "projected" else w.reach.conversation
    audible = near or bool(line and line.sound and line.metres <= hearing)
    if signal.words and signal.volume != "private" and audible:
        actor = event.actor if seen else ""
        line_text = f"{actor or 'Someone'} said, “{signal.words}”"
        return Observation(channel="sound", actor=actor, text=line_text, viewers=[])
    if seen and signal.visible:
        return Observation(
            channel="sight",
            actor=event.actor,
            text=signal.visible,
            viewers=[],
            skill=signal.demonstration,
            products=signal.products,
        )
    return None


def handoff(sender: str, recipient: str) -> Signal:
    return Signal(f"{sender} handed something to {recipient}.")


def _glimpses(w: World, event: Event, signal: Signal) -> list[Observation]:
    check = event.check
    if not check:
        raise Invalid("Uncertain recognition needs a recorded check.")
    named = Observation(channel="sight", actor=event.actor, text=signal.visible, viewers=[])
    partial = Observation(channel="sight", text=signal.unidentified, viewers=[])
    for n, part in {**check.comparisons, event.counterparty: check}.items():
        if not n or n in event.audience or not witness(w, n, event.town):
            continue
        if not visible(w, event.town, event.site, w.people[n].site):
            continue
        if part.result == "cost":
            partial.viewers.append(n)
        elif part.result == "setback":
            named.viewers.append(n)
    return [part for part in (named, partial) if part.viewers]


def demand(w: World, n: str, products: Collection[str]) -> tuple[int, ...]:
    """Current, personally heard reasons someone might need a product."""
    p = w.people[n]
    requests = (a.latest for a in p.requests.values() if a.item in products and a.may_answer(w.at))
    commitments = (
        a.meeting.event
        for a in p.obligations.values()
        if a.terms.item in products and a.terms.before > w.at and a.expects_action(n)
    )
    return tuple(sorted({*requests, *commitments}))


def _attending(w: World, n: str, worker: str, signal: Signal) -> bool:
    """Notice a relevant demonstration. Seeing the technique never shows its return."""
    skill = signal.demonstration
    if n == w.player and w.watching("sighting", signal.visible):
        return True
    p = w.people[n]
    if (old := p.examples.get(worker, {}).get(skill)) and old.occurrence != "reply":
        return False
    d = p.development
    if (aim := d.active("mastery")) and aim.subject == skill:
        return True
    if d.openings_to_learn(skill, p.skills.get(skill, 0), w.at):
        return True
    if not signal.products or n == w.player or p.skills.get(skill) or skill in w.economy.familiar:
        return False
    if "food" in signal.products and (p.hunger or rations.need(w, n)):
        return True
    return bool(demand(w, n, signal.products))


def observe(w: World, event: Event, signal: Signal | None) -> list[Observation]:
    """Record only what escaped the exchange, once per observer at the time."""
    if (
        not event.site
        or event.actor not in event.audience
        or not witness(w, event.actor, event.town, event.site)
    ):
        return []
    if signal is None:
        # A ledger movement can be a distant release or an indirect donation.
        # Only the recorded encounter establishes a visible personal delivery.
        m = event.movement
        if not m or event.actor != m.sender or m.recipient not in event.met:
            return []
        signal = handoff(m.sender, m.recipient)
    if signal.unidentified:
        return _glimpses(w, event, signal)
    if signal.demonstration and (event.kind != "work" or event.skill != signal.demonstration):
        raise Invalid("Visible practice must match the activity.")
    if signal.products and (
        not signal.demonstration or any(event.changes.get(item, 0) <= 0 for item in signal.products)
    ):
        raise Invalid("A visible product needs matching output.")
    local: dict[str, Observation | None] = {}
    for n, p in w.people.items():
        if n in event.audience or not witness(w, n, event.town):
            continue
        if signal.demonstration and not _attending(w, n, event.actor, signal):
            continue
        if p.site not in local:
            local[p.site] = _perceive(w, event, p.site, signal)
        if view := local[p.site]:
            view.viewers.append(n)
    return [part for part in local.values() if part]
