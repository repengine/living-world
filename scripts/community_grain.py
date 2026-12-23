"""New-world short controls. Run the original retrospective on its own Git revision."""

import json
from concurrent.futures import ProcessPoolExecutor

from living_world.societies.communities import accounts, clock, play
from living_world.societies.communities.decisions import disabled
from living_world.societies.communities.state import DAY, Command, opening


def scenario(label: str) -> dict[str, object]:
    w = opening()
    town = "Greyhaven"
    shop = town + " market"
    e = w.economy
    merchant = e.markets[town].delegate
    if label != "quiet":
        # Match the historical crisis's approximate 13 units per person, not its outcome.
        accounts.consume(w, shop, "grain", e.stock[shop]["grain"] - 390)
        accounts.consume(w, shop, "food", 60)
    if label == "closed":
        clock.block(w, "outside", 20)
        clock.block(w, "road", 20)
    if label == "insolvent":
        accounts.transfer(w, shop, town, "coins", e.cash[shop])
    if label == "no specialist":
        w.civic.imprisoned[merchant] = 15 * DAY
    if label in {"early", "late", "wait"}:
        play.enter(w, merchant, "")
        play.step(w, Command(kind="order", text="authorize routines"), disabled)
    actions = []
    for day in range(1, 34):
        if label in {"early", "late"} and day == (1 if label == "early" else 12):
            play.step(w, Command(kind="action", text="reserve grain"), disabled)
        if w.player:
            while w.at < day * DAY and w.people[w.player].alive:
                start = w.at
                play.step(w, Command(kind="wait", until=day * DAY), disabled)
                if w.at <= start:
                    raise RuntimeError("No progress during wait")
        else:
            clock.advance(w, day * DAY)
        actions.extend(
            [e.kind for e in w.events if e.kind in {"supply decision", "grain order", "unfilled order"}]
        )
        w.check()
        w.events.clear()
        if w.player and not w.people[w.player].alive:
            break
    totals = e.rollups["town:" + town]
    return dict(
        case=label,
        day=w.day,
        orders=w.counters.get("grain order", 0),
        supplied=e.outside_sold.get("grain", 0),
        missed=totals.missed,
        drinks=totals.missed_drinks,
        deaths=e.markets[town].casualties,
        actual_meals=totals.eaten,
        market=e.cash[shop],
        actions=actions,
    )


if __name__ == "__main__":
    with ProcessPoolExecutor(max_workers=4, max_tasks_per_child=1) as pool:
        for row in pool.map(
            scenario,
            ["quiet", "policy", "early", "late", "wait", "closed", "insolvent", "no specialist"],
        ):
            print(json.dumps(row))
