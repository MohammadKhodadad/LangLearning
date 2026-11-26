"""Explicit offline fixture server for browser flow checks, never production use."""

import io
import os
import tempfile
import wave
import httpx
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn

from backend.app.main import app, lifespan
from backend.app.schemas import Correction, Feedback, Session
from backend.tests.test_conversation import FakeProvider


class BrowserProvider(FakeProvider):
    async def open_speech_stream(self, text: str) -> httpx.Response:
        return httpx.Response(
            200, content=await self.speech(text), headers={"content-type": "audio/wav"},
        )

    async def feedback(self, session: Session, text: str) -> Feedback:
        needs_correction = "Je appelle" in text
        return Feedback(
            encouragement="You introduced yourself. Let's keep going!",
            corrected="Bonjour, je m'appelle Jo." if needs_correction else text,
            corrections=[
                Correction(
                    original="Je appelle",
                    corrected="Je m'appelle",
                    explanation="Use the reflexive form: je m'appelle.",
                    kind="grammar",
                )
            ] if needs_correction else [],
            demonstrated=["name" if any(o.id == "name" for o in session.lesson.objectives) else session.lesson.objectives[0].id],
        )

    async def speech(self, text: str) -> bytes:
        output = io.BytesIO()
        with wave.open(output, "wb") as audio:
            audio.setnchannels(1)
            audio.setsampwidth(2)
            audio.setframerate(16000)
            audio.writeframes(b"\0" * 16000 * 2 * 3)
        return output.getvalue()


@asynccontextmanager
async def fixture_lifespan(application):
    async with lifespan(application):
        provider = BrowserProvider()
        application.state.conversation.provider = provider
        application.state.provider = provider
        yield


if __name__ == "__main__":
    print("OFFLINE BROWSER FIXTURE: fake conversation and silent audio; no AI calls.")
    with tempfile.TemporaryDirectory(prefix="parlons-browser-") as directory:
        os.environ["DATABASE_PATH"] = str(Path(directory) / "browser.sqlite3")
        os.environ["OPENAI_API_KEY"] = "offline-browser-fixture-not-a-key"
        app.router.lifespan_context = fixture_lifespan
        uvicorn.run(app, host="127.0.0.1", port=8766, access_log=False)
