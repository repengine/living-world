"""A participant's copy of terms. An unseen outcome cannot edit that copy."""

from __future__ import annotations

from typing import TYPE_CHECKING

from . import DAY, Invalid, Record
from .calendar import timestamp
from .experience import History, current

if TYPE_CHECKING:
    from .state import Event, Person, World


class Agreement(Record):
    """Only what the parties told each other. No stocks or future performance."""

    kind: str
    item: str
    wording: str
    before: int
    units: int = 1


class Obligation(Record):
    terms: Agreement
    meeting: History
    progress: list[History] = []
    setbacks: dict[str, History] = {}

    @property
    def agreed(self) -> bool:
        return self.meeting.occurrence != "invitation"

    def expects_action(self, n: str) -> bool:
        if not self.agreed or self.terms.kind == "employment":
            return False
        if self.terms.kind == "pledge":
            return self.meeting.source != n
        return not any(step.source == n for step in self.progress)

    def reminder(self) -> str:
        due = timestamp(self.terms.before)
        text = self.terms.wording
        if not self.agreed:
            return f"{text} Pending until {due}."
        if self.terms.kind == "pledge":
            count = sum(step.exchange.amount for step in self.progress if step.exchange)
            text += f" {count} of {self.terms.units} delivered."
        if self.terms.kind == "project" and self.progress:
            text += " " + " ".join(step.text for step in self.progress)
        return f"{text} Last agreed at {self.meeting.site}. Finish before {due}."

    def check(self, w: World, n: str, source: int) -> None:
        meeting = self.meeting
        meeting.check(w, n)
        origin = w.current_event(source)
        if (
            not meeting.shared
            or meeting.other not in w.people
            or meeting.other == n
            or source != meeting.event
            or meeting.occurrence not in {"invitation", "accepted", "contract"}
            or meeting.source not in {n, meeting.other}
            or not self.terms.wording
            or self.terms.units < 1
            or self.terms.before <= meeting.at
            or self.terms.before % DAY
            or origin
            and (origin.terms != self.terms or meeting.source != origin.actor)
        ):
            raise Invalid("An obligation needs terms heard at the original meeting.")
        for who, block in self.setbacks.items():
            block.check(w, n)
            e = w.current_event(block.event)
            if (
                block.occurrence not in {"blocked", "impediment"}
                or block.event <= source
                or block.source != who
                or who not in {n, meeting.other}
                or block.other != meeting.other
                or e
                and (source not in e.causes or who != e.actor)
            ):
                raise Invalid("An impediment needs personal evidence of this attempt.")
        credited: set[str] = set()
        last = source
        paid = 0
        for step in self.progress:
            step.check(w, n)
            e = w.current_event(step.event)
            if (
                not self.agreed
                or step.event <= last
                or step.at < meeting.at
                or step.at >= self.terms.before
                or step.other != meeting.other
                or step.source not in {n, meeting.other}
                or e
                and (source not in e.causes or step.source != e.actor)
            ):
                raise Invalid("Progress must follow from a witnessed part of this agreement.")
            if self.terms.kind == "pledge":
                transfer = step.exchange
                if (
                    step.occurrence != "part delivery"
                    or not transfer
                    or transfer.item != self.terms.item
                    or transfer.amount <= 0
                    or transfer.received != (n == meeting.source)
                ):
                    raise Invalid("A part payment needs the agreed exchange.")
                paid += transfer.amount
                if paid >= self.terms.units:
                    raise Invalid("The promised amount is already accounted for.")
            elif (
                self.terms.kind != "project"
                or step.occurrence != "contribution"
                or step.source in credited
            ):
                raise Invalid("A contribution needs distinct work.")
            credited.add(step.source)
            last = step.event


def open_business(p: Person, at: int) -> list[Obligation]:
    """A known deadline passes even if the parties never meet again."""
    return [
        entry
        for entry in p.obligations.values()
        if entry.terms.before > at and entry.meeting.other not in p.losses
    ]


def heard(w: World, event: Event, terms: Agreement) -> None:
    if len(event.met) != 2 or event.actor not in event.met:
        raise Invalid("The terms must reach both parties.")
    for n in event.met:
        p = w.people[n]
        other = next(k for k in event.met if k != n)
        meeting = History.from_view(current(w, n, event.number), n, other=other)
        p.obligations = {a.meeting.event: a for a in open_business(p, w.at)}
        p.obligations[event.number] = Obligation(terms=terms.model_copy(), meeting=meeting)


def update(w: World, source: int, result: int) -> None:
    """Credit, release or supersede a particular agreement for its actual audience."""
    event = w.current_event(result)
    if not event or event.at != w.at or source not in event.causes:
        raise Invalid("An update needs the original transaction and its result.")
    if event.kind not in {
        "blocked",
        "impediment",
        "declined",
        "withdrawal",
        "accepted",
        "part delivery",
        "pledge kept",
        "contribution",
        "joint work",
        "project displaced",
        "void agreement",
        "lapsed contract",
        "service",
        "work unavailable",
        "property located",
        "estate collection",
        "property collection",
    }:
        raise Invalid("That event cannot settle a private undertaking.")
    for n in event.audience:
        known = w.people[n].obligations
        if not (entry := known.get(source)):
            continue
        if event.kind in {"blocked", "impediment"}:
            view = current(w, n, result)
            entry.setbacks[event.actor] = History.from_view(view, n, other=entry.meeting.other)
        elif event.kind in {"part delivery", "contribution"}:
            view = current(w, n, result)
            entry.progress.append(History.from_view(view, n, other=entry.meeting.other))
        else:
            del known[source]
