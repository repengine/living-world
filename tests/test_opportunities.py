"""A market or office has a notice. It takes a visitor to learn its terms."""

import pytest

from living_world.domain import DAY, Invalid
from living_world.domain.state import Post, Task, World
from living_world.settings.coast import opening
from living_world.simulation import clock, discovery, play, staffing


def trade_post(w: World, skill: str = "weave") -> Post:
    trade = Post(
        town="Greyhaven", name="assistant", skill=skill, minimum=1, wage=7, capacity=1, public=False
    )
    w.civic.posts.append(trade)
    return trade


def test_unqualified_visitors_can_still_learn_what_they_need_to_do() -> None:
    w = opening()
    role = trade_post(w)
    n = "Vera"
    play.enter(w, n, "")
    p = w.people[n]
    offer = staffing.vacancy(w, role)
    assert offer.terms in play.notebook(w)["Staffing"] and role not in staffing.board(w, n)
    assert "apply assistant" not in play.suggestions(w)
    with pytest.raises(Invalid, match="requirements"):
        clock.begin(w, Task(actor=n, verb="apply", item=role.name))
    p.skills[role.skill] = 1
    assert role in staffing.board(w, n) and "apply assistant" in play.suggestions(w)
    p.site = "Inn"
    assert offer.terms not in play.notebook(w)[
        "Staffing"
    ] and "apply assistant" not in play.suggestions(w)
    w.check()


@pytest.mark.parametrize("service", ["market", "council"])
def test_dated_opportunities_are_private_and_can_become_stale(service: str) -> None:
    w = opening()
    n = "Vera"
    p = w.people[n]
    role = trade_post(w) if service == "market" else staffing.name(w, p.town, "watch")
    w.services[p.town][service] = "Inn"
    offer = staffing.vacancy(w, role)
    assert offer in staffing.vacancies(w, p.town)
    discovery.inspect(w, n)
    known = p.development.discoveries
    assert offer.key() not in known
    p.site = "Inn"
    [learned] = discovery.inspect(w, n)
    assert learned.offer == offer and learned.current(w.at)
    e = w.current_event(learned.source)
    assert e and e.audience == [n] and e.site == "Inn" and e.text == offer.terms
    assert not e.for_viewer("Bess") and not w.people["Bess"].development.discoveries
    serial = w.serial
    assert discovery.inspect(w, n) == [learned] and w.serial == serial
    p.site = "Square"
    role.capacity = len(role.members)
    discovery.inspect(w, n)
    assert known[offer.key()] == learned and learned.current(w.at)
    assert not learned.current(offer.until) and offer.until > DAY
    p.site = "Inn"
    discovery.inspect(w, n)
    assert learned.withdrawn and not learned.current(w.at)
    role.capacity += 1
    [again] = discovery.inspect(w, n)
    assert learned.withdrawn < again.source and again.current(w.at)
    w.check()
    World.model_validate_json(w.model_dump_json()).check()
    again.offer.terms = "I have been appointed."
    with pytest.raises(Invalid, match="notice"):
        w.check()


def test_seeing_no_notice_is_different_from_sleeping_through_one() -> None:
    w = opening()
    n = "Vera"
    role = trade_post(w)
    clock.begin(w, Task(actor=n, verb="rest", units=1))
    assert staffing.vacancy(w, role) in staffing.vacancies(w, "Greyhaven")
    assert not discovery.inspect(w, n)
    role.capacity = 0
    assert not any(post.subject == role.name for post in staffing.vacancies(w, "Greyhaven"))
    assert not w.people[n].development.discoveries
