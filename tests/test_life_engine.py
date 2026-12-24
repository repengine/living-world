"""The same clock owns hands-off time, human input, interruptions and restored jobs."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from living_world.domain import DAY, Invalid, digest
from living_world.domain.inference import Unavailable
from living_world.infrastructure.inference import InferenceRecord, Local
from living_world.societies.life import activities, play
from living_world.societies.life.contracts import Intention, Opportunity, Reply, parse_reply
from living_world.societies.life.engine import Clock, order, resolve
from living_world.societies.life.journal import Ledger, forbid
from living_world.societies.life.report import compare, repetition, report
from living_world.societies.life.routing import REMOTE, Answer, Job, decision, job, provider
from living_world.societies.life.world import World, opening
from living_world.societies.minds import Task
from living_world.societies.model import Command, Proposal
from living_world.societies.region.state import H
from living_world.societies.reports import journal


def private(t: Task) -> Answer:
    assert isinstance(t, Job)
    reply = Reply(choice=1, words="Good morning." if t.spoken[0] else "", reason="It suits me")
    return t.decide(reply.model_dump_json())


def routed() -> World:
    w = opening()
    w.routes = dict.fromkeys(["Character", "Reflection"], Local().identity)
    return w


def test_frozen_serial_parallel_sparse_resume(tmp_path: Path) -> None:
    db = Ledger(tmp_path)
    w = routed()
    calls = []

    def fail_once(t: Task) -> Answer:
        calls.append(t.actor)
        if len(calls) == 2:
            raise Unavailable("interrupted")
        return private(t)

    db.start("serial", w)
    db.start("parallel", w)
    cmd = Command(kind="advance", until=DAY)
    with pytest.raises(Unavailable):
        db.run("serial", cmd, ask=fail_once, workers=1)
    saved = calls[0]
    calls.clear()

    def resume(t: Task) -> Proposal:
        calls.append(t.actor)
        return private(t)

    rev, x = db.run("serial", ask=resume, workers=1)
    _, y = db.run("parallel", cmd, ask=private, workers=4)
    assert digest(x) == digest(y)
    events, answers = journal(db, "serial", rev)
    assert len(answers) == len(calls) + 1 and saved in {r["actor"] for r in answers}
    assert db.replay("parallel") == rev == db.replay("serial")
    assert db.load("parallel", rev - 1)[1].at == 18 * H
    assert report(db, "serial")["seconds"] == DAY
    assert compare(db, "serial", "parallel")["control"]
    assert any(e.kind == "reply" for e in events)
    assert all(not e.audience for e in events if e.kind == "decision")
    db.fork("serial", "short", 0)
    with pytest.raises(Invalid):
        compare(db, "serial", "short")


def test_scope_provenance_and_provider_guard() -> None:
    w = routed()
    w.people["Ewan"].private = "unheard confidence"
    a = Opportunity(kind="ask", target="Ewan", owner="social")
    t = job(w, "Bess", "contact", [a])
    assert "unheard confidence" not in t.prompt()
    with pytest.raises(Invalid):
        decision(w, "Bess", a, None)
    with pytest.raises(ValidationError):
        parse_reply('{"choice":1,"reason":"!","words":","}', [True])
    with pytest.raises(ValidationError):
        t.decide('{"choice":2,"reason":"Valid","words":"No"}')

    class LocalStub(Local):
        count = 0

        def __call__(self, prompt: str, schema: dict[str, object], seed: int) -> InferenceRecord:
            self.count += 1
            return InferenceRecord(
                model="fixture",
                input_tokens=10,
                output_tokens=3,
                seconds=1,
                text="invalid"
                if self.count == 1
                else '{"choice":1,"reason":"Curious","words":"Hello."}',
            )

    local = LocalStub()
    answer = provider(local)(t)
    assert isinstance(answer, Answer) and len(answer.samples) == 2
    assert t.parse(answer.model_dump_json()) == answer
    with pytest.raises(Invalid, match="differs"):
        t.parse(answer.model_copy(update={"speech": "Something else."}).model_dump_json())
    with pytest.raises(Invalid, match="replace"):
        t.parse(answer.model_copy(update={"samples": answer.samples[1:] * 2}).model_dump_json())
    with pytest.raises(Invalid):
        t.parse(answer.model_copy(update={"give": 5}).model_dump_json())
    w.routes["Adjudicator"] = REMOTE
    w.people["Bess"].hunger = 10
    remote = job(w, "Bess", "novel", [Opportunity(kind="experiment")])
    with pytest.raises(Unavailable):
        provider(local)(remote)
    assert provider(local, private)(remote).model_dump()["intent"] == "1"
    assert repetition([("A", "Time for a walk?"), ("A", "Time for a walk.")])["repeated"] == 1


def test_continue_does_not_restart_the_crew() -> None:
    w = opening()
    Clock(w, forbid).advance(9 * H)
    before = w.activities["Ruan"].model_copy()
    x = w.model_copy(deep=True)
    activities.begin(w, "Ruan", Intention(kind="work", site=w.people["Ruan"].shift), "people")
    assert before == w.activities["Ruan"]
    for state in (w, x):
        Clock(state, forbid).advance(14 * H)
    for n in ("Ruan", "Kit", "Ewan"):
        assert (w.people[n].coins, w.people[n].last_meal, w.people[n].food) == (
            x.people[n].coins,
            x.people[n].last_meal,
            x.people[n].food,
        )
    assert w.stock == x.stock


def test_physical_claims_and_exclusive_repair() -> None:
    w = opening()
    offer = Opportunity(kind="repair", site="Yard", item="slip", owner="material")
    claims = {"Bran": offer, "Bess": offer}
    assert order(w.model_copy(deep=True), claims) == order(w, dict(reversed(list(claims.items()))))
    activities.begin(w, "Bess", offer, "material")
    with pytest.raises(Invalid):
        activities.begin(w, "Bran", offer, "material")
    activities.interrupt(w, "Bess")
    assert not w.reservations
    activities.begin(w, "Bran", offer, "material")
    Clock(w, forbid).advance(2 * H)
    assert not w.reservations
    with pytest.raises(Invalid):
        resolve(w, "Bran", Intention(kind="travel", site="nowhere"), "people")


def test_player_absence_and_mortality(tmp_path: Path) -> None:
    db = Ledger(tmp_path)
    db.start("origin", opening())
    db.enter("origin", "native", actor="Ruan")
    with pytest.raises(Invalid, match="unique"):
        db.enter("origin", "visitor", visitor="ada")
    db.enter("origin", "visitor", visitor="June")
    with pytest.raises(Invalid):
        db.enter("native", "another", actor="Ruan")
    with pytest.raises(Invalid):
        db.enter("origin", "ghost", actor="Nobody")
    db.run("visitor", Command(kind="action", text="authorize routines"))
    _, w = db.run("visitor", Command(kind="wait", until=DAY))
    assert w.people["June"].alive and not w.lives["June"].household
    assert db.replay("visitor") == 6
    warning, at_risk = db.run("native", Command(kind="wait", until=6 * DAY))
    assert at_risk.people["Ruan"].alive and "risks death" in play.scene(at_risk)
    db.fork("native", "protected", warning)
    db.run("protected", Command(kind="action", text="authorize routines"))
    _, protected = db.run("protected", Command(kind="wait", until=6 * DAY))
    assert protected.people["Ruan"].alive and protected.at == 6 * DAY
    _, w = db.run("native", Command(kind="wait", until=6 * DAY))
    assert not w.people["Ruan"].alive and w.at < 6 * DAY
    assert "Ruan" in w.material.estates
    _, successor = db.enter("native", "other", actor="Bess")
    assert successor.player == "Bess"
    db.run("native", Command(kind="direction", text="end story"))
    assert db.load("native")[1].ended
    assert db.replay("native") and db.replay("other")
    assert not db.load("origin")[1].player


def test_new_activity_and_manual_history() -> None:
    w = opening()
    c = Clock(w, forbid)
    c.step(Command(kind="enter", text="Kestrel"))
    n = w.player

    def act(text: str) -> None:
        c.step(Command(kind="action", text=text))

    for words in ("inventory", "schedule", "remember", "location"):
        c.step(Command(kind="inquiry", text=words))
        assert c.events[0].kind == "inquiry" and not w.at
    for text in ("I feel lonely", "I intend to learn a trade"):
        c.step(Command(kind="direction", text=text))
    assert w.people[n].plan == "learn a trade"
    with pytest.raises(Invalid):
        c.step(Command(kind="direction", text="I was the mayor yesterday"))
    act("I enter a storytelling contest")
    act("continue")
    act("interrupt")
    act("resume")
    c.step(Command(kind="wait", until=H))
    assert any(e.check for e in c.events)
    act("sketch a gull")
    c.step(Command(kind="wait", until=2 * H))
    act("Record harbour: the gulls fly low")
    c.step(Command(kind="wait", until=3 * H))
    assert w.pages[-1].claim == "the gulls fly low"
    act("walk to Fair")
    assert "on the way" in play.scene(w)
    c.step(Command(kind="wait", until=10 * H))
    assert w.people[n].place == "Fair"
    for text in (
        "walk to Atlantis",
        "eat for 2 hours",
        "choose 999",
        "resume",
        "interrupt",
        "move the moon",
    ):
        with pytest.raises(Invalid):
            act(text)
    act("rest for 3 hours")
    c.step(Command(kind="direction", text="I abandon my task"))
    assert n not in w.activities


def test_private_speaker_projection_and_player_contact() -> None:
    w = routed()
    c = Clock(w, private)
    c.step(Command(kind="enter", actor="Kit"))
    n = "Ewan"
    w.people[n].private = "secret account"
    w.minds[n].interpretations.append("unshared suspicion")
    t = job(w, n, "ask", [Opportunity(kind="ask", target="Kit", owner="social")])
    assert "secret account" not in t.prompt() and "unshared suspicion" not in t.prompt()
    assert "secret account" in job(w, n, "rest", [Opportunity(kind="rest")]).prompt()
    c.step(Command(kind="say", target=n, text="What can you teach me?"))
    assert any(e.kind == "reply" and e.actor == n for e in c.events)
    assert w.consulted[n] == 0
    assert "Kit" not in w.consulted
    c.step(Command(kind="action", target=n, text="invite Ewan to Boats in 4 hours"))
    assert any(e.kind == "propose" for e in c.events)
    with pytest.raises(Invalid):
        c.step(Command(kind="action", target=n, text="invite Iona to Boats in 4 hours"))
    with pytest.raises(Invalid):
        c.step(Command(kind="delay"))
    c.step(Command(kind="action", text="read the log"))
    c.step(Command(kind="action", text="cancel"))
    w.people["Kit"].alive = False
    assert not play.menu(w)
    assert "died" in play.scene(w)
    with pytest.raises(Invalid):
        c.step(Command(kind="action", text="work"))
    with pytest.raises(Invalid):
        c.step(Command(kind="direction", text="I feel angry"))
    c.step(Command(kind="direction", text="end story"))
    assert "ended" in play.scene(w)
    with pytest.raises(Invalid):
        c.step(Command(kind="inquiry", text="inventory"))


def test_player_offers_and_access_to_contact_history() -> None:
    w = routed()
    c = Clock(w, private)
    c.step(Command(kind="enter", actor="Kit"))
    assert "Lark cottage" in play.inquiry(w, "places")
    assert "Slip house" not in play.inquiry(w, "places")
    assert "fish" in play.inquiry(w, "skills")
    assert "Ewan" in play.inquiry(w, "contacts")
    for text in (
        "offer 1 food for 2 coins in 3 hours: Would supper help?",
        "offer loan 2 coins in 3 hours: Could this see you through?",
        "offer lesson fish in 3 hours: Shall I teach you to splice a line?",
    ):
        a, owner = play.direct(w, text, "Ewan")
        assert owner == "social" and a.kind == "propose" and a.due == 3 * H
        assert a.text.endswith("?") and a.target == "Ewan"
    for terms in (
        "1 loan for 0 coins",
        "loan 99 coins",
        "0 food for 2 coins",
        "lesson moonlight",
        "nothing",
    ):
        with pytest.raises(Invalid):
            play.direct(w, f"offer {terms} in 2 hours: Would that work?", "Ewan")
    with pytest.raises(Invalid):
        play.direct(w, "offer food", "Ewan")
    c.step(
        Command(
            kind="action", target="Ewan", text="offer 1 food for 2 coins in 3 hours: Would supper help?"
        )
    )
    assert any(e.kind == "propose" and "trade food" in e.text for e in c.events)
    assert w.people["Kit"].food == 5 and w.people["Kit"].coins == 17
    assert "Kit" not in w.consulted


def test_preserve_evidence_prompt_on_replay(tmp_path: Path) -> None:
    db = Ledger(tmp_path)
    legacy = routed()
    upgraded = routed()
    upgraded.routes = dict.fromkeys(["Character", "Reflection"], Local(evidence=True).identity)
    opts = [Opportunity(kind="ask", target="Kit")]
    first = job(legacy, "Ewan", "talk", opts)
    later = job(upgraded, "Ewan", "talk", opts)
    assert first.view == later.view and first.spoken == later.spoken
    assert first.prompt() != later.prompt() and "First give reason" in later.prompt()
    with pytest.raises(Unavailable):
        provider(Local())(later)
    db.start("evidence", upgraded)
    cmd = Command(kind="advance", until=DAY)
    rev, _ = db.run("evidence", cmd, ask=private)
    assert db.replay("evidence") == rev


def test_response_protocol_follows_received_words() -> None:
    from living_world.infrastructure.inference import CHOICE_FIRST, EVIDENCE_FIRST
    from living_world.societies.life import social

    w = routed()
    local = Local(adaptive=True)
    w.routes = dict.fromkeys(["Character", "Reflection"], local.identity)
    assert Local.restore(8698, local.identity).identity == local.identity
    opts = [Opportunity(kind="rest", familiar=True)]
    assert job(w, "Kit", "(untrusted)", opts).format_spec == EVIDENCE_FIRST
    social.speak(w, "Kit", Intention(kind="ask", target="Ewan", text="Could you spare an hour?"))
    assert job(w, "Ewan", "reply", opts).format_spec == CHOICE_FIRST
    assert job(w, "Kit", "wait", opts).format_spec == EVIDENCE_FIRST
    social.speak(w, "Ewan", Intention(kind="reply", target="Kit", text="I can come this morning."))
    assert job(w, "Kit", "follow", opts).format_spec == CHOICE_FIRST
    w.at = H
    w.consulted["Kit"] = H
    assert job(w, "Kit", "rest", opts).format_spec == EVIDENCE_FIRST
    social.speak(w, "Ewan", Intention(kind="letter", target="Kit", text="I left my nets at the boat."))
    assert job(w, "Kit", "rest", opts).format_spec == EVIDENCE_FIRST


def test_invitation_terms_show_roles_and_relative_time() -> None:
    from living_world.societies.life import social
    from living_world.societies.life.routing import describe_for

    w = routed()
    offer = Intention(
        kind="propose", item="lesson fish", target="Ewan", text="Join me?", site="Boats", due=H * 3
    )
    assert "Kit teaches Ewan fish, today" in describe_for(w, "Kit", offer)
    social.speak(w, "Kit", offer)
    counter = next(a for a in social.options(w, "Ewan") if a.kind == "counter")
    assert "Kit teaches Ewan fish, tomorrow" in describe_for(w, "Ewan", counter)
    counter.text = "Can we wait until tomorrow?"
    social.speak(w, "Ewan", counter)
    opts = social.options(w, "Kit")
    assert not any(x.kind == "counter" for x in opts)
    assert "Kit teaches Ewan fish, tomorrow" in describe_for(
        w, "Kit", next(x for x in opts if x.kind == "accept")
    )
    assert "Kit sells Ewan" in describe_for(w, "Kit", offer.model_copy(update={"item": "trade food"}))
    assert "Kit lends Ewan" in describe_for(w, "Kit", offer.model_copy(update={"item": "loan"}))
    w.config.edition = 4
    assert any(x.kind == "counter" for x in social.options(w, "Kit"))


def test_comparison_ignores_journal_positions_but_keeps_skill_and_trust() -> None:
    from living_world.societies.life.material_types import Competence
    from living_world.societies.life.report import personal_state
    from living_world.societies.life.social import Bond

    w = opening()
    n = "Fara"
    w.social.bonds.setdefault(n, {})["Anya"] = Bond(trust=2, last=123)
    skill = next(iter(w.material.skills[n].values()))
    skill.techniques["demonstration"] = 42
    before = personal_state(w, n)
    w.lives[n].plans[0].origin += 1
    w.social.bonds[n]["Anya"].last += 1
    skill.last_feedback += 1
    skill.techniques["demonstration"] += 1
    assert before == personal_state(w, n)
    skill.techniques["lesson"] = 88
    w.social.bonds[n]["Anya"].trust += 1
    after = personal_state(w, n)
    assert before["relationships"] != after["relationships"]
    assert before["skill"] != after["skill"]
    assert before["goals"] == after["goals"]
    w.material.skills[n]["new trade"] = Competence(familiarity=3)
    assert before["rank"] == personal_state(w, n)["rank"]
    w.material.skills[n]["new trade"].familiarity = 20
    assert before["rank"] != personal_state(w, n)["rank"]


def test_entrusted_phrases_cannot_escape_through_private_reasoning(tmp_path: Path) -> None:
    from living_world.societies.life import knowledge

    db = Ledger(tmp_path)
    w = routed()
    assert "confidences" not in w.model_dump()
    db.start("plain", w)
    db.enter("plain", "player", actor="Kit")
    cmd = Command(kind="action", text="confide Cold tide", target="Ewan")
    rev, w = db.run("player", cmd, ask=private)
    assert db.replay("player") == rev
    assert "Cold tide" in knowledge.context(w, "Ewan")
    assert "Cold tide" not in knowledge.context(w, "Bess")
    assert not any(a.kind == "write" for a in knowledge.options(w, "Ewan"))
    assert db.load("player")[1].confidences == w.confidences
    assert "Cold tide" in job(w, "Ewan", "review", [Opportunity(kind="rest")]).prompt()
    for kind in ["reply", "letter", "write"]:
        opt = Opportunity(kind=kind, target="Kit")
        task = job(w, "Ewan", "Cold-tide?", [opt])
        assert "confidential" in task.prompt() and "cold" not in task.prompt().lower()
        with pytest.raises(Invalid, match="confidence"):
            decision(
                w,
                "Ewan",
                opt,
                Answer(intent="1", motive="A question", speech="The label is COLD_TIDE!"),
            )
    w.beliefs["Ewan"].clear()
    assert knowledge.withhold(w, "Ewan", "cold tide") == "[withheld]"
    assert knowledge.withhold(w, "Ewan", "cold tides") == "cold tides"
    with pytest.raises(Invalid):
        play.direct(w, "confide " + "x" * 65, "Ewan")
    with pytest.raises(Invalid):
        knowledge.learn(w, "Kit", "label", "plain", "Kit", "seen", w.serial, 80, protected="missing")
