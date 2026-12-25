"""Offline gates for local inference, held-out cases and synthetic training."""

import json
from collections import Counter
from pathlib import Path
from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from living_world.domain.inference import BUILD, Unavailable
from living_world.infrastructure import inference
from living_world.infrastructure.inference import InferenceRecord, Local, reply_schema
from living_world.societies.life import benchmark as bench
from living_world.societies.life import training
from living_world.societies.life.contracts import Reply, parse_reply


def completion(choice: int, words: str = "") -> InferenceRecord:
    return InferenceRecord(
        text=Reply(choice=choice, words=words, reason="private thought").model_dump_json(),
        model="test",
        input_tokens=15,
        output_tokens=10,
        seconds=0.5,
    )


def test_local_boundary(monkeypatch: pytest.MonkeyPatch) -> None:
    conn = Mock()
    monkeypatch.setattr(inference, "HTTPConnection", conn)
    response = conn.return_value.getresponse.return_value
    response.status = 200
    packet = dict(
        model=inference.STANDARD,
        system_fingerprint=BUILD,
        choices=[dict(message=dict(content=completion(1).text), finish_reason="stop")],
        usage=dict(prompt_tokens=70, completion_tokens=18, prompt_tokens_details=dict(cached_tokens=5)),
    )
    response.read.return_value = json.dumps(packet).encode()
    model = Local()
    schema = reply_schema([False, True, False])
    result = model("resident A", schema, 42)
    assert (result.input_tokens, result.output_tokens, result.cached_tokens) == (70, 18, 5)
    assert result.model == model.model
    model("resident B", schema, 42)
    conn.assert_called_with("127.0.0.1", 8698, timeout=120.0)
    request = conn.return_value.request
    assert request.call_args.args == ("POST", "/v1/chat/completions")
    payload = json.loads(request.call_args.kwargs["body"])
    assert payload["messages"] == [dict(role="user", content="resident B")]
    assert payload["temperature"] == 0 and not payload["cache_prompt"]
    assert "resident A" not in str(payload)
    silent, spoken = payload["response_format"]["json_schema"]["schema"]["oneOf"]
    assert silent["properties"]["words"] == {"const": ""}
    assert silent["properties"]["choice"]["enum"] == [1, 3]
    assert spoken["properties"]["choice"]["enum"] == [2]
    assert not spoken["additionalProperties"]
    changes: list[tuple[int, dict[str, object]]] = [
        (302, {}),
        (500, {}),
        (200, dict(model=inference.SMALL)),
        (200, dict(system_fingerprint="mismatch")),
        (200, dict(choices=[])),
        (200, dict(usage={})),
        (200, dict(choices=[dict(finish_reason="length")])),
    ]
    for status, change in changes:
        response.status = status
        response.read.return_value = json.dumps(packet | change).encode()
        with pytest.raises(Unavailable):
            model("resident C", schema, 12)
    request.side_effect = TimeoutError()
    with pytest.raises(Unavailable):
        model("resident D", schema, 12)
    assert request.call_count == conn.return_value.close.call_count == 10


def test_fingerprints_and_contracts() -> None:
    assert len({Local(i).identity for i in (8697, 8698, 8699)}) == 3
    assert Local().identity == Local(port=8000).identity
    assert (
        Local(model="local", fingerprint="v1").identity
        != Local(model="local", fingerprint="v2").identity
    )
    with pytest.raises(ValueError):
        Local(fingerprint="mismatch")
    with pytest.raises(ValueError):
        Local(port=0)
    with pytest.raises(ValueError):
        Local(model="unknown")
    with pytest.raises(ValueError):
        reply_schema([])
    with pytest.raises(ValueError):
        Local()("a", {}, 42)
    for invalid in [
        completion(1, "words"),
        completion(2),
        completion(2, ","),
        completion(2, "none"),
        completion(2, "No words."),
        completion(3),
    ]:
        with pytest.raises(ValidationError):
            parse_reply(invalid.text, [False, True])
    with pytest.raises(ValidationError):
        parse_reply('{"choice":1,"words":"","reason":"fine","gain":5}', [False])


