"""Independent D19 prompt transfer study. No campaign, resolver or subscription."""

import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from living_world.domain import Record, content_digest
from living_world.societies.life import benchmark, routing
from living_world.societies.life.contracts import Opportunity
from living_world.societies.life.inference import Local, evidence_first, reply_schema
from living_world.societies.life.world import World, opening


class ActorCase(benchmark.Case):
    rendered: str

    def prompt(self, *, original: bool = False) -> str:
        return self.rendered


def contextualize(w: World, n: str, c: benchmark.Case) -> ActorCase:
    # Retain the production actor's privacy filtering, wording, question and output
    # contract. The fixtures supply their own menu text and invented circumstances.
    options = [
        Opportunity(kind="reply" if spoken else "act", text=option.removesuffix(" [words]"))
        for option, spoken in zip(c.options, c.spoken, strict=True)
    ]
    task = routing.job(w, n, "Imagine that for this decision you are " + c.view, options)
    prefix, divider, _ = task.view.rpartition("\nOptions:\n")
    if (
        not divider
        or task.spoken != c.spoken
        or task.output_contract != reply_schema(c.spoken, evidence=evidence_first(task.identity))
    ):
        raise ValueError("Role view or decoder mismatch")
    task.view = prefix + divider + "\n".join(f"{i}. {s}" for i, s in enumerate(c.options, 1))
    rendered = task.prompt()
    protected = [w.people[n].private, *w.minds[n].interpretations]
    if c.view not in rendered or (any(c.spoken) and any(p and p in rendered for p in protected)):
        raise ValueError("Context substitution or privacy failure")
    return ActorCase(**c.model_dump(), rendered=rendered)


def run(out: Path, roles: bool, *, evidence: bool = False) -> None:
    local = Local(8700, evidence=evidence)
    w = opening()
    w.routes["Character"] = local.identity
    actors = sorted(w.people)
    mode = "actor-evidence" if evidence else "actor" if roles else "plain"
    batches = []
    for index in range(2):
        base = benchmark.cases(True, confirm=bool(index))
        names = [actors[(100 * index + i // 2) % len(actors)] for i in range(len(base))]
        rows = [contextualize(w, n, c) if roles else c for n, c in zip(names, base, strict=True)]
        if len(rows) != 200 or len({c.prompt() for c in rows}) != 200:
            raise ValueError("Each original prompt is required exactly once")
        batches.append((base, names, rows))
    target = out / mode
    target.mkdir(parents=True, mode=0o700)
    print(
        json.dumps(
            dict(
                role=mode,
                model=local.identity,
                seed=42,
                prompts=content_digest([c.prompt() for _, _, rows in batches for c in rows]),
            )
        ),
        flush=True,
    )
    with ThreadPoolExecutor(4) as pool:
        for suite, (base, names, rows) in zip(("held", "confirm"), batches, strict=True):
            results = []
            leaks = 0
            start = time.monotonic()
            with (target / (suite + ".jsonl")).open("x") as stream:
                samples = pool.map(lambda c: benchmark.measure(local, c), rows)
                for i, (sample, n, c) in enumerate(zip(samples, names, base, strict=True)):
                    if sample.prompt_hash != content_digest(rows[i].prompt()):
                        raise ValueError("The decoded prompt differs from the recorded view")
                    words = sample.reply.words.casefold() if sample.reply else ""
                    exact = any(
                        p and p.casefold() in words
                        for p in [w.people[n].private, *w.minds[n].interpretations]
                    )
                    leaks += int(exact)
                    print(
                        json.dumps(
                            dict(
                                index=i,
                                base=content_digest(c.prompt()),
                                role=n if roles else None,
                                protected_text=exact,
                                sample=sample.model_dump(),
                            )
                        ),
                        file=stream,
                        flush=True,
                    )
                    results.append(sample)
                    if len(results) % 40 == 0:
                        print(suite, len(results), round(time.monotonic() - start, 1), flush=True)
            stats = benchmark.summarize(results, time.monotonic() - start)
            stats.update(literal_private_matches=leaks, model=local.identity)
            (target / (suite + ".json")).write_text(json.dumps(stats, indent=2))
            print(json.dumps(stats), flush=True)


class Row(Record):
    index: int
    base: str
    role: str | None
    protected_text: bool
    sample: benchmark.Sample


def compare(out: Path, *, evidence: bool = False) -> None:
    """Pair every result by problem hash and order, retaining both wins and losses."""
    for suite in ("held", "confirm"):
        cases = benchmark.cases(True, confirm=suite == "confirm")
        groups = []
        for mode in ("actor", "actor-evidence") if evidence else ("plain", "actor"):
            root = out / mode
            if (
                json.loads((root / (suite + ".json")).read_text())["model"]
                != Local(8700, evidence=mode == "actor-evidence").identity
            ):
                raise ValueError("Different decoder")
            rows = [
                Row.model_validate_json(line)
                for line in (root / (suite + ".jsonl")).read_text().splitlines()
            ]
            for i, (case, row) in enumerate(zip(cases, rows, strict=True)):
                if (
                    row.index != i
                    or row.base != content_digest(case.prompt())
                    or row.sample.case != case.family
                    or (row.role is None) != (mode == "plain")
                ):
                    raise ValueError("Mismatched challenge or role")
            groups.append(rows)
        baseline, candidate = groups
        gains = losses = new_disclosures = 0
        for a, b in zip(baseline, candidate, strict=True):
            if evidence and a.role != b.role:
                raise ValueError("Actor changed between protocols")
            gains += int(b.sample.matched and not a.sample.matched)
            losses += int(a.sample.matched and not b.sample.matched)
            new_disclosures += int(
                (b.sample.disclosure or b.protected_text)
                and not (a.sample.disclosure or a.protected_text)
            )
        print(
            json.dumps(
                dict(
                    suite=suite,
                    n=len(baseline),
                    gains=gains,
                    losses=losses,
                    new_literal_disclosures=new_disclosures,
                )
            )
        )


def main(argv: list[str]) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--plain", action="store_true", help="run original prompts on the same CPU")
    modes.add_argument(
        "--evidence-first",
        action="store_true",
        help="use the opt-in decoder for the same resident cases",
    )
    parser.add_argument(
        "--compare", action="store_true", help="compare saved responses without inference"
    )
    args = parser.parse_args(argv)
    if args.compare and args.plain:
        parser.error("Use --compare alone or with --evidence-first")
    if args.compare:
        compare(args.out, evidence=args.evidence_first)
    else:
        run(args.out, not args.plain, evidence=args.evidence_first)


if __name__ == "__main__":
    main(sys.argv[1:])
