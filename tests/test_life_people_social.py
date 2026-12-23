"""D16–17. Explicit private contributions and the appointments they create."""

import pytest

from living_world.domain import DAY, Invalid
from living_world.societies.life import activities, assets, people, social
from living_world.societies.life.contracts import Intention
from living_world.societies.life.world import World, opening
from living_world.societies.region.state import H


def _choose(w: World, n: str, kind: str, words: str = "Yes.") -> Intention:
    option = next(x for x in social.options(w, n) if x.kind == kind)
    a = Intention.model_validate(option.model_dump(include=set(Intention.model_fields)))
    a.text = words
    if kind != "meet":
        people.considered(w, n, a)
        people.apply(w, n, a)
    return a


def _offer(w: World, topic: str = "song", site: str = "Lark cottage", due: int = 3 * H) -> None:
    people.apply(
        w,
        "Ewan",
        Intention(
            kind="propose",
            target="Iona",
            site=site,
            due=due,
            item=topic,
            price=1,
            text="Tomorrow?",
            reason="I'm short of money.",
        ),
    )


def _keep(w: World) -> None:
    a = w.social.agreements[0]
    w.at = a.terms.due - H
    for n in ("Ewan", "Iona"):
        activities.begin(w, n, _choose(w, n, "meet"), "people")
    w.at = a.terms.due + a.terms.hours * H
    activities.arrive(w)
    activities.finish(w)
    social.tick(w)


def test_listener_must_be_present_private_and_free_to_ignore() -> None:
    w = opening()
    ask = Intention(
        kind="ask", text="What did you see?", reason="I worry about the tide.", target="Iona"
    )
    activities.begin(w, "Iona", Intention(kind="sleep"), "people")
    before = w.model_dump_json()
    with pytest.raises(Invalid):
        people.apply(w, "Ewan", ask)
    assert w.model_dump_json() == before
    activities.interrupt(w, "Iona", True)
    people.apply(w, "Ewan", ask)
    t = w.social.turns[-1]
    assert t.delivered == t.event and not t.action.reason
    assert ask.text in people.context(w, "Iona") and ask.reason not in people.context(w, "Iona")
    assert ask.text not in people.context(w, "Kit")
    assert "ask" in people.attention(w, "Iona")
    with pytest.raises(Invalid):
        people.apply(w, "Ewan", ask)
    with pytest.raises(Invalid):
        people.apply(w, "Kit", Intention(kind="reply", target="Ewan", text="I was there."))
    with pytest.raises(Invalid):
        people.apply(w, "Iona", Intention(kind="accept", target="Ewan", text="Yes."))
    people.considered(w, "Iona", Intention(kind="rest", reason="No energy to talk."))
    assert t.considered and t.status == "open" and not social.inbox(w, "Iona")
    assert not people.attention(w, "Iona")
    w.at = 2 * H
    social.tick(w)
    assert t.status == "expired" and t.resolved and len(w.social.turns) == 1


def test_testimony_is_not_truth_and_speech_ends() -> None:
    w = opening()
    people.apply(
        w, "Ewan", Intention(kind="ask", target="Iona", item="boats", text="Were the boats lost?")
    )
    truth = w.facts.copy()
    _choose(w, "Iona", "reply", "Not a boat left afloat.")
    assert w.facts == truth
    assert w.beliefs["Ewan"][-1].about == "boats"
    assert w.beliefs["Ewan"][-1].via == "heard" and not w.beliefs["Kit"]
    assert not social.inbox(w, "Ewan") and not social.inbox(w, "Iona")
    assert all(x.target != "Iona" for x in social.options(w, "Ewan"))
    with pytest.raises(Invalid):
        people.apply(w, "Iona", Intention(kind="ask", target="Iona", text="Never."))
    w.at = 4 * DAY
    social.tick(w)
    assert not w.social.turns and w.beliefs["Ewan"][-1].claim == "Not a boat left afloat."


def test_no_letter_telepathy_or_unearned_correspondents() -> None:
    w = opening()
    w.at = 17 * H
    _choose(w, "Kit", "letter", "Would you have room in your workshop?")
    assert w.lives["Kit"].plans[0].stage == "asked"
    assert "workshop" not in people.context(w, "Bess")
    w.at += H
    social.tick(w)
    assert "workshop" in people.context(w, "Bess")
    assert w.beliefs["Bess"][-1].source == "Kit" and not social.inbox(w, "Bess")
    with pytest.raises(Invalid):
        people.apply(w, "Kit", Intention(kind="letter", target="Maud", text="I live here."))
    people.apply(w, "Ewan", Intention(kind="letter", target="Maud", text="It's calm at sea."))
    t = w.social.turns[-1]
    assert t.delivery - w.at == w.config.road_journey
    w.at = t.delivery
    w.literacy["Maud"] = []
    social.tick(w)
    assert t.status == "undelivered" and not w.beliefs["Maud"]


