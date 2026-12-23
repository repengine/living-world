"""Durable dispositions and faculties, independent of profession."""

from typing import Annotated

from pydantic import Field

from . import Record

Scale = Annotated[int, Field(ge=0, le=100)]


class Traits(Record):
    diligence: Scale = 50
    sociability: Scale = 50
    ambition: Scale = 50
    honesty: Scale = 50
    risk: Scale = 50
    curiosity: Scale = 50
    pride: Scale = 50
    loyalty: Scale = 50
    independence: Scale = 50
    empathy: Scale = 50


class Aptitude(Record):
    coordination: Scale = 50
    strength: Scale = 50
    perception: Scale = 50
    reasoning: Scale = 50
    memory: Scale = 50
    creativity: Scale = 50
