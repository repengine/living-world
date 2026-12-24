"""Participant roles in a timed activity. All offsets count actual work time."""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal

from pydantic import Field

from . import Record

if TYPE_CHECKING:
    from .state import World

MEAL_MINUTES = 15

Role = Literal["worker", "attendee", "recipient", "patient"]
Basis = Literal["", "offer", "obligation", "request", "provision", "care"]


class Attendance(Record):
    role: Role
    basis: Basis = ""
    after: int = Field(default=0, ge=0)
    state: Literal["expected", "present", "missed"] = "present"
    optional: bool = False
    declined: bool = False

    def valid_basis(self) -> bool:
        if self.declined and (self.state != "missed" or not self.optional):
            return False
        if self.role == "patient":
            return self.basis in {"provision", "care"}
        if self.role == "recipient":
            return self.basis in {"offer", "request", "obligation", "provision"}
        return not self.basis


class Tender(Record):
    """The good requested in return. Leave quantity open to use observed rates."""

    item: str = Field(min_length=1)
    units: int | None = Field(default=None, gt=0)


class Product(Record):
    """What to bring back from a shift. The method and number of shifts are separate."""

    item: str = Field(min_length=1)
    units: int = Field(gt=0)


class Delivery(Record):
    """A proposed handoff after collection. No rights over the recipient or supplier."""

    recipient: str = Field(min_length=1)
    method: Literal["give", "aid", "provide", "carry", "answer"]
    agreement: int = Field(default=0, ge=0)
    product: Product | None = None
    budget: int = Field(default=0, ge=0)
    partial: bool = False
    deadline: int = Field(default=0, ge=0)


class ExpectedDelivery(Record):
    """An estimate heard in person. It confers no right or obligation."""

    town: str
    site: str
    item: str
    agreement: int = Field(default=0, ge=0)
    at: int = Field(ge=0)
    source: int = Field(gt=0)

    def valid(self, w: World, carrier: str, recipient: str) -> bool:
        if (
            carrier == recipient
            or carrier not in w.people
            or self.town not in w.ways
            or self.site not in w.ways[self.town]
            or not self.agreement < self.source <= w.serial
        ):
            return False
        event = w.current_event(self.source)
        return not event or (
            event.kind == "expected delivery"
            and event.actor == carrier
            and event.counterparty == recipient
            and recipient in event.audience
            and event.site == self.site
            and event.town == self.town
            and (not self.agreement or self.agreement in event.causes)
        )
