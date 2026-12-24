"""Private interpretations and evidence for a person's changing intentions."""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal

from pydantic import Field

from . import DAY, Invalid, Record
from .traits import Aptitude

if TYPE_CHECKING:
    from .state import Person, World


class Impression(Record):
    """The feeling can pass long before confidence recovers."""

    feeling: str
    reason: str
    event: int
    day: int
    until: int
    direction: int
    confidence: int = Field(default=0, ge=-12, le=12)
    pattern: int = 0
    last_change: int = -1
    sources: list[int] = []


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
    progress: int = 0
    latest: int = 0
    receipts: list[int] = []
    obstacle: str = ""
    reconsidered: int = 0
    stage: Literal["active", "deferred", "fulfilled", "abandoned"] = "active"
    proof: int = 0
    end: int = 0
    end_day: int = 0

    @property
    def attempts(self) -> int:
        return len(self.attempt_sources)


class Development(Record):
    values: str = ""
    faculties: Aptitude = Aptitude()
    outlook: dict[str, Impression] = {}
    aims: dict[str, Ambition] = {}
    former: list[Ambition] = []
    priority: str = ""
    due: int = 0
    reviewed: int = -1
    source: int = 0
    trigger: int = 0
    settled_since: int = -1
    last_leisure: int = -1
    choice: str = ""
    local: str = ""

    def active(self, kind: str) -> Ambition | None:
        a = self.aims.get(kind)
        return a if a and a.stage == "active" else None

    def impeded(self, decision: int, subject: str, reason: str, day: int, event: int) -> None:
        """Revisit a purpose dependent on an activity that could not proceed."""
        for a in self.aims.values():
            if decision and a.origin == decision and a.subject == subject:
                a.obstacle = reason
                a.review_event = self.trigger = event
                self.due = min(self.due, day + 1)
                a.next_step = day + 1

    def feeling(self, day: int) -> list[Impression]:
        return sorted((i for i in self.outlook.values() if day < i.until), key=lambda i: -i.event)

    def inclination(self, issue: str, day: int) -> int:
        a = self.outlook.get(issue)
        if not a:
            return 0
        return a.confidence + (3 * a.direction if day < a.until else 0)

    def check(self, serial: int, day: int) -> None:
        if self.priority and not self.active(self.priority):
            raise Invalid("An intention must be active to take precedence.")
        for key, a in self.aims.items():
            if a.interest != key or a.end or a.proof or a.stage not in {"active", "deferred"}:
                raise Invalid("An open ambition cannot claim fulfillment.")
        for a in self.former:
            if (
                a.stage not in {"fulfilled", "abandoned"}
                or not a.origin < a.end <= serial
                or not a.started <= a.end_day <= day
            ):
                raise Invalid("An abandoned or fulfilled aim needs a dated decision.")
            if a.stage == "fulfilled":
                if not a.origin < a.proof < a.end or a.latest != a.proof or a.progress < a.target:
                    raise Invalid("Completion needs a later material result.")
            elif a.proof:
                raise Invalid("Abandonment cannot claim performance.")
        for a in [*self.aims.values(), *self.former]:
            if (
                not 0 < a.origin <= serial
                or a.started > day
                or a.latest
                and not a.origin < a.latest <= serial
                or a.target <= 0
                or a.attempt_sources != sorted(set(a.attempt_sources))
                or any(not a.origin < src <= serial for src in a.attempt_sources)
                or (a.attempt_sources and a.interest not in {"mastery", "companionship"})
                or (a.receipts[-1] if a.receipts else 0) != a.latest
                or a.receipts != sorted(set(a.receipts))
                or (a.receipts and a.receipts[0] <= a.origin)
            ):
                raise Invalid("Missing intention evidence.")
        for i in self.outlook.values():
            if (
                i.day > day
                or not 0 < i.event <= serial
                or i.direction not in {-1, 1}
                or any(not 0 < v <= i.event for v in i.sources)
            ):
                raise Invalid("Missing personal experience.")


def interpret(
    p: Person,
    event: int,
    at: int,
    issue: str,
    direction: int,
    feeling: str,
    reason: str,
    *,
    lasting: bool = False,
) -> None:
    """One distinct day of reinforcement per issue. Mixed evidence can undo a pattern."""
    d = p.development
    old = d.outlook.get(issue)
    day = at // DAY
    if old and event <= old.event:
        return
    intensity = p.traits.get("pride" if direction < 0 else "ambition", 50)
    duration = 2 + (intensity + p.development.faculties.memory) // 40
    impression = Impression(
        feeling=feeling,
        reason=reason,
        event=event,
        day=day,
        until=day + duration * (3 if lasting else 1),
        direction=direction,
        confidence=old.confidence if old else 0,
        pattern=old.pattern if old else 0,
        last_change=old.last_change if old else -1,
        sources=old.sources.copy() if old else [],
    )
    if impression.last_change < day:
        impression.last_change = day
        impression.sources = [*impression.sources, event][-6:]
        impression.pattern += direction
        if abs(impression.pattern) >= 3:
            impression.confidence = min(12, max(-12, impression.confidence + 3 * direction))
            impression.pattern = 0
    d.outlook[issue] = impression
    if lasting or old and old.confidence != impression.confidence:
        d.trigger = event
        if d.reviewed >= 0:
            d.due = min(d.due, day + 1)


