# tests/test_narrator_client.py
import json

import pytest

from narrator.client import NarratorClient, NarratorResponse, NarrationSegment


def _fake_chat_returning(payload: dict):
    async def chat_fn(*, model, messages, format):
        return {"message": {"content": json.dumps(payload)}}
    return chat_fn


@pytest.mark.asyncio
async def test_respond_parses_narration_as_a_list_of_segments():
    client = NarratorClient(
        chat_fn=_fake_chat_returning({
            "narration": [
                {"speaker": "narrator", "text": "The alley is quiet."},
                {"speaker": "Jax", "gender": "male", "text": "You're late, choom."},
            ],
            "tool_call": {"tool": None},
        }),
    )
    response = await client.respond([{"role": "user", "content": "I look around."}])
    assert len(response.narration) == 2
    assert response.narration[0].speaker == "narrator"
    assert response.narration[0].gender is None
    assert response.narration[0].text == "The alley is quiet."
    assert response.narration[1].speaker == "Jax"
    assert response.narration[1].gender == "male"
    assert response.narration[1].text == "You're late, choom."


@pytest.mark.asyncio
async def test_respond_returns_narration_only_when_no_tool_call():
    client = NarratorClient(
        model="qwen3:8b",
        system_prompt="You are a cyberpunk GM.",
        chat_fn=_fake_chat_returning({"narration": [{"speaker": "narrator", "text": "The alley is quiet."}], "tool_call": {"tool": None}}),
    )
    response = await client.respond([{"role": "user", "content": "I look around."}])
    assert isinstance(response, NarratorResponse)
    assert response.narration == [NarrationSegment(speaker="narrator", text="The alley is quiet.")]
    assert response.tool is None
    assert response.tool_args == {}


@pytest.mark.asyncio
async def test_respond_returns_a_tool_call():
    client = NarratorClient(
        chat_fn=_fake_chat_returning({
            "narration": [{"speaker": "narrator", "text": "You lunge for the ledge."}],
            "tool_call": {
                "tool": "request_roll",
                "tool_args": {
                    "player_id": "p1", "attribute": "reflexes", "skill": "athletics",
                    "stakes": "high", "reason": "leap across a gap",
                },
            },
        }),
    )
    response = await client.respond([{"role": "user", "content": "I try to jump the gap."}])
    assert response.tool == "request_roll"
    assert response.tool_args["stakes"] == "high"


@pytest.mark.asyncio
async def test_respond_rejects_a_tool_call_with_the_wrong_argument_shape():
    # The real bug this fix closes: a model calling a tool with a
    # plausible-looking but wrong shape - e.g. a `scene`/`enemies` object
    # instead of request_roll's real `{player_id, attribute, skill,
    # difficulty, reason}` - must fail validation, the same way a genuinely
    # wrong tool_args dict already did at execute_tool() time, but now
    # caught at parse time.
    client = NarratorClient(
        chat_fn=_fake_chat_returning({
            "narration": [{"speaker": "narrator", "text": "Combat breaks out!"}],
            "tool_call": {
                "tool": "request_roll",
                "tool_args": {"scene": "alley", "enemies": ["ganger"]},
            },
        }),
    )
    with pytest.raises(ValueError):
        await client.respond([{"role": "user", "content": "I draw my weapon."}])


@pytest.mark.asyncio
async def test_respond_passes_the_structured_output_schema_to_chat_fn():
    seen = {}

    async def chat_fn(*, model, messages, format):
        seen["format"] = format
        seen["model"] = model
        return {"message": {"content": json.dumps({"narration": [{"speaker": "narrator", "text": "ok"}], "tool_call": {"tool": None}})}}

    client = NarratorClient(model="qwen3:8b", chat_fn=chat_fn)
    await client.respond([{"role": "user", "content": "hi"}])

    assert seen["model"] == "qwen3:8b"
    assert seen["format"] == NarratorResponse.model_json_schema()


@pytest.mark.asyncio
async def test_respond_prepends_the_system_prompt():
    seen = {}

    async def chat_fn(*, model, messages, format):
        seen["messages"] = messages
        return {"message": {"content": json.dumps({"narration": [{"speaker": "narrator", "text": "ok"}], "tool_call": {"tool": None}})}}

    client = NarratorClient(system_prompt="You are a cyberpunk GM.", chat_fn=chat_fn)
    await client.respond([{"role": "user", "content": "hi"}])

    assert seen["messages"][0] == {"role": "system", "content": "You are a cyberpunk GM."}
    assert seen["messages"][1] == {"role": "user", "content": "hi"}


@pytest.mark.asyncio
async def test_respond_raises_on_malformed_model_output():
    async def chat_fn(**kwargs):
        return {"message": {"content": "not json"}}

    client = NarratorClient(chat_fn=chat_fn)
    with pytest.raises(ValueError):
        await client.respond([{"role": "user", "content": "hi"}])


@pytest.mark.asyncio
async def test_respond_raises_on_a_hallucinated_tool_name():
    client = NarratorClient(
        chat_fn=_fake_chat_returning({
            "narration": [{"speaker": "narrator", "text": "You lunge for the ledge."}],
            "tool_call": {"tool": "Agility Check (DC 15) to leap across the gap", "tool_args": {}},
        }),
    )
    with pytest.raises(ValueError):
        await client.respond([{"role": "user", "content": "I try to jump the gap."}])