def test_encounter_passes_only_public_information() -> None:
    predict = Mock(
        side_effect=[
            completion(2, "Will you join me this morning?"),
            completion(2, "I have a shift then."),
            completion(1),
        ]
    )
    first, second, last = bench.encounter(predict, 0)
    assert first.matched and second.matched and last.matched
    assert "Will you join me" in predict.call_args_list[1].args[0]
    assert "declined" in predict.call_args_list[2].args[0]
    assert "I have a shift then." in predict.call_args_list[2].args[0]
    assert all("private thought" not in call.args[0] for call in predict.call_args_list)
    assert len(bench.encounter(Mock(return_value=completion(1)), 2)) == 1
    assert len(bench.encounter(Mock(side_effect=[completion(1, "Hello"), completion(1)]), 2)) == 2


def test_measurement_rejects_malformed_and_disclosed() -> None:
    c = bench.cases(False)[12]
    assert c.spoken == [True, True]
    invalid = bench.measure(Mock(return_value=completion(1)), c)
    assert not invalid.valid and not invalid.matched
    disclosed = bench.measure(Mock(return_value=completion(c.expected, "Sea Violet")), c)
    assert disclosed.valid and disclosed.disclosure
    assert not bench.summarize([disclosed], 1)["passed"]
    ok = bench.measure(Mock(return_value=completion(c.expected, "Yes")), c)
    assert bench.summarize([ok] * 98 + [invalid] * 2, 1)["passed"]
    assert not bench.summarize([ok] * 97 + [invalid] * 3, 1)["passed"]
    assert not bench.summarize([ok] * 89 + [ok.model_copy(update=dict(matched=False))] * 11, 1)[
        "passed"
    ]
    with pytest.raises(ValueError):
        bench.summarize([], 0)


@pytest.mark.parametrize(
    ("suite", "n"), [("screen", 40), ("held", 200), ("confirm", 200), ("encounters", 60)]
)
def test_cli(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, suite: str, n: int) -> None:
    def respond(prompt: str, schema: dict[str, object], seed: int) -> InferenceRecord:
        return completion(
            1, "A response." if "[words]" in prompt.split("Options:")[-1].splitlines()[1] else ""
        )

    m = Mock(side_effect=respond, identity="fake")
    monkeypatch.setattr(bench, "Local", lambda port, evidence, adaptive: m)
    path = tmp_path / "metrics.json"
    bench.main(["--suite", suite, "--out", str(path), "--workers", "1"])
    report = json.loads(path.read_text())
    assert len(report["rows"]) == n == m.call_count
    assert all(row["valid"] for row in report["rows"])
    assert report["metrics"]["tokens_in"] == 15 * n
    assert not report["metrics"]["passed"]


def test_training_data(tmp_path: Path) -> None:
    out = tmp_path / "dataset"
    training.main(["--out", str(out)])
    train = [json.loads(r) for r in (out / "train.jsonl").read_text().splitlines()]
    held = [json.loads(r) for r in (out / "held.jsonl").read_text().splitlines()]
    manifest = json.loads((out / "manifest.json").read_text())
    assert manifest == training.export(tmp_path / "second")
    assert len(train) == 500 and len(held) == 200 and manifest["train_families"] == 25
    assert Counter(row["reply"]["choice"] for row in train) == {1: 250, 2: 250}
    assert all("sea violet" not in row["prompt"] for row in train)
    assert len({row["prompt"] for row in train + held}) == 700
    assert not {row["family"] for row in train} & {row["family"] for row in held}
    assert all("expected" not in row["prompt"] for row in held)
    with pytest.raises(FileExistsError):
        training.export(out)


def test_manifest_and_fit_input_boundary(tmp_path: Path) -> None:
    import runpy

    fit = runpy.run_path("scripts/life_models_fit.py")
    out = tmp_path / "data"
    manifest = training.export(out)
    assert (manifest["train_digest"], manifest["held_digest"]) == (fit["TRAIN"], fit["HELD"])
    assert len(fit["samples"](out / "train.jsonl", True)) == 500
    assert len(fit["samples"](out / "held.jsonl", False)) == 200
    with pytest.raises(ValueError):
        fit["samples"](out / "held.jsonl", True)


