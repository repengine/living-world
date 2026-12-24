"""Daily personal food requirements independent of the means of obtaining them."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .state import World


def requirement(w: World, n: str) -> int:
    return 2 if w.people[n].age < 8 else 3


def remaining(w: World, n: str) -> int:
    goal = w.economy.rations.get(n, requirement(w, n))
    return max(0, goal - w.economy.eaten.get(n, 0))


def need(w: World, n: str) -> int:
    task = w.tasks.get(n)
    if task and task.verb == "attend" and task.attending == "feed":
        task = w.tasks.get(task.target)
    held = task.units if task and task.diner == n else 0
    return max(0, remaining(w, n) - held - w.people[n].inventory.get("food", 0))
