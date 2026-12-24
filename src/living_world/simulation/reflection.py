"""Recall can lead to a decision without a player naming the person involved."""

from ..domain.deliberation import Alternative, remind
from ..domain.knowledge import Concern, recall, remember
from ..domain.presence import can_address, can_work
from ..domain.recollection import situation
from ..domain.state import Task, World
from . import attendance, timing
from .decisions import Ask, weigh
from .proposals import Submit


def reserve(w: World, n: str, other: str) -> int:
    c = w.people[n].concerns.get(other)
    if not c or c.settled:
        return 0
    return {"keep my distance": 30, "seek an explanation": 8, "wait and see": 4}.get(c.response, 0)


def avoiding(w: World, n: str, other: str) -> bool:
    c = w.people[n].concerns.get(other)
    return bool(c and not c.settled and c.response == "keep my distance")


def _free(w: World, n: str, k: str, verb: str) -> bool:
    end = w.at + timing.MINUTES[verb] * 60
    return can_address(w, n, k) and attendance.free_until(w, n, end) == end


def _eligible(w: World, n: str) -> bool:
    return n != w.player and n not in w.suspended and n not in w.journeys and can_work(w, n)


def review(w: World, ask: Ask, *, submit: Submit) -> None:
    """Time can prompt another look at the past. It supplies no evidence of amends."""
    for n in w.living():
        p = w.people[n]
        if not p.concerns or not _eligible(w, n):
            continue
        due = [(k, c) for k, c in p.concerns.items() if not c.settled and c.due <= w.day]
        if due:
            k, c = min(due, key=lambda x: (x[1].due, x[1].event))
            _review(w, n, k, c, ask, submit=submit)


def follow_up(w: World, n: str, ask: Ask, *, submit: Submit) -> None:
    """News or the return of a missed opportunity can matter before the next periodic review."""
    if not _eligible(w, n):
        return
    p = w.people[n]
    for k, c in p.concerns.items():
        if c.settled or not c.last_review:
            continue
        if c.reconsider or k in p.losses:
            _review(w, n, k, c, ask, submit=submit)
            return
        if c.awaiting and _free(w, n, k, c.awaiting):
            c.reconsider = w.emit(
                n,
                "opportunity",
                f"I can speak to {k} about what happened.",
                audience=[n],
                causes=[c.last_review],
            )
            _review(w, n, k, c, ask, submit=submit)
            return


def missed(w: World, t: Task, source: int) -> None:
    """A question no one heard cannot exhaust a chance to speak."""
    if t.verb not in {"forgive", "ask about harm"} or not t.decision:
        return
    c = w.people[t.actor].concerns.get(t.target)
    if c and not c.settled and c.last_review == t.decision and t.agreement == c.event:
        c.awaiting = t.verb
        if source:
            c.reconsider = source


