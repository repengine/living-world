"""Read-only local development server. Never mounted in the ordinary game."""

import json
from html import escape
from urllib.parse import urlencode

from fastapi import FastAPI
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import HTMLResponse

from ..domain import DAY
from .archive import Archive
from .meter import Meter
from .minds import perspective
from .reports import journal, report

STYLE = """
:root{font:16px/1.6 system-ui;color:#183739;background:#f7f5ec}
body{margin:0}header{background:#123b3d;color:#fff;padding:1.2rem 5vw}
main{max-width:1100px;margin:auto;padding:1rem 5vw}h1,h2{font-family:Georgia,serif;font-weight:normal}
h1{font-size:2.1rem;margin:0}a{color:#00625a;text-underline-offset:4px}
nav{display:flex;flex-wrap:wrap;gap:.45rem;margin:1rem 0}
nav a{background:white;border:1px solid #ced7cf;padding:.28rem .65rem;text-decoration:none;border-radius:4px}
nav a[aria-current=true],nav a:hover{background:#175952;color:white}
article,details{background:#fff;border:1px solid #e0dfd5;border-left:3px solid #bd8444;padding:.75rem 1rem;margin:.65rem 0}
pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:.9rem}
.strip,.homes{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:.7rem}
.homes{grid-template-columns:repeat(auto-fit,minmax(min(100%,290px),1fr))}
.strip strong{display:block;font:2rem Georgia,serif}article{overflow-wrap:anywhere}h3{margin:.4rem 0}
small{letter-spacing:.045em;text-transform:uppercase}summary{cursor:pointer}aside{color:#745334}
"""
TABS = [
    "Overview",
    "Timeline",
    "Residents",
    "Relationships",
    "Knowledge",
    "Institutions",
    "Economy",
    "Scheduler",
    "Decisions",
    "Usage",
    "Compare",
    "Consistency",
]


def pretty(value: object) -> str:
    return "<pre>" + escape(json.dumps(value, indent=2, ensure_ascii=False)) + "</pre>"


