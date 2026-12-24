"""Retrieve personal episodes using current circumstances and unresolved questions."""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from itertools import islice
from typing import TYPE_CHECKING

from . import DAY, Invalid, Record
from .calendar import timestamp
from .experience import NOTE_LIMIT, History

if TYPE_CHECKING:
    from .state import Person, World


@dataclass
class Cues:
    events: set[int] = field(default_factory=set)
    people: set[str] = field(default_factory=set)
    skills: set[str] = field(default_factory=set)
    words: set[str] = field(default_factory=set)

    def associate(self, activity: str, other: str, source: int) -> None:
        if activity:
            self.skills.add(activity)
        if other:
            self.people.add(other)
        if source:
            self.events.add(source)


def situation(w: World, n: str) -> Cues:
    """Only terms a party has received can make that undertaking salient."""
    cues = Cues()
    for agreement in w.society.offers:
        if agreement.accepted and n in (agreement.actor, agreement.target):
            other = agreement.actor if n == agreement.target else agreement.target
            cues.associate(agreement.item, other, agreement.accepted)
    for job in w.economy.contracts:
        if n in (job.worker, job.employer):
            associate = job.worker if n == job.employer else job.employer
            cues.associate(job.task, associate, job.source)
    for assignments in (w.tasks, w.suspended, w.travel):
        if task := assignments.get(n):
            cues.associate(task.item, task.target, task.agreement)
    return cues


def _episodes(p: Person, person: str) -> Iterator[History]:
    if person:
        yield from p.episodes.get(person, ())
        return
    for impression in p.development.outlook.values():
        for appraisal in impression.evidence:
            yield appraisal.experience
    for work in p.practice.values():
        for setting in work.settings:
            yield setting.start
            if setting.recent:
                yield setting.recent
    for episodes in p.episodes.values():
        yield from episodes
    yield from p.milestones
    yield from p.memories


def _terms(text: str) -> set[str]:
    return set(re.findall(r"[\w'-]{3,}", text.casefold()))


