import json
import asyncio
import time
import os
import re
from collections.abc import Awaitable, Callable
from typing import Annotated, Literal, Protocol, Union, runtime_checkable

import ollama
from pydantic_core import from_json
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from narrator.tools import ApplyCharacterUpdate, OfferChrome, RememberNPC, RequestRoll, UpdateWorld


_SUMMARY_SYSTEM_PROMPT = (
    "Summarize the following tabletop RPG session events in 2-3 sentences. "
    "Preserve named characters, promises, and key decisions made. Prose only, no lists."
)


# Each variant pairs a Literal tag with the *real* argument model from
# narrator/tools.py (not a loose dict) - Ollama's structured-output format
# param is a real JSON schema it constrains generation against, so a bare
# `tool_args: dict` gives the model nothing to be constrained by beyond the
# tool's name. This is what actually stops a model from inventing a
# plausible-but-wrong shape (e.g. `{"scene": ..., "enemies": [...]}` for
# start_combat, which only ever takes `{"reason": str}`) - a richer system
# prompt alone can reduce that, but only schema-level constraint prevents it.
class _NoTool(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tool: Literal[None] = None


class _RequestRollCall(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tool: Literal["request_roll"]
    tool_args: RequestRoll


class _ApplyCharacterUpdateCall(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tool: Literal["apply_character_update"]
    tool_args: ApplyCharacterUpdate


class _UpdateWorldCall(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tool: Literal["update_world"]
    tool_args: UpdateWorld


class _RememberNPCCall(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tool: Literal["remember_npc"]
    tool_args: RememberNPC


class _OfferChromeCall(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tool: Literal["offer_chrome"]
    tool_args: OfferChrome


ToolCall = Annotated[
    Union[_NoTool, _RequestRollCall, _ApplyCharacterUpdateCall, _UpdateWorldCall, _RememberNPCCall, _OfferChromeCall],
    Field(discriminator="tool"),
]


class ImageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    prompt: str


class NarrationSegment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    speaker: str = Field(
        description="Exactly 'narrator' for DM prose, otherwise the in-fiction character's "
        "name, spelled identically every time they speak this session."
    )
    gender: Literal["male", "female"] | None = Field(
        default=None,
        description="The speaker's voice gender - set it the first time this speaker "
        "appears in the session, omit on later lines from the same speaker.",
    )
    text: str
    # Stage portraits (2026-12-02): which of the cast sheets' six faces the play screen shows for this line.
    mood: Literal["neutral", "smile", "angry", "surprised", "sad", "smirk"] | None = Field(
        default=None,
        description="For a character's line: the face they make saying it. Leave unset for the narrator.",
    )


class NarratorResponse(BaseModel):
    narration: list[NarrationSegment]
    tool_call: ToolCall
    # Sibling to tool_call, not a tool_call variant: an image request has no
    # engine-state effect to execute/log, it's a presentation decision layered
    # on narration - conflating it into the discriminated union above would
    # mix two different kinds of decision the schema is meant to keep apart.
    image_request: ImageRequest | None = None

    @field_validator("tool_call", mode="before")
    @classmethod
    def _empty_tool_call_is_no_tool(cls, v):
        # Soak 2026-11-22 turn 2: the model sent "tool_call": {} and the whole turn errored. No tool named = no tool.
        return {"tool": None} if v == {} else v

    # `.tool`/`.tool_args` kept as the external shape every existing caller
    # (server/narration.py, tests) already expects - `tool_args` as a plain
    # dict, same as before the discriminated union - so this fix stays
    # scoped to *what gets validated on the way in*, not every call site.
    @property
    def tool(self) -> str | None:
        return self.tool_call.tool

    @property
    def tool_args(self) -> dict:
        if isinstance(self.tool_call, _NoTool):
            return {}
        return self.tool_call.tool_args.model_dump()


@runtime_checkable
class NarratorBackend(Protocol):
    # Plain attribute, not a method - runtime_checkable's isinstance() check
    # only verifies method presence, not this, so it can't catch a backend
    # that forgets it. See the num_ctx regression tests in
    # tests/test_narration.py, which drive the real handle_action code path
    # instead.
    num_ctx: int

    async def respond(self, messages: list[dict]) -> NarratorResponse: ...
    async def summarize(self, text: str) -> str: ...
    async def judge(self, messages: list[dict], schema: dict) -> dict: ...
    async def unload(self) -> None: ...


async def _noop_judge(*, model: str, messages: list[dict], format: dict) -> dict:
    # Scripted clients (tests, UI checks) get a referee that never changes state.
    answer = {k: ("none" if "enum" in v else "" if v.get("type") == "string" else False)
              for k, v in format.get("properties", {}).items()}
    if "risky" in answer:
        answer["risky"] = None  # no opinion: the risk check (narrator/risk.py) then neither forces nor blocks a roll
    return {"message": {"content": json.dumps(answer)}}


def _finished_part(content: str) -> NarratorResponse | None:
    """What was fully said before a reply ran into its length limit, without its tool. The storyteller rambled past it twice
    in a row and the player lost the turn (test night 2026-12-29)."""
    try:
        said = from_json(content, allow_partial="trailing-strings").get("narration") or []
        for n, seg in enumerate(said):
            if n == len(said) - 1:  # only up to its last full sentence
                end = max((m.end() for m in re.finditer(r"[.!?…][\"'’”]?(?=\s|$)", seg.get("text", ""))), default=0)
                seg["text"] = seg.get("text", "")[:end]
        return NarratorResponse(narration=said, tool_call={}) if (said := [s for s in said if s.get("text", "").strip()]) else None
    except (ValueError, AttributeError, TypeError):  # garbled, not cut off
        return None


class NarratorClient:
    def __init__(
        self,
        model: str = "qwen3:8b",
        system_prompt: str = "",
        chat_fn: Callable[..., Awaitable[dict]] | None = None,
        generate_fn: Callable[..., Awaitable[object]] | None = None,
        summarize_fn: Callable[..., Awaitable[dict]] | None = None,
        num_ctx: int = 8192,
        judge_fn: Callable[..., Awaitable[dict]] | None = None,
        think: bool | None = None,
    ) -> None:
        self.model = model
        self.system_prompt = system_prompt
        self.num_ctx = num_ctx
        self.think = think
        self._moved = -999.0
        # 60 s suits a GPU; a CPU-only run (about 4 tok/s) needs NIGHTWIRE_OLLAMA_TIMEOUT=600.
        self._client = ollama.AsyncClient(timeout=float(os.environ.get("NIGHTWIRE_OLLAMA_TIMEOUT", 60)))
        self._chat_fn = chat_fn or self._default_chat
        self._generate_fn = generate_fn or self._client.generate
        self._summarize_fn = summarize_fn or self._default_summarize
        self._judge_fn = judge_fn or (_noop_judge if chat_fn is not None else self._default_judge)

    async def _default_chat(self, *, model: str, messages: list[dict], format: dict) -> dict:
        # Live probing found start_combat firing on 2/5, then 5/5, then 5/5 of
        # five identical test turns across separate runs - default sampling
        # temperature (~0.7-0.8 for Qwen3) makes the tool_call.tool decision
        # too noisy to be steered by prompt wording alone. Lower temperature
        # trades a little narrative prose variety for a lot more consistency
        # on this specific structured decision.
        kwargs = {"think": self.think} if self.think is not None else {}
        return await self._ask(
            model=model,
            messages=messages,
            format=format,
            # Soak run 6: replies ran 280-1,205 tokens at ~23 tok/s; the long ones hit the 60 s timeout.
            # The prompt asks for ~120 words; this cap only stops runaways (a cut reply fails as unparsable JSON).
            options={"temperature": 0.3, "num_ctx": self.num_ctx, "num_predict": 800},
            **kwargs,
        )

    async def _default_judge(self, *, model: str, messages: list[dict], format: dict) -> dict:
        return await self._ask(
            model=model, messages=messages, format=format, think=False,
            options={"temperature": 0, "num_predict": 320, "num_ctx": self.num_ctx},
        )

    async def judge(self, messages: list[dict], schema: dict) -> dict:
        response = await self._judge_fn(model=self.model, messages=messages, format=schema)
        return json.loads(response["message"]["content"])

    async def _ask(self, **kw):
        """The picture tool lets go of the card a moment after it says so: one game in twenty opened on the plain stand-in because
        the storyteller found it full (105 saved games, 2026-12-31). Wait and ask again."""
        for pause in (3, 8, None):
            try:
                return await self._client.chat(**kw)
            except ollama.ResponseError as e:
                if pause is None or not re.search(r"out of memory|CUDA|cudaMalloc|process has terminated", str(e)):
                    raise
                await asyncio.sleep(pause)

    async def look(self, image: bytes, question: str, schema: dict) -> dict:
        """One question about a picture (narrator/face.py), answered by a small vision model that leaves the card at once."""
        response = await self._ask(
            model=os.environ.get("NIGHTWIRE_VISION_MODEL", "qwen3-vl:4b"), format=schema, think=False, keep_alive=0,
            messages=[{"role": "user", "content": question, "images": [image]}],
            options={"temperature": 0, "num_predict": 800, "num_ctx": 4096},
        )
        # Some versions put the whole answer under "thinking" even with thinking off, and leave content empty (2026-12-28).
        message = response["message"]
        return json.loads(message["content"] or message.get("thinking") or "")

    async def _default_summarize(self, *, model: str, messages: list[dict]) -> dict:
        return await self._ask(
            model=model,
            messages=messages,
            think=False,
            options={"temperature": 0.3, "num_predict": 400, "num_ctx": self.num_ctx},
        )

    async def wake(self) -> None:
        """Loads the storyteller while a new player still makes their character: cold, its first answer took over a minute and the
        game opened on the plain stand-in (4 of 120 games, 2026-12-31). Same size of memory as the real questions, or it loads twice."""
        try:
            await ollama.AsyncClient(timeout=300).generate(model=self.model, options={"num_ctx": self.num_ctx})
        except Exception:  # noqa: BLE001 - only a head start
            pass

    async def unload(self) -> None:
        # Ollama's documented way to force-unload a model immediately:
        # generate with keep_alive=0 and no prompt - no inference runs,
        # frees VRAM for an image backend that needs the same GPU.
        await self._generate_fn(model=self.model, keep_alive=0)

    async def back_on_card(self, pause: float = 2.0) -> bool:
        """Called when the picture tool has just given the card back. Loaded while it was full, the storyteller sits mostly on
        the processor and stays there as long as people play: turns took two minutes instead of ten seconds (live, 2026-12-29).
        Unloaded, it comes back onto the card with the next question."""
        try:
            mine = next((m for m in (await self._client.ps()).models if (m.model or m.name or "").startswith(self.model)), None)
            if mine is None or not mine.size or mine.size_vram >= 0.9 * mine.size or time.monotonic() - self._moved < 120:
                return False
            self._moved = time.monotonic()
            await asyncio.sleep(pause)  # the picture tool needs a moment to let go
            await self.unload()
            return True
        except Exception:  # noqa: BLE001 - only a speed-up
            return False

    async def respond(self, messages: list[dict]) -> NarratorResponse:
        full_messages = [{"role": "system", "content": self.system_prompt}] + messages
        for last in (False, True):  # one more try: a cut-off or garbled reply is usually fine the second time
            response = await self._chat_fn(
                model=self.model,
                messages=full_messages,
                format=NarratorResponse.model_json_schema(),
            )
            try:
                return NarratorResponse.model_validate_json(response["message"]["content"])
            except ValidationError as e:
                if last:
                    if "EOF while parsing" in str(e) and (saved := _finished_part(response["message"]["content"])):
                        return saved
                    raise ValueError(f"model returned invalid structured output: {e}") from e

    async def summarize(self, text: str) -> str:
        messages = [
            {"role": "system", "content": _SUMMARY_SYSTEM_PROMPT},
            {"role": "user", "content": text},
        ]
        response = await self._summarize_fn(model=self.model, messages=messages)
        return response["message"]["content"].strip()


def create_narrator_backend() -> NarratorBackend:
    # NARRATOR_BACKEND selects the narrator backend at startup - config, not
    # a runtime toggle, same shape IMAGE_BACKEND/create_image_backend already
    # use. Defaults to ollama (current behavior, unchanged for existing
    # deployments). Imports are local to avoid a hard import-time dependency
    # from every narrator/client.py user onto the hosted-backend modules.
    backend = os.environ.get("NARRATOR_BACKEND", "ollama").strip().lower()
    if backend == "ollama":
        think_env = os.environ.get("NIGHTWIRE_THINK", "").strip().lower()
        # Off unless asked for: thinking counts against num_predict, so 2 of 5 openings were cut off mid-reply on the
        # live server (2026-12-28), and it doubled the wait. Off: 5 of 5.
        think = {"on": True, "auto": None}.get(think_env, False)
        return NarratorClient(model=os.environ.get("NIGHTWIRE_MODEL", "qwen3:8b"), think=think)
    if backend == "anthropic":
        from narrator.anthropic_backend import AnthropicNarratorBackend
        return AnthropicNarratorBackend(
            api_key=os.environ["ANTHROPIC_API_KEY"],
            model=os.environ.get("NARRATOR_ANTHROPIC_MODEL", "claude-sonnet-5"),
        )
    if backend == "openai_compat":
        from narrator.openai_compat_backend import OpenAICompatNarratorBackend
        return OpenAICompatNarratorBackend(
            base_url=os.environ["NARRATOR_OPENAI_COMPAT_BASE_URL"],
            model=os.environ["NARRATOR_OPENAI_COMPAT_MODEL"],
            api_key=os.environ.get("NARRATOR_OPENAI_COMPAT_API_KEY"),
        )
    raise ValueError(f"Unknown NARRATOR_BACKEND {backend!r}. Valid backends: 'ollama', 'anthropic', 'openai_compat'.")
