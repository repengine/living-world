"""A compact reading of one person's accounts, rebuilt from the sources on demand."""

from dataclasses import dataclass

from .claims import Belief, Evidence, Understanding


@dataclass(frozen=True)
class Judgment:
    belief: Belief
    current: tuple[Evidence, ...]
    contrary: tuple[Evidence, ...]
    amended: tuple[Evidence, ...]

    def sources(self) -> tuple[int, ...]:
        """A reference is local to the listener, never a private event in a sender's life."""
        return tuple(e.reference for e in (*self.current, *self.contrary, *self.amended))

    def describe(self) -> str:
        """Expose a contrary voice even when there are many supporting statements."""

        def sample(items: tuple[Evidence, ...]) -> list[str]:
            if not items:
                return []
            lines = [items[0].statement]
            if len(items) > 1:
                lines.append("Other sources include " + ", ".join(e.claimant for e in items[1:4]) + ".")
            return lines

        positive = tuple(e for e in self.current if e.supports)
        negative = tuple(e for e in self.current if not e.supports)
        lines = sample(positive) + sample(negative)
        if self.contrary:
            lines.append("There is a different identification. " + self.contrary[0].statement)
        if self.amended:
            lines.append(self.amended[-1].statement + " That account was corrected.")
        return " ".join(lines)


def assess(p: Understanding, belief: Belief) -> Judgment:
    current = tuple(belief.sources())
    revised: dict[str, Evidence] = {}
    for e in belief.evidence:
        if e.withdrawn and (e.claimant not in revised or e.withdrawn > revised[e.claimant].withdrawn):
            revised[e.claimant] = e
    return Judgment(
        belief,
        current,
        p.competing(belief) if belief.alternatives else (),
        tuple(sorted(revised.values(), key=lambda e: e.withdrawn)),
    )


def accounts_heard(p: Understanding, limit: int = 8) -> list[str]:
    heard = [assess(p, b) for b in p.beliefs.values() if any(e.route for e in b.evidence)]
    heard.sort(key=lambda summary: max(summary.sources()))
    return [s.describe() for s in heard[-limit:]]


def grounds(p: Understanding, person: str) -> tuple[int, ...]:
    return tuple(
        dict.fromkeys(
            event
            for view in p.beliefs.values()
            if view.subject == person and any(e.transferable for e in view.evidence)
            for event in assess(p, view).sources()
        )
    )
