import asyncio
import hashlib
import re
import secrets
from contextlib import asynccontextmanager, suppress
from pathlib import Path as FilePath
from typing import Annotated

from fastapi import Depends, FastAPI, Path, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from itsdangerous import BadSignature, URLSafeTimedSerializer
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException

from app.agent.graph import ConversationGraph
from app.agent.provider import GroqProvider
from app.agent.schemas import Category, ChatInput, ChatReply, Expression, MemoryEdit, MemoryInput, MemorySettings
from app.api.sessions import Sessions
from app.config import Settings
from app.errors import AppError
from app.memory.repository import MemoryRepository
from app.memory.service import MEMORY_LIMIT, require_safe_value

WEB = FilePath(__file__).resolve().parents[1] / "web"
COOKIE_AGE = 365 * 24 * 60 * 60
MAX_BODY = 32 * 1024
MemoryId = Annotated[int, Path(ge=1, le=2147483647)]


def error_response(status, code, message):
    return JSONResponse({"error": {"code": code, "message": message}}, status_code=status)


class BodyLimit:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] not in {"POST", "PUT", "PATCH", "DELETE"}:
            await self.app(scope, receive, send)
            return
        body = bytearray()
        try:
            async with asyncio.timeout(5):
                while True:
                    part = await receive()
                    if part["type"] == "http.disconnect":
                        return
                    body.extend(part.get("body", b""))
                    if len(body) > MAX_BODY:
                        await error_response(413, "body_limit", "The request is too large.")(scope, receive, send)
                        return
                    if not part.get("more_body"):
                        break
        except TimeoutError:
            await error_response(408, "body_timeout", "The request took too long to arrive.")(scope, receive, send)
            return

        sent = False

        async def replay():
            nonlocal sent
            if sent:
                return await receive()
            sent = True
            return {"type": "http.request", "body": bytes(body), "more_body": False}

        await self.app(scope, replay, send)


