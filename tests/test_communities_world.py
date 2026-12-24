import json
from pathlib import Path

import pytest
from operations import complete_activity

from living_world.application.answers import Receipt
from living_world.application.journal import Ledger
from living_world.domain.inference import Unavailable
from living_world.domain.state import DAY, Command, Conflict, H, Invalid, Task, World
from living_world.infrastructure.inference import STANDARD, InferenceRecord
from living_world.research.__main__ import main
from living_world.settings.coast import opening
from living_world.simulation import appeals, clock, decisions, kin, play
from living_world.simulation.decisions import MODEL, Question, Reply, disabled


def response(q: Question) -> Receipt:
    return Receipt(
        role=q.role,
        actor=q.actor,
        sample=InferenceRecord(
            model=STANDARD,
            text='{"choice":1,"words":"I remember."}' if q.role == "speech" else '{"choice":1}',
            input_tokens=7,
            output_tokens=1,
            seconds=0.1,
        ),
    )


def turn(w: World, text: str, kind: str = "action", target: str = "") -> None:
    cmd = play.prepare(w, Command(kind=kind, text=text, target=target))
    play.step(w, cmd, disabled)


def test_replay_controls_parent_and_pause(tmp_path: Path) -> None:
    a = Ledger(tmp_path)
    w = opening(both=False)
    assert len(w.living()) == 30
    a.start("year", w)
    with pytest.raises(Invalid):
        a.start("year", w)
    with pytest.raises(Invalid):
        a.start("", w)
    with pytest.raises(Invalid):
        a.load("missing")
    with pytest.raises(Invalid):
        a.run("year", None)
    rev, final = a.run("year", Command(kind="advance", until=366 * DAY))
    assert rev == 13 and a.replay("year") == rev
    assert final.day == 366 and final.season == "spring"
    a.fork("year", "old", 1)
    assert a.replay("old") == 0 and a.load("old")[1].day == 30
    a.enter("old", "new", visitor="Blue")
    with pytest.raises(Conflict):
        a.run("new", Command(kind="inquiry", text="food"), expected=0)
    with pytest.raises(Invalid):
        a.run("new", Command(kind="action", text="nonsense"))
    assert not a.pending("new")
    a.run("new", Command(kind="say", text="What work?", target="Mira"))
    assert a.replay("new") == 2 and "Blue" not in a.load("year")[1].people
    rows = a.history("new", viewer="Blue")
    assert rows[-1].kind == "reply" and "merchant" in rows[-1].text
    assert all(e.number < rows[-1].number for e in a.history("new", before=rows[-1].number))
    assert not a.history("new", viewer="Nobody")
    with pytest.raises(Invalid):
        a.history("unknown")
    with a.connect() as db:
        db.execute("update frames set hash='bad' where line='new' and rev=2")
    with pytest.raises(Invalid):
        a.load("new")
    with pytest.raises(Invalid):
        a.replay("new")


