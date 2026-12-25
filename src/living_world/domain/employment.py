"""A post and the private filing for it. Addressing a document does not deliver it."""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal

from pydantic import Field

from . import Invalid, Record

if TYPE_CHECKING:
    from .resources import Batch
    from .state import World


class Post(Record):
    """Standing terms for authorized work, including jobs with restricted access."""

    town: str
    name: str
    skill: str
    public: bool
    wage: int = Field(gt=0)
    capacity: int = Field(ge=0)
    minimum: int = Field(default=0, ge=0)
    scope: Literal["payroll", "office"] = "payroll"
    members: dict[str, int] = {}

    @property
    def office(self) -> str:
        return "council" if self.public else "market"


class Application(Record):
    applicant: str
    town: str
    role: str
    recipient: str
    office: str
    site: str
    received: int = 0
    event: int
    authority: int
    expiry: int
    terms: str
    experience: int
    reconsider: int = 0

    def known(self, n: str) -> bool:
        return n == self.applicant or (n == self.recipient and bool(self.received))

    def check(self, w: World, n: str) -> None:
        self.check_receipt(w, n, "application")

    def check_receipt(self, w: World, n: str, kind: str) -> None:
        filed = w.current_event(self.event)
        receipt = w.current_event(self.received) if self.received else None
        if (
            self.applicant != n
            or n not in w.people
            or self.recipient not in w.people
            or self.recipient == n
            or self.office not in ("market", "council")
            or self.site not in w.ways.get(self.town, {})
            or not 0 <= self.authority < self.event <= w.serial
            or not self.terms
            or self.expiry <= w.at
            or self.received
            and not self.event <= self.received <= w.serial
            or filed
            and (
                filed.actor != n
                or filed.kind != kind
                or (filed.town, filed.site) != (self.town, self.site)
                or (self.recipient in filed.audience) != (self.received == self.event)
            )
            or receipt
            and self.received != self.event
            and (
                receipt.kind != kind + " read"
                or receipt.actor != self.recipient
                or receipt.audience != [self.recipient]
                or self.event not in receipt.causes
                or (receipt.town, receipt.site) != (self.town, self.site)
            )
        ):
            raise Invalid("An application needs a filing and each reader needs their own receipt.")


class ShiftProposal(Application):
    """A single offered batch. Approval encumbers the signing allowance once."""

    payer: str
    pay: int = Field(gt=0)
    hours: int = Field(gt=0)
    appointment: str
    workplace: str
    outputs: dict[str, int]
    inputs: dict[str, int]
    privilege: str = ""
    premium: int = 0
    entitlement: int = 0
    period: int = -1
    filed_at: int
    approved: int = 0
    decision: int = 0

    def matches(self, w: World, b: Batch) -> bool:
        grant = w.civic.concessions.get(self.privilege)
        return (
            self.town == b.town
            and self.applicant == b.worker
            and self.role == b.skill
            and self.appointment == b.appointment
            and self.hours == b.hours
            and self.outputs == b.outputs
            and self.inputs == b.inputs
            and (
                not self.privilege
                or bool(
                    grant
                    and grant.authority == self.entitlement
                    and w.civic.custody.get(self.privilege) == b.worker
                    and w.day // grant.period == self.period > grant.last_period
                )
            )
        )

    def check(self, w: World, n: str) -> None:
        self.check_receipt(w, n, "shift proposal")
        approved = w.current_event(self.approved) if self.approved else None
        if (
            self.payer not in (self.town, self.town + " market")
            or not 0 <= self.filed_at <= w.at < self.expiry
            or not self.workplace
            or not self.role
            or self.approved
            and not 0 < self.received < self.approved <= w.serial
            or approved
            and (
                approved.kind != "shift approved"
                or approved.actor != self.recipient
                or n not in approved.audience
                or self.event not in approved.causes
                or approved.changes.get("wage") != self.pay
            )
        ):
            raise Invalid("A shift requires the worker's terms and a matching employer decision.")
