"""Forty conversations. Separate open speech from questions tied to an accessible record."""

import argparse
import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from living_world.domain.state import DAY, Task, World
from living_world.domain.ties import remember
from living_world.research.interventions import establish
from living_world.settings.coast import opening
from living_world.simulation import decisions, freight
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


def fixture(case: str, actor: str) -> World:
    """Office, synthetic recollection and private debt are supplied premises, never performance."""
    w = opening()
    if case == "order":
        establish(w, Task(actor="Mira", verb="reserve", item="grain"))
    if case == "priority":
        establish(w, Task(actor="Ada", verb="reserve", item="water"))
    if case in {"office", "vacancy"}:
        src = w.emit("Ada", "appointment", "A market vacancy was announced.", public=True)
        freight.handover(w, "Greyhaven", "Jon" if case == "office" else "", src)
    if case == "paid":
        establish(w, Task(actor=actor, verb="order", item="grain"))
    if case in {"refusal", "promise"}:
        establish(w, Task(actor="Alys", verb="request", item="water"))
        establish(
            w, Task(actor=actor, verb="refuse" if case == "refusal" else "volunteer", target="Alys")
        )
    if case == "memory":
        detail = "I took a teacher at the mill."
        src = w.emit(actor, "apprenticeship", detail)
        remember(w.people[actor], 0, src, "apprenticeship", detail, milestone=True)
        w.at = DAY * 90
    w.people[actor].debts["Jon"] = 937
    return w


def trial(case: str, actor: str, folder: Path) -> dict[str, object]:
    w = fixture(case, actor)
    w.local, w.model = True, decisions.MODEL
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
        evidence="isolated reply to supplied circumstances",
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
