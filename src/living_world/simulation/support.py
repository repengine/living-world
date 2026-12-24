"""Who can offer personal care, and what giving it would cost that person."""

from ..domain import rations
from ..domain.presence import ADULT, can_address, enough_effort
from ..domain.state import DAY, World
from . import access, attendance


def supervisor(w: World, n: str, ward: str) -> bool:
    p = w.people[ward]
    return access.duty(w, n, ward) or bool(
        p.age < ADULT and n in p.parents and p.home and w.people[n].home == p.home
    )


def household(w: World, ward: str) -> list[str]:
    """Start with known relatives. Sharing a dwelling is an opportunity, never consent."""
    p = w.people[ward]
    residents = (n for n, q in w.people.items() if p.home and q.home == p.home)
    names = dict.fromkeys([p.guardian, *p.parents, p.partner, *p.known_children, *residents])
    return [n for n in names if n and n != ward and can_address(w, n, ward)]


def available(w: World, n: str, k: str, seconds: int, effort: int = 0) -> bool:
    """A brief service costs time even when it takes no hour of heavy work."""
    p = w.people[n]
    return (
        n != w.player
        and n not in w.tasks
        and n not in w.suspended
        and n not in w.civic.imprisoned
        and p.health > 15
        and p.age >= 12
        and can_address(w, n, k)
        and enough_effort(p, 0, effort)
        and attendance.free_until(w, n, (w.day + 1) * DAY) >= w.at + seconds
    )


def judgment(
    w: World, n: str, k: str, *, effort: int, food: int = 0, opportunity: int = 0, urgent: bool = False
) -> dict[str, int]:
    """Compare attachment and duty with unmet needs and resources that would be forgone."""
    p = w.people[n]
    relation = p.bonds.get(k)
    trust = relation.trust + relation.affection - relation.resentment if relation else 0
    concern = p.customs.get("care", 50) + p.traits.get("empathy", 50) + trust + p.reputation.get(k, 0)
    if supervisor(w, n, k):
        concern += 50
    if urgent:
        concern += 20
    spare = max(0, p.inventory.get("food", 0) - rations.remaining(w, n))
    burden = 80 + 10 * p.hunger + 8 * p.thirst + max(0, 50 - p.health)
    burden += 15 * max(0, food - spare) + opportunity
    if effort and effort >= p.labor:
        burden += 15
    return {"help": concern, "keep time and supplies": burden}


def decide(
    w: World,
    n: str,
    k: str,
    kind: str,
    offer: str,
    *,
    seconds: int,
    effort: int = 0,
    food: int = 0,
    opportunity: int = 0,
    urgent: bool = False,
    causes: tuple[int, ...] = (),
    needed: int = 0,
) -> int:
    """Emit a private comparison only for someone who can actually take part."""
    if not available(w, n, k, seconds, effort):
        return 0
    witness = w.emit(
        n,
        "care opportunity",
        f"{n} noticed that {k} could use help.",
        audience=[n],
        counterparty=k,
        changes={"needed": needed, "urgent": int(urgent)},
        causes=list(causes),
    )
    scores = judgment(w, n, k, effort=effort, food=food, opportunity=opportunity, urgent=urgent)
    willing = scores["help"] > scores["keep time and supplies"]
    event = w.emit(
        n,
        kind,
        f"{n} considered helping {k}.",
        audience=[],
        counterparty=k,
        choice=offer if willing else "decline",
        changes={**scores, "hours": effort, "needed": needed, "seconds": seconds, "portions": food},
        causes=[witness],
    )
    return event if willing else 0
