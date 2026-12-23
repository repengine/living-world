"""Separate local readers. The campaign only renders the selected observer's history."""

from collections.abc import Awaitable, Callable
from html import escape
from pathlib import Path
from sqlite3 import IntegrityError
from threading import Lock
from urllib.parse import parse_qs, urlencode

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from starlette.concurrency import run_in_threadpool

from ..application.journal import Ledger
from ..domain.state import DAY, Command, Conflict, Event, H, Invalid, World, timestamp
from ..providers import Unavailable
from ..simulation import play
from ..simulation.economy import report as economy_report

ASSETS = Path(__file__).parent
LANDSCAPE = (ASSETS / "horizon.svg").read_text()
PAGES = {"scene": "Scene", "notebook": "Notebook", "journal": "Journal", "branches": "Branches"}
TABS = ("Overview", "Timeline", "People", "Economy", "Institutions", "Usage")
MODES = {
    "action": ("Act", "Describe what you try to do.", "What do you do?"),
    "say": ("Speak", "Choose someone nearby. Write your own words.", "What do you say?"),
    "inquiry": ("Ask", "Look up what you can know from here.", "What do I carry?"),
    "wait": ("Wait", "Give a duration or a stopping point.", "2 hours"),
    "direction": ("Direction", "Establish a compatible detail about your own life.", "I intend to …"),
    "watch": (
        "Watch",
        "Pause on a word or event you can observe. Use “clear” to stop.",
        "food shortage",
    ),
    "order": (
        "Standing order",
        "Schedule a task, authorize routines or revoke routines.",
        "in 3 hours, work hearth",
    ),
}
PAGE_SIZE = 25


def _app() -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])

    @app.middleware("http")
    async def private(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        response.headers.update(
            {
                "Cache-Control": "no-store",
                "Referrer-Policy": "same-origin",
                "X-Content-Type-Options": "nosniff",
                "Content-Security-Policy": "default-src 'none'; style-src 'self'; script-src 'self'; img-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'",
            }
        )
        return response

    @app.get("/book.css")
    def css() -> Response:
        return Response((ASSETS / "book.css").read_text(), media_type="text/css")

    return app


def _html(
    title: str, nav: str, content: str, *, operator: bool = False, status: int = 200
) -> HTMLResponse:
    brand = "Community archive" if operator else "The Living World"
    enhancement = "" if operator else '<script defer src="/book.js"></script>'
    return HTMLResponse(
        f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)} · {brand}</title><link rel="stylesheet" href="/book.css">{enhancement}</head>
<body class="{"operator" if operator else "campaign"}"><a class="skip" href="#main">Skip to content</a>
<header class="mast"><div class="wrap">
<div class="brand"><svg viewBox="0 0 44 44" width="40" height="40" fill="none" stroke="currentColor" aria-hidden="true">
<circle cx="22" cy="22" r="16"/><path d="M22 0v6m22 16h-6M0 22h6m16 16v6M9 9l3 3m20 0 3-3m-3 23 3 3M9 35l3-3"/>
<path d="m30 7-4 18-12 12 4-18Z"/><path d="m30 7-4 18-8-6Z" fill="currentColor"/></svg>{brand}</div>{nav}
</div></header><main id="main" class="wrap">{content}</main></body></html>""",
        status_code=status,
    )


def _query(**params: str | int) -> str:
    return "/?" + escape(urlencode(params))


def _links(items: dict[str, str], active: str, href: Callable[[str], str]) -> str:
    links = []
    for key, label in items.items():
        current = ' aria-current="page"' if active == key else ""
        links.append(f'<a href="{href(key)}"{current}>{escape(label)}</a>')
    return '<nav aria-label="Sections">' + "".join(links) + "</nav>"


def _options(names: list[str], selected: str = "") -> str:
    return "".join(f"<option{' selected' if x == selected else ''}>{escape(x)}</option>" for x in names)


def _hero(w: World) -> str:
    person = w.people.get(w.player)
    town = person.town if person else w.towns[0]
    place = person.site if person else "Choose a life"
    hour = w.at // H % 24
    light = "night" if hour < 5 or hour >= 20 else "gold" if hour < 9 or hour >= 16 else "day"
    context = f"{person.name} · {town}" if person else "A new story"
    conditions = ""
    if person:
        if person.away:
            place, context = "Beyond the region", person.name
        elif w.player in w.travel:
            place = "On the road"
        elif person.alive:
            conditions = w.weather.get(town, "")
    weather = f" · {conditions}" if conditions else ""
    return f"""<div class="frontispiece {light} {escape(conditions)} {"hills" if town != w.towns[0] else "port"}">
{LANDSCAPE}<div class="caption"><p class="kicker">{escape(context)}</p>
<h1>{escape(place)}</h1><p>{timestamp(w.at)} · {escape(w.season.title() + weather)}</p></div></div>"""


def _check(e: Event) -> str:
    c = e.check
    if not c:
        return ""
    inputs = ", ".join(f"{k} {v}" for k, v in c.input.items()) or "No modifiers"
    return f"""<details class="check"><summary>resolved-by-engine · {escape(c.trigger)} · {c.total} · {escape(c.result)}</summary>
