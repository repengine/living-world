"""Spoiler-bearing diagnostics. Kept off the player server."""

import json
from collections import Counter

from ..domain import DAY
from .archive import EVENTS, Archive, Journal
from .minds import perspective
from .model import Event, Society
from .region.state import Region


def journal[W: Society | Region](
    a: Journal[W], name: str, rev: int
) -> tuple[list[Event], list[dict[str, object]]]:
    events: list[Event] = []
    answers: list[dict[str, object]] = []
    with a.connect() as db:
        meta = db.execute("SELECT * FROM lines WHERE name=?", (name,)).fetchone()
        if meta["parent"]:
            events, answers = journal(a, meta["parent"], meta["base"])
        for row in db.execute(
            "SELECT rev,at,events,replies FROM frames WHERE line=? AND rev<=? ORDER BY rev", (name, rev)
        ):
            events.extend(EVENTS.validate_json(row["events"]))
            for key, raw in json.loads(row["replies"]).items():
                actor, role, _ = json.loads(key)
                answers.append(
                    dict(
                        actor=actor,
                        role=role,
                        time=row["at"],
                        revision=row["rev"],
                        line=name,
                        **json.loads(raw),
                    )
                )
    return events, answers


def report(a: Archive, name: str, rev: int | None = None) -> dict[str, object]:
    rev, w = a.load(name, rev)
    events, answers = journal(a, name, rev)
    chains: dict[int, list[int]] = {}
    for e in events:
        chains[e.number] = max((chains[c] for c in e.causes), key=len, default=[]) + [e.number]
    leaders = sorted((v for v in chains.values() if len(v) > 1), key=len, reverse=True)
    households = sorted({x.home for x in w.people.values()})
    counts = Counter(str(r["actor"]) for r in answers if r["role"] == "Character")
    intents = Counter((str(r["actor"]), str(r.get("intent", ""))) for r in answers)
    eligible = [
        r for r in answers if r["role"] == "Character" and "vote" not in r and not r.get("routine")
    ]
    initiatives = Counter(str(r["actor"]) for r in eligible)
    windows = []
    for start, end in ((0, 90), (90, 182), (182, 273), (273, 365)):
        if end * DAY > w.at:
            break
        active = {str(r["actor"]) for r in eligible if start * DAY <= int(str(r["time"])) < end * DAY}
        windows.append(
            dict(
                days=[start, end],
                active=len(active),
                review=[
                    n
                    for n, x in w.people.items()
                    if x.alive and x.age >= 16 and n not in active and n != w.player
                ],
            )
        )
    index = {e.number: e for e in events}
    extended = [
        chain
        for chain in leaders
        if index[chain[-1]].at - index[chain[0]].at >= 30 * DAY
        and len({w.people[index[i].actor].home for i in chain if index[i].actor in w.people}) >= 2
    ]
    return dict(
        initiative_counts=dict(initiatives),
        seasonal_review=windows,
        cross_household_month_chains=extended[:10],
        branch=name,
        revision=rev,
        source="live" if w.routes else "offline fixture",
        elapsed_days=w.at / DAY,
        setting=w.setting,
        people=len(w.people),
        living=sum(x.alive for x in w.people.values()),
        decisions=len(answers),
        requests_by_role=dict(Counter(str(r["role"]) for r in answers)),
        event_counts=dict(Counter(e.kind for e in events)),
        reviews={n: x.reviews for n, x in w.people.items()},
        households={h: [n for n, x in w.people.items() if x.home == h] for h in households},
        silent=[n for n, x in w.people.items() if not counts[n] and x.alive],
        repeated=sum(x - 1 for x in intents.values()),
        longest_chains=leaders[:10],
        stocks=w.stock,
        coins=sum(x.coins for x in w.people.values())
        + w.treasury
        + sum(x.funds for x in w.groups.values()),
        pending_promises=sum(len(x.promises) for x in w.people.values()),
        knowledge={n: json.loads(perspective(w, n)) for n in w.people},
        institutions={n: g.model_dump() for n, g in w.groups.items()},
        events=[e.model_dump() for e in events],
        answers=answers,
    )


def markdown(data: dict[str, object]) -> str:
    return "# Society report\n\n" + "\n\n".join(
        f"## {k.replace('_', ' ').title()}\n\n```json\n{json.dumps(v, indent=2, ensure_ascii=False)}\n```"
        for k, v in data.items()
    )


def play_view(a: Archive, name: str) -> dict[str, object]:
    rev, w = a.load(name)
    if not w.player:
        return {"revision": rev, "message": "Enter on a branch first."}
    n = w.player
    events, _ = journal(a, name, rev)
    visible = [e for e in events if n in e.audience]
    return dict(
        revision=rev,
        view=json.loads(perspective(w, n)),
        history=[
            dict(
                at=e.at,
                speaker=e.actor,
                text=e.text,
                kind=e.kind,
                mechanics=e.check.summary() if e.check else None,
            )
            for e in visible[-20:]
        ],
        log=[e.check.model_dump() for e in visible if e.check],
    )
