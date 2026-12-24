"""What one person believes, why, and which accounts they can pass on."""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from . import DAY, Invalid, Record
from .calendar import timestamp

Channel = Literal["sight", "sound", "observation", "notice", "letter", "report", "account", "inference"]


class Assertion(Record):
    """The speaker's instruction. The listener receives only the public position."""

    issue: str = Field(min_length=1, max_length=48, pattern=r"^[a-z]+(?: [a-z]+)*$")
    intent: Literal["state", "invent", "admit"] = "state"


class Occasion(Record):
    """What is said to have happened, where and when. No hidden occurrence key."""

    minute: int = Field(ge=0)
    town: str
    site: str
    action: str
    affected: str = ""

    def describe(self) -> str:
        who = f" involving {self.affected}" if self.affected else ""
        return f"{self.action}{who} at {self.site} in {self.town}, {timestamp(self.minute * 60)}"


class Lead(Record):
    """A particular encounter that suggests someone had the opportunity."""

    name: str
    source: int
    minute: int
    shared: bool


class Unknown(Record):
    """A perception with a missing actor. A later theory cannot change what was seen."""

    seen: int
    occasion: Occasion
    text: str
    leads: list[Lead] = []
    interpretation: int = 0
    subject: str = ""
    review: int = 0
    revised: int = 0


class Relay(Record):
    """A particular telling. A correction must travel, too."""

    event: int
    at: int
    speaker: str
    listener: str
    via: Channel
    confidence: int = Field(ge=0, le=100)


class Evidence(Record):
    """A personal source, not access to the event or to the teller's intentions."""

    event: int
    origin: int
    at: int
    author: str
    via: Channel
    statement: str
    confidence: int = Field(ge=0, le=100)
    supports: bool = True
    withdrawn: int = 0
    route: list[Relay] = []
    correction: list[Relay] = []
    basis: int = 0
    occasion: Occasion | None = None
    tentative: bool = False
    subject: str = ""
    kind: str = ""
    transferable: bool = False
    invented: bool = False
    admitted: bool = False
    passed: dict[str, int] = {}
    updated: dict[str, int] = {}

    @property
    def reference(self) -> int:
        return self.withdrawn or self.event

    @property
    def claimant(self) -> str:
        return self.route[0].speaker if self.route else self.author

    @property
    def heard(self) -> int:
        return self.event

    @property
    def corrected(self) -> int:
        return self.withdrawn

    @property
    def source(self) -> str:
        return self.author

    @property
    def day(self) -> int:
        return self.at // DAY

    def verify(self, n: str, serial: int, at: int) -> None:
        if not (
            0 < self.origin <= self.event <= serial
            and 0 <= self.basis <= self.origin
            and 0 <= self.at <= at
            and (
                not self.occasion
                or self.occasion.minute * 60 <= self.at
                and self.occasion.action == self.kind
            )
            and (not self.withdrawn or self.event < self.withdrawn <= serial)
            and (not self.admitted or self.invented and self.withdrawn)
            and self.updated.keys() <= self.passed.keys()
            and all(self.event <= event <= serial for event in self.passed.values())
            and all(
                self.withdrawn and self.withdrawn <= event <= serial for event in self.updated.values()
            )
        ):
            raise Invalid("Broken transmission history")
        for path, end in ((self.route, self.event), (self.correction, self.withdrawn)):
            if not path:
                continue
            if (
                path[-1].event != end
                or path[-1].listener != n
                or path[0].event < self.origin
                or path[-1].at > at
                or path[0].speaker != self.claimant
                or any(
                    a.event >= b.event or a.at > b.at or a.listener != b.speaker
                    for a, b in zip(path, path[1:], strict=False)
                )
            ):
                raise Invalid("Broken chain of testimony")
        if self.route:
            last = self.route[-1]
            if (self.author, self.at, self.via, self.confidence) != (
                last.speaker,
                last.at,
                last.via,
                last.confidence,
            ):
                raise Invalid("Incorrect source of a statement")


