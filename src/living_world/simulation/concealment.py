"""One attempt at concealment can go unnoticed, reveal an act or identify its author."""

from ..domain.accounts import transfer
from ..domain.claims import Evidence, learn
from ..domain.perception import Signal, visible
from ..domain.presence import witness
from ..domain.state import Task, World
from ..mechanics import attempt
from . import relationships


def attention(w: World, n: str) -> tuple[int, int]:
    return w.people[n].skills.get("watch", 0), int(n in w.tasks)


def observers(w: World, n: str, principal: str = "") -> dict[str, tuple[int, int]]:
    p = w.people[n]
    return {
        k: attention(w, k)
        for k, q in w.people.items()
        if k not in {n, principal} and witness(w, k, p.town) and visible(w, p.town, p.site, q.site)
    }


def take(w: World, t: Task) -> None:
    t.require_completion(w)
    n, target, item, units = t.actor, t.target, t.item or "food", t.units
    p = w.people[n]
    transfer(w, target, n, item, units)
    watch, distraction = attention(w, target)
    check = attempt(
        w,
        "conceal a taking",
        p.skills.get("stealth", 0),
        watch,
        (
            "The taking goes unnoticed.",
            "The taking is noticed.",
            "The person taking the goods is identified.",
        ),
        distraction,
        stream="theft:" + n,
        observers=observers(w, n, target),
    )
    identified = check.result == "setback"
    check.delta = f"{units} {item} transferred. " + check.delta
    signal = Signal(
        f"{n} took something from {target}.",
        unidentified=f"Someone took something from {target}.",
    )
    event = w.emit(
        n,
        "theft",
        f"{n} takes {units} {item} from {target}.",
        audience=[n, target] if identified else [n],
        counterparty=target,
        signal=signal,
        check=check,
        changes={item: units},
        urgent=target == w.player and w.edition == "E2",
    )
    record = w.events[-1]
    if target in record.audience:
        w.civic.suspicion.setdefault(target, {})[n] = event
        relationships.react(w, target, n, "theft", event)
    for part in record.observations:
        if not part.actor:
            continue
        for who in part.viewers:
            learn(
                w.people[who],
                part.actor,
                "theft",
                Evidence(
                    event=event,
                    origin=event,
                    author=who,
                    at=w.at,
                    via="sight",
                    statement=part.text,
                    confidence=90,
                    transferable=True,
                ),
            )