<p>{escape(c.expression)} = {c.total} · dice {escape(str(c.dice))} · seed {c.seed}</p>
<p>Inputs · {escape(inputs)}</p><p>{escape(c.delta)}</p></details>"""


def _event(e: Event, n: str) -> str:
    # A witnessed event does not necessarily reveal its author, other witnesses or causes.
    cls = "own" if e.actor == n else "witness"
    if e.urgent:
        cls += " urgent"
    return f"""<article class="moment {cls}"><p class="byline">{timestamp(e.at)} · {escape(e.kind.replace("_", " "))}</p>
<p class="prose">{escape(e.text)}</p>{_check(e)}</article>"""


def _form(story: int, rev: int, kind: str = "") -> str:
    fixed = f'<input type="hidden" name="kind" value="{kind}">' if kind else ""
    return f'<form action="/?story={story}" method="post"><input type="hidden" name="revision" value="{rev}">{fixed}'


def _entry(w: World, story: int, rev: int, base: int, last: int, day: int | None) -> str:
    residents = _options(w.living())
    date = f'<input type="hidden" name="day" value="{day}">' if day is not None else ""
    kinds = (
        (
            "visitor",
            "Arrive as a newcomer",
            "Begin without local memories or obligations.",
            '<label>Your name<input name="target" autocomplete="off" maxlength="32" required></label>',
        ),
        (
            "resident",
            "Live as a resident",
            "Take up an existing life with its relationships, belongings and duties.",
            f'<label>Resident<select name="target" required><option value="">Choose someone</option>{residents}</select></label>',
        ),
    )
    return (
        (
            f"""<details class="card"><summary>Choose a different date</summary>
