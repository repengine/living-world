"""What a particular person could learn, and which occurrences they can recall."""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

from . import DAY, Invalid, Record, agreements
from .claims import Evidence, Lead, Understanding, Unknown, learn
from .deliberation import remind
from .experience import Experience, History, current
from .recollection import Recollection, compact
from .recollection import recall as recall
from .requests import RequestMemory
from .ways import Directions

if TYPE_CHECKING:
    from .state import Event, Person, World


ACCUSATIONS = frozenset({"theft", "harm", "betrayal", "lie"})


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
    # A new reason can arrive while the earlier choice still occupies me.
    reconsider: int = 0
    awaiting: str = ""
    settled: int = 0

    @property
    def alleged_harm(self) -> bool:
        return self.kind in ACCUSATIONS


class OrderReport(Record):
    """One person's most recent evidence. Expiry cannot establish non-renewal."""

    town: str
    kind: str
    source: int
    at: int
    active: bool
    until: int = 0
    reporter: str = ""

    def current(self, at: int) -> bool:
        return self.active and (not self.until or at < self.until)


def record_order(
    w: World,
    n: str,
    kind: str,
    event: Event,
    active: bool,
    until: int = 0,
    *,
    witness: OrderReport | None = None,
    reporter: str = "",
) -> None:
    p = w.people[n]
    key = kind + " " + event.town
    old = p.order_reports.get(key)
    p.order_reports[key] = OrderReport(
        town=event.town,
        kind=kind,
        source=event.number,
        at=witness.at if witness else event.at,
        active=active,
        until=until,
        reporter=reporter,
    )
    if (p.hunger if kind == "grain" else p.thirst) and (active or old and old.active):
        remind(w, n, event.number)


class Memory(Understanding):
    order_reports: dict[str, OrderReport] = {}
    requests: dict[str, RequestMemory] = {}
    obligations: dict[int, agreements.Obligation] = {}
    memories: list[History] = []
    milestones: list[History] = []
    episodes: dict[str, list[History]] = {}
    recollections: dict[str, Recollection] = {}
    earlier_checks: dict[int, Recollection] = {}
    practice: dict[str, Experience] = {}
    # A childhood acquaintance with a trade can outlast the job itself.
    household_trades: dict[str, str] = {}
    examples: dict[str, dict[str, History]] = {}
    concerns: dict[str, Concern] = {}
    last_observed: int = 0
    losses: dict[str, int] = {}
    inheritances: dict[str, int] = {}

    def example(self, n: str, history: History) -> None:
        """A report can suggest a teacher. A demonstration can suggest trying the work."""
        trades = self.examples.setdefault(n, {})
        old = trades.get(history.skill)
        if old and old.occurrence != "reply" and history.occurrence != "lesson":
            return
        trades[history.skill] = history

    def check_history(self, w: World, n: str) -> None:
        person = w.people[n]
        for order_key, report in self.order_reports.items():
            event = w.current_event(report.source)
            if (
                report.kind not in {"water", "grain"}
                or report.town not in w.towns
                or order_key != report.kind + " " + report.town
                or not 0 < report.source <= w.serial
                or not 0 <= report.at <= w.at
                or report.until
                and (not report.active or report.until <= report.at)
                or report.reporter
                and report.reporter not in w.people
                or event
                and (
                    n not in event.audience
                    or event.at < report.at
                    or not report.reporter
                    and event.at != report.at
                    or event.town != report.town
                    or event.kind
                    not in {report.kind + " order", "water rights", "order inspection", "reply"}
                    or bool(report.reporter) != (event.kind == "reply")
                    or report.reporter
                    and event.actor != report.reporter
                )
            ):
                raise Invalid("An order report needs a dated observation or an attributed reply.")
        for town, chart in person.directions.items():
            for place, site in chart.destinations.items():
                if place.startswith("person:"):
                    _check_location(
                        w, n, place.removeprefix("person:"), town, site, chart.sources.get(place, 0)
                    )
        for key, obligation in self.obligations.items():
            obligation.check(w, n, key)
        for beneficiary, request in self.requests.items():
            request.check(w, n, beneficiary)
        for other, trades in self.examples.items():
            for skill, example in trades.items():
                example.check(w, n)
                if (
                    not skill
                    or other not in w.people
                    or n == other
                    or example.source != other
                    or example.other != other
                    or example.skill != skill
                    or example.shared != (example.occurrence != "sighting")
                    or example.occurrence not in {"lesson", "reply", "sighting"}
                    or (event := w.current_event(example.event))
                    and event.actor != other
                ):
                    raise Invalid("A possible teacher needs a personal source.")
        for other, account in self.recollections.items():
            account.check(w, n, other)
        for source, prior in self.earlier_checks.items():
            current_story = self.recollections.get(prior.episode.other)
            if (
                not prior.checked
                or prior.episode.event != source
                or not current_story
                or current_story.episode.event == source
            ):
                raise Invalid("A past verification must retain a distinct checked episode.")
            prior.check(w, n, prior.episode.other)
        for index, entry in person.record.items():
            entry.check(w, n, index)
        groups: tuple[Sequence[History], ...] = (
            self.memories,
            self.milestones,
            person.mailbox,
            *self.episodes.values(),
        )
        for group in groups:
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
    view = current(w, n, event)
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
    item = History.from_view(
        view,
        p.name,
        kind=kind,
        text=text,
        other=other,
        source=source or (previous.source if previous else view.actor),
        weight=max(
            weight,
            5 if milestone else 1,
            4 if kind in {"agreement", "contract", "loan"} else 1,
            previous.weight if previous else 1,
        ),
    )
    p.memories = [*[x for x in p.memories if x.event != event], item][-10:]
    if milestone or previous and previous.weight >= 5 and any(m.event == event for m in p.milestones):
        p.milestones = [*[x for x in p.milestones if x.event != event], item][-20:]
    if other:
        entries = [x for x in p.episodes.get(other, []) if x.event != event] + [item]
        p.episodes[other] = compact(p, entries)
    return item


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
    "application",
    "application read",
    "application withdrawn",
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


