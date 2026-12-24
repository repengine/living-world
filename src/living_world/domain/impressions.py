"""A personal expectation has a finite set of dated reasons, even after feelings fade."""

from __future__ import annotations

from typing import TYPE_CHECKING

from . import DAY, Invalid, Record
from .experience import History

if TYPE_CHECKING:
    from .state import World


class Appraisal(Record):
    experience: History
    feeling: str
    reason: str
    direction: int

    @property
    def day(self) -> int:
        return self.experience.at // DAY


def _consolidate(items: list[Appraisal]) -> list[Appraisal]:
    """Keep a first example of each sign, and the latest of each on twelve distinct days."""
    first: dict[int, int] = {}
    days: dict[int, dict[int, int]] = {}
    for index, item in enumerate(items):
        first.setdefault(item.direction, index)
        days.setdefault(item.day, {})[item.direction] = index
    keep = set(first.values())
    for comparisons in list(days.values())[-12:]:
        keep.update(comparisons.values())
    return [items[i] for i in sorted(keep)]


class Impression(Record):
    evidence: list[Appraisal] = []
    until: int = 0

    def remember(self, item: Appraisal, until: int) -> None:
        if item.direction not in {-1, 1}:
            raise Invalid("An experience needs a direction.")
        self.evidence = _consolidate([*self.evidence, item])
        self.until = until

    @property
    def event(self) -> int:
        return self.evidence[-1].experience.event

    @property
    def day(self) -> int:
        return self.evidence[-1].day

    @property
    def feeling(self) -> str:
        return self.evidence[-1].feeling

    @property
    def reason(self) -> str:
        return self.evidence[-1].reason

    @property
    def direction(self) -> int:
        return self.evidence[-1].direction

    @property
    def sources(self) -> list[int]:
        return [i.experience.event for i in self.evidence]

    @property
    def confidence(self) -> int:
        """Each day with consistent evidence reinforces once. A mixed day supports neither."""
        by_day: dict[int, set[int]] = {}
        for item in self.evidence:
            by_day.setdefault(item.day, set()).add(item.direction)
        unfinished = 0
        learned = 0
        for signs in list(by_day.values())[-12:]:
            unfinished += sum(signs)
            if abs(unfinished) >= 3:
                learned += unfinished
                unfinished = 0
        return learned

    def check(self, w: World, n: str) -> None:
        if (
            not self.evidence
            or self.until <= self.day
            or self.sources != sorted(set(self.sources))
            or self.evidence != _consolidate(self.evidence)
            or any(i.direction not in {-1, 1} or not i.feeling or not i.reason for i in self.evidence)
        ):
            raise Invalid("Missing or repeated personal experience.")
        for item in self.evidence:
            item.experience.check(w, n)