<p>Choose a day from founding through day {last}. Preview the start of that day using recorded decisions. Starting a story leaves the original history intact.</p>
<form method="get" action="/"><input type="hidden" name="story" value="{story}">
<label>Days since founding<input type="number" name="day" value="{w.day}" min="0" max="{last}" required></label><button type="submit">Preview date</button></form></details>"""
            if last
            else ""
        )
        + '<div class="paths">'
        + "".join(
            f"""<section><h2>{title}</h2><p>{description}</p>{_form(story, rev, kind)}
        <input type="hidden" name="base" value="{base}">{date}{who}<label>New branch name<input required name="text" maxlength="48"></label>
        <button type="submit">Begin story <span aria-hidden="true">→</span></button></form></section>"""
            for kind, title, description, who in kinds
        )
        + "</div>"
    )


def _compose(w: World, story: int, rev: int, draft: dict[str, str]) -> str:
    here = play.nearby(w)
    selected = draft.get("kind", "action")
    mode = selected if selected in MODES else "action"
    choices = "".join(
        f'<option value="{k}" data-tip="{escape(tip)}" data-hint="{escape(hint)}"'
        f"{' selected' if k == mode else ''}{' disabled' if k == 'say' and not here else ''}>{label}</option>"
        for k, (label, tip, hint) in MODES.items()
    )
    listener = ""
    if here:
        listener = f'<label id="recipient">Listener<select name="target"><option value="">Choose…</option>{_options(here, draft.get("target", ""))}</select></label>'
    return f"""<section class="composer" id="respond"><h2>Your turn</h2>
{_form(story, rev)}<div class="controls"><label>Mode<select name="kind">{choices}</select></label>{listener}</div>
<label for="words" class="sr">Your response</label>
<textarea name="text" id="words" rows="3" required maxlength="3000" aria-describedby="hint"
placeholder="{escape(MODES[mode][2])}">{escape(draft.get("text", ""))}</textarea>
<div class="send"><span id="hint">{escape(MODES[mode][1])}</span>
<button type="submit">Continue <span aria-hidden="true">→</span></button></div>
</form>
<details class="help"><summary>How can I respond?</summary>
<p>Try “walk to the market”, “buy 1 food” or “work gather”. Name a neighbor to visit, or choose Speak and a listener to talk. An offer needs their consent.</p>
<p>Ask about your family or what you owe. Direction can set an intention with “I intend to …”. To change the past, open Branches.</p>
<p>Wait “until morning” or “2 hours”. A watch or urgent event can wake you early. Use “continue” to finish a wait.</p>
<p>Ask “What changed?” for current warnings. Ask about grain, water or your roof for local evidence. Post “request 1 food”, answer “answer 1 food NAME” or decline with “refuse NAME”. A private request names the listener. Ask “shelter NAME” before trying “move NAME”. A host must offer a place first.</p>
<p>Use Standing order to “authorize routines”, “revoke routines”, schedule work or “cancel orders”. An order like “in 2 hours, work gather” sets the start, then the work takes time. You can interrupt, resume or cancel it. Your Notebook lists current plans.</p></details></section>"""


def _aside(w: World, story: int) -> str:
    here = play.nearby(w)
    people = [
        f'<button class="person" type="button" data-person="{escape(n)}"><span class="initial" aria-hidden="true">{escape(n[:1])}</span>{escape(n)}<span class="arrow" aria-hidden="true">↗</span></button>'
        for n in here
    ]
    actions = "".join(
        f'<button type="button" class="choice" data-act="{escape(s)}">{escape(s)}<span aria-hidden="true">↗</span></button>'
        for s in play.suggestions(w)
    )
    speaking = "".join(people[:4]) or "<p>No one is close enough to talk.</p>"
    if len(here) > 4:
        speaking += (
            f"<details><summary>{len(here) - 4} more nearby</summary>{''.join(people[4:])}</details>"
        )
    suggestions = f"<section><h2>Things to try</h2>{actions}</section>" if actions else ""
    if not w.ended and w.people[w.player].alive:
        questions = [
            "What changed?",
            "What can I do about grain?",
            "Is there drinking water?",
            "Any deliveries due?",
        ]
        if w.player in w.travel or w.people[w.player].away:
            questions = ["What can I carry?", "How is my health?"]
        prompts = "".join(
            f'<button type="button" class="person" data-mode="inquiry" data-act="{s}">{s}</button>'
            for s in questions
        )
        if w.waiting > w.at:
            prompts += f'<button type="button" class="person" data-mode="wait" data-act="continue">Resume wait until {timestamp(w.waiting)}</button>'
        suggestions += f"<section><h2>Ask or wait</h2>{prompts}</section>"
    return f"""<aside><section><h2>Nearby</h2>{speaking}</section>
{suggestions}<section><h2>While away</h2><p>Routines are {"on" if w.routines else "paused"}.</p>
<a href="{_query(story=story, page="notebook")}">Plans and watches →</a></section></aside>"""


def _loss(w: World, story: int, rev: int) -> str:
    if w.ended:
        return '<p class="ending">This story has ended. Your journal remains here.</p>'
    return f"""<section class="card"><h2>What happens next?</h2>
