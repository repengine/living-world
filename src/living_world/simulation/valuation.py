"""Trace how remembered results affect an uncertain use of time or supplies."""

from dataclasses import dataclass, field

from ..domain.deliberation import Alternative
from ..domain.impressions import Influence
from ..domain.state import Person


def caution(p: Person, day: int) -> int:
    """Which loss is the person responding to, and how close were they?

    The family record can include other deaths they witnessed. Only their
    own appraisal can change their willingness to risk a fruitless attempt.
    """
    loss = p.development.outlook.get("bereavement")
    if not loss or not loss.influence("bereavement", day).points:
        return 0
    other = next((k for k, event in p.losses.items() if event == loss.event), "")
    bond = p.bonds.get(other)
    closeness = max(0, bond.attachment - bond.resentment) if bond else 0
    willingness = p.traits.get("risk", 50)
    return 1 + min(3, closeness * (100 - willingness) // 1500)


@dataclass
class Valuation:
    person: Person
    day: int
    effects: dict[str, list[Influence]] = field(default_factory=dict)

    def weigh(self, label: str, issue: str, factor: int = 1, *, downside: bool = False) -> int:
        prior = self.person.development.outlook.get(issue)
        if not prior:
            return 0
        effect = prior.influence(issue, self.day, factor)
        if not effect.points or downside and effect.points > 0:
            return 0
        self.effects.setdefault(label, []).append(effect)
        return effect.points

    def next_change(self, due: int) -> int:
        """An immediate concern may fade before the next routine review."""
        for effects in self.effects.values():
            for effect in effects:
                if effect.immediate:
                    due = min(due, self.person.development.outlook[effect.issue].until)
        return due

    def exposure(self, label: str, option: Alternative) -> int:
        stake = option.stake
        if not stake or not (factor := caution(self.person, self.day)):
            return 0
        last = any(self.person.inventory.get(item, 0) <= qty for item, qty in stake.materials.items())
        scarce_time = stake.minutes >= self.person.labor * 60
        penalty = self.weigh(label, "bereavement", factor + int(last) + int(scarce_time))
        option.reason += " I am reluctant to risk that while coping with a loss."
        return penalty
