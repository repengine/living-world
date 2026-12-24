"""Follow a worker's anticipated return to their own output or the employer's payment."""

from ..domain import development
from ..domain.expectations import Expectation, compare
from ..domain.resources import Batch
from ..domain.state import Person, Task, World


def anticipate(w: World, b: Batch | None) -> Expectation | None:
    if not b or b.worker == w.player or not b.payer and b.account != b.worker:
        return None
    goals = {"coins": b.wage} if b.payer else {k: v for k, v in b.outputs.items() if v > 0}
    if not goals:
        return None
    expectation = Expectation(
        decision=w.serial + 1, person=b.worker, method=b.skill, payer=b.payer, wanted=goals
    )
    expectation.support, expectation.confidence, expectation.recent = expectation.evidence(w, b.worker)
    return expectation


def personal_output(w: World, t: Task, source: int) -> None:
    if not t.expectation or t.actor == w.player:
        return
    result = compare(w, t.expectation, source, source)
    obtained = ", ".join(f"{result.received[k]} of {v} {k}" for k, v in t.expectation.wanted.items())
    development.interpret(
        w,
        t.actor,
        source,
        t.expectation.concern,
        1 if result.satisfied else -1,
        "satisfied" if result.satisfied else "disappointed",
        f"I made {obtained} for myself.",
        result=result,
        expected=result.satisfied and not result.surprise,
        lasting=not result.satisfied,
    )


def satisfying_work(p: Person, method: str, day: int) -> list[int]:
    """Voluntary, recently rewarding repetitions can make stability attractive."""
    if p.arrears or p.hunger or p.thirst or p.grief or p.health < 65:
        return []
    results: dict[int, int] = {}
    for feeling in p.development.outlook.values():
        if day >= feeling.until or feeling.direction < 0:
            continue
        for appraisal in reversed(feeling.evidence):
            result = appraisal.result
            if day - appraisal.day >= feeling.until - feeling.day:
                break
            if not result or result.anticipated.method != method:
                continue
            if not result.satisfied:
                break
            if result.anticipated.alternative:
                results.setdefault(appraisal.day, appraisal.experience.event)
    # An isolated happy outcome cannot yet establish a satisfying routine.
    return sorted(results.values())[-3:] if len(results) > 1 else []
