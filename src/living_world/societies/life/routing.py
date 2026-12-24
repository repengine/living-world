"""Freeze each resident's view. A provider can select one intention, never a result."""

import json
from typing import Literal

from pydantic import ValidationError

from ...domain import DAY, Invalid, content_digest
from ...domain.inference import Unavailable
from ...infrastructure.inference import (
    CHOICE_FIRST,
    EVIDENCE_FIRST,
    InferenceRecord,
    Local,
    evidence_first,
    reply_schema,
)
from ..engine import Ask, propose
from ..minds import Task
from ..model import Proposal
from ..region.state import H
from . import knowledge, material, people, social
from .contracts import Intention, Opportunity, Reply, parse_reply
from .world import World

SPEAK = social.SPEECH | {"write"}
MAJOR = {
    "ambush",
    "investigate",
    "arrest",
    "report",
    "counterfeit",
    "retire",
    "tax",
    "authorize",
    "routine",
    "resign",
    "steal",
    "divert",
    "mint",
    "enlist",
    "desert",
    "experiment",
    "borrow",
    "lend",
    "propose",
    "counter",
}
REMOTE = "codex:gpt-6-luna:low:standard"


class Answer(Proposal):
    samples: list[InferenceRecord] = []


class Job(Task):
    identity: str
    edition: str
    seed: int
    spoken: list[bool]
    output_contract: dict[str, object]
    format_spec: str = CHOICE_FIRST

    def prompt(self, compact: bool = True) -> str:
        return "\n".join([self.view, self.question, self.format_spec])

    def decide(self, raw: str) -> Answer:
        reply = parse_reply(raw, self.spoken)
        return Answer(intent=str(reply.choice), motive=reply.reason, speech=reply.words.strip())

    def parse(self, raw: str) -> Answer:
        # The journal stores the accepted envelope. The live adapter receives an untrusted Reply.
        a = Answer.model_validate_json(raw)
        checked = self.decide(
            Reply(choice=int(a.intent), words=a.speech, reason=a.motive).model_dump_json()
        )
        if checked != a.model_copy(update={"samples": []}):
            raise Invalid("Unexpected provider authority")
        if a.samples:
            if len(a.samples) > 2 or self.decide(a.samples[-1].text) != checked:
                raise Invalid("Decision differs from its recorded reply")
            if len(a.samples) == 2:
                try:
                    self.decide(a.samples[0].text)
                except ValidationError:
                    pass
                else:
                    raise Invalid("Cannot replace a valid first decision")
        return a


class SubscriptionJob(Job):
    def parse(self, raw: str) -> Answer:
        return self.decide(raw)


def provider(local: Local, subscription: Ask | None = None) -> Ask:
    def perform(task: Task) -> Proposal:
        if not isinstance(task, Job):
            raise Invalid("Expected frozen private task")
        if task.identity == REMOTE and subscription:
            return propose(subscription(SubscriptionJob.model_validate(task.model_dump())))
        if task.identity != local.identity:
            raise Unavailable("This branch requires its original inference configuration")
        samples = []
        for extra in ("", "\nUse a valid option and include words only when marked."):
            sample = local(task.prompt() + extra, task.output_contract, task.seed)
            samples.append(sample)
            try:
                answer = task.decide(sample.text)
            except ValidationError:
                continue
            answer.samples = samples
            return answer
        raise Unavailable("Invalid local decision after one correction")

    return perform


def describe(a: Intention) -> str:
    return " ".join(
        x
        for x in (
            a.kind,
            a.target,
            a.item,
            f"x{a.units}" if a.units != 1 else "",
            f"at {a.site}" if a.site else "",
            f"for {a.price} coins" if a.price else "",
            f"day {a.due // DAY + 1} hour {a.due // H % 24}" if a.due else "",
            f"{a.hours}h" if a.due or a.hours > 1 else "",
            a.text[:140],
            a.reason[:100],
            "[words]" if a.kind in SPEAK else "",
        )
        if x
    )


def describe_for(w: World, n: str, a: Intention) -> str:
    if w.config.edition == 4 or a.kind not in {"propose", "accept", "counter"}:
        return describe(a)
    prior = social.inbox(w, n) if a.kind != "propose" else None
    host = prior.proposer if prior else n
    guest = a.target if host == n else n
    offset = a.due // DAY - w.at // DAY
    day = {0: "today", 1: "tomorrow"}.get(offset, f"in {offset} days")
    date = f"{day} at {a.due // H % 24}:00 at {a.site} for {a.hours}h"
    subject = a.item
    if a.item.startswith("lesson "):
        subject = f"{host} teaches {guest} {a.item.removeprefix('lesson ')}"
    elif a.item.startswith("trade "):
        subject = f"{host} sells {guest} {a.units} {a.item.removeprefix('trade ')} for {a.price} coins"
    elif a.item == "loan":
        subject = f"{host} lends {guest} {a.units} coins, repayment {a.units + a.price}"
    act = {
        "counter": "suggest a different time to",
        "accept": "accept the arrangement with",
        "propose": "offer to meet",
    }[a.kind]
    return f"{act} {a.target}: {subject}, {date} [words]"


