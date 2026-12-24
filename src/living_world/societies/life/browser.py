"""The player and the omniscient archive are deliberately separate applications."""

from html import escape
from pathlib import Path
from sqlite3 import IntegrityError
from urllib.parse import parse_qs

from fastapi import FastAPI, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import HTMLResponse

from ...domain import Invalid
from ...domain.inference import Unavailable
from ...persistence import Conflict
from ..archive import EVENTS
from ..engine import Ask
from ..model import Command, Event
from ..region.report import inspector
from ..region.state import H
from ..reports import journal
from . import knowledge, people, social
from .engine import choices
from .journal import Ledger
from .play import inquiry, menu, scene, timestamp
from .report import usage
from .routing import describe_for


def inspect(a: Ledger) -> FastAPI:
    return inspector(
        a,
        history_usage=lambda line, rev: usage(journal(a, line, rev)[1]),
        active=lambda w: {n: t.model_dump() for n, t in w.activities.items()},
        decision_kinds=("decision", "choice", "failed", "reflection"),
        tab_data={
            "Viewpoint": lambda w, n: dict(
                context=people.context(w, n),
                knowledge=knowledge.context(w, n),
                observed={k: v.model_dump() for k, v in w.material.observations[n].items()},
            ),
            "Relationships": lambda w, n: (
                w.social.model_dump(include={"bonds": {n}})
                | {"appointments": [x.model_dump() for x in social.appointments(w, n)]}
            ),
            "Choices": lambda w, n: [
                dict(
                    action=describe_for(w, n, x),
                    score=x.score,
                    components=x.components,
                    requires_personal_decision=not x.familiar,
                )
                for x in choices(w, n)
            ],
            "Needs": lambda w, n: w.minds[n].model_dump(),
            "Skills": lambda w, n: {k: v.model_dump() for k, v in w.material.skills[n].items()},
            "Economy": lambda w, n: dict(
                coins=w.people[n].coins,
                debts=w.people[n].debts,
                stock=w.inventories[n],
                wages=w.people[n].wage_due,
                prices=w.material.prices,
                treasury=w.material.treasury,
                issued=w.material.issued,
            ),
            "Objects": lambda w, n: {
                k: v.model_dump()
                for k, v in w.material.works.items()
                if n in w.titles[k].users or w.goods[k].owner == n
            },
            "Records": lambda w, n: [x.model_dump() for x in knowledge.visible(w, n)],
            "Beliefs": lambda w, n: [x.model_dump() for x in w.beliefs[n]],
        },
    )


def visible_rows(a: Ledger, line: str, rev: int, n: str) -> list[Event]:
    with a.connect() as db:
        rows = db.execute(
            "SELECT events FROM frames WHERE line=? AND rev<=? ORDER BY rev DESC LIMIT 40", (line, rev)
        ).fetchall()
    return [
        e
        for row in reversed(rows)
        for e in EVENTS.validate_json(row[0])
        if n in e.audience
        and e.kind not in {"scheduled", "choice", "started", "continued", "routine", "decision"}
    ]


STYLE = Path(__file__).with_name("play.css").read_text()


def options(values: list[str]) -> str:
    return "".join(f"<option>{escape(x)}</option>" for x in values)


