"""One resolution path. The next draw depends only on stream identity and cursor."""

import hashlib
from random import Random
from typing import Protocol

from .domain import Check, Rules, World


class Source(Protocol):
    seed: int
    streams: dict[str, int]
    rules: Rules


def draw(w: Source, stream: str, sides: int) -> int:
    cursor = w.streams.get(stream, 0)
    w.streams[stream] = cursor + 1
    seed = hashlib.sha256(f"1:{w.seed}:{stream}:{cursor}".encode()).digest()
    return Random(seed).randrange(1, sides + 1)


def outcome(r: Rules, total: int) -> str:
    return "success" if total >= r.success else "cost" if total >= r.mixed else "setback"


def resolve(
    w: World, skill: str, resistance: int, stakes: tuple[str, str, str], circumstance: int = 0
) -> Check:
    return attempt(w, skill, w.pc.skills.get(skill, 0), resistance, stakes, circumstance)


def attempt(
    w: Source,
    skill: str,
    rank: int,
    resistance: int,
    stakes: tuple[str, str, str],
    circumstance: int = 0,
    stream: str = "action",
) -> Check:
    r = w.rules
    adjust = max(-1, min(1, circumstance))
    mod = max(r.min_modifier, min(r.max_modifier, rank - resistance + adjust))
    inputs = {
        "rank": rank,
        "resistance": resistance,
        "circumstance": adjust,
        "cursor": w.streams.get(stream, 0),
    }
    dice = [draw(w, stream, r.sides) for _ in range(2)]
    total = sum(dice) + mod
    result = outcome(r, total)
    return Check.model_validate(
        dict(
            expression=f"2d{r.sides}{mod:+}",
            trigger=skill,
            input=inputs,
            seed=w.seed,
            dice=dice,
            total=total,
            result=result,
            delta=stakes[("success", "cost", "setback").index(result)],
        )
    )
