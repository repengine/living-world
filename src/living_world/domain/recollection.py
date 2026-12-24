"""Retrieve personal episodes using current circumstances and unresolved questions."""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from itertools import islice
from typing import TYPE_CHECKING

from . import DAY
from .experience import History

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


def compact(p: Person, entries: list[History]) -> list[History]:
    """Keep a first meeting, the last exchanges, unresolved harm and diverse turning points."""
    if len(entries) <= 6:
        return entries
    keep = {entries[0].event, entries[-1].event, entries[-2].event}
    if (concern := p.concerns.get(entries[-1].other)) and not concern.settled:
        keep.update(x.event for x in entries if x.event == concern.event)
    ranked = sorted(
        (x for x in entries if x.event not in keep),
        key=lambda x: (-x.weight, -x.at, -x.event),
    )
    keep.update(x.event for x in islice(_distinct(ranked), 6 - len(keep)))
    return [x for x in entries if x.event in keep]