def test_crash_retry_never_repeats_recorded_reply(tmp_path: Path) -> None:
    calls: list[str] = []
    requests: list[Question] = []

    def offline(q: Question) -> Receipt:
        calls.append(q.key())
        requests.append(q)
        if len(calls) == 2:
            raise Unavailable("lost")
        return response(q)

    a = Ledger(tmp_path, offline)
    w = opening()
    w.local = True
    w.model = MODEL
    a.start("a", w)
    with pytest.raises(Unavailable):
        a.run("a", Command(kind="advance", until=DAY * 3))
    assert a.pending("a") and a.load("a")[0] == 0
    a.pause("a")
    with pytest.raises(Conflict):
        a.run("a", Command(kind="advance", until=DAY))
    rev, w = a.run("a", None)
    assert calls.count(calls[0]) == 1 and calls[1] == calls[2] and w.day == 3
    assert a.usage("a")["calls"] == len(calls) - 1 and Ledger(tmp_path).replay("a") == rev
    prior = len(requests)
    _, entered = a.enter("a", "b", "Ewan")
    assert entered.tasks["Ewan"].verb == "nominate"
    with pytest.raises(Invalid, match="Interrupt"):
        a.run("b", Command(kind="say", text="Who are you?", target="Mira"))
    assert not a.pending("b") and not a.usage("b")["calls"]
    a.run("b", Command(kind="wait", until=entered.tasks["Ewan"].due))
    for kind, text, target in [
        ("say", "Who are you?", "Mira"),
        ("say", "What?", "Mira"),
        ("action", "try something with that stuff", ""),
    ]:
        a.run("b", Command(kind=kind, text=text, target=target))
    assert a.history("b")[-1].kind == "clarification" and a.replay("b") == 5
    branch_requests = requests[prior:]
    assert [q.role for q in branch_requests if q.role != "judgment"] == [
        "speech",
        "speech",
        "interpret",
    ]
    assert a.usage("b")["calls"] == len(branch_requests)
    assert a.usage("b")["input_tokens"] == sum(response(q).sample.input_tokens for q in branch_requests)
    assert a.usage("b")["output_tokens"] == sum(
        response(q).sample.output_tokens for q in branch_requests
    )


def test_invalid_receipts_and_disclosure(tmp_path: Path) -> None:
    q = Question(role="speech", actor="Ada", facts=[], goal="test", options=["yes", "no"])
    assert response(q).answer(q).words
    with pytest.raises(ValueError):
        response(q).answer(q.model_copy(update={"actor": "Bess"}))
    assert q.key() != q.model_copy(update={"legacy": True}).key()
    w = opening()
    with pytest.raises(Unavailable):
        decisions.decide(w, disabled, q)
    w.local = True
    w.model = MODEL

    def bad(q: Question) -> Receipt:
        return response(q.model_copy(update={"actor": "Not me"}))

    a = Ledger(tmp_path, bad)
    a.start("w", w)
    with pytest.raises(Unavailable):
        a.run("w", Command(kind="advance", until=DAY))
    assert a.pending("w")
    secret = w.people["Ada"].protected[0]

    def leak(q: Question) -> Reply:
        assert secret not in q.prompt()
        return Reply(choice=1, words=secret)

    assert secret not in decisions.speech(w, "Ada", "Mira", "hello", leak)
    assert "equals" in decisions.comparison("funds", 4, "cost", 4)
    assert decisions.comparison("funds", 4, "cost", 7).startswith("cost")


def test_time_and_branch_death() -> None:
    w = opening()
    for actor, visitor in [("Nobody", ""), ("", "Ada"), ("Ada", "J"), ("", "")]:
        with pytest.raises(Invalid):
            play.enter(w, actor, visitor)
    play.enter(w, "Jon", "")
    with pytest.raises(Invalid):
        play.enter(w, "Giles", "")
    for t in ["0", "3650d", "10 goats"]:
        with pytest.raises(Invalid):
            play.duration(t)
    assert play.duration("5 weeks") == 35 * DAY
    assert play.prepare(w, Command(kind="wait", text="until morning")).until == 7 * H
    assert play.prepare(w, Command(kind="wait", text="until midnight")).until == DAY
    with pytest.raises(Invalid):
        turn(w, "1h", "advance")
    with pytest.raises(Invalid):
        turn(w, "continue", "wait")
    turn(w, "i intend to find my sister", "direction")
    assert "find my sister" in play.inquiry(w, "my aims")
    turn(w, "I feel upset", "direction")
    with pytest.raises(Invalid):
        turn(w, "Ada is dead", "direction")
    kin.death(w, "Jon", "wounds")
    assert "died" in play.scene(w)
    with pytest.raises(Invalid):
        turn(w, "1h", "wait")
    with pytest.raises(Invalid):
        turn(w, "rest")
    fork = w.model_copy(deep=True)
    turn(w, "end story", "direction")
    assert "closed" in play.scene(w)
    play.enter(fork, "Bess", "")
    assert fork.player == "Bess" and not fork.ended