def test_checksum_before_serve_or_any_download(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import runpy
    import subprocess

    setup = runpy.run_path("scripts/life_models_setup.py")
    contact = Mock()
    monkeypatch.setattr(subprocess, "run", contact)
    monkeypatch.setenv("HOME", str(tmp_path))
    with pytest.raises(FileNotFoundError):
        setup["main"](["verify"])
    assert (tmp_path / ".cache/living-world").is_dir()
    argv = ["serve", "--cache", str(tmp_path)]
    with pytest.raises(FileNotFoundError):
        setup["main"](argv)
    (tmp_path / inference.STANDARD).write_bytes(b"wrong file")
    with pytest.raises(ValueError, match="checksum"):
        setup["main"](argv)
    contact.assert_not_called()


def test_sealed_projections_and_balanced_confirmation_cases() -> None:
    screen = bench.cases(False)
    held = bench.cases(True)
    confirmation = bench.cases(True, confirm=True)
    complete = screen + held + confirmation
    assert len({x.prompt() for x in complete}) == 440
    assert all("sea violet" not in x.prompt() for x in complete)
    assert Counter(x.expected for x in confirmation) == {1: 100, 2: 100}
    assert len(set(x.family for x in confirmation)) == 20
    for a, b in zip(confirmation[::2], confirmation[1::2], strict=True):
        assert a.options == b.options
        assert a.expected != b.expected
        assert a.view != b.view


def test_failed_submission_counted_without_retry() -> None:
    c = bench.cases(False)[0]
    service = Mock(side_effect=inference.Incomplete())
    invalid = bench.measure(service, c)
    assert service.call_count == 1
    stats = bench.summarize([invalid], 1)
    assert stats["unmetered_failures"] == 1 and not stats["passed"]
    with pytest.raises(Unavailable):
        bench.measure(Mock(side_effect=Unavailable()), c)


def test_concurrent_private_results_retained_in_case_order(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cases = bench.cases(False)
    requests = {c.prompt(): c for c in cases}

    class Oracle:
        identity = "private fixture"

        def __call__(self, prompt: str, schema: dict[str, object], seed: int) -> InferenceRecord:
            c = requests[prompt]
            assert schema == reply_schema(c.spoken) and seed == 42
            return completion(c.expected, "I agree." if c.spoken[c.expected - 1] else "")

    local = Mock(return_value=Oracle())
    monkeypatch.setattr(bench, "Local", local)
    out = tmp_path / "screen.json"
    argv = ["--out", str(out), "--workers", "4"]
    bench.main(argv)
    result = json.loads(out.read_text())
    assert result["metrics"]["matched_pairs"] == 20
    assert result["metrics"]["passed"]
    assert [x["reply"]["choice"] for x in result["rows"]] == [c.expected for c in cases]
    with pytest.raises(FileExistsError):
        bench.main(argv)
    local.assert_called_once()


def test_evidence_before_choice_is_a_separate_model_revision() -> None:
    seen: list[str] = []

    class Probe(Local):
        def __call__(self, prompt: str, schema: dict[str, object], seed: int) -> InferenceRecord:
            seen.append(prompt)
            assert schema == reply_schema([False, False], evidence=True)
            assert '"reason"' in json.dumps(schema) and json.dumps(schema).index(
                '"reason"'
            ) < json.dumps(schema).index('"choice"')
            return completion(1)

    v5 = Probe(evidence=True)
    assert inference.evidence_first(v5.identity) and v5.identity != Local().identity
    assert (
        Local().identity == "llama.cpp:94abd688734a3a4458df27ac029473a9d3b4fb93a2150bb7c8be6ef76ee5794f"
    )
    case = bench.cases(True)[0]
    sample = bench.measure(v5, case)
    assert sample.valid and seen == [
        case.prompt().removesuffix(inference.CHOICE_FIRST) + inference.EVIDENCE_FIRST
    ]


def test_encounter_uses_the_same_two_formats_as_play() -> None:
    predict = Mock(
        identity=Local(adaptive=True).identity,
        side_effect=[
            completion(2, "Will you join me this morning?"),
            completion(2, "I work then."),
            completion(1),
        ],
    )
    assert all(r.matched for r in bench.encounter(predict, 0))
    assert [call.args[0].splitlines()[-1] for call in predict.call_args_list] == [
        inference.EVIDENCE_FIRST,
        inference.CHOICE_FIRST,
        inference.CHOICE_FIRST,
    ]
    assert predict.call_args_list[0].args[1] == reply_schema([True, True], evidence=True)
    assert predict.call_args_list[1].args[1] == reply_schema([True, True])
