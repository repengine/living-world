"""Elapsed time for simple operations and the instantaneous decisions."""

from ..domain.state import H, Invalid, Stop, Task

# Recurring opportunities to join a queue. The clock and anyone making
# plans for the day use the same timetable. Neither grants advance claims.
DRINKS = (5, 20)
MEALS = (19, 21, 22, 23)
ROUNDS = sorted({1, 3, 4, 14, 16, 18, *DRINKS, *MEALS})


# Time for the operation, independent of the caller. Batches, routes and
# projects quote their own durations below. Unrecognized operations fail closed.
MINUTES = {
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
    "buy": 60,
    "sell": 60,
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
    "drink": 1,
    "eat": 15,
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
}


def labor(destination: str, hours: int, task: Task | None = None) -> Stop:
    """Anticipate an actual work interval, including collection at a local service."""
    if hours <= 0:
        raise Invalid("Allow time for the work.")
    return Stop(destination=destination, task=task, seconds=hours * H, effort=hours)