def _check_location(w: World, n: str, k: str, town: str, site: str, source: int) -> None:
    if k == n or k not in w.people or not 0 < source <= w.serial:
        raise Invalid("Missing sighting of this person.")
    if not (event := w.current_event(source)):
        return
    seen = event.for_viewer(n)
    if (
        not seen
        or seen.town != town
        or seen.site != site
        or not (
            seen.kind == "directions"
            and seen.actor == n
            and seen.counterparty == k
            or seen.kind == "sighting"
            and seen.actor == k
            or n in seen.met
            and k in seen.met
        )
    ):
        raise Invalid("A remembered location needs a sighting or encounter.")


def _locate(p: Person, other: str, e: Event) -> None:
    """Recognizing someone in sight or meeting in person supplies a dated lead."""
    chart = p.directions.setdefault(e.town, Directions())
    place = "person:" + other
    chart.destinations[place] = e.site
    chart.sources[place] = chart.seen = e.number


def observe(w: World, e: Event, practice: str = "", *, public: bool = False) -> None:
    if w.current_event(e.number) is not e or w.at != e.at:
        raise Invalid("Observe only a current occurrence.")
    if e.kind in {"grain order", "water order", "water rights"} and public:
        kind = e.kind.split()[0]
        # Grain runs through its last day. Water expires at the start of its last day.
        until = e.until + DAY if kind == "grain" and e.until else e.until
        for viewer in e.audience:
            record_order(w, viewer, kind, e, bool(until), until)
    if e.terms:
        agreements.heard(w, e, e.terms)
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
                note = _retain(p, seen, seen.kind, seen.text, seen.actor)
                if seen.actor and seen.kind == "sighting":
                    _locate(p, seen.actor, seen)
                    if seen.skill:
                        p.example(seen.actor, note)
    if practice:
        worker = w.people[e.actor]
        if practice != e.skill or e.actor not in e.audience or e.changes.get("hours", 0) >= 0:
            raise Invalid("A shift needs a participant and elapsed labor.")
        example = worker.practice.setdefault(practice, Experience())
        if example.settings and e.number <= example.latest:
            return
        item = _retain(worker, e, "work", e.text, weight=2)
        example.add(item, worker.work, -e.changes["hours"])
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
            _locate(p, other, e)
        speaker = e.actor if n != e.actor and e.actor in w.people else ""
        for other in company or [speaker]:
            experience = _retain(
                p,
                e,
                e.kind,
                e.text,
                other,
                milestone=e.kind in SIGNIFICANT,
            )
            if other == speaker and experience.shared and e.skill and e.kind in {"lesson", "reply"}:
                p.example(other, experience)