class Belief(Record):
    subject: str
    issue: str
    evidence: list[Evidence] = []
    status: Literal["uncertain", "likely", "doubted", "contested", "withdrawn"] = "uncertain"
    confidence: int = 50
    influence: int = 0
    alternatives: list[int] = []

    def sources(self) -> list[Evidence]:
        """Two couriers, two tellings or two copies cannot turn one voice into two witnesses."""
        voices: dict[tuple[str, bool], Evidence] = {}
        for e in self.evidence:
            if e.withdrawn:
                continue
            key = e.claimant, e.supports
            if key not in voices or e.confidence > voices[key].confidence:
                voices[key] = e
        return list(voices.values())

    def review(self, contrary: tuple[Evidence, ...] = ()) -> None:
        best = self.sources()
        yes = sum(e.confidence for e in best if e.supports)
        doubts: dict[str, int] = {}
        for e in [*(x for x in best if not x.supports), *contrary]:
            doubts[e.claimant] = max(e.confidence, doubts.get(e.claimant, 0))
        no = sum(doubts.values())
        self.alternatives = sorted(e.event for e in contrary)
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
        # A personal encounter already has its own effect. Conflicting
        # testimony weakens the indirect effect without settling the matter.
        indirect = sum(
            e.confidence
            for e in best
            if e.supports and e.transferable and e.via in {"report", "letter", "inference"}
        )
        weight = indirect * yes // max(1, yes + no) // 12
        if self.issue in {"harm", "theft", "betrayal", "lie", "tampering"}:
            self.influence = -weight
        elif self.issue in {"aid", "care", "teaching", "repayment", "kept"}:
            self.influence = weight
        else:
            # An unfamiliar activity carries no automatic moral judgment.
            self.influence = 0

    def add(self, e: Evidence) -> bool:
        if e.invented:
            raise Invalid("An admitted fabrication is not evidence for its author.")
        if any(old.event == e.event or old.origin == e.origin for old in self.evidence):
            return False
        if e.subject and e.subject != self.subject or e.kind and e.kind != self.issue:
            raise Invalid("Mismatched subject or claim.")
        e.subject, e.kind = self.subject, self.issue
        self.evidence.append(e)
        if len(self.evidence) > 12:
            # Preserve active transmission chains, independent voices and
            # retractions. Only redundant private occurrences can age out here.
            protected = {x.event for x in self.sources()}
            for old in self.evidence:
                if (
                    old.event not in protected
                    and not old.occasion
                    and not old.passed
                    and not old.withdrawn
                    and not old.route
                ):
                    self.evidence.remove(old)
                    break
        return True


def bounded(value: int) -> int:
    return min(100, max(-100, value))


