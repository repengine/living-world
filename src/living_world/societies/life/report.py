"""Evidence for individual lives and differences between matched histories."""

import re
from collections import Counter, defaultdict
from statistics import median

from ...domain import DAY, Invalid, digest
from ..model import Event
from ..reports import journal
from . import social
from .inference import InferenceRecord
from .journal import Ledger
from .world import World


def repetition(utterances: list[tuple[str, str]]) -> dict[str, float | int]:
    """Repeated content from the same speaker in the same day, ignoring punctuation."""
    prior: dict[str, list[set[str]]] = defaultdict(list)
    repeated = 0
    for person, words in utterances:
        tokens = set(re.findall(r"[\w']+", words.lower()))
        if tokens and any(len(tokens & other) / len(tokens | other) >= 0.6 for other in prior[person]):
            repeated += 1
        prior[person].append(tokens)
    return {
        "utterances": len(utterances),
        "repeated": repeated,
        "fraction": repeated / max(1, len(utterances)),
    }


def usage(rows: list[dict[str, object]]) -> dict[str, object]:
    samples = [
        InferenceRecord.model_validate(x)
        for r in rows
        if isinstance(r.get("samples"), list)
        for x in list_data(r["samples"])
    ]
    durations = sorted(x.seconds for x in samples)
    return dict(
        decisions=len(rows),
        attempts=len(samples),
        models=Counter(x.model for x in samples),
        roles=Counter(str(r["role"]) for r in rows),
        by_person=Counter(str(r["actor"]) for r in rows),
        input_tokens=sum(x.input_tokens for x in samples),
        output_tokens=sum(x.output_tokens for x in samples),
        cached_tokens=sum(x.cached_tokens for x in samples),
        service_seconds=round(sum(durations), 3),
        median=median(durations) if durations else 0,
        p95=durations[int(0.95 * len(durations))] if durations else 0,
        subscription_decisions=sum(r["role"] == "Adjudicator" for r in rows),
    )


def list_data(x: object) -> list[object]:
    if isinstance(x, list):
        return x
    raise Invalid("Missing sample list")


def summary(w: World, events: list[Event]) -> dict[str, object]:
    w.check()
    if len(events) != w.serial or any(
        e.number != i
        or e.at > w.at
        or any(c <= 0 or c >= i for c in e.causes)
        or not set(e.audience) <= w.people.keys()
        for i, e in enumerate(events, 1)
    ):
        raise Invalid("Broken event trace")
    speech = [e for e in events if e.kind in social.SPEECH]
    return dict(
        seed=w.seed,
        hash=digest(w),
        seconds=w.at,
        population=len(w.people),
        alive=sum(p.alive for p in w.people.values()),
        stocks=w.stock,
        cash=w.cash(),
        food=w.food(),
        issued=w.material.issued,
        arrears=sum(p.wage_due for p in w.people.values()),
        weather=w.weather,
        events=Counter(e.kind for e in events),
        speakers=len({e.actor for e in speech}),
        repetition=repetition(
            [
                (f"{e.actor}/{e.at // DAY}", e.text.partition(": ")[2].partition(" · ")[0])
                for e in speech
            ]
        ),
        activity={n: a.action.kind for n, a in w.activities.items()},
        evidence=sum(len(x) for x in w.beliefs.values()),
        relations=sum(len(b) for b in w.social.bonds.values()),
    )


def report(a: Ledger, line: str, revision: int | None = None) -> dict[str, object]:
    rev, w = a.load(line, revision)
    events, answers = journal(a, line, rev)
    return dict(
        line=line,
        revision=rev,
        mode="engine" if not w.routes else "hybrid" if "Adjudicator" in w.routes else "local",
        usage=usage(answers),
        branch_usage=usage([row for row in answers if row["line"] == line]),
        **summary(w, events),
    )


def compare(a: Ledger, left: str, right: str) -> dict[str, object]:
    _, x = a.load(left)
    _, y = a.load(right)
    if x.at != y.at or x.people.keys() != y.people.keys() or x.edition != y.edition:
        raise Invalid("Match the population, rules and elapsed time first")
    differences = {}
    for n, p in sorted(x.people.items()):
        q = y.people[n]
        differences[n] = dict(
            coins=q.coins - p.coins,
            meals=q.food - p.food,
            health=y.minds[n].health - x.minds[n].health,
            changed_location=q.place != p.place,
            changed_goals=x.lives[n].plans != y.lives[n].plans,
            changed_relationships=x.social.bonds.get(n) != y.social.bonds.get(n),
            changed_skill=x.material.skills[n] != y.material.skills[n],
        )
    return dict(control=report(a, left), comparison=report(a, right), differences=differences)
