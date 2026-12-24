"""Durable identity and availability of a private personal decision."""

from . import content_digest


class Unavailable(RuntimeError):
    """A required decision is missing. Never substitute another source."""


# The question key binds the protocol even on a machine with no transport.
BUILD = "b13642-b580dc116"
STANDARD = "Qwen3-4B-Instruct-2507-Q4_K_M.gguf"
STANDARD_WEIGHTS = "3605803b982cb64aead44f6c1b2ae36e3acdb41d8e46c8a94c6533bc4c67e597"
LIMIT = 192


def identity(model: str, fingerprint: str) -> str:
    return "llama.cpp:" + content_digest([BUILD, model, fingerprint, "private-json-v4", LIMIT])


def contract(transport: str) -> str:
    return "community-choice-2:" + transport


MODEL = contract(identity(STANDARD, STANDARD_WEIGHTS))
