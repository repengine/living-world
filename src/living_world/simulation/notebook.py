"""A person can write freely or make a contemporaneous copy of a particular episode."""

from ..domain import DAY, Invalid
from ..domain.experience import NOTE_LIMIT, History, Note
from ..domain.knowledge import remember
from ..domain.presence import can_work
from ..domain.recollection import Recollection
from ..domain.state import Person, Task, World
from . import attendance, timing
from .decisions import Ask, weigh
from .proposals import Submit


def _recent(p: Person, at: int) -> list[History]:
    """Include encounters still personally remembered even on a busy day."""
    records = [m for group in p.episodes.values() for m in group]
    return [
        m
        for m in [*records, *p.milestones, *p.memories]
        if 0 <= at - m.at <= DAY and m.via not in {"sight", "sound", "inference"}
    ]


def excerpt(w: World, n: str, name: str) -> Task:
    matches = [
        m for m in _recent(w.people[n], w.at) if m.shared and m.other.casefold() == name.casefold()
    ]
    if not matches:
        raise Invalid("There is no recent shared encounter with that person to copy.")
    last = max(matches, key=lambda m: m.event)
    return Task(actor=n, verb="record", agreement=last.event, proof=last.other)


def source(w: World, t: Task) -> History | None:
    if bool(t.item) == bool(t.agreement):
        raise Invalid("Write your own words or copy one recent episode.")
    if not t.agreement:
        return None
    p = w.people[t.actor]
    if any(entry.copy_of and entry.copy_of.event == t.agreement for entry in p.record.values()):
        raise Invalid("That entry has already been made.")
    for m in _recent(p, w.at):
        if m.event == t.agreement and (not t.proof or m.shared and t.proof == m.other):
            return m
    raise Invalid("That occurrence is no longer clear enough to copy.")


def write(w: World, t: Task) -> None:
    t.require_completion(w)
    n = t.actor
    record = w.people[n].record
    m = source(w, t)
    note = Note(writer=n, at=w.at, words=t.item, copy_of=m.model_copy(deep=True) if m else None)
    written = w.emit(n, "written", note.inscription(), causes=[t.agreement])
    record[written] = note
    if len(record) > NOTE_LIMIT:
        del record[min(record)]


def _occasion(p: Person, at: int) -> History | None:
    """Weigh events that had personal meaning or established an obligation."""
    dated = {note.copy_of.event for note in p.record.values() if note.copy_of}
    active = {prior.event for prior in p.development.feeling(at // DAY)}
    return max(
        (
            m
            for m in p.memories
            if m.shared
            and m.event not in dated
            and 0 <= at - m.at <= DAY
            and (m.event in active or m.weight > 1)
        ),
        key=lambda m: (m.weight, m.event in active, m.event),
        default=None,
    )


def consider(w: World, ask: Ask, *, submit: Submit) -> None:
    """A shared encounter can compete for spare time after correspondence."""
    for n in w.living():
        p = w.people[n]
        if n == w.player or n in w.journeys or n in w.suspended or not can_work(w, n):
            continue
        if not (m := _occasion(p, w.at)):
            continue
        minutes = timing.MINUTES["record"]
        finish = w.at + 60 * minutes
        if finish > m.at + DAY or attendance.free_until(w, n, finish) < finish:
            continue
        choice, decision = weigh(
            w,
            n,
            f"I could spend {minutes} minute recording the {m.kind} involving {m.other} while it is fresh.",
            {
                "rely on memory": p.development.faculties.memory + 10 * (p.hunger + p.thirst),
                "make an entry": p.traits.get("diligence", 50) + m.weight,
            },
            ask,
            kind="notebook decision",
            causes=(m.event,),
        )
        if choice == "make an entry":
            submit(w, Task(actor=n, verb="record", agreement=m.event, proof=m.other, decision=decision))


def _review(w: World, t: Task) -> Recollection:
    p = w.people[t.actor]
    story = p.recollections.get(t.proof)
    note = p.record.get(t.citation)
    if (
        not story
        or not story.uncertain
        or story.checked
        or story.reply != t.agreement
        or not note
        or not note.copy_of
        or note.writer != t.actor
        or not story.episode.event < t.citation < story.reply
        or not story.matches(note.copy_of)
    ):
        raise Invalid("The entry must document the particular encounter I was unsure about.")
    return story


def validate(w: World, t: Task) -> None:
    if t.verb == "record":
        source(w, t)
    elif t.verb == "consult":
        _review(w, t)


def consult(w: World, t: Task) -> None:
    t.require_completion(w)
    story = _review(w, t)
    n = t.actor
    text = story.correction()
    event = w.emit(n, "checked note", text, causes=[story.reply, t.citation, t.decision])
    story.entry = t.citation
    story.checked = event
    remember(w, n, event, "checked note", text)


def reconsider(w: World, t: Task, ask: Ask, *, submit: Submit) -> None:
    """An uncertain answer can prompt someone to spend time checking a dated entry."""
    n, other = t.target, t.actor
    p = w.people[n]
    story = p.recollections.get(other)
    if (
        not story
        or not story.uncertain
        or story.checked
        or story.reply <= t.cause
        or n == w.player
        or n in w.suspended
        or n in w.journeys
        or not can_work(w, n)
    ):
        return
    index = next(
        (
            i
            for i, note in p.record.items()
            if note.copy_of and note.copy_of.event == story.episode.event
        ),
        0,
    )
    finish = w.at + 60 * timing.MINUTES["consult"]
    if not index or attendance.free_until(w, n, finish) < finish:
        return
    choice, decision = weigh(
        w,
        n,
        f"I was unsure of a date when I spoke to {other}. I could take a minute to look up the entry.",
        {
            "leave it there": p.traits.get("pride", 50) + 10 * (p.hunger + p.thirst),
            "check the date": p.traits.get("diligence", 50) + p.traits.get("curiosity", 50) // 2,
        },
        ask,
        kind="recall decision",
        causes=(
            story.reply,
            story.episode.event,
            story.association.event if story.association else 0,
            index,
        ),
    )
    if choice == "check the date":
        submit(
            w,
            Task(
                actor=n,
                verb="consult",
                agreement=story.reply,
                citation=index,
                proof=other,
                decision=decision,
            ),
        )
