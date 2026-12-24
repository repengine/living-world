"""Read only the chosen history. Follow decision edges before sampling for review."""

import argparse
import json
import zlib
from collections import Counter
from pathlib import Path

from living_world.application.journal import EVENTS, Ledger
from living_world.application.library import home as campaign_home
from living_world.domain.state import Event
from living_world.research.evidence import Trace, facts
from living_world.research.evidence import performance as performance


def panel(ledger: Ledger, line: str, count: int, mode: str = "all") -> list[dict[str, object]]:
    trace = Trace()
    ledger.replay(line)
    with ledger.connect() as db:
        for (raw,) in db.execute("SELECT events FROM frames WHERE line=? ORDER BY rev", (line,)):
            for e in EVENTS.validate_json(zlib.decompress(raw)):
                trace.record(e, mode)
    choices = trace.choices
    effects = trace.effects
    ids = list(choices)
    if count < 1:
        raise ValueError("Select a positive sample size")
    count = min(count, len(ids))
    rows: list[dict[str, object]] = []
    previous: dict[str, tuple[Event, str]] = {}
    selected = {ids[((2 * i + 1) * len(ids)) // (2 * count)] for i in range(count)}
    for key, choice in choices.items():
        option = choice.choice
        assert option in choice.changes and not choice.audience
        last = previous.get(choice.actor)
        previous[choice.actor] = (choice, option)
        if key not in selected:
            continue
        row = effects[key]
        rows.append(
            dict(
                id=key,
                year=1 + choice.at // (365 * 86400),
                actor=choice.actor,
                mode=choice.kind,
                same_choice=bool(last and last[1] == option),
                same_options=bool(last and last[0].changes.keys() == choice.changes.keys()),
                days_since_previous=(choice.at - last[0].at) // 86400 if last else None,
                direct_link=any(choice.number in e.causes and e.actor == choice.actor for e in row),
                **facts(choice, row),
                options=choice.changes,
                choice=option,
                goal=choice.text.split("Priority was ")[-1],
                outcome=[e.kind for e in row],
                result=[e.text for e in row],
                highest=None
                if set(choice.changes.values()) == {0, 1}
                else choice.changes[option] == max(choice.changes.values()),
            )
        )
    return rows


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--home", type=Path, default=campaign_home())
    p.add_argument("--line", default="e-generations")
    p.add_argument("--count", type=int, default=200)
    p.add_argument("--mode", choices=("decision", "deliberation", "all", "all-choices"), default="all")
    args = p.parse_args()
    a = Ledger(args.home)
    rows = panel(a, args.line, args.count, args.mode)
    print(
        json.dumps(
            dict(
                requested=args.count, available_sample=len(rows), actors=len({r["actor"] for r in rows})
            )
        )
    )
    for r in rows:
        print(json.dumps(r))
    print(
        json.dumps(
            {
                k: Counter(str(r[k]) for r in rows)
                for k in [
                    "mode",
                    "choice",
                    "outcome",
                    "highest",
                    "same_choice",
                    "same_options",
                    "direct_link",
                    "performance",
                ]
            }
        )
    )


if __name__ == "__main__":
    main()
