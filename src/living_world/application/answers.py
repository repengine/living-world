"""Bind a private decision to the pinned local service and validate its reply offline."""

import json

from ..domain import Record
from ..domain.inference import MODEL, STANDARD, Unavailable, contract
from ..infrastructure.inference import InferenceRecord, Local
from ..simulation.decisions import Question, Reply


class Receipt(Record):
    role: str
    actor: str
    sample: InferenceRecord

    def answer(self, q: Question) -> Reply:
        reply = Reply.model_validate_json(self.sample.text)
        if (
            self.actor != q.actor
            or self.role != q.role
            or self.sample.model != STANDARD
            or not 1 <= reply.choice <= len(q.options)
            or (q.role == "speech" or q.role == "interpret" and reply.choice == 2)
            != bool(reply.words.strip())
            or len(reply.words) > 160
            and q.role == "interpret"
        ):
            raise ValueError("Invalid personal decision")
        return reply


def request(q: Question, *, seed: int | None = None) -> Receipt:
    provider = Local()
    if contract(provider.identity) != MODEL:
        raise Unavailable("Local model contract changed")
    draw = int(q.key()[:7], 16) if seed is None else seed
    sample = provider(q.prompt(), q.grammar(), draw)
    return Receipt(role=q.role, actor=q.actor, sample=sample)


def usage(records: list[Receipt]) -> dict[str, int]:
    return dict(
        calls=len(records),
        input_tokens=sum(r.sample.input_tokens for r in records),
        output_tokens=sum(r.sample.output_tokens for r in records),
        milliseconds=round(1000 * sum(r.sample.seconds for r in records)),
    )


def parse(body: str) -> dict[str, Receipt]:
    return {k: Receipt.model_validate(v) for k, v in json.loads(body).items()}
