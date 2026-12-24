"""The sole capability a decision needs to propose an activity.

The clock supplies its own entry point. The policy can ask for work to
start, catch a refusal or inspect what actually changed. It has no access
to binding, dispatch, elapsed time or delivery through this interface.
"""

from typing import Protocol

from ..domain.state import Task, World
from .decisions import Ask


class Submit(Protocol):
    def __call__(self, w: World, t: Task, /, *, ask: Ask = ...) -> None: ...
