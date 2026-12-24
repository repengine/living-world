"""What a particular person could learn, and which occurrences they can recall."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..domain import DAY, Invalid, Record
from .claims import Channel, Evidence, Lead, Understanding, Unknown, learn
from .ways import Directions

if TYPE_CHECKING:
    from .state import Event, Person, World


class History(Record):
    at: int
    event: int
    kind: str
    occurrence: str
    original: str = ""
    skill: str = ""
    other: str = ""
    text: str = ""
    via: Channel = "observation"
    source: str = ""
    place: str = ""
    site: str = ""
    weight: int = 1
    shared: bool = False

    def check(self, w: World, n: str) -> None:
        """Validate the observable occurrence while its frame is in hand."""
        if not 0 < self.event <= w.serial or not 0 <= self.at <= w.at or not self.occurrence:
            raise Invalid("An experience needs a dated source.")
        if occurrence := w.current_event(self.event):
            view = _perception(occurrence, n)
            if (
                not view
                or (
                    self.at,
                    self.occurrence,
                    self.original or self.text,
                    self.place,
                    self.site,
                    self.via,
                    self.skill,
                )
                != (view.at, view.kind, view.text, view.town, view.site, view.channel, view.skill)
                or self.shared
                != bool(self.other and self.other != n and n in view.met and self.other in view.met)
            ):
                raise Invalid("A memory cannot replace its observation.")


def _perception(e: Event, n: str) -> Event | None:
    if e.channel == "inference" and e.actor == n:
        return e
    return e.for_viewer(n)


class Experience(Record):
    first: int
    latest: int = 0
    last_at: int = 0
    trade: str
    count: int = 0
    hours: int = 0
    example: str = ""


class Concern(Record):
    event: int
    kind: str
    day: int
    due: int
    text: str
    last_review: int = 0
    response: str = ""
    revisits: int = 0
    questions: int = 0
    settled: int = 0


class Memory(Understanding):
    memories: list[History] = []
    milestones: list[History] = []
    episodes: dict[str, list[History]] = {}
    practice: dict[str, Experience] = {}
    concerns: dict[str, Concern] = {}
    last_observed: int = 0
    losses: dict[str, int] = {}
    inheritances: dict[str, int] = {}

    def check_history(self, w: World, n: str) -> None:
        person = w.people[n]
        if any(
            not 0 < event <= w.serial
            or (act := w.current_event(event)) is not None
            and (act.kind != "written" or act.actor != n)
            for event in person.record
        ):
            raise Invalid("A written note must refer to the act of writing.")
        for group in (self.memories, self.milestones, person.mailbox, *self.episodes.values()):
            if len({m.event for m in group}) != len(group):
                raise Invalid("A repeated reference cannot create an experience.")
            for m in group:
                m.check(w, n)
        if any(m.other != who for who, episodes in self.episodes.items() for m in episodes):
            raise Invalid("Mismatched encounter.")


def remember(
    w: World,
    n: str,
    event: int,
    kind: str,
    text: str,
    other: str = "",
    *,
    milestone: bool = False,
    source: str = "",
    weight: int = 1,
) -> History:
    """Interpret a current perception. Only the original observer can give it meaning."""
    occurrence = w.current_event(event)
    if not occurrence or occurrence.at != w.at:
        raise Invalid("A new memory needs a current occurrence.")
    view = _perception(occurrence, n)
    if (
        not view
        or n not in occurrence.audience
        and not (view.channel == "inference" and view.actor == n)
    ):
        raise Invalid("Interpret only what this person received.")
    return _retain(
        w.people[n], view, kind, text, other, milestone=milestone, source=source, weight=weight
    )


def _retain(
    p: Person,
    view: Event,
    kind: str,
    text: str,
    other: str = "",
    *,
    milestone: bool = False,
    source: str = "",
    weight: int = 1,
) -> History:
    """The event supplies the facts of perception. The interpretation may differ."""
    event = view.number
    if kind == "death" and other:
        p.losses.setdefault(other, event)
    previous = next((m for m in reversed(p.memories) if m.event == event), None)
    if other and (not previous or previous.other != other):
        previous = next((m for m in p.episodes.get(other, ()) if m.event == event), previous)
    # Reinterpreting an observed encounter can change its significance, never its date.
    item = History(
        at=view.at,
        occurrence=view.kind,
        original=view.text if view.text != text else "",
        skill=view.skill,
        event=event,
        kind=kind,
        other=other,
        text=text,
        via=view.channel,
        source=source or (previous.source if previous else view.actor),
        place=view.town,
        site=view.site,
        weight=max(weight, 5 if milestone else 1, previous.weight if previous else 1),
        shared=bool(other and other != p.name and other in view.met and p.name in view.met),
    )
    p.memories = [*[x for x in p.memories if x.event != event], item][-10:]
    if milestone or previous and previous.weight >= 5 and any(m.event == event for m in p.milestones):
        p.milestones = [*[x for x in p.milestones if x.event != event], item][-20:]
    if other:
        entries = [x for x in p.episodes.get(other, []) if x.event != event] + [item]
        if len(entries) > 6:
            # Keep the first encounter, recent exchanges and the strongest turning points.
            keep = {entries[0].event, entries[-1].event, entries[-2].event}
            top = sorted(
                (x for x in entries if x.event not in keep), key=lambda x: (-x.weight, -x.at, -x.event)
            )
            keep.update(x.event for x in top[:3])
            entries = [x for x in entries if x.event in keep]
        p.episodes[other] = entries
    return item


def recall(
    p: Memory, at: int, *, person: str = "", topic: str = "", limit: int = 3, mutual: bool = False
) -> list[History]:
    """Retrieve by person and circumstance across recent and long-term memory."""
    words = set(topic.casefold().split())
    if person:
        history = p.episodes.get(person, [])
    else:
        history = [*p.milestones, *p.memories]
    eligible = {
        x.event: x for x in history if x.at <= at and (not mutual or x.shared and x.other == person)
    }

    def relevance(x: History) -> tuple[int, int, int]:
        matches = len(set((x.kind + " " + x.text).casefold().split()) & words)
        age = max(0, at - x.at) // DAY
        return (4 * matches + x.weight + max(0, 5 - age // 4), x.at, x.event)

    return sorted(eligible.values(), key=relevance, reverse=True)[:limit]


def observed(w: World, n: str, event: int) -> bool:
    """Current events are contiguous. Across frames only retained evidence can be used."""
    if not event or n not in w.people:
        return False
    if occurrence := w.current_event(event):
        return n in occurrence.audience
    p = w.people[n]
    return any(
        x.event == event and x.via not in {"sight", "sound"} for x in [*p.memories, *p.milestones]
    )


# Daily business has a separate account. Keep changes and shared experiences legible.
PERSONAL = {
    "gift",
    "part delivery",
    "offered gift",
    "demonstrated method",
    "permission",
    "inscription",
    "journey",
    "return journey",
    "arrived",
    "learned",
    "blocked",
    "interruption",
    "illness",
    "cold night",
    "health warning",
    "worn clothes",
    "purchase",
    "sale",
    "clothing repair",
    "roof repair",
    "dependent meal",
    "accounts read",
    "letter sent",
    "letter received",
    "letter returned",
    "speech",
    "reply",
    "agreement",
    "declined",
    "invitation",
    "visit",
    "payment in kind",
    "joint work",
    "testimony",
    "correction",
    "allegation",
    "retraction",
    "document",
    "sentence",
    "release",
    "job accepted",
    "death",
    "birth",
    "adulthood",
    "partnership",
    "inheritance",
    "deprivation",
    "unkept word",
    "broken commitment",
    "contract",
    "freight notice",
    "loan",
    "lesson",
    "family notice",
    "theft",
    "aid",
    "trial",
}
SIGNIFICANT = {
    "death",
    "birth",
    "adulthood",
    "partnership",
    "inheritance",
    "job accepted",
    "sentence",
    "learned",
}


def _unidentified(p: Memory, n: str, view: Event) -> None:
    """Capture possible leads from this observer's prior experiences only."""
    occasion = view.occasion
    if not occasion:
        return
    leads: dict[str, Lead] = {}
    for m in reversed(p.memories):
        if (
            not m.other
            or m.other in {n, occasion.affected}
            or m.other in leads
            or not (m.shared or m.via == "sight")
            or m.site != occasion.site
            or m.place != occasion.town
            or m.at > view.at
        ):
            continue
        leads[m.other] = Lead(name=m.other, source=m.event, minute=m.at // 60, shared=m.shared)
    p.unknown[view.number] = Unknown(
        seen=view.number, occasion=occasion, text=view.text, leads=list(leads.values())
    )


def observe(w: World, e: Event, practice: str = "") -> None:
    if w.current_event(e.number) is not e or w.at != e.at:
        raise Invalid("Observe only a current occurrence.")
    for part in e.observations:
        for n in part.viewers:
            seen = e.for_viewer(n)
            if not seen:
                raise Invalid("An observation needs its own view.")
            p = w.people[n]
            if p.last_observed < e.number:
                if not seen.actor and seen.occasion:
                    _unidentified(p, n, seen)
                elif seen.actor and seen.occasion:
                    learn(
                        p,
                        seen.actor,
                        seen.occasion.action,
                        Evidence(
                            event=seen.number,
                            origin=seen.number,
                            author=n,
                            at=seen.at,
                            via=seen.channel,
                            statement=seen.text,
                            occasion=seen.occasion,
                            confidence=90,
                            transferable=True,
                        ),
                    )
                p.last_observed = e.number
                _retain(p, seen, seen.kind, seen.text, seen.actor)
    if practice:
        worker = w.people[e.actor]
        if practice != e.skill or e.actor not in e.audience or e.changes.get("hours", 0) >= 0:
            raise Invalid("A shift needs a participant and elapsed labor.")
        example = worker.practice.setdefault(practice, Experience(first=e.number, trade=worker.work))
        if e.number <= example.latest:
            return
        example.latest = e.number
        example.last_at = e.at
        example.count += 1
        example.hours -= e.changes["hours"]
        example.example = e.text
        # Preserve a representative memory every time the setting of the work changes.
        if example.count == 1 or worker.routine.last_skill != practice or worker.work != example.trade:
            example.trade = worker.work
            _retain(worker, e, "work", e.text, weight=2)
        return
    if not e.met and e.kind not in PERSONAL:
        return
    for n in e.audience:
        p = w.people[n]
        if not p.alive or p.last_observed >= e.number:
            continue
        p.last_observed = e.number
        company = [k for k in e.met if k != n] if n in e.met else []
        if (
            e.kind in {"death", "birth", "inheritance", "partnership"}
            and n != e.actor
            and not company
            and e.actor not in p.bonds
            and e.channel == "notice"
        ):
            continue
        for other in company:
            p.addresses[other] = e.town
            chart = p.directions.setdefault(e.town, Directions())
            place = "person:" + other
            chart.destinations[place] = e.site
            chart.sources[place] = chart.seen = e.number
        speaker = e.actor if n != e.actor and e.actor in w.people else ""
        for other in company or [speaker]:
            _retain(
                p,
                e,
                e.kind,
                e.text,
                other,
                milestone=e.kind in SIGNIFICANT,
            )
