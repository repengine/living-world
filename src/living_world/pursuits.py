"""A resident can spend time and earnings on a private ambition."""

from __future__ import annotations

from pydantic import Field

from .campaign import Person, Turn, World
from .domain import DAY, Record


class DailyChoice(Record):
    choice: int = Field(ge=0, le=4)


def options(w: World, name: str) -> dict[int, str]:
    a = w.people[name]
    options = {0: f"work at {a.work} for one {w.currency}", 1: f"rest at {a.home}"}
    friends = [
        n
        for n in a.known
        if w.people[n].alive and (n in a.kin or a.household and w.people[n].household == a.household)
    ]
    if friends:
        options[2] = friends[w.day % len(friends)]
    if a.beliefs and a.beliefs[-1].status == "reported":
        options[3] = "discuss the last report at work"
    if a.pursuit and a.pursuit.efforts < 4 and a.coins >= 1 and not w.places[a.pursuit.site].restricted:
        options[4] = (
            f"spend one {w.currency} at {a.pursuit.site} toward your own goal, with {a.pursuit.efforts} of four sessions complete"
        )
    return options


def preference(a: Person, available: dict[int, str], draw: int) -> int:
    if any(x.severity in ("critical", "severe") for x in a.wounds):
        return 1
    if a.coins < 2:
        return 0
    # Personal evidence changes what someone is willing to repeat, even with identical draws.
    if a.beliefs and a.beliefs[-1].status in ("disputed", "false"):
        return 4 if 4 in available else 0
    if a.beliefs and a.beliefs[-1].source == "witness" and a.beliefs[-1].status == "witnessed":
        return 2 if 2 in available else 1
    return draw if draw in available else 0


def pursue(w: World, t: Turn, name: str) -> None:
    a = w.people[name]
    goal = a.pursuit
    assert goal and goal.efforts < 4 and a.coins > 0
    a.place = goal.site
    a.plan = "personal project"
    a.coins -= 1
    goal.efforts += 1
    witnesses = [n for n, p in w.people.items() if p.alive and p.place == goal.site]
    if goal.efforts == 4:
        w.places[goal.site].detail += " " + goal.change
        a.milestones.append(goal.recollection)
        t.emit(w, "PersonalProjectCompleted", goal.change, name, witnesses)
    else:
        t.emit(w, "PersonalProjectWork", goal.activity, name, witnesses)


def visible_activity(w: World) -> str:
    if w.at % DAY >= 19 * 3600:
        return ""
    return " ".join(
        a.pursuit.activity
        for name, a in w.people.items()
        if name != w.player
        and a.alive
        and a.place == w.pc.place
        and a.plan == "personal project"
        and a.pursuit
        and a.pursuit.site == a.place
        and a.pursuit.efforts < 4
    )
