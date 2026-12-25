"""Heard words, optional exchanges and revisions to one's own account."""

import re

from ..domain import Invalid
from ..domain.perception import Signal
from ..domain.presence import can_address, check_pair
from ..domain.recollection import Recollection, record_account
from ..domain.state import Task, World
from . import attendance, notices, self_report
from .decisions import Ask, reminisce, speech, weigh
from .proposals import Submit
from .relationships import react

MESSAGE = re.compile(r"tell ([^,]+),\s*(.+)", re.I | re.S)


def parse(w: World, text: str, listener: str) -> Task | None:
    match = MESSAGE.fullmatch(text.strip())
    if not match:
        return None
    name = match[1].strip().casefold()
    target = next((k for k in w.people if k.casefold() == name), "")
    if not target or listener and target != listener:
        raise Invalid("Name one person to address.")
    return Task(actor=w.player, verb="speak", target=target, words=match[2], address_only=True)


def duration(words: str) -> int:
    return 8 + len(words.split()) // 2


def check(w: World, t: Task) -> Recollection | None:
    check_pair(w, t.actor, t.target)
    if not t.words.strip():
        raise Invalid("Choose what to say.")
    if not t.address_only and t.target == w.player:
        raise Invalid("Only the listener can choose the player's reply.")
    if not t.citation:
        return None
    p = w.people[t.actor]
    account = p.recollections.get(t.target)
    if (
        not t.address_only
        or not account
        or account.checked != t.citation
        or account.reply != t.agreement
        or account.corrected
        or account.correction() != t.words
        or any(secret.casefold() in t.words.casefold() for secret in p.protected)
    ):
        raise Invalid("The correction must match the account I checked.")
    return account


def bind(w: World, t: Task) -> int:
    check(w, t)
    if not t.address_only:
        t.involve(t.target, working=False)
    return duration(t.words)


def speak(w: World, t: Task, ask: Ask) -> None:
    """Words belong to the speaker. A listener may decline. Attendance proves contact alone."""
    t.require_completion(w)
    n, k = t.actor, t.target
    correction = check(w, t)
    if t.participants != ([] if t.address_only else [k]):
        raise Invalid("Only an exchange can take the listener's time.")
    event = w.emit(
        n,
        "speech",
        f"{n} says to {k}, “{t.words}”",
        audience=[k, n],
        counterparty=k,
        urgent=t.address_only and k == w.player,
        signal=Signal(f"{n} spoke to {k}.", t.words, t.volume),
    )
    if t.address_only:
        if correction:
            correction.corrected = event
        return
    memory = reminisce(w, k, n, t.words)
    answer = speech(
        w, k, n, t.words, ask, observed=t.observed_reply, memory=memory.account() if memory else ""
    )
    account = self_report.work(w.people[k], n, w.at)
    if account.words == answer and account.basis:
        w.emit(
            k,
            "work recollection",
            f"I chose to tell {n} about my work.",
            audience=[],
            channel="inference",
            causes=[event, *account.basis],
        )
    reply = w.emit(
        k,
        "reply",
        f"{k} says, “{answer}”",
        audience=[k, n],
        causes=[event],
        counterparty=n,
        skill=account.claim(answer),
    )
    notices.heard(w, n, k, answer)
    if memory and answer == memory.account():
        record_account(w.people[k], n, memory, reply)
    react(w, k, n, "conversation", event)
    react(w, n, k, "conversation", reply)


def disclose(w: World, t: Task, ask: Ask, *, submit: Submit) -> None:
    """A private revision gives the writer a reason to speak, never a right to an answer."""
    n, k = t.actor, t.proof
    p = w.people[n]
    if n == w.player or n in w.journeys or n in w.suspended or not can_address(w, n, k):
        return
    account = p.recollections[k]
    words = account.correction()
    finish = w.at + duration(words)
    if (
        any(s.casefold() in words.casefold() for s in p.protected)
        or attendance.free_until(w, n, finish) < finish
    ):
        return
    b = p.bonds.get(k)
    choice, decision = weigh(
        w,
        n,
        f"I checked the date after speaking with {k}. {account.correction()} I can tell {k} now.",
        {
            "keep it private": p.traits.get("pride", 50) + (b.resentment if b else 0),
            "correct my account": p.traits.get("honesty", 50)
            + p.traits.get("empathy", 50) // 2
            + (b.trust if b else 0),
        },
        ask,
        kind="disclosure decision",
        causes=(account.reply, account.checked),
    )
    if choice == "correct my account":
        submit(
            w,
            Task(
                actor=n,
                verb="speak",
                words=words,
                target=k,
                address_only=True,
                citation=account.checked,
                agreement=account.reply,
                decision=decision,
            ),
        )
