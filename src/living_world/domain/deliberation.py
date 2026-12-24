"""A private comparison at the time a person was able to review what they knew."""

from typing import Literal

from . import Invalid, Record


class Alternative(Record):
    """Absence from the ballot must have a reason. An unseen option cannot enter the record."""

    reason: str
    basis: list[int] = []
    excluded: str = ""
    score: int | None = None


class Comparison(Record):
    options: dict[str, Alternative]
    choice: str
    routine: str = ""
    urgent: bool = False
    judgment: Literal["policy", "local", "retained"] = "policy"

    @property
    def scores(self) -> dict[str, int]:
        return {k: a.score for k, a in self.options.items() if a.score is not None}

    @property
    def basis(self) -> list[int]:
        return list(dict.fromkeys(i for a in self.options.values() for i in a.basis))

    @property
    def outcome(self) -> str:
        if self.urgent:
            return "urgent"
        if len(self.scores) < 2:
            return "no alternative"
        if self.choice == self.routine:
            return "preferred routine"
        return "chose an alternative"

    def check(self, number: int) -> None:
        scores = self.scores
        if (
            self.choice not in scores
            or self.routine
            and self.routine not in self.options
            or self.urgent
            and len(scores) != 1
            or any(
                not label
                or not a.reason
                or bool(a.excluded) == (a.score is not None)
                or a.basis != sorted(set(a.basis))
                for label, a in self.options.items()
            )
            or any(not 0 < i < number for i in self.basis)
        ):
            raise Invalid("A choice requires an eligible proposal and dated personal reasons.")
