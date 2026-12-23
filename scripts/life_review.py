"""Compact evidence for all lives and the actual chains behind selected outcomes."""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from living_world.domain import DAY, Invalid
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
    "failed",
    "danger",
    "arrears",
    "received",
    "lapsed",
    "inspection",
    "practice",
    "levy",
    "repayment",
}


def trace(events: list[Event], number: int) -> list[int]:
    if not 1 <= number <= len(events):
        raise Invalid("Choose an existing event number")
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
    meetings = defaultdict[tuple[str, str], list[int]](list)
    days = defaultdict[str, set[int]](set)
    repeats = Counter[tuple[str, str, str]]()
    for e in events:
        if e.kind in SPEECH:
            words = e.text.partition(": ")[2].partition(" · ")[0]
            messages.append((e.actor, words))
            talkers[e.actor] += 1
        if e.kind == "kept":
            a1, a2 = sorted(e.audience)
            meetings[a1, a2].append(e.number)
            repeats[a1, a2, e.text.partition(" met for ")[2]] += 1
        if e.kind == "decision" and json.loads(e.text)["route"] == "private":
            days[e.actor].add(e.at // DAY)
        if e.kind in SIGNIFICANT | SPEECH:
            for n in set(e.audience) | {e.actor}:
                by_actor[n].append(e)
    if person:
        return {
            "person": person,
            "present": w.people[person].place,
            "goals": w.lives[person].model_dump()["plans"],
            "experience": [(e.number, e.at // DAY + 1, e.kind, e.text) for e in by_actor[person]],
            "private": [
                (e.number, e.at, data["kind"], data["reason"])
                for e in events
                if e.actor == person
                and e.kind == "decision"
                and (data := json.loads(e.text))["route"] == "private"
            ],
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
            days_consulted=len(days[n]),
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
        meetings=[dict(pair=[k, v], events=seq) for (k, v), seq in sorted(meetings.items())],
        same_pair_and_purpose=sum(count - 1 for count in repeats.values()),
        event_count=len(events),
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
