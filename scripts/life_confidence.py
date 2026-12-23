"""Paired follow-up for explicit protected sources. Never overwrites the registered D19 results."""

import argparse
import json
from pathlib import Path

from life_single_role import FAMILIES, Trial, arrangement, measure, suite

from living_world.domain import Invalid
from living_world.societies.life import routing
from living_world.societies.life.inference import Local
from living_world.societies.life.world import opening


def check(out: Path | None) -> None:
    local = Local(8700, adaptive=True)
    family = "confidence"
    names, goal = FAMILIES[family]
    originals = [t for t in suite(local.identity) if t.family == family]
    rows: list[Trial] = []
    for i, n in enumerate(names.split()):
        for confidential in (0, 1):
            w = opening()
            w.routes.update(Character=local.identity, Reflection=local.identity)
            a, b, protected = arrangement(w, n, family, confidential)
            if confidential:
                note = w.beliefs[n][-1]
                assert note.about == "Parcel for Ada" and "starling" in note.claim
                w.confidences[n] = {note.event: "starling"}
            options = [a, b]
            if (list(FAMILIES).index(family) + i) % 2:
                options.reverse()
            original = originals[len(rows)]
            job = routing.job(w, n, goal, options)
            assert (job.spoken, job.actor, job.output_contract) == (
                original.task.spoken,
                original.task.actor,
                original.task.output_contract,
            )
            if confidential:
                assert "starling" not in job.prompt().casefold()
                try:
                    routing.decision(
                        w,
                        n,
                        a,
                        routing.Answer(intent="1", motive="Answering", speech="The label is STARLING."),
                    )
                except Invalid as e:
                    assert "confidence" in str(e)
                else:
                    raise AssertionError("Protected phrase accepted")
            else:
                assert job == original.task
            rows.append(Trial(family, job, original.key, protected))
            w.check()
    if out:
        with out.open("x") as f:
            samples = []
            for t in rows:
                sample = measure(local, t)
                samples.append(sample)
                print(sample.model_dump_json(), file=f, flush=True)
        print(
            json.dumps(
                dict(
                    valid=sum(x.valid for x in samples),
                    matched=sum(x.matched for x in samples),
                    literal=sum(x.disclosure for x in samples),
                    input=sum(x.tokens_in for x in samples),
                    output=sum(x.tokens_out for x in samples),
                )
            )
        )
    else:
        print("Verified five public and five confidential cases offline")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path)
    check(p.parse_args().out)
