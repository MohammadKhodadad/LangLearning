import logging
import os
import asyncio
import secrets
import httpx
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit
from uuid import UUID

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.exceptions import RequestValidationError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .conversation import Conversation, ConversationError
from .auth import Auth, AuthError, COOKIE_NAME, Credentials, Login, SESSION_SECONDS, SignupRequest
from .curriculum import load_lessons, topic_lesson
from .images import IMAGE_ROOT, load_images
from .providers import OpenAIProvider, ProviderError
from .schemas import (
    ContinueRequest, EditRequest, RegenerateRequest, ReviseMessageRequest, RewriteRequest,
    Session, StartRequest, StrictModel, TextAttemptRequest, TopicStartRequest,
)
from .storage import Storage, StorageConflict
from .support import recommendations_for
from .live import LiveCalls, LiveOffer, live_catalog, realtime_models

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")
MODELS = list(dict.fromkeys(
    model.strip()
    for model in os.getenv(
        "CONVERSATION_MODELS", "gpt-4.1-mini,gpt-4.1,gpt-4o-mini"
    ).split(",")
    if model.strip()
))
if not MODELS:
    raise ValueError("CONVERSATION_MODELS must contain at least one model ID")
MODELS = list(dict.fromkeys([*MODELS, "gpt-6-luna"]))
LESSONS = load_lessons(ROOT / "curriculum")
MAX_AUDIO_BYTES = 10 * 1024 * 1024
AUDIO_TYPES = {
    "audio/webm", "audio/mp4", "audio/mpeg", "audio/wav", "audio/x-wav", "audio/ogg",
}
logger = logging.getLogger("parlons")


@asynccontextmanager
async def lifespan(app: FastAPI):
    provider = OpenAIProvider(
        os.getenv("OPENAI_API_KEY", ""),
        os.getenv("TRANSCRIPTION_MODEL", "gpt-4o-mini-transcribe"),
        os.getenv("SPEECH_MODEL", "gpt-4o-mini-tts"),
        os.getenv("SPEECH_VOICE", "coral"),
    )
    try:
        app.state.provider = provider
        app.state.live_calls = LiveCalls(provider)
        app.state.conversation = Conversation(
            Storage(Path(os.getenv("DATABASE_PATH", str(ROOT / "data" / "parlons.sqlite3")))),
            provider,
        )
        app.state.auth = Auth(app.state.conversation.storage)
        app.state.password_slots = asyncio.Semaphore(2)
        yield
    finally:
        await app.state.live_calls.close()
        await provider.close()


app = FastAPI(title="Parlons", lifespan=lifespan)
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "[::1]", "testserver"]
)