def inspector(a: Archive, m: Meter) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])

    @app.get("/", response_class=HTMLResponse)
    def page(
        line: str = "",
        tab: str = "Overview",
        person: str = "",
        event: int = 0,
        rev: int | None = None,
        offset: int = 0,
        other: str = "",
    ) -> str:
        with a.connect() as db:
            lines = [x[0] for x in db.execute("SELECT name FROM lines ORDER BY name")]
            pending = [dict(x) for x in db.execute("SELECT line,rev,paused FROM pending")]
        html = f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Greyhaven · Inspector</title><style>{STYLE}</style><header><small>World inspector · private records · spoilers</small><h1>Society laboratory</h1></header><main>'
        html += (
            "<nav>"
            + "".join(
                f'<a href="?{urlencode(dict(line=branch))}">{escape(branch)}</a>' for branch in lines
            )
            + "</nav>"
        )
        if not lines:
            return html + "<p>Create a branch in the CLI to begin.</p>" + pretty(m.report())
        line = line if line in lines else lines[0]
        rev, w = a.load(line, rev)

        def link(label: str, dest: str, **extra: str | int) -> str:
            q = urlencode(dict(line=line, rev=rev, tab=dest, **extra))
            return f'<a aria-current="{str(label == tab or label == person).lower()}" href="?{escape(q)}">{escape(label)}</a>'

        html += f"<h2>{escape(line)} · Day {w.at // DAY + 1} · {len(w.people)} residents</h2><aside>Revision {rev} · {escape(w.weather)} · {'live' if w.routes else 'offline fixture'}</aside>"
        html += "<nav>" + "".join(link(t, t) for t in TABS) + "</nav>"
        if person not in w.people:
            person = next(iter(w.people))
        if tab in {"Residents", "Relationships", "Knowledge"}:
            html += "<nav>" + "".join(link(n, tab, person=n) for n in w.people) + "</nav>"
            x = w.people[person]
            html += f"<h2>{escape(person)}</h2><article>{escape(x.history)}</article>"
            if tab == "Knowledge":
                html += pretty(json.loads(perspective(w, person)))
            elif tab == "Relationships":
                html += pretty(
                    dict(ties=x.ties, opinions=x.opinions, promises=x.promises, partner=x.partner)
                )
            else:
                html += pretty(x.model_dump())
        elif tab in {"Timeline", "Decisions", "Economy"}:
            events, answers = journal(a, line, rev)
            if tab == "Decisions":
                html += "".join(
                    f"<details><summary>{escape(str(r['actor']))} · {r['role']} · {r['time']}s</summary>{pretty(r)}</details>"
                    for r in answers[::-1][offset : offset + 50]
                )
            else:
                if tab == "Economy":
                    html += pretty(
                        dict(stock=w.stock, treasury=w.treasury, assets=w.assets, offers=w.offers)
                    )
                stream = [
                    e
                    for e in reversed(events)
                    if (not event or e.number == event) and (tab != "Economy" or e.changes)
                ]
                for e in stream[offset : offset + 50]:
                    html += (
                        "<article>"
                        + link(f"#{e.number}", "Timeline", event=e.number)
                        + f" · Day {e.at // DAY + 1} · {escape(e.actor)} · {escape(e.kind)}<br>{escape(e.text)}"
                    )
                    if event:
                        html += (
                            pretty(e.model_dump())
                            + "Causes "
                            + " ".join(link(str(c), "Timeline", event=c) for c in e.causes)
                        )
                        html += "<br>Consequences " + " ".join(
                            link(str(x.number), "Timeline", event=x.number)
                            for x in events
                            if event in x.causes
                        )
                    html += "</article>"
            html += (
                "<nav>"
                + link("Newer", tab, offset=max(0, offset - 50))
                + link("Older", tab, offset=offset + 50)
                + "</nav>"
            )
        elif tab == "Institutions":
            html += pretty({n: g.model_dump() for n, g in w.groups.items()})
        elif tab == "Usage":
            html += pretty(m.report())
        elif tab == "Scheduler":
            html += pretty(
                dict(
                    pending=pending,
                    shipment=w.shipment,
                    agents={n: (x.next_at, x.trigger, x.arrival) for n, x in w.people.items()},
                    deliveries=[p.model_dump() for p in w.parcels],
                )
            )
        elif tab == "Compare":
            html += "<nav>" + "".join(link(n, tab, other=n) for n in lines if n != line) + "</nav>"
            if other in lines:
                _, b = a.load(other)
                cutoff = min(b.at, w.at)

                def aligned(branch: str) -> int:
                    with a.connect() as db:
                        result = db.execute(
                            "SELECT max(rev) FROM frames WHERE line=? AND at<=?", (branch, cutoff)
                        ).fetchone()[0]
                        return int(result or 0)

                _, w = a.load(line, min(rev, aligned(line)))
                _, b = a.load(other, aligned(other))
                html += "<p>Compared at the latest common elapsed time. Dates below are in seconds.</p>"
                html += pretty(
                    dict(
                        stock=[w.stock, b.stock],
                        times=[w.at, b.at],
                        differences=[n for n, x in w.people.items() if x != b.people.get(n)],
                        facts=[w.facts, b.facts],
                    )
                )
        elif tab == "Consistency":
            w.check()
            html += (
                "<p>Current resident and institution references validate. Run CLI replay for complete verification.</p>"
                + pretty(pending)
            )
        else:
            data = report(a, line, rev)
            html += '<section class="strip">'
            for title, key in [
                ("Alive", "living"),
                ("Decisions", "decisions"),
                ("Repeated", "repeated"),
                ("Stores", "stocks"),
                ("Promises", "pending_promises"),
            ]:
                html += f"<article><small>{title}</small><strong>{data[key]}</strong></article>"
            html += '</section><h2>Households</h2><div class="homes">'
            for home in sorted({x.home for x in w.people.values()}):
                html += "<article><h3>" + escape(home) + "</h3>"
                for n, resident in w.people.items():
                    if resident.home == home:
                        html += link(n, "Residents", person=n) + " · " + escape(resident.work) + "<br>"
                html += "</article>"
            html += "</div><h2>Evidence</h2>"
            html += (
                "<article>"
                + pretty(
                    {
                        k: v
                        for k, v in data.items()
                        if k not in ("events", "answers", "knowledge", "institutions")
                    }
                )
                + "</article>"
            )
        return html + "</main></html>"

    return app
