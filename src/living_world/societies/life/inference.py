"""Private, stateless single-person requests to a pinned loopback llama.cpp process."""

import json
import time
from http.client import HTTPConnection, HTTPException

from pydantic import Field

from ...domain import Record, content_digest
from ...providers import Unavailable

BUILD = "b13642-b580dc116"
SMALL = "qwen2.5-1.5b-instruct-q4_k_m.gguf"
LARGE = "Qwen3-8B-Q4_K_M.gguf"
STANDARD = "Qwen3-4B-Instruct-2507-Q4_K_M.gguf"
WEIGHTS = {
    LARGE: "d98cdcbd03e17ce47681435b5150e34c1417f50b5c0019dd560e4882c5745785",
    SMALL: "6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e",
    STANDARD: "3605803b982cb64aead44f6c1b2ae36e3acdb41d8e46c8a94c6533bc4c67e597",
}
LIMIT = 192
CHOICE_FIRST = (
    "Return only JSON with choice (one number), words (string), reason (private, under 90 characters)."
)
EVIDENCE_FIRST = "Return only JSON. First give reason (one short private sentence naming the specific evidence or constraint that matters now), then choice (the number of the action that best fits that evidence), then words (your actual speech or empty). Do not add unobserved details."


def evidence_first(identity: str, incoming: bool = False) -> bool:
    return identity.startswith("llama.cpp:evidence:") or (
        identity.startswith("llama.cpp:dialogue:") and not incoming
    )


class Incomplete(Unavailable):
    """A failed local generation with no trustworthy token counters."""


class InferenceRecord(Record):
    text: str = Field(min_length=1, max_length=16384)
    model: str = Field(min_length=1)
    input_tokens: int = Field(gt=0)
    output_tokens: int = Field(gt=0)
    seconds: float = Field(ge=0)
    cached_tokens: int = Field(default=0, ge=0)


class Local:
    """Never forward traffic to a proxy, a redirected URL or a remote provider."""

    def __init__(
        self,
        port: int = 8698,
        *,
        model: str = "",
        fingerprint: str = "",
        timeout: float = 120.0,
        evidence: bool = False,
        adaptive: bool = False,
    ) -> None:
        if not 1 <= port <= 65535 or timeout <= 0:
            raise ValueError("Invalid loopback configuration")
        self.port = port
        self.evidence = evidence
        self.adaptive = adaptive
        self.timeout = timeout
        self.model = model or ({8697: SMALL, 8699: LARGE}.get(port, STANDARD))
        self.fingerprint = fingerprint or WEIGHTS.get(self.model, "")
        if not self.fingerprint or (self.model in WEIGHTS and self.fingerprint != WEIGHTS[self.model]):
            raise ValueError("Missing or incorrect local model fingerprint")

    @property
    def identity(self) -> str:
        if self.adaptive:
            return "llama.cpp:dialogue:" + content_digest(
                [
                    BUILD,
                    self.model,
                    self.fingerprint,
                    "private-json-v6",
                    CHOICE_FIRST,
                    EVIDENCE_FIRST,
                    LIMIT,
                ]
            )
        if self.evidence:
            return "llama.cpp:evidence:" + content_digest(
                [BUILD, self.model, self.fingerprint, "private-json-v5", EVIDENCE_FIRST, LIMIT]
            )
        return "llama.cpp:" + content_digest(
            [BUILD, self.model, self.fingerprint, "private-json-v4", LIMIT]
        )

    @classmethod
    def restore(cls, port: int, identity: str) -> "Local":
        return cls(
            port,
            evidence=identity.startswith("llama.cpp:evidence:"),
            adaptive=identity.startswith("llama.cpp:dialogue:"),
        )

    def __call__(self, prompt: str, schema: dict[str, object], seed: int) -> InferenceRecord:
        if not prompt.strip() or schema.get("type") != "object":
            raise ValueError("Expected an individual prompt and object schema")
        data = json.dumps(
            dict(
                messages=[dict(role="user", content=prompt)],
                temperature=0.0,
                seed=seed % (2**32 - 1),
                max_tokens=LIMIT,
                cache_prompt=False,
                response_format=dict(
                    type="json_schema", json_schema=dict(name="Reply", strict=True, schema=schema)
                ),
            ),
            ensure_ascii=False,
        ).encode()
        start = time.monotonic()
        conn = HTTPConnection("127.0.0.1", self.port, timeout=self.timeout)
        try:
            conn.request(
                "POST", "/v1/chat/completions", body=data, headers={"Content-Type": "application/json"}
            )
            result = conn.getresponse()
            if result.status == 500:
                raise Incomplete("Local model HTTP 500. Pause this branch.")
            if result.status != 200:
                raise Unavailable(f"Local model HTTP {result.status}. Pause this branch.")
            payload = json.loads(result.read(65536))
            if payload["model"] != self.model or payload["system_fingerprint"] != BUILD:
                raise Unavailable("Unexpected inference process or model")
            (choice,) = payload["choices"]
            if choice["finish_reason"] != "stop":
                raise Incomplete("Incomplete local response")
            usage = payload["usage"]
            return InferenceRecord(
                text=choice["message"]["content"],
                model=self.model,
                input_tokens=usage["prompt_tokens"],
                output_tokens=usage["completion_tokens"],
                seconds=time.monotonic() - start,
                cached_tokens=usage.get("prompt_tokens_details", {}).get("cached_tokens", 0),
            )
        except (ValueError, TypeError, KeyError, AttributeError, HTTPException, OSError) as exc:
            raise Unavailable("Local model unavailable or invalid response. Resume locally.") from exc
        finally:
            conn.close()


def reply_schema(spoken: list[bool], *, evidence: bool = False) -> dict[str, object]:
    """Let the decoder use the same visible option set as the actor."""
    if not spoken:
        raise ValueError("A menu needs at least one available action")
    variants = []
    keys = ["reason", "choice", "words"] if evidence else ["choice", "words", "reason"]
    for verbal in (False, True):
        numbers = [i for i, kind in enumerate(spoken, 1) if kind == verbal]
        if not numbers:
            continue
        fields = {
            "choice": {"type": "integer", "enum": numbers},
            "words": {
                "type": "string",
                "pattern": "^[A-Za-z0-9][A-Za-z0-9',-]{0,19} [A-Za-z0-9 ,?!.:'-]{2,135}[.?!]$",
            }
            if verbal
            else {"const": ""},
            "reason": {"type": "string", "minLength": 1, "maxLength": 130},
        }
        variants.append(
            dict(
                type="object",
                additionalProperties=False,
                required=keys,
                properties={k: fields[k] for k in keys},
            )
        )
    return {"type": "object", "oneOf": variants}