def _responses(w: World, n: str, k: str, c: Concern) -> tuple[dict[str, Alternative], list[int]]:
    p = w.people[n]
    b = p.bonds[k]
    related = recall(p, w.at, person=k, limit=6, context=situation(w, n))
    help_received = [m for m in related if m.event > c.event and p.received_help(n, k, m.kind, m.event)]
    evidence = [m.event for m in help_received]
    reasons = {
        "wait and see": Alternative(
            reason=f"I remember this from day {c.day + 1}. {c.text}",
            basis=[c.event],
            score=20 + int(p.hunger > 0 or p.thirst > 0) * 30,
        ),
        "keep my distance": Alternative(
            reason=f"I feel resentment {b.resentment} and trust {b.trust}.",
            basis=[c.event],
            score=min(100, b.resentment + p.traits.get("pride", 50) // 3 + max(0, -b.trust) // 3),
        ),
    }
    if not c.alleged_harm:
        reasons["let it rest"] = Alternative(
            reason="I was disappointed. That doesn't mean they wronged me.",
            basis=sorted([c.event, *evidence]),
            score=p.traits.get("empathy", 50) // 2 + max(0, b.trust) // 4 + len(evidence) * 12,
        )
        return reasons, evidence
    possible: dict[str, tuple[str, int, str]] = {}
    if c.questions < 2:
        possible["seek an explanation"] = (
            "ask about harm",
            p.traits.get("sociability", 50) // 2
            + p.customs.get("fairness", 50) // 3
            + max(0, b.affection) // 3,
            "I can ask for an explanation. They decide whether to answer.",
        )
    if not b.resentment:
        reasons["let it rest"] = Alternative(
            reason="I am no longer angry about this.",
            basis=sorted([c.event, *evidence]),
            score=45 + max(0, b.trust) + len(evidence) * 10,
        )
    elif evidence or c.revisits and (b.gratitude > 0 or b.affection > 0):
        why = " ".join(f"Later I experienced {m.kind} from {k}." for m in help_received)
        possible["forgive"] = (
            "forgive",
            max(0, p.traits.get("empathy", 50) // 2 + len(evidence) * 12 + b.affection - b.resentment),
            why or "Our earlier good times still matter to me.",
        )

    c.awaiting = ""
    best = -1
    for label, (verb, value, why) in possible.items():
        free = _free(w, n, k, verb)
        reasons[label] = Alternative(
            reason=why,
            contact=k,
            action=verb if free else "",
            excluded="" if free else "I cannot reach them or spare the time now.",
            basis=sorted([c.event, *evidence]),
            score=value if free else None,
        )
        if not free and value > best:
            best = value
            c.awaiting = verb

    return reasons, evidence


def _review(w: World, n: str, k: str, c: Concern, ask: Ask, *, submit: Submit) -> None:
    p = w.people[n]
    if k in p.losses:
        c.reconsider = 0
        c.awaiting = ""
        c.settled = w.emit(
            n,
            "reconsidered loss",
            f"{n} remembers {k} after hearing of their death.",
            causes=[c.event, p.losses[k]],
            audience=[],
        )
        return

    reasons, evidence = _responses(w, n, k, c)
    options = {label: option.score for label, option in reasons.items() if option.score is not None}
    earlier = c.response
    c.response, c.last_review = weigh(
        w,
        n,
        f"I remember {c.kind} involving {k}.",
        options,
        ask,
        kind="recollection",
        causes=(c.event, c.last_review, c.reconsider, *evidence),
        reasons_for=reasons,
        routine="wait and see",
    )
    c.reconsider = 0
    if (
        c.response != earlier
        and (wish := p.development.aims.get("companionship"))
        and wish.subject == k
    ):
        remind(w, n, c.last_review, aims=True)
    c.revisits += 1
    c.due = w.day + min(180, 14 * 2 ** min(4, c.revisits))
    if c.response == "let it rest":
        c.awaiting = ""
        c.settled = c.last_review
        if not c.alleged_harm:
            # A private resolution changes my disposition. It earns no trust
            # and cannot rescind someone's refusal or reinstate a relationship.
            b = p.bonds[k]
            b.resentment = 0
            b.hostility_since = -1
    elif verb := reasons[c.response].action:
        c.awaiting = ""
        submit(
            w,
            Task(
                actor=n,
                verb=verb,
                target=k,
                cause=c.last_review,
                decision=c.last_review,
                agreement=c.event,
            ),
        )


def ask_about_harm(w: World, t: Task) -> None:
    p = w.people[t.actor]
    k = t.target
    c = p.concerns[k]
    c.questions += 1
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
        counterparty=k,
        urgent=k == w.player,
        causes=[c.event, c.last_review],
        changes={"hours": -1},
    )
    for name, other in ((t.actor, k), (k, t.actor)):
        remember(
            w,
            name,
            src,
            "request for explanation",
            statement,
            other,
            weight=4,
        )
    p.contacts[k] = w.people[k].contacts[t.actor] = w.day