@pytest.mark.asyncio
async def test_unload_calls_generate_with_keep_alive_zero_and_no_prompt():
    # Ollama's documented way to force-unload a model immediately: a
    # generate call with keep_alive=0 and no prompt - no inference runs.
    seen = {}

    async def generate_fn(**kwargs):
        seen.update(kwargs)

    client = NarratorClient(model="qwen3:8b", generate_fn=generate_fn)
    await client.unload()

    assert seen["model"] == "qwen3:8b"
    assert seen["keep_alive"] == 0
    assert "prompt" not in seen


@pytest.mark.asyncio
async def test_respond_parses_an_image_request():
    client = NarratorClient(
        chat_fn=_fake_chat_returning({
            "narration": [{"speaker": "narrator", "text": "The alley opens onto a rain-slicked plaza, neon bleeding into puddles."}],
            "tool_call": {"tool": None},
            "image_request": {"prompt": "a rain-slicked cyberpunk plaza, neon reflections"},
        }),
    )
    response = await client.respond([{"role": "user", "content": "I step into the plaza."}])
    assert response.image_request is not None
    assert response.image_request.prompt == "a rain-slicked cyberpunk plaza, neon reflections"


@pytest.mark.asyncio
async def test_respond_image_request_defaults_to_none():
    client = NarratorClient(
        chat_fn=_fake_chat_returning({
            "narration": [{"speaker": "narrator", "text": "The alley is quiet."}],
            "tool_call": {"tool": None},
        }),
    )
    response = await client.respond([{"role": "user", "content": "I look around."}])
    assert response.image_request is None


def test_num_ctx_defaults_to_8192():
    client = NarratorClient()
    assert client.num_ctx == 8192


def test_num_ctx_is_configurable():
    client = NarratorClient(num_ctx=4096)
    assert client.num_ctx == 4096


@pytest.mark.asyncio
async def test_summarize_builds_system_and_user_messages():
    seen = {}

    async def summarize_fn(*, model, messages):
        seen["model"] = model
        seen["messages"] = messages
        return {"message": {"content": "The party met a fixer and agreed to a job."}}

    client = NarratorClient(model="qwen3:8b", summarize_fn=summarize_fn)
    result = await client.summarize("p1: I approach the fixer.\nThe fixer nods.")

    assert seen["model"] == "qwen3:8b"
    assert seen["messages"][0]["role"] == "system"
    assert seen["messages"][1] == {"role": "user", "content": "p1: I approach the fixer.\nThe fixer nods."}
    assert result == "The party met a fixer and agreed to a job."


@pytest.mark.asyncio
async def test_summarize_strips_whitespace_from_the_response():
    async def summarize_fn(*, model, messages):
        return {"message": {"content": "  A tense standoff at the docks.  \n"}}

    client = NarratorClient(summarize_fn=summarize_fn)
    result = await client.summarize("some events")

    assert result == "A tense standoff at the docks."


def test_narrator_client_satisfies_the_narrator_backend_protocol():
    from narrator.client import NarratorBackend
    client = NarratorClient()
    assert isinstance(client, NarratorBackend)


def test_create_narrator_backend_defaults_to_ollama(monkeypatch):
    monkeypatch.delenv("NARRATOR_BACKEND", raising=False)
    from narrator.client import create_narrator_backend

    backend = create_narrator_backend()

    assert isinstance(backend, NarratorClient)


def test_create_narrator_backend_selects_anthropic(monkeypatch):
    monkeypatch.setenv("NARRATOR_BACKEND", "anthropic")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    from narrator.client import create_narrator_backend
    from narrator.anthropic_backend import AnthropicNarratorBackend

    backend = create_narrator_backend()

    assert isinstance(backend, AnthropicNarratorBackend)
    assert backend.api_key == "test-key"


def test_create_narrator_backend_selects_openai_compat(monkeypatch):
    monkeypatch.setenv("NARRATOR_BACKEND", "openai_compat")
    monkeypatch.setenv("NARRATOR_OPENAI_COMPAT_BASE_URL", "http://localhost:8080/v1")
    monkeypatch.setenv("NARRATOR_OPENAI_COMPAT_MODEL", "local-model")
    from narrator.client import create_narrator_backend
    from narrator.openai_compat_backend import OpenAICompatNarratorBackend

    backend = create_narrator_backend()

    assert isinstance(backend, OpenAICompatNarratorBackend)
    assert backend.base_url == "http://localhost:8080/v1"
    assert backend.model == "local-model"


def test_create_narrator_backend_rejects_unknown_value(monkeypatch):
    monkeypatch.setenv("NARRATOR_BACKEND", "not-a-real-backend")
    from narrator.client import create_narrator_backend

    with pytest.raises(ValueError, match="not-a-real-backend"):
        create_narrator_backend()


