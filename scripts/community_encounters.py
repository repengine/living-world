"""Forty two-turn exchanges about real work and visible requests with a private control."""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from living_world.domain.state import Task
from living_world.research.interventions import establish
from living_world.settings.coast import opening
from living_world.simulation import decisions
from living_world.simulation.decisions import Question, Receipt, Reply


def study(folder: Path, n: str, observed: bool = False) -> dict[str, object]:
    w = opening()
    w.model = decisions.MODEL
    p = w.people[n]
    speaker, hidden, source = [k for k in w.living() if k != n and w.people[k].town == p.town][:3]
    establish(w, Task(actor=hidden, verb="request", item="cloth", units=8, target=source))
    index = w.living().index(n)
    item = ("flour", "grain", "fuel", "parts")[index % 4] if observed else "wood"
    amount = 1 + index % 5 if observed else 2
    establish(w, Task(actor=speaker, verb="request", item=item, units=amount, target=n))
    w.local = True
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
        evidence="isolated reply to scripted request",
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
