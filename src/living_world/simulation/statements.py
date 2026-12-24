"""Explicit speech acts. No listener or model supplies a player's intention."""

import re

from ..domain.claims import Assertion, Evidence
from ..domain.state import Invalid, Task, World
from . import testimony

_WORDS = re.compile(
    r"(assert|invent|dispute|withdraw|admit inventing|repeat|mail account of|mail withdrawal of|mail admission of inventing)"
    r" ([a-z]+(?: [a-z]+)*) by (.+?) to (.+)"
)


def parse(w: World, low: str, listener: str) -> Task | None:
    match = _WORDS.fullmatch(low)
    if not match:
        return None
    word, issue, person, addressee = match.groups()
    names = {k.casefold(): k for k in w.people}
    target = names.get(addressee)
    if len(issue) > 48 or person not in names or not target or listener and listener != target:
        raise Invalid("Give one short activity and name the subject and listener.")
    if word == "dispute":
        verb, assertion = "deny", Assertion(issue=issue)
    elif word in {"repeat", "mail account of"}:
        verb, assertion = "gossip", Assertion(issue=issue)
    elif word in {"withdraw", "mail withdrawal of"}:
        verb, assertion = "correct", Assertion(issue=issue, intent="withdraw")
    elif word in {"admit inventing", "mail admission of inventing"}:
        verb, assertion = "correct", Assertion(issue=issue, intent="admit")
    else:
        verb, assertion = (
            "accuse",
            Assertion(issue=issue, intent="invent" if word == "invent" else "state"),
        )
    t = Task(actor=w.player, verb=verb, item=names[person], target=target, assertion=assertion)
    if not word.startswith("mail "):
        return t
    return letter(w, t.actor, target, testimony.reference(w, t), terms=assertion)


def letter(
    w: World, n: str, k: str, e: Evidence, *, terms: Assertion | None = None, decision: int = 0
) -> Task:
    task = Task(
        actor=n, verb="write", target=k, citation=e.reference, assertion=terms, decision=decision
    )
    task.item = testimony.prepare(w, task, e).describe(n)
    return task
