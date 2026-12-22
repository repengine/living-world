import json
import sys
from pathlib import Path

import pytest

from living_world import providers
from living_world.domain import Command, Invalid, Premise
from living_world.persistence import Conflict, Store
from living_world.providers import Brain, Line, Unavailable

ROUTE = "codex/small/low"
CLIENT = r"""
import os,sys,json
def out(**obj):
    print(json.dumps(obj),flush=True)
if sys.argv[0].endswith('claude'):
    if "auth" in sys.argv:
        out(loggedIn=True, authMethod="claude.ai")
    elif "--input-format" in sys.argv:
        out(response={"response":{"models":[{"value":"opus"}]}})
    else:
        out(result='{"text":"answer"}',subtype="success")
else:
    for line in sys.stdin:
        r=json.loads(line)
        op=r["method"]
        if op=="initialized": continue
        result={}
        if op=="model/list": result={"data":[{"model":"hidden","hidden":True},{"model":"small"}]}
        if op=="account/read":result={"account":{"type":os.environ.get("TEST_AUTH","chatgpt")}}
        if op=="thread/start":result={"model":"small","thread":{"id":"thread"}}
        if op=="turn/start":result={"turn":{"id":"turn"}}
        out(id=r["id"],result=result)
        if op=="turn/start":
            out(method="ignore",params={})
            out(method="item/completed",params={"threadId":"thread","turnId":"turn","item":{"type":"agentMessage","text":'{"text":"answer"}'}})
            out(method="turn/completed",params={"threadId":"thread","turn":{"id":"turn","status":os.environ.get("TEST_STATUS","completed")}})
"""


def test_provider_wire(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))
    monkeypatch.setenv("OPENAI_API_KEY", "must not go to child")
    assert "OPENAI_API_KEY" not in providers.environment()
    for name in ["claude", "codex"]:
        f = tmp_path / name
        f.write_text("#!" + sys.executable + "\n" + CLIENT)
        f.chmod(0o700)
    assert providers.catalog() == {"claude": ["opus"], "codex": ["small"]}
    for client in (ROUTE, "claude/opus/high"):
        assert json.loads(providers.invoke(client, "prompt"))["text"] == "answer"
    monkeypatch.setenv("TEST_STATUS", "failed")
    with pytest.raises(Unavailable):
        providers.invoke(ROUTE, "prompt")
    with pytest.raises(Unavailable):
        providers.invoke("codex/bad/medium", "prompt")
    monkeypatch.setenv("TEST_AUTH", "apiKey")
    with pytest.raises(Unavailable):
        providers.invoke(ROUTE, "prompt")
    monkeypatch.setenv("PATH", str(tmp_path / "none"))
    with pytest.raises(Unavailable):
        providers.invoke(ROUTE, "prompt")
    with pytest.raises(Invalid):
        Brain({"Default": "sdk/model/high"})


def test_cascade(monkeypatch: pytest.MonkeyPatch) -> None:
    history: list[str] = []

    def broken(route: str, prompt: str) -> str:
        history.append(prompt)
        return "invalid"

    monkeypatch.setattr(providers, "invoke", broken)
    with pytest.raises(Unavailable):
        Brain({"Default": ROUTE}).ask("Guide", "task", "input", Line(text="x"))
    assert len(history) == 3 and history[2] == history[0] and "Correct the form" in history[1]