def interaction(p: Person, other: str, event: int, at: int, kind: str) -> None:
    t = p.traits
    if kind in {"care", "aid", "teaching", "repayment", "kept"}:
        feels = "relieved" if p.hunger or p.arrears else "grateful"
        if kind == "teaching":
            feels = "inspired" if t.get("curiosity", 50) >= 60 else "encouraged"
        interpret(p, event, at, "relationship with " + other, 1, feels, kind + " from " + other)
    elif kind in {"lie", "theft", "harm", "betrayal", "refusal"}:
        feels = "angry" if t.get("pride", 50) > t.get("risk", 50) else "wary"
        if kind == "refusal":
            feels = "embarrassed" if t.get("pride", 50) > 65 else "disappointed"
        interpret(
            p,
            event,
            at,
            "relationship with " + other,
            -1,
            feels,
            kind + " from " + other,
            lasting=kind != "refusal",
        )


def end(w: World, p: Person, a: Ambition, reason: str, *, proof: int = 0) -> None:
    d = p.development
    if d.aims.get(a.interest) is not a or a.end:
        raise Invalid("Only an open intention can end.")
    if proof and (proof != a.latest or proof <= a.origin or a.progress < a.target):
        raise Invalid("A desired outcome needs evidence from performance.")
    a.stage = "fulfilled" if proof else "abandoned"
    a.proof = proof
    a.end_day = w.day
    a.end = w.emit(
        p.name,
        "ambition " + a.stage,
        f"{p.name} {'achieved' if proof else 'gave up'} a personal aim to {a.wish}. {reason}",
        audience=[],
        channel="inference",
        causes=[
            a.origin,
            a.reconsidered,
            *a.attempt_sources,
            *a.receipts,
            proof,
            a.review_event,
            d.trigger,
        ],
    )
    if proof:
        interpret(p, a.end, w.at, "achievement", 1, "proud", a.wish, lasting=True)
    d.former = [*d.former, a][-16:]
    del d.aims[a.interest]
    if d.priority == a.interest:
        d.priority = ""
    d.due = min(d.due, w.day + 1)
    d.trigger = a.end


def progress(
    w: World, n: str, interest: Interest, subject: str, event: int, amount: int, detail: str
) -> None:
    """Called only by the rule that performed the transfer, skill gain or shared act."""
    p = w.people[n]
    a = p.development.aims.get(interest)
    if n == w.player or not a or subject != a.subject or event <= max(a.origin, a.latest):
        return
    if not (e := w.current_event(event)):
        raise Invalid("Use a current performance record.")
    if n not in e.audience:
        raise Invalid("No evidence of personal performance.")
    if interest == "mastery" and (
        e.kind != "learned"
        or e.actor != n
        or e.skill != subject
        or e.changes.get("proficiency") != amount
        or p.skills[subject] != amount
    ):
        raise Invalid("Mastery needs a new skill level.")
    if interest == "solvency" and (
        e.kind != "repayment"
        or e.actor != n
        or subject not in e.audience
        or e.changes.get("debt") != -amount
    ):
        raise Invalid("Only repayment reduces a personal debt.")
    if interest == "independence" and (
        e.kind != "work"
        or e.actor != n
        or e.beneficiary != n
        or e.skill != subject
        or amount != 1
        or e.changes.get("hours", 0) >= 0
        or not p.practice.get(subject)
        or p.practice[subject].latest != event
    ):
        raise Invalid("Independent work needs a completed shift.")
    if interest == "savings" and (
        e.kind not in {"wage", "service", "paid arrears", "sale", "public payment"}
        or e.actor != n
        or e.changes.get("coins", 0) <= 0
        or amount != p.coins
    ):
        raise Invalid("Savings require received income.")
    if interest == "companionship" and (
        amount != 1
        or (e.kind == "letter received" and e.counterparty != subject)
        or (
            e.kind != "letter received"
            and (
                subject not in e.audience
                or e.kind not in {"visit", "gather", "conversation", "shared pastime"}
            )
        )
    ):
        raise Invalid("An invitation alone does not establish a meeting.")
    a.latest = event
    a.receipts = [*a.receipts, event][-16:]
    a.obstacle = ""
    a.progress = amount if interest in {"savings", "mastery"} else a.progress + amount
    if a.progress >= a.target and (interest != "solvency" or subject not in p.debts):
        end(w, p, a, detail, proof=event)


def attempted(w: World, n: str, event: int) -> None:
    """Keep an overture or trial distinct from progress toward the underlying wish."""
    e = w.current_event(event)
    if not e or e.actor != n or e.kind not in {"invitation", "letter sent", "trial"}:
        raise Invalid("An attempt needs a personal action.")
    trial = e.kind == "trial"
    interest = "mastery" if trial else "companionship"
    subject = e.skill if trial else e.counterparty
    a = w.people[n].development.active(interest)
    if n == w.player or not a or a.subject != subject:
        return
    if event <= (a.attempt_sources[-1] if a.attempt_sources else a.origin):
        raise Invalid("An attempt needs a new event.")
    # Trial intervals grow to 90 days after 13 tries. Two unanswered approaches
    # prompt reconsideration. Keep the sources required for each decision.
    limit = 13 if trial else 2
    a.attempt_sources = [*a.attempt_sources, event][-limit:]
    a.next_step = w.day + (min(90, 7 * a.attempts) if trial else 21)
    a.obstacle = ""
