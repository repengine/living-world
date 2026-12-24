"""Construct explicit player views. Private world records never cross the HTTP boundary."""

from itertools import groupby

from .campaign import Turn, World
from .campaign_clock import here
from .domain import DAY
from .society import time_label


def stamp(at: int) -> str:
    return f"Day {at // DAY + 1} · {at % DAY // 3600:02d}:{at % 3600 // 60:02d}"


def scene(w: World) -> dict[str, object]:
    a = w.pc
    site = w.places[a.place]
    present = here(w)
    people = []
    for n in a.known:
        person = w.people[n]
        tie = a.ties.get(n)
        people.append(
            dict(
                name=n,
                job=person.occupation,
                appearance=person.appearance if n in present or tie else "",
                here=n in present,
                history=tie.memories if tie else [],
                promises=tie.promises if tie else [],
                feelings=tie.feelings if tie else {},
                wares=[k for k, v in w.items.items() if v.holder == v.owner == n]
                if n in present
                else [],
            )
        )
    return dict(
        title=w.title,
        custom=bool(w.creation_brief),
        culture=w.culture.model_dump(),
        when=stamp(w.at),
        player=w.player,
        calendar={n: stamp(at) for n, at in a.calendar.items()},
        season=time_label(w),
        partner=a.partner,
        kin=a.kin,
        projects=a.projects,
        milestones=a.milestones,
        alive=a.alive,
        ended=w.ended,
        age=a.age,
        occupation=a.occupation,
        home=a.home,
        place=a.place,
        detail=site.detail,
        routes=site.routes,
        places=[
            dict(name=n, routes=w.places[n].routes, detail=w.places[n].detail if n == a.place else "")
            for n in a.visited
        ],
        people=people,
        coins=a.coins,
        debts=a.debts,
        currency=w.currency,
        prices=w.prices,
        business=a.business,
        allegations=a.allegations,
        membership=a.membership,
        skills=a.skills,
        lessons={k: len(v) for k, v in a.lessons.items()},
        wounds=[
            dict(cause=x.cause, severity=x.severity, due=stamp(x.due) if x.due else "")
            for x in a.wounds
        ],
        items=[
            dict(name=n, detail=x.detail, owner=x.owner, held=x.holder == w.player)
            for n, x in w.items.items()
            if w.player in (x.owner, x.holder)
        ],
        knowledge=[r.model_dump() for r in a.beliefs],
        news=[r.model_dump() for r in w.news],
        groups={n: g.agenda for n, g in w.groups.items()},
        dispute=(
            dict(
                notice=w.dispute.notice,
                ready=w.can_mediate(),
            )
            if w.dispute and not w.groups[w.dispute.sponsor].finished
            else None
        ),
        openings={
            n: dict(place=g.site, until=stamp(g.vacancy)) for n, g in w.groups.items() if g.hiring(w.at)
        },
        festival=w.festival,
        craft=w.craft,
        power=w.power,
        letters=[
            dict(sender=m.sender, recipient=m.recipient, body=m.body)
            for m in w.letters
            if m.sender == w.player or (m.status == "delivered" and m.recipient == w.player)
        ],
        successors=[n for n in a.known if w.people[n].alive] if not a.alive else [],
        models=w.models,
    )


def reading(t: Turn, observer: str, at: int) -> str:
    """Group identical daily work in the reading view. Keep dated entries in the Chronicle."""
    if "days ago · " not in t.line:
        return ""
    paragraphs = t.line.split("\n\n")
    witnessed = {
        f"{days} days ago · {e.text}": (days, e.actor, e.text)
        for e in t.events
        if e.kind == "PersonalProjectWork"
        and observer in e.audience
        and (days := at // DAY - e.at // DAY) > 1
    }
    if not witnessed:
        return ""
    output: list[str] = []
    start = last = 0
    current: list[tuple[str, str]] = []

    def flush() -> None:
        label = str(start) if start == last else f"{last}–{start}"
        output.extend(f"{label} days ago · {text}" for _, text in current)

    for day, group in groupby(paragraphs, lambda line: witnessed[line][0] if line in witnessed else 0):
        if day:
            work = [(witnessed[line][1], witnessed[line][2]) for line in group]
            if day != last - 1 or work != current:
                flush()
                start, current = day, work
            last = day
        else:
            flush()
            current = []
            output.extend(group)
    flush()
    return "\n\n".join(output) if len(output) < len(paragraphs) else ""


def record(t: Turn, observer: str, revision: int, at: int, request: str) -> dict[str, object]:
    checks = [e.check.model_dump() for e in t.events if e.check and observer in e.audience]
    return dict(
        revision=revision,
        when=stamp(at),
        input=request,
        line=t.line,
        reading=reading(t, observer, at),
        checks=checks,
    )
