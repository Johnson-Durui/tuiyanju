"""The local server: the page, plus a few endpoints to start and follow a session.

    GET  /api/status                  is a model connected, and which
    GET  /api/sessions                sessions played here, newest first
    POST /api/sessions                start one: {topic, context, size, model, key}
    GET  /api/sessions/{id}           the document as it stands
    GET  /api/sessions/{id}/calls     every request and answer so far, word for word
    GET  /api/sessions/{id}/events    everything that happened so far, then live (SSE)
    POST /api/sessions/{id}/stop
    POST /api/sessions/{id}/resume    go on where it broke off: only what is missing is asked for

A session belongs to the server, not to the page that started it. Close the tab and it plays on;
come back and the browser picks up after the last event it saw. Every step is written to a file as
soon as it is done, so nothing that was paid for is lost.
"""

from __future__ import annotations

import asyncio
import json
import mimetypes
from collections import defaultdict
from collections.abc import AsyncIterator, Callable
from contextlib import nullcontext
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ValidationError

from . import __version__
from .config import LOOPBACK, Settings, asset
from .engine import new_session, play
from .errors import CannotSave, SetupError
from .llm import LLM, connect
from .rate_limit import RateLimiter
from .session import SIZES, Session, load_log, save_log

# Windows can have .js registered as text/plain, and browsers refuse such modules.
mimetypes.add_type("text/javascript", ".js")

MAX_BODY = 32_000
KEPT_RUNS = 50
BEAT = 15  # seconds between signs of life on a quiet stream


class Question(BaseModel):
    topic: str = Field(min_length=1, max_length=300)
    context: str = Field(default="", max_length=4000)
    size: str = Field(default="normal", pattern="^(short|normal|long)$")
    model: str = Field(default="", max_length=200)
    key: str = Field(default="", max_length=64)  # one per filled-in form: sent twice, started once


class Run:
    """One session being played, and everything that has happened in it."""

    def __init__(self, session: Session, llm: LLM, folder: Path | None) -> None:
        self.session, self.llm, self.folder = session, llm, folder
        self.events: list[dict] = []
        self.state = "running"
        self._news = asyncio.Event()
        self.task = asyncio.create_task(self._play())

    def _add(self, event: dict) -> None:
        self.events.append(event)
        self._news.set()
        self._news = asyncio.Event()
        if self.folder and self.session.people and not event["type"].endswith((".start", ".delta")):
            path = self.session.save(self.folder / f"{self.session.id}.json")
            save_log(path, self.llm.log)

    async def _play(self) -> None:
        last: dict = {}
        try:
            async for last in play(self.session, self.llm):
                self._add(last)
        except asyncio.CancelledError:
            last = {"type": "error", "code": "stopped", "detail": ""}
            self._add(last)
        except CannotSave as error:  # do not go on paying for what will be lost
            self.folder = None
            last = {"type": "error", "code": "disk", "detail": error.strerror}
            self._add(last)
        except Exception as error:  # noqa: BLE001  the page must hear about it, whatever it is
            last = {"type": "error", "code": "internal", "detail": type(error).__name__}
            self._add(last)
        finally:
            self.state = "done" if last.get("type") == "finished" else "broken"
            self._news.set()
            await self.llm.close()

    async def follow(self, after: int) -> AsyncIterator[str]:
        at = after + 1
        while True:
            news = self._news
            while at < len(self.events):
                yield f"id: {at}\ndata: {json.dumps(self.events[at], ensure_ascii=False)}\n\n"
                at += 1
            if self.state != "running":
                return
            try:
                await asyncio.wait_for(news.wait(), BEAT)
            except asyncio.TimeoutError:
                yield ": still here\n\n"


