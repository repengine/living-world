"""A private comparison at the time a person was able to review what they knew."""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal

from .expectations import Expectation, satisfying_work
from .intentions import Interest

if TYPE_CHECKING:
    from .state import World

from . import Invalid, Record
from .experience import perception


class Stake(Record):
    """What I would spend on an attempt with no assurance of a return."""

    minutes: int
    materials: dict[str, int] = {}

    def valid(self) -> bool:
        return self.minutes > 0 and all(k and qty > 0 for k, qty in self.materials.items())


class Alternative(Record):
    """Absence from the ballot must have a reason. An unseen option cannot enter the record."""

    reason: str
    contact: str = ""
    method: str = ""
    interest: Interest | None = None
    # A practicable first action, separate from the attraction of a longer-term wish.
    action: str = ""
    # The minimum stock I lacked for a possible start, not a standing order.
    requires: dict[str, int] = {}
    stake: Stake | None = None
    basis: list[int] = []
    excluded: str = ""
    score: int | None = None

    def supplied(self, stock: dict[str, int], gains: dict[str, int]) -> bool:
        """Has this receipt just made the whole shortfall good?"""
        return all(stock.get(k, 0) >= q for k, q in self.requires.items()) and any(
            stock.get(k, 0) - gains.get(k, 0) < q for k, q in self.requires.items()
        )


class Comparison(Record):
    options: dict[str, Alternative]
    choice: str
    routine: str = ""
    urgent: bool = False
    judgment: Literal["policy", "local", "retained"] = "policy"
    presented: list[str] = []
    expectation: Expectation | None = None
    satisfactions: list[int] = []

    @property
    def alternatives(self) -> list[Alternative]:
        return [self.options[k] for k in (self.presented or self.scores) if k != self.choice]

    @property
    def content(self) -> bool:
        """Reasons for staying after a genuine comparison, not a personality label."""
        return (
            self.outcome == "preferred routine"
            and len(self.satisfactions) >= 2
            and any(a.action for a in self.alternatives)
        )

    @property
    def scores(self) -> dict[str, int]:
        return {k: a.score for k, a in self.options.items() if a.score is not None}

    @property
    def basis(self) -> list[int]:
        sources = dict.fromkeys(i for a in self.options.values() for i in a.basis)
        if self.expectation:
            sources.update(dict.fromkeys(self.expectation.support))
        return list(sources)

    @property
    def outcome(self) -> str:
        if self.urgent:
            return "urgent"
        if len(self.presented or self.scores) < 2:
            return "no alternative"
        if self.choice == self.routine:
            return "preferred routine"
        return "chose an alternative"

    def verify(self, w: World, n: str) -> None:
        """Validate a new judgment now. Future experience must not rewrite it."""
        if self.expectation:
            self.expectation.verify(w, n)
        if self.satisfactions:
            method = self.options[self.routine].method
            if self.satisfactions != satisfying_work(w.people[n], method, w.day):
                raise Invalid("Satisfaction needs this person's own recent outcomes.")

    def grounds(self, w: World, n: str) -> list[int]:
        """Distinguish an observed reason from an administrative cause of the outcome."""
        if self.expectation and self.expectation.person != n:
            raise Invalid("A forecast is personal.")
        evidence = self.basis
        for key in evidence:
            if not (source := w.current_event(key)):
                continue
            if not perception(source, n):
                raise Invalid("A comparison can only cite the person's own evidence.")
        return evidence

    def check(self, number: int) -> None:
        scores = self.scores
        if (
            self.expectation
            and (
                self.expectation.decision != number
                or self.expectation.method != self.choice.removeprefix("own ")
                or self.expectation.alternative
                and (
                    self.outcome != "preferred routine"
                    or self.expectation.alternative == self.choice
                    or self.expectation.alternative not in (self.presented or scores)
                    or self.expectation.alternative not in self.options
                    or self.options[self.expectation.alternative].action != "work"
                )
            )
            or self.choice not in scores
            or self.presented
            and (
                self.choice not in self.presented
                or not set(self.presented) <= scores.keys()
                or len(self.presented) != len(set(self.presented))
            )
            or self.routine
            and self.routine not in self.options
            or self.satisfactions
            and (
                not self.routine
                or self.urgent
                or len(self.satisfactions) < 2
                or not self.options[self.routine].method
                or self.satisfactions != sorted(set(self.satisfactions))
                or not set(self.satisfactions) <= set(self.options[self.routine].basis)
            )
            or self.urgent
            and len(scores) != 1
            or any(
                not label
                or not a.reason
                or a.stake
                and not a.stake.valid()
                or a.requires
                and (a.action or min(a.requires.values()) < 1 or "" in a.requires)
                or bool(a.excluded) == (a.score is not None)
                or a.basis != sorted(set(a.basis))
                for label, a in self.options.items()
            )
            or any(not 0 < i < number for i in self.basis)
        ):
            raise Invalid("A choice requires an eligible proposal and dated personal reasons.")


