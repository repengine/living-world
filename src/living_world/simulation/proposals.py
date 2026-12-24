"""The sole capability a decision needs to propose an activity.

The clock supplies its own entry point. The policy can ask for work to
start, catch a refusal or inspect what actually changed. It has no access
to binding, dispatch, elapsed time or delivery through this interface.
"""

from dataclasses import dataclass
from typing import Protocol

from ..domain.deliberation import Alternative
from ..domain.state import Stop, Task, World
from .decisions import Ask


@dataclass(frozen=True)
class Opportunity:
    """Keep the proposed attempt beside its private assessment, outside the historical event."""

    action: Task
    assessment: Alternative
    grounds: str
    stops: tuple[Stop, ...] = ()
    by: int = 0


@dataclass(frozen=True)
class Arrival:
    """A finished visit allows a new review. It grants no claim on any offer."""

    actor: str
    stop: Stop
    event: int
    decision: int
    companions: tuple[str, ...] = ()


class Submit(Protocol):
    def __call__(self, w: World, t: Task | Arrival, /, *, ask: Ask = ...) -> None: ...
