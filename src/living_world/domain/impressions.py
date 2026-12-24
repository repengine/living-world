"""A personal expectation has a finite set of dated reasons, even after feelings fade."""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal

from . import DAY, Invalid, Record
from .expectations import Assessment
from .experience import History

if TYPE_CHECKING:
    from .state import Event, World


class Trial(Record):
    """The sample actually used and the observed result, apart from how I felt."""

    material: str
    outcome: Literal["success", "cost", "setback"]

    @classmethod
    def experienced(cls, view: Event) -> Trial | None:
        if view.kind != "trial" or not view.check:
            return None
        samples = [k for k, qty in view.changes.items() if k != "hours" and qty < 0]
        if len(samples) != 1:
            raise Invalid("A workshop trial needs an identified sample.")
        return cls(material=samples[0], outcome=view.check.result)


class Appraisal(Record):
    experience: History
    feeling: str
    reason: str
    direction: int
    result: Assessment | None = None
    trial: Trial | None = None
    expected: bool = False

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


class Influence(Record):
    """The contribution of one expectation to the value of an available option."""

    issue: str
    factor: int
    sources: list[int]
    lasting: int
    immediate: int

    @property
    def points(self) -> int:
        return self.lasting + self.immediate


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

    def _recent(self) -> list[Appraisal]:
        days = list(dict.fromkeys(x.day for x in self.evidence))
        if len(days) <= 12:
            return self.evidence
        return [x for x in self.evidence if x.day >= days[-12]]

    def influence(self, issue: str, day: int, factor: int = 1) -> Influence:
        learned = self.confidence
        present = 3 * self.direction if day < self.until else 0
        return Influence(
            issue=issue,
            factor=factor,
            sources=[x.experience.event for x in self._recent()] if learned else [self.event],
            lasting=learned * factor,
            immediate=present * factor,
        )

    @property
    def confidence(self) -> int:
        """Each day with consistent evidence reinforces once. A mixed day supports neither."""
        by_day: dict[int, set[int]] = {}
        for item in self._recent():
            by_day.setdefault(item.day, set()).add(item.direction)
        unfinished = 0
        learned = 0
        for signs in by_day.values():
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
            if (e := w.current_event(item.experience.event)) and item.trial != Trial.experienced(e):
                raise Invalid("The account must preserve the trial result.")
            if item.result:
                item.result.check(w, n, item.experience.event)
                if item.result.satisfied != (item.direction > 0):
                    raise Invalid("The assessment must reflect the personal goal.")
