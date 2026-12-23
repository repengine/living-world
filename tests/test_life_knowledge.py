import pytest

from living_world.domain import DAY, Invalid
from living_world.societies.life import knowledge as k
from living_world.societies.life.contracts import Intention
from living_world.societies.life.world import World, newcomer, opening


def test_false_records_do_not_change_the_world() -> None:
    w = opening()
    newcomer(w, "Jun")
    n = "Jun"
    w.people["Fara"].place = "Inn"
    k.observe(w, n)
    k.observe(w, n)
    assert len(w.beliefs[n]) == 1
    assert not w.beliefs["Bess"]
    fake = k.write(w, "Fara", "Bills", "Inn roof", "Dry", public=True, attributed="Bess")
    assert k.options(w, n)
    k.apply(w, n, Intention(kind="read", item="Bills"))
    assert "disputed" in k.context(w, n) and "Bess" in k.context(w, n)
    assert w.facts["Inn/roof"].value != "Dry"
    w.people["Fara"].alive = False
    w.literacy[n].append("hill")
    k.apply(w, n, Intention(kind="copy", item="Bills", text="Transcript", target="hill"))
    assert w.pages[1].original == fake.source and w.pages[1].language == "hill"
    with pytest.raises(Invalid):
        k.read(w, "Bess", "Transcript")
    with pytest.raises(Invalid):
        k.read(w, n, "Bills", language="lost")
    with pytest.raises(Invalid):
        k.write(w, n, "Bills", "Inn roof", "leaking")
    w.at = DAY * 24
    fake.condition = 4
    for _ in range(4):
        k.daily(w)
    assert fake.condition == 0 and w.pages[1].condition > 0
    w.beliefs[n].clear()
    w.pages[1].condition = 20
    k.read(w, n, "Transcript")
    assert "[…]" in k.context(w, n)
    k.apply(w, n, Intention(kind="write", text="Inspect the beams", item="roof"))
    assert w.pages[-1].public
    k.tell(w, "Bess", n, "roof", "Fixed", w.emit("Bess", "letter", "Fixed", [n]))
    k.tell(w, "Bess", n, "roof", "Fixed", w.serial)
    assert len(w.beliefs[n]) == 2
    with pytest.raises(Invalid):
        k.tell(w, "Bess", n, "roof", "Fixed", w.serial + 1)
    assert World.model_validate_json(w.model_dump_json()).pages == w.pages


def test_seed_and_entry_guards() -> None:
    with pytest.raises(Invalid):
        opening(1)
    w = opening(both=False)
    with pytest.raises(Invalid):
        newcomer(w, "Bess")
    with pytest.raises(Invalid):
        w.emit("Bess", "entry", "unknown", ["No"])
    w.edition = "tampered"
    with pytest.raises(Invalid):
        w.check()
