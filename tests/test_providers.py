import json
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

from living_world import providers
from living_world.campaign import Command, Premise
from living_world.domain import Invalid
from living_world.domain.inference import Unavailable
from living_world.persistence import Conflict, Store
from living_world.providers import Brain, Line

ROUTE = "codex/small/low"
CLIENT = r"""
import os,sys,json
def out(**obj):
    print(json.dumps(obj),flush=True)
if sys.argv[0].endswith('claude'):
    if "auth" in sys.argv:
        out(loggedIn=True, authMethod=os.environ.get("CLAUDE_TEST_AUTH","claude.ai"))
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
    monkeypatch.setenv("CLAUDE_TEST_AUTH", "api_key")
    with pytest.raises(Unavailable, match="Claude needs a subscription"):
        providers.invoke("claude/opus/high", "prompt")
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
    replies: Iterator[object] = iter([atlas, None, cast, politics, {"conflicts": []}])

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
    with pytest.raises(Conflict, match="Resume unfinished work"):
        second.command("sample", Command(key="other", revision=0, text="look"))
    assert [job["id"] for job in second.pending()] == ["sample:fight"]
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


def test_pause_during_response(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    s = Store(tmp_path)
    s.preview(Premise(name="Fern", models={"Narrator": ROUTE}), "case")

    def pause(route: str, prompt: str) -> str:
        s.pause("opening:case", True)
        return '{"text":"You step onto the quay."}'

    monkeypatch.setattr(providers, "invoke", pause)
    with pytest.raises(Unavailable):
        s.approve("case")
    assert s.pending()[0]["completed"] == 1
    monkeypatch.setattr(providers, "invoke", lambda *args: pytest.fail("duplicate call"))
    assert "step onto" in str(Store(tmp_path).resume("opening:case"))


def test_hidden_generation_validation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fixture = json.loads(Path("tests/fixtures/glass-chain.json").read_text())
    s = Store(tmp_path)
    for failure in ("reveal", "households", "contract", "shore", "need_shore"):
        atlas, cast, politics = json.loads(json.dumps(fixture))
        if failure == "reveal":
            atlas["premise"] = politics["mystery"]["truth"]
        elif failure == "households":
            for resident in cast["people"].values():
                resident["household"] = "Everyone"
        elif failure == "contract":
            next(iter(politics["groups"].values()))["vacancy"] = 42
        elif failure == "need_shore":
            atlas["culture"] = {"requires_shore": True}
        else:
            atlas["shores"] = ["Nowhere"]
        from unittest.mock import Mock

        monkeypatch.setattr(
            providers, "invoke", Mock(side_effect=[json.dumps(x) for x in (atlas, cast, politics)])
        )
        with pytest.raises(Invalid):
            s.preview(
                Premise(name="Fern", setting="Custom", premise="Glass", models={"Architect": ROUTE}),
                failure,
            )
        assert not s.pending() and not s.list()


def test_interrupted_winter(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    s = Store(tmp_path)
    s.preview(Premise(name="Nell"), "year")
    s.approve("year")
    s.command("year", Command(text="wait 280 days", revision=0, key="autumn"))
    s.command("year", Command(text="configure", revision=1, key="roles", models={"Faction": ROUTE}))

    def decision(route: str, prompt: str) -> str:
        packet = json.loads(prompt[prompt.index("{") :])
        data = json.loads(packet["evidence"])
        assert "Faction" == packet["role"] and "Sel insured" not in prompt
        if data["day"] >= 309:
            raise Unavailable("Interrupted connection")
        return '{"choice":2}'

    monkeypatch.setattr(providers, "invoke", decision)
    with pytest.raises(Unavailable):
        s.command("year", Command(text="wait 3 months", revision=2, key="winter"))
    assert s.view("year")["revision"] == 2 and s.pending()[0]["completed"] == 12
    restored = Store(tmp_path)

    def next_vote(route: str, prompt: str) -> str:
        data = json.loads(json.loads(prompt[prompt.index("{") :])["evidence"])
        assert data["day"] >= 309
        return '{"choice":1}'

    monkeypatch.setattr(providers, "invoke", next_vote)
    assert restored.resume("year:winter")["revision"] == 3
    monkeypatch.setattr(providers, "invoke", lambda *args: pytest.fail("live replay"))
    assert restored.replay("year") == 3


def test_database_rollback(tmp_path: Path) -> None:
    import sqlite3

    s = Store(tmp_path)
    s.preview(Premise(name="Orla"), "case")
    s.approve("case")
    with s.connect() as db:
        db.execute(
            "CREATE TRIGGER fail BEFORE INSERT ON history BEGIN SELECT RAISE(ABORT, 'test fault'); END"
        )
    with pytest.raises(sqlite3.IntegrityError):
        s.command("case", Command(text="fight", target="Iria", key="turn", revision=0))
    assert s.view("case")["revision"] == 0
    with s.connect() as db:
        db.execute("DROP TRIGGER fail")
    assert Store(tmp_path).resume("case:turn")["revision"] == 1
    assert s.replay("case") == 1


def test_only_one_live_writer_and_pause_survives_reload(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    db = Store(tmp_path)
    db.preview(Premise(name="Nia", models={"Narrator": ROUTE}), "live")
    other = Store(tmp_path)
    started, release = Event(), Event()

    def delayed(route: str, prompt: str) -> str:
        started.set()
        assert release.wait(10)
        return '{"text":"You arrive on foot."}'

    monkeypatch.setattr(providers, "invoke", delayed)
    with ThreadPoolExecutor(1) as pool:
        start = pool.submit(db.approve, "live")
        try:
            assert started.wait(5) and other.pending()[0]["running"]
            other.pause("opening:live", True)
            with pytest.raises(Conflict):
                other.approve("live")
            with pytest.raises(Conflict):
                other.resume("opening:live")
        finally:
            release.set()
        with pytest.raises(Unavailable):
            start.result()
    assert not other.pending()[0]["running"] and other.pending()[0]["paused"]
    monkeypatch.setattr(providers, "invoke", lambda *args: pytest.fail("repeated call"))
    assert other.resume("opening:live")["revision"] == 0
    assert not db.pending() and db.replay("live") == 0


def test_cross_process_progress(tmp_path: Path) -> None:
    import subprocess
    from os import environ

    db = Store(tmp_path)
    db.begin("case:one", "case", "{}")
    code = "from pathlib import Path;from living_world.persistence import Store;print(Store(Path.cwd()).pending()[0]['running'])"

    def active() -> str:
        return subprocess.check_output(
            [sys.executable, "-c", code],
            cwd=tmp_path,
            text=True,
            env={**environ, "PYTHONPATH": str(Path("src").resolve())},
        ).strip()

    with db.writer("case"):
        assert active() == "True"
    assert active() == "False"


def test_narrator_cannot_deliver_mail_or_erase_injury(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = Store(tmp_path)
    lines = iter(
        [
            "You arrive on the quay.",
            "Iria takes the letter.",
            "The courier is on his way.",
            "Warm tar glistens between the stones.",
            "Iria says there is nothing to worry about.",
        ]
    )
    monkeypatch.setattr(providers, "invoke", lambda *args: json.dumps({"text": next(lines)}))
    db.preview(Premise(name="Leon", seed=0, models={"Narrator": ROUTE}), "safe")
    db.approve("safe")
    for i, (command, expected, forbidden) in enumerate(
        [
            ("send Secret", "A courier takes", "Iria takes"),
            ("intercept", "You recall the courier", "on his way"),
            ("fight", "lasting impairment", "Iria takes"),
            ("talk Where do you work?", "Boat Yard", "worry about"),
        ]
    ):
        response = db.command("safe", Command(text=command, target="Iria", revision=i, key=f"t{i}"))
        history = response["history"]
        assert isinstance(history, list)
        line = history[-1]["line"]
        assert expected in line and forbidden not in line
    assert "Warm tar glistens" in str(db.view("safe"))
    assert db.replay("safe") == 4


def test_private_editor_rejects_conflicting_histories(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    atlas, cast, politics = json.loads(Path("tests/fixtures/glass-chain.json").read_text())
    replies = iter([atlas, cast, politics])

    def dispatch(route: str, prompt: str) -> str:
        packet = json.loads(prompt[prompt.index("{") :])
        if "Independently check" in packet["task"]:
            assert politics["mystery"]["truth"] not in packet["evidence"]
            assert "No combustion engines" in packet["evidence"]
            return '{"conflicts":["technology","chronology"]}'
        return json.dumps(next(replies))

    monkeypatch.setattr(providers, "invoke", dispatch)
    db = Store(tmp_path)
    with pytest.raises(Invalid, match="chronology, technology"):
        db.preview(
            Premise(
                name="Lian",
                setting="Custom",
                premise="No combustion engines",
                models={"Architect": ROUTE},
            ),
            "world",
        )
    assert not db.list() and not db.pending()
    with pytest.raises(Invalid):
        db.approve("world")


def test_prose_cannot_reverse_wages_or_repeat_prior_speech(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = Store(tmp_path)
    replies = iter(
        [
            "You arrive at the quay.",
            "“I work at Boat Yard. You can always try a shift there.”",
            "The foreman takes the shells.",
            "Iria says, “I work at Boat Yard.”",
        ]
    )

    def dispatch(route: str, prompt: str) -> str:
        data = json.loads(prompt[prompt.index("{") :])
        frame = json.loads(data["evidence"].split("\nLiterary emphasis:")[0])
        if "You reach" in frame["visible"]:
            assert not frame["context_only_do_not_reenact"] and not frame["contacts"]
            assert "I work at Boat Yard" not in prompt
        return json.dumps({"text": next(replies)})

    monkeypatch.setattr(providers, "invoke", dispatch)
    db.preview(Premise(name="Mio", models={"Narrator": ROUTE}), "quiet")
    db.approve("quiet")
    for rev, action in enumerate(["talk Where do you work?", "work", "go Anchor House"]):
        db.command("quiet", Command(text=action, target="Iria", revision=rev, key=str(rev)))
    turns = db.view("quiet")["history"]
    assert isinstance(turns, list)
    assert "I work at Boat Yard" in turns[1]["line"]
    assert "earn 3 shells" in turns[2]["line"] and "foreman" not in turns[2]["line"]
    assert "You reach Anchor House" in turns[3]["line"] and "Boat Yard" not in turns[3]["line"]
    assert db.replay("quiet") == 3


def test_wait_preserves_time_and_avoids_repetition(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = Store(tmp_path)
    responses = iter(
        [
            "You arrive at Red Quay.",
            "Rain taps the slate roof.",
            "Rain taps the slate roof.",
            "You spend the afternoon working.",
            "Salt marks the waterline.",
            "At 13:46, the local temperature is unavailable.",
        ]
    )

    def speak(route: str, prompt: str) -> str:
        value = next(responses)
        if "2 hours" in prompt:
            assert "Rain taps the slate roof" in prompt
        return json.dumps({"text": value})

    monkeypatch.setattr(providers, "invoke", speak)
    db.preview(Premise(name="Orla", models={"Narrator": ROUTE}), "v")
    db.approve("v")
    for rev, action in enumerate(
        ["wait 1 hour", "wait 2 hours", "wait 1 day", "project Carve a sign", "look"]
    ):
        db.command("v", Command(text=action, revision=rev, key=str(rev)))
    turns = db.view("v")["history"]
    assert isinstance(turns, list)
    assert "Rain taps" in turns[1]["line"]
    assert turns[2]["line"] == "You spend 2 hours at Red Quay."
    assert turns[3]["line"] == "You spend 1 day at Red Quay."
    assert "Carve a sign" in turns[4]["line"]
    assert "unavailable" not in turns[5]["line"]
    assert db.replay("v") == 5


@pytest.mark.parametrize("outcome", ["repaired", "unresolved", "ambiguous"])
def test_bounded_world_correction(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, outcome: str
) -> None:
    from unittest.mock import Mock

    fixture = json.loads(Path("tests/fixtures/glass-chain.json").read_text())
    name = next(iter(fixture[1]["people"]))
    proposed = "Keeps the wind records."
    patch = dict(
        resident="Nobody" if outcome == "ambiguous" else name, field="biography", replacement=proposed
    )
    review = {"conflicts": ["identity"], "corrections": [patch]}
    client = Mock(
        side_effect=[
            json.dumps(row)
            for row in [*fixture, review, review if outcome == "unresolved" else {"conflicts": []}]
        ]
    )
    monkeypatch.setattr(providers, "invoke", client)
    db = Store(tmp_path)
    p = Premise(
        name="Verne",
        setting="Custom",
        premise="A chain of high greenhouses.",
        models={"Architect": ROUTE},
    )
    if outcome == "repaired":
        preview = db.preview(p, "glass")
        assert proposed not in str(preview) and proposed in client.call_args.args[1]
        db.approve("glass")
        from living_world.persistence import unpack

        with db.connect() as conn:
            w = unpack(db.latest(conn, "glass")["world"])
            assert (
                w.people[name].history == proposed and w.mystery.truth == fixture[2]["mystery"]["truth"]
            )
    else:
        with pytest.raises(Invalid):
            db.preview(p, "glass")
        assert not db.pending() and not db.list() and client.call_count <= 5