def create_app(settings=None, provider=None):
    settings = settings or Settings()
    repository = MemoryRepository(settings.database)
    conversations = ConversationGraph(
        provider if provider is not None else GroqProvider(settings),
        repository, settings.context_turns,
    )
    sessions = Sessions(conversations.discard)
    signer = URLSafeTimedSerializer(
        settings.secret, salt="deskmate-browser-v1",
        signer_kwargs={"digest_method": hashlib.sha256},
    )
    cookie_name = "__Host-deskmate" if settings.hosted else "deskmate"

    async def sweep():
        while True:
            await asyncio.sleep(30)
            sessions.expire()

    @asynccontextmanager
    async def lifespan(_app):
        try:
            repository.initialize()
        except (SQLAlchemyError, OSError):
            raise RuntimeError("DeskMate could not initialize its database. Check configuration and access.") from None
        task = asyncio.create_task(sweep())
        try:
            yield
        finally:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
            repository.engine.dispose()

    api = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    api.add_middleware(BodyLimit)
    api.mount("/assets", StaticFiles(directory=WEB), name="assets")

    @api.middleware("http")
    async def security_headers(request, call_next):
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; object-src 'none'; base-uri 'none'; "
            "frame-ancestors 'none'; form-action 'self'"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        if not request.url.path.startswith("/assets/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @api.exception_handler(AppError)
    async def safe_error(_request, exc):
        return error_response(exc.status, exc.code, exc.message)

    @api.exception_handler(RequestValidationError)
    async def invalid_request(_request, _exc):
        return error_response(422, "invalid_input", "Check the request fields and length limits.")

    @api.exception_handler(SQLAlchemyError)
    async def database_error(_request, _exc):
        return error_response(503, "database_unavailable", "Saved memory is temporarily unavailable. Try again.")

    @api.exception_handler(HTTPException)
    async def http_error(_request, exc):
        return error_response(exc.status_code, "http_error", "This request could not be served.")

    def read_identity(request):
        try:
            value = signer.loads(request.cookies.get(cookie_name, ""), max_age=COOKIE_AGE)
        except BadSignature:
            return None
        return value if isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value) else None

    def identify(request: Request):
        identity = read_identity(request)
        if request.method not in {"GET", "HEAD"}:
            origin = request.headers.get("origin")
            expected = settings.origin or f"{request.url.scheme}://{request.url.netloc}"
            if (
                request.headers.get("x-deskmate-request") != "1"
                or request.headers.get("sec-fetch-site") == "cross-site"
                or (origin is not None and origin != expected)
            ):
                raise AppError(403, "origin_denied", "Send the request from the DeskMate page.")
            if identity is None:
                raise AppError(401, "identity_required", "Reload DeskMate to start a browser session.")
        if identity is None:
            raise AppError(401, "identity_required", "Open DeskMate to start a browser session.")
        return identity

    def require_enabled(store):
        if not store.enabled():
            raise AppError(409, "memory_disabled", "Enable long-term memory before saving or editing a fact.")

    @api.get("/")
    def index(request: Request):
        response = FileResponse(WEB / "index.html")
        if read_identity(request) is None:
            response.set_cookie(
                cookie_name, signer.dumps(secrets.token_hex(32)), max_age=COOKIE_AGE,
                httponly=True, secure=settings.hosted, samesite="lax", path="/",
            )
        return response

    @api.get("/health")
    def health():
        repository.ping()
        return {
            "status": "ok", "database": "available", "model": settings.model,
            "provider": "mock" if provider is not None else (
                "configured" if settings.api_key else "unconfigured"
            ),
            "expressions": list(Expression), "memory_categories": list(Category),
        }

    @api.post("/v1/chat", response_model=ChatReply)
    def chat(data: ChatInput, identity: str = Depends(identify)):
        with sessions.use(identity, chat=True) as session:
            reply, session.thread, reply.context_reset = conversations.run(identity, data.message, session.thread)
            return reply

    @api.post("/v1/chat/reset")
    def reset(identity: str = Depends(identify)):
        with sessions.use(identity) as session:
            sessions.reset(session)
            return {"status": "reset", "conversation_id": session.id}

    @api.get("/v1/memory")
    def list_memory(identity: str = Depends(identify)):
        with repository.transaction(identity) as store:
            return {"memories": [row.public() for row in store.records()]}

    @api.get("/v1/memory/settings", response_model=MemorySettings)
    def get_settings(identity: str = Depends(identify)):
        with repository.transaction(identity) as store:
            return {"enabled": store.enabled()}

    @api.put("/v1/memory/settings", response_model=MemorySettings)
    def set_settings(data: MemorySettings, identity: str = Depends(identify)):
        with sessions.use(identity) as session:
            with repository.transaction(identity) as store:
                changed = data.enabled != store.enabled()
                store.set_enabled(data.enabled)
            if changed:
                sessions.reset(session)
        return data

    @api.post("/v1/memory")
    def add_memory(data: MemoryInput, identity: str = Depends(identify)):
        require_safe_value(data.category, data.value)
        with sessions.use(identity) as session:
            with repository.transaction(identity) as store:
                require_enabled(store)
                status, record = store.upsert(data.category, data.value, MEMORY_LIMIT)
                if record is None:
                    raise AppError(409, "memory_limit", "Delete a saved memory before adding another.")
                result = record.public()
            if status == "saved":
                sessions.reset(session)
        return {"status": status, "memory": result}

    @api.patch("/v1/memory/{memory_id}")
    def edit_memory(memory_id: MemoryId, data: MemoryEdit, identity: str = Depends(identify)):
        with sessions.use(identity) as session:
            with repository.transaction(identity) as store:
                record = store.get(memory_id)
                require_enabled(store)
                category = Category(record.category)
                require_safe_value(category, data.value)
                status, record = store.upsert(category, data.value, MEMORY_LIMIT)
                result = record.public()
            if status == "saved":
                sessions.reset(session)
        return {"status": status, "memory": result}

    @api.delete("/v1/memory/{memory_id}")
    def delete_memory(memory_id: MemoryId, identity: str = Depends(identify)):
        with sessions.use(identity) as session:
            with repository.transaction(identity) as store:
                store.delete(store.get(memory_id))
            sessions.reset(session)
        return {"status": "deleted"}

    @api.delete("/v1/memory")
    def clear_memory(identity: str = Depends(identify)):
        with sessions.use(identity) as session:
            with repository.transaction(identity) as store:
                records = store.records()
                for row in records:
                    store.delete(row)
            sessions.reset(session)
        return {"status": "deleted", "count": len(records)}

    return api


app = create_app()
