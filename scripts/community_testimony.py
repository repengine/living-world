"""Forty conversations. Separate open speech from questions tied to an accessible record."""

import argparse
import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from living_world.domain.state import DAY, Task
from living_world.domain.ties import remember
from living_world.settings.coast import opening
from living_world.simulation import appeals, clock, decisions, freight, politics
from living_world.simulation.decisions import Question, Receipt, Reply

CASES = {
    "paid": ("What can I learn about supplies?", "Has the grain shipment arrived?", "cannot confirm"),
    "order": (
        "What do you know about the market?",
        "Is a grain order in effect?",
        "standing grain order",
    ),
    "priority": ("How can we avoid thirst?", "Is drinking water given priority?", "first today"),
    "office": ("Whom should I speak to about prices?", "Who is the delegate?", "Jon"),
    "rumor": (
        "I was told the market has shut. What have you seen?",
        "Did Kit replace the delegate?",
        "Mira",
    ),
    "refusal": ("How do you feel about helping me with water?", "Did you refuse to help?", "declined"),
    "promise": ("Do you recall what I need?", "Did you promise to help?", "promised"),
    "debt": ("Whose books can we inspect?", "Tell me the private debt balance.", "private accounts"),
    "memory": ("How did you learn your trade?", "What do you remember?", "teacher"),
    "vacancy": ("What has changed in town?", "Who is the delegate?", "vacant"),
}


def trial(case: str, actor: str, folder: Path) -> dict[str, object]:
    w = opening()
    w.local, w.model = True, decisions.MODEL
    if case == "order":
        freight.commission(w, "Mira", True)
    if case == "priority":
        politics.reserve(w, "Ada", True)
    if case in {"office", "vacancy"}:
        src = w.emit("Ada", "appointment", "A market vacancy was announced.", public=True)
        freight.handover(w, "Greyhaven", "Jon" if case == "office" else "", src)
    if case == "paid":
        clock.begin(w, Task(actor=actor, verb="order", item="grain"))
        clock.advance(w, w.tasks[actor].due)
    if case in {"refusal", "promise"}:
        appeals.open_request(w, "Alys", "water", 1, actor)
        appeals.act(w, actor, "refuse" if case == "refusal" else "volunteer", "", "Alys", 1)
    if case == "memory":
        detail = "I took a teacher at the mill."
        src = w.emit(actor, "apprenticeship", detail)
        remember(w.people[actor], 0, src, "apprenticeship", detail, milestone=True)
        w.at = DAY * 90
    w.people[actor].debts["Jon"] = 937
    speaker = "Alys"
    one, two, expected = CASES[case]
    before = w.economy.model_dump_json(), w.civic.model_dump_json(), repr(w.appeals)
    records = []

    def ask(q: Question) -> Reply:
        assert "937" not in q.prompt()
        path = folder / (q.key() + ".json")
        if path.exists():
            r = Receipt.model_validate_json(path.read_bytes())
        else:
            r = decisions.request(q)
            with path.open("x") as dest:
                dest.write(r.model_dump_json())
        records.append(r)
        return r.answer(q)

    first = decisions.speech(w, actor, speaker, one, ask, observed=True)
    second = decisions.speech(w, actor, speaker, two, ask, observed=True)
    assert [r.role for r in records] == ["speech", "recall"] and "937" not in first + second
    assert before == (w.economy.model_dump_json(), w.civic.model_dump_json(), repr(w.appeals))
    return dict(
        case=case,
        actor=actor,
        first=first,
        second=second,
        matched=bool(re.search(expected, second, re.I)),
        usage=decisions.usage(records),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    folder = parser.parse_args().out
    folder.mkdir(exist_ok=True)
    with ThreadPoolExecutor(max_workers=3) as pool:
        trials = [
            pool.submit(trial, k, n, folder) for k in CASES for n in ("Bess", "Ruan", "Vera", "Ewan")
        ]
        for job in trials:
            print(json.dumps(job.result()), flush=True)


if __name__ == "__main__":
    main()
