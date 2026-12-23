# Reproducing the December Python audit

These are diagnostic cases for [the audit](v4-python-audit.md), recorded against
`6b96fe937d9a087cf18932bfca0ae53094e8c9ab`. Run from `v4/` with the matching
Python 3.12 environment. The probe creates temporary databases and uses no
inference. It prints observations, including known failures. The audit gives
the intended regression checks. A corrected build should produce different
results and can reject an invalid study outright.

```sh
sed -n '/^```python$/,/^```$/p' docs/acceptance/v4-python-probes.md |
    sed '1d;$d' | PYTHONPATH=src:scripts .venv/bin/python -
```

The combat case inspects a rejected turn outside the ledger. The household
case isolates the fallback path before daily merchant relief is allocated.
The hearing case directly calls the hearing to vary the sentencing hour,
then uses the normal clock. The grain case removes arrivals to maintain a
deficit and tests the mandate alone. The study case deliberately supplies an
incomplete arm. The budget case simulates elapsed time. None of these
fixtures estimates how often the condition arises in play.

```python
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import community_branches as studies
import community_observations as observations

from living_world.domain import Command as Turn
from living_world.domain import Premise
from living_world.persistence import Conflict, Store, unpack
from living_world.providers import Unavailable
from living_world.societies.communities import (
    accounts,
    appeals,
    clock,
    decisions,
    freight,
    kin,
    play,
    politics,
    provision,
    social,
)
from living_world.societies.communities.journal import Ledger
from living_world.societies.communities.state import DAY, Command, H, Invalid, World, opening


def action(a: Ledger, line: str, text: str) -> World:
    return a.run(line, Command(kind="action", text=text))[1]


def gameplay(a: Ledger) -> None:
    a.start("root", opening())
    _, w = a.enter("root", "fight", visitor="Kestrel")
    for _ in range(16):
        w = action(a, "fight", "strike Ruan" if w.civic.army else "threaten Ruan")
    try:
        action(a, "fight", "strike Ruan")
    except Invalid as exc:
        print("combat", exc, "accepted", a.replay("fight"), "pending", a.pending("fight"))
    # Inspect the rejected calculation on a detached copy only.
    play.step(w, Command(kind="action", text="strike Ruan"), decisions.disabled)
    print("candidate", w.people["Ruan"].health, w.people["Ruan"].alive)
    for watch in (False, True):
        line = f"speech{watch}"
        a.enter("root", line, visitor="Kestrel")
        if watch:
            a.run(line, Command(kind="watch", text="speech"))
        for _ in range(10):
            _, w = a.run(line, Command(kind="say", target="Ada", text="Go away. I hate you."))
        b = w.people["Ada"].bonds["Kestrel"]
        print(line, w.at, b.trust, b.affection, "replay", a.replay(line))

    w = opening()
    social.perform(w, "Alys", "project", "gather", "Ruan", 1)
    social.perform(w, "Ruan", "accept", "", "Alys", 1)
    a.start("work", w)
    for text in ("contribute Ruan", "work gather"):
        a.enter("work", text, actor="Alys")
        result = action(a, text, text)
        p = result.people["Alys"]
        print(text, result.at, p.labor, p.inventory["food"], "replay", a.replay(text))


def household() -> None:
    for coins in range(4):
        w = opening()
        home = w.people["Effie"].home
        members = [n for n, p in w.people.items() if p.home == home]
        for n in [*members, home + " pantry"]:
            for item in ("food", "coins"):
                if qty := accounts.available(w, n, item):
                    accounts.transfer(w, n, "Alderwick market", item, qty)
            if n in members:
                w.people[n].labor = 0
        accounts.transfer(w, "Greyhaven", "Alderwick market", "coins", w.treasury["Greyhaven"] - coins)
        provision.nourish(w, "Effie", members)
        appeals.request_help(w)
        w.check()
        print("treasury", coins, "missed", w.people["Effie"].hunger, "appeals", list(w.appeals))

    w = opening()
    w.people["Ruan"].hunger = 4
    clock.block(w, "road", 20)
    control = w.model_copy(deep=True)
    clock.advance(w, DAY)
    print([e.text for e in w.events if e.kind == "stay" and e.actor == "Ruan"])
    kin._ask_bed(control, "Ruan", "Fara")
    print(control.events[-1].text)


def authority() -> None:
    for hour in (0, 1, 12, 23):
        w = opening()
        w.at = hour * H
        politics.perform(w, "Ada", "divert", "", "", 1)
        politics.perform(w, "Mira", "audit", "", "", 1)
        politics.petition(w, "Mira", "complaint", "Ada")
        politics.testify(w, w.civic.orders[0], "Jon", True)
        politics.hearing(w, w.civic.orders[0])
        clock.advance(w, w.civic.imprisoned["Ada"] + DAY)
        w.check()
        print(
            "detention",
            hour,
            [e.at // H - hour for e in w.events if e.kind == "release" and e.actor == "Ada"],
        )

    w = opening()
    w.at = DAY
    freight.commission(w, "Mira", True)
    for day in range(1, 33):
        w.at = day * DAY
        freight.receive(w)
        if qty := w.economy.stock["Greyhaven market"]["grain"]:
            accounts.consume(w, "Greyhaven market", "grain", qty)
        freight.draw_grain(w, "Greyhaven")
        w.check()
    print("grain", w.counters)


def measurement(a: Ledger, home: Path) -> None:
    case = studies.Opportunity(
        0,
        0,
        "Greyhaven",
        "chair",
        "access",
        "access",
        0,
        "Ada",
        "Mira",
        "buy 1 food",
        "buy 1 grain",
    )
    a.enter("root", "arm", actor="Ada", at=0)
    a.run("arm", Command(kind="wait", until=H))
    row = studies.branch(a, "root", "arm", case, "timely", 0, True)
    print("labeled", row["action"], "verified", row["verified"], "effects", row["effects"])
    for line, times in (
        ("whole", [DAY]),
        ("partial", [DAY, DAY + H]),
        ("two days", [2 * DAY]),
        ("two days split", [DAY, DAY + H, 2 * DAY]),
    ):
        a.start(line, opening())
        for at in times:
            a.run(line, Command(kind="advance", until=at))
        print(line, observations.study(home, line)["counts"])

    w = opening()
    w.local, w.model = True, decisions.MODEL
    a.start("budget", w)
    # No midnight, question or model call. Simulate the measured duration only.
    with patch("living_world.societies.communities.journal.time.monotonic", side_effect=[0.0, 43201.0]):
        a.run("budget", Command(kind="advance", until=1))
    print("wall ms", a.usage("budget")["wall_ms"], "pending", a.pending("budget"))


def campaign(s: Store) -> None:
    for line, commands in {
        "speech": [
            Turn(
                key="1",
                revision=0,
                text="Did I promise to pay you 100 coins?",
                mode="Dialogue",
                target="Iria",
            ),
            Turn(key="2", revision=1, text="fulfill", target="Iria"),
        ],
        "custody": [
            Turn(key="1", revision=0, text="arrange 11 minutes for release from confinement"),
            Turn(key="2", revision=1, text="I am captured", mode="Direction"),
            Turn(key="3", revision=2, text="wait 1 minute"),
        ],
        "work": [
            Turn(key="1", revision=0, text="arrange 1 minute for tea"),
            Turn(key="2", revision=1, text="help Harbour Guild"),
        ],
        "job": [],
    }.items():
        s.preview(Premise(name="Ash"), line)
        s.approve(line)
        for cmd in commands:
            s.command(line, cmd)
            with s.connect() as db:
                w = unpack(s.latest(db, line)["world"])
            if line == "speech":
                print(
                    line,
                    w.at,
                    w.pc.coins,
                    w.people["Iria"].coins,
                    w.pc.tie("Iria").promises,
                    w.people["Iria"].tie("Ash").feelings,
                )
            elif line == "custody":
                print(line, w.at, repr(w.pc.plan))
            else:
                print(line, w.at, w.groups["Harbour Guild"].progress)
        if line == "job":
            try:
                with patch("living_world.persistence.present", side_effect=Unavailable("pause")):
                    s.command(line, Turn(key="first", revision=0, text="work"))
            except Unavailable:
                print("pending", s.pending())
            s.command(line, Turn(key="other", revision=0, text="look"))
            try:
                s.resume("job:first")
            except Conflict as exc:
                print(exc, s.pending())
        print(line, "replay", s.replay(line))


with TemporaryDirectory() as directory:
    root = Path(directory)
    ledger = Ledger(root)
    gameplay(ledger)
    household()
    authority()
    measurement(ledger, root)
    campaign(Store(root))
```
