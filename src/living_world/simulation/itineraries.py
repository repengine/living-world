"""Estimates from a personal map. Waiting, work and cumulative walking all count."""

from __future__ import annotations

from dataclasses import dataclass

from ..domain.presence import enough_effort
from ..domain.state import H, Stop, World
from ..domain.ways import Directions
from . import directions


@dataclass(frozen=True)
class Estimate:
    site: str
    hazards: int
    path: tuple[str, ...]
    walking: int
    duration: int
    cost: int
    effort: int
    sources: tuple[int, ...]
    meetings: tuple[tuple[str, str, str, int, str], ...] = ()
    completions: tuple[int, ...] = ()


def home(w: World, n: str) -> Stop:
    return Stop(destination="home:" + w.people[n].home, optional=True)


def estimate(
    w: World,
    n: str,
    stops: list[Stop],
    *,
    due: int = 0,
    after: Estimate | None = None,
    earliest: int = 0,
    avoid: tuple[str, ...] = (),
    companions: tuple[str, ...] = (),
    preview: bool = False,
    verify: Directions | None = None,
) -> Estimate:
    p = w.people[n]
    chart = verify or (directions.preview(w, n) if preview else None)
    current = after.site if after else p.site
    path = list(after.path) if after else []
    evidence = list(after.sources) if after else []
    meetings = list(after.meetings) if after else []
    ends = list(after.completions) if after else []
    walking = after.walking if after else 0
    duration = max(earliest - w.at, after.duration if after else 0)
    hazards = after.hazards if after else 0
    work = after.effort - (p.on_foot + walking) // H if after else 0
    for stop in stops:
        try:
            way = directions.route(
                w,
                n,
                stop.destination,
                origin=current,
                start=w.at + duration,
                avoid=avoid,
                companions=companions,
                chart=chart,
            )
        except (directions.Unknown, directions.Inaccessible):
            if stop.optional:
                continue
            raise
        if verify:
            directions.verify(w, n, stop.destination, verify, way, current, w.at + duration)
        if due and w.at + duration + way.seconds + stop.seconds > due:
            if stop.optional:
                continue
            raise directions.Inaccessible("There is too little time to arrive and finish.")
        if not enough_effort(p, walking + way.seconds, work + stop.effort) or any(
            not enough_effort(w.people[k], walking + way.seconds) for k in companions
        ):
            if stop.optional:
                continue
            raise directions.Inaccessible("Too little strength for the walk and the activity.")
        work += stop.effort
        current = directions.known(w, n, stop.destination, chart)
        walking += way.seconds
        duration += way.seconds
        if stop.task:
            for k in stop.recipients:
                meetings.append((k, stop.task.handoff_item, current, w.at + duration, stop.task.verb))
        duration += stop.seconds
        ends.append(w.at + duration)
        hazards += way.hazards
        path.extend(way.legs)
        evidence.extend(src for src in way.evidence if src)
    return Estimate(
        current,
        hazards,
        tuple(path),
        walking,
        duration,
        directions.burden(w, n, walking, hazards),
        work + (p.on_foot + walking) // H,
        tuple(dict.fromkeys(evidence)),
        tuple(meetings),
        tuple(ends),
    )


def prospect(w: World, n: str, stops: list[Stop], *, due: int = 0) -> Estimate:
    """Quote the known journey, or only an initial search when the way is unknown."""
    directions.learn(w, n)
    try:
        return estimate(w, n, stops, due=due)
    except directions.Unknown:
        if not (site := directions.directory(w, n)):
            raise
        return estimate(w, n, [Stop(destination="site:" + site)], due=due)
