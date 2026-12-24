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
