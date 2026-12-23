"""A private proposal addresses a perceived opportunity. Only the world can execute it."""

from pydantic import Field, ValidationError

from ...domain import Record


class Intention(Record):
    kind: str
    target: str = ""
    site: str = ""
    item: str = ""
    units: int = Field(default=1, ge=1, le=10000)
    price: int = Field(default=0, ge=0, le=10000)
    hours: int = Field(default=1, ge=1, le=24)
    due: int = 0
    text: str = ""
    reason: str = ""
    cause: int = 0


class Opportunity(Intention):
    familiar: bool = False
    score: int = 0
    components: dict[str, int] = {}
    owner: str = "people"


class Reply(Record):
    choice: int = Field(ge=1)
    words: str = Field(max_length=250)
    reason: str = Field(min_length=1, max_length=200)


class Activity(Record):
    action: Intention
    start: int
    due: int
    origin: int
    owner: str
    site: str
    remaining: int = 0
    status: str = "started"


def parse_reply(raw: str, spoken: list[bool]) -> Reply:
    reply = Reply.model_validate_json(raw)
    if (
        reply.choice > len(spoken)
        or bool(reply.words.strip()) != spoken[reply.choice - 1]
        or reply.words.strip(" .!?\n").casefold()
        in {"none", "null", "n/a", "empty", "words", "silence", "no words"}
        or not any(c.isalnum() for c in reply.reason)
        or bool(reply.words)
        and not any(c.isalnum() for c in reply.words)
    ):
        # Use a schema error so the subscription meter counts a malformed attempt.
        raise ValidationError.from_exception_data(
            "Reply", [{"type": "missing", "loc": ("choice",), "input": None}]
        )
    return reply
