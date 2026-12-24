"""Security, continuity and observer isolation for the communities HTTP surfaces."""

from pathlib import Path
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from living_world import browser
from living_world.application.journal import Ledger
from living_world.domain import Check
from living_world.domain.inference import Unavailable
from living_world.domain.state import DAY, Command, Conflict, Event, H, Invalid, Task, World
from living_world.research.browser import inspector
from living_world.settings.coast import opening
from living_world.simulation import clock, play

ORIGIN = {"Origin": "http://testserver"}


def sample_ledger() -> tuple[Mock, World]:
    w = opening()
    w.player = "Bess"
    w.people["Ari"].protected = ["unshareable note"]
    w.emit("Ari", "thought", "secret in another life")
    for i in range(25):
        w.emit(w.player, "memory", f"visible note {i}.")
    w.emit(
        "Bess",
        "contest",
        "A <script> tag.",
        urgent=True,
        causes=[1],
        until=3600,
        check=Check(
            trigger="contest",
            expression="2d6",
            input={"effort": 1},
            seed=42,
            dice=[4, 4],
            total=8,
            result="success",
            delta="You win a prize.",
        ),
    )
    ledger = Mock()
    ledger.load.return_value = (3, w)
    ledger.lines.return_value = ["opening", "private research"]
    ledger.pending.return_value = False
    ledger.running.return_value = False
    ledger.usage.return_value = dict(calls=7, input_tokens=27, output_tokens=6, milliseconds=20)

    def history(
        line: str, *, viewer: str = "", limit: int = 100, before: int | None = None
    ) -> list[Event]:
        return [
            x
            for x in w.events
            if (not viewer or viewer in x.audience) and (before is None or x.number < before)
        ][-limit:]

    ledger.history.side_effect = history
    return ledger, w


def post(c: TestClient, kind: str = "action", text: str = "Wait", **extra: str) -> int:
    return c.post(
        "/", data=dict(kind=kind, text=text, revision="3") | extra, headers=ORIGIN
    ).status_code


def test_visitor_does_not_receive_operator_history() -> None:
    ledger, w = sample_ledger()
    client = TestClient(browser.player(ledger, "opening"))
    assert client.get("/", headers={"host": "outside"}).status_code == 400
    response = client.get("/")
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
    assert "The Living World" in response.text
    assert client.get("/book.css").headers["content-type"].startswith("text/css")
    assert client.get("/book.js").headers["content-type"].startswith("text/javascript")
    assert client.get("/docs").status_code == 404
    assert client.get("/?story=-1").status_code == 404
    assert client.get("/?page=operator").status_code == 404
    assert client.get("/?page=journal&older=-1").status_code == 404
    for path in (
        "",
        "?page=notebook",
        "?page=journal",
        "?page=journal&older=1",
        "?page=branches",
        "?tab=People&line=private+research&person=Ari",
    ):
        page = client.get("/" + path)
        assert page.status_code == 200
        assert "private research" not in page.text
        assert "unshareable note" not in page.text
        assert "secret in another life" not in page.text
        assert "llama.cpp" not in page.text
        assert "<script> tag" not in page.text
    assert all(call.kwargs["viewer"] == w.player for call in ledger.history.call_args_list)
    now = client.get("/?page=journal").text
    assert "&lt;script&gt; tag" in now and "visible note 0." not in now
    assert "Older entries" in now
    assert "resolved-by-engine" in now and "2d6" in now and "seed 42" in now
    earlier = client.get("/?page=journal&older=1").text
    assert "visible note 0." in earlier and "Newer entries" in earlier
    ledger.lines.assert_not_called()


