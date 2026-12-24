"""What an individual has learned about getting to a place.

Planning reads a personal map. Movement reads the world. A notice can
advertise a workplace, never authorize entry or reserve a future supply.
"""

from __future__ import annotations

from dataclasses import dataclass
from heapq import heappop, heappush

from ..domain.accounts import unclaimed
from ..domain.presence import present, witness
from ..domain.state import DAY, Invalid, World
from ..domain.ways import Directions, RoomReport, SupplyReport
from . import accommodation, geography, notices, prices, sources, ways


class Unknown(Invalid):
    """No evidence about where the desired operation can take place."""


class Inaccessible(Invalid):
    """The known ways do not admit the traveler."""


@dataclass(frozen=True)
class Route:
    legs: tuple[str, ...] = ()
    seconds: int = 0
    hazards: int = 0
    evidence: tuple[int, ...] = ()


def visible(w: World, n: str) -> dict[str, str]:
    """Listed sites and what can actually be seen. No remote occupants, tools or stocks."""
    p = w.people[n]
    town, site = p.town, p.site
    if not witness(w, n, town):
        return {}
    network = w.ways[town]
    posted = network[site].directory
    landmarks = w.services[town].copy()
    landmarks.update(
        {
            "source:" + k: geography.address(w, town, "source:" + k)
            for k in w.economy.land[town].resources
        }
    )
    landmarks.update({"field:" + k: f.site for k, f in w.economy.fields.items() if f.town == town})
    known = {
        k: s
        for k, s in landmarks.items()
        if s == site or (posted and s in network and network[s].listed)
    }
    for k, a in w.economy.assets.items():
        if a.site and a.town == town and a.site == site:
            known["equipment:" + k] = site
    for label, house in w.economy.homes.items():
        stay = w.society.stays.get(n)
        if house.town == town and (
            label == p.home
            or n in {house.owner, house.delegate}
            or stay
            and stay.home == label
            or house.offer
            and (house.site == site or posted and network[house.site].listed)
        ):
            known["home:" + label] = house.site
    return known


def learn(w: World, n: str, *, encounter: str = "") -> Directions:
    return _read(w, n, encounter=encounter, remember=True)


def preview(w: World, n: str) -> Directions:
    """Show a possible route from visible signs without publishing an observation."""
    if not witness(w, n):
        old = w.people[n].directions.get(w.people[n].town)
        return old.model_copy(deep=True) if old else Directions()
    return _read(w, n, encounter="", remember=False)


def _rooms(w: World, n: str, chart: Directions, posted: bool) -> dict[str, RoomReport | None]:
    p = w.people[n]
    updates: dict[str, RoomReport | None] = {}
    for label, h in w.economy.homes.items():
        if h.town != p.town:
            continue
        local = h.site == p.site
        seen = chart.rooms.get(label)
        if not local and not (posted and w.ways[p.town][h.site].listed):
            if seen and seen.site == p.site:
                updates[label] = None
            continue
        if not h.offer:
            if seen:
                updates[label] = None
            continue
        same = bool(seen and (seen.offer, seen.site, seen.sign) == (h.offer, h.site, h.sign))
        # Prices and addresses can be posted. Only someone at the door sees a vacancy.
        available = accommodation.free(w, label) if local else None
        dry = accommodation.dry(w, label) if local else None
        if not same or local and seen and (seen.places, seen.dry) != (available, dry):
            updates[label] = RoomReport(
                offer=h.offer, sign=h.sign, at=w.at, site=h.site, places=available, dry=dry
            )
    return updates


