"""An aim can be set aside by choice or suspended by an actual obstacle."""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal

from . import DAY, Invalid, Record
from .accounts import owned_coins
from .attainment import Performance

if TYPE_CHECKING:
    from .state import World

Stage = Literal["active", "deferred", "suspended", "fulfilled", "presumed", "abandoned"]


class Transition(Record):
    stage: Stage
    day: int
    event: int
    reason: str


Interest = Literal["mastery", "independence", "solvency", "companionship", "savings"]


class Ambition(Record):
    interest: Interest
    subject: str
    wish: str
    motive: str
    target: int = 1
    priority: int = 0
    origin: int = 0
    started: int = 0
    next_step: int = 0
    attempt_sources: list[int] = []
    baseline: int = 0
    review_event: int = 0
    performance: list[Performance] = []
    # Existing savings can be spent. Only new earnings can add to them.
    kept: int = 0
    obstacle: str = ""
    reconsidered: int = 0
    stage: Stage = "active"
    transitions: list[Transition] = []
    # The audit can distinguish these outcomes. The actor can only see the assessment.
    correction: int = 0
    proof: int = 0
    end: int = 0
    end_day: int = 0

    @property
    def progress(self) -> int:
        if self.interest == "savings" and self.performance:
            return self.kept
        return self.performance[-1].total(self) if self.performance else 0

    @property
    def receipts(self) -> list[int]:
        return [s.event for s in self.performance]

    @property
    def latest(self) -> int:
        return self.performance[-1].event if self.performance else 0

    @property
    def last_attempt(self) -> int:
        return self.attempt_sources[-1] if self.attempt_sources else 0

    def due(self, day: int) -> int:
        """An earlier attempt or interruption gives the reason to take another look."""
        if self.next_step != day or self.end:
            return 0
        if self.stage == "suspended":
            return self.review_event
        return self.last_attempt

    @property
    def attempts(self) -> int:
        return len(self.attempt_sources)

    def recent(self, day: int) -> bool:
        """An abandoned pursuit stays off the agenda longer than a completed one."""
        return day - self.end_day < (91 if self.stage == "abandoned" else 60)

    def outcome(self, stage: Stage) -> str:
        if self.interest == "solvency" and stage in {"fulfilled", "presumed"}:
            return "ambition assessed"
        return "ambition " + stage

    def record(self, stage: Stage, event: int, day: int, why: str) -> None:
        if self.transitions and self.stage == stage:
            return
        if not why or self.transitions and self.transitions[-1].event >= event:
            raise Invalid("A change of intention needs a fresh reason.")
        self.stage = stage
        step = Transition(stage=stage, event=event, day=day, reason=why)
        # The original decision and most recent changes travel with the person.
        # The journal keeps the intervening decisions and their options.
        self.transitions = [*self.transitions[:1], *self.transitions[1:][-11:], step]

    def paused(self, day: int) -> bool:
        return self.stage == "suspended" and self.next_step > day

    def check(self, w: World, n: str) -> None:
        if (
            not self.transitions
            or self.transitions[0].event != self.origin
            or self.transitions[0].day != self.started
            or self.transitions[-1].stage != self.stage
            or self.end
            and self.transitions[-1].event != self.end
            or len(self.transitions) > 13
        ):
            raise Invalid("The current intention must follow from its history.")
        if self.correction:
            revised = w.current_event(self.correction)
            if (
                not 0 < self.end < self.correction <= w.serial
                or self.stage != "presumed"
                or revised
                and (
                    revised.actor != n
                    or revised.kind != "ambition corrected"
                    or self.end not in revised.causes
                    or revised.audience
                )
            ):
                raise Invalid("An earlier assessment can only change on new evidence.")
        saving = self.interest == "savings"
        if len(self.performance) > 16 or not saving and self.kept:
            raise Invalid("Unexplained earlier progress.")
        earlier = self.baseline if saving else 0
        for i, receipt in enumerate(self.performance):
            receipt.verify(w, n, self)
            if (i or len(self.performance) < 16) and (
                receipt.prior > earlier
                or not saving
                and receipt.prior != earlier
                or i
                and receipt.at < self.performance[i - 1].at
            ):
                raise Invalid("Progress must follow the previous performance.")
            earlier = receipt.total(self)
        if saving and (not 0 <= self.kept <= earlier or not self.end and self.kept > owned_coins(w, n)):
            raise Invalid("The reserve cannot exceed retained earnings and initial savings.")
        prior = 0
        day = 0
        for step in self.transitions:
            if not step.reason or not prior < step.event <= w.serial or not day <= step.day <= w.day:
                raise Invalid("An intention needs ordered and dated reasons.")
            prior, day = step.event, step.day
            if not (e := w.current_event(step.event)):
                continue
            if e.at // DAY != day:
                raise Invalid("An intention cannot precede the change it records.")
            if step.stage == "suspended":
                if n not in e.audience or e.kind not in {
                    "journey impeded",
                    "journey declined",
                    "declined",
                }:
                    raise Invalid("A suspension needs a known impediment.")
            elif (
                e.actor != n
                or e.audience
                or e.channel != "inference"
                or (
                    e.kind != self.outcome(step.stage)
                    if step.stage in {"abandoned", "fulfilled", "presumed"}
                    else e.kind != "personal review"
                    or not e.comparison
                    or self.wish not in e.comparison.options
                    or step.stage == "active"
                    and self.wish not in e.changes
                )
            ):
                raise Invalid("An intention must follow the person's own decision.")