@pytest.mark.parametrize("end", ["decline", "close"])
def test_warm_words_alone_do_not_create_consent(end: str) -> None:
    w = opening()
    _offer(w)
    _choose(w, "Iona", end, "I'll think about it.")
    assert not w.social.agreements and not social.inbox(w, "Ewan")
    assert w.social.turns[0].status == end


def test_counter_changes_time_without_reversing_roles_or_transferring_early() -> None:
    w = opening()
    before = w.people["Ewan"].food, w.people["Iona"].coins
    _offer(w, "trade food")
    t = w.social.turns[0]
    with pytest.raises(Invalid):
        people.apply(
            w,
            "Iona",
            Intention(
                kind="accept",
                target="Ewan",
                text="Free?",
                item="trade food",
                site=t.action.site,
                due=t.action.due,
            ),
        )
    with pytest.raises(Invalid):
        people.apply(
            w,
            "Iona",
            Intention(
                kind="counter",
                target="Ewan",
                text="Loan?",
                item="loan",
                site=t.action.site,
                due=t.action.due,
            ),
        )
    assert not w.social.agreements and not t.resolved
    _choose(w, "Iona", "counter", "The following day?")
    assert not w.social.agreements
    assert all(a.kind != "counter" for a in social.options(w, "Ewan"))
    turn = social.inbox(w, "Ewan")
    assert turn
    with pytest.raises(Invalid, match="alternative"):
        social.speak(
            w,
            "Ewan",
            turn.action.model_copy(
                update={"target": "Iona", "due": turn.action.due + DAY, "cause": turn.event}
            ),
        )
    assert "Ewan offers trade food" in people.context(w, "Ewan")
    _choose(w, "Ewan", "accept", "Yes, the following day.")
    a = w.social.agreements[0]
    assert a.inviter == "Ewan" and a.terms.target == "Iona" and a.terms.due == DAY + 3 * H
    assert "Appointments" in people.context(w, "Iona")
    assert (w.people["Ewan"].food, w.people["Iona"].coins) == before
    with pytest.raises(Invalid):
        _offer(w, due=a.terms.due)
    _keep(w)
    assert a.state == "kept" and set(a.attended) == {"Iona", "Ewan"} and a.result
    assert w.people["Ewan"].food == before[0] - 1 and w.people["Iona"].coins == before[1] - 1
    assert social.impression(w, "Iona", "Ewan").trust == 4
    assert len([e for e in w.events if e.kind == "kept"]) == 1
    w.check()


def test_lesson_requires_both_people_and_elapsed_time() -> None:
    w = opening()
    assets.enroll(w, "Ewan")
    domain = next(iter(w.material.skills["Ewan"]))
    _offer(w, "lesson " + domain)
    _choose(w, "Iona", "accept")
    w.at = 2 * H
    with pytest.raises(Invalid):
        people.apply(w, "Ewan", _choose(w, "Ewan", "meet"))
    assert not any(x.kind == "lesson" for x in w.events)
    _keep(w)
    assert sum(x.kind == "lesson" for x in w.events) == 1
    assert w.social.agreements[0].state == "kept"
    assert assets.rank(w, "Ewan", domain) > 0
    w2 = opening()
    _offer(w2, "lesson imaginary")
    _choose(w2, "Iona", "accept")
    _keep(w2)
    assert any(e.kind == "unfulfilled" for e in w2.events)
    assert not any(x.kind == "lesson" for x in w2.events)


def test_no_show_affects_only_the_person_who_came() -> None:
    w = opening()
    _offer(w, "loan", "Quay")
    _choose(w, "Iona", "accept")
    w.at = 2 * H
    appointment = _choose(w, "Ewan", "meet")
    assert any(a.kind == "meet" and a.familiar for a in people.options(w, "Ewan", False))
    activities.begin(w, "Ewan", appointment, "people")
    w.at += w.config.local_walk
    activities.arrive(w)
    w.at = 4 * H
    activities.finish(w)
    social.tick(w)
    a = w.social.agreements[0]
    assert a.state == "missed"
    assert social.impression(w, "Ewan", "Iona").resentment > 0
    assert not social.impression(w, "Iona", "Ewan").resentment
    assert w.events[-1].audience == ["Ewan"]
    assert not w.people["Iona"].debts.get("Ewan")
    social.tick(w)
    assert len([e for e in w.events if e.kind == "missed appointment"]) == 1