def _read(w: World, n: str, *, encounter: str, remember: bool) -> Directions:
    """Read a public directory or local signposts. Seeing a change supersedes the previous report."""
    p = w.people[n]
    town, site = p.town, p.site
    if not witness(w, n, town):
        raise Inaccessible("You cannot check the local paths from here.")
    chart = p.directions.get(town) or Directions()
    if not remember:
        chart = chart.model_copy(deep=True)
    if board := prices.visible(w, n):
        chart.board = board
    network = w.ways[town]
    posted = network[site].directory
    locations = visible(w, n)
    if encounter and present(w, encounter, town, site):
        locations["person:" + encounter] = site
    changed = {key: s for key, s in locations.items() if chart.destinations.get(key) != s}
    missing = [
        key
        for key, s in chart.destinations.items()
        if s == site and key not in locations and geography.address(w, town, key) != site
    ]
    paths = {}
    for dest, way in network.items():
        local = ways.adjacent(site, dest, way) or dest == site
        if not local and not (posted and way.listed):
            continue
        previous = chart.paths.get(dest)
        # A distant sign gives directions, not news of a temporary closure.
        closed = way.closed_until if local else previous.closed_until if previous else 0
        if (
            previous == way
            or previous
            and not local
            and previous == way.model_copy(update={"closed_until": closed})
        ):
            continue
        paths[dest] = way.model_copy(deep=True, update={"closed_until": closed})
    rooms = _rooms(w, n, chart, posted)
    if not changed and not paths and not missing and not rooms and chart.seen:
        return chart
    observed = [
        roof.source
        for label, notice in rooms.items()
        if notice
        and notice.places is not None
        and (roof := w.economy.assets.get(label + " roof"))
        and roof.source
    ]
    gained = len(changed) + len(paths) + len(rooms)
    text = f"{n} checked directions at {site}."
    if missing:
        text += " A destination is no longer here."
    src = 0
    if remember:
        src = w.emit(
            n,
            "directions",
            text,
            changes={"learned": gained, "missing": len(missing)},
            audience=[n],
            causes=observed,
        )
        p.directions[town] = chart
    for label, room in rooms.items():
        if room:
            room.source = src
            chart.rooms[label] = room
            if remember:
                p.host_directory[room.offer.host] = p.town
        else:
            chart.rooms.pop(label, None)
    chart.paths.update(paths)
    chart.destinations.update(changed)
    for key in missing:
        chart.destinations.pop(key)
    for key in [*changed, *missing, *("site:" + s for s in paths)]:
        chart.sources[key] = src
    chart.seen = src
    return chart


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
    changed = {
        k: qty
        for k, qty in amounts.items()
        if not (last := chart.surveyed.get(k))
        or last.day != w.day
        or last.site != p.site
        or last.available != qty
        or k == "water"
        and (last.service != supply or last.rationed != waiting)
    }
    if not changed:
        return source
    observed = w.emit(
        n,
        "source observed",
        f"{n} checked supplies at {p.site}.",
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


def observe(w: World, n: str, source: int) -> int:
    """Everyone present can see the same supplies, regardless of the purpose of the trip."""
    learn(w, n)
    notices.visit(w, n, source)
    return inspect(w, n, source)


def latest(w: World, n: str, resource: str) -> SupplyReport | None:
    """Read a source here or use a dated observation of the source the person knows."""
    town = w.people[n].town
    if witness(w, n, town, geography.address(w, town, "source:" + resource)):
        observe(w, n, 0)
    return report(w, n, resource)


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


def known(w: World, n: str, key: str, chart: Directions | None = None) -> str:
    p = w.people[n]
    chart = chart or p.directions.get(p.town)
    if chart:
        if key.startswith("site:") and key[5:] in chart.paths:
            return key[5:]
        if key in chart.destinations:
            return chart.destinations[key]
    raise Unknown("I have no directions to that destination.")


def burden(w: World, n: str, seconds: int, hazards: int) -> int:
    """Compare a journey with other uses of the same time and appetite for risk."""
    p = w.people[n]
    caution = 100 - p.traits.get("risk", 50)
    exertion = 1 + int(p.health < 60 or p.sick_until > w.day)
    return (seconds * exertion + 599) // 600 + hazards * (1 + caution // 10)


def route(
    w: World,
    n: str,
    key: str,
    *,
    origin: str = "",
    avoid: tuple[str, ...] = (),
    start: int = 0,
    companions: tuple[str, ...] = (),
    chart: Directions | None = None,
) -> Route:
    """Least costly known walk. Equal costs use elapsed time, then the path name."""
    p = w.people[n]
    town = p.town
    chart = chart or p.directions.get(town)
    target = known(w, n, key, chart)
    assert chart
    origin = origin or p.site
    if origin == target:
        return Route(evidence=(chart.sources[key],))
    # Keep non-dominated (time, risk) pairs. A longer safe walk can beat
    # a shorter dangerous crossing, or arrive too late for its permission.
    queue: list[tuple[int, int, tuple[str, ...], int, str]] = [(0, 0, (), 0, origin)]
    visited: dict[str, list[tuple[int, int]]] = {}
    while queue:
        _, seconds, legs, hazards, here = heappop(queue)
        if here == target:
            sources = tuple(
                dict.fromkeys([chart.sources[key], *(chart.sources["site:" + s] for s in legs)])
            )
            return Route(legs, seconds, hazards, sources)
        prev = visited.setdefault(here, [])
        if any(sec <= seconds and risk <= hazards for sec, risk in prev):
            continue
        prev.append((seconds, hazards))
        for dest, way in chart.paths.items():
            if dest in avoid or not ways.adjacent(here, dest, way):
                continue
            when = (start or w.at) + seconds
            if way.closed_until > when:
                continue
            elapsed = seconds + 60 * way.minutes
            if way.protected:
                try:
                    grants = [ways.authorized(w, person, "enter", dest) for person in (n, *companions)]
                except Invalid:
                    continue
                if any(
                    grant
                    and not any(
                        g.source == grant and g.expires > when + 60 * way.minutes for g in w.permits
                    )
                    for grant in grants
                ):
                    continue
            if elapsed > DAY:
                continue
            risk = hazards + max(0, way.risk - min(way.risk // 2, p.skills.get(way.skill, 0)))
            if any(sec <= elapsed and danger <= risk for sec, danger in visited.get(dest, ())):
                continue
            heappush(queue, (burden(w, n, elapsed, risk), elapsed, (*legs, dest), risk, dest))
    raise Inaccessible(f"I know of no open way to {target}.")


def verify(w: World, n: str, key: str, chart: Directions, plan: Route, origin: str, when: int) -> None:
    """Physical coverage can exclude a stale route without informing the traveler."""
    town = w.people[n].town
    for dest in plan.legs:
        link = ways.leg(w, town, origin, dest, when)
        remembered = chart.paths[dest]
        if link.minutes != remembered.minutes or link.protected != remembered.protected:
            raise Invalid("The terms of the walk changed.")
        origin = dest
        when += link.minutes * 60
    if geography.address(w, town, key) != origin:
        raise Invalid("The destination has moved.")


def departure(w: World, n: str, destination: str, by: int) -> tuple[int, Route]:
    """Budget the actual walk backwards from a meeting, using only remembered paths."""
    trip = route(w, n, destination)
    when = by - trip.seconds
    if when <= w.at:
        raise Inaccessible("There is too little time left for the approach.")
    # A remembered grant may expire before the meeting. A detour known
    # now could still work, but needs its own departure time.
    later = route(w, n, destination, start=when)
    if later.legs != trip.legs:
        when = by - later.seconds
        if when <= w.at:
            raise Inaccessible("There is too little time left for the detour.")
    return when, later


def directory(w: World, n: str) -> str:
    """Compare signboards personally known to be reachable. No look ahead at their contents."""
    p = w.people[n]
    chart = p.directions.get(p.town)
    if not chart or chart.paths.get(p.site) and chart.paths[p.site].directory:
        return ""
    candidates: list[tuple[int, int, str]] = []
    for site, way in chart.paths.items():
        if not way.directory:
            continue
        try:
            path = route(w, n, "site:" + site)
        except Invalid:
            continue
        if path.legs:
            candidates.append((burden(w, n, path.seconds, path.hazards), path.seconds, site))
    return min(candidates)[2] if candidates else ""


def guidance(w: World, n: str, service: str) -> str:
    """Only show a known service location or the next source of directions."""
    here = visible(w, n)
    if service in here:
        return here[service]
    try:
        return known(w, n, service)
    except Unknown:
        return ""


def stalls(w: World, n: str, purpose: str) -> str:
    if site := guidance(w, n, "market"):
        return f"Visit the stalls at {site} {purpose}."
    return "Look for a directory to find the market."


def known_sites(w: World, n: str) -> list[str]:
    p = w.people[n]
    if not witness(w, n, p.town):
        return []
    chart = p.directions.get(p.town)
    sites = set(chart.paths) if chart else set()
    network = w.ways[p.town]
    for dest, way in network.items():
        if (
            dest == p.site
            or ways.adjacent(p.site, dest, way)
            or network[p.site].directory
            and way.listed
        ):
            sites.add(dest)
    return sorted(sites)


def signs(w: World, n: str) -> list[str]:
    places = visible(w, n)
    if not places:
        return []
    lines = []
    by_site: dict[str, list[str]] = {}
    for key, site in places.items():
        what, _, label = key.partition(":")
        if what == "field" and w.economy.fields[label].owner != n:
            continue
        by_site.setdefault(site, []).append(label or what)
    for site, names in sorted(by_site.items()):
        lines.append(f"{site} · " + ", ".join(dict.fromkeys(names)))
    return lines


def describe(w: World, n: str) -> list[str]:
    p = w.people[n]
    if not witness(w, n, p.town):
        return []

    notes = signs(w, n)
    for label, way in w.ways[p.town].items():
        if label == p.site or (way.origins and p.site not in way.origins):
            continue
        directory = " A directory is posted here." if way.directory else ""
        notes.append(f"{label} · {way.minutes} minutes.{directory} {way.description}".strip())
        if way.closed_until > w.at:
            notes.append(f"The route to {label} is closed.")
        if way.protected:
            notes.append(f"Request passage to {label} from the chair, {w.civic.leaders[p.town]}.")
    for g in w.permits:
        if g.person == n and g.town == p.town and ways.live(w, g):
            notes.append(f"{g.authority} has given you permission to {g.use} {g.subject}.")
    if (house := ways.inn(w, p.town)) and p.site == w.economy.homes[house].site:
        roof = w.economy.assets.get(house + " roof")
        if roof and not accommodation.dry(w, house):
            notes.append(
                f"Rain has come through at {house}. Ask {roof.owner} for permission before patching it."
            )
    return notes
