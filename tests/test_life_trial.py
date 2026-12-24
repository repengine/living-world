"""No subscription commands in CI. Simulate valid receipts, cutoffs and restart."""

import time
from pathlib import Path

import pytest

from living_world.domain import DAY
from living_world.domain.inference import Unavailable
from living_world.infrastructure.inference import InferenceRecord, Local
from living_world.providers import Tokens
from living_world.societies import meter
from living_world.societies.life.contracts import Reply
from living_world.societies.life.journal import Ledger
from living_world.societies.life.routing import SubscriptionJob
from living_world.societies.life.trial import LINE, Window, day, reconcile


class FakeModel(Local):
    def __call__(self, prompt: str, schema: dict[str, object], seed: int) -> InferenceRecord:
        first = prompt.split("Options:\n1. ")[1].splitlines()[0]
        reply = Reply(
            choice=1, reason="Better to ask", words="Good morning." if "[words]" in first else ""
        )
        return InferenceRecord(
            text=reply.model_dump_json(), model="fixture", input_tokens=3, output_tokens=5, seconds=0.05
        )


def stub(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    stamp = int(time.time()) + 86400
    counts = [4, 0]

    def weekly() -> meter.Window:
        return meter.Window(used=counts[0], reset=stamp)

    def client(prompt: str, usage: list[Tokens], model: str) -> str:
        counts[1] += 1
        usage.append(Tokens(input=10, output=3, cached=0, reasoning=0))
        first = prompt.split("Options:\n1. ")[1].splitlines()[0]
        return Reply(
            choice=1, reason="Suit my plans", words="Hello again." if "[words]" in first else ""
        ).model_dump_json()

    monkeypatch.setattr(meter, "weekly", weekly)
    monkeypatch.setattr(meter, "run_client", client)
    return counts


def test_day_never_reopens(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    counts = stub(monkeypatch)
    a = Ledger(tmp_path)
    t = Window(tmp_path)
    day(a, t, FakeModel())
    assert 0 < counts[1] <= 10
    assert a.load(LINE)[1].at == DAY
    assert a.replay(LINE) == 4
    reconcile(a, t)
    with pytest.raises(Unavailable):
        Window(tmp_path).remaining()


def test_shared_cutoff(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    counts = stub(monkeypatch)
    window = Window(tmp_path)
    window.remaining()
    counts[0] += 1
    with pytest.raises(Unavailable):
        Window(tmp_path).remaining()
    assert counts[1] == 0
    t = Window(tmp_path / "next")
    job = SubscriptionJob(
        role="Adjudicator",
        actor="Bess",
        view="Options:\n1. rest",
        question="Which?",
        identity="test",
        edition="4",
        spoken=[False],
        seed=42,
        output_contract={},
    )
    for _ in range(10):
        t(job)
    with pytest.raises(Unavailable):
        t(job)
    assert counts[1] == 10
    with pytest.raises(Unavailable):
        Window(tmp_path / "next").remaining()


def test_unknown_attempt_seals_pending_history(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from living_world.societies.life import trial

    stub(monkeypatch)
    a = Ledger(tmp_path)
    window = Window(tmp_path)
    with window.connect() as db:
        db.execute("INSERT INTO samples(slot,status) VALUES(0,'unknown')")
    with pytest.raises(Unavailable, match="Missing usage"):
        day(a, window, FakeModel())
    with pytest.raises(Unavailable, match="closed"):
        Window(tmp_path).remaining()
    monkeypatch.setattr(trial, "ROOT", tmp_path)
    (tmp_path / "AUTONOMOUS_LIFE.md").write_text("No gates")
    with pytest.raises(Unavailable, match="acceptance"):
        trial.trial()


def test_mismatched_remote_receipt_blocks_replay(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from living_world.domain import Invalid
    from living_world.societies.life.world import opening

    stub(monkeypatch)
    a = Ledger(tmp_path)
    w = opening()
    w.at = 3
    a.start(LINE, w)
    window = Window(tmp_path)
    with pytest.raises(Invalid, match="starting state"):
        day(a, window, FakeModel())
    with window.connect() as db:
        db.execute("INSERT INTO samples(slot,status,answer) VALUES(1,'ok','{}')")
        db.execute("INSERT INTO audit VALUES(1,'Bess','test')")
    with pytest.raises(Invalid, match="Unreconciled"):
        reconcile(a, window)
