"""Local, same-origin game server. Only projections leave the service."""

import asyncio
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import Field, ValidationError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .domain import ROLES, ROOT, Command, Premise, Record
from .persistence import Conflict, Store
from .providers import Unavailable, catalog


class Draft(Premise):
    key: str = Field(pattern=r"^[\w-]{1,100}$")


class Mark(Record):
    revision: int
    label: str = Field(min_length=1, max_length=60)


class Question(Record):
    text: str = Field(min_length=1, max_length=3000)


def home() -> Path:
    return Path(os.environ.get("LIVING_WORLD_HOME", Path.home() / ".dnd-engine/v4"))


@lru_cache
def store() -> Store:
    return Store(home(), page_size=40)


@asynccontextmanager
async def lifespan(server: FastAPI) -> AsyncIterator[None]:
    store()
    yield


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])


@app.exception_handler(ValueError)
@app.exception_handler(Conflict)
@app.exception_handler(Unavailable)
def reject(request: Request, exc: Exception) -> JSONResponse:
    message = (
        "Invalid campaign input. Check the setting and try again."
        if isinstance(exc, ValidationError)
        else str(exc)
    )
    status = 503 if isinstance(exc, Unavailable) else 409 if isinstance(exc, Conflict) else 422
    return JSONResponse({"detail": message}, status_code=status)


@app.get("/api/v1")
@app.get("/api/v1/")
def index() -> dict[str, object]:
    return dict(games=store().list(), jobs=store().pending(), roles=ROLES)


@app.get("/api/v1/models")
@lru_cache
def models() -> dict[str, list[str]]:
    return catalog()


@app.post("/api/v1/draft")
def draft(data: Draft) -> dict[str, object]:
    return store().preview(Premise.model_validate(data.model_dump(exclude={"key"})), data.key)


@app.post("/api/v1/approve/{draft}")
def approve(draft: str) -> dict[str, object]:
    return store().approve(draft)


@app.get("/api/v1/game/{branch}")
def game(branch: str, before: int | None = None) -> dict[str, object]:
    return store().view(branch, before)


@app.post("/api/v1/game/{branch}")
def act(branch: str, data: Command) -> dict[str, object]:
    return store().command(branch, data)


@app.post("/api/v1/game/{branch}/mark")
def save(branch: str, data: Mark) -> dict[str, object]:
    return store().mark(branch, data.revision, data.label)


@app.post("/api/v1/game/{branch}/fork/{revision}")
def fork(branch: str, revision: int) -> dict[str, object]:
    return store().fork(branch, revision)


@app.post("/api/v1/game/{branch}/guide")
def guide(branch: str, q: Question) -> dict[str, str]:
    return {"text": store().guide(branch, q.text)}


@app.post("/api/v1/pause/{job}")
def pause(job: str) -> dict[str, bool]:
    store().pause(job, True)
    return {"paused": True}


@app.post("/api/v1/resume/{job}")
def resume(job: str) -> dict[str, object]:
    return store().resume(job)


@app.websocket("/api/v1/progress")
async def progress(socket: WebSocket) -> None:
    if urlsplit(socket.headers.get("origin", "")).netloc != socket.headers.get("host"):
        await socket.close()
        return
    await socket.accept()
    try:
        while True:
            await socket.send_json(await asyncio.to_thread(store().pending))
            await asyncio.sleep(1)
    except WebSocketDisconnect:
        pass


if (ROOT / "web/dist").exists():
    app.mount("/", StaticFiles(directory=ROOT / "web/dist", html=True))
