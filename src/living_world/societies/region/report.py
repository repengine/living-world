"""Private inspection. Timeline and person views use the same accepted records as the CLI."""

import json
from collections import Counter
from collections.abc import Callable
from html import escape
from urllib.parse import urlencode

from fastapi import FastAPI
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import HTMLResponse

from ...domain import Invalid, digest
from ..archive import Journal
from ..inspector import STYLE, pretty
from ..reports import journal
from .state import H, Region
from .trial import LINE, Repeat
from .views import perspective


def report[W: Region](a: Journal[W], name: str, revision: int | None = None) -> dict[str, object]:
    rev, w = a.load(name, revision)
    w.check()
    events, replies = journal(a, name, rev)
    invalid = [
        e.number
        for j, e in enumerate(events, 1)
        if e.number != j
        or e.at > w.at
        or any(i >= j or i < 1 for i in e.causes)
        or not set(e.audience) <= w.people.keys()
    ]
    if invalid or len(events) != w.serial:
        raise Invalid("Broken event trace")
    with a.connect() as db:
        waiting = db.execute("SELECT COUNT(*) FROM work WHERE line=?", (name,)).fetchone()[0]
    settlements = {}
    for town in w.stock:
        members = {n for n, p in w.people.items() if p.birthplace == town}
        cohort = [e for e in events if e.actor in members]
        settlements[town] = dict(
            population=len(members),
            quiet=sorted(members - {e.actor for e in cohort if e.kind == "choice"}),
            reviews=sum(e.kind == "choice" for e in cohort),
            events=Counter(e.kind for e in cohort),
            production=sum(e.changes["food"] for e in cohort if e.kind == "output"),
            shortfalls=sum(w.people[n].shortfalls for n in members),
            stores=w.stock[town],
        )
    return dict(
        revision=rev,
        seconds=w.at,
        seed=w.seed,
        hash=digest(w),
        by_birthplace=settlements,
        events=Counter(e.kind for e in events),
        cash=w.cash(),
        food=w.food(),
        production=w.production,
        consumption=w.consumption,
        spoilage=w.lost,
        published=Counter(str(r["role"]) for r in replies),
        unpublished=waiting,
        checks=[e.model_dump() for e in events if e.check],
        choices_with_evidence=sum(e.kind == "choice" and bool(e.causes) for e in events),
        ongoing={n: p.task.kind for n, p in w.people.items() if p.task},
        correspondence=Counter(x.status for x in w.letters),
        decisions=replies,
    )


TABS = ("Settlements", "People", "Viewpoint", "Timeline", "Decisions", "Authority", "Facts", "Usage")


