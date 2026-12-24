"""Follow a worker's anticipated return to their own output or the employer's payment."""

from ..domain import development
from ..domain.expectations import Expectation, compare
from ..domain.resources import Batch
from ..domain.state import Task, World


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