def test_actions_observation_and_reversible_interrupts() -> None:
    w = opening()
    play.enter(w, "Jon", "")
    assert "plough" in play.inquiry(w, "tools")
    assert "Mira" in play.inquiry(w, "who is here")
    for s in ("price", "know", "food", "health", "learn", "family", "owe", "remember"):
        assert play.inquiry(w, s)
    turn(w, "record my family history")
    assert "my family history" in play.inquiry(w, "remember")
    turn(w, "walk to the Mill then rest 1")
    assert w.people["Jon"].site == "Mill" and w.at > H
    for text in (
        "walk to nowhere",
        "rest 1000",
        "eat 0",
        "give food to Mira then rest",
        "hello",
        "turn back",
        "resume",
        "interrupt",
        "take apart my plough to patch tools",
    ):
        with pytest.raises(Invalid):
            turn(w, text)
    with pytest.raises(Invalid):
        turn(w, "give 1 food Mira", "action", "Ewan")
    with pytest.raises(Invalid, match="Whose tools"):
        turn(w, "I strip my plough to patch Bess's tools")
    assert w.economy.assets["Jon plough"].original > 0
    turn(w, "walk to Square")
    turn(w, "I strip my plough to patch Bess's tools")
    assert w.economy.assets["Jon plough"].original == 0
    turn(w, "walk to Mill")
    assert play.parse(w, "make a simple meal", "", disabled).item == "hearth"
    turn(w, "in 1h, buy 1 food", "order")
    turn(w, "watch for purchase", "watch")
    turn(w, "rest 3")
    assert w.stopping and "interrupt" in play.suggestions(w) and "midway" in play.scene(w)
    turn(w, "interrupt")
    assert "unfinished" in play.scene(w)
    turn(w, "resume")
    assert w.player not in w.tasks and w.player not in w.suspended
    turn(w, "clear", "watch")
    turn(w, "in 10 minutes, buy 1 food", "order")
    approach = w.at
    turn(w, "go to Alderwick")
    assert w.at == approach + 10 * 60 and "Mill to Square" in play.scene(w)
    assert any(e.kind == "missed order" and e.actor == "Jon" for e in w.events)
    assert w.tasks["Jon"].verb == "move" and "Jon" not in w.travel
    turn(w, "until free", "wait")
    assert w.at == approach + 15 * 60 and w.travel["Jon"].origin == "Square"
    assert "road" in play.scene(w) and "turn back" in play.suggestions(w)
    turn(w, "turn back")
    turn(w, "travel Alderwick")
    assert w.people["Jon"].town == "Alderwick"
    clock.travel(w, "Jon", "Greyhaven")
    clock.block(w, "road", 2)
    turn(w, "1d", "wait")
    assert w.travel["Jon"].destination == "Alderwick" and w.travel["Jon"].due - w.at == 6 * H
    while w.travel:
        play.step(w, Command(kind="wait", until=w.travel["Jon"].due), disabled)
    assert w.people["Jon"].town == "Alderwick" and not w.travel
    with pytest.raises(Invalid):
        clock.travel(w, "Jon", "Greyhaven")
    with pytest.raises(Invalid):
        clock.block(w, "fake", 1)
    with pytest.raises(Invalid):
        clock.advance(w, w.at)
    with pytest.raises(Invalid):
        turn(w, "nonsense", "order")
    with pytest.raises(Invalid):
        turn(w, "in 1 minute, strike Mira", "order")
    turn(w, "authorize routines", "order")
    turn(w, "cancel orders", "order")
    assert w.routines and not w.orders
    turn(w, "until accounts", "wait")
    while w.waiting and "levy" not in w.stop_reason and w.day < 14:
        assert w.stopping and w.interrupted_at == w.at
        turn(w, "continue", "wait")
    assert w.stopping and w.waiting and "levy" in w.stop_reason
    w.check()


