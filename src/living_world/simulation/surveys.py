"""Observed supplies, personally known locations and estimates between visits."""

from ..domain.accounts import unclaimed
from ..domain.presence import at_service, witness
from ..domain.state import World
from ..domain.ways import SupplyReport, Upkeep
from . import geography, sources


def maintenance(w: World, n: str) -> dict[str, Upkeep]:
    """What needs doing at the source, as last seen by this person."""
    if not at_service(w, n, "water"):
        last = report(w, n, "water")
        return last.work if last else {}
    town = w.people[n].town
    return {
        key.removeprefix(town + " "): Upkeep(
            method="build" if works.remaining else "repair",
            contributed=n in works.maintainers,
        )
        for key, works in w.economy.projects.items()
        if works.town == town and (works.remaining or works.needs_repair())
    }


def inspect(w: World, n: str, source: int) -> int:
    """At the destination the traveler can see the local supply and its existing claims."""
    p = w.people[n]
    town = p.town
    chart = p.directions.get(town)
    if not chart or not witness(w, n, town):
        return source
    amounts = {
        key: unclaimed(w, town, key)
        for key in w.economy.land[town].resources
        if geography.address(w, town, "source:" + key) == p.site
    }
    supply = sources.available(w, town) if "water" in amounts else None
    waiting = supply is not None and sources.rotating(w, town)
    work = maintenance(w, n) if supply is not None else {}
    changed = {
        k: qty
        for k, qty in amounts.items()
        if not (last := chart.surveyed.get(k))
        or last.day != w.day
        or last.site != p.site
        or last.available != qty
        or k == "water"
        and (last.service != supply or last.rationed != waiting or last.work != work)
    }
    if not changed:
        return source
    observed = w.emit(
        n,
        "source observed",
        f"{n} checked supplies at {p.site}."
        + "".join(
            f" The {kind} needs {'construction' if job.method == 'build' else 'repair'}."
            for kind, job in work.items()
            if "water" in changed
        ),
        changes={
            **changed,
            **(
                {"available to drink": supply, "rotating claims": int(waiting)}
                if supply is not None and "water" in changed
                else {}
            ),
        },
        causes=[source],
        audience=[n],
    )
    for k, qty in changed.items():
        chart.surveyed[k] = SupplyReport(
            site=p.site,
            day=w.day,
            source=observed,
            available=qty,
            service=supply if k == "water" else None,
            rationed=k == "water" and waiting,
            work=work if k == "water" else {},
        )
    return observed


def report(w: World, n: str, resource: str) -> SupplyReport | None:
    """A report only describes the place the observer still associates with the source."""
    p = w.people[n]
    chart = p.directions.get(p.town)
    if chart and (last := chart.surveyed.get(resource)):
        if last.site == chart.destinations.get("source:" + resource):
            return last
    return None


def current_service(w: World, n: str, resource: str) -> SupplyReport | None:
    """Today's observed terms at the known source, with no guarantee they still apply."""
    last = report(w, n, resource)
    return last if last and last.day == w.day and last.service is not None else None


def expected(w: World, n: str, resource: str, evidence: set[int] | None = None) -> int:
    """Treat normal capacity as possible until a visit supplies better evidence.

    A later recovery is an optimistic estimate. Neither another worker's
    extraction nor actual remote regeneration can update a personal report.
    """
    p = w.people[n]
    town = p.town
    key = "source:" + resource
    if witness(w, n, town, geography.address(w, town, key)):
        return unclaimed(w, town, resource)
    pool = w.economy.land[town].resources[resource]
    if not (last := report(w, n, resource)):
        return pool.limit
    if evidence is not None:
        evidence.add(last.source)
    return min(pool.limit, last.available + (w.day - last.day) * pool.growth)
