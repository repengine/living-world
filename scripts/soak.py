"""Disposable reference playthroughs. No CLI invocations or personal saves."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from living_world.campaign import Command, Premise, Turn
from living_world.campaign_clock import advance, here
from living_world.domain import DAY
from living_world.generation import compile_pack
from living_world.persistence import Store, unpack
from living_world.providers import Brain


def exercise(db: Store, name: str, script: list[str], count: int) -> None:
    p = Premise(name=name, setting="Far Lantern" if count == 50 else "Veyra", seed=120)
    if name == "Glass":
        # Recompile recorded live Architect output. No live provider work in CI.
        fixture = json.loads(Path("tests/fixtures/glass-chain.json").read_text())
        p = Premise(
            name="Maren",
            background="Courier",
            setting="Custom",
            premise="A chain of inhabited greenhouses tethered above an ocean.",
            models={"Architect": "codex/fixture/low"},
        )
        with patch(
            "living_world.providers.invoke",
            side_effect=[json.dumps(row) for row in [*fixture, {"conflicts": []}]],
        ):
            db.preview(p, name)
    else:
        db.preview(p, name)
    db.approve(name)
    for i in range(count):
        text = script[i % len(script)]
        with db.connect() as conn:
            w = unpack(db.latest(conn, name)["world"])
        targets = here(w)
        if text == "fight":
            if w.pc.wounds:
                text = "treat" if not w.pc.wounds[0].treated and w.pc.coins >= 2 else "wait 4 months"
            elif not targets:
                text = "go " + next(iter(w.places[w.pc.place].routes))
        if text == "help":
            text = next(("help " + n for n, g in w.groups.items() if not g.finished), "work")
        if text == "travel":
            text = "go " + next(iter(w.places[w.pc.place].routes))
        db.command(
            name, Command(key=f"t{i}", revision=i, text=text, target=targets[0] if targets else "")
        )
    assert db.replay(name) == count
    print(name, count, "turns and replay verified")


def main() -> None:
    with TemporaryDirectory() as folder:
        db = Store(Path(folder))
        exercise(db, "Apprenticeship", ["work", "train", "wait 8 hours"], 100)
        exercise(db, "Inquiry", ["travel", "search", "help", "wait 1 day"], 100)
        exercise(db, "Conflict", ["fight", "wait 1 hour", "fight", "travel"], 100)
        exercise(db, "Glass", ["travel", "work", "search", "wait 5 hours"], 100)
        exercise(db, "Station", ["travel", "work", "wait 1 day", "search"], 50)
        w = compile_pack(Premise(name="Asterion"), Brain({}))
        t = Turn()
        advance(w, t, Brain({}), DAY * 3650)
        assert w.lived_days == 3650 and w.pc.age == 36 and all(g.finished for g in w.groups.values())
        print("Ten years advanced,", len(t.events), "events")


if __name__ == "__main__":
    main()