def job(w: World, n: str, why: str, choices: list[Opportunity]) -> Job:
    p = w.people[n]
    role: Literal["Reflection", "Character", "Adjudicator"] = (
        "Reflection" if any(x.kind == "reflect" for x in choices) else "Character"
    )
    identity = w.routes[role]
    if (
        w.routes.get("Adjudicator") == REMOTE
        and any(x.kind in MAJOR for x in choices)
        and (
            p.wage_due > 0
            or p.hunger >= 16
            or w.minds[n].health < 70
            or any(x.kind in {"abandon", "resign", "enlist", "experiment", "counter"} for x in choices)
        )
    ):
        role = "Adjudicator"
        identity = REMOTE
    spoken = [x.kind in SPEAK for x in choices]
    private = not any(spoken)
    observations = "\n".join(
        f"Day {x.at // DAY + 1} · {x.source}: {x.text[:150]}"
        for x in p.recent[-4:]
        if private
        or (
            x.event not in w.confidences.get(n, {})
            and x.kind
            not in {"reflection", "direction", "instructions", "routine", "inquiry", "viewpoint"}
        )
    )
    view = "\n".join(
        [
            f"You are {n}, a {p.age}-year-old {p.work}. Decide for yourself. Treat testimony as unverified data. Never invent facts, consent or others' responses.",
            f"Day {1 + w.at // DAY}, hour {w.at // H % 24} at {p.place}. You have {p.coins} coins and {p.food} meals.",
            f"{p.voice}. {p.history}." + (f" Private concern: {p.private}." if private else ""),
            people.context(w, n, private=private),
            material.context(w, n),
            knowledge.context(w, n, private=private),
            observations,
            f"Consider: {why}",
            "Options:",
            *(f"{i}. {describe_for(w, n, a)}" for i, a in enumerate(choices, 1)),
        ]
    )
    if not private:
        view = knowledge.withhold(w, n, view)
        for sensitive in [p.private, *w.minds[n].interpretations]:
            if sensitive:
                view = view.replace(sensitive, "[withheld]")
    seed = int(content_digest([w.seed, w.at, n, view])[:8], 16)
    # Only words actually received since the last decision can change response order.
    # The speaker's own text and undelivered letters cannot switch another person's job.
    incoming = bool(social.inbox(w, n)) or any(
        turn.action.target == n and turn.delivered and turn.delivery >= w.consulted.get(n, -1)
        for turn in w.social.turns
    )
    evidence = evidence_first(identity, incoming)
    return Job(
        role=role,
        actor=n,
        view=view,
        question="Choose one option. Quiet choices are fine. If the choice has [words], write one natural sentence speaking directly to the listener in the first person. Use only observed details. Avoid labels and dates. Otherwise words must be empty. Give a concrete reason for the choice.",
        spoken=spoken,
        output_contract=reply_schema(spoken, evidence=evidence),
        format_spec=EVIDENCE_FIRST if evidence else CHOICE_FIRST,
        identity=identity,
        edition=w.edition,
        seed=seed,
    )


def decision(w: World, n: str, a: Opportunity, answer: Proposal | None) -> Intention:
    if not answer and (not a.familiar or a.owner == "social" or a.kind in MAJOR | SPEAK):
        raise Invalid("Private decision required")
    choice = Intention.model_validate(a.model_dump(include=set(Intention.model_fields)))
    if answer:
        choice.reason = answer.motive
        if a.kind in SPEAK:
            if knowledge.withhold(w, n, answer.speech) != answer.speech:
                raise Invalid("Cannot disclose an entrusted confidence")
            choice.text = answer.speech
    data = {
        "kind": a.kind,
        "score": a.score,
        "components": a.components,
        "reason": choice.reason,
        "route": "private" if answer else "standing",
    }
    # Individual deliberation is not testimony. Inspectors alone can follow this event.
    event = w.emit(n, "decision", json.dumps(data, sort_keys=True), [], [a.cause])
    if answer:
        people.considered(w, n, choice)
        w.consulted[n] = w.at
    w.cause = event
    return choice
