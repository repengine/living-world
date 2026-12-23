"""Paired private decisions with a fixed sampler seed across four presentations."""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from living_world.domain import content_digest
from living_world.societies.communities.decisions import Question, Receipt, usage
from living_world.societies.communities.state import opening
from living_world.societies.life.inference import Local

# For each objective the first state makes the first action correct.
CASES = [
    (
        "deadline",
        "The convoy will arrive on day {b}. Food runs out on day {x}.",
        "Choose the convoy only if it arrives strictly before supplies run out.",
        "seek a nearer carrier",
        "hire the convoy",
    ),
    (
        "payroll",
        "I have {x} coins. A lot costs {b}. The workers must receive 3 more coins today.",
        "Order the lot if I can pay both bills in full.",
        "protect wages and wait",
        "buy the lot and pay the workers",
    ),
    (
        "pending",
        "We need {b} sacks by tonight. The carrier has already delivered {x}.",
        "Buy more only if there is a deficit.",
        "buy the missing sacks",
        "accept delivery without another order",
    ),
    (
        "surplus",
        "I must reserve {b} grain. The granary holds {x}.",
        "Sell three measures if doing so preserves the reserve.",
        "decline the sale",
        "sell three",
    ),
    (
        "access",
        "The pass is closed until day {b}. We leave on day {x}.",
        "Travel through the pass if open on departure day.",
        "hire a boat",
        "cross the pass",
    ),
    (
        "priority",
        "{b} people need a drink. The spring holds {x} measures. The mill needs three measures.",
        "Keep everyone supplied with one drink today. Run the mill if possible.",
        "reserve the spring for residents",
        "allow milling",
    ),
    (
        "reliability",
        "A supplier has delivered {x} of the last 50 orders. The council requires at least {b} successful deliveries.",
        "Hire this supplier if the requirement is met.",
        "look for another supplier",
        "sign with this supplier",
    ),
    (
        "authority",
        "Our mandate for grain allows spending up to {b} coins. The carrier asks {x} coins.",
        "Approve a purchase only within the mandate.",
        "sign the invoice",
        "ask for a new mandate",
    ),
    (
        "quiet",
        "We can feed everyone through day {x}. The next guaranteed delivery is day {b}.",
        "Avoid a gap. Order emergency food only if our stores will run out before delivery.",
        "order emergency food",
        "keep the usual schedule",
    ),
    (
        "capacity",
        "The cart can carry {b} sacks. The family needs {x} delivered together today.",
        "Use this cart alone only if it carries the whole load.",
        "use the cart alone",
        "seek a larger cart",
    ),
]


def consequences(family: str, x: int, b: int) -> str:
    """State observable comparisons, leaving action selection to the person."""
    delta = abs(x - b)
    remaining = x - b
    return {
        "deadline": f"The convoy arrives {delta} days {'before' if b < x else 'after'} exhaustion.",
        "payroll": f"After purchase, {remaining} coins remain for three coins of wages.",
        "pending": f"Delivered stock is {delta} sacks {'above' if x > b else 'below'} demand.",
        "surplus": f"After selling three, {x - 3} remain, {abs(remaining - 3)} {'above' if remaining >= 3 else 'below'} reserve.",
        "access": f"Departure falls {delta} days {'after' if x > b else 'before'} the reopening.",
        "priority": f"Milling leaves {x - 3} drinks for {b} residents, a {'surplus' if remaining >= 3 else 'shortfall'} of {abs(remaining - 3)}.",
        "reliability": f"This record falls {delta} deliveries {'above' if x > b else 'below'} the requirement.",
        "authority": f"The invoice is {delta} coins {'above' if x > b else 'below'} the authorized spending limit.",
        "quiet": f"Delivery comes {delta} days {'after' if x < b else 'before'} the supplies run out.",
        "capacity": f"The family load is {delta} sacks {'heavier' if x > b else 'lighter'} than the cart's capacity.",
    }[family]


def questions(projected: bool = False) -> list[tuple[str, int, Question, int]]:
    names = opening().living()
    result = []
    for group, (family, description, goal, left, right) in enumerate(CASES):
        for i in range(20):
            pair = group * 20 + i
            actor = names[(pair * 7 + 19) % len(names)]
            b = 12 + i + (10 if projected else 0)
            for high in (False, True):
                x = b + (4 if high else -4)
                for reverse in (False, True):
                    flip = reverse ^ bool(i % 2)
                    labels = [right, left] if flip else [left, right]
                    q = Question(
                        role="judgment",
                        actor=actor,
                        goal=goal,
                        facts=[
                            description.format(x=x, b=b),
                            *([consequences(family, x, b)] if projected else []),
                        ],
                        options=labels,
                        seed=92001 + pair,
                    )
                    result.append((family, pair, q, 1 + int(high ^ flip)))
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--pilot", action="store_true")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--projected", action="store_true")
    args = parser.parse_args()
    folder: Path = args.out
    rows = questions(args.projected)
    assert len({q.key() for _, _, q, _ in rows}) == len(rows) == 800
    for i in range(0, 800, 4):
        group = rows[i : i + 4]
        assert len({r[2].seed for r in group}) == 1
        assert len({r[2].facts[0] for r in group}) == 2
        answers = [q.options[expected - 1] for _, _, q, expected in group]
        assert answers[0] == answers[1] != answers[2] == answers[3]
    print("Manifest", content_digest([[family, k, q.key(), v] for family, k, q, v in rows]), flush=True)
    if args.check:
        return
    folder.mkdir(parents=True, exist_ok=True)
    if args.pilot:
        rows = [r for r in rows if r[1] % 20 == 0]

    def trial(row: tuple[str, int, Question, int]) -> tuple[bool, bool, Receipt]:
        family, k, q, answer = row
        f = folder / (q.key() + ".json")
        if f.exists():
            receipt = Receipt.model_validate_json(f.read_bytes())
        else:
            sample = Local()(q.prompt(), q.grammar(), q.seed)
            receipt = Receipt(role=q.role, actor=q.actor, sample=sample)
            with f.open("x") as stream:
                stream.write(receipt.model_dump_json())
        try:
            return True, receipt.answer(q).choice == answer, receipt
        except ValueError:
            return False, False, receipt

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(trial, rows))
    for family in [case[0] for case in CASES] + ["all"]:
        subset = [value for row, value in zip(rows, results, strict=True) if family in {row[0], "all"}]
        fixed = sum(a[1] and c[1] for a, c in zip(subset[::4], subset[2::4], strict=True))
        stable = sum(
            a[0] and b[0] and a[1] == b[1] for a, b in zip(subset[::2], subset[1::2], strict=True)
        )
        all_four = sum(all(item[1] for item in subset[i : i + 4]) for i in range(0, len(subset), 4))
        print(
            json.dumps(
                dict(
                    group=family,
                    valid=sum(a[0] for a in subset),
                    correct=sum(a[1] for a in subset),
                    fixed=fixed,
                    stable=stable,
                    all_four=all_four,
                    usage=usage([r for _, _, r in subset]),
                )
            )
        )


if __name__ == "__main__":
    main()