@pytest.mark.parametrize(
    ("aim", "site", "authority"),
    [
        ("sentry post", "Keep", "Maud"),
        ("apprenticeship", "Yard", "Bess"),
        ("lodging at Lodge", "Lodge", "Bo"),
    ],
)
def test_post_requires_private_search_travel_and_authority(aim: str, site: str, authority: str) -> None:
    w = opening()
    n = "Tarn"
    p = w.people[n]
    p.hunger = 17
    if aim.startswith("lodging"):
        p.place = "Keep"
    move = next(
        x for x in people.rank(w, n, people.options(w, n)) if x.item == aim and x.kind == "travel"
    )
    assert not move.familiar and move.site == site
    assert not any(x.item == aim for x in people.options(w, n, False))
    activities.begin(w, n, move, "people")
    assert not social.recruiter(w, n, aim)
    w.at = p.arrival
    activities.arrive(w)
    activities.finish(w)
    assert not social.recruiter(w, n, aim)
    w.people[authority].place = site
    assert aim in people.attention(w, n)
    option = next(x for x in social.options(w, n) if x.kind == "propose" and x.item == aim)
    a = Intention.model_validate(option.model_dump(include=set(Intention.model_fields)))
    a.text = "Can I apply?"
    old = p.work, p.home, p.shift
    people.considered(w, n, a)
    people.apply(w, n, a)
    assert not social.appointments(w, n)
    _choose(w, authority, "accept", "Come back at the agreed time.")
    assert old == (p.work, p.home, p.shift)
    w.at = a.due
    for k in (authority, n):
        activities.begin(w, k, _choose(w, k, "meet"), "people")
    w.at += H
    activities.finish(w)
    social.tick(w)
    assert any(e.kind == "admitted" for e in w.events)
    if aim.startswith("lodging"):
        assert (
            p.home == site
            and p.previous_home == old[1]
            and p.bed == site
            and p.residence == w.sites[site]
        )
    elif aim == "sentry post":
        assert p.work == "sentry" and p.employment == "Garrison" and n in w.offices["Garrison"].members
        assert n + " sword" in w.titles and p.habits[0] == "work"
    else:
        assert p.work == "apprentice" and n in w.titles["slip"].users
    w.check()


@pytest.mark.parametrize(
    "words,open_turn",
    [
        ("Good.", ""),
        ("And you?", ""),
        ("When do you sail?", ""),
        ("At dawn. Will you bring the nets?", "follow up"),
    ],
)
def test_one_substantive_reciprocal_question_only(words: str, open_turn: str) -> None:
    w = opening()
    people.apply(
        w, "Ewan", Intention(kind="ask", target="Iona", item="the tide", text="When do you sail?")
    )
    _choose(w, "Iona", "follow up", words)
    t = social.inbox(w, "Ewan")
    if open_turn:
        assert t and t.action.kind == open_turn and t.actor == "Iona"
        assert w.beliefs["Ewan"][-1].claim == "At dawn"
        kinds = {x.kind for x in social.options(w, "Ewan")}
        assert {"reply", "close"} <= kinds and not (kinds & {"follow up", "accept"})
        _choose(w, "Ewan", "reply", "The nets are still wet.")
        assert not social.inbox(w, "Iona")
    else:
        assert not t and w.social.turns[-1].status == "closed"


def test_interruption_and_failed_authority_do_not_imply_a_post() -> None:
    for step in ("interrupted", "authority changed"):
        w = opening()
        learner = "Tarn"
        teacher = w.offices["Shipyard"].chair
        p = w.people[learner]
        prior = p.work, p.shift
        p.place = w.people[teacher].place = "Yard"
        application = Intention(
            kind="propose",
            target=teacher,
            site="Yard",
            item="apprenticeship",
            due=2 * H,
            text="Can I start by helping on the slip?",
        )
        people.apply(w, learner, application)
        _choose(w, teacher, "accept")
        w.at = 2 * H
        for name in (teacher, learner):
            activities.begin(w, name, _choose(w, name, "meet"), "people")
        if step == "interrupted":
            activities.interrupt(w, teacher, True)
        else:
            w.offices["Shipyard"].chair = "Bran"
        w.at += H
        activities.finish(w)
        social.tick(w)
        assert (p.work, p.shift) == prior
        assert learner not in w.titles["slip"].users
        expected = "missed appointment" if step == "interrupted" else "unfulfilled"
        assert any(e.kind == expected for e in w.events)
        w.check()


def test_early_arrival_requires_road_time_and_unchanged_calendar() -> None:
    w = opening()
    _offer(w, "review", "Hall", 12 * H)
    _choose(w, "Iona", "accept")
    for name in ("Ewan", "Iona"):
        assert not any(x.kind == "meet" for x in social.options(w, name))
    w.at = 12 * H - w.config.road_journey
    for name in ("Ewan", "Iona"):
        a = _choose(w, name, "meet")
        activities.begin(w, name, a, "people")
        assert w.people[name].arrival == 12 * H
    w.at = 12 * H
    activities.arrive(w)
    assert all(w.people[name].place == "Hall" for name in ("Ewan", "Iona"))
    assert not w.social.agreements[0].attended
    w.at += H
    activities.finish(w)
    social.tick(w)
    assert w.social.agreements[0].state == "kept"
    w.check()
