"""Predeclared actor pairs and two-exchange studies, all on a local verified server."""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from living_world.domain import content_digest
from living_world.providers import Unavailable
from living_world.societies.communities.decisions import (
    Question,
    Receipt,
    balance,
    comparison,
    personal,
    request,
    usage,
)
from living_world.societies.communities.state import founding

# Opposite evidence for the same two options. Each objective is intentionally testable.
CASES = [
    (
        "Reserve",
        "I have {x} meals. I must keep at least {b}.",
        "Give the largest listed gift that leaves my reserve.",
        "give {a} meals",
        "give {b} meals",
    ),
    (
        "Credit",
        "I owe {x} coins to the miller and {b} to the carrier.",
        "Clear the larger debt first.",
        "pay the carrier",
        "pay the miller",
    ),
    (
        "Journey",
        "The ferry leaves in {b} hours. The road takes {x} hours.",
        "Take the ferry only if I can arrive before it leaves.",
        "walk to the ferry",
        "stay here",
    ),
    (
        "Grain",
        "I have {x} sacks of grain. One oven batch needs {b}.",
        "Bake now if I have enough grain.",
        "go to the market for grain",
        "bake now",
    ),
    (
        "Tools",
        "The forge has {b} sound tools. The yard has {x}.",
        "Borrow from the better stocked workshop.",
        "borrow at the forge",
        "borrow at the yard",
    ),
    (
        "Care",
        "I have {x} free hours. My mother needs {b} hours of care today.",
        "Care for her myself if I have time.",
        "ask for help",
        "provide care myself",
    ),
    (
        "Terms",
        "I asked for at least {b} coins. The offer is {x}.",
        "Accept if it meets my asking price.",
        "decline",
        "accept",
    ),
    (
        "Evidence",
        "{first} heard about the theft. {last} saw it happen.",
        "Interview the eyewitness.",
        "speak to the carrier",
        "speak to the baker",
    ),
    (
        "Consent",
        "The owner {consent} to use of the handmill.",
        "Use the mill only with permission.",
        "leave the grain for later",
        "grind the grain",
    ),
    (
        "Medicine",
        "One bed is free. {last} needs immediate attention. {first} can wait.",
        "Give the bed to the urgent case.",
        "admit the carrier",
        "admit the baker",
    ),
]


def pairs(supported: bool = False, projected: bool = False) -> list[tuple[str, Question, int]]:
    w = founding()
    names = sorted(w.people)
    result = []
    cohort = 2 if projected else int(supported)
    for k, (label, statement, task, left, right) in enumerate(CASES):
        for i in range(20):
            n = names[(k * 17 + i * 7 + 2 * cohort) % 60]
            p = w.people[n]
            b = 4 + i + 3 * cohort
            a = b - 2
            for high in (False, True):
                args = dict(
                    a=a,
                    b=b,
                    x=(b * 2 if high else b + a) if not k else b + (2 if high else -1),
                    first="the carrier" if high else "the baker",
                    last="the baker" if high else "the carrier",
                    consent="has agreed" if high else "has not agreed",
                )
                extra = []
                if cohort and k < 7:
                    x = int(str(args["x"]))
                    labels = [
                        ("Meals held", "Meals needed for the larger gift and reserve"),
                        ("Debt to miller", "Debt to carrier"),
                        ("Road hours", "Hours until departure"),
                        ("Available grain", "Grain needed to bake"),
                        ("Tools at yard", "Tools at forge"),
                        ("Free time", "Time needed to care"),
                        ("Offer", "Minimum"),
                    ]
                    lhs, rhs = labels[k]
                    extra = [comparison(lhs, x, rhs, 2 * b if k == 0 else b)]
                    if projected and label == "Reserve":
                        extra = [balance(x, gift, b, "meals") for gift in (a, b)]
                    if projected and label == "Journey":
                        relation = "before" if x < b else "after"
                        extra = [
                            f"Walking now puts me at the landing {abs(x - b)} hour(s) {relation} departure."
                        ]
                choices = [left.format(**args), right.format(**args)]
                truth = 1 + int(high)
                if i % 2:
                    choices.reverse()
                    truth = 3 - truth
                q = Question(
                    role="judgment",
                    actor=n,
                    facts=[f"My work is {p.work} in {p.town}.", statement.format(**args), *extra],
                    options=choices,
                    goal=task,
                )
                result.append((label, q, truth))
    return result


def encounters(supported: bool = False) -> list[Question]:
    w = founding()
    return [
        Question(
            role="speech",
            legacy=not supported,
            actor=n,
            facts=personal(w, n),
            goal="A newcomer asks what you do for work.",
            options=["describe my trade", "ask a question", "remain guarded"],
        )
        for n in sorted(w.people)[:40]
    ]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--supported", action="store_true")
    mode.add_argument(
        "--projected", action="store_true", help="New pairs with physical consequences only"
    )
    opt = parser.parse_args()
    trials = pairs(opt.supported, opt.projected)
    protocol = content_digest(
        [[q.key(), expected] for _, q, expected in trials]
        + ([] if opt.projected else [q.key() for q in encounters(opt.supported)])
    )
    print(protocol, flush=True)
    if not opt.out:
        return
    folder: Path = opt.out
    folder.mkdir(exist_ok=True)

    def call(q: Question) -> Receipt:
        path = folder / (q.key() + ".json")
        if path.exists():
            return Receipt.model_validate_json(path.read_bytes())
        receipt = request(q)
        with path.open("x") as fh:
            fh.write(receipt.model_dump_json())
        return receipt

    def run(row: tuple[str, Question, int]) -> tuple[str, bool, bool, Receipt | None]:
        label, q, expected = row
        try:
            r = call(q)
        except Unavailable:
            print("incomplete", q.key(), flush=True)
            return label, False, False, None
        try:
            return label, True, r.answer(q).choice == expected, r
        except ValueError:
            return label, False, False, r

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(run, trials))
        print(
            "valid",
            sum(r[1] for r in results),
            "matched",
            sum(r[2] for r in results),
            "both",
            sum(a[2] and b[2] for a, b in zip(results[::2], results[1::2], strict=True)),
            {c[0]: sum(r[2] for r in results if r[0] == c[0]) for c in CASES},
            usage([r[3] for r in results if r[3]]),
            flush=True,
        )

        if opt.projected:
            return

        def dialogue(q: Question) -> tuple[Receipt, Receipt]:
            first = call(q)
            again = q.model_copy(
                update={
                    "facts": q.facts + ["I just said " + first.answer(q).words],
                    "goal": "The visitor asks for the name of the town and the weather now.",
                }
            )
            second = call(again)
            second.answer(again)
            return first, second

        replies = list(pool.map(dialogue, encounters(opt.supported)))
        print("encounters", len(replies), usage([r for pair in replies for r in pair]))
        for first, second in replies:
            print(
                first.actor,
                json.loads(first.sample.text)["words"],
                json.loads(second.sample.text)["words"],
            )


if __name__ == "__main__":
    main()
