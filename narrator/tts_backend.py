import base64
import re
import tomllib
from collections.abc import Awaitable, Callable
from functools import cache
from pathlib import Path
from typing import Literal, Protocol

import httpx
from pydantic import BaseModel


class VoiceOption(BaseModel):
    id: str
    gender: Literal["male", "female"] | None = None


@cache
def casting() -> dict:
    return tomllib.loads((Path(__file__).parent / "worlds" / "casting.toml").read_text())


def said_right(text: str) -> str:
    """The city's names with their sound written out, in the engine's own form: [Ikebe](/ikˈAbA/)."""
    names = casting()["say"]
    found = "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True))
    return re.sub(rf"(?<![\w\[])({found})(?![\w])", lambda m: f"[{m[1]}](/{names[m[1]]}/)", text.replace("[", "(").replace("]", ")"))


class TTSBackend(Protocol):
    voices: list[VoiceOption]

    async def synthesize(self, text: str, voice: str) -> bytes: ...
    async def unload(self) -> None: ...


class KokoroBackend:
    """Talks to a local Kokoro server exposing an OpenAI-compatible
    /v1/audio/speech endpoint (the shape remsky/Kokoro-FastAPI and similar
    self-hosted wrappers use). base_url is a config default, not a protocol
    constant - point it at whatever the real deployment ends up running on.

    Voice IDs verified against hexgrad/Kokoro-82M's own VOICES.md
    (Apache 2.0), American English subset only, 2026-08-23.
    """

    voices = [
        VoiceOption(id="af_heart", gender="female"),
        VoiceOption(id="af_bella", gender="female"),
        VoiceOption(id="af_nova", gender="female"),
        VoiceOption(id="af_sarah", gender="female"),
        VoiceOption(id="am_adam", gender="male"),
        VoiceOption(id="am_michael", gender="male"),
        VoiceOption(id="am_onyx", gender="male"),
        VoiceOption(id="am_echo", gender="male"),
        # More people for the street (2026-12-29): graded C or better in VOICES.md, some British.
        VoiceOption(id="af_kore", gender="female"),
        VoiceOption(id="bf_isabella", gender="female"),
        VoiceOption(id="af_aoede", gender="female"),
        VoiceOption(id="bf_emma", gender="female"),
        VoiceOption(id="am_fenrir", gender="male"),
        VoiceOption(id="bm_george", gender="male"),
        VoiceOption(id="am_puck", gender="male"),
        VoiceOption(id="bm_fable", gender="male"),
    ]

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:8880",
        model: str = "kokoro",
        speech_fn: Callable[[str, str], Awaitable[bytes]] | None = None,
    ) -> None:
        self.base_url = base_url
        self.model = model
        self._speech_fn = speech_fn or self._default_speech

    async def _default_speech(self, text: str, voice: str) -> bytes:
        try:
            async with httpx.AsyncClient(timeout=60) as client:
                response = await client.post(
                    f"{self.base_url}/v1/audio/speech",
                    json={"model": self.model, "voice": voice, "input": text, "response_format": "wav"},
                )
                response.raise_for_status()
                return response.content
        except httpx.HTTPError as e:
            raise ValueError(f"tts request failed: {e}") from e

    async def synthesize(self, text: str, voice: str) -> bytes:
        return await self._speech_fn(text, voice)

    async def perform(self, text: str, voice: str, speed: float = 1.0) -> tuple[bytes, list]:
        """The line spoken, and when each word is said: [[word, start, end], ...] in seconds."""
        try:
            async with httpx.AsyncClient(timeout=60) as client:
                response = await client.post(f"{self.base_url}/dev/captioned_speech", json={
                    "model": self.model, "voice": voice, "input": said_right(text), "response_format": "wav", "speed": speed,
                    "stream": False, "lang_code": "b" if voice.startswith("b") else "a"})
                response.raise_for_status()
                answer = response.json()
            words = [[w["word"], round(w["start_time"], 2), round(w["end_time"], 2)] for w in answer.get("timestamps") or []
                     if re.search(r"\w", w["word"])]
            return base64.b64decode(answer["audio"]), words
        except (httpx.HTTPError, KeyError, ValueError, TypeError) as e:
            raise ValueError(f"tts request failed: {e}") from e

    async def unload(self) -> None:
        # Kokoro-FastAPI's own /dev/unload (gated behind ALLOW_DEV_UNLOAD,
        # "for homelab deployments where GPU memory is shared across
        # services" - exactly this deployment) frees its ~1GB resident
        # footprint; the model reloads automatically on the next
        # synthesize() call, same auto-reload shape as Ollama's unload().
        # Real, live-verified need: on an 8GB card, Kokoro's permanent
        # footprint alone was enough to push scene-image generation's peak
        # VAE-decode allocation into a CUDA OOM.
        try:
            async with httpx.AsyncClient(timeout=60) as client:
                response = await client.post(f"{self.base_url}/dev/unload")
                response.raise_for_status()
        except httpx.HTTPError as e:
            raise ValueError(f"tts unload failed: {e}") from e


class OpenAITTSBackend:
    """Hosted fallback: OpenAI's /v1/audio/speech endpoint. Voice IDs and
    the request shape verified against OpenAI's own API docs, 2026-08-23 -
    OpenAI publishes no gender label for these voices (tonal descriptors
    only), so VoiceOption.gender is deliberately left unset for all of them.
    """

    voices = [
        VoiceOption(id="alloy"),
        VoiceOption(id="echo"),
        VoiceOption(id="fable"),
        VoiceOption(id="onyx"),
        VoiceOption(id="nova"),
        VoiceOption(id="shimmer"),
    ]

    def __init__(
        self,
        api_key: str,
        base_url: str = "https://api.openai.com",
        model: str = "tts-1",
        speech_fn: Callable[[str, str], Awaitable[bytes]] | None = None,
    ) -> None:
        self.api_key = api_key
        self.base_url = base_url
        self.model = model
        self._speech_fn = speech_fn or self._default_speech

    async def _default_speech(self, text: str, voice: str) -> bytes:
        try:
            async with httpx.AsyncClient(timeout=60) as client:
                response = await client.post(
                    f"{self.base_url}/v1/audio/speech",
                    json={"model": self.model, "voice": voice, "input": text, "response_format": "wav"},
                    headers={"Authorization": f"Bearer {self.api_key}"},
                )
                response.raise_for_status()
                return response.content
        except httpx.HTTPError as e:
            raise ValueError(f"tts request failed: {e}") from e

    async def synthesize(self, text: str, voice: str) -> bytes:
        return await self._speech_fn(text, voice)

    async def unload(self) -> None:
        pass  # hosted backend - no local VRAM to free
