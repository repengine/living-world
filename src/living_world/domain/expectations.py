"""What a resident hoped to obtain and what their particular effort returned."""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal

from . import Invalid, Record

if TYPE_CHECKING:
    from .state import Event, Person, World


class Expectation(Record):
    """A dated personal forecast. Its existence neither commits nor produces anything."""

    decision: int
    person: str
    method: str
    payer: str = ""
    wanted: dict[str, int]
    support: list[int] = []
    confidence: int = 0
    recent: int = 0
    alternative: str = ""

    @property
    def outlook(self) -> Literal["uncertain", "hopeful", "mixed", "doubtful"]:
        if self.confidence * self.recent < 0:
            return "mixed"
        if not self.confidence and not self.recent:
            return "uncertain"
        return "hopeful" if self.confidence + self.recent > 0 else "doubtful"

    @property
    def concern(self) -> str:
        return "pay from " + self.payer if self.payer else "produce with " + self.method

    def evidence(self, w: World, n: str) -> tuple[list[int], int, int]:
        belief = w.people[n].development.outlook.get(self.concern)
        effect = belief.influence(self.concern, w.day) if belief else None
        return (effect.sources, effect.lasting, effect.immediate) if effect else ([], 0, 0)

    def verify(self, w: World, n: str) -> None:
        if self.evidence(w, n) != (self.support, self.confidence, self.recent):
            raise Invalid("A forecast must come from the worker's own experience.")

    def check(self, w: World, n: str, method: str) -> None:
        record = w.current_event(self.decision)
        if (
            not 0 < self.decision <= w.serial
            or self.method != method
            or self.person != n
            or not self.wanted
            or min(self.wanted.values()) <= 0
            or self.payer
            and set(self.wanted) != {"coins"}
            or self.support != sorted(set(self.support))
            or any(not 0 < k < self.decision for k in self.support)
            or (self.confidence or self.recent)
            and not self.support
            or record
            and (record.actor != n or not record.comparison or record.comparison.expectation != self)
        ):
            raise Invalid("A forecast must refer to the resident's own earlier comparison.")

    def results(self, record: Event, performance: int) -> dict[str, int]:
        if self.payer:
            if record.kind != "wage" or len(record.settlements) != 1:
                raise Invalid("Only a new wage answers this expectation.")
            bill = record.settlements[0]
            if (bill.payer, bill.performance, bill.recipient) != (self.payer, performance, self.person):
                raise Invalid("Payment does not belong to this work.")
            if bill.coins + bill.balance != self.wanted["coins"]:
                raise Invalid("The settlement must match the original wage offer.")
            return {"coins": bill.coins}
        if record.number != performance or record.kind != "work" or record.beneficiary != self.person:
            raise Invalid("Only personal output answers this expectation.")
        return {item: max(0, record.changes.get(item, 0)) for item in self.wanted}


class Assessment(Record):
    anticipated: Expectation
    performance: int
    received: dict[str, int]

    @property
    def satisfied(self) -> bool:
        return all(self.received[item] >= amount for item, amount in self.anticipated.wanted.items())

    @property
    def surprise(self) -> bool:
        return self.anticipated.outlook == ("doubtful" if self.satisfied else "hopeful")

    def check(self, w: World, n: str, source: int) -> None:
        exp = self.anticipated
        receipt = w.current_event(source)
        effort = w.current_event(self.performance)
        exp.check(w, n, exp.method)
        if (
            not exp.decision < self.performance <= source <= w.serial
            or self.received.keys() != exp.wanted.keys()
            or min(self.received.values()) < 0
            or effort
            and (
                effort.actor != n
                or effort.kind != "work"
                or effort.skill != exp.method
                or effort.resolution
                and effort.resolution.decision != exp.decision
            )
            or receipt
            and (receipt.actor != n or exp.results(receipt, self.performance) != self.received)
        ):
            raise Invalid("A forecast must be compared with the actual performance and receipt.")


def compare(w: World, expectation: Expectation, performance: int, source: int) -> Assessment:
    record = w.current_event(source)
    if not record or record.at != w.at:
        raise Invalid("A personal assessment needs a current receipt.")
    result = Assessment(
        anticipated=expectation,
        performance=performance,
        received=expectation.results(record, performance),
    )
    result.check(w, record.actor, source)
    return result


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