def render(a: Ledger, line: str, message: str = "") -> str:
    rev, w = a.load(line)
    n = w.player
    if not n:
        raise Invalid("Use enter first")
    p = w.people[n]
    events = visible_rows(a, line, rev, n)
    log = "".join(
        f"<li><small>{timestamp(e.at)} · {escape(e.kind)}</small><br>{escape(e.text)}</li>"
        for e in events[-18:]
    )
    checks = [e.check for e in events if e.check]
    compact = "".join(
        f"<p>resolved-by-engine · {escape(c.trigger)} · {c.total} · {escape(c.result)}</p>"
        for c in checks[-1:]
    )
    mechanics = "".join(
        f"<p>{escape(c.trigger)} · {escape(c.expression)} = {c.total} · {escape(c.delta)}<br>Dice {escape(str(c.dice))} · seed {c.seed} · {escape(str(c.input))}</p>"
        for c in checks
    )
    personal = escape(inquiry(w, "inventory") + " " + inquiry(w, "schedule"))
    papers = escape(inquiry(w, "papers"))
    schedule = " · ".join(f"{h:02}:00 {name}" for h, name in sorted(p.habits.items()))
    successor = (
        '<label>Continue as an established resident<input name="successor"></label>'
        if not p.alive and not w.ended
        else ""
    )
    status = f"Your current activity is {escape(p.current)}." if p.current else ""
    contacts = options(social.present(w, n))
    actions = "".join(f"<li>{escape(describe_for(w, n, x))}</li>" for x in menu(w))
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Harbour journal</title><style>{STYLE}</style></head>
    <body><main><header><small>{timestamp(w.at)} · {escape(w.sites[p.place])}</small><h1>{escape(n)} at {escape(p.place)}</h1></header>
    <p class="lead">{escape(scene(w))}</p>{compact}<p role="status">{escape(message)}</p>
    <form method="post"><input type="hidden" name="revision" value="{rev}">
    <div><label>Mode<select name="kind">{options(["Action", "Say", "Inquiry", "Wait", "Direction", "Resume"])}</select></label>
    <label>Listener<select name="target"><option value="">—</option>{contacts}</select></label></div>
    <label>Your words, action or hours to wait<textarea rows="3" maxlength="2000" name="text"></textarea></label>
    <button>Continue</button></form>
    <details><summary>Available actions</summary><p>Try “walk to Quay”, “rest for 2 hours”, “interrupt”, “resume”, “authorize routines” or “choose 1”. Add your own words after a numbered speech choice. Use Direction for “I intend to …”.</p><ol>{actions}</ol></details>
    <details><summary>Possessions and plans</summary><p>{personal} {status}</p></details>
    <details><summary>People and skills</summary><p>{escape(inquiry(w, "contacts"))}</p><p>{escape(inquiry(w, "skills"))}</p>
    <p>With a listener selected, use Action and “confide” followed by a short phrase to keep those words out of their generated speech and writing.</p>
    <p>To arrange a meeting, select a listener and use Action. Try “offer 1 food for 2 coins in 3 hours: Shall I bring you supper?” You can also offer a lesson or a loan. Both people must agree and show up.</p></details>
    <details><summary>Getting around</summary><p>{escape(inquiry(w, "destinations"))}</p>
    <p>Use “walk to” and a place name. Wait for travel to finish.</p></details>
    <details><summary>Local records</summary><p>{papers}</p><p>Use “read” and a title, “copy TITLE as TITLE” or “write to NAME: …”.</p></details>
    <details><summary>Daily routine</summary><p>{escape(schedule)}</p><p>Routine is {"authorized" if p.standing else "paused"}. Use “schedule work at 8”, “authorize routines” or “revoke routines”.</p></details>
    <details><summary>Branch this story</summary><form method="post"><input type="hidden" name="kind" value="fork"><input type="hidden" name="revision" value="{rev}">
    <label>New story name<input required name="text" maxlength="48"></label><label>Revision to keep<input type="number" name="base" min="1" max="{rev}" value="{rev}"></label>{successor}
    <button>Open branch</button></form></details>
    <details><summary>Mechanics</summary>{mechanics or "No recent checks."}</details>
    <h2>Journal</h2><ol class="journal">{log}</ol></main></body></html>"""


def player(a: Ledger, line: str, ask: Ask | None = None) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])

    @app.get("/", response_class=HTMLResponse)
    def home() -> str:
        return render(a, line)

    @app.post("/", response_class=HTMLResponse)
    async def turn(request: Request) -> HTMLResponse:
        nonlocal line
        if request.headers.get("origin") != str(request.base_url).rstrip("/"):
            return HTMLResponse("Use the local player.", 403)
        data = parse_qs((await request.body()).decode())
        try:
            expected = int(data["revision"][0])
            mode = data["kind"][0].lower()
            words = data.get("text", [""])[0].strip()
            target = data.get("target", [""])[0]
            if mode == "fork":
                if not words or len(words) > 48 or a.load(line)[0] != expected:
                    raise Invalid("Choose a name on the current revision")
                base = int(data["base"][0])
                if not 1 <= base <= expected:
                    raise Invalid("Select an existing player revision")
                who = data.get("successor", [""])[0].strip()
                if who:
                    a.enter(line, words, actor=who, rev=base)
                else:
                    a.fork(line, words, base)
                line = words
                return HTMLResponse(render(a, line, "Opened " + line))
            if mode not in {"wait", "action", "direction", "inquiry", "say", "resume"}:
                raise Invalid("Unsupported mode")
            _, w = a.load(line)
            until = 0
            if mode == "wait":
                hours = int(words)
                if not 1 <= hours <= 24 * 365:
                    raise Invalid("Choose between one hour and one year")
                until = w.at + H * hours
            cmd = (
                None
                if mode == "resume"
                else Command.model_validate(dict(kind=mode, text=words, target=target, until=until))
            )
            a.run(line, cmd, ask=ask, expected=expected)
            return HTMLResponse(render(a, line))
        except IntegrityError:
            return HTMLResponse(render(a, line, "Choose another story name."), 409)
        except (Invalid, Conflict, Unavailable, ValueError, KeyError) as exc:
            return HTMLResponse(render(a, line, str(exc)), 409)

    return app
