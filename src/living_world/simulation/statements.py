"""Explicit speech acts. No listener or model supplies a player's intention."""

import re

from ..domain.claims import Assertion
from ..domain.state import Invalid, Task, World

_WORDS = re.compile(
    r"(assert|invent|dispute|withdraw|admit inventing|repeat) ([a-z]+(?: [a-z]+)*) by (.+?) to (.+)"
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
    verb = {
        "dispute": "deny",
        "withdraw": "correct",
        "admit inventing": "correct",
        "repeat": "gossip",
    }.get(word, "accuse")
    assertion = Assertion(
        issue=issue,
        intent="invent" if word == "invent" else "admit" if word == "admit inventing" else "state",
    )
    return Task(actor=w.player, verb=verb, item=names[person], target=target, assertion=assertion)