def test_commands_are_routed_once_and_forged_submissions_never_run() -> None:
    ledger, w = sample_ledger()
    client = TestClient(browser.player(ledger, "opening"))
    assert client.post("/", data={"text": "Wait"}).status_code == 403
    assert client.post("/", headers=ORIGIN, json={"text": "Wait"}).status_code == 415
    form = ORIGIN | {"Content-Type": "application/x-www-form-urlencoded"}
    for body, status in [(b"kind=action&kind=action", 409), (b"bad", 409), (b"x" * 49000, 413)]:
        assert client.post("/", headers=form, content=body).status_code == status
    assert post(client, revision="2") == 409
    assert post(client, "advance") == 409
    assert post(client, "say", target="unknown person") == 409
    assert post(client, text="") == 409
    assert post(client, "resume") == 409
    assert post(client, "fork", base="4") == 409
    assert post(client, "fork", text="", base="2") == 409
    assert post(client, "resident", target="Ari") == 409
    assert post(client, "successor", target="Ari") == 409
    ledger.run.assert_not_called()
    assert post(client, "wait", "until morning", target="Ari") == 200
    ledger.run.assert_called_once_with(
        "opening", Command(kind="wait", text="until morning"), expected=3
    )
    client.get("/")
    assert ledger.run.call_count == 1
    listener = play.nearby(w)[0]
    assert post(client, "say", "Good morning", target=listener) == 200
    ledger.run.assert_called_with(
        "opening", Command(kind="say", text="Good morning", target=listener), expected=3
    )
    ledger.pending.return_value = True
    ledger.running.return_value = True
    progress = client.get("/").text
    assert "Turn in progress" in progress and "Resume turn" not in progress
    ledger.running.return_value = False
    assert "Resume turn" in client.get("/").text
    assert post(client, "action") == 409
    assert post(client, "resume") == 200
    ledger.run.assert_called_with("opening", None, expected=3)


@pytest.mark.parametrize(
    "issue", [Conflict("hidden path"), Unavailable("hidden path"), Invalid("Try again.")]
)
def test_failure_preserves_the_draft_without_provider_internals(issue: Exception) -> None:
    ledger, _ = sample_ledger()
    ledger.run.side_effect = issue
    c = TestClient(browser.player(ledger, "opening"))
    res = c.post(
        "/", data={"revision": "3", "kind": "action", "text": "</textarea><img src=x>"}, headers=ORIGIN
    )
    assert res.status_code == 409
    assert "&lt;img src=x&gt;" in res.text and "hidden path" not in res.text
    assert 'role="alert"' in res.text


def test_each_tab_keeps_its_own_branch_and_successor() -> None:
    from sqlite3 import IntegrityError

    ledger, w = sample_ledger()
    client = TestClient(browser.player(ledger, "opening"))
    ledger.fork.side_effect = IntegrityError()
    assert post(client, "fork", "duplicate", base="2") == 409
    ledger.fork.side_effect = None
    assert post(client, "fork", "winter", base="2") == 200
    ledger.fork.assert_called_with("opening", "winter", 2)
    assert "winter" in client.get("/?page=branches").text
    assert post(client, "direction", "I feel ready") == 200
    ledger.run.assert_called_with("opening", Command(kind="direction", text="I feel ready"), expected=3)
    assert (
        client.post(
            "/?story=1", data={"revision": "3", "kind": "watch", "text": "meeting"}, headers=ORIGIN
        ).status_code
        == 200
    )
    ledger.run.assert_called_with("winter", Command(kind="watch", text="meeting"), expected=3)
    w.people[w.player].alive = False
    assert "Continue as resident" in client.get("/").text
    assert post(client, "successor", "new-life", target="Ari") == 200
    ledger.enter.assert_called_once_with("opening", "new-life", actor="Ari", visitor="", rev=3)
    w.ended = True
    assert "Continue as resident" not in client.get("/").text
    assert post(client, "successor", "too-late", target="Ari") == 409


def test_world_entry_has_no_private_backstories() -> None:
    ledger, w = sample_ledger()
    w.player = ""
    c = TestClient(browser.player(ledger, "opening"))
    body = c.get("/").text
    assert "Choose a life" in body and "unshareable note" not in body
    ledger.history.assert_not_called()
    assert post(c, "action") == 409
    assert post(c, "visitor", "visitor-story", target="Kestrel") == 200
    ledger.enter.assert_called_with("opening", "visitor-story", actor="", visitor="Kestrel", rev=3)
    assert post(c, "resident", "resident-story", target="Bess") == 200
    ledger.enter.assert_called_with("opening", "resident-story", actor="Bess", visitor="", rev=3)


def test_research_is_read_only_and_can_follow_causes() -> None:
    ledger, w = sample_ledger()
    c = TestClient(inspector(ledger, "opening"))
    assert c.post("/", data={"kind": "wait"}, headers=ORIGIN).status_code == 405
    assert c.get("/book.js").status_code == 404
    for tab in ("Overview", "Timeline", "People", "Economy", "Institutions", "Usage"):
        res = c.get("/", params={"tab": tab})
        assert res.status_code == 200 and "Private research" in res.text
    assert "unshareable note" in c.get("/?tab=People&person=Ari").text
    assert "Earlier events" in c.get("/?tab=Timeline").text
    assert "secret in another life" in c.get("/?tab=Timeline&before=2").text
    details = c.get(f"/?tab=Timeline&event={w.serial}").text
    assert "Causes" in details and "Event 1" in details and "seed 42" in details
    assert "input tokens" in c.get("/?tab=Usage").text
    assert c.get(f"/?tab=Timeline&event={w.serial + 1}").status_code == 404
    for q in ("tab=missing", "line=unknown", "tab=People&person=unknown", "tab=Timeline&event=90999"):
        assert c.get("/?" + q).status_code == 404


