"""Contrasts for D3–6. Explicit bodies, habits, attempts and private evidence."""

import pytest

from living_world.domain import DAY, Invalid
from living_world.societies.life import people, social
from living_world.societies.life.contracts import Intention, Opportunity
from living_world.societies.life.world import World, newcomer, opening
from living_world.societies.region.state import H


def _advance(w: World, name: str, action: str, hours: int) -> None:
    for _ in range(hours):
        w.at += H
        people.hourly(w, name, action)


def test_traits_and_historical_circumstances_are_authored() -> None:
    w = opening()
    assert len({p.traits.model_dump_json() for p in w.minds.values()}) == 60
    assert len({p.aptitude.model_dump_json() for p in w.minds.values()}) == 60
    assert len({p.value for p in w.minds.values()}) == 60
    village = opening(both=False)
    assert len(village.minds) == 30
    assert all(w.minds[n].traits == x.traits for n, x in village.minds.items())
    newcomer(w, "Val")
    assert w.minds["Val"].needs["recreation"] > 0
    assert not w.minds["Val"].habits
    assert w.minds["Kit"].traits.curiosity > w.minds["Ewan"].traits.curiosity
    assert "choosing a trade" in people.context(w, "Kit")
    assert w.people["Ewan"].private not in people.context(w, "Kit")
    assert "trial shift" in people.context(w, "Kit")
    assert not social.appointments(w, "Kit")
    assert not people.attention(w, "Kit")


def test_food_water_sleep_and_starvation_conserve_and_warn() -> None:
    w = opening()
    p = w.people["Bess"]
    m = w.minds["Bess"]
    start = w.food()
    p.thirst = 9
    _advance(w, "Bess", "eat", 1)
    assert w.food() == start - 1 and w.consumption == 1 and not p.thirst and not int(p.hunger)
    _advance(w, "Bess", "work", 10)
    assert int(p.hunger) == 10 and p.fatigue >= 10
    m.injury, m.illness = 24, 12
    _advance(w, "Bess", "sleep", 6)
    assert not p.fatigue and m.injury == 18 and m.illness == 0
    w.lost += p.food
    p.food = 0
    _advance(w, "Bess", "eat", 1)
    assert p.shortfalls == 1 and int(p.hunger) == 17 and w.consumption == 1
    p.hunger = 48
    m.health = 1
    _advance(w, "Bess", "rest", 1)
    assert w.events[-1].kind == "danger" and p.alive and "danger" in people.attention(w, "Bess")
    _advance(w, "Bess", "rest", 1)
    assert not p.alive and not m.health and not people.options(w, "Bess")
    assert w.events[-2].kind == "harm" and w.events[-2].causes == [m.danger]
    assert w.events[-1].kind == "death"
    _advance(w, "Bess", "rest", 1)
    assert int(p.hunger) == 50
    assert w.food() == w.initial_food - w.lost - w.consumption


def test_exposure_and_thirst_recovery_requires_rest() -> None:
    w = opening()
    p, m = w.people["Hale"], w.minds["Hale"]
    w.weather[w.sites[p.place]] = "storm"
    p.water = 0
    p.thirst = 19
    _advance(w, "Hale", "travel", 6)
    assert p.thirst == 25 and m.exposure >= 75 and m.danger and m.illness > 0
    _advance(w, "Hale", "wash", 1)
    _advance(w, "Hale", "rest", 10)
    assert not m.danger and not m.illness and m.health == 100
    assert m.exposure < 40 and p.thirst < 5


def test_persistent_deficits_and_pastimes_never_grant_contact() -> None:
    w = opening()
    for n in ("Fara", "Corin"):
        _advance(w, n, "idle", 12)
    assert w.minds["Fara"].needs["belonging"] > w.minds["Corin"].needs["belonging"]
    w.at = 19 * H
    assert people.attention(w, "Fara")
    w.player = "Fara"
    assert not people.attention(w, "Fara")
    w.player = ""
    m = w.minds["Corin"]
    before = m.needs.copy()
    _advance(w, "Corin", "fishing", 1)
    people.completed(w, "Corin", "fishing", ("Corin", "Bess"))
    assert m.needs["recreation"] < before["recreation"] and m.last_leisure == w.at
    assert m.needs["solitude"] < before["solitude"] and m.needs["belonging"] >= before["belonging"]
    assert not w.social.bonds
    people.completed(w, "Corin", "gather", ("Corin", "Bess", "Bess", "Ewan"))
    assert len(w.social.bonds["Corin"]) == 1
    assert w.social.bonds["Corin"]["Bess"].shared == 1
    w.at += H
    people.completed(w, "Corin", "gather", ("Corin", "Bess"))
    assert w.social.bonds["Corin"]["Bess"].affection > 0
    assert not social.impression(w, "Bess", "Corin").affection
    assert "Bess" not in w.social.bonds


