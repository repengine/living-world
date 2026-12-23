"""Separate local readers. The campaign only renders the selected observer's history."""

from collections.abc import Awaitable, Callable
from html import escape
from pathlib import Path
from urllib.parse import urlencode

from fastapi import FastAPI, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import HTMLResponse, Response

from ..domain.state import Event, timestamp

ASSETS = Path(__file__).parent
LANDSCAPE = (ASSETS / "horizon.svg").read_text()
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