@app.middleware("http")
async def local_origin_guard(request: Request, call_next):
    if request.url.path.startswith("/api"):
        origin = request.headers.get("origin")
        if origin and urlsplit(origin).netloc != request.headers.get("host"):
            return JSONResponse({"detail": "Cross-origin API access is not allowed."}, status_code=403)
        public = {
            "/api/config", "/api/auth/me", "/api/auth/signup", "/api/auth/login",
        }
        login = request.app.state.auth.authenticate(request.cookies.get(COOKIE_NAME, ""))
        request.state.login = login
        if request.url.path not in public and login is None:
            return JSONResponse({"detail": "Please sign in to access your conversations."}, status_code=401)
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            if request.headers.get("x-parlons-request") != "1":
                return JSONResponse({"detail": "Missing application request header."}, status_code=403)
            if request.url.path not in {"/api/auth/signup", "/api/auth/login"}:
                csrf = request.headers.get("x-csrf-token", "")
                if login is None or not secrets.compare_digest(csrf.encode(), login.csrf.encode()):
                    return JSONResponse({"detail": "Your session security token changed. Refresh and try again."}, status_code=403)
        length = request.headers.get("content-length")
        if length:
            try:
                too_large = int(length) > MAX_AUDIO_BYTES + 1024 * 1024
            except ValueError:
                return JSONResponse({"detail": "Invalid content length."}, status_code=400)
            if too_large:
                return JSONResponse({"detail": "Upload is too large. Maximum recording size is 10 MB."}, status_code=413)
    return await call_next(request)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self'; style-src 'self'; "
        "img-src 'self' data:; media-src 'self' blob:; connect-src 'self'; "
        "frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
    )
    if request.url.path.startswith("/api"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(ConversationError)
async def conversation_error(_request: Request, error: ConversationError):
    return JSONResponse({"detail": error.detail}, status_code=error.status)


@app.exception_handler(AuthError)
async def auth_error(_request: Request, error: AuthError):
    return JSONResponse({"detail": error.detail}, status_code=error.status)


@app.exception_handler(StorageConflict)
async def storage_conflict(_request: Request, error: StorageConflict):
    return JSONResponse({"detail": str(error)}, status_code=409)


@app.exception_handler(RequestValidationError)
async def validation_error(_request: Request, error: RequestValidationError):
    details = "; ".join(
        f"{'.'.join(str(part) for part in item['loc'][1:])}: {item['msg']}"
        for item in error.errors()
    )
    return JSONResponse({"detail": details}, status_code=422)


@app.exception_handler(ProviderError)
async def provider_error(_request: Request, error: ProviderError):
    logger.warning("AI provider operation failed: %s", error)
    return JSONResponse({"detail": str(error)}, status_code=502)


def engine(request: Request) -> Conversation:
    login: Login | None = request.state.login
    if login is None:
        raise HTTPException(401, "Please sign in.")
    shared = request.app.state.conversation
    return Conversation(shared.storage.for_user(login.user.id), shared.provider, shared.lock)


def login_response(login: Login, auth: Auth) -> JSONResponse:
    response = JSONResponse({
        "user": login.user.model_dump(), "csrf_token": login.csrf,
        "legacy_count": auth.legacy_count(login.user),
    })
    response.set_cookie(
        COOKIE_NAME, login.token, max_age=SESSION_SECONDS, httponly=True,
        secure=auth.secure_cookie, samesite="strict", path="/",
    )
    return response


@app.get("/api/auth/me")
async def me(request: Request):
    login: Login | None = request.state.login
    return {
        "user": login.user if login else None,
        "csrf_token": login.csrf if login else None,
        "legacy_count": request.app.state.auth.legacy_count(login.user) if login else 0,
    }


@app.post("/api/auth/signup")
async def signup(body: SignupRequest, request: Request):
    auth: Auth = request.app.state.auth
    address = request.client.host if request.client else "unknown"
    async with request.app.state.password_slots:
        login = await asyncio.to_thread(auth.signup, body, address)
    old: Login | None = request.state.login
    if old:
        auth.logout(old.token)
    return login_response(login, auth)


@app.post("/api/auth/login")
async def signin(body: Credentials, request: Request):
    auth: Auth = request.app.state.auth
    address = request.client.host if request.client else "unknown"
    async with request.app.state.password_slots:
        login = await asyncio.to_thread(auth.signin, body, address)
    old: Login | None = request.state.login
    if old:
        auth.logout(old.token)
    return login_response(login, auth)


@app.post("/api/auth/logout", status_code=204)
async def logout(request: Request):
    login: Login = request.state.login
    request.app.state.auth.logout(login.token)
    response = Response(status_code=204)
    response.delete_cookie(
        COOKIE_NAME, path="/", secure=request.app.state.auth.secure_cookie,
        httponly=True, samesite="strict",
    )
    return response


@app.post("/api/auth/import-history")
async def import_history(request: Request):
    async with request.app.state.conversation.lock:
        return {"imported": request.app.state.auth.import_legacy(request.state.login.user)}


@app.get("/api/config")
async def config():
    return {
        "models": MODELS,
        "realtime_models": realtime_models(),
        "realtime_default_model": os.getenv("REALTIME_MODEL", "gpt-realtime"),
        "speeds": [0.65, 0.8, 1, 1.15],
        "configured": bool(os.getenv("OPENAI_API_KEY", "").strip()),
        "max_recording_seconds": 60,
        "qa_max_recording_seconds": 180,
    }


@app.get("/api/curriculum")
async def curriculum(request: Request):
    storage = engine(request).storage
    return {
        "lessons": list(LESSONS.values()),
        "sessions": storage.summaries(),
        "task_progress": storage.task_progress(LESSONS),
        "bands": ["A1", "A2", "B1", "B2", "C1", "C2"],
        "live_pilots": live_catalog(LESSONS),
    }


@app.post("/api/live-calls")
async def start_live(body: LiveOffer, request: Request):
    return await request.app.state.live_calls.start(request.state.login.user.id, body)


@app.post("/api/live-calls/{call_id}/end", status_code=204)
async def end_live(call_id: UUID, request: Request):
    await request.app.state.live_calls.end(request.state.login.user.id, str(call_id))


@app.get("/api/images/{image_id}")
async def task_image(image_id: str):
    image = load_images().get(image_id)
    if image is None:
        raise HTTPException(404, "This task photo is not available.")
    return FileResponse(IMAGE_ROOT / image.filename, media_type="image/jpeg")


@app.post("/api/sessions", response_model=Session)
async def start(body: StartRequest, request: Request):
    if body.model not in MODELS:
        raise HTTPException(422, "Choose one of the configured conversation models.")
    lesson = LESSONS.get(body.lesson_id)
    if lesson is None:
        raise HTTPException(404, "This lesson is not available yet.")
    return await engine(request).start(str(body.request_id), lesson, body.model)


@app.get("/api/sessions/{session_id}", response_model=Session)
async def session(session_id: UUID, request: Request):
    return engine(request).get(str(session_id))


@app.get("/api/sessions/{session_id}/recommendations")
async def recommendations(session_id: UUID, request: Request):
    current = engine(request).get(str(session_id))
    return {
        "items": current.lesson.recommendations or recommendations_for(current.lesson),
        "scope": "General level support" if current.lesson.type == "Topic practice" else "Lesson-matched support",
    }


@app.post("/api/topic-sessions", response_model=Session)
async def start_topic(body: TopicStartRequest, request: Request):
    if body.model not in MODELS:
        raise HTTPException(422, "Choose one of the configured conversation models.")
    return await engine(request).start(
        str(body.request_id), topic_lesson(body.topic, body.cefr), body.model,
    )


@app.post("/api/sessions/{session_id}/attempts/text", response_model=Session)
async def text_attempt(session_id: UUID, body: TextAttemptRequest, request: Request):
    return await engine(request).submit(
        str(session_id), str(body.request_id), body.turn, text=body.text.strip(),
        history_version=body.history_version,
    )


@app.post("/api/sessions/{session_id}/attempts/audio", response_model=Session)
async def audio_attempt(
    session_id: UUID,
    request: Request,
    request_id: Annotated[UUID, Form()],
    turn: Annotated[int, Form(ge=0)],
    audio: Annotated[UploadFile, File()],
    history_version: Annotated[int, Form(ge=0)] = 0,
):
    content_type = (audio.content_type or "").split(";")[0].strip().lower()
    if content_type not in AUDIO_TYPES:
        await audio.close()
        raise HTTPException(415, "Unsupported audio format. Try another browser or use text input.")
    try:
        data = await audio.read(MAX_AUDIO_BYTES + 1)
    finally:
        await audio.close()
    if not data:
        raise HTTPException(422, "The recording is empty. Please record again.")
    if len(data) > MAX_AUDIO_BYTES:
        raise HTTPException(413, "The recording exceeds 10 MB. Please send a shorter recording.")
    return await engine(request).submit(
        str(session_id), str(request_id), turn, audio=data, content_type=content_type,
        history_version=history_version,
    )


@app.patch("/api/sessions/{session_id}/attempts/{attempt_id}", response_model=Session)
async def edit(session_id: UUID, attempt_id: UUID, body: EditRequest, request: Request):
    return await engine(request).evaluate(str(session_id), str(attempt_id), body.text)


@app.post("/api/sessions/{session_id}/attempts/{attempt_id}/feedback", response_model=Session)
async def evaluate(session_id: UUID, attempt_id: UUID, request: Request):
    return await engine(request).evaluate(str(session_id), str(attempt_id))


@app.post("/api/sessions/{session_id}/continue", response_model=Session)
async def advance(session_id: UUID, body: ContinueRequest, request: Request):
    return await engine(request).advance(
        str(session_id), str(body.attempt_id), str(body.request_id),
    )


@app.post("/api/sessions/{session_id}/finish", response_model=Session)
async def finish(session_id: UUID, request: Request):
    return await engine(request).finish(str(session_id))


@app.patch("/api/sessions/{session_id}/messages/{message_id}", response_model=Session)
async def revise_message(
    session_id: UUID, message_id: UUID, body: ReviseMessageRequest, request: Request,
):
    return await engine(request).rewrite(
        str(session_id), str(message_id), str(body.request_id),
        body.history_version, "edit", text=body.text,
    )


@app.post("/api/sessions/{session_id}/messages/{message_id}/redo", response_model=Session)
async def redo_message(
    session_id: UUID, message_id: UUID, body: RewriteRequest, request: Request,
):
    return await engine(request).rewrite(
        str(session_id), str(message_id), str(body.request_id),
        body.history_version, "redo",
    )


@app.post("/api/sessions/{session_id}/messages/{message_id}/regenerate", response_model=Session)
async def regenerate_message(
    session_id: UUID, message_id: UUID, body: RegenerateRequest, request: Request,
):
    return await engine(request).rewrite(
        str(session_id), str(message_id), str(body.request_id),
        body.history_version, "regenerate", settings=body.settings,
    )


@app.delete("/api/sessions/{session_id}", status_code=204)
async def delete(session_id: UUID, request: Request):
    await engine(request).delete(str(session_id))
    return Response(status_code=204)


class AudioRequest(StrictModel):
    kind: Literal["message", "correction"]
    target_id: UUID


@app.post("/api/sessions/{session_id}/audio")
async def speech(session_id: UUID, body: AudioRequest, request: Request):
    text = audio_text(engine(request), str(session_id), body.kind, str(body.target_id))
    data = await request.app.state.provider.speech(text)
    return Response(data, media_type="audio/mpeg")


def audio_text(
    conversation: Conversation, session_id: str,
    kind: Literal["message", "correction"], target: str,
) -> str:
    current = conversation.get(session_id)
    if kind == "message":
        message = next(
            (m for m in current.messages if m.id == target and m.role == "assistant"), None,
        )
        if message is None:
            raise HTTPException(404, "This message could not be found.")
        text = message.text
    else:
        attempt = conversation.attempt(current, target)
        if attempt.feedback is None:
            raise HTTPException(409, "Wait for feedback before playing the correction.")
        text = attempt.feedback.corrected
    return text


@app.get("/api/sessions/{session_id}/audio/{target_id}")
async def streamed_speech(
    session_id: UUID, target_id: UUID, request: Request,
    kind: Literal["message", "correction"] = "message",
):
    text = audio_text(engine(request), str(session_id), kind, str(target_id))
    response = await request.app.state.provider.open_speech_stream(text)

    async def chunks():
        try:
            async for chunk in response.aiter_bytes():
                yield chunk
        except httpx.RequestError:
            logger.warning("Speech stream interrupted")
            raise
        finally:
            await response.aclose()

    return StreamingResponse(
        chunks(), media_type=response.headers.get("content-type", "audio/mpeg"),
    )


DIST = ROOT / "frontend" / "dist"
if (DIST / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")


@app.get("/")
async def index():
    if not (DIST / "index.html").is_file():
        return JSONResponse(
            {"detail": "Frontend not built. Run npm run build in frontend, then restart the backend."},
            status_code=503,
        )
    return FileResponse(DIST / "index.html")
