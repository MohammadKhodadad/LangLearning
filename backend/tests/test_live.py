import asyncio
import json
import unittest
from unittest.mock import AsyncMock, patch

import httpx
from fastapi import HTTPException

from backend.app.live import LiveCalls, LiveOffer, PILOTS, live_config
from backend.app.providers import OpenAIProvider, ProviderError


class LiveTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.provider = OpenAIProvider("test-key", "transcribe", "speech", "coral")
        await self.provider.close()
        self.requests = []

        def handler(request):
            self.requests.append(request)
            if request.url.path.endswith("/hangup"):
                return httpx.Response(200)
            self.assertIn(b"semantic_vad", request.content)
            self.assertIn(b"repeat", request.content)
            self.assertIn(b"French A2", request.content)
            return httpx.Response(
                201, text="v=0\r\nanswer", headers={"Location": "/v1/realtime/calls/rtc_fixture"},
            )

        self.provider.client = httpx.AsyncClient(
            base_url="https://test.invalid/", transport=httpx.MockTransport(handler),
        )
        self.calls = LiveCalls(self.provider)
        self.offer = LiveOffer(pilot_id=PILOTS[0]["id"], sdp="v=0\r\nfixture")

    async def asyncTearDown(self):
        await self.calls.close()
        await self.provider.close()

    async def test_server_config_and_owned_call_lifecycle(self):
        result = await self.calls.start("alice", self.offer)
        self.assertEqual(result["sdp"], "v=0\r\nanswer")
        self.assertEqual(result["max_seconds"], 600)
        self.assertNotIn("test-key", json.dumps(result))
        with self.assertRaises(HTTPException) as duplicate:
            await self.calls.start("alice", self.offer)
        self.assertEqual(duplicate.exception.status_code, 409)
        with self.assertRaises(HTTPException) as other_owner:
            await self.calls.end("bob", result["id"])
        self.assertEqual(other_owner.exception.status_code, 404)
        await self.calls.end("alice", result["id"])
        self.assertFalse(self.calls.calls)
        self.assertTrue(str(self.requests[-1].url).endswith("/rtc_fixture/hangup"))

    async def test_provider_failure_does_not_block_retry_and_unknown_pilot_does_not_connect(self):
        with self.assertRaises(HTTPException):
            await self.calls.start("alice", self.offer.model_copy(update={"pilot_id": "unknown"}))
        self.assertFalse(self.requests)
        with patch.object(self.provider, "request", AsyncMock(side_effect=ProviderError("Unavailable"))):
            with self.assertRaises(ProviderError):
                await self.calls.start("alice", self.offer)
        self.assertFalse(self.calls.connecting)
        result = await self.calls.start("alice", self.offer)
        self.assertIn(result["id"], self.calls.calls)

    async def test_live_model_selection_reaches_provider_and_rejects_text_models(self):
        for model in ("gpt-6-luna", "unknown-model"):
            with self.assertRaises(HTTPException) as invalid:
                await self.calls.start("alice", self.offer.model_copy(update={"model": model}))
            self.assertEqual(invalid.exception.status_code, 422)
        self.assertFalse(self.requests)
        self.assertFalse(self.calls.connecting)
        for selected in ("gpt-realtime-2.1-mini", None):
            with self.subTest(model=selected), patch.dict("os.environ", {"REALTIME_MODEL": "custom-realtime"}):
                send = AsyncMock(return_value=httpx.Response(
                    201, text="v=0\r\nanswer", headers={"Location": "/v1/realtime/calls/rtc_fixture"},
                ))
                with patch.object(self.provider, "request", send):
                    result = await self.calls.start("alice", self.offer.model_copy(update={"model": selected}))
                    config = json.loads(send.call_args.kwargs["files"]["session"][1])
                    self.assertEqual(config["model"], selected or "custom-realtime")
                    self.assertEqual(config["audio"]["output"]["voice"], "marin")
                    self.assertIn("Written transcription formatting is not a spoken error", config["instructions"])
                    await self.calls.end("alice", result["id"])
                self.assertFalse(self.calls.calls)

    async def test_expiry_hangs_up_and_failed_end_retains_retry_handle(self):
        result = await self.calls.start("alice", self.offer)
        task = self.calls.calls[result["id"]].expiry
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        with patch.object(self.provider, "request", AsyncMock(side_effect=ProviderError("Unavailable"))):
            with self.assertRaises(ProviderError):
                await self.calls.end("alice", result["id"])
        self.assertIn(result["id"], self.calls.calls)
        with patch("backend.app.live.asyncio.sleep", AsyncMock()):
            await self.calls.expire(result["id"])
        self.assertNotIn(result["id"], self.calls.calls)

    async def test_peer_already_closed_is_an_idempotent_hangup(self):
        result = await self.calls.start("alice", self.offer)
        await self.provider.close()
        self.provider.client = httpx.AsyncClient(
            base_url="https://test.invalid/",
            transport=httpx.MockTransport(lambda request: httpx.Response(404)),
        )
        await self.calls.end("alice", result["id"])
        self.assertFalse(self.calls.calls)

    async def test_every_a2_scenario_can_connect_with_its_own_context(self):
        for pilot in PILOTS:
            with self.subTest(level=pilot["level"]):
                self.requests.clear()
                result = await self.calls.start("alice", LiveOffer(pilot_id=pilot["id"], sdp=self.offer.sdp))
                try:
                    session_json = self.requests[0].content.decode().split(
                        "Content-Type: application/json\r\n\r\n", 1,
                    )[1].split("\r\n--", 1)[0]
                    instructions = json.loads(session_json)["instructions"]
                    self.assertIn(pilot["scenario"], instructions)
                    self.assertIn("Written transcription formatting is not a spoken error", instructions)
                    self.assertIn("is already correct. Accept it and continue", instructions)
                    self.assertIn("'on peut se retrouve' must become 'on peut se retrouver'", instructions)
                    self.assertIn("Never replace correct inversion", instructions)
                    self.assertIn("Never ask the learner to say, remove or change a period", instructions)
                    self.assertIn("not verbatim matching", instructions)
                finally:
                    await self.calls.end("alice", result["id"])
                self.assertFalse(self.calls.calls)

    def test_contexts_are_original_a2_and_microphone_turns_allow_interruptions(self):
        for pilot in PILOTS:
            config = live_config(pilot)
            self.assertIn(pilot["scenario"], config["instructions"])
            self.assertIn("Wait for that retry", config["instructions"])
            self.assertIn("Check grammar separately", config["instructions"])
            self.assertTrue(config["audio"]["input"]["turn_detection"]["interrupt_response"])
            self.assertEqual(config["audio"]["input"]["transcription"]["language"], "fr")
