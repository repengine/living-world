"""Participant roles in a timed activity. All offsets count actual work time."""

from typing import Literal

from pydantic import Field

from . import Record

Role = Literal["worker", "attendee", "recipient"]
Basis = Literal["", "offer", "obligation", "request", "provision"]


class Attendance(Record):
    role: Role
    basis: Basis = ""
    after: int = Field(default=0, ge=0)
    state: Literal["expected", "present", "missed"] = "present"
    optional: bool = False


class Tender(Record):
    """The good requested in return. Leave quantity open to use observed rates."""

    item: str = Field(min_length=1)
    units: int | None = Field(default=None, gt=0)


class Delivery(Record):
    """A proposed handoff after collection. No rights over the recipient or supplier."""

    recipient: str = Field(min_length=1)
    method: Literal["give", "aid", "provide", "carry", "answer"]
    agreement: int = Field(default=0, ge=0)
    budget: int = Field(default=0, ge=0)
    partial: bool = False
    deadline: int = Field(default=0, ge=0)


class ExpectedDelivery(Record):
    """An estimate heard in person. It confers no right or obligation."""

    town: str
    site: str
    item: str
    at: int = Field(ge=0)
    source: int = Field(gt=0)
