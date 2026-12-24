"""A common statement of need and each listener's own dated record of it."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pydantic import Field

from . import Invalid, Record
from .calendar import H

if TYPE_CHECKING:
    from .state import Event, World


class Terms(Record):
    representative: str = ""
    person: str
    item: str
    amount: int
    source: int
    town: str
    due: int
    # A request for immediate relief lapses if the person has already eaten
    # or drunk. An ordinary request for supplies has no such condition.
    contingent: bool = False

    @property
    def author(self) -> str:
        return self.representative or self.person

    @staticmethod
    def terms(amount: int, item: str, contingent: bool) -> str:
        condition = ""
        if contingent:
            condition = " if still needed for " + ("a drink" if item == "water" else "a meal")
        return f"{amount} {item}{condition}"

    def description(self) -> str:
        return self.terms(self.amount, self.item, self.contingent)


class Appeal(Terms):
    witnesses: list[str]
    peer: str = ""
    refusals: dict[str, int] = {}
    promises: dict[str, int] = {}
    received: dict[int, list[str]] = {}
    intake: int = 0
    informed: list[str] = []
    causes: list[int] = []
    attempts: dict[str, int] = {}
    blocked: dict[str, int] = {}
    revised: bool = False
    dispatched: bool = False
    lead: int = Field(default=H, ge=H, lt=18 * H)

    @property
    def refused(self) -> list[str]:
        return list(self.refusals)

    @property
    def pledged(self) -> list[str]:
        return list(self.promises)

    def heard(self, n: str, event: int) -> bool:
        return n in self.received.get(event, ())

    def listeners(self, helper: str) -> list[str]:
        """The parties to this exchange, subject to actual presence and perception."""
        return list(dict.fromkeys([self.person, self.author, helper]))

    @property
    def dispatch_at(self) -> int:
        return self.due - self.lead


class Statement(Record):
    """Only the words shared in this encounter may be quoted to a fellow witness."""

    event: int
    site: str
    amount: int = Field(gt=0)
    listeners: list[str]


class RequestMemory(Terms):
    """The current estimate may outlive a request, or miss a private extension."""

    statements: list[Statement] = Field(min_length=1)
    latest: int
    learned_at: int
    expected: bool
    lead: int = Field(default=H, ge=H, lt=18 * H)
    promised: int = 0
    declined: int = 0

    @classmethod
    def heard(cls, a: Appeal, event: Event, n: str) -> RequestMemory:
        return cls(
            representative=a.representative,
            person=a.person,
            item=a.item,
            source=a.source,
            town=a.town,
            contingent=a.contingent,
            amount=a.amount,
            due=a.due,
            statements=[
                Statement(
                    event=event.number, site=event.site, amount=a.amount, listeners=event.audience
                )
            ],
            latest=event.number,
            learned_at=event.at,
            expected=n in {a.author, a.person} or (event.number == a.source and n == a.peer),
        )

    def pending(self, now: int) -> bool:
        return self.amount > 0 and now < self.due

    def may_answer(self, now: int) -> bool:
        return self.pending(now) and not self.declined

    def appointment(self, now: int) -> int:
        review = self.due - self.lead
        if (
            self.pending(now)
            and not self.declined
            and (self.promised or self.expected)
            and review > now
        ):
            return review
        return 0

    def shared(self, other: str) -> str:
        for hearing in reversed(self.statements):
            if other in hearing.listeners:
                return self.terms(hearing.amount, self.item, self.contingent)
        return ""

    def revise(self, event: Event, amount: int) -> None:
        if event.number <= self.latest or amount < 0:
            raise Invalid("A request update must follow the earlier terms.")
        self.latest = event.number
        self.learned_at = event.at
        self.amount = amount

    def update(self, event: Event, listener: str) -> None:
        """An observed delivery supplies a delta. Only a new statement supplies a balance."""
        if listener not in event.audience or event.number <= self.latest:
            raise Invalid("The update needs a later personal receipt.")
        amount = self.amount
        if event.kind == "further request":
            amount = event.changes[self.item]
            self.statements.append(
                Statement(event=event.number, site=event.site, amount=amount, listeners=event.audience)
            )
            self.due = event.until
        elif event.kind == "assistance":
            amount -= event.changes[self.item]
        elif event.kind == "request balance":
            amount = event.changes[self.item]
            self.due = event.until
        elif event.kind in {"resolved", "unmet", "request lapsed", "request closed"}:
            amount = 0
        elif event.kind == "extension":
            self.due = event.until
        elif event.kind == "delivery plan":
            self.lead = self.due - event.until
        elif event.kind == "volunteer" and event.actor == listener:
            self.promised = event.number
        elif event.kind == "refusal" and event.actor == listener:
            self.declined = event.number
        else:
            return
        self.revise(event, amount)

    def check(self, w: World, n: str, person: str) -> None:
        if (
            self.person != person
            or self.author not in w.people
            or self.person not in w.people
            or self.town not in w.towns
            or not self.statements
            or not 0 < self.source <= self.statements[0].event <= self.latest <= w.serial
            or not 0 <= self.learned_at <= w.at
            or not H <= self.lead < 18 * H
            or self.amount < 0
            or self.amount > self.statements[-1].amount
            or self.latest == self.statements[-1].event
            and self.amount != self.statements[-1].amount
            or (last := w.current_event(self.latest))
            and (
                n not in last.audience
                or last.at != self.learned_at
                or last.kind in {"appeal", "further request", "extension", "request balance"}
                and last.until != self.due
                or last.kind == "request balance"
                and last.changes.get(self.item) != self.amount
                or last.kind == "delivery plan"
                and last.until != self.due - self.lead
            )
        ):
            raise Invalid("A request needs personal evidence of its terms.")
        previous = 0
        for hearing in self.statements:
            event = w.current_event(hearing.event)
            if (
                not previous < hearing.event <= self.latest
                or hearing.site not in w.ways[self.town]
                or n not in hearing.listeners
                or self.author not in hearing.listeners
                or not set(hearing.listeners) <= w.people.keys()
                or event
                and (
                    event.kind not in {"appeal", "further request"}
                    or event.actor != self.author
                    or event.site != hearing.site
                    or event.audience != hearing.listeners
                    or event.changes.get(self.item) != hearing.amount
                    or event.number != self.source
                    and self.source not in event.causes
                )
            ):
                raise Invalid("The remembered request needs its own hearing.")
            previous = hearing.event
        for number, kind in ((self.promised, "volunteer"), (self.declined, "refusal")):
            if number and (
                not self.statements[0].event < number <= self.latest
                or (reply := w.current_event(number))
                and (reply.kind != kind or reply.actor != n or self.source not in reply.causes)
            ):
                raise Invalid("The remembered reply needs the volunteer's own decision.")


def witnessed_intake(w: World, request: Appeal, listener: str, event: int) -> None:
    """A diner, server or returning carrier has direct evidence that a need has lapsed."""
    proof = w.current_event(event)
    if not proof or listener not in proof.audience:
        raise Invalid("The meal or reply was not witnessed.")
    if listener not in request.informed:
        request.informed.append(listener)
    record = w.people[listener].requests.get(request.person)
    if record and record.source == request.source:
        record.revise(proof, 0)