def test_choose_a_life_and_branch_in_a_real_archive(tmp_path: Path) -> None:
    ledger = Ledger(tmp_path)
    root = opening()
    root.emit("Bess", "thought", "I alone remember the day the mast broke.")
    ledger.start("base", root)
    c = TestClient(browser.player(ledger, "base"))

    def submit(story: int, rev: int, kind: str, text: str, **extra: str) -> str:
        res = c.post(
            f"/?story={story}",
            data=dict(kind=kind, revision=str(rev), text=text) | extra,
            headers=ORIGIN,
        )
        assert res.status_code == 200
        return res.text

    assert "Kestrel" in submit(0, 0, "visitor", "stranger", target="Kestrel")
    assert "mast broke" not in c.get("/?story=1&page=journal").text
    assert 'name="base" min="1"' in c.get("/?story=1&page=branches").text
    greeting = submit(1, 1, "say", "Mind if I join you?", target="Bess")
    assert "Mind if I join you?" in greeting and "Bess says" in greeting
    assert "food" in submit(1, 2, "inquiry", "What do I carry?")
    assert post(c, "resident", "stale", target="Bess") == 409
    assert "Bess" in submit(0, 0, "resident", "local", target="Bess")
    assert "mast broke" in c.get("/?story=2&page=journal").text
    assert "Mind if I join you?" not in c.get("/?story=2&page=journal").text
    assert "untraveled" in submit(1, 3, "fork", "untraveled", base="1")
    assert 'name="base" min="0"' in c.get("/?story=3&page=branches").text
    assert "Mind if I join you?" not in c.get("/?story=3&page=journal").text
    assert "Alderwick" in submit(3, 0, "action", "travel Alderwick")
    assert ledger.load("stranger")[1].people["Kestrel"].town == "Greyhaven"
    assert ledger.replay("stranger") == 3 and ledger.replay("untraveled") == 1
    assert ledger.load("base")[0] == 0 and "Kestrel" not in ledger.load("base")[1].people


def test_absence_stops_observation_and_unfinished_world_stops_entry() -> None:
    ledger, w = sample_ledger()
    c = TestClient(browser.player(ledger, "opening"))
    name = w.player
    w.weather[w.people[name].town] = "unseen weather"
    w.people[name].away = True
    body = c.get("/").text
    assert "Beyond the region" in body and "unseen weather" not in body
    w.people[name].away = False
    clock.travel(w, name, "Alderwick")
    travel = c.get("/").text
    assert "On the road" in travel and "unseen weather" not in travel
    w.serial = 100
    assert c.get("/?page=journal&older=2").status_code == 404
    w.player = ""
    ledger.pending.return_value = True
    pending = c.get("/").text
    assert "World in progress" in pending and "Begin story" not in pending
    assert post(c, "visitor", "test", target="Kestrel") == 409
    ledger.enter.assert_not_called()


def test_paused_speech_never_retries_on_read_or_substitutes_a_policy(tmp_path: Path) -> None:
    from living_world.application.answers import Receipt
    from living_world.simulation.decisions import MODEL, Question

    attempts: list[str] = []

    def unavailable(question: Question) -> Receipt:
        attempts.append(question.key())
        raise Unavailable("Do not show provider diagnostics.")

    ledger = Ledger(tmp_path, provider=unavailable)
    w = opening()
    w.local = True
    w.model = MODEL
    ledger.start("base", w)
    ledger.enter("base", "visit", visitor="Kestrel")
    c = TestClient(browser.player(ledger, "visit"))
    result = c.post(
        "/", data=dict(kind="say", text="How are you?", target="Bess", revision="1"), headers=ORIGIN
    )
    assert result.status_code == 409 and "provider diagnostics" not in result.text
    assert ledger.pending("visit") and len(attempts) == 1
    assert "Resume turn" in c.get("/").text
    assert "How are you?" not in c.get("/?page=journal").text
    assert post(c, "action", "eat", revision="1") == 409 and len(attempts) == 1
    assert post(c, "resume", "", revision="1") == 409
    assert len(attempts) == 2 and attempts[0] == attempts[1]
    assert ledger.load("visit")[0] == 1 and ledger.pending("visit")


