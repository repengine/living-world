"""Exclusive, private receipts for isolated studies outside a world journal."""

from pathlib import Path

from ..application import answers
from ..domain import content_digest
from ..domain.inference import Unavailable
from ..simulation.decisions import Question


def sample(folder: Path, q: Question, *, seed: int | None = None) -> answers.Receipt:
    """Never conflate a fixed sampler comparison with an ordinary decision."""
    key = q.key() if seed is None else content_digest([q.key(), "fixed seed", seed])
    final = folder / (key + ".json")
    pending = final.with_suffix(".pending")
    if final.is_file():
        return answers.Receipt.model_validate_json(final.read_bytes())
    try:
        claim = pending.open("x")
    except FileExistsError as exc:
        raise Unavailable("Unresolved sample. Do not submit it twice.") from exc
    with claim:
        # A rival may have published between the first read and our claim.
        if final.is_file():
            pending.unlink()
            return answers.Receipt.model_validate_json(final.read_bytes())
        receipt = answers.request(q, seed=seed)
        claim.write(receipt.model_dump_json())
    pending.replace(final)
    return receipt
