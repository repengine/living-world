"""A person can write freely or make a contemporaneous copy of a particular episode."""

from ..domain import DAY, Invalid
from ..domain.experience import History, Note
from ..domain.state import Person, Task, World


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
    if len(record) > 40:
        del record[min(record)]