<p>Start from <a href="{_query(story=story, page="branches")}">an earlier revision</a> or follow someone whose life is already underway.</p>
{_form(story, rev, "successor")}<label>Established resident<input name="target" required maxlength="64"></label>
<label>New branch name<input name="text" required maxlength="48"></label><button>Continue as resident</button></form>
{_form(story, rev, "direction")}<input type="hidden" name="text" value="end story"><button class="secondary">End this story</button></form></section>"""


def _scene(a: Ledger, line: str, w: World, story: int, rev: int, draft: dict[str, str]) -> str:
    n = w.player
    pending = a.pending(line)
    prose = play.scene(w)
    latest = [e for e in a.history(line, viewer=n, limit=5) if e.text and e.text != prose]
    if latest and prose.endswith(" " + latest[-1].text):
        prose = prose.removesuffix(" " + latest[-1].text)
    body = f'<p class="prose lead">{escape(prose)}</p>'
    if latest:
        body += '<div class="recent">' + "".join(_event(e, n) for e in latest[-2:]) + "</div>"
    if pending:
        if a.running(line):
            return (
                body
                + f"""<section class="card"><h2>Turn in progress</h2><p>Work is still underway. <a href="{_query(story=story)}">Check for a result</a></p></section>"""
            )
        return (
            body
            + f"""<section class="card"><h2>Unfinished turn</h2>
<p>The earlier request has not finished. Resume that request before making a new choice.</p>
{_form(story, rev, "resume")}<button>Resume turn</button></form></section>"""
        )
    if w.ended or not w.people[n].alive:
        return body + _loss(w, story, rev)
    return f'<div class="columns"><div class="reading">{body}{_compose(w, story, rev, draft)}</div>{_aside(w, story)}</div>'


def _notebook(w: World) -> str:
    notes = play.notebook(w)
    n = w.player
    if task := w.tasks.get(n):
        notes["Instructions"].append(f"{task.verb} {task.item} in progress until {timestamp(task.due)}")
    if paused := w.suspended.get(n):
        notes["Instructions"].append(f"Interrupted {paused.verb} {paused.item}. Resume when ready.")
    for guest, h in w.society.lodging.items():
        if n == (h.guardian or guest):
            if h.due or not h.consent:
                notes["Commitments"].append(f"Awaiting word from {h.host} about lodging for {guest}.")
            elif not h.declined and not h.moving:
                act = f"send {guest} {h.host}" if h.guardian else f"move {h.host}"
                notes["Commitments"].append(
                    f"{h.host} offers a bed until {timestamp(h.expires * DAY)}. Try ‘{act}’."
                )
        elif n == h.host and not h.due and not h.consent:
            notes["Commitments"].append(
                f"{guest} seeks lodging. Try ‘host {guest}’ to offer a bed if you have room."
            )
    contents = []
    for topic, entries in notes.items():
        rows = "".join(f"<li>{escape(x)}</li>" for x in entries)
        contents.append(
            f'<section class="note"><h3>{escape(topic)}</h3><ul>{rows or "<li>Nothing recorded yet.</li>"}</ul></section>'
        )
    return '<h2>Personal notebook</h2><div class="notes">' + "".join(contents) + "</div>"


def _journal(a: Ledger, line: str, w: World, story: int, older: int) -> str:
    # Player URLs address reader pages. Never expose event numbers or gaps in another life.
    if older < 0 or older > w.serial // PAGE_SIZE:
        raise HTTPException(404)
    end = PAGE_SIZE * (older + 1)
    rows = a.history(line, viewer=w.player, limit=end + 1)
    page = list(reversed(rows))[(end - PAGE_SIZE) : end]
    if older and not page:
        raise HTTPException(404)
    content = "".join(_event(e, w.player) for e in page) or "<p>No entries yet.</p>"
    buttons = ""
    if older:
        buttons += (
            f'<a href="{_query(story=story, page="journal", older=older - 1)}">← Newer entries</a>'
        )
    if len(rows) > end:
        buttons += (
            f'<a href="{_query(story=story, page="journal", older=older + 1)}">Older entries →</a>'
        )
    return f'<section class="history"><h2>Journal</h2>{content}<div class="pages">{buttons}</div></section>'


def _branches(rev: int, story: int, minimum: int) -> str:
    return f"""<section class="card"><h2>Branch this story</h2>
