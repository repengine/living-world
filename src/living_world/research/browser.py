"""Separate local readers. The campaign only renders the selected observer's history."""

from collections.abc import Callable
from html import escape

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse

from ..application.journal import Ledger
from ..browser.pages import PAGE_SIZE, _app, _event, _html, _links, _options, _query
from ..domain.state import DAY, Event, timestamp
from ..simulation.economy import report as economy_report

TABS = ("Overview", "Timeline", "People", "Economy", "Institutions", "Usage")


def _tree(value: object) -> str:
    """Display private operator records without embedding raw script or JSON."""
    if isinstance(value, dict):
        if not value:
            return "—"
        cells = []
        for key, v in value.items():
            label = escape(str(key).replace("_", " "))
            nested = _tree(v)
            if isinstance(v, (dict, list)) and v:
                nested = f"<details><summary>{len(v)} entries</summary>{nested}</details>"
            cells.append(f"<dt>{label}</dt><dd>{nested}</dd>")
        return "<dl>" + "".join(cells) + "</dl>"
    if isinstance(value, list):
        return "<ol>" + "".join(f"<li>{_tree(x)}</li>" for x in value) + "</ol>" if value else "—"
    return "—" if value is None or value == "" else escape(str(value))


def _loss_window(a: Ledger, line: str, loss: Event, link: Callable[[int], str]) -> str:
    """Private, bounded context. Only explicit source edges support causal claims."""
    start = max(0, loss.at - 30 * DAY)
    limit = 4096
    prior = a.history(line, before=loss.number, limit=limit + 1)
    groups: dict[str, list[Event]] = {
        "Warnings and constraints": [],
        "Choices and requests": [],
        "Local orders and supply": [],
    }
    for e in prior[-limit:]:
        if e.at < start:
            continue
        if e.actor == loss.actor and e.kind in {
            "starvation risk",
            "thirst risk",
            "shortage causes",
            "health warning",
            "illness",
            "recovered",
            "malnutrition",
        }:
            groups["Warnings and constraints"].append(e)
        elif e.town == loss.town and e.kind in {
            "supply decision",
            "grain order",
            "water rights",
            "water order",
            "unfilled order",
            "waterworks",
        }:
            groups["Local orders and supply"].append(e)
        elif (
            e.actor == loss.actor
            and e.kind
            in {
                "decision",
                "deliberation",
                "obstacle",
                "appeal",
                "petition",
                "testimony",
                "lodging request",
                "lodging reply",
                "unmet",
                "resolved",
                "stay",
                "unkept word",
                "missed delivery",
            }
        ) or (
            loss.actor in e.audience
            and e.kind
            in {
                "assistance",
                "refusal",
                "volunteer",
                "explanation",
                "extension",
                "food aid",
                "water aid",
                "aid",
            }
        ):
            groups["Choices and requests"].append(e)
    body = [
        "<h3>Before the death</h3>",
        "<p>Selected records from the preceding 30 days. A nearby order may have been unknown "
        "to this resident. Check the witnesses and causes before attributing a loss.</p>",
    ]
    if len(prior) > limit and prior[0].at >= start:
        body.append(f"<p>Partial window. Earlier records continue at {link(prior[0].number)}.</p>")
    for title, rows in groups.items():
        body.append(f"<details><summary>{title} ({len(rows)})</summary>")
        for row in rows:
            evidence = ""
            if row.kind == "shortage causes":
                limits = [k for k in row.changes if k not in {"missed", "dry"}]
                evidence = f"<p>{escape(', '.join(limits))}</p>"
            body.append(f"{link(row.number)}{_event(row, '')}{evidence}")
        body.append("</details>")
    return "".join(body)