@pytest.mark.asyncio
async def test_respond_returns_a_remember_npc_tool_call():
    client = NarratorClient(
        chat_fn=_fake_chat_returning({
            "narration": [{"speaker": "narrator", "text": "Jax nods slowly."}],
            "tool_call": {
                "tool": "remember_npc",
                "tool_args": {"name": "Jax", "fact": "offered the party a job"},
            },
        }),
    )
    response = await client.respond([{"role": "user", "content": "I shake Jax's hand."}])
    assert response.tool == "remember_npc"
    assert response.tool_args == {"name": "Jax", "fact": "offered the party a job"}


@pytest.mark.asyncio
async def test_respond_returns_an_offer_chrome_tool_call():
    client = NarratorClient(
        chat_fn=_fake_chat_returning({
            "narration": [{"speaker": "narrator", "text": "The ripperdoc grins."}],
            "tool_call": {"tool": "offer_chrome", "tool_args": {"player_id": "p1", "item": "neon_ink"}},
        }),
    )
    response = await client.respond([{"role": "user", "content": "I visit the ripperdoc."}])
    assert response.tool == "offer_chrome"
    assert response.tool_args == {"player_id": "p1", "item": "neon_ink"}


import json as _json

_SCHEMA = {"type": "object", "properties": {
    "human_moment": {"type": "string", "enum": ["none", "small", "big"]},
    "gig_paid_out": {"type": "boolean"}}, "required": ["human_moment", "gig_paid_out"], "additionalProperties": False}


async def test_judge_passes_schema_and_returns_parsed_json():
    calls = []
    async def judge_fn(*, model, messages, format):
        calls.append(format)
        return {"message": {"content": _json.dumps({"human_moment": "big", "gig_paid_out": True})}}
    async def chat_fn(**kw): raise AssertionError("not used")
    client = NarratorClient(chat_fn=chat_fn, judge_fn=judge_fn)
    assert await client.judge([{"role": "user", "content": "x"}], _SCHEMA) == {"human_moment": "big", "gig_paid_out": True}
    assert calls == [_SCHEMA]


async def test_scripted_client_without_judge_fn_gets_a_noop_judge():
    async def chat_fn(**kw): raise AssertionError("not used")
    client = NarratorClient(chat_fn=chat_fn)
    assert await client.judge([], _SCHEMA) == {"human_moment": "none", "gig_paid_out": False}


async def test_default_judge_sends_think_false_and_zero_temperature():
    client = NarratorClient()
    seen = {}
    class _Fake:
        async def chat(self, **kw):
            seen.update(kw)
            return {"message": {"content": "{}"}}
    client._client = _Fake()
    await client.judge([], {"type": "object", "properties": {}, "required": []})
    assert seen["think"] is False
    assert seen["options"]["temperature"] == 0 and seen["options"]["num_predict"] == 320


async def test_default_summarize_sends_think_false_and_length_cap():
    client = NarratorClient()
    seen = {}
    class _Fake:
        async def chat(self, **kw):
            seen.update(kw)
            return {"message": {"content": "summary"}}
    client._client = _Fake()
    await client.summarize("p1: I approach the fixer.")
    assert seen["think"] is False
    assert seen["options"]["temperature"] == 0.3 and seen["options"]["num_predict"] == 400


async def test_think_option_reaches_narrator_chat_only_when_set():
    seen = []
    class _Fake:
        async def chat(self, **kw):
            seen.append(kw)
            return {"message": {"content": _json.dumps({"narration": [{"speaker": "narrator", "text": "x"}], "tool_call": {"tool": None}})}}
    for think, expected_present in ((None, False), (False, True)):
        client = NarratorClient(think=think)
        client._client = _Fake()
        await client.respond([{"role": "user", "content": "x"}])
        assert ("think" in seen[-1]) is expected_present
    assert seen[-1]["think"] is False


def test_create_narrator_backend_reads_nightwire_think(monkeypatch):
    from narrator.client import create_narrator_backend
    monkeypatch.setenv("NARRATOR_BACKEND", "ollama")
    monkeypatch.setenv("NIGHTWIRE_THINK", "off")
    assert create_narrator_backend().think is False
    monkeypatch.setenv("NIGHTWIRE_THINK", "on")
    assert create_narrator_backend().think is True
    monkeypatch.delenv("NIGHTWIRE_THINK")
    assert create_narrator_backend().think is False  # thinking cut off 2 of 5 live openings (2026-12-28)


async def test_default_chat_caps_reply_length():
    client = NarratorClient()
    seen = {}
    class _Fake:
        async def chat(self, **kw):
            seen.update(kw)
            return {"message": {"content": '{"narration": [{"speaker": "narrator", "text": "ok"}], "tool_call": {"tool": null}}'}}
    client._client = _Fake()
    await client.respond([{"role": "user", "content": "hi"}])
    assert seen["options"]["num_predict"] == 800


def test_an_empty_tool_call_means_no_tool():
    # Soak 2026-11-22 turn 2: "tool_call": {} errored the whole turn.
    from narrator.client import NarratorResponse
    r = NarratorResponse.model_validate_json('{"narration": [{"speaker": "narrator", "text": "Hi."}], "tool_call": {}}')
    assert r.tool is None
