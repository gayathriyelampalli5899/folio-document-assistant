import json
import logging
import os
import secrets
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from threading import BoundedSemaphore
from typing import Annotated

from fastapi import FastAPI, HTTPException, Request, Response, UploadFile
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StringConstraints

from . import store
from .answers import compose
from .ingest import MAX_BYTES, InvalidDocument, passages
from .models import ROOT
from .search import COMPARE, Encoder, Source, compare, context_for, retrieve

logger = logging.getLogger("uvicorn.error")


class Question(BaseModel):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=800)]
    scope: list[str] = Field(min_length=1, max_length=12)
    chat: str | None = None


def create_app(database=None, model=None, endpoint=None):
    path = Path(database or os.getenv("FOLIO_DB", ROOT / ".data/folio.db"))
    model = os.getenv("OLLAMA_MODEL", "") if model is None else model
    workers = BoundedSemaphore(2)

    def index(name, data):
        chunks = passages(name, data)
        return Source(
            uuid.uuid4().hex, name, chunks, app.state.encoder.encode([text for _, text in chunks])
        )

    @asynccontextmanager
    async def lifespan(app):
        store.initialize(path)
        app.state.encoder = Encoder()
        app.state.samples = [
            index(name, (ROOT / "examples" / name).read_bytes())
            for name in ("Study Protocol.pdf", "Study Timeline.txt", "Site Checklist.docx")
        ]
        yield

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def boundary(request: Request, call_next):
        start = time.perf_counter()
        owner = request.cookies.get("folio")
        api = request.url.path.startswith("/api/")
        if api and request.headers.get("x-folio") != "1":
            return JSONResponse({"detail": "Use the Folio client."}, 403)
        if api and int(request.headers.get("content-length", "0")) > MAX_BYTES + 65536:
            return JSONResponse({"detail": "File exceeds the 5 MB limit."}, 413)
        request.state.owner = owner
        if api and request.url.path != "/api/workspace":
            with store.connect(path) as db:
                if not db.execute("SELECT 1 FROM workspaces WHERE owner=?", (owner,)).fetchone():
                    return JSONResponse({"detail": "Reload to start a workspace."}, 401)
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cache-Control"] = "no-store" if api else "no-cache"
        if api:
            logger.info(
                json.dumps(
                    {
                        "route": getattr(request.scope.get("route"), "path", "other"),
                        "status": response.status_code,
                        "ms": round((time.perf_counter() - start) * 1000, 1),
                        "request_id": uuid.uuid4().hex,
                        "mode": getattr(request.state, "mode", None),
                        "hits": getattr(request.state, "hits", None),
                    }
                )
            )
        return response

    @app.exception_handler(store.Conflict)
    async def conflict(request, exc):
        return JSONResponse({"detail": str(exc)}, 409)

    @app.exception_handler(store.Missing)
    async def missing(request, exc):
        return JSONResponse({"detail": "Source or chat unavailable. Reload the workspace."}, 404)

    @app.get("/healthz")
    def health():
        with store.connect(path) as db:
            db.execute("SELECT 1")
        return {"status": "ok"}

    @app.get("/api/workspace")
    def workspace(request: Request, response: Response):
        owner = request.state.owner
        with store.connect(path, write=True) as db:
            if not db.execute("SELECT 1 FROM workspaces WHERE owner=?", (owner,)).fetchone():
                owner = secrets.token_urlsafe(32)
                store.seed(db, owner, app.state.samples)
                response.set_cookie(
                    "folio",
                    owner,
                    httponly=True,
                    samesite="strict",
                    secure=request.url.scheme == "https",
                    max_age=604800,
                )
            return {**store.listing(db, owner), "model": model}

    @app.post("/api/sources", status_code=201)
    def upload(request: Request, file: UploadFile):
        name = (file.filename or "").replace("\\", "/").split("/")[-1].strip()
        if not 1 <= len(name) <= 140 or not name.isprintable():
            raise HTTPException(400, "Choose a shorter, printable file name.")
        if not workers.acquire(blocking=False):
            raise HTTPException(429, "Index busy. Try again shortly.")
        try:
            source = index(name, file.file.read(MAX_BYTES + 1))
        except InvalidDocument as exc:
            raise HTTPException(422, str(exc)) from exc
        finally:
            workers.release()
        with store.connect(path, write=True) as db:
            store.insert(db, request.state.owner, source)
        return {"id": source.id, "name": name, "sample": False}

    @app.get("/api/sources/{file_id}")
    def read_source(request: Request, file_id: str):
        with store.connect(path) as db:
            source = store.lookup(db, request.state.owner, file_id)
            return {"name": source.name, "chunks": source.chunks}

    @app.delete("/api/sources/{file_id}")
    def delete_source(request: Request, file_id: str):
        with store.connect(path, write=True) as db:
            store.remove(db, request.state.owner, file_id)
        return {"ok": True}

    @app.get("/api/chats/{chat_id}")
    def chat(request: Request, chat_id: str):
        with store.connect(path) as db:
            return store.history(db, request.state.owner, chat_id)

    @app.delete("/api/chats/{chat_id}")
    def delete_chat(request: Request, chat_id: str):
        with store.connect(path, write=True) as db:
            db.execute("DELETE FROM chats WHERE owner=? AND id=?", (request.state.owner, chat_id))
        return {"ok": True}

    @app.post("/api/ask")
    def ask(request: Request, body: Question):
        owner = request.state.owner
        with store.connect(path) as db:
            turns = store.history(db, owner, body.chat)
            if len(turns) >= 40:
                raise HTTPException(409, "Start a new chat after 40 questions.")
            sources = [store.lookup(db, owner, i) for i in dict.fromkeys(body.scope)]
        previous = context_for(body.question, body.scope, turns)
        comparing = bool(COMPARE.search(body.question)) and len(sources) > 1
        missing = []
        if comparing:
            if len(sources) > 4:
                raise HTTPException(
                    422, "Compare up to four sources at a time using the source picker."
                )
            hits, missing = compare(app.state.encoder, sources, body.question)
        else:
            hits = retrieve(app.state.encoder, sources, body.question, previous)
        answer = compose(body.question, previous, hits, model, endpoint, comparing)
        if comparing:
            answer.update(comparison=True, missing=missing)
        request.state.mode, request.state.hits = answer["mode"], len(hits)
        turn = {"question": body.question, "scope": body.scope, **answer}
        with store.connect(path, write=True) as db:
            chat_id = store.save(db, owner, body.chat, turns, turn)
        return {"chat": chat_id, "turn": turn}

    app.mount("/", StaticFiles(directory=ROOT / "web", html=True))
    return app


app = create_app()
