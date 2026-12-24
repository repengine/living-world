"""Sleep is elapsed time. Moving a command boundary cannot change its value."""

from pydantic import Field

from . import DAY, Record
from .calendar import H


class Recovery(Record):
    """Amounts are seconds across all actual intervals since the daily accounting."""

    observed: int = Field(default=0, ge=0)
    outdoors: int = Field(default=0, ge=0)
    freezing: int = Field(default=0, ge=0)
    rough: int = Field(default=0, ge=0)
    dry: bool | None = None
    roof: int = Field(default=0, ge=0)
    garment: int = Field(default=0, ge=0)
    asleep: int = Field(default=0, ge=0)
    without_bed: int = Field(default=0, ge=0)
    disturbed: int = Field(default=0, ge=0)
    sick: int = Field(default=0, ge=0)
    restored: int = Field(default=0, ge=0)
    debt: int = Field(default=0, ge=0)
    loss: int = Field(default=0, ge=0)
    source: int = Field(default=0, ge=0)

    def chill(self) -> int:
        """Sustained exposure for a normal sleep interval costs one hour per hazard."""
        return int(self.outdoors >= DAY // 4) + int(self.freezing >= DAY // 4)

    def effective(self) -> int:
        return self.asleep - self.disturbed // 2

    def earned(self) -> int:
        """Allow up to three points of recovery across the entire day."""
        return min(3, (self.effective() - self.sick // 2) // H)

    def short(self, remaining: int = 0) -> int:
        # One hour asleep offsets three awake. Only time actually simulated is due.
        return max(0, self.debt + (self.observed + remaining) // 4 - self.effective())

    def valid(self, serial: int) -> bool:
        return (
            0 <= self.disturbed + self.sick <= self.asleep <= self.observed <= DAY
            and max(self.outdoors, self.freezing, self.rough) <= self.observed
            and self.without_bed <= self.asleep
            and self.disturbed <= self.outdoors + self.freezing + self.without_bed
            and 0 <= self.restored <= self.earned()
            and self.loss <= 8
            and max(self.source, self.roof, self.garment) <= serial
        )


class Rest(Record):
    """Elapsed effects since the last interruption or start of a rest."""

    seconds: int = Field(default=0, ge=0)
    healing: int = Field(default=0, ge=0)

    def record(self) -> dict[str, int]:
        result = {"sleep": self.seconds, "health": self.healing} if self.seconds else {}
        self.seconds = self.healing = 0
        return result


class SleepSearch(Record):
    """The original sleep opportunity continues to shrink across visits."""

    started: int = Field(ge=0)
    before: int = Field(gt=0)
    hours: int = Field(ge=1, le=24)
    reason: str
    needed: int = Field(ge=0)
    tried: list[str] = []
    consulted: bool = False