def _current(p: Person, at: int, topic: str, context: Cues | None) -> Cues:
    cues = Cues(words=_terms(topic))
    if context:
        cues.events.update(context.events)
        cues.people.update(context.people)
        cues.skills.update(context.skills)
    cues.people.update(k for k, due in p.debts.items() if due)
    if p.routine.last_skill:
        cues.skills.add(p.routine.last_skill)
    if p.mentorship:
        cues.associate(p.mentorship.skill, p.mentorship.teacher, p.mentorship.source)
    for person, concern in p.concerns.items():
        if not concern.settled:
            cues.associate("", person, concern.event)
    for feeling in p.development.feeling(at // DAY):
        cues.events.add(feeling.event)
    if context:
        for issue, prior in p.development.outlook.items():
            if prior.confidence and any(skill in _terms(issue) for skill in cues.skills):
                cues.events.add(prior.event)
    for aim in p.development.aims.values():
        if aim.stage == "active":
            cues.associate(aim.subject, aim.subject, aim.latest)
    return cues


def _score(m: History, p: Person, at: int, cues: Cues) -> tuple[int, int, int]:
    matches = len(_terms(m.kind + " " + m.text) & cues.words) if cues.words else 0
    age = (at - m.at) // DAY
    significance = (
        m.weight
        + 4 * matches
        + 15 * int(m.event in cues.events)
        + 6 * int(m.other in cues.people)
        + 5 * int(m.skill in cues.skills)
        + 4 * int(bool(m.site) and (m.place, m.site) == (p.town, p.site))
        + max(0, 5 - age // 4)
    )
    return significance, m.at, m.event


def _distinct(items: Iterable[History]) -> Iterator[History]:
    """Present different experiences before repeated examples of one routine."""
    seen: set[tuple[str, ...]] = set()
    repeated: list[History] = []
    for item in items:
        context = (item.kind, item.other, item.skill, item.place, item.site)
        if context in seen:
            repeated.append(item)
        else:
            seen.add(context)
            yield item
    yield from repeated


def recall(
    p: Person,
    at: int,
    *,
    person: str = "",
    topic: str = "",
    limit: int = 3,
    mutual: bool = False,
    kinds: frozenset[str] = frozenset(),
    context: Cues | None = None,
) -> list[History]:
    """Rank personally eligible episodes, citing any occurrence at most once."""
    if limit <= 0 or (mutual and not person):
        return []
    cues = Cues(words=_terms(topic)) if mutual else _current(p, at, topic, context)
    eligible = {
        x.event: x
        for x in _episodes(p, person)
        if x.at <= at
        and (not kinds or x.kind in kinds)
        and (not mutual or x.shared and x.other == person)
    }
    ranked = sorted(eligible.values(), key=lambda x: _score(x, p, at, cues), reverse=True)
    return list(islice(_distinct(ranked), limit))


def last_visit(entries: Iterable[History], *, before: int | None = None) -> History | None:
    """Only a shared encounter counts. Several exchanges on the day of return form one visit."""
    return max(
        (x for x in entries if x.shared and (before is None or x.at // DAY < before // DAY)),
        key=lambda x: x.event,
        default=None,
    )


def compact(p: Person, entries: list[History]) -> list[History]:
    """Keep a first meeting, the last exchanges, unresolved harm and diverse turning points."""
    if len(entries) <= 6:
        return entries
    keep = {entries[0].event, entries[-1].event, entries[-2].event}
    if latest := last_visit(entries):
        keep.add(latest.event)
        if earlier := last_visit(entries, before=latest.at):
            keep.add(earlier.event)
    if (concern := p.concerns.get(entries[-1].other)) and not concern.settled:
        keep.update(x.event for x in entries if x.event == concern.event)
    ranked = sorted(
        (x for x in entries if x.event not in keep),
        key=lambda x: (-x.weight, -x.at, -x.event),
    )
    keep.update(x.event for x in islice(_distinct(ranked), 6 - len(keep)))
    return [x for x in entries if x.event in keep]


def _similar(m: History, later: History) -> bool:
    """The same situation can cue a second encounter even if the particulars differ."""
    if not m.shared or not later.shared or later.at // DAY <= m.at // DAY:
        return False
    if (m.other, m.occurrence, m.source, m.place, m.site, m.skill) != (
        later.other,
        later.occurrence,
        later.source,
        later.place,
        later.site,
        later.skill,
    ):
        return False
    a, b = m.exchange, later.exchange
    if not a or not b:
        return a == b
    return a.item == b.item and a.received == b.received


class Recollection(Record):
    """A person's reconstruction. Never change the date of either source."""

    episode: History
    uncertain: bool = False
    association: History | None = None
    reply: int = 0
    entry: int = 0
    checked: int = 0
    corrected: int = 0

    def date(self) -> str:
        if self.uncertain and not self.association:
            return ""
        return timestamp((self.association or self.episode).at).split(" · ")[0].lower()

    def account(self) -> str:
        m = self.episode
        where = f" at {m.site or m.place}" if m.site or m.place else ""
        if transfer := m.exchange:
            who = "You gave me" if transfer.received else "I gave you"
            event = f"{who} {transfer.amount} {transfer.item}{where}."
        else:
            event = f"I remember our {m.kind}{where}."
        if not (date := self.date()):
            return f"{event} I can't place the day."
        return f"{event} I think it was {date}." if self.uncertain else f"{event} That was {date}."

    def correction(self) -> str:
        reason = "I mixed up two dates." if self.association else "I found the date."
        return f"{reason} I checked my notebook. {Recollection(episode=self.episode).account()}"

    def matches(self, copy: History) -> bool:
        """The dated facts can be compared even after the meaning of a memory changes."""
        m = self.episode
        return (
            m.event == copy.event
            and m.at == copy.at
            and m.occurrence == copy.occurrence
            and m.other == copy.other
            and m.place == copy.place
            and m.site == copy.site
            and m.exchange == copy.exchange
            and m.shared == copy.shared
            and m.skill == copy.skill
        )

    def check(self, w: World, n: str, other: str) -> None:
        m = self.episode
        m.check(w, n)
        if second := self.association:
            second.check(w, n)
            if not self.uncertain or not _similar(m, second) or not m.event < second.event < self.reply:
                raise Invalid("A mistaken date needs a distinct, similar encounter.")
        if self.entry or self.checked:
            book = w.people[n].record
            entry = book.get(self.entry)
            expired = len(book) == NOTE_LIMIT and min(book) > self.entry
            review = w.current_event(self.checked)
            writing = w.current_event(self.entry)
            if (
                not self.uncertain
                or not m.event < self.entry < self.reply < self.checked <= w.serial
                or not entry
                and not expired
                or entry
                and (not entry.copy_of or not self.matches(entry.copy_of))
                or writing
                and (writing.kind != "written" or writing.actor != n or m.event not in writing.causes)
                or review
                and (
                    review.kind != "checked note"
                    or review.actor != n
                    or review.audience != [n]
                    or review.text != self.correction()
                    or self.entry not in review.causes
                    or self.reply not in review.causes
                )
            ):
                raise Invalid("A correction needs a completed check of the original entry.")
        if self.corrected:
            words = w.current_event(self.corrected)
            if (
                not 0 < self.checked < self.corrected <= w.serial
                or words
                and (
                    words.kind != "speech"
                    or words.actor != n
                    or words.counterparty != other
                    or other not in words.audience
                    or self.correction() not in words.text
                )
            ):
                raise Invalid("A correction must actually reach the original listener.")
        response = w.current_event(self.reply)
        if (
            not m.shared
            or m.other != other
            or not m.event < self.reply <= w.serial
            or response
            and (
                response.kind != "reply"
                or response.actor != n
                or response.counterparty != other
                or self.account() not in response.text
            )
        ):
            raise Invalid("A spoken recollection needs its own audience and source.")


def record_account(p: Person, other: str, account: Recollection, reply: int) -> None:
    """Changing the subject must not undo a privately verified date."""
    subject = account.episode.event
    previous = p.recollections.get(other)
    if previous and previous.checked:
        if previous.episode.event == subject:
            return
        p.earlier_checks[previous.episode.event] = previous
    account.reply = reply
    p.recollections[other] = p.earlier_checks.pop(subject, account)


def reconstruct(p: Person, at: int, m: History) -> Recollection:
    """Importance and memory sustain detail longer. A familiar setting can also mislead."""
    span = 7 + p.development.faculties.memory + 4 * (m.weight - 1)
    prior = p.earlier_checks.get(m.event) or p.recollections.get(m.other)
    if prior and prior.checked and prior.matches(m):
        return Recollection(episode=m)
    if at - m.at <= span * DAY:
        return Recollection(episode=m)
    associated = next(
        (x for x in reversed(p.episodes.get(m.other, ())) if x.at <= at and _similar(m, x)), None
    )
    return Recollection(episode=m, uncertain=True, association=associated)


def dated(p: Person, at: int, m: History) -> str:
    """What can be dated from memory alone, without opening a written record."""
    account = reconstruct(p, at, m)
    if not account.uncertain:
        return timestamp(m.at)
    return f"Possibly {account.date()}" if account.association else "Date uncertain"


def shared_memory(p: Person, at: int, other: str, topic: str) -> Recollection | None:
    """A reunion can bring back the first important encounter without naming it."""
    events = recall(p, at, person=other, mutual=True, topic=topic, limit=6)
    words = _terms(topic)
    candidate = max(
        (m for m in events if m.occurrence not in {"speech", "reply"} and m.via == "observation"),
        key=lambda m: (len(_terms(m.text + " " + m.kind) & words), m.weight, -m.event),
        default=None,
    )
    return reconstruct(p, at, candidate) if candidate else None
