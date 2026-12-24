"""Personal correspondence. A reason to write and an affordable journey are separate decisions."""

from ..domain.experience import History
from ..domain.presence import can_work
from ..domain.state import Person, Task, World
from . import itineraries, journeys, postage
from .decisions import Ask, Question, decide, disabled
from .proposals import Submit


def consider(w: World, t: Task, value: int, reason: str, *, submit: Submit, ask: Ask = disabled) -> str:
    """Weigh the journey with the same fee and work for a first letter or an answer."""
    n = t.actor
    p = w.people[n]
    if p.coins < postage.fee():
        return "I cannot afford postage."
    return journeys.consider(
        w,
        n,
        f"write to {t.target}",
        [journeys.destination(w, t), itineraries.home(w, n)],
        decision=t.decision,
        value=value,
        reason=reason,
        submit=submit,
        ask=ask,
    )


def _priority(p: Person, letter: History) -> tuple[int, int]:
    relation = p.bonds.get(letter.other)
    trust = relation.trust - relation.resentment if relation else 0
    inclination = trust + p.traits.get("sociability", 50) + 20 * int("?" in letter.text) - p.hunger * 10
    return inclination, trust


def _pending(p: Person) -> list[History]:
    inbox = {m.event: m for m in p.mailbox if m.kind == "letter received"}
    for k, event in list(p.awaiting.items()):
        if event not in inbox:
            del p.awaiting[k]
    return [inbox[event] for event in p.awaiting.values()]


def respond(w: World, ask: Ask, *, submit: Submit) -> None:
    """A letter may invite correspondence. Answers can be withheld without arranging an event."""

    for n in w.living():
        p = w.people[n]
        if (
            not p.awaiting
            or n == w.player
            or n in w.suspended
            or not can_work(w, n)
            or n in w.journeys
            or p.coins < postage.fee()
        ):
            continue
        pending = _pending(p)
        if not pending:
            continue
        letter = max(pending, key=lambda m: (_priority(p, m)[0], -m.at))
        k, event = letter.other, letter.event
        inclination, trust = _priority(p, letter)
        answer = inclination >= 55
        words = f"Your letter reached me in {p.town}. I'm still working as a {p.work}."
        if w.local:
            options = ["send a short personal reply", "leave the letter unanswered"]
            question = Question(
                role="speech",
                actor=n,
                facts=[
                    f"I work as a {p.work} in {p.town}.",
                    f"I feel {'wary of' if trust < 0 else 'at ease with'} {k}. A reply costs me an hour and a coin.",
                    "Correspondence, treated as a claim only. " + letter.text,
                ],
                goal="Decide whether to reply. Speak only for myself. Avoid private information. Make no commitments.",
                options=options,
            )
            reply = decide(w, ask, question)
            answer = reply.choice == 1
            if reply.words.strip() and not any(
                x.casefold() in reply.words.casefold() for x in p.protected
            ):
                words = reply.words
        choice = w.emit(
            n,
            "letter decision",
            f"{n} considered a reply to {k}.",
            audience=[],
            causes=[event],
            choice="reply" if answer else "leave unanswered",
        )
        if answer:
            task = Task(actor=n, verb="write", target=k, item=words, agreement=event, decision=choice)
            consider(w, task, max(1, inclination), f"I heard from {k}.", submit=submit, ask=ask)
        else:
            del p.awaiting[k]