def test_enter_a_prior_month_without_rewriting_it(tmp_path: Path) -> None:

    a = Ledger(tmp_path)
    a.start("coast", opening())
    a.run("coast", Command(kind="advance", until=DAY * 61))
    client = TestClient(browser.player(a, "coast"))
    result = client.get("/?day=41")
    assert "Choose a different date" in result.text and 'name="base" value="1"' in result.text
    assert client.get("/?day=70").status_code == 404
    assert 'name="day" value="41"' in result.text
    assert post(client, "visitor", "past", target="Swift", base="1", day="41") == 200
    assert a.load("past")[1].day == 41 and a.load("coast")[1].day == 61 and a.replay("past") == 2
    assert post(client, "visitor", "future", target="Swift", base="4") == 409


def test_private_loss_view_separates_recent_evidence_and_direct_causes() -> None:
    ledger, w = sample_ledger()
    w.emit("Ari", "thirst risk", "Last season's warning.")
    w.at += 31 * DAY
    risk = w.emit("Ari", "starvation risk", "Food is running low.")
    w.emit("Ari", "shortage causes", "Two missed.", changes={"missed": 2, "no fuel": 1}, audience=[])
    w.emit("Ari", "decision", "Private purchase option.", audience=[])
    assert w.people["Ari"].town == w.people["Maud"].town != w.people["Bess"].town
    w.emit("Maud", "refusal", "No water to spare.", audience=["Ari", "Maud"])
    w.emit("Bess", "refusal", "Distant refusal.", audience=["Ari", "Bess"])
    w.emit("Bess", "grain order", "Reserve grain here.", town=w.people["Ari"].town)
    w.emit("Bess", "grain order", "Distant order.", town="elsewhere")
    w.emit("Bess", "decision", "Someone else's deliberation.", audience=[])
    loss = w.emit("Ari", "death", "Ari died of deprivation.", causes=[risk])
    w.emit("Bess", "grain order", "Posthumous rescue.", town=w.people["Ari"].town)
    client = TestClient(inspector(ledger, "opening"))
    url = f"/?tab=Timeline&event={loss}"
    page = client.get(url).text
    causes, window = page.split("Before the death")
    assert f"Event {risk}" in causes and "Reserve grain" not in causes
    for included in (
        "Food is running low",
        "no fuel",
        "Private purchase",
        "No water to spare",
        "Reserve grain here",
    ):
        assert included in window
    for excluded in (
        "Last season",
        "Distant order",
        "Distant refusal",
        "Someone else",
        "Posthumous rescue",
    ):
        assert excluded not in window
    assert "Partial window" not in window
    play_page = TestClient(browser.player(ledger, "opening")).get(url).text
    assert "Private purchase option" not in play_page and "Before the death" not in play_page


def test_immediate_next_steps_do_not_hide_the_result_or_disclose_other_peoples_work() -> None:
    db, w = sample_ledger()
    w.stopping = 0  # Acknowledge the fixture's opening alert.
    for n in ["Bess", "Ari"]:
        clock.begin(w, Task(actor=n, verb="work", item="gather", work_for="private"))
    clock.advance(w, 2 * H)
    w.emit("Bess", "thought", "I am ready to do something else.")
    w.emit("Bess", "thought", "I am still here.")
    w.emit("Ari", "thought", "My confidential notes.")
    visible = browser._scene(db, "opening", w, 0, 3, {})
    assert "Bess spent 2 hours" in visible and "I am still here." in visible
    assert "Ari spent" not in visible and "confidential notes" not in visible
    clock.advance(w, w.at + 1)
    assert "Bess spent" not in browser._scene(db, "opening", w, 0, 3, {})


def test_a_crowded_noticeboard_does_not_displace_later_choices() -> None:
    _, w = sample_ledger()
    w.stopping = 0
    w.people["Bess"].hunger = 2
    w.people["Bess"].thirst = 1
    choices = play.suggestions(w)
    assert len(choices) > 5
    body = browser._aside(w, 0)
    first, remaining = body.split('<details class="more-actions">')
    assert first.count('class="choice"') == 5 and "<summary>More things to try</summary>" in remaining
    for command in choices[5:]:
        assert f'data-act="{command}"' in remaining
