"""A retrospective test of a signed grain order during the observed Greyhaven failure."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from community_branches import Matched

from living_world.societies.communities import decisions, play
from living_world.societies.communities.journal import Ledger
from living_world.societies.communities.state import DAY, Command, World
from living_world.societies.life.inference import Local


def coast(w: World) -> dict[str, object]:
    key = "Greyhaven market"
    return dict(
        day=w.day,
        residents=sum(p.alive and p.town == "Greyhaven" for p in w.people.values()),
        deprivation=w.economy.hunger_deaths,
        missed=w.economy.missed_meals,
        grain=w.economy.stock[key]["grain"],
        purse=w.economy.cash[key],
        purchased=w.economy.outside_sold.get("grain", 0),
        alive=w.people["Anya"].alive,
    )


def experiment(a: Ledger, parent: str, line: str, delay: int | None) -> None:
    _, w = a.enter(parent, line, "Anya", rev=578)
    assert w.day == 17275 and w.economy.markets["Greyhaven"].delegate == w.player
    start = w.at
    _, w = a.run(line, Command(kind="order", text="authorize routines"))
    _, w = a.run(line, Command(kind="inquiry", text="How much grain is left?"))
    print(line, w.events[-1].text, flush=True)
    for day in [0, 30, 45, 60, 90]:
        target = start + day * DAY
        while w.at < target and w.people[w.player].alive:
            _, w = a.run(line, Command(kind="wait", until=target))
        print(line, json.dumps(coast(w)), flush=True)
        if not w.people[w.player].alive:
            break
        if delay == day:
            _, w = a.run(line, Command(kind="action", text="reserve grain"))
            assert any(e.kind == "grain order" for e in w.events)
    print(line, "verified", a.replay(line), a.usage(line), flush=True)


def order_probe(a: Ledger, line: str, folder: Path) -> None:
    """Test the opposite listing without allowing the new answers into history."""
    count = a.replay(line)
    _, w = a.load(line, 0)
    folder.mkdir(exist_ok=True)
    extra: list[decisions.Receipt] = []
    with a.connect() as db:
        for row in db.execute(
            "SELECT cmd,replies FROM frames WHERE line=? AND rev>0 ORDER BY rev", (line,)
        ):
            saved = decisions.parse(row["replies"])

            def compare(
                q: decisions.Question, saved: dict[str, decisions.Receipt] = saved
            ) -> decisions.Reply:
                original = saved.pop(q.key()).answer(q)
                if "authorize outside grain purchases" in q.options:
                    other = q.model_copy(update={"options": q.options[::-1]})
                    path = folder / (q.key() + "-reversed.json")
                    if path.exists():
                        receipt = decisions.Receipt.model_validate_json(path.read_bytes())
                    else:
                        sample = Local()(other.prompt(), other.grammar(), int(q.key()[:7], 16))
                        receipt = decisions.Receipt(actor=q.actor, role=q.role, sample=sample)
                        with path.open("x") as f:
                            f.write(receipt.model_dump_json())
                        extra.append(receipt)
                    print(
                        w.day,
                        q.actor,
                        q.options[original.choice - 1],
                        "/",
                        other.options[receipt.answer(other).choice - 1],
                    )
                return original

            play.step(w, Command.model_validate_json(row["cmd"]), compare)
            assert not saved
            w.events = []
    assert w == a.load(line, count)[1]
    print("additional", decisions.usage(extra))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--home", type=Path, default=Path.home() / ".dnd-engine/v4-lab")
    p.add_argument("--line", default="e-generations")
    p.add_argument("--prefix", required=True)
    p.add_argument("--autonomous", action="store_true")
    p.add_argument(
        "--probe",
        type=Path,
        help="Replay an existing autonomous comparison and save reversed options outside the journal",
    )
    args = p.parse_args()
    if args.probe:
        order_probe(Ledger(args.home), args.prefix + "-autonomous", args.probe)
        return
    matched = Matched(Ledger(args.home), args.line, 578)
    a = Ledger(args.home, matched)
    if args.autonomous:
        line = args.prefix + "-autonomous"
        a.fork(args.line, line, 578)
        for day in (17305, 17320, 17335, 17365):
            _, w = a.run(line, Command(kind="advance", until=day * DAY, market_review=True))
            print(line, json.dumps(coast(w)), flush=True)
            for event in w.events:
                if event.kind in {"supply decision", "grain order"}:
                    print(event.at // DAY, event.text, event.changes, flush=True)
        print(
            line, "verified", a.replay(line), a.usage(line), "new local", decisions.usage(matched.new)
        )
        return
    for label, delay in [("early", 0), ("late", 30), ("ignore", None)]:
        experiment(a, args.line, args.prefix + "-" + label, delay)
        print(label, "additional", decisions.usage(matched.new), flush=True)
        matched.new.clear()


if __name__ == "__main__":
    main()
