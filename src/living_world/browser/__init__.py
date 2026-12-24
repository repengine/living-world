"""Separate local readers. The campaign only renders the selected observer's history."""

from html import escape
from sqlite3 import IntegrityError
from threading import Lock
from typing import TypedDict
from urllib.parse import parse_qs
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from starlette.concurrency import run_in_threadpool

from ..application.journal import Ledger
from ..domain.inference import Unavailable
from ..domain.perception import Volume
from ..domain.state import DAY, Command, Conflict, H, Invalid, World, timestamp
from ..settings.coast import opening
from ..settings.layout import layouts
from ..simulation import decisions, play
from .pages import ASSETS, LANDSCAPE, PAGE_SIZE, _app, _event, _html, _links, _options, _query


class Selection(TypedDict, total=False):
    title: str
    at: int


PAGES = {"scene": "Scene", "notebook": "Notebook", "journal": "Journal", "branches": "Branches"}
MODES = {
    "action": ("Act", "Describe what you try to do.", "What do you do?"),
    "say": (
        "Speak",
        "Quiet words stay between you. Other people may hear a normal voice or a call.",
        "What do you say?",
    ),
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


def _form(story: int, rev: int, kind: str = "") -> str:
    fixed = f'<input type="hidden" name="kind" value="{kind}">' if kind else ""
    return f'<form action="/?story={story}" method="post"><input type="hidden" name="revision" value="{rev}"><input type="hidden" name="token" value="{uuid4().hex}">{fixed}'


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


VOICE: dict[Volume, str] = {
    "private": "Quietly",
    "conversational": "Normal voice",
    "projected": "Call out",
}


def _volume(fields: dict[str, str]) -> Volume:
    if fields.get("kind") != "say":
        return "private"
    chosen = fields.get("volume", "private")
    for value in VOICE:
        if chosen == value:
            return value
    raise Invalid("Choose how loudly to speak.")


def _compose(w: World, story: int, rev: int, draft: dict[str, str]) -> str:
    here = play.listeners(w)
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
        levels = "".join(
            f'<option value="{value}"{" selected" if value == draft.get("volume", "private") else ""}>{label}</option>'
            for value, label in VOICE.items()
        )
        listener += f'<div id="voice"><label for="volume">Voice</label><select id="volume" name="volume">{levels}</select></div>'
    return f"""<section class="composer" id="respond"><h2>Your turn</h2>
{_form(story, rev)}<div class="controls"><label>Mode<select name="kind">{choices}</select></label>{listener}</div>
<label for="words" class="sr">Your response</label>
<textarea name="text" id="words" rows="3" required maxlength="3000" aria-describedby="hint"
placeholder="{escape(MODES[mode][2])}">{escape(draft.get("text", ""))}</textarea>
<div class="send"><span id="hint">{escape(MODES[mode][1])}</span>
<button type="submit">Continue <span aria-hidden="true">→</span></button></div>
</form>
<details class="help"><summary>How can I respond?</summary>
<p>Try “walk to the market”, “buy 1 food” or “work gather”. Name a neighbor to visit, or choose Speak and a listener to talk. Someone who sees you together may still miss the words. An offer needs their consent.</p>
<p>Ask about your family or what you owe. Direction can set an intention with “I intend to …”. To change the past, open Branches.</p>
<p>Wait “until morning” or “2 hours”. A watch or urgent event can wake you early. Use “continue” to finish a wait.</p>
<p>Ask “What changed?” for current warnings. Ask about grain, water or your roof for local evidence. Post “request 1 food”, answer “answer 1 food NAME” or decline with “refuse NAME”. A private request names the listener. Ask “shelter NAME” before trying “move NAME”. A host must offer a place first.</p>
<p>Use Standing order to “authorize routines”, “revoke routines”, schedule work or “cancel orders”. An order like “in 2 hours, work gather” sets the start, then the work takes time. You can interrupt, resume or cancel it. Your Notebook lists current plans.</p></details></section>"""


def _aside(w: World, story: int) -> str:
    here = play.listeners(w)
    people = [
        f'<button class="person" type="button" data-person="{escape(n)}"><span class="initial" aria-hidden="true">{escape(n[:1])}</span>{escape(n)}<span class="arrow" aria-hidden="true">↗</span></button>'
        for n in here
    ]
    choices = [
        f'<button type="button" class="choice" data-act="{escape(s)}">{escape(s)}<span aria-hidden="true">↗</span></button>'
        for s in play.suggestions(w)
    ]
    actions = "".join(choices[:5])
    if len(choices) > 5:
        actions += f'<details class="more-actions"><summary>More things to try</summary>{"".join(choices[5:])}</details>'
    speaking = "".join(people[:4]) or "<p>No one is close enough to talk.</p>"
    if len(here) > 4:
        speaking += (
            f"<details><summary>{len(here) - 4} more nearby</summary>{''.join(people[4:])}</details>"
        )
    busy = [n for n in play.nearby(w) if n not in here]
    if busy:
        if not here:
            speaking = ""
        speaking += "<p>Nearby, but a conversation must wait — " + escape(", ".join(busy)) + ".</p>"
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
        if task := w.tasks.get(w.player):
            prompts += f'<button type="button" class="person" data-mode="wait" data-act="until free">Wait for {escape(task.verb)} to finish at {timestamp(task.due)}</button>'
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
    latest = [
        e
        for e in a.history(line, viewer=n, before=w.serial + 1, limit=PAGE_SIZE)
        if e.text and e.text != prose
    ]
    if latest and prose.endswith(" " + latest[-1].text):
        prose = prose.removesuffix(" " + latest[-1].text)
    body = f'<p class="prose lead">{escape(prose)}</p>'
    if latest:
        # An immediate follow-up can otherwise push the result of the player's
        # action off the page before they have a chance to see it.
        show = [e for e in latest[:-2] if e.at == w.at and e.actor == n and e.resolution]
        show.extend(latest[-2:])
        body += '<div class="recent">' + "".join(_event(e, n) for e in show) + "</div>"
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


def _library(a: Ledger, error: str = "") -> HTMLResponse:
    books = "".join(
        f'<li><a href="{_query(story=b.story)}">{escape(b.label)}</a>'
        f"<p>{escape(b.setting)} · {timestamp(b.at)} · Revision {b.revision}{' · Unfinished turn' if b.pending else ''}</p></li>"
        for b in a.shelf()
    )
    alert = f'<p class="error" role="alert">{escape(error)}</p>' if error else ""
    settings = "".join(
        f'<option value="{escape(key)}">{escape(chart.label)}</option>'
        for key, chart in layouts().items()
    )
    body = f"""<div class="frontispiece gold port">{LANDSCAPE}
<div class="caption"><p class="kicker">Your library</p><h1>The Living World</h1>
<p>Begin a history, then choose whose life to live.</p></div></div>{alert}
<div class="paths"><section><h2>Saved stories</h2>
{f'<ul class="shelf">{books}</ul>' if books else "<p>Your worlds and their branches will appear here.</p>"}
</section><section><h2>Begin a history</h2>
<p>Meet the people of Greyhaven at the port and their neighbors in Alderwick. You can let time pass before joining them.</p>
{_form(0, 0, "found")}<label>World title<input required maxlength="60" name="text"></label>
<label>Seed<input type="number" name="seed" required min="0" max="2147483647" value="42"></label>
<label>Settlement layout<select name="layout" aria-describedby="geography">{settings}</select></label>
<p id="geography">With separate districts, travel between homes, workplaces and services takes time. Check local signs for directions.</p>
<label>Decisions<select name="mode"><option value="policy">Offline policies</option><option value="local">Private local model</option></select></label>
<p>Local play requires a running local provider. You can resume an interrupted decision.</p>
<button>Create world</button></form></section></div>
<div hidden id="working" role="status">Preparing your history…</div>"""
    return _html("Library", "", body, status=409 if error else 200)


def _date(story: int, rev: int) -> str:
    return f"""<details class="card"><summary>Let time pass before entering</summary>
<p>Everyone will continue living independently. You can still choose any earlier day.</p>
{_form(story, rev, "advance")}<label>Days to advance<input type="number" min="1" max="365" name="days" required value="1"></label>
<button>Advance history</button></form></details>"""


def _marks(a: Ledger, line: str, story: int, rev: int) -> str:
    labels = "".join(f"<li>{escape(label)} · Revision {r}</li>" for r, label in a.bookmarks(line))
    return f"""<section class="card"><h2>Bookmarks</h2><ul>{labels}</ul>
{_form(story, rev, "mark")}<label>Remember this moment<input name="text" maxlength="60" required></label>
<button>Bookmark revision {rev}</button></form></section>"""


def player(a: Ledger, line: str = "") -> FastAPI:
    """Tab-local selections address only stories opened through this player."""
    app = _app()
    stories = [(line, "Starting point")]
    registration = Lock()

    @app.get("/book.js")
    def script() -> Response:
        return Response((ASSETS / "book.js").read_text(), media_type="text/javascript")

    def visible() -> dict[int, tuple[str, str]]:
        if line:
            return dict(enumerate(stories))
        return {b.story: (b.line, b.label) for b in a.shelf()}

    def selected(story: int) -> str:
        if not line:
            book = visible().get(story)
            if not book:
                raise HTTPException(404)
            return book[0]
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
        if not line and story == 0:
            return _library(a, message)
        branch = selected(story)
        rev, w = a.load(branch)
        if page not in PAGES or (not w.player and page != "scene"):
            raise HTTPException(404)
        nav = _links(PAGES, page, lambda key: _query(story=story, page=key)) if w.player else ""
        if not line:
            nav = '<a href="/">Library</a>' + nav
        title = PAGES[page] if w.player else "Choose a life"
        if not w.player and a.pending(branch):
            body = '<section class="card"><h2>World in progress</h2><p>You can enter after the current advance finishes.</p>'
            if a.running(branch):
                body += f"{_form(story, rev, 'pause')}<button>Pause advance</button></form>"
            else:
                body += f"{_form(story, rev, 'resume')}<button>Resume history</button></form>"
            body += "</section>"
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
            if not line and day is None:
                body = _date(story, rev) + body
        elif page == "scene":
            body = _scene(a, branch, w, story, rev, draft or {})
        elif page == "journal":
            body = _journal(a, branch, w, story, older)
        elif page == "notebook":
            body = _notebook(w)
        else:
            body = _branches(rev, story, int(a.load(branch, 0)[1].player != w.player))
            if not line:
                body += _marks(a, branch, story, rev)
        if line and (page == "branches" or not w.player):
            siblings = "".join(
                f'<li><a href="{_query(story=i)}">{escape(label)}</a></li>'
                for i, (_, label) in enumerate(stories)
                if i != story
            )
            if siblings:
                body += f'<section class="note"><h3>Also open in this session</h3><ul>{siblings}</ul></section>'
        alert = f'<p class="error" role="alert">{escape(message)}</p>' if message else ""
        content = f"""{_hero(w)}{alert}{body}<footer>{escape(visible()[story][1])} · Revision {rev}</footer>
        <div id="working" role="status" hidden>Saving your story…</div>"""
        return _html(title, nav, content, status=409 if message else 200)

    @app.get("/")
    def reader(
        story: int = 0, page: str = "scene", older: int = 0, day: int | None = None
    ) -> HTMLResponse:
        return render(story, page, older, day=day)

    def apply(story: int, fields: dict[str, str]) -> int:
        kind = fields["kind"]
        text = fields.get("text", "").strip()
        target = fields.get("target", "").strip()
        expected = int(fields["revision"])
        if not story and not line:
            if kind != "found" or fields["mode"] not in {"policy", "local"}:
                raise Invalid("Choose a world and a decision policy.")
            seed = int(fields["seed"])
            if not 0 <= seed <= 2147483647:
                raise Invalid("Choose a non-negative seed up to 2147483647.")
            world = opening(seed, layout=fields.get("layout", "compact"))
            if fields["mode"] == "local":
                world.local, world.model = True, decisions.MODEL
            key = uuid4().hex
            a.start(key, world, title=text)
            return next(b.story for b in a.shelf() if b.line == key)
        branch = selected(story)
        revision, w = a.load(branch)
        if expected != revision:
            raise Conflict("Stale branch")
        if kind == "pause" and a.pending(branch):
            a.pause(branch)
            return story
        if a.pending(branch) != (kind == "resume"):
            raise Invalid("Check this story for unfinished work before continuing.")
        if kind == "mark" and w.player and not line:
            a.mark(branch, expected, text)
            return story
        if kind == "advance" and not line and not w.player:
            days = int(fields["days"])
            if not 1 <= days <= 365:
                raise Invalid("Advance between one day and a year.")
            a.run(
                branch,
                Command(kind="advance", until=w.at + days * DAY),
                expected=expected,
                token=fields.get("token", ""),
            )
            return story
        if kind in {"fork", "visitor", "resident", "successor"}:
            child = text if line else uuid4().hex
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
                if line:
                    a.fork(branch, child, base)
                else:
                    a.fork(branch, child, base, title=text)
            else:
                if bool(w.player) != (kind == "successor") or not target:
                    raise Invalid("Select an available entry.")
                if w.player and (w.people[w.player].alive or w.ended):
                    raise Invalid("Only a life that has ended can pass to a successor.")
                entry = int(fields.get("base", str(expected)))
                if not 0 <= entry <= expected or w.player and entry != expected:
                    raise Invalid("Choose a valid starting day.")
                kwargs: Selection = {} if line else {"title": text}
                if "day" in fields:
                    if w.player:
                        raise Invalid("Select an available date.")
                    kwargs["at"] = int(fields["day"]) * DAY
                a.enter(
                    branch,
                    child,
                    actor=target if kind != "visitor" else "",
                    visitor=target if kind == "visitor" else "",
                    rev=entry,
                    **kwargs,
                )
            if not line:
                return next(b.story for b in a.shelf() if b.line == child)
            with registration:
                stories.append((text, text))
                return len(stories) - 1
        if kind != "resume" and (not w.player or kind not in MODES):
            raise Invalid("Use an available command.")
        if kind == "say" and target not in play.listeners(w):
            raise Invalid("Choose a nearby listener when both of you are free.")
        if kind != "resume" and (not text or len(text) > 3000):
            raise Invalid("Write between one and 3,000 characters.")
        command = (
            None
            if kind == "resume"
            else Command(
                kind=kind,
                text=text,
                target=target if kind in {"action", "say"} else "",
                volume=_volume(fields),
            )
        )
        if "token" in fields and command is not None:
            a.run(branch, command, expected=expected, token=fields["token"])
        else:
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
            if (story or line) and fields.get("kind") == "fork" and a.load(selected(story))[1].player
            else "scene"
        )
        draft = fields if fields.get("kind") in MODES else {}
        return render(story, page, message=message, draft=draft)

    @app.post("/")
    async def turn(request: Request, story: int = 0) -> Response:
        if line or story:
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
