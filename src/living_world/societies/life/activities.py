"""One lifecycle for manual work, appointments and familiar routines."""

from ...domain import Invalid
from ...mechanics import attempt
from ..region.state import H
from . import knowledge, material, people
from .contracts import Activity, Intention
from .world import World


def release(w: World, n: str) -> Activity:
    activity = w.activities.pop(n)
    p = w.people[n]
    p.destination = p.current = ""
    p.arrival = 0
    for key in [k for k, owner in w.reservations.items() if owner == n]:
        del w.reservations[key]
    return activity


def interrupt(w: World, n: str, abandon: bool = False) -> None:
    if n not in w.activities:
        raise Invalid("No current activity")
    a = release(w, n)
    a.remaining = a.due - w.at
    a.status = "abandoned" if abandon else "interrupted"
    a.origin = w.emit(n, a.status, a.action.kind, causes=[a.origin], changes={"remaining": a.remaining})
    if not abandon:
        w.suspended[n] = a


def begin(w: World, n: str, a: Intention, owner: str, *, resume: bool = False) -> None:
    p = w.people[n]
    site = a.site or p.place
    if site not in w.sites or not p.alive:
        raise Invalid("Unavailable place or actor")
    if n in w.activities:
        current = w.activities[n]
        if a.kind == "continue" or a.kind == current.action.kind == "work" and current.site == site:
            w.emit(n, "continued", current.action.kind, causes=[current.origin])
            return
        raise Invalid("Interrupt the current task first")
    key = a.item if a.kind in {"repair", "experiment"} else ""
    if key and key in w.reservations:
        raise Invalid("Already reserved")
    travel = (
        0
        if p.place == site
        else w.config.local_walk
        if w.sites[site] == w.sites[p.place]
        else w.config.road_journey
    )
    end = w.at + a.hours * H
    if a.kind == "travel":
        if not travel:
            raise Invalid("Already here")
        end = w.at + travel
    elif a.kind == "meet":
        end = max(w.at + travel, a.due) + a.hours * H
    elif travel > w.config.local_walk or owner != "people":
        end += travel
    if resume:
        prior = w.suspended.pop(n)
        end = w.at + prior.remaining
        if travel:
            end = max(w.at + travel, end)
        origin = w.emit(n, "resumed", a.kind, causes=[prior.origin])
    else:
        origin = w.emit(n, "scheduled", a.kind + " at " + site, causes=[a.cause], changes={"due": end})
    if key:
        w.reservations[key] = n
    status = "started"
    if travel:
        p.destination = site
        p.arrival = w.at + travel
        status = "travel"
    p.current = "travel" if travel else a.kind
    source = w.emit(n, status, site if travel else a.kind, causes=[origin])
    w.activities[n] = Activity(
        action=a, start=w.at, due=end, origin=source, owner=owner, site=site, status=status
    )


def arrive(w: World) -> None:
    for n, t in sorted(w.activities.items()):
        p = w.people[n]
        if p.arrival and p.arrival <= w.at:
            p.place = p.destination
            p.destination = ""
            p.arrival = 0
            p.current = t.action.kind
            t.status = "started"
            t.start = w.at
            t.origin = w.emit(n, "arrived", p.place, causes=[t.origin])
            knowledge.observe(w, n)


def finish(w: World) -> None:
    """Freeze overlap before anyone leaves a crew. Claim each delivery once."""
    due = {n: a for n, a in sorted(w.activities.items()) if a.due <= w.at}
    crews = {
        n: tuple(
            k
            for k, b in sorted(w.activities.items())
            if b.site == a.site
            and b.status == "started"
            and b.action.kind == a.action.kind
            and max(a.start, b.start) < min(b.due, a.due)
        )
        for n, a in due.items()
    }
    for n, t in due.items():
        a = t.action
        release(w, n)
        w.cause = t.origin
        try:
            if w.people[n].place != t.site:
                raise Invalid("No longer present")
            if t.owner == "material":
                material.apply(w, n, a)
            elif t.owner == "knowledge":
                knowledge.apply(w, n, a)
            elif t.owner == "personal":
                personal(w, n, a)
            elif a.kind == "travel":
                people.apply(w, n, a)
            else:
                if a.kind == "work":
                    material.work(w, n, crews[n], a.hours)
                people.apply(w, n, a)
                people.completed(w, n, a.kind, crews[n])
            w.emit(n, "completed", f"{a.kind} at {t.site}", changes={"seconds": w.at - t.start})
        except Invalid as exc:
            w.emit(n, "failed", f"{a.kind} · {exc}")
        finally:
            w.cause = 0


def personal(w: World, n: str, a: Intention) -> None:
    p = w.people[n]
    if a.kind == "perform":
        result = attempt(
            w,
            "public performance",
            p.skills.get("social", 0),
            2,
            (
                "You hold the floor through the final verse.",
                "You finish with a hoarse voice.",
                "You lose the thread halfway through.",
            ),
            stream="performance:" + n,
        )
        if result.result == "cost":
            p.conditions.append("hoarse")
        w.emit(n, "performance", result.delta, check=result)
    else:
        w.emit(
            n,
            "pastime",
            a.text,
            [
                k
                for k, x in w.people.items()
                if x.place == p.place and x.alive and not x.destination and x.current != "sleep"
            ],
        )
