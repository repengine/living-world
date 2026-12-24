"""No external process. The real application adapter receives a local stand-in."""

from pathlib import Path
from unittest.mock import Mock

import pytest

from living_world.application import answers
from living_world.domain.inference import MODEL, STANDARD, Unavailable, contract
from living_world.infrastructure.inference import InferenceRecord, Local
from living_world.research.samples import sample
from living_world.simulation.decisions import Question


def question(actor: str = "Ada") -> Question:
    return Question(role="interpret", actor=actor, facts=[], goal="attempt", options=["one", "two"])


def test_same_words_by_different_people_do_not_publish_each_others_choices(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    local = Mock()
    local.identity = Local().identity
    assert contract(local.identity) == MODEL
    monkeypatch.setattr(answers, "Local", lambda: local)
    q, other = question(), question("Bess")
    assert q.prompt() == other.prompt() and q.key() != other.key()
    local.return_value = InferenceRecord(
        model=STANDARD, text='{"choice":1,"words":""}', input_tokens=5, output_tokens=1, seconds=0.3
    )
    first = sample(tmp_path, q)
    assert first.answer(q).choice == 1
    local.assert_called_once_with(q.prompt(), q.grammar(), int(q.key()[:7], 16))
    assert sample(tmp_path, q) == first
    local.assert_called_once()
    assert sample(tmp_path, other).actor == other.actor
    assert sample(tmp_path, q, seed=0) == first
    local.assert_called_with(q.prompt(), q.grammar(), 0)
    assert local.call_count == 3
    assert len(list(tmp_path.iterdir())) == 3
    local.identity = "unapproved"
    with pytest.raises(Unavailable, match="contract"):
        answers.request(other)
    assert sample(tmp_path, q, seed=0) == first and local.call_count == 3


def test_outstanding_sample_is_not_resubmitted(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    provider = Mock(side_effect=Unavailable("lost connection"))
    monkeypatch.setattr(answers, "request", provider)
    with pytest.raises(Unavailable, match="connection"):
        sample(tmp_path, question())
    with pytest.raises(Unavailable, match="Unresolved"):
        sample(tmp_path, question())
    provider.assert_called_once()
    assert not list(tmp_path.glob("*.json"))
