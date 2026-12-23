"""Rebuild published C20 evidence packets and a matched quiet control, without inference."""

import json
from collections import Counter
from pathlib import Path

from living_world.societies.engine import Ask
from living_world.societies.living.engine import Day, Ledger
from living_world.societies.living.trial import LIMIT, LINE, reconcile
from living_world.societies.living.world import World, opening
from living_world.societies.minds import Task
from living_world.societies.model import Command, Proposal, Ruling
from living_world.societies.region.state import Choice
from living_world.societies.region.trial import HOME, Repeat
from living_world.societies.reports import journal


class Reader(Ledger):
    def __init__(self, root: Path) -> None:
        super().__init__(root)
        self.inputs: list[tuple[Task, Proposal | Ruling]] = []

    def recorder(self, w: World, name: str, rev: int, answers: dict[str, str], ask: Ask | None) -> Ask:
        assert ask is None
        recorded = super().recorder(w, name, rev, answers, None)

        def capture(t: Task) -> Proposal | Ruling:
            result = recorded(t)
            self.inputs.append((t, result))
            return result

        return capture


def review(root: Path) -> dict[str, object]:
    archive = Reader(root)
    runner = Repeat(root, LIMIT)
    reconcile(archive, runner)
    rev, live = archive.load(LINE)
    archive.inputs.clear()
    assert archive.replay(LINE) == rev
    events, choices = journal(archive, LINE, rev)
    assert len(archive.inputs) == len(choices)
    counter: Counter[str] = Counter()
    issues: list[tuple[str, int, str]] = []
    prior = opening()
    for t, c in archive.inputs:
        if not isinstance(c, Choice):
            continue
        packet = json.loads(t.view)
        counter["people_packets"] += 1
        counter["empty"] += int(not packet["evidence"])
        counter["receiving"] += int(bool(packet["incoming"]))
        for other, q in prior.people.items():
            if other != t.actor and q.private and q.private in t.view:
                counter["other_private_phrase"] += 1
        for i, minute, kind, source, description in packet["evidence"]:
            if kind == "observed":
                counter["site_observations"] += 1
                continue
            counter["indexed"] += 1
            if i in c.evidence:
                counter["cited"] += 1
                counter["cited_report"] += int(kind == "report")
            if not any(
                t.actor in e.audience
                and e.at // 60 == minute
                and (
                    e.text == description
                    or (kind == e.kind == "impression" and e.text.partition(" · ")[2] == description)
                )
                and e.actor == source
                for e in events
            ):
                issues.append((t.actor, minute, kind))
    control = Day(prior)
    until = Command(kind="advance", until=live.at)
    while prior.at < live.at:
        control.step(until)
    diff = {}
    for n, p in live.people.items():
        q = prior.people[n]
        keys = (
            "work",
            "days_worked",
            "place",
            "coins",
            "hunger",
            "food",
            "materials",
            "tools",
            "promises",
            "habits",
            "terms",
            "conditions",
            "debts",
            "employment",
        )
        changed = {k: [getattr(q, k), getattr(p, k)] for k in keys if getattr(q, k) != getattr(p, k)}
        if changed:
            diff[n] = changed
    pairs = Counter(
        " and ".join(sorted([e.actor, e.audience[0]])) for e in events if e.kind == "report"
    )
    return dict(
        revision=rev,
        seconds=live.at,
        packets=counter,
        unmatched=issues,
        spoken_or_written=pairs,
        control_then_live=diff,
        control_decisions=sum(e.kind == "choice" for e in control.events),
        direct_shipment_causes=sum(bool(e.causes) for e in events if e.kind == "shipment"),
        inventories_changed=[k for k, v in live.inventories.items() if prior.inventories[k] != v],
        agricultural_progress=[prior.harvest, live.harvest],
        facts_changed=prior.facts != live.facts,
        weather_matches=prior.weather == live.weather,
        people_with_no_call=sorted(live.people.keys() - {str(x["actor"]) for x in choices}),
    )


if __name__ == "__main__":
    print(json.dumps(review(HOME), indent=2, ensure_ascii=False))
