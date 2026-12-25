"""Elapsed time for simple operations and the instantaneous decisions."""

from ..domain.participation import MEAL_MINUTES
from ..domain.state import DAY, H, Invalid, Stop, Task, World

# Recurring opportunities to join a queue. The clock and anyone making
# plans for the day use the same timetable. Neither grants advance claims.
MENDING_HOURS = 2
TRADE_HOURS = 1
LEASE_HOURS = 1
DRINKS = (5, 20)
MEALS = (19, 21, 22, 23)
HOURS = {1, 3, 4, 14, 16, 18, *DRINKS, *MEALS}


# Time for the operation, independent of the caller. Batches, routes and
# projects quote their own durations below. Unrecognized operations fail closed.
MINUTES = {
    "propose paid": 5,
    "approve shift": 2,
    "decline shift": 2,
    "withdraw shift": 2,
    "apply": 5,
    "appoint": 2,
    "reject": 2,
    "inspect": 15,
    "donate": 1,
    "lend": 5,
    "barter": 5,
    "hire": 10,
    "will": 10,
    "steal": 2,
    "denounce": 2,
    "nominate": 5,
    "ask about harm": 60,
    "forgive": 5,
    "write": 60,
    "intercept": 60,
    "buy": 60 * TRADE_HOURS,
    "sell": 60 * TRADE_HOURS,
    "store": 60,
    "retrieve": 60,
    "explain": 15,
    "resign": 60,
    "seek meals": 5,
    "support": 2,
    "oppose": 2,
    "petition": 5,
    "visit": 2,
    "gather": 2,
    "project": 10,
    "pledge": 5,
    "family": 15,
    "partner": 15,
    "separate": 15,
    "contest": 60,
    "correct": 5,
    "deny": 5,
    "accuse": 5,
    "gossip": 5,
    "adopt": 30,
    "request": 5,
    "record": 1,
    "consult": 1,
    "drink": 1,
    "eat": MEAL_MINUTES,
    "divert": 1,
    "mint": 60,
    "retire": 5,
    "audit": 15,
    "arrest": 1,
    "free": 1,
    "threaten": 1,
    "raid": 1,
    "challenge": 5,
}
LAST_MEAL = DAY - 60 * MINUTES["eat"]
LAST_SHOP = LAST_MEAL - H


def sittings(collection: int) -> list[int]:
    """Last calls include the time to collect, then eat, what was released."""
    return sorted({*(hour * H for hour in MEALS), LAST_SHOP, LAST_MEAL - collection, LAST_MEAL})


def rounds(collection: int) -> list[int]:
    return sorted({*(hour * H for hour in HOURS), *sittings(collection)})


POSTURES = {
    "strike",
    "defend",
    "yield",
    "desert",
    "flee",
    "withdraw",
    "parley",
    "enlist",
    "stand",
    "resist",
    "pursue",
}
DECLARATIONS = POSTURES | {
    "study",
    "withdrawal",
    "quit",
    "host",
    "accept",
    "decline",
    "refuse",
    "volunteer",
    "delay",
    "conserve",
    "ration",
    "tax",
    "toll",
    "reserve",
    "quote",
    "list rooms",
    "check out",
}


def remaining(w: World, t: Task, *, starting: bool) -> int:
    """Time to completion when checking the deadline of a fixed-duration action."""
    return MINUTES[t.verb] * 60 if starting else t.remaining(w)


def labor(destination: str, hours: int, task: Task | None = None) -> Stop:
    """Anticipate an actual work interval, including collection at a local service."""
    if hours <= 0:
        raise Invalid("Allow time for the work.")
    return Stop(destination=destination, task=task, seconds=hours * H, effort=hours)