def create_app(
    settings: Settings | None = None,
    *,
    folder: Path | None = None,
    hosts: frozenset[str] = LOOPBACK,
    connector: Callable = connect,
) -> FastAPI:
    settings = settings or Settings.read()
    app = FastAPI(title="推演局", version=__version__, docs_url=None, redoc_url=None, openapi_url=None)
    runs: dict[str, Run] = {}
    started: dict[str, str] = {}  # form key: session id
    doors: defaultdict[str, asyncio.Lock] = defaultdict(
        asyncio.Lock
    )  # one start at a time for a form or session
    limiter = RateLimiter(settings.rate_per_minute)
    web = asset("web")

    @app.middleware("http")
    async def guard(request: Request, answer: Callable) -> Response:
        """Only this machine, only this page: stops DNS rebinding and requests from other sites."""
        origin = request.headers.get("origin")
        try:
            host = urlsplit(f"//{request.headers.get('host', '')}").hostname
            home = urlsplit(origin or "").netloc
        except ValueError:  # not even an address
            host = home = None
        if host not in hosts:
            return JSONResponse({"code": "host"}, 403)
        if request.method not in ("GET", "HEAD"):
            if origin and home != request.headers.get("host"):
                return JSONResponse({"code": "origin"}, 403)
            if request.headers.get("sec-fetch-site", "same-origin") not in ("same-origin", "none"):
                return JSONResponse({"code": "origin"}, 403)
            length = request.headers.get("content-length", "0")
            unmeasured = "transfer-encoding" in request.headers or not length.isdecimal()
            if unmeasured or int(length) > MAX_BODY:
                return JSONResponse({"code": "too_long"}, 413)
        response = await answer(request)
        response.headers.setdefault("Cache-Control", "no-cache")  # a new version is seen at once
        return response

    @app.get("/api/status")
    async def status() -> dict:
        sizes = {name: {"people": s.people, "turns": s.turns, "calls": s.calls} for name, s in SIZES.items()}
        about = {"model": settings.model, "endpoint": settings.endpoint, "sizes": sizes, "models": []}
        try:
            llm = await connector(settings)
        except SetupError as error:
            return about | {"ready": False, "code": error.code, "models": error.choices}
        about["model"] = llm.model
        await llm.close()
        return about | {"ready": True, "code": ""}

    @app.get("/api/sessions")
    async def sessions() -> list[dict]:
        found = {run.session.id: card(run.session, run.state) for run in runs.values()}
        for id, path in files().items():
            if id not in found and (session := read(path)):
                found[id] = card(session, "done" if session.finished else "broken")
        return [found[id] for id in sorted(found, reverse=True)]

    async def begin(session: Session, model: str, log: list[dict], request: Request) -> None:
        wait = limiter.wait(request.client.host if request.client else "")
        if wait:
            raise HTTPException(429, {"code": "slow_down", "seconds": wait}, {"Retry-After": str(wait)})
        try:
            llm = await connector(settings.using(model=model))
        except SetupError as error:
            raise HTTPException(409, {"code": error.code, "models": error.choices}) from None
        llm.log.extend(log)
        runs[session.id] = Run(session, llm, folder)
        for old in [id for id, run in runs.items() if run.state != "running"][:-KEPT_RUNS]:
            del runs[old]

    def files() -> dict[str, Path]:
        """The sessions in the folder, by the names of their files. Nothing else can be opened."""
        found = folder.glob("*.json") if folder and folder.is_dir() else []
        return {path.stem: path for path in found if not path.stem.endswith(".calls")}

    @app.post("/api/sessions", status_code=202)
    async def start(request: Request) -> dict:
        try:
            question = Question.model_validate_json(await request.body())
        except ValidationError:
            raise HTTPException(422, {"code": "question"}) from None
        if not question.topic.strip():
            raise HTTPException(422, {"code": "question"})
        async with doors[f"form {question.key}"] if question.key else nullcontext():
            id = started.get(question.key)
            if not id:
                session = new_session(question.topic, question.context, question.size)
                await begin(session, question.model, [], request)
                id = session.id
            if question.key:
                started[question.key] = id
        return {"id": id, "calls": SIZES[question.size].calls}

    @app.get("/api/sessions/{id}")
    async def document(id: str) -> dict:
        if id in runs:
            return runs[id].session.model_dump()
        if (path := files().get(id)) and (session := read(path)):
            return session.model_dump()
        raise HTTPException(404, {"code": "gone"})

    @app.get("/api/sessions/{id}/calls")
    async def calls(id: str) -> list[dict]:
        if id in runs:
            return runs[id].llm.log
        if path := files().get(id):
            return load_log(path)
        raise HTTPException(404, {"code": "gone"})

    @app.get("/api/sessions/{id}/events")
    async def follow(id: str, request: Request) -> Response:
        if id not in runs:
            raise HTTPException(404, {"code": "gone"})
        seen = request.headers.get("last-event-id", "")
        after = int(seen) if seen.isdecimal() else -1
        if runs[id].state != "running" and after >= len(runs[id].events) - 1:
            return Response(status_code=204)  # tells the browser to stop reconnecting
        quiet = {"Cache-Control": "no-store", "X-Accel-Buffering": "no"}
        return StreamingResponse(runs[id].follow(after), media_type="text/event-stream", headers=quiet)

    @app.post("/api/sessions/{id}/stop")
    async def stop(id: str) -> dict:
        if id not in runs:
            raise HTTPException(404, {"code": "gone"})
        runs[id].task.cancel()
        return {"id": id}

    @app.post("/api/sessions/{id}/resume", status_code=202)
    async def resume(id: str, request: Request) -> dict:
        path = files().get(id)
        if id not in runs and not path:
            raise HTTPException(404, {"code": "gone"})
        async with doors[id]:
            session = runs[id].session if id in runs else read(path)
            if not session:
                raise HTTPException(404, {"code": "gone"})
            if (id not in runs or runs[id].state != "running") and not session.finished:
                log = runs[id].llm.log if id in runs else load_log(path)
                await begin(session, "", log, request)
        return {"id": id}

    @app.exception_handler(HTTPException)
    async def refuse(_: Request, error: HTTPException) -> JSONResponse:
        detail = error.detail if isinstance(error.detail, dict) else {"code": "gone"}
        return JSONResponse(detail, error.status_code, error.headers)

    @app.get("/config.js")
    async def config() -> Response:
        """The only file that differs from the static site: it says a server is here."""
        return Response("export const server = true;\n", media_type="text/javascript")

    app.mount("/", StaticFiles(directory=web, html=True), name="web")
    return app


def card(session: Session, state: str) -> dict:
    """What the first screen shows of a session."""
    return {"id": session.id, "topic": session.topic, "lang": session.lang, "state": state}


def read(path: Path) -> Session | None:
    """A session from its file. Files get renamed: here it goes by the name the file has now."""
    try:
        return Session.load(path).model_copy(update={"id": path.stem})
    except (OSError, ValueError):
        return None