def inspector[W: Region](
    a: Journal[W],
    *,
    tab_data: dict[str, Callable[[W, str], object]] | None = None,
    usage: Callable[[], dict[str, object]] | None = None,
    live_line: str = LINE,
    history_usage: Callable[[str, int], dict[str, object]] | None = None,
    decision_kinds: tuple[str, ...] = ("choice", "wake", "reflection"),
    active: Callable[[W], object] | None = None,
) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])

    @app.get("/", response_class=HTMLResponse)
    def page(
        line: str = "",
        tab: str = "Settlements",
        person: str = "",
        rev: int | None = None,
        event: int = 0,
        offset: int = 0,
    ) -> str:
        with a.connect() as db:
            lines = [x[0] for x in db.execute("SELECT name FROM lines ORDER BY name")]
        if not lines:
            return "Create a region first."
        if line not in lines:
            line = lines[0]
        rev, w = a.load(line, rev)

        def link(title: str, section: str, **opts: int | str) -> str:
            args = dict(line=line, tab=section, rev=rev)
            args.update(opts)
            return f'<a href="?{escape(urlencode(args))}" aria-current="{str(title in (tab, person)).lower()}">{escape(title)}</a>'

        html = f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Regional journal</title><style>{STYLE}</style><header><small>Private simulation records · spoilers</small><h1>Greyhaven &amp; Alderwick</h1></header><main>'
        html += (
            "<nav>"
            + "".join(f'<a href="?{urlencode(dict(line=k))}">{escape(k)}</a>' for k in lines)
            + "</nav>"
        )
        html += f"<p>Day {1 + w.at // 86400} · {w.at // H % 24:02d}:{w.at // 60 % 60:02d} · revision {rev} · seed {w.seed}</p>"
        html += (
            "<nav>" + "".join(link(k, k) for k in dict.fromkeys([*TABS, *(tab_data or {})])) + "</nav>"
        )
        if rev:
            html += link("Earlier", tab, rev=rev - 1, person=person)
        html += " · " + f'<a href="?{urlencode(dict(line=line, tab=tab, person=person))}">Latest</a>'
        if tab in ("People", "Viewpoint") or tab_data and tab in tab_data:
            html += "<nav>" + "".join(link(n, tab, person=n) for n in w.people) + "</nav>"
            n = person if person in w.people else next(iter(w.people))
            html += (
                "<h2>"
                + escape(n)
                + "</h2>"
                + pretty(
                    tab_data[tab](w, n)
                    if tab_data and tab in tab_data
                    else json.loads(perspective(w, n))
                    if tab == "Viewpoint"
                    else w.people[n].model_dump(exclude_defaults=True)
                )
            )
        elif tab == "Authority":
            html += pretty({k: g.model_dump() for k, g in w.offices.items()}) + pretty(
                [x.model_dump(exclude_defaults=True) for x in w.letters]
            )
        elif tab == "Facts":
            html += pretty({k: f.model_dump() for k, f in w.facts.items()}) + pretty(
                {k: b.model_dump() for k, b in w.goods.items()}
            )
        elif tab == "Usage":
            html += pretty(
                history_usage(line, rev)
                if history_usage
                else (usage() if usage else Repeat(a.path.parent.parent).usage())
                if line == live_line
                else {"attempts": 0, "mode": "offline"}
            )
        elif tab in ("Timeline", "Decisions"):
            events, _ = journal(a, line, rev)
            rows = [
                e
                for e in events
                if (tab == "Timeline" or e.kind in decision_kinds)
                and (not event or e.number == event or event in e.causes)
            ]
            if tab_data:
                html += (
                    "<nav>"
                    + link("Everyone", tab)
                    + "".join(link(n, tab, person=n) for n in w.people)
                    + "</nav>"
                )
                if person:
                    rows = [e for e in rows if person in e.audience or person == e.actor]
            for e in rows[offset : offset + 50]:
                html += f"<article>{link(str(e.number), 'Timeline', event=e.number)} · {e.at // H:02d}:{e.at // 60 % 60:02d} · {escape(e.actor)} · {escape(e.kind)}<p>{escape(e.text)}</p>"
                html += "Causes " + " ".join(link(str(i), "Timeline", event=i) for i in e.causes)
                html += pretty(e.changes) if e.changes else ""
                if e.check:
                    html += pretty(e.check.model_dump())
                html += "</article>"
            if offset + 50 < len(rows):
                html += link("More", tab, offset=offset + 50, event=event, person=person)
        else:
            html += '<div class="homes">'
            for town in w.stock:
                html += f"<article><small>{escape(w.weather[town])} · {w.stock[town]} supplies</small><h2>{escape(town)}</h2>"
                for site, area in w.sites.items():
                    if area == town:
                        html += (
                            "<h3>"
                            + escape(site)
                            + "</h3>"
                            + " · ".join(
                                link(n, "People", person=n)
                                for n, p in w.people.items()
                                if p.place == site
                                and not p.task
                                and (not active or (p.alive and not p.destination))
                            )
                        )
                html += "</article>"
            html += "</div><h2>Work and travel in progress</h2>"
            for n, p in w.people.items():
                if p.task:
                    html += f"<p>{escape(n)} · {escape(p.task.kind)} {escape(p.task.choice.travel)} · due {p.task.due / H:.2f} h</p>"
            if active:
                html += pretty(active(w))
            stats = report(a, line, rev)
            del stats["decisions"]
            html += pretty(stats)
        return html + "</main></html>"

    return app
