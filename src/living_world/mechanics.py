"""One resolution path. The next draw depends only on stream identity and cursor."""

import hashlib
from random import Random
from typing import Protocol

from .domain import Check, Rules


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


def attempt(
    w: Source,
    skill: str,
    rank: int,
    resistance: int,
    stakes: tuple[str, str, str],
    circumstance: int = 0,
    stream: str = "action",
    *,
    observers: dict[str, tuple[int, int]] | None = None,
) -> Check:
    """Resolve one attempt. Others can notice the very same draw under different conditions."""
    cursor = w.streams.get(stream, 0)
    dice = [draw(w, stream, w.rules.sides) for _ in range(2)]

    def resolve(resistance: int, circumstance: int) -> Check:
        r = w.rules
        adjust = max(-1, min(1, circumstance))
        mod = max(r.min_modifier, min(r.max_modifier, rank - resistance + adjust))
        inputs = {
            "rank": rank,
            "resistance": resistance,
            "circumstance": adjust,
            "cursor": cursor,
        }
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

    result = resolve(resistance, circumstance)
    if observers:
        result.comparisons = {name: resolve(*parameters) for name, parameters in observers.items()}
    return result
