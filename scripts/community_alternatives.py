"""Try each offered personal decision once. Use the same offline policy afterward."""

import argparse
import json
from pathlib import Path

from living_world.domain import DAY, digest
from living_world.societies.communities import clock
from living_world.societies.communities.decisions import Question, Reply
from living_world.societies.communities.journal import Ledger


def compare(ledger: Ledger, line: str, number: int, days: int) -> list[dict[str, object]]:
    rows = ledger.history(line, before=number + 1, limit=1)
    if not rows or rows[0].number != number or rows[0].kind != "deliberation" or days < 1:
        raise ValueError("Select an autonomous personal deliberation and a positive horizon.")
    event = rows[0]
    prior = ledger.preview(line, event.at - 1).state
    verified = ledger.preview(line, event.at)
    receipts = verified.used or {}
    if not prior.local or prior.serial >= number or event not in verified.state.events:
        raise ValueError("Choose a recorded local decision within an autonomous frame.")

    def try_option(option: str) -> dict[str, object]:
        w = prior.model_copy(deep=True)
        w.events.clear()
        original = ""

        def choose(q: Question) -> Reply:
            nonlocal original
            saved = receipts[q.key()].answer(q)
            if w.serial + 1 != number:
                return saved
            if q.actor != event.actor or q.role != "judgment" or set(q.options) != set(event.changes):
                raise ValueError("Only direct personal choices with recorded alternatives qualify.")
            original = q.options[saved.choice - 1]
            w.local = False
            return Reply(choice=q.options.index(option) + 1)

        clock.advance(w, event.at, choose)
        prefix = [e for e in verified.state.events if prior.serial < e.number < number]
        if not original or w.events[: len(prefix)] != prefix:
            raise ValueError("The recorded prefix did not reproduce.")
        trial = w.events[len(prefix)]
        if trial.number != number or trial.actor != event.actor or trial.kind != event.kind:
            raise ValueError("The replacement did not produce the intended deliberation.")
        if option == original and trial != event:
            raise ValueError("The original decision did not reproduce.")
        clock.advance(w, event.at + days * DAY)
        w.check()
        person = w.people[event.actor]
        path = {number}
        hearings: list[str] = []
        for effect in w.events:
            if effect.kind in {"decision", "deliberation"} or path.isdisjoint(effect.causes):
                continue
            path.add(effect.number)
            if effect.kind == "hearing":
                hearings.append(effect.text)
        return dict(
            hearings=hearings,
            event=number,
            actor=event.actor,
            day=event.at // DAY,
            chosen=option,
            recorded=option == original,
            followup="policy",
            end=w.day,
            died=person.died,
            living=len(w.living()),
            deaths=w.economy.hunger_deaths - prior.economy.hunger_deaths,
            missed=w.economy.missed_meals - prior.economy.missed_meals,
            direct=[e.text for e in w.events if number in e.causes],
            digest=digest(w),
        )

    return [try_option(option) for option in event.changes]


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--home", type=Path, required=True)
    p.add_argument("--line", required=True)
    p.add_argument("--event", type=int, required=True)
    p.add_argument("--days", type=int, default=90)
    args = p.parse_args()
    for row in compare(Ledger(args.home), args.line, args.event, args.days):
        print(json.dumps(row))


if __name__ == "__main__":
    main()
