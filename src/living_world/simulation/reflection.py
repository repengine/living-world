"""Recall can lead to a decision without a player naming the person involved."""

from ..domain import Invalid
from ..domain.knowledge import recall, remember
from ..domain.presence import together
from ..domain.state import Task, World
from . import production
from .decisions import Ask, Question, decide
from .proposals import Submit


def reserve(w: World, n: str, other: str) -> int:
    c = w.people[n].concerns.get(other)
    if not c or c.settled:
        return 0
    return {"keep my distance": 30, "seek an explanation": 8, "wait and see": 4}.get(c.response, 0)


def review(w: World, ask: Ask, *, submit: Submit) -> None:

    for n in w.living():
        p = w.people[n]
        if n == w.player or not p.concerns or n in w.suspended or not production.can_work(w, n):
            continue
        pending = [(c.due, k, c) for k, c in p.concerns.items() if not c.settled and c.due <= w.day]
        if not pending:
            continue
        _, k, c = min(pending, key=lambda x: (x[0], x[2].event))
        b = p.bonds[k]
        related = recall(p, w.at, person=k, limit=6)
        if k in p.losses:
            c.settled = w.emit(
                n,
                "reconsidered loss",
                f"{n} remembers {k} after hearing of their death.",
                causes=[c.event, p.losses[k]],
                audience=[],
            )
            continue
        reconciliations = [
            m
            for m in related
            if m.event > c.event and m.kind in {"repayment", "care", "kept", "aid", "apology"}
        ]
        prior = c.last_review
        options = {
            "wait and see": 20 + int(p.hunger > 0 or p.thirst > 0) * 30,
            "keep my distance": min(
                100, b.resentment + p.traits.get("pride", 50) // 3 + max(0, -b.trust) // 3
            ),
        }
        if together(w, n, k) and k not in w.civic.imprisoned and c.revisits < 2:
            options["seek an explanation"] = (
                p.traits.get("sociability", 50) // 2
                + p.customs.get("fairness", 50) // 3
                + max(0, b.affection) // 3
            )
        if not b.resentment:
            options["let it rest"] = 45 + max(0, b.trust) + len(reconciliations) * 10
        elif reconciliations and together(w, n, k) and k not in w.civic.imprisoned:
            options["forgive"] = max(
                0,
                p.traits.get("empathy", 50) // 2
                + len(reconciliations) * 12
                + b.affection
                - b.resentment,
            )
        ranked = sorted(options, key=lambda x: -options[x])
        choice = ranked[0]
        if w.local:
            q = Question(
                role="judgment",
                actor=n,
                facts=[
                    f"I remember this from day {c.day + 1}. {c.text}",
                    *(f"Later I experienced {m.kind} from {k}." for m in reconciliations),
                    f"I feel resentment {b.resentment} and trust {b.trust}. I have {p.labor} hours left.",
                    "I can ask for an explanation but cannot decide the answer.",
                ],
                goal=f"Decide what to do about my earlier experience with {k}.",
                options=ranked,
            )
            choice = ranked[decide(w, ask, q).choice - 1]
        c.revisits += 1
        c.due = w.day + min(180, 14 * 2 ** min(4, c.revisits))
        c.response = choice
        c.last_review = w.emit(
            n,
            "recollection",
            f"{n} remembered {c.kind} by {k} and chose to {choice}.",
            causes=[c.event, prior, *[m.event for m in reconciliations]],
            audience=[],
            choice=choice,
            changes=options,
        )
        if choice == "seek an explanation":
            submit(
                w,
                Task(actor=n, verb="ask about harm", target=k, cause=c.last_review, agreement=c.event),
            )
        elif choice == "let it rest":
            c.settled = c.last_review
        elif choice == "forgive":
            submit(w, Task(actor=n, verb="forgive", target=k, cause=c.last_review, agreement=c.event))


def ask_about_harm(w: World, t: Task) -> None:
    p = w.people[t.actor]
    k = t.target
    c = p.concerns.get(k)
    if (
        not c
        or c.settled
        or c.event != t.agreement
        or not together(w, t.actor, k)
        or k in w.civic.imprisoned
        or not production.can_work(w, t.actor)
    ):
        raise Invalid("The conversation could not take place.")
    p.labor -= 1
    topic = {
        "betrayal": "the promise you broke",
        "lie": "the claim you withdrew",
        "theft": "what you took",
        "harm": "the harm you caused",
    }.get(c.kind, "what happened")
    statement = f"{t.actor} asks {k}, “Can we talk about {topic} on day {c.day + 1}?”"
    src = w.emit(
        t.actor,
        "request for explanation",
        statement,
        audience=[k, t.actor],
        urgent=k == w.player,
        causes=[c.event, c.last_review],
        changes={"hours": -1},
    )
    for name, other in ((t.actor, k), (k, t.actor)):
        remember(
            w.people[name],
            w.at,
            src,
            "request for explanation",
            statement,
            other,
            weight=4,
            shared=True,
        )
    p.contacts[k] = w.people[k].contacts[t.actor] = w.day