class Prospect(Record):
    """An advertised way to pursue a purpose. Only disclosed terms belong here."""

    method: str
    town: str
    site: str
    service: str
    issuer: str
    skill: str
    subject: str
    terms: str
    reward: int = 0
    minimum: int = 0
    until: int = 0
    authority: int = 0
    revision: str = ""

    def key(self) -> str:
        return "/".join((self.town, self.service, self.method, self.subject))


class Discovery(Record):
    """An old offer can outlive the vacancy in someone's understanding."""

    offer: Prospect
    source: int
    at: int
    withdrawn: int = 0
    interested: bool = False

    def current(self, at: int) -> bool:
        return bool(
            self.at <= at and not self.withdrawn and (not self.offer.until or at < self.offer.until)
        )

    def check(self, w: World, n: str, key: str) -> None:
        fact = self.offer
        seen = w.current_event(self.source)
        closed = w.current_event(self.withdrawn) if self.withdrawn else None
        if (
            key != fact.key()
            or not fact.terms
            or not fact.subject
            or not fact.site
            or not 0 <= self.at <= w.at
            or not 0 <= fact.authority < self.source <= w.serial
            or fact.until
            and fact.until <= self.at
            or self.withdrawn
            and not self.source < self.withdrawn <= w.serial
            or seen
            and (
                seen.actor != n
                or seen.audience != [n]
                or seen.at != self.at
                or seen.kind != "notice read"
                or seen.text != fact.terms
                or (seen.town, seen.site) != (fact.town, fact.site)
            )
            or closed
            and (
                closed.actor != n or closed.kind != "notice removed" or self.source not in closed.causes
            )
        ):
            raise Invalid("A known opportunity must match a notice the person saw.")


class PendingReview(Record):
    """New evidence may affect what to do now, what to pursue longer term, or both."""

    activities: list[int] = []
    aims: list[int] = []

    def check(self, w: World, n: str) -> None:
        if n not in w.people or not (self.activities or self.aims):
            raise Invalid("A pending review needs a person and a reason.")
        for sources in (self.activities, self.aims):
            if sources != sorted(set(sources)) or any(
                not 0 < key <= w.serial or (event := w.current_event(key)) and not perception(event, n)
                for key in sources
            ):
                raise Invalid("A review needs the person's own evidence.")


def remind(w: World, n: str, *sources: int, aims: bool = False) -> None:
    """Keep all distinct reasons across simultaneous arrivals and occupied time."""
    pending = w.reconsider.setdefault(n, PendingReview())
    if aims:
        pending.aims = sorted(set(pending.aims).union(sources))
    else:
        pending.activities = sorted(set(pending.activities).union(sources))
    pending.check(w, n)


def reasons_for_review(w: World, n: str, *, aims: bool = False) -> list[int]:
    if not (pending := w.reconsider.get(n)):
        return []
    if aims:
        sources, pending.aims = pending.aims, []
    else:
        sources, pending.activities = pending.activities, []
    if not (pending.activities or pending.aims):
        del w.reconsider[n]
    return sources