class Understanding(Record):
    beliefs: dict[str, Belief] = {}
    assertions: dict[int, Evidence] = {}
    unknown: dict[int, Unknown] = {}
    reputation: dict[str, int] = {}
    firsthand: dict[str, int] = {}

    @property
    def reports(self) -> dict[int, Evidence]:
        """A view of these sources. Save and reload cannot leave a second opinion out of date."""
        known = [e for b in self.beliefs.values() for e in b.evidence if e.transferable]
        return {e.origin: e for e in sorted([*known, *self.assertions.values()], key=lambda x: x.event)}

    @property
    def gossip(self) -> list[Evidence]:
        return list(self.reports.values())[-8:]

    def appraise(self, subject: str, direct: int = 0) -> None:
        """A correction must commute with subsequent experience, even at a bound."""
        if subject not in self.firsthand:
            self.firsthand[subject] = self.reputation.get(subject, 0)
        self.firsthand[subject] = bounded(self.firsthand[subject] + direct)
        weight = sum(b.influence for b in self.beliefs.values() if b.subject == subject)
        self.reputation[subject] = bounded(self.firsthand[subject] + weight)

    def accounts(self, occasion: Occasion, *, history: bool = False) -> list[Evidence]:
        return [
            e
            for b in self.beliefs.values()
            if b.issue == occasion.action
            for e in b.evidence
            if e.occasion == occasion and (history or not e.withdrawn)
        ]

    def competing(self, view: Belief) -> tuple[Evidence, ...]:
        return tuple(
            {
                other.event: other
                for e in view.evidence
                if e.supports and e.occasion and not e.withdrawn
                for other in self.accounts(e.occasion)
                if other.subject != view.subject and other.supports
            }.values()
        )

    def reconcile(self, view: Belief, e: Evidence, prior: int) -> None:
        """A conflicting identification matters only for the described incident."""
        if e.occasion:
            for other in self.beliefs.values():
                if other.issue != e.kind or not any(x.occasion == e.occasion for x in other.evidence):
                    continue
                old = prior if other is view else other.influence
                other.review(self.competing(other))
                if old != other.influence:
                    self.appraise(other.subject)
        else:
            view.review(self.competing(view))
            if prior != view.influence:
                self.appraise(view.subject)

    def check_sources(self, n: str, serial: int, at: int) -> None:
        for incident, matter in self.unknown.items():
            if (
                incident != matter.seen
                or not 0 < incident <= serial
                or matter.occasion.minute * 60 > at
                or any(
                    x.name in {n, matter.occasion.affected}
                    or not 0 < x.source < incident
                    or x.minute > matter.occasion.minute
                    for x in matter.leads
                )
                or (matter.interpretation and not incident < matter.interpretation <= serial)
                or (matter.review and not matter.interpretation < matter.review <= serial)
                or (matter.revised and not matter.interpretation < matter.revised <= serial)
            ):
                raise Invalid("Missing observation or reason for an inference.")
            if matter.subject:
                inferred = self.reports.get(matter.interpretation)
                if (
                    not inferred
                    or inferred.author != n
                    or inferred.via != "inference"
                    or inferred.occasion != matter.occasion
                    or inferred.subject != matter.subject
                    or inferred.basis != incident
                    or inferred.withdrawn != matter.revised
                ):
                    raise Invalid("Missing source of an identification.")
        for key, e in self.assertions.items():
            if key != e.origin or e.author != n or e.route or not e.transferable:
                raise Invalid("Broken transmission history")
            e.verify(n, serial, at)
        for topic, view in self.beliefs.items():
            if topic != view.subject + " / " + view.issue or not view.evidence:
                raise Invalid("Missing evidence for a belief")
            origins: set[int] = set()
            for e in view.evidence:
                if (
                    e.invented
                    or (e.subject, e.kind) != (view.subject, view.issue)
                    or e.origin in origins
                ):
                    raise Invalid("Inconsistent evidence for a belief")
                e.verify(n, serial, at)
                origins.add(e.origin)
            rebuilt = Belief(subject=view.subject, issue=view.issue, evidence=view.evidence)
            rebuilt.review(self.competing(view))
            if rebuilt.alternatives != view.alternatives or (
                rebuilt.status,
                rebuilt.confidence,
                rebuilt.influence,
            ) != (
                view.status,
                view.confidence,
                view.influence,
            ):
                raise Invalid("Belief does not match its evidence")


def learn(p: Understanding, subject: str, issue: str, e: Evidence) -> Belief:
    key = subject + " / " + issue
    view = p.beliefs.setdefault(key, Belief(subject=subject, issue=issue))
    prior = view.influence
    if view.add(e):
        p.reconcile(view, e, prior)
    return view


def withdraw(p: Understanding, e: Evidence, event: int, path: list[Relay]) -> None:
    if e.withdrawn or event <= e.event:
        raise Invalid("That account is no longer current.")
    e.withdrawn = event
    e.correction = path
    view = p.beliefs.get(e.subject + " / " + e.kind)
    if view and e in view.evidence:
        prior = view.influence
        p.reconcile(view, e, prior)