def test_resumption(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    s = Store(tmp_path)
    s.preview(Premise(name="Zed"), "one")
    s.approve("one")
    calls: list[str] = []

    def dispatch(route: str, prompt: str) -> str:
        if "Sel insured" in prompt:
            packet = json.loads(prompt[prompt.index("{") :])
            assert packet["role"] == "Character" and json.loads(packet["evidence"])["name"] == "Mara"
        calls.append(prompt)
        if "Character" in prompt or "Faction" in prompt:
            return '{"choice":1}'
        if len(calls) == 1:
            raise Unavailable("Test interruption")
        return '{"text":"Your day passes."}'

    monkeypatch.setattr(providers, "invoke", dispatch)
    models = {"Narrator": ROUTE, "Faction": ROUTE, "Character": ROUTE}
    c = Command(key="change", text="configure", revision=0, models=models)
    with pytest.raises(Unavailable):
        s.command("one", c)
    assert s.view("one")["revision"] == 0
    assert s.pending()[0]["completed"] == 0
    with pytest.raises(Conflict):
        s.command("one", Command(key="change", text="change", revision=0))
    s.pause("one:change", True)
    with pytest.raises(Unavailable):
        s.command("one", c)
    assert s.resume("one:change")["revision"] == 1
    response = s.command("one", Command(key="advance", revision=1, text="wait 1 day"))
    assert response["revision"] == 2 and not s.pending() and len(calls) > 9
    monkeypatch.setattr(providers, "invoke", lambda *args: pytest.fail("replay called model"))
    assert s.replay("one") == 2
    with s.connect() as db:
        db.execute("UPDATE history SET answers='{}' WHERE rev=2")
    with pytest.raises(Invalid):
        s.replay("one")


def test_creation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    s = Store(tmp_path)
    with pytest.raises(Invalid):
        s.preview(Premise(name="Finn", setting="Custom"), "bad")
    p = Premise(name="Finn", setting="Custom", models={"Architect": ROUTE}, premise="A sky city")
    atlas = dict(
        title="Sky",
        premise="Clouds",
        power="Fly",
        currency="coins",
        craft="Wings",
        effect="Up",
        festival="Spring",
        locations={f"Place {i}": "Cloud" for i in range(20)},
    )
    cast = dict(
        people={
            f"Name {i}": dict(
                role="trader",
                home="Place 0",
                work="Place 2",
                voice="quiet",
                household=str(i % 3),
                goal="some goal",
                biography="past",
                greeting="hi",
            )
            for i in range(20)
        }
    )
    groups = {
        str(i): dict(agenda="market", leader=f"Name {i}", site="Place 2", project="open")
        for i in range(3)
    }
    politics = dict(
        groups=groups,
        mystery=dict(
            truth="secret", rumour="report", clue="burned paper", site="Place 6", witness="Name 2"
        ),
    )
    replies = iter([atlas, None, cast, politics])

    def dispatch(route: str, prompt: str) -> str:
        value = next(replies)
        if value is None:
            raise Unavailable("Retry")
        return json.dumps(value)

    monkeypatch.setattr(providers, "invoke", dispatch)
    with pytest.raises(Unavailable):
        s.preview(p, "generated")
    assert s.pending()[0]["completed"] == 1
    assert s.resume("generated")["title"] == "Sky"
    assert "secret" not in json.dumps(s.approve("generated"))
    with pytest.raises(Conflict):
        s.preview(Premise(name="Other"), "generated")


def test_restart_without_roll(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from living_world import persistence

    s = Store(tmp_path)
    s.preview(Premise(name="Eve", models={"Narrator": ROUTE}), "sample")

    def offline(route: str, prompt: str) -> str:
        raise Unavailable("offline")

    monkeypatch.setattr(providers, "invoke", offline)
    with pytest.raises(Unavailable):
        s.approve("sample")
    monkeypatch.setattr(providers, "invoke", lambda *args: '{"text":"Here you stand."}')
    s.resume("opening:sample")
    monkeypatch.setattr(providers, "invoke", offline)
    with pytest.raises(Unavailable):
        s.command("sample", Command(key="fight", revision=0, text="fight", target="Iria"))
    second = Store(tmp_path)
    with monkeypatch.context() as patch:
        patch.setattr(persistence, "play", lambda *args: pytest.fail("re-executed turn"))
        patch.setattr(providers, "invoke", lambda *args: '{"text":"The others stand back."}')
        assert second.resume("sample:fight")["revision"] == 1
    assert second.replay("sample") == 1
    assert not s.pending()


def test_scene_review_and_dialogue(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    s = Store(tmp_path)
    count = 0
    prompts: list[str] = []

    def dispatch(route: str, prompt: str) -> str:
        nonlocal count
        assert "Sel insured" not in prompt and "ordered them sunk" not in prompt
        packet = json.loads(prompt[prompt.index("{") :])
        evidence = packet["evidence"]
        if packet["role"] == "Character":
            speech = json.loads(evidence)
            assert "plank" not in speech["reply"]
            if speech["prior"]:
                assert "sailing order" in speech["prior"][-1]
                return json.dumps({"text": "That’s only what people say."})
            assert "pilot" in speech["reply"]
            return json.dumps({"text": "I don’t know the sailing order."})
        if packet["role"] == "Narrator":
            prompts.append(evidence)
            return json.dumps(
                {"text": "You choose to run." if len(prompts) % 2 else "The water ripples."}
            )
        assert packet["role"] == "Critic"
        count += 1
        return json.dumps({"faithful": count == 2, "issue": "Remove unchosen movement."})

    monkeypatch.setattr(providers, "invoke", dispatch)
    s.preview(
        Premise(name="Aster", models={"Narrator": ROUTE, "Critic": ROUTE, "Character": ROUTE}), "review"
    )
    opening = s.approve("review")
    assert "Remove unchosen movement." in prompts[1] and "The water ripples." in str(opening)
    for i, text in enumerate(["Which of those ships was due first?", "Do you believe that?"]):
        turn = s.command(
            "review", Command(key=str(i), mode="Dialogue", target="Iria", text=text, revision=i)
        )
        assert "You choose to run." not in str(turn)
    assert "only what people say" in str(turn)
    s.command("review", Command(key="risk", text="fight", target="Tovan", revision=2))
    assert "resolved-by-engine" in prompts[-1] and '"seed"' not in prompts[-1]
    monkeypatch.setattr(providers, "invoke", lambda *args: pytest.fail("live model during replay"))
    assert s.replay("review") == 3
