"""What a particular person could learn, and which occurrences they can recall."""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal

from pydantic import Field

from ..domain import DAY, Invalid, Record
from .ways import Directions

if TYPE_CHECKING:
    from .state import Event, World

Channel = Literal["sight", "sound", "observation", "notice", "letter", "report", "account", "inference"]


class Evidence(Record):
    event: int
    origin: int
    at: int
    author: str
    via: Channel
    statement: str
    confidence: int = Field(ge=0, le=100)
    supports: bool = True
    withdrawn: int = 0


class Belief(Record):
    subject: str
    issue: str
    evidence: list[Evidence] = []
    status: Literal["uncertain", "likely", "doubted", "contested", "withdrawn"] = "uncertain"
    confidence: int = 50

    def review(self) -> None:
        """Copies of one report cannot corroborate one another."""
        best: dict[int, Evidence] = {}
        for e in self.evidence:
            if e.withdrawn:
                continue
            old = best.get(e.origin)
            if old is None or old.confidence < e.confidence:
                best[e.origin] = e
        yes = sum(e.confidence for e in best.values() if e.supports)
        no = sum(e.confidence for e in best.values() if not e.supports)
        self.confidence = max(0, min(100, 50 + (yes - no) // 2))
        if not best:
            self.status = "withdrawn"
        elif yes and no:
            self.status = "contested"
        elif self.confidence >= 70:
            self.status = "likely"
        elif self.confidence <= 30:
            self.status = "doubted"
        else:
            self.status = "uncertain"


class History(Record):
    at: int
    event: int
    kind: str
    other: str = ""
    text: str = ""
    via: Channel = "observation"
    source: str = ""
    place: str = ""
    site: str = ""
    weight: int = 1
    shared: bool = False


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


class Memory(Record):
    memories: list[History] = []
    milestones: list[History] = []
    episodes: dict[str, list[History]] = {}
    beliefs: dict[str, Belief] = {}
    practice: dict[str, Experience] = {}
    concerns: dict[str, Concern] = {}
    last_observed: int = 0
    losses: dict[str, int] = {}


def remember(
    p: Memory,
    at: int,
    event: int,
    kind: str,
    text: str,
    other: str = "",
    *,
    milestone: bool = False,
    via: Channel = "observation",
    source: str = "",
    place: str = "",
    site: str = "",
    weight: int = 1,
    shared: bool = False,
) -> None:
    if event <= 0:
        raise Invalid("A memory needs an occurrence.")
    if kind == "death" and other:
        p.losses.setdefault(other, event)
    previous = next((m for m in reversed(p.memories) if m.event == event), None)
    if other and (not previous or previous.other != other):
        previous = next((m for m in p.episodes.get(other, ()) if m.event == event), previous)
    # Reinterpreting an observed encounter can change its significance, never its date.
    item = History(
        at=previous.at if previous else at,
        event=event,
        kind=kind,
        other=other,
        text=text,
        via=via,
        source=source or (previous.source if previous else ""),
        place=place or (previous.place if previous else ""),
        site=site or (previous.site if previous else ""),
        weight=max(weight, 5 if milestone else 1, previous.weight if previous else 1),
        shared=shared or bool(previous and previous.shared and previous.other == other),
    )
    p.memories = [*[x for x in p.memories if x.event != event], item][-10:]
    if milestone:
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


def learn(p: Memory, subject: str, issue: str, e: Evidence) -> Belief:
    key = subject + " / " + issue
    view = p.beliefs.setdefault(key, Belief(subject=subject, issue=issue))
    if all(x.event != e.event for x in view.evidence):
        view.evidence.append(e)
        if len(view.evidence) > 12:
            # Preserve a direct witness over repeated retellings.
            oldest = min(view.evidence, key=lambda x: (not x.withdrawn, x.confidence, x.at))
            view.evidence.remove(oldest)
        view.review()
    return view


def withdraw(p: Memory, origin: int, source: int) -> None:
    for view in p.beliefs.values():
        updated = False
        for e in view.evidence:
            if e.origin == origin and not e.withdrawn:
                e.withdrawn = source
                updated = True
        if updated:
            view.review()


def observed(w: World, n: str, event: int) -> bool:
    """Current events are contiguous. Across frames only retained evidence can be used."""
    if not event or n not in w.people:
        return False
    if w.events:
        offset = event - w.events[0].number
        if 0 <= offset < len(w.events) and w.events[offset].number == event:
            return n in w.events[offset].audience
    p = w.people[n]
    return any(x.event == event for x in [*p.memories, *p.milestones])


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


def observe(w: World, e: Event, practice: str = "") -> None:
    for part in e.observations:
        for n in part.viewers:
            seen = e.for_viewer(n)
            if not seen:
                raise Invalid("An observation needs its own view.")
            p = w.people[n]
            if p.last_observed < e.number:
                p.last_observed = e.number
                remember(
                    p,
                    seen.at,
                    seen.number,
                    seen.kind,
                    seen.text,
                    seen.actor,
                    source=seen.actor,
                    via=seen.channel,
                    place=seen.town,
                    site=seen.site,
                )
    if practice:
        worker = w.people[e.actor]
        if e.actor not in e.audience or e.changes.get("hours", 0) >= 0:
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
            remember(worker, e.at, e.number, "work", e.text, place=e.town, site=e.site, weight=2)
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
            remember(
                p,
                e.at,
                e.number,
                e.kind,
                e.text,
                other,
                source=e.actor,
                via=e.channel,
                place=e.town,
                site=e.site,
                shared=bool(company),
                milestone=e.kind in SIGNIFICANT,
            )