def test_timed_appeal_is_personal_and_can_expire() -> None:
    w = opening()
    play.enter(w, "Mira", "")
    appeals.open_request(w, "Ewan", "food", 2, "Mira", submit=clock.begin)
    assert "answer 2 food Ewan" in play.suggestions(w)
    assert play.notebook(w)["Open requests"]
    for s in ("answer 2 coins Ewan", "refuse Bess"):
        with pytest.raises(Invalid):
            clock.deliver(w, play.parse(w, s, "", disabled))
    accepted = w.model_copy(deep=True)
    rejected = w.model_copy(deep=True)
    turn(accepted, "answer 1 food Ewan")
    assert accepted.appeals["Ewan"].amount == 1
    turn(accepted, "answer 1 food Ewan")
    assert not accepted.appeals
    turn(rejected, "refuse Ewan")
    turn(rejected, "1 day", "wait")
    assert not rejected.appeals and rejected.counters["unmet"]
    assert accepted.people["Ewan"].bonds["Mira"].trust > rejected.people["Ewan"].bonds["Mira"].trust
    turn(w, "volunteer Ewan")
    turn(w, "19 hours", "wait")
    assert w.counters["unkept word"] == 1
    assert w.tasks["Bess"].verb == "rest"
    with pytest.raises(Invalid, match="listener"):
        turn(w, "request 1 food Bess")
    assert "Mira" not in w.appeals
    while w.at < DAY:
        play.step(w, Command(kind="wait", until=DAY), disabled)
    if w.player in w.tasks:
        turn(w, "until free", "wait")
    assert "Bess" in play.listeners(w)
    turn(w, "request 1 food Bess")
    while w.player in w.tasks:
        turn(w, "until free", "wait")
    assert "Bess" in w.appeals["Mira"].witnesses
    w.people["Bess"].traits["empathy"] = 100
    turn(w, "19h", "wait")
    while "Mira" in w.appeals:
        turn(w, "continue", "wait")
    assert not w.appeals and w.counters["assistance"]
    assert any(
        e.actor == "Bess" and e.kind == "assistance" and e.movement and e.movement.recipient == "Mira"
        for e in w.events
    )
    with pytest.raises(Invalid):
        appeals.open_request(w, "Ewan", "weird", 2, submit=clock.begin)
    with pytest.raises(Invalid):
        appeals.open_request(w, "Ewan", "food", 2, "Giles", submit=clock.begin)
    w.check()


