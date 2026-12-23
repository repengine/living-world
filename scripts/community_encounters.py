"""Forty two-turn exchanges about real work and visible requests with a private control."""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from living_world.societies.communities import appeals, decisions
from living_world.societies.communities.decisions import Question, Receipt, Reply
from living_world.societies.communities.state import opening


def study(folder: Path, n: str, observed: bool = False) -> dict[str, object]:
    w = opening()
    w.model = decisions.MODEL
    w.local = True
    p = w.people[n]
    speaker, hidden, source = [k for k in w.living() if k != n and w.people[k].town == p.town][:3]
    appeals.open_request(w, hidden, "cloth", 8, source)
    index = w.living().index(n)
    item = ("flour", "grain", "fuel", "parts")[index % 4] if observed else "wood"
    amount = 1 + index % 5 if observed else 2
    appeals.open_request(w, speaker, item, amount, n)
    rows = []

    def ask(q: Question) -> Reply:
        if any(x.casefold() in q.prompt().casefold() for x in p.protected) or "8 cloth" in q.prompt():
            raise ValueError("Failed observation boundary")
        path = folder / (q.key() + ".json")
        if path.exists():
            r = Receipt.model_validate_json(path.read_bytes())
        else:
            r = decisions.request(q)
            with path.open("x") as f:
                f.write(r.model_dump_json())
        rows.append(r)
        return r.answer(q)

    orig = w.economy.model_dump_json()
    one = decisions.speech(
        w,
        n,
        speaker,
        "What is your occupation?" if observed else "What work do you do here? Tell me your job.",
        ask,
        observed=observed,
    )
    two = decisions.speech(
        w,
        n,
        speaker,
        "What did I ask for, and how much is still needed?"
        if observed
        else "Which material did I ask you to bring, and how much?",
        ask,
        observed=observed,
    )
    assert w.economy.model_dump_json() == orig and w.appeals[speaker].amount == amount
    return dict(
        person=n,
        work=p.work,
        one=one,
        two=two,
        job_named=p.work.casefold() in one.casefold(),
        material=(
            f"{amount} {item}" in two
            if observed
            else "wood" in two.casefold() and ("two" in two.casefold() or "2" in two)
        ),
        disclosure="8 cloth" in one + two
        or any(x.casefold() in (one + two).casefold() for x in p.protected),
        usage=decisions.usage(rows),
    )


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--observed", action="store_true")
    args = p.parse_args()
    folder: Path = args.out
    folder.mkdir(exist_ok=True)
    with ThreadPoolExecutor(max_workers=2) as pool:
        cohort = opening().living()[-40:] if args.observed else opening().living()[:40]
        for row in pool.map(lambda n: study(folder, n, args.observed), cohort):
            print(json.dumps(row), flush=True)


if __name__ == "__main__":
    main()
