"""The same address can have space for goods, beds for guests, both or neither."""

import pytest

from living_world.domain.state import H, Invalid, Task
from living_world.settings.coast import opening
from living_world.simulation import accommodation, clock, households, play, shelter


@pytest.mark.parametrize("home", ["Lark cottage", "Old posting house"])
def test_the_size_of_the_pantry_cannot_open_another_bed_or_vice_versa(home: str) -> None:
    w = opening()
    house = w.economy.homes[home]
    kitchen = households.free_space(w, home)
    house.beds = len(households.members(w, home))
    assert kitchen > 0 and households.free_space(w, home) == kitchen
    assert not accommodation.vacant(w, home, ["Ruan"])
    house.pantry_capacity *= 2
    assert not accommodation.vacant(w, home, ["Ruan"])
    house.pantry_capacity = sum(w.economy.stock[home + " pantry"].values())
    house.beds += 1
    assert accommodation.vacant(w, home, ["Ruan"])
    assert not accommodation.vacant(w, home, ["Ruan", "Ada"])
    assert households.free_space(w, home) == 0
    w.check()
    house.beds = -1
    with pytest.raises(Invalid, match="Negative accommodation"):
        w.check()


@pytest.mark.parametrize("sky", ["fair", "rain", "frost"])
def test_a_dry_floor_and_a_bed_offer_different_protection_in_bad_weather(sky: str) -> None:
    w = opening()
    home = "Salt steps"
    house = w.economy.homes[home]
    house.beds = 1
    w.weather[house.town] = sky
    [first, last] = sorted(households.members(w, home), key=lambda k: w.people[k].claim_order)
    play.enter(w, last, "")
    assert accommodation.bed(w, first) == home and not accommodation.bed(w, last)
    assert shelter.protected(w, last)
    assert ("without a bed" in play.inquiry(w, "sleep")) == (sky != "fair")
    for n in (last, first):
        w.people[n].health = 80
        clock.begin(w, Task(actor=n, verb="rest", units=4))
    clock.advance(w, 2 * H)
    house.beds = 2
    clock.advance(w, 4 * H)
    a, b = w.people[first].recovery, w.people[last].recovery
    assert a.asleep == b.asleep == 4 * H and a.outdoors == b.outdoors == 0
    assert b.without_bed == 2 * H and a.without_bed == a.disturbed == 0
    assert b.disturbed == (2 * H if sky != "fair" else 0)
    assert b.effective() == (3 * H if sky != "fair" else 4 * H)
    assert accommodation.bed(w, last) == home
    w.check()