def test_cli(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    def run(*args: str) -> str:
        main(["--home", str(tmp_path), *args])
        return capsys.readouterr().out

    run("init", "--block", "parts", "3")
    run("run", "--days", "31")
    run("fork", "control")
    current = json.loads(run("enter", "mine", "--resident", "Ari"))
    if current["busy_until"]:
        due = current["busy_until"]
        current = json.loads(run("--line", "mine", "turn", "wait", "until free"))
        assert current["seconds"] == due and not current["busy_until"]
    run("--line", "mine", "turn", "action", "record hello")
    assert "hello" in run("--line", "mine", "events", "--viewer", "Ari")
    assert "mine" in run("lines") and json.loads(run("report"))["day"] == 31
    run("pause")
    assert json.loads(run("replay"))["verified"] == 2


def test_personal_speech_over_real_open_events() -> None:
    w = opening()
    play.enter(w, "Hale", "")
    w.local = True
    w.model = MODEL
    from living_world.simulation import politics

    politics.petition(w, "Mira", "road", "Ada")
    politics.petition(w, "Odo", "relief", "Hugh")
    complete_activity(w, "Hale", "visit", "", "Ewan", 1)
    appeals.open_request(w, "Jon", "food", 2, "Mira", submit=clock.begin)
    w.people["Ewan"].protected = ["a private name"]
    [proposal] = w.people["Ewan"].obligations.values()
    assert not proposal.agreed and proposal.meeting.other == "Hale"
    assert proposal.terms.kind == "visit" and proposal.terms.before == 4 * DAY
    reminder = proposal.reminder()
    assert "Hale asked Ewan for a visit." in reminder and "Pending until Year 1, day 5" in reminder
    assert reminder not in decisions.conversation(w, "Ewan", "Bess", "How is work?")

    def answer(q: Question) -> Reply:
        assert "Ewan" in q.prompt() and "Mira" in q.prompt() and "skipper" in q.prompt()
        assert "Odo" not in q.prompt() and "Jon" not in q.prompt()
        assert reminder in q.facts and reminder in q.prompt() and "a private name" not in q.prompt()
        return Reply(choice=1, words="My ship is 8000 feet long.")

    original = w.economy.model_dump()
    line = decisions.speech(w, "Ewan", "Hale", "How is work and the hearing, a private name?", answer)
    assert "8000" not in line and w.economy.model_dump() == original
    facts = decisions.conversation(w, "Ewan", "Hale", "How is your roof? Heard any food prices lately?")
    assert any("roof" in s for s in facts) and any("food" in s for s in facts)
    complete_activity(w, "Hale", "decline", "", "Ewan")
    later = decisions.conversation(w, "Ewan", "Hale", "How is work?")
    assert reminder not in later and not w.people["Ewan"].obligations
    assert any("invitation with Hale" in fact for fact in later)
    w.check()


def test_local_recall_stays_with_witnesses_and_replays(tmp_path: Path) -> None:
    from living_world.domain.ties import remember

    w = opening()
    w.model, w.local = MODEL, True
    appeals.open_request(w, "Jon", "cloth", 8, "Mira", submit=clock.begin)
    appeals.open_request(w, "Hale", "wood", 3, "Ewan", submit=clock.begin)
    with pytest.raises(Invalid, match="received"):
        remember(w, "Ewan", w.appeals["Jon"].source, "inheritance", "Unseen.")
    notice = "Ada succeeded to Vera's estate with 25 coins."
    source = w.emit("Vera", "inheritance", notice, audience=["Ewan"])
    remember(w, "Ewan", source, "inheritance", notice, milestone=True)
    roles = []

    def recorded(q: Question) -> Receipt:
        assert "8 cloth" not in q.prompt() and "coins" not in q.prompt()
        roles.append(q.role)
        return response(q)

    a = Ledger(tmp_path, recorded)
    a.start("news", w)
    a.enter("news", "choice", "Hale")
    for text, phrase in [
        ("What do you do for work?", "skipper"),
        ("What did I ask for?", "3 wood"),
        ("Any news?", "year 1, day 1"),
        ("How do you feel?", "I remember."),
    ]:
        _, after = a.run("choice", Command(kind="say", target="Ewan", text=text))
        assert phrase in after.events[-1].text
    assert roles == ["recall", "recall", "recall", "speech"]
    assert a.replay("choice") == 5
    assert w.appeals["Hale"].amount == 3
    assert len(decisions.recollections(w, "Mira", "Hale", "What did Jon request?")) == 2
    assert not Command.model_validate_json(
        '{"kind":"say","target":"Ewan","text":"Any news?"}'
    ).observed_reply
    assert "below" in decisions.balance(6, 4, 3, "meals")
    assert "exactly" in decisions.balance(7, 4, 3, "meals")
    assert "above" in decisions.balance(8, 4, 3, "meals")


def test_merchant_can_wait_reconsider_and_order_without_player(tmp_path: Path) -> None:
    from living_world.domain import accounts
    from living_world.simulation import plans

    w = opening()
    w.local, w.model = True, decisions.MODEL
    market = "Greyhaven market"
    accounts.consume(w, market, "grain", w.economy.stock[market]["grain"] - 5)
    calls: list[Question] = []

    def choose(q: Question) -> Reply:
        assert q.actor == "Mira" and w.people["Mira"].protected[0] not in q.prompt()
        calls.append(q)
        return Reply(choice=2 if len(calls) == 1 else 1)

    plans.market_review(w, choose, submit=clock.begin)
    plans.market_review(w, choose, submit=clock.begin)
    # Other chairs can observe their own springs during this review.
    [assessment, recommendation] = [
        e for e in w.events if e.actor == "Mira" and e.kind in {"deliberation", "supply decision"}
    ]
    assert len(calls) == 1 and not assessment.audience and not recommendation.audience
    assert recommendation.causes == [assessment.number] and recommendation.changes == {"stock": 5}
    assert assessment.choice == calls[0].options[1]
    assert "grain Greyhaven" not in w.civic.service
    accounts.consume(w, market, "grain", 5)
    plans.market_review(w, choose, submit=clock.begin)
    assert len(calls) == 2 and w.events[-1].kind == "grain order"
    assert w.events[-1].causes == [w.events[-2].number]
    assert w.events[-2].kind == "attempt" and w.events[-3].changes["stock"] == 0
    receipt = w.events[-1].resolution
    assert (
        receipt
        and receipt.operation == "reserve"
        and receipt.elapsed == 0
        and receipt.decision == w.events[-4].number
    )
    plans.market_review(w, disabled, submit=clock.begin)
    w.check()
    a = Ledger(tmp_path, response)
    w = opening()
    a.start("offline", w)
    cmd = Command(kind="advance", until=DAY)
    a.run("offline", cmd)
    assert not a.pending("offline")
    w.local, w.model = True, MODEL
    accounts.consume(w, market, "grain", w.economy.stock[market]["grain"])
    a.start("origin", w)
    a.fork("origin", "review")
    rev, updated = a.run("review", cmd)
    assert updated.model == decisions.MODEL and a.load("origin")[1].model == MODEL
    assert a.replay("review") == rev
    play.enter(w, "Mira", "")
    w.model = decisions.MODEL
    plans.market_review(w, disabled, submit=clock.begin)


def test_speech_keeps_whole_sentences_from_a_capped_reply() -> None:
    w = opening()
    w.local = True
    w.model = MODEL
    raw = "I carry water. " + "a" * 145
    assert len(raw) == 160
    answer = decisions.speech(w, "Ada", "Mira", "Hello", lambda q: Reply(choice=1, words=raw))
    assert answer == "I carry water."
    answer = decisions.speech(w, "Ada", "Mira", "Hello", lambda q: Reply(choice=1, words="a" * 159))
    assert answer == "I would rather keep that to myself."


def test_a_visitor_during_a_donation_waits_for_the_real_end_and_replays_both_actions(
    tmp_path: Path,
) -> None:
    db = Ledger(tmp_path)
    w = opening(both=False)
    n = "Mira"
    coins = w.people[n].coins
    clock.begin(w, Task(actor=n, verb="donate", units=3))
    db.start("busy", w)
    entered, before = db.enter("busy", "visit", visitor="Blue")
    talk = Command(kind="say", text="What work?", target=n)
    with pytest.raises(Invalid, match="participant is unavailable"):
        db.run("visit", talk)
    assert db.load("visit")[0] == entered and not db.pending("visit")
    _, available = db.run("visit", Command(kind="wait", until=before.tasks[n].due))
    assert before.tasks[n].holds == {n: {"coins": 3}} and before.people[n].coins == coins - 3
    [gift] = [e for e in available.events if e.kind == "gift" and e.actor == n]
    assert gift.resolution and gift.resolution.completed and gift.resolution.elapsed == 60
    assert n not in available.tasks and available.people[n].coins == coins - 3
    rev, after = db.run("visit", talk)
    assert "merchant" in after.trail[-1] and db.replay("visit") == rev == entered + 2
    assert n in db.load("busy")[1].tasks