<p>Start from a saved revision. Your current story will stay intact.</p>
{_form(story, rev, "fork")}<label>New branch name<input name="text" maxlength="48" required></label>
<label>Revision to keep<input type="number" name="base" min="{minimum}" max="{rev}" value="{rev}" required></label>
<button>Open branch</button></form></section>"""


def player(a: Ledger, line: str) -> FastAPI:
    """Tab-local selections address only stories opened through this player."""
    app = _app()
    stories = [(line, "Starting point")]
    registration = Lock()

    @app.get("/book.js")
    def script() -> Response:
        return Response((ASSETS / "book.js").read_text(), media_type="text/javascript")

    def selected(story: int) -> str:
        if not 0 <= story < len(stories):
            raise HTTPException(404)
        return stories[story][0]

    def render(
        story: int,
        page: str = "scene",
        older: int = 0,
        *,
        day: int | None = None,
        message: str = "",
        draft: dict[str, str] | None = None,
    ) -> HTMLResponse:
        branch = selected(story)
        rev, w = a.load(branch)
        if page not in PAGES or (not w.player and page != "scene"):
            raise HTTPException(404)
        nav = _links(PAGES, page, lambda key: _query(story=story, page=key)) if w.player else ""
        title = PAGES[page] if w.player else "Choose a life"
        if not w.player and a.pending(branch):
            body = '<section class="card"><h2>World in progress</h2><p>Resume this history from the command line before choosing a life.</p></section>'
        elif not w.player:
            base = rev
            last = w.day
            if day is not None:
                if not 0 <= day <= last:
                    raise HTTPException(404)
                try:
                    view = a.preview(branch, day * DAY)
                    base, w = view.base, view.state
                except Invalid as exc:
                    raise HTTPException(404) from exc
            body = _entry(w, story, rev, base, last, day)
        elif page == "scene":
            body = _scene(a, branch, w, story, rev, draft or {})
        elif page == "journal":
            body = _journal(a, branch, w, story, older)
        elif page == "notebook":
            body = _notebook(w)
        else:
            body = _branches(rev, story, int(a.load(branch, 0)[1].player != w.player))
        if page == "branches" or not w.player:
            siblings = "".join(
                f'<li><a href="{_query(story=i)}">{escape(label)}</a></li>'
                for i, (_, label) in enumerate(stories)
                if i != story
            )
            if siblings:
                body += f'<section class="note"><h3>Also open in this session</h3><ul>{siblings}</ul></section>'
        alert = f'<p class="error" role="alert">{escape(message)}</p>' if message else ""
        content = f"""{_hero(w)}{alert}{body}<footer>{escape(stories[story][1])} · Revision {rev}</footer>
        <div id="working" role="status" hidden>Saving your story…</div>"""
        return _html(title, nav, content, status=409 if message else 200)

    @app.get("/")
    def reader(
        story: int = 0, page: str = "scene", older: int = 0, day: int | None = None
    ) -> HTMLResponse:
        return render(story, page, older, day=day)

    def apply(story: int, fields: dict[str, str]) -> int:
        branch = selected(story)
        kind = fields["kind"]
        text = fields.get("text", "").strip()
        target = fields.get("target", "").strip()
        expected = int(fields["revision"])
        revision, w = a.load(branch)
        if expected != revision:
            raise Conflict("Stale branch")
        if a.pending(branch) != (kind == "resume"):
            raise Invalid("Check this story for unfinished work before continuing.")
        if kind in {"fork", "visitor", "resident", "successor"}:
            if not text or len(text) > 48:
                raise Invalid("Give the new branch a name of up to 48 characters.")
            if kind == "fork":
                base = int(fields["base"])
                if (
                    not w.player
                    or not 0 <= base <= revision
                    or a.load(branch, base)[1].player != w.player
                ):
                    raise Invalid("Select an existing player revision.")
                a.fork(branch, text, base)
            else:
                if bool(w.player) != (kind == "successor") or not target:
                    raise Invalid("Select an available entry.")
                if w.player and (w.people[w.player].alive or w.ended):
                    raise Invalid("Only a life that has ended can pass to a successor.")
                entry = int(fields.get("base", str(expected)))
                if not 0 <= entry <= expected or w.player and entry != expected:
                    raise Invalid("Choose a valid starting day.")
                kwargs: dict[str, int] = {}
                if "day" in fields:
                    if w.player:
                        raise Invalid("Select an available date.")
                    kwargs["at"] = int(fields["day"]) * DAY
                a.enter(
                    branch,
                    text,
                    actor=target if kind != "visitor" else "",
                    visitor=target if kind == "visitor" else "",
                    rev=entry,
                    **kwargs,
                )
            with registration:
                stories.append((text, text))
                return len(stories) - 1
        if not w.player or (kind not in MODES and kind != "resume"):
            raise Invalid("Use an available command.")
        if kind == "say" and target not in play.nearby(w):
            raise Invalid("Choose a listener who is here.")
        if kind != "resume" and (not text or len(text) > 3000):
            raise Invalid("Write between one and 3,000 characters.")
        command = (
            None
            if kind == "resume"
            else Command(kind=kind, text=text, target=target if kind in {"action", "say"} else "")
        )
        a.run(branch, command, expected=expected)
        return story

    def submit(story: int, body: bytes) -> Response:
        fields: dict[str, str] = {}
        try:
            parsed = parse_qs(
                body.decode(),
                keep_blank_values=True,
                strict_parsing=True,
                max_num_fields=12,
                errors="strict",
            )
            if any(len(values) != 1 for values in parsed.values()):
                raise ValueError
            fields = {k: values[0] for k, values in parsed.items()}
            # Ledger owns per-line exclusion. A slow turn must not block unrelated stories.
            opened = apply(story, fields)
            return RedirectResponse(f"/?story={opened}", status_code=303)
        except Conflict:
            message = "This story has changed. Check the latest scene before trying again."
        except Unavailable:
            message = "Local work has paused. Resume the unfinished turn when the model is available."
        except IntegrityError:
            message = "That branch could not be created. Choose another name."
        except Invalid as exc:
            message = str(exc)
        except (ValueError, KeyError):
            message = "Check the form and try again."
        page = (
            "branches"
            if fields.get("kind") == "fork" and a.load(selected(story))[1].player
            else "scene"
        )
        draft = fields if fields.get("kind") in MODES else {}
        return render(story, page, message=message, draft=draft)

    @app.post("/")
    async def turn(request: Request, story: int = 0) -> Response:
        selected(story)
        if request.headers.get("origin") != str(request.base_url).rstrip("/"):
            return Response("Use the local player.", 403)
        if request.headers.get("content-type", "").split(";")[0] != "application/x-www-form-urlencoded":
            return Response(status_code=415)
        body = await request.body()
        if len(body) > 48_000:
            return Response(status_code=413)
        return await run_in_threadpool(submit, story, body)

    return app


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
