"""A post and the private filing for it. Addressing a document does not deliver it."""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal

from pydantic import Field

from . import Invalid, Record

if TYPE_CHECKING:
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
                or filed.kind != "application"
                or (filed.town, filed.site) != (self.town, self.site)
                or (self.recipient in filed.audience) != (self.received == self.event)
            )
            or receipt
            and self.received != self.event
            and (
                receipt.kind != "application read"
                or receipt.actor != self.recipient
                or receipt.audience != [self.recipient]
                or self.event not in receipt.causes
                or (receipt.town, receipt.site) != (self.town, self.site)
            )
        ):
            raise Invalid("An application needs a filing and each reader needs their own receipt.")
