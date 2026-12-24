"""Find ways to meet a need from the person's own repertoire and material evidence."""

from collections.abc import Iterator
from dataclasses import dataclass

from ..domain import Invalid
from ..domain.deliberation import Alternative
from ..domain.resources import Batch
from ..domain.state import World
from . import cargo, production


@dataclass(frozen=True)
class Prospect:
    batch: Batch
    evidence: tuple[int, ...]
    example: int

    def candidate(self, arrears: int) -> bool:
        """Everyday methods can meet an immediate need, but need a reason to become a vocation."""
        return bool(self.batch.rank or arrears or self.example)


def familiar(w: World, n: str) -> dict[str, int]:
    """A remembered example can justify a novice attempt. It cannot confer rank or tools."""
    p = w.people[n]
    known = dict.fromkeys(w.economy.familiar, 0)
    for skill in sorted(p.skills):
        if p.skills[skill]:
            known.setdefault(skill, 0)
    for group in p.examples.values():
        for skill, note in group.items():
            if note.occurrence not in {"lesson", "sighting"}:
                continue
            if not known.get(skill) or note.event < known[skill]:
                known[skill] = note.event
    known.update(p.learned_from)
    known.update((skill, work.latest) for skill, work in p.practice.items())
    return {skill: known[skill] for skill in sorted(known) if skill in production.TASKS}


def explore(w: World, n: str, *, excluded: dict[str, Alternative] | None = None) -> Iterator[Prospect]:
    """Try each known method against personal supplies, rights and reported conditions."""
    for skill, source in familiar(w, n).items():
        evidence = {source} if source else set()
        try:
            batch = production.quote(w, n, skill, n, anticipate=True, evidence=evidence)
        except production.Unavailable as exc:
            if excluded is not None:
                excluded[skill] = Alternative(
                    reason="Work on my own account.", excluded=str(exc), basis=sorted(evidence)
                )
            continue
        if batch.outputs:
            yield Prospect(batch, tuple(sorted(evidence)), source)
        elif excluded is not None:
            excluded[skill] = Alternative(
                reason="Work on my own account.",
                excluded="There is no finished product this shift.",
                basis=sorted(evidence),
            )


def producing(w: World, n: str, item: str) -> Iterator[Prospect]:
    """A quote may be wrong about a distant source. It confers no right to the stock."""
    for lead in explore(w, n):
        if lead.batch.outputs.get(item):
            yield lead


def enabled(w: World, n: str, gains: dict[str, int]) -> bool:
    """Only reopen a screened method if this receipt now covers a required input."""
    p = w.people[n]
    review = p.development.review
    if not review:
        return False
    blocked = {
        a.method
        for a in review.options.values()
        if a.interest == "independence" and a.method and a.excluded
    }
    if not blocked:
        return False
    for lead in explore(w, n):
        b = lead.batch
        if b.skill not in blocked or not lead.candidate(p.arrears):
            continue
        needs = b.supplies().get(n, {})
        if any(
            p.inventory.get(item, 0) - gains.get(item, 0) < required for item, required in needs.items()
        ):
            return True
    return False


def here(w: World, b: Batch) -> bool:
    """Bind water carried for this work, then verify access to every other requirement."""
    try:
        cargo.prepare_water(w, b, routine=True)
    except Invalid:
        return False
    return production.workplace(w, b) and production.sources(w, b, record=False)