def _trace(a: Ledger, line: str, before: int, event: int) -> str:
    def link(number: int) -> str:
        return f'<a href="{_query(line=line, tab="Timeline", event=number)}">Event {number}</a>'

    if event:
        row = a.history(line, before=event + 1, limit=1)
        if not row or row[0].number != event:
            raise HTTPException(404)
        e = row[0]
        causes = " · ".join(map(link, e.causes)) or "No recorded cause."
        actor = (
            f'<a href="{_query(line=line, tab="People", person=e.actor)}">{escape(e.actor)}</a>'
            if e.actor
            else "World"
        )
        return f"""<p><a href="{_query(line=line, tab="Timeline")}">← Full timeline</a></p>
        <h2>Event {event} · {actor}</h2>{_event(e, "")}
        <h3>Causes</h3><p>{causes}</p>
        {_loss_window(a, line, e, link) if e.kind == "death" else ""}
        {_tree(dict(town=e.town, audience=e.audience, changes=e.changes, until=timestamp(e.until) if e.until else None, urgent=e.urgent))}"""
    rows = a.history(line, limit=PAGE_SIZE + 1, before=before or None)
    body = "".join(
        f"""<article class="moment"><p class="byline">{link(e.number)} · {timestamp(e.at)} · {escape(e.kind)}</p>
        <p><strong>{escape(e.actor or "World")}</strong> · {escape(e.text)}</p></article>"""
        for e in reversed(rows[-PAGE_SIZE:])
    )
    if len(rows) > PAGE_SIZE:
        body += f'<a href="{_query(line=line, tab="Timeline", before=rows[-PAGE_SIZE].number)}">Earlier events →</a>'
    return body or "<p>No events recorded.</p>"


def _picker(label: str, key: str, items: list[str], choice: str, **keep: str) -> str:
    fixed = "".join(f'<input type="hidden" name="{k}" value="{escape(v)}">' for k, v in keep.items())
    return f"""<form method="get" class="picker">{fixed}
    <label>{label}<select name="{key}">{_options(items, choice)}</select></label><button>Show {label.lower()}</button></form>"""


def inspector(a: Ledger, line: str) -> FastAPI:
    """Read-only research surface on its own port. Never mounted on the player."""
    app = _app()
    default = line

    @app.get("/")
    def operator(
        line: str = default, tab: str = "Overview", person: str = "", before: int = 0, event: int = 0
    ) -> HTMLResponse:
        lines = a.lines()
        if line not in lines or tab not in TABS or min(event, before) < 0:
            raise HTTPException(404)
        rev, w = a.load(line)
        nav = _links({t: t for t in TABS}, tab, lambda key: _query(line=line, tab=key))
        head = f"""<div class="operator-head"><div><p class="kicker">Private research · spoilers</p>
        <h1>{escape(tab)}</h1><p>{timestamp(w.at)} · Revision {rev}</p></div>
        {_picker("Branch", "line", lines, line, tab=tab)}</div>"""
        if tab == "Timeline":
            if max(event, before) > w.serial + 1:
                raise HTTPException(404)
            body = f"""<form class="picker" method="get"><input type="hidden" name="line" value="{escape(line)}"><input type="hidden" name="tab" value="Timeline">
            <label>Event number<input name="event" type="number" min="1" required></label><button>Find event</button></form>"""
            body += _trace(a, line, before, event)
        elif tab == "People":
            name = person or next(iter(w.living() or sorted(w.people)), "")
            if name not in w.people:
                raise HTTPException(404)
            body = _picker("Resident", "person", sorted(w.people), name, line=line, tab=tab)
            p = w.people[name]
            status = "Deceased" if not p.alive else "Away" if p.away else p.town
            body += f"""<h2>{escape(name)}</h2>
            <p>{escape(status)} · {escape(p.work)} · {p.age} years old</p>
            {_tree(dict(goal=p.goal, health=p.health, missed_meals=p.hunger, needs=p.needs, household=p.home, coins=p.coins, debts=p.debts, skills=p.skills, relationships={k: v.model_dump() for k, v in p.bonds.items()}))}
            <details><summary>Complete private record</summary>{_tree(p.model_dump())}</details>"""
            body += "<h2>Viewpoint</h2>" + "".join(
                f'<a href="{_query(line=line, tab="Timeline", event=e.number)}">Event {e.number}</a>'
                + _event(e, name)
                for e in reversed(a.history(line, viewer=name, limit=16))
            )
        elif tab == "Economy":
            body = _tree(economy_report(w))
        elif tab == "Institutions":
            body = _tree(w.civic.model_dump())
        elif tab == "Usage":
            body = _tree(a.usage(line))
        else:
            body = f"""<h2>{escape(line)}</h2>""" + _tree(
                dict(
                    residents=len(w.living()),
                    weather=w.weather,
                    season=w.season,
                    events=w.serial,
                    player=w.player or "Observer",
                    work="Pending" if a.pending(line) else "Saved",
                    inference="Local" if w.local else "Offline",
                    seed=w.seed,
                    edition=w.edition,
                    treasury=w.treasury,
                    active={n: t.model_dump() for n, t in w.tasks.items()},
                    society=w.society.model_dump(),
                )
            )
        return _html(tab, nav, head + f'<section class="ledger">{body}</section>', operator=True)

    return app
