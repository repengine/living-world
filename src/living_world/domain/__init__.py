"""The durable language of a campaign. No client or database dependencies."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

ROOT = Path(__file__).resolve().parents[3]
DAY = 86400


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


def digest(obj: Record) -> str:
    return content_digest(obj.model_dump())


def content_digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


class Rules(Record):
    version: Literal["1", "2", "3"]
    sides: int
    success: int
    mixed: int
    min_modifier: int
    max_modifier: int
    recovery_days: dict[str, int]
    training_days: list[int]


class Check(Record):
    marker: Literal["resolved-by-engine"] = "resolved-by-engine"
    expression: str
    trigger: str
    input: dict[str, int]
    seed: int
    dice: list[int]
    total: int
    result: Literal["success", "cost", "setback"]
    delta: str
    comparisons: dict[str, Check] = {}

    def summary(self) -> dict[str, object]:
        return self.model_dump(include={"marker", "trigger", "total", "result", "delta"})


class Invalid(ValueError):
    """A choice cannot be carried out. Keep the prior revision."""


class Conflict(RuntimeError):
    pass
