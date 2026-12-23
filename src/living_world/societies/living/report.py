"""Inspection is omniscient. The command to play only renders witnessed evidence."""

import json
from collections import Counter
from pathlib import Path

from fastapi import FastAPI

from ..model import Command
from ..region.report import inspector, report
from ..reports import journal
from .engine import Ledger
from .minds import Thought, view
from .trial import LINE, usage
from .world import World


def economy(w: World, n: str) -> dict[str, object]:
    person = w.lives[n]
    return dict(
        coins=w.people[n].coins,
        earned=person.earnings,
        spent=person.spending,
        board=person.contributions,
        pantry=w.people[n].food,
        accounts={k: g.funds for k, g in w.offices.items()},
        quotes=w.quotes,
        holdings={k: v.model_dump() for k, v in w.titles.items() if n in v.users},
        inventory={k: v for k, v in w.inventories.items() if v},
        in_transit=[x.model_dump() for x in w.freight],
        outside_cash=w.outside,
        contracts=[x.model_dump() for x in w.tenders],
    )


def social(w: World, n: str) -> dict[str, object]:
    life = w.lives[n]
    return dict(
        household=life.household,
        partner=w.partners.get(n),
        promises=w.people[n].promises,
        relationships={k: v.model_dump() for k, v in life.ties.items()},
        correspondence=[x.model_dump() for x in w.letters if n in (x.sender, x.recipient)],
    )


def browser(a: Ledger, root: Path) -> FastAPI:
    return inspector(
        a,
        live_line=LINE,
        usage=lambda: usage(root),
        tab_data={
            "Viewpoint": lambda w, n: json.loads(view(w, n)),
            "Life": lambda w, n: w.lives[n].model_dump(),
            "Economy": economy,
            "Relationships": social,
        },
    )


def summary(a: Ledger, line: str, rev: int | None = None) -> dict[str, object]:
    rev, w = a.load(line, rev)
    result = report(a, line, rev)
    events, _ = journal(a, line, rev)
    choices = [e for e in events if e.kind == "choice"]
    result.update(
        policy=w.policy,
        people_choosing=len({e.actor for e in choices}),
        acts=Counter(json.loads(e.text).get("act", "continue") for e in choices),
        speakers=Counter(e.actor for e in events if e.kind == "sent"),
        private_impressions=sum(
            bool(x.preference) for life in w.lives.values() for x in life.ties.values()
        ),
        plans=Counter(x.stage for life in w.lives.values() for x in life.plans),
        goods=w.quantities(),
        freight=len(w.freight),
        misses={n: p.missed for n, p in w.lives.items() if p.missed},
        decisions_by_person=Counter(e.actor for e in choices),
    )
    return result


def play(text: str) -> Command:
    if text.startswith("say to "):
        name, _, speech = text[7:].partition(":")
        return Command(kind="say", target=name.strip(), text=speech.strip())
    if text.startswith("go to "):
        act = Thought(act="travel", travel=text[6:].strip(), intent=text)
    elif text in ("eat", "pause", "cancel", "resume", "authorize", "withdraw"):
        return Command(kind="action", text=text)
    elif text in ("rest", "work", "repair", "return"):
        act = Thought.model_validate({"act": text, "intent": text})
    else:
        act = Thought(act="physical", intent=text)
    return Command(kind="action", text=act.model_dump_json(exclude_defaults=True))


def scene(a: Ledger, line: str, before: int) -> dict[str, object]:
    rev, w = a.load(line)
    n = w.player
    p = w.people[n]
    events, _ = journal(a, line, rev)
    relevant = [
        e
        for e in events
        if e.number > before and n in e.audience and e.kind not in {"wake", "choice", "intent"}
    ]
    nearby = json.loads(view(w, n))["present"]
    return dict(
        time=w.at,
        prose=f"You are at {p.place}. "
        + (
            "With you here are " + ", ".join(k for k in nearby if k != n) + "."
            if len(nearby) > 1
            else "You are alone."
        )
        + " "
        + " ".join(
            f"{e.actor} says “{e.text}”" if e.kind == "report" else f"{e.kind} · {e.text}."
            for e in relevant
        ),
        mechanics=[e.check.summary() for e in relevant if e.check],
    )
