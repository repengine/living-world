"""What someone might tell a returning acquaintance about their work."""

from dataclasses import dataclass

from ..domain import DAY
from ..domain.expectations import satisfying_work
from ..domain.recollection import last_visit
from ..domain.state import Person
from .production import trade


@dataclass(frozen=True)
class Account:
    words: str
    skill: str
    # Private reasons for these words. The listener hears only the words.
    basis: tuple[int, ...] = ()

    def claim(self, reply: str) -> str:
        """Only an exact statement can suggest a teacher. Hearing it never proves competence."""
        return self.skill if self.words == reply and self.skill != "home" else ""


def _experience(p: Person, since: int, usual: str) -> Account | None:
    mastery = p.development.active("mastery")
    relevant = max(
        (skill for skill, work in p.practice.items() if skill != usual and work.first > since),
        key=lambda s: (
            bool(mastery and mastery.subject == s),
            p.practice[s].count,
            p.practice[s].latest,
        ),
        default="",
    )
    if not relevant:
        return None
    example = p.practice[relevant].current.last
    more = f"I've also tried my hand at {relevant} work in {example.place}."
    basis: tuple[int, ...] = (example.event,)
    if mastery and mastery.subject == relevant:
        more += " I'd like to get better at it."
        basis += (mastery.origin,)
    return Account(more, relevant, basis)


def _choice(p: Person, since: int, usual: str, day: int) -> Account | None:
    d = p.development
    # A trial can disappoint. It need not yield practice in a new trade.
    latest = max(
        (
            item
            for feeling in d.outlook.values()
            for item in feeling.evidence
            if item.trial
            and item.experience.source == p.name
            and item.experience.event > since
            and item.experience.skill == usual
        ),
        key=lambda item: item.experience.event,
        default=None,
    )
    review = d.review
    if (
        latest
        and latest.trial
        and (latest.experience.event > d.source or not review or not review.content)
    ):
        sample = latest.trial.material
        words = {
            "success": f"I tried a new method with {sample}. It worked well enough to use again.",
            "cost": f"I learned something from a trial with {sample}, even though it failed.",
            "setback": f"I tried a new method with {sample} and ruined the sample.",
        }
        return Account(
            f"{words[latest.trial.outcome]} I felt {latest.feeling}.", usual, (latest.experience.event,)
        )
    if not review or d.source <= since or review.urgent:
        return None
    if (
        review.content
        and review.options[review.routine].method == usual
        and satisfying_work(p, usual, day)
    ):
        return Account(
            "Work has suited me lately. I had a chance to try something else and chose to carry on.",
            usual,
            (*review.satisfactions, d.source),
        )
    for option in review.alternatives:
        if option.method == usual and option.requires and option.interest == "mastery":
            material = next(iter(option.requires))
            if p.inventory.get(material, 0) < option.requires[material]:
                return Account(
                    f"I thought about trying a new method. I was short of {material}.",
                    usual,
                    (d.source,),
                )
    return None


def work(p: Person, listener: str, at: int | None) -> Account:
    """A title can stay the same while the work itself changes."""
    article = "an" if p.work[:1].lower() in "aeiou" else "a"
    usual = trade(p.work)
    title = Account(f"I’m {article} {p.work}.", usual)
    meeting = last_visit(p.episodes.get(listener, ()), before=at)
    known = p.bonds.get(listener)
    if not meeting or not known or known.trust <= known.resentment:
        return title
    story = _experience(p, meeting.event, usual)
    if not story and at is not None:
        story = _choice(p, meeting.event, usual, at // DAY)
    if not story or any(s.casefold() in story.words.casefold() for s in p.protected):
        return title
    return Account(f"{title.words} {story.words}", story.skill, (meeting.event, *story.basis))
