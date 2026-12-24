"""Find a feasible walk on a supplied network, independent of who knows it."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from heapq import heappop, heappush

from ..domain import DAY
from ..domain.ways import Way


@dataclass(frozen=True)
class Route:
    legs: tuple[str, ...] = ()
    seconds: int = 0
    hazards: int = 0
    evidence: tuple[int, ...] = ()


def adjacent(origin: str, dest: str, way: Way) -> bool:
    return origin != dest and (not way.origins or origin in way.origins)


def search(
    network: Mapping[str, Way],
    origin: str,
    target: str,
    start: int,
    *,
    avoid: tuple[str, ...] = (),
    granted: Callable[[str, int], bool] | None = None,
    risk: Callable[[Way], int] | None = None,
    value: Callable[[int, int], int] | None = None,
    limit: int = DAY,
    wait: bool = False,
) -> Route | None:
    """Public paths by default. A grant must last through arrival on that leg."""
    # Keep non-dominated (time, risk) pairs. A longer safe walk can
    # beat a shorter dangerous crossing or arrive too late for a grant.
    queue: list[tuple[int, int, tuple[str, ...], int, str]] = [(0, 0, (), 0, origin)]
    visited: dict[str, list[tuple[int, int]]] = {}
    while queue:
        _, seconds, legs, hazards, here = heappop(queue)
        if here == target:
            return Route(legs, seconds, hazards)
        prev = visited.setdefault(here, [])
        if any(sec <= seconds and danger <= hazards for sec, danger in prev):
            continue
        prev.append((seconds, hazards))
        for dest, way in network.items():
            if dest in avoid or not adjacent(here, dest, way):
                continue
            if way.closed_until > start + seconds and not wait:
                continue
            elapsed = max(seconds, way.closed_until - start) + 60 * way.minutes
            if elapsed > limit or way.protected and (not granted or not granted(dest, start + elapsed)):
                continue
            danger = hazards + (risk(way) if risk else 0)
            if any(sec <= elapsed and prior <= danger for sec, prior in visited.get(dest, ())):
                continue
            weight = value(elapsed, danger) if value else elapsed
            heappush(queue, (weight, elapsed, (*legs, dest), danger, dest))
    return None