def test_rank_changes_with_pressure_risk_trait_and_prior_contact() -> None:
    w = opening()
    n = "Corin"
    p, m = w.people[n], w.minds[n]
    w.at = 19 * H
    m.needs.update(solitude=75, recreation=50, belonging=5)
    before = w.model_dump_json()
    menu = people.rank(w, n, people.options(w, n))
    assert menu[0].kind == "fishing"
    assert all(x.score == sum(x.components.values()) for x in menu)
    assert before == w.model_dump_json()
    m.needs.update(belonging=100, solitude=0, attachment=90)
    m.traits.sociability = 98
    assert people.rank(w, n, people.options(w, n, False))[0].kind == "gather"
    people.completed(w, n, "gather", (n,))
    w.weather["Greyhaven"] = "storm"
    p.hunger = 25
    p.fatigue = 16
    assert people.rank(w, n, people.options(w, n, False))[0].kind == "eat"
    private = [
        Opportunity(kind=k, site="Hall", target="Bess", price=2)
        for k in ("steal", "buy", "decline", "reply", "reflect")
    ]
    scored = {a.kind: a for a in people.rank(w, n, private)}
    assert scored["steal"].components["risk"] < -100
    assert scored["buy"].components["cost"] < -10
    assert scored["decline"].components["relationship"] < 0
    p.destination = "Hall"
    assert not people.options(w, n)
    assert not social.present(w, n)


def test_review_can_preserve_postpone_or_change_a_life() -> None:
    w = opening()
    n = "Kit"
    w.at = 17 * H
    m = w.minds[n]
    m.review = w.at
    assert "review" in people.attention(w, n)
    assert {"reflect", "postpone", "abandon", "routine", "letter"} <= {
        a.kind for a in people.options(w, n)
    }
    assert all(a.owner == "people" and a.familiar for a in people.options(w, n, False))
    plan = w.lives[n].plans[0]
    postpone = Intention(kind="postpone", item=plan.aim, reason="I want to finish my shift first.")
    people.considered(w, n, postpone)
    people.apply(w, n, postpone)
    assert plan.due == w.at + 3 * DAY and not people.attention(w, n) and m.review > w.at
    assert postpone.reason in people.context(w, n)
    with pytest.raises(Invalid):
        people.apply(w, n, Intention(kind="abandon", item="Another person's ambition"))
    people.apply(w, n, Intention(kind="abandon", item=plan.aim))
    assert plan.stage == "abandoned"
    new = Intention(kind="reflect", item="Draw up plans for a boat", reason="I can learn to build.")
    people.apply(w, n, new)
    people.apply(w, n, new)
    assert len(w.lives[n].plans) == 2 and w.lives[n].plans[-1].origin
    people.apply(w, n, Intention(kind="routine", item="study"))
    w.at = 19 * H

    def calendar() -> int:
        return next(
            x.components["calendar"]
            for x in people.rank(w, n, people.options(w, n, False))
            if x.kind == "study"
        )

    assert calendar() > 0
    w.people[n].fatigue = 18
    assert not calendar()
    with pytest.raises(Invalid):
        people.apply(w, n, Intention(kind="routine", item="steal"))
    w.at = w.lives[n].plans[-1].due
    assert "review" in people.attention(w, n)


def test_chance_to_talk_is_independent_of_sharing_a_table() -> None:
    w = opening()
    n = "Fara"
    m = w.minds[n]
    w.at = 7 * H
    m.review = DAY
    m.needs["attachment"] = 45
    assert "meal" in people.attention(w, n)
    choices = people.options(w, n)
    assert all(not x.familiar for x in choices if x.kind in social.SPEECH)
    assert any(x.kind == "ask" and "chores" in x.item for x in choices)
    people.considered(w, n, Intention(kind="eat", reason="I prefer to be quiet today."))
    assert not people.attention(w, n)
    assert not w.social.turns and not w.social.bonds
    w.at += DAY + 12 * H
    m.review = 5 * DAY
    w.lives[n].plans[0].due = m.review
    m.needs["belonging"] = 70
    assert "company" in people.attention(w, n)
    m.last_contact = w.at
    assert not people.attention(w, n)


def test_storm_and_unpaid_work_can_change_what_looks_best() -> None:
    w = opening()
    n = "Ewan"
    p = w.people[n]
    m = w.minds[n]
    w.at = 8 * H
    before = people.rank(w, n, people.options(w, n, False))
    assert before[0].kind == "work"
    p.wage_due = 10
    m.pain = 70
    assert "arrears" in people.attention(w, n)
    after = people.rank(w, n, people.options(w, n, False))
    assert after[0].kind == "rest"
    assert next(x for x in after if x.kind == "work").components["risk"] < before[0].components["risk"]
    w.at = 19 * H
    w.weather["Greyhaven"] = "storm"
    assert (
        next(
            x for x in people.rank(w, n, people.options(w, n, False)) if x.kind == "fishing"
        ).components["risk"]
        < -35
    )
