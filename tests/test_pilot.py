from pathlib import Path
from typing import NoReturn

import pytest

from living_world.domain.inference import Unavailable
from living_world.providers import Tokens
from living_world.societies.meter import Meter, Window, cases, credits
from living_world.societies.minds import fixture


def flat() -> Window:
    return Window(used=3, reset=4000000000)


def simulated(prompt: str, stats: list[Tokens]) -> str:
    stats.append(
        Tokens.parse(
            dict(inputTokens=100, cachedInputTokens=50, outputTokens=20, reasoningOutputTokens=3)
        )
    )
    return '{"ordinary":"Done."}' if "Adjudicator" in prompt else '{"intent":"Continue"}'


def test_gate(tmp_path: Path) -> None:
    meter = Meter(tmp_path)
    assert len(cases()) == 40
    for c in cases():
        assert c.task.prompt(c.compact)
        assert fixture(c.task)
    r = meter.benchmark(send=simulated, read=flat)
    assert r["attempts"] == 40 and r["accepted"] == 34
    assert meter.benchmark(send=simulated, read=flat)["attempts"] == 40
    assert credits(Tokens(input=100, cached=50, output=20, reasoning=3)) == pytest.approx(0.0003875)
    with pytest.raises(Unavailable):
        Tokens.parse(dict(inputTokens=100, cachedInputTokens=101, outputTokens=1))


def test_stop(tmp_path: Path) -> None:
    m = Meter(tmp_path)
    it = iter([flat(), Window(used=4, reset=flat().reset)])
    assert m.benchmark(send=simulated, read=lambda: next(it))["attempts"] == 1
    assert m.benchmark(send=simulated, read=flat)["attempts"] == 1
    a = Meter(tmp_path / "other")
    with pytest.raises(Unavailable):
        a.benchmark(send=lambda p, t: "", read=flat)
    with pytest.raises(Unavailable):
        a.benchmark(send=simulated, read=flat)
    assert a.report()["attempts"] == 1
    b = Meter(tmp_path / "err")

    def fail(prompt: str, stats: list[Tokens]) -> NoReturn:
        raise Unavailable("Interrupted")

    with pytest.raises(Unavailable):
        b.benchmark(send=fail, read=flat)
    assert b.report()["attempts"] == 1


def test_reviewed_allocation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from living_world.societies import meter
    from living_world.societies.meter import Allocation, Trial

    cfg = Allocation(
        reviewed=True, name="test", requests=3, weekly_points=2, routes={"Character": "gpt-6-luna"}
    )
    t = Trial(tmp_path, cfg)
    monkeypatch.setattr(meter, "weekly", flat)
    calls = []

    def client(prompt: str, usage: list[Tokens], model: str) -> str:
        calls.append(prompt)
        raw = simulated(prompt, usage)
        return raw if len(calls) == 3 else "invalid"

    monkeypatch.setattr(meter, "run_client", client)
    assert t(cases()[0].task)
    assert t.report()["attempts"] == 3
    with pytest.raises(Unavailable):
        Trial(tmp_path, cfg)(cases()[0].task)
    with pytest.raises(Unavailable):
        Trial(tmp_path, cfg.model_copy(update={"requests": 4}))
    with pytest.raises(Unavailable):
        t(cases()[24].task)
    assert len(calls) == 3


def test_meter_transport(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from living_world.societies import meter

    async def fake(
        folder: str, model: str, effort: str, prompt: str, *, usage: list[Tokens], limits: bool
    ) -> str:
        assert limits and not prompt
        return '{"rateLimits":{"primary":{"windowDurationMins":10080,"usedPercent":3,"resetsAt":4000000000}}}'

    monkeypatch.setattr(meter, "codex", fake)
    assert meter.weekly() == flat()
    m = Meter(tmp_path)
    it = iter([flat(), Window(used=3, reset=flat().reset + 10)])
    assert m.benchmark(send=simulated, read=lambda: next(it))["attempts"] == 1


def test_resolved_stakes() -> None:
    from living_world.societies.meter import resolved_stakes
    from living_world.societies.model import Ruling

    r = Ruling(
        ordinary="She may succeed.",
        uncertain=True,
        cost="She arrives injured.",
        setback="A wave turns her back.",
    )
    assert not resolved_stakes(r)
    assert resolved_stakes(r.model_copy(update={"ordinary": "She reaches shore."}))
