"""Compact evidence for all lives and the actual chains behind selected outcomes."""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from living_world.domain import DAY
from living_world.societies.life.journal import Ledger
from living_world.societies.life.report import repetition, summary, usage
from living_world.societies.life.social import SPEECH
from living_world.societies.model import Event
from living_world.societies.region.trial import HOME
from living_world.societies.reports import journal

SIGNIFICANT = {
    "accepted",
    "kept",
    "missed appointment",
    "admitted",
    "lesson",
    "trade",
    "receipt",
    "repair",
    "experiment",
    "unfulfilled",
    "wages",
    "resign",
    "death",
    "default",
    "estate",
    "loan",
    "performance",
    "theft",
    "routine change",
    "written",
    "read",
    "diversion",
    "tax",
    "reflection",
    "learning",
}


def trace(events: list[Event], number: int) -> list[int]:
    found = set[int]()
    stack = [number]
    while stack:
        index = stack.pop()
        if index not in found:
            found.add(index)
            stack.extend(events[index - 1].causes)
    return sorted(found)


def review(
    a: Ledger, line: str, rev: int | None, person: str = "", number: int = 0
) -> dict[str, object]:
    rev, w = a.load(line, rev)
    events, replies = journal(a, line, rev)
    if number:
        return {
            "chain": [events[i - 1].model_dump(exclude_defaults=True) for i in trace(events, number)]
        }
    by_actor = defaultdict[str, list[Event]](list)
    talkers = Counter[str]()
    messages = []
    for e in events:
        if e.kind in SPEECH:
            words = e.text.partition(": ")[2].partition(" · ")[0]
            messages.append((e.actor, words))
            talkers[e.actor] += 1
        if e.kind in SIGNIFICANT | SPEECH:
            for n in set(e.audience) | {e.actor}:
                by_actor[n].append(e)
    if person:
        return {
            "person": person,
            "present": w.people[person].place,
            "goals": w.lives[person].model_dump()["plans"],
            "experience": [(e.number, e.at // DAY + 1, e.kind, e.text) for e in by_actor[person]],
            "private": [(r["time"], r["motive"]) for r in replies if r["actor"] == person],
        }
    private = Counter(str(r["actor"]) for r in replies)
    roster = {
        n: dict(
            work=p.work,
            site=p.place,
            age=p.age,
            alive=p.alive,
            health=w.minds[n].health,
            mood=w.minds[n].mood,
            purse=p.coins,
            food=p.food,
            pressure=p.wage_due,
            debts=sum(p.debts.values()),
            decisions=private[n],
            spoken=talkers[n],
            events=Counter(e.kind for e in by_actor[n]),
            collaborators=sum(b.shared > 0 for b in w.social.bonds.get(n, {}).values()),
            trusted=sum(b.trust > 0 for b in w.social.bonds.get(n, {}).values()),
            skills={k: s.familiarity for k, s in w.material.skills[n].items()},
        )
        for n, p in w.people.items()
    }
    return dict(
        summary=summary(w, events),
        usage=usage(replies),
        across_days=repetition(messages),
        roster=roster,
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--home", type=Path, default=HOME)
    parser.add_argument("--line", default="d-month")
    parser.add_argument("--rev", type=int)
    parser.add_argument("--person", default="")
    parser.add_argument("--event", type=int, default=0)
    args = parser.parse_args()
    print(json.dumps(review(Ledger(args.home), args.line, args.rev, args.person, args.event), indent=2))


if __name__ == "__main__":
    main()
