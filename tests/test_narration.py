import json

import httpx
import pytest

from engine.character import CharacterSheet
from engine.persistence import JSONFileSessionStore
from engine.session import Session
from narrator.anthropic_backend import AnthropicNarratorBackend
from narrator.client import NarratorClient
from narrator.openai_compat_backend import OpenAICompatNarratorBackend
from narrator.tts_backend import VoiceOption
from server.narration import handle_action, refresh_suggestions


def _fake_client(narration: str, tool: str | None = None, tool_args: dict | None = None, image_prompt: str | None = None, num_ctx: int = 8192, summarize_fn=None) -> NarratorClient:
    async def chat_fn(*, model, messages, format):
        tool_call = {"tool": tool} if tool is None else {"tool": tool, "tool_args": tool_args or {}}
        payload = {"narration": [{"speaker": "narrator", "text": narration}], "tool_call": tool_call}
        if image_prompt is not None:
            payload["image_request"] = {"prompt": image_prompt}
        return {"message": {"content": json.dumps(payload)}}

    async def generate_fn(**kwargs):
        pass

    return NarratorClient(chat_fn=chat_fn, generate_fn=generate_fn, num_ctx=num_ctx, summarize_fn=summarize_fn)


def _fake_client_with_segments(segments: list[dict], tool: str | None = None, tool_args: dict | None = None) -> NarratorClient:
    async def chat_fn(*, model, messages, format):
        tool_call = {"tool": tool} if tool is None else {"tool": tool, "tool_args": tool_args or {}}
        return {"message": {"content": json.dumps({"narration": segments, "tool_call": tool_call})}}

    async def generate_fn(**kwargs):
        pass

    return NarratorClient(chat_fn=chat_fn, generate_fn=generate_fn)


def _fake_client_with_summary(narration: str, summary_text: str) -> NarratorClient:
    async def chat_fn(*, model, messages, format):
        payload = {"narration": [{"speaker": "narrator", "text": narration}], "tool_call": {"tool": None}}
        return {"message": {"content": json.dumps(payload)}}

    async def generate_fn(**kwargs):
        pass

    async def summarize_fn(*, model, messages):
        return {"message": {"content": summary_text}}

    return NarratorClient(chat_fn=chat_fn, generate_fn=generate_fn, summarize_fn=summarize_fn, num_ctx=100)


def _session_with_character() -> Session:
    session = Session(session_id="s1")
    session.characters["p1"] = CharacterSheet(
        player_id="p1", name="Rook", role="solo", lifepath="streetkid", attributes={"reflexes": 14},
    )
    return session


def _session_with_two_characters() -> Session:
    session = _session_with_character()
    session.characters["someone-else"] = CharacterSheet(
        player_id="someone-else", name="Ghost", role="netrunner", lifepath="corpo",
        attributes={"reflexes": 20},
    )
    return session


class _UnusedImageBackend:
    async def generate_portrait(self, description):
        raise AssertionError("not exercised by this test")

    async def generate_scene(self, prompt, reference_paths):
        raise AssertionError("not exercised by this test")


class FakeTTSBackend:
    # A 3-voice bank, deliberately ordered so a gender=None speaker
    # (narrator falls back to the full bank, picks index 0) and a
    # gender="male" speaker (candidates = [voice-a, voice-b]) land on
    # different voices rather than coincidentally colliding on a 2-voice
    # bank - see assign_voice's "unused, else first match" rule (Task 5).
    voices = [
        VoiceOption(id="voice-neutral", gender="female"),
        VoiceOption(id="voice-a", gender="male"),
        VoiceOption(id="voice-b", gender="male"),
    ]

    def __init__(self, audio_bytes: bytes = b"fake-wav-bytes"):
        self.audio_bytes = audio_bytes
        self.calls = []
        self.unload_calls = 0

    async def synthesize(self, text: str, voice: str) -> bytes:
        self.calls.append((text, voice))
        return self.audio_bytes

    async def unload(self) -> None:
        self.unload_calls += 1


class _UnusedTTSBackend:
    # A single dummy voice, not an empty list - assign_voice() indexes
    # into whatever bank it's given, so an empty list would crash with
    # IndexError before synthesize()'s AssertionError ever fires.
    voices = [VoiceOption(id="unused", gender=None)]

    async def synthesize(self, text, voice):
        raise AssertionError("not exercised by this test")

    async def unload(self) -> None:
        pass


async def _call(session, client, player_id, message, tmp_path, image_backend=None, tts_backend=None):
    store = JSONFileSessionStore(tmp_path)
    await handle_action(
        session, client, store, image_backend or _UnusedImageBackend(),
        tts_backend or _UnusedTTSBackend(), player_id, message,
    )
    return store


@pytest.mark.asyncio
async def test_handle_action_appends_the_players_action_and_the_narration_to_the_log(tmp_path):
    session = _session_with_character()
    client = _fake_client("The alley is quiet.")
    tts_backend = FakeTTSBackend()

    await _call(session, client, "p1", {"text": "I look around."}, tmp_path, tts_backend=tts_backend)

    assert session.log[1] == "p1: I look around."
    assert session.log[2] == "The alley is quiet."
    assert session.log[3].startswith("[audio: ")


@pytest.mark.asyncio
async def test_handle_action_raises_on_missing_text(tmp_path):
    session = _session_with_character()
    client = _fake_client("ok")
    with pytest.raises(ValueError, match="missing 'text'"):
        await _call(session, client, "p1", {}, tmp_path)


@pytest.mark.asyncio
async def test_request_roll_becomes_a_pending_roll_not_a_roll(tmp_path):
    session = _session_with_character()
    client = _fake_client(
        "You eye the ledge.", tool="request_roll",
        tool_args={
            "player_id": "someone-else", "attribute": "reflexes", "skill": "athletics",
            "stakes": "high", "reason": "leap the gap",
        },
    )

    await _call(session, client, "p1", {"text": "I leap the gap."}, tmp_path, tts_backend=FakeTTSBackend())

    pending = session.pending_rolls["p1"]
    assert pending["player_id"] == "p1"
    assert pending["skill"] == "athletics" and pending["difficulty"] == "hard"
    assert pending["dc"] == 12 and pending["name"] == "Rook"
    assert "You eye the ledge." in session.log
    pending_line = next(line for line in session.log if line.startswith("[roll pending: "))
    assert json.loads(pending_line[len("[roll pending: "):-1])["skill"] == "athletics"
    assert not any(line.startswith("[request_roll") for line in session.log)


@pytest.mark.asyncio
async def test_handle_action_grounds_the_narrator_in_real_player_ids(tmp_path):
    # apply_character_update trusts the model's player_id as-is (it may
    # legitimately target a teammate, not just the actor) - so the model
    # needs the real roster up front, not just whatever it can infer from
    # log lines a player has already spoken. Regression check for a live
    # probe where the model invented "player" instead of the real "p1" on
    # a session's very first turn, when the log had nothing to infer from.
    session = _session_with_two_characters()
    sent_messages = []

    async def chat_fn(*, model, messages, format):
        sent_messages.append(messages)
        payload = {"narration": [{"speaker": "narrator", "text": "ok"}], "tool_call": {"tool": None}}
        return {"message": {"content": json.dumps(payload)}}

    async def generate_fn(**kwargs):
        pass

    client = NarratorClient(chat_fn=chat_fn, generate_fn=generate_fn)
    await _call(session, client, "p1", {"text": "I look around."}, tmp_path, tts_backend=FakeTTSBackend())

    content = sent_messages[0][-1]["content"]
    assert "p1 (Rook)" in content
    assert "someone-else (Ghost)" in content


@pytest.mark.asyncio
async def test_pending_roll_is_keyed_to_the_actor_not_the_models_player_id(tmp_path):
    # Server-authoritative: the acting player always owns the roll they
    # triggered, whatever player_id the model put in tool_args.
    session = _session_with_two_characters()
    client = _fake_client(
        "You eye the ledge.", tool="request_roll",
        tool_args={
            "player_id": "someone-else", "attribute": "reflexes", "skill": "athletics",
            "stakes": "low", "reason": "leap",
        },
    )

    await _call(session, client, "p1", {"text": "I leap the gap."}, tmp_path, tts_backend=FakeTTSBackend())

    assert list(session.pending_rolls) == ["p1"]
    assert session.pending_rolls["p1"]["player_id"] == "p1"


@pytest.mark.asyncio
async def test_handle_action_logs_a_tool_error_without_raising(tmp_path):
    session = _session_with_character()
    client = _fake_client(
        "You reach for your gear.", tool="apply_character_update",
        tool_args={"player_id": "ghost"},
    )

    await _call(session, client, "p1", {"text": "I wait by the door."}, tmp_path, tts_backend=FakeTTSBackend())

    assert any("tool error" in line for line in session.log)


@pytest.mark.asyncio
async def test_handle_action_with_no_tool_call_only_logs_narration(tmp_path):
    session = _session_with_character()
    client = _fake_client("The street is empty.")
    tts_backend = FakeTTSBackend()

    await _call(session, client, "p1", {"text": "I look around."}, tmp_path, tts_backend=tts_backend)

    assert session.log[1] == "p1: I look around."
    assert session.log[2] == "The street is empty."
    assert session.log[3].startswith("[audio: ")


@pytest.mark.asyncio
async def test_handle_action_generates_a_scene_image_and_logs_its_path(tmp_path):
    session = _session_with_character()
    client = _fake_client("The alley opens onto a neon plaza.", image_prompt="a neon cyberpunk plaza")

    class FakeImageBackend:
        async def generate_portrait(self, description):
            raise AssertionError("not exercised by this test")

        async def generate_scene(self, prompt, reference_paths):
            assert prompt == "a neon cyberpunk plaza"
            return b"fake-scene-bytes"

    store = await _call(
        session, client, "p1", {"text": "I step into the plaza."}, tmp_path,
        FakeImageBackend(), tts_backend=FakeTTSBackend(),
    )

    image_line = next(line for line in session.log if line.startswith("[image: "))
    image_path = image_line.removeprefix("[image: ").removesuffix("]")
    assert (store.directory / image_path).read_bytes() == b"fake-scene-bytes"


@pytest.mark.asyncio
async def test_handle_action_unloads_the_tts_backend_before_generating_a_scene_image(tmp_path):
    # Real, live-verified need: on an 8GB card, a resident local TTS backend's
    # own VRAM footprint was enough by itself to push scene-image generation's
    # peak VAE-decode allocation into a CUDA OOM. Mirrors the existing
    # narrator_client.unload() swap-dance.
    session = _session_with_character()
    client = _fake_client("The alley opens onto a neon plaza.", image_prompt="a neon cyberpunk plaza")
    tts_backend = FakeTTSBackend()

    class FakeImageBackend:
        async def generate_portrait(self, description):
            raise AssertionError("not exercised by this test")

        async def generate_scene(self, prompt, reference_paths):
            assert tts_backend.unload_calls == 1, "tts backend must be unloaded before generating"
            return b"fake-scene-bytes"

    await _call(
        session, client, "p1", {"text": "I step into the plaza."}, tmp_path,
        FakeImageBackend(), tts_backend=tts_backend,
    )

    assert tts_backend.unload_calls == 1


@pytest.mark.asyncio
async def test_handle_action_still_generates_image_when_tts_unload_fails(tmp_path):
    # Real bug found live: a dead/unreachable TTS backend's unload() raising
    # was caught by the same try/except wrapping generate_scene, silently
    # aborting image generation for a failure that had nothing to do with it.
    session = _session_with_character()
    client = _fake_client("The alley opens onto a neon plaza.", image_prompt="a neon cyberpunk plaza")

    class DeadTTSBackend:
        voices = [VoiceOption(id="unused", gender=None)]

        async def synthesize(self, text, voice):
            return b"fake-wav-bytes"

        async def unload(self) -> None:
            raise httpx.HTTPError("tts backend unreachable")

    class FakeImageBackend:
        async def generate_portrait(self, description):
            raise AssertionError("not exercised by this test")

        async def generate_scene(self, prompt, reference_paths):
            return b"fake-scene-bytes"

    store = await _call(
        session, client, "p1", {"text": "I step into the plaza."}, tmp_path,
        FakeImageBackend(), tts_backend=DeadTTSBackend(),
    )

    image_line = next(line for line in session.log if line.startswith("[image: "))
    image_path = image_line.removeprefix("[image: ").removesuffix("]")
    assert (store.directory / image_path).read_bytes() == b"fake-scene-bytes"


@pytest.mark.asyncio
async def test_handle_action_suppresses_image_request_two_turns_in_a_row(tmp_path):
    # The model is told "never two turns in a row" but has no cross-call way
    # to enforce it - live probing found it violated on 3/3 consecutive
    # turns in one run. This is the server-side backstop.
    session = _session_with_character()
    client = _fake_client("A neon plaza unfolds.", image_prompt="a neon cyberpunk plaza")

    class CountingImageBackend:
        calls = 0

        async def generate_portrait(self, description):
            raise AssertionError("not exercised by this test")

        async def generate_scene(self, prompt, reference_paths):
            type(self).calls += 1
            return b"x"

    image_backend = CountingImageBackend()

    await _call(session, client, "p1", {"text": "I step into the plaza."}, tmp_path, image_backend, tts_backend=FakeTTSBackend())
    assert session.last_turn_had_image is True
    assert CountingImageBackend.calls == 1

    await _call(session, client, "p1", {"text": "I look around some more."}, tmp_path, image_backend, tts_backend=FakeTTSBackend())
    assert CountingImageBackend.calls == 1, "image_request fired two turns in a row despite the cooldown"
    second_turn = session.log[session.log.index("p1: I look around some more."):]
    assert not any(line.startswith("[image: ") for line in second_turn)
    assert session.last_turn_had_image is False

    await _call(session, client, "p1", {"text": "I step into another plaza."}, tmp_path, image_backend, tts_backend=FakeTTSBackend())
    assert CountingImageBackend.calls == 1, "one new image per 6 player turns (playthrough 2026-11-07)"


@pytest.mark.asyncio
async def test_handle_action_uses_the_actors_own_portrait_as_a_reference(tmp_path):
    session = _session_with_character()
    session.characters["p1"].portrait_path = "portraits/s1/p1.png"
    (tmp_path / "portraits" / "s1").mkdir(parents=True)
    (tmp_path / "portraits" / "s1" / "p1.png").write_bytes(b"portrait-bytes")
    client = _fake_client("A figure steps forward.", image_prompt="a scene")

    seen = {}

    class FakeImageBackend:
        async def generate_portrait(self, description):
            raise AssertionError("not exercised by this test")

        async def generate_scene(self, prompt, reference_paths):
            seen["reference_paths"] = reference_paths
            return b"x"

    await _call(
        session, client, "p1", {"text": "I step forward."}, tmp_path,
        FakeImageBackend(), tts_backend=FakeTTSBackend(),
    )

    assert seen["reference_paths"] == [str(tmp_path / "portraits" / "s1" / "p1.png")]


@pytest.mark.asyncio
async def test_handle_action_logs_an_image_error_without_raising(tmp_path):
    session = _session_with_character()
    client = _fake_client("The scene shifts.", image_prompt="a scene")

    class FailingImageBackend:
        async def generate_portrait(self, description):
            raise AssertionError("not exercised by this test")

        async def generate_scene(self, prompt, reference_paths):
            raise ValueError("worker unreachable")

    await _call(
        session, client, "p1", {"text": "I look up."}, tmp_path,
        FailingImageBackend(), tts_backend=FakeTTSBackend(),
    )

    assert any("image error" in line for line in session.log)


@pytest.mark.asyncio
async def test_handle_action_logs_an_image_error_from_httpx_without_raising(tmp_path):
    # ComfyUIBackend's realistic failures (dead/unreachable instance, bad
    # checkpoint name) surface as httpx exceptions, not ValueError/TypeError/
    # OSError - those must be caught here too, or the whole turn (narration,
    # audio, tool call already applied) is lost when this propagates up to
    # server/app.py's outer handler.
    session = _session_with_character()
    client = _fake_client("The scene shifts.", image_prompt="a scene")

    class UnreachableImageBackend:
        async def generate_portrait(self, description):
            raise AssertionError("not exercised by this test")

        async def generate_scene(self, prompt, reference_paths):
            raise httpx.ConnectError("connection refused")

    store = await _call(
        session, client, "p1", {"text": "I look up."}, tmp_path,
        UnreachableImageBackend(), tts_backend=FakeTTSBackend(),
    )

    assert any("image error" in line for line in session.log)
    # The rest of the turn survived - narration is still there, not just the
    # error - matching what the caller (server/app.py) will store.save().
    assert any("The scene shifts." in line for line in session.log)
    assert store is not None


@pytest.mark.asyncio
async def test_handle_action_logs_one_line_per_narration_segment(tmp_path):
    session = _session_with_character()
    client = _fake_client_with_segments([
        {"speaker": "narrator", "text": "The alley reeks of ozone."},
        {"speaker": "Jax", "gender": "male", "text": "You're late, choom."},
    ])

    await _call(session, client, "p1", {"text": "I check the alley."}, tmp_path, tts_backend=FakeTTSBackend())

    assert session.log[1] == "p1: I check the alley."
    assert session.log[2] == "The alley reeks of ozone."
    assert session.log[3].startswith("[audio: ")
    assert session.log[4] == "Jax: You're late, choom."
    assert session.log[5].startswith("[audio: ")


@pytest.mark.asyncio
async def test_handle_action_synthesizes_audio_for_each_segment_and_tags_the_log(tmp_path):
    session = _session_with_character()
    client = _fake_client_with_segments([
        {"speaker": "narrator", "text": "The alley reeks of ozone."},
        {"speaker": "Jax", "gender": "male", "text": "You're late, choom."},
    ])
    tts_backend = FakeTTSBackend()

    store = await _call(session, client, "p1", {"text": "I check the alley."}, tmp_path, tts_backend=tts_backend)

    audio_lines = [line for line in session.log if line.startswith("[audio: ")]
    assert len(audio_lines) == 2
    for line in audio_lines:
        relative_path = line.removeprefix("[audio: ").removesuffix("]")
        assert (store.directory / relative_path).read_bytes() == b"fake-wav-bytes"
    assert tts_backend.calls == [
        ("The alley reeks of ozone.", "voice-neutral"),
        ("You're late, choom.", "voice-a"),
    ]


@pytest.mark.asyncio
async def test_handle_action_reuses_the_same_voice_for_a_returning_speaker(tmp_path):
    session = _session_with_character()
    client = _fake_client_with_segments([{"speaker": "Jax", "gender": "male", "text": "First line."}])
    tts_backend = FakeTTSBackend()
    await _call(session, client, "p1", {"text": "..."}, tmp_path, tts_backend=tts_backend)
    first_voice = tts_backend.calls[0][1]

    client2 = _fake_client_with_segments([{"speaker": "Jax", "text": "Second line, no gender given this time."}])
    await _call(session, client2, "p1", {"text": "..."}, tmp_path, tts_backend=tts_backend)

    assert tts_backend.calls[1][1] == first_voice


@pytest.mark.asyncio
async def test_handle_action_logs_an_audio_error_without_raising(tmp_path):
    session = _session_with_character()
    client = _fake_client_with_segments([{"speaker": "narrator", "text": "The scene shifts."}])

    class FailingTTSBackend:
        voices = [VoiceOption(id="unused", gender=None)]

        async def synthesize(self, text, voice):
            raise ValueError("tts server unreachable")

    await _call(session, client, "p1", {"text": "..."}, tmp_path, tts_backend=FailingTTSBackend())

    assert any("audio error" in line for line in session.log)


def test_select_verbatim_narrative_keeps_everything_under_budget():
    from server.narration import _select_verbatim_narrative

    narrative = ["short line one", "short line two"]
    # num_ctx=100 -> budget = int(100 * 0.55 * 4) = 220 chars, both lines fit
    result = _select_verbatim_narrative(narrative, num_ctx=100)

    assert result == narrative


def test_select_verbatim_narrative_drops_oldest_lines_past_budget():
    from server.narration import _select_verbatim_narrative

    # num_ctx=10 -> budget = int(10 * 0.55 * 4) = 22 chars
    narrative = ["a" * 20, "b" * 20, "c" * 20]
    result = _select_verbatim_narrative(narrative, num_ctx=13)

    # Only the most recent line(s) that fit within 22 chars survive, in order
    assert result == ["c" * 20]


def test_build_messages_includes_narrative_summary_when_present():
    from server.narration import _build_messages

    session = _session_with_character()
    session.narrative_summary = "Earlier, the party met a fixer named Jax."
    session.log = ["p1: I nod at Jax."]

    messages = _build_messages(session, "I ask Jax about the job.", num_ctx=8192)

    content = messages[0]["content"]
    assert "Summary of earlier events: Earlier, the party met a fixer named Jax." in content
    assert "Recent events:\np1: I nod at Jax." in content


def test_build_messages_omits_summary_section_when_empty():
    from server.narration import _build_messages

    session = _session_with_character()
    session.log = ["p1: I look around."]

    messages = _build_messages(session, "I move forward.", num_ctx=8192)

    assert "Summary of earlier events" not in messages[0]["content"]


@pytest.mark.asyncio
async def test_maybe_compact_does_nothing_when_nothing_excluded():
    from server.narration import _maybe_compact

    session = _session_with_character()
    session.log = ["p1: I look around.", "The alley is quiet."]
    client = _fake_client_with_summary("ok", "should not be called")

    await _maybe_compact(session, client)

    assert session.narrative_summary == ""
    assert session.narrative_summary_line_count == 0


@pytest.mark.asyncio
async def test_maybe_compact_summarizes_excluded_lines_once_budget_exceeded():
    from server.narration import _maybe_compact

    session = _session_with_character()
    # num_ctx=100 on the fake client -> budget = 260 chars; make the log
    # clearly exceed that so some lines are excluded from the verbatim window.
    session.log = [f"line {i}: " + ("x" * 30) for i in range(20)]
    client = _fake_client_with_summary("ok", "The party wandered the district for a while.")

    await _maybe_compact(session, client)

    assert session.narrative_summary == "The party wandered the district for a while."
    assert session.narrative_summary_line_count > 0


@pytest.mark.asyncio
async def test_maybe_compact_does_not_re_summarize_when_excluded_count_unchanged():
    from server.narration import _maybe_compact

    session = _session_with_character()
    session.log = [f"line {i}: " + ("x" * 30) for i in range(20)]
    client = _fake_client_with_summary("ok", "first summary")

    await _maybe_compact(session, client)
    first_summary = session.narrative_summary
    assert first_summary == "first summary"

    # Same client would return "first summary" again if called - but nothing
    # new was added to session.log, so a second call must be a no-op.
    await _maybe_compact(session, client)

    assert session.narrative_summary == first_summary


@pytest.mark.asyncio
async def test_maybe_compact_logs_summary_error_and_keeps_prior_summary_on_failure():
    from server.narration import _maybe_compact

    session = _session_with_character()
    session.log = [f"line {i}: " + ("x" * 30) for i in range(20)]
    session.narrative_summary = "an existing summary"
    session.narrative_summary_line_count = 0  # force the trigger to fire again

    async def failing_summarize_fn(*, model, messages):
        raise ValueError("model unavailable")

    async def chat_fn(*, model, messages, format):
        return {"message": {"content": json.dumps({"narration": [], "tool_call": {"tool": None}})}}

    client = NarratorClient(chat_fn=chat_fn, summarize_fn=failing_summarize_fn, num_ctx=100)

    await _maybe_compact(session, client)

    assert session.narrative_summary == "an existing summary"
    assert any("[summary error:" in line for line in session.log)


@pytest.mark.asyncio
async def test_maybe_compact_catches_ollama_response_error():
    from server.narration import _maybe_compact
    import ollama

    session = _session_with_character()
    session.log = [f"line {i}: " + ("x" * 30) for i in range(20)]

    async def failing_summarize_fn(*, model, messages):
        raise ollama.ResponseError("model unavailable", status_code=500)

    client = NarratorClient(summarize_fn=failing_summarize_fn, num_ctx=100)

    await _maybe_compact(session, client)

    assert any("[summary error:" in line for line in session.log)


@pytest.mark.asyncio
async def test_maybe_compact_requires_threshold_growth_before_refiring():
    from server.narration import _maybe_compact

    session = _session_with_character()
    session.log = [f"line {i}: " + ("x" * 30) for i in range(20)]
    calls = []

    async def counting_summarize_fn(*, model, messages):
        calls.append(messages)
        return {"message": {"content": f"summary call {len(calls)}"}}

    client = NarratorClient(summarize_fn=counting_summarize_fn, num_ctx=100)

    await _maybe_compact(session, client)
    assert len(calls) == 1

    # Add one line - fewer than the hysteresis threshold - must NOT re-fire.
    session.log.append("a small addition")
    await _maybe_compact(session, client)
    assert len(calls) == 1

    # Add enough lines to cross the threshold - must re-fire.
    for i in range(20, 30):
        session.log.append(f"line {i}: " + ("x" * 30))
    await _maybe_compact(session, client)
    assert len(calls) == 2


@pytest.mark.asyncio
async def test_maybe_compact_caps_the_summarization_input_size():
    from server.narration import _maybe_compact, _MAX_SUMMARIZE_INPUT_CHARS

    session = _session_with_character()
    session.log = [f"line {i}: " + ("x" * 500) for i in range(200)]
    seen = {}

    async def summarize_fn(*, model, messages):
        seen["text_len"] = len(messages[1]["content"])
        return {"message": {"content": "a capped summary"}}

    client = NarratorClient(summarize_fn=summarize_fn, num_ctx=100)

    await _maybe_compact(session, client)

    assert seen["text_len"] <= _MAX_SUMMARIZE_INPUT_CHARS


@pytest.mark.asyncio
async def test_handle_action_skips_compaction_on_a_turn_that_generated_an_image(tmp_path):
    session = _session_with_character()
    session.log = [f"line {i}: " + ("x" * 30) for i in range(20)]
    calls = []

    async def counting_summarize_fn(*, model, messages):
        calls.append(messages)
        return {"message": {"content": "should not be called"}}

    client = _fake_client(
        "The alley opens onto a neon plaza.", image_prompt="a neon cyberpunk plaza",
        num_ctx=100, summarize_fn=counting_summarize_fn,
    )

    class FakeImageBackend:
        async def generate_portrait(self, description):
            raise AssertionError("not exercised by this test")

        async def generate_scene(self, prompt, reference_paths):
            return b"fake-scene-bytes"

    await _call(
        session, client, "p1", {"text": "I step into the plaza."}, tmp_path,
        FakeImageBackend(), tts_backend=FakeTTSBackend(),
    )

    assert calls == []
    assert session.narrative_summary_line_count == 0


class _FakeHTTPResponse:
    def __init__(self, json_data):
        self._json_data = json_data

    def json(self):
        return self._json_data

    def raise_for_status(self):
        pass


class _FakeHTTPClient:
    """Stands in for httpx.AsyncClient - only the method the hosted
    backends actually call (post)."""

    def __init__(self, response_json):
        self.response_json = response_json

    async def post(self, url, json=None, headers=None):
        return _FakeHTTPResponse(self.response_json)


# Finding 1 regression: server/narration.py reads narrator_client.num_ctx on
# every real player action (_build_messages, _maybe_compact). Neither new
# backend defined it, so this crashed with AttributeError on the very first
# turn after switching NARRATOR_BACKEND. A bare hasattr() check wouldn't
# have caught this shape of bug convincingly - runtime_checkable Protocol
# isinstance() checks don't verify plain attributes either - so these drive
# the real handle_action code path instead, against each new backend, with a
# fake HTTP client standing in for the network.
@pytest.mark.asyncio
async def test_handle_action_works_with_the_anthropic_backend(tmp_path):
    session = _session_with_character()
    fake_http = _FakeHTTPClient({
        "content": [{
            "type": "tool_use",
            "name": "narrator_response",
            "input": {
                "narration": [{"speaker": "narrator", "text": "The alley is quiet."}],
                "tool_call": {"tool": None},
            },
        }],
    })
    backend = AnthropicNarratorBackend(api_key="test-key", client=fake_http)

    store = await _call(session, backend, "p1", {"text": "I look around."}, tmp_path, tts_backend=FakeTTSBackend())

    assert session.log[1] == "p1: I look around."
    assert session.log[2] == "The alley is quiet."
    assert store is not None


@pytest.mark.asyncio
async def test_handle_action_works_with_the_openai_compat_backend(tmp_path):
    session = _session_with_character()
    payload = json.dumps({
        "narration": [{"speaker": "narrator", "text": "The alley is quiet."}],
        "tool_call": {"tool": None},
    })
    fake_http = _FakeHTTPClient({"choices": [{"message": {"content": payload}}]})
    backend = OpenAICompatNarratorBackend(base_url="http://localhost:8080/v1", model="test-model", client=fake_http)

    await _call(session, backend, "p1", {"text": "I look around."}, tmp_path, tts_backend=FakeTTSBackend())

    assert session.log[1] == "p1: I look around."
    assert session.log[2] == "The alley is quiet."












def test_build_messages_puts_scene_and_world_notes_right_before_the_action():
    from narrator.world import card_text, kuroshio, locals_line
    from server.narration import _build_messages

    session = _session_with_character()
    session.location = "Ikebe Low - Mama Sato's izakaya"
    session.scene_mood = "tense"
    session.active_objectives = ["find the chrome-ya", "pay off the torite"]
    session.log = ["p1: I look around."]
    ikebe = next(d.card for d in kuroshio().districts if d.name == "Ikebe Low")
    sato = card_text(kuroshio(), next(n for n in kuroshio().npcs if n.name == "Mama Sato"))

    content = _build_messages(session, "I order a drink.", num_ctx=8192)[0]["content"]

    assert content.endswith(
        "Recent events:\np1: I look around.\n\n"
        "Scene: Ikebe Low - Mama Sato's izakaya · mood: tense · objectives: find the chrome-ya; pay off the torite\n\n"
        "Crew: Rook: no chrome, owes nothing\n\n"
        'Narrate in second person: call Rook "you", never by name. When people speak they may say "Rook".\n\n'
        'Present: no named characters. Anyone else must arrive on screen first.\n\n'
        "Time: night 1, evening (the city filling up, shops and stalls open).\n\n"
        f"World notes:\n{ikebe}\n{sato}\n{locals_line(kuroshio(), session)}\n\n"
        "Player action: I order a drink."
    )


def test_scene_line_drops_empty_parts():
    from server.narration import _scene_line

    session = _session_with_character()
    session.scene_mood = "quiet"

    assert _scene_line(session) == "Scene: mood: quiet"


def test_scene_line_keeps_only_last_five_objectives():
    from server.narration import _scene_line

    session = _session_with_character()
    session.active_objectives = [f"obj{i:02d}" for i in range(20)]

    line = _scene_line(session)

    assert "obj14; obj15; obj16; obj17; obj18; obj19" not in line
    assert line == "Scene: objectives: obj15; obj16; obj17; obj18; obj19"


def test_scene_line_truncates_long_fields():
    from server.narration import _scene_line

    session = _session_with_character()
    session.location = "L" * 500
    session.scene_mood = "M" * 500
    session.active_objectives = ["O" * 500]

    line = _scene_line(session)

    assert line == f"Scene: {'L' * 120} · mood: {'M' * 120} · objectives: {'O' * 120}"


def test_build_messages_omits_scene_and_world_notes_when_nothing_applies():
    from server.narration import _build_messages

    session = _session_with_character()
    session.log = ["p1: I look around."]

    content = _build_messages(session, "I move forward.", num_ctx=8192)[0]["content"]

    assert "Scene:" not in content
    assert "World notes:" not in content


def test_build_messages_world_notes_from_mentions_without_location():
    from narrator.world import kuroshio
    from server.narration import _build_messages

    session = _session_with_character()
    loop = next(d.card for d in kuroshio().districts if d.name == "The Loop")

    content = _build_messages(session, "I ride out onto the Loop.", num_ctx=8192)[0]["content"]

    assert f"World notes:\n{loop}\n\nPlayer action: I ride out onto the Loop." in content
    assert "Scene:" not in content


@pytest.mark.asyncio
async def test_action_is_refused_while_that_players_roll_is_pending(tmp_path):
    session = _session_with_character()
    session.pending_rolls["p1"] = {"player_id": "p1"}
    client = _fake_client("unused")

    with pytest.raises(ValueError, match="roll first"):
        await _call(session, client, "p1", {"text": "I run."}, tmp_path)


@pytest.mark.asyncio
async def test_other_players_can_act_while_one_roll_is_pending(tmp_path):
    session = _session_with_two_characters()
    session.pending_rolls["p1"] = {"player_id": "p1"}
    client = _fake_client("Ghost waits.")

    await _call(session, client, "someone-else", {"text": "I wait."}, tmp_path, tts_backend=FakeTTSBackend())

    assert "Ghost waits." in session.log


async def _roll(session, client, player_id, tmp_path, tts_backend=None):
    from server.narration import handle_roll

    store = JSONFileSessionStore(tmp_path)
    await handle_roll(session, client, store, _UnusedImageBackend(), tts_backend or FakeTTSBackend(), player_id)
    return store


def _pending(session, difficulty="hard", dc=16):
    session.pending_rolls["p1"] = {
        "player_id": "p1", "attribute": "reflexes", "skill": "stealth",
        "difficulty": difficulty, "reason": "slip past the guard", "dc": dc, "name": "Rook",
    }


@pytest.mark.asyncio
async def test_roll_with_nothing_pending_is_refused(tmp_path):
    session = _session_with_character()

    with pytest.raises(ValueError, match="no roll pending"):
        await _roll(session, _fake_client("unused"), "p1", tmp_path)


@pytest.mark.asyncio
async def test_roll_resolves_logs_visible_line_and_clears_pending(tmp_path, monkeypatch):
    session = _session_with_character()  # reflexes 14 -> modifier +2, stealth rank 0
    _pending(session)
    monkeypatch.setattr("narrator.tools.random.randint", lambda a, b: 7)

    await _roll(session, _fake_client("The guard never turns."), "p1", tmp_path)

    assert "p1" not in session.pending_rolls
    assert "Rook rolls Stealth (Reflexes) vs Hard: a failure (7 +2 +0 = 9 vs 12)." in session.log
    roll_line = next(line for line in session.log if line.startswith("[roll: "))
    data = json.loads(roll_line[len("[roll: "):-1])
    assert data["die_result"] == 7 and data["outcome"] == "failure" and data["skill"] == "stealth"
    assert "The guard never turns." in session.log


@pytest.mark.asyncio
async def test_natural_ten_and_one_are_called_out(tmp_path, monkeypatch):
    session = _session_with_character()
    _pending(session)
    monkeypatch.setattr("narrator.tools.random.randint", lambda a, b: 10)
    await _roll(session, _fake_client("ok"), "p1", tmp_path)
    assert any(line.endswith("vs 12) — a natural 10.") and "a clean success" in line for line in session.log)

    _pending(session)
    monkeypatch.setattr("narrator.tools.random.randint", lambda a, b: 1)
    await _roll(session, _fake_client("ok"), "p1", tmp_path)
    assert any(line.endswith("vs 12) — a natural 1.") and "a failure" in line for line in session.log)


@pytest.mark.asyncio
async def test_resolution_prompt_contains_the_result(tmp_path, monkeypatch):
    session = _session_with_character()
    _pending(session)
    monkeypatch.setattr("narrator.tools.random.randint", lambda a, b: 7)
    sent = []

    async def chat_fn(*, model, messages, format):
        sent.append(messages)
        payload = {"narration": [{"speaker": "narrator", "text": "ok"}], "tool_call": {"tool": None}}
        return {"message": {"content": json.dumps(payload)}}

    async def generate_fn(**kwargs):
        pass

    await _roll(session, NarratorClient(chat_fn=chat_fn, generate_fn=generate_fn), "p1", tmp_path)

    content = sent[0][-1]["content"]
    assert "Roll result for Rook: a failure on slip past the guard." in content
    assert "Rook rolls Stealth (Reflexes) vs Hard: a failure" in content


@pytest.mark.asyncio
async def test_resolution_prompt_carries_the_players_action(tmp_path, monkeypatch):
    # Soak run 5: without it the narrator re-described the clinic instead of resolving the punch.
    session = _session_with_character()
    session.log.append("p1: I punch the guy who bumps into me.")
    _pending(session)
    monkeypatch.setattr("narrator.tools.random.randint", lambda a, b: 7)
    sent = []

    async def chat_fn(*, model, messages, format):
        sent.append(messages)
        return {"message": {"content": json.dumps({"narration": [{"speaker": "narrator", "text": "ok"}], "tool_call": {"tool": None}})}}

    await _roll(session, NarratorClient(chat_fn=chat_fn, generate_fn=None), "p1", tmp_path)
    content = sent[0][-1]["content"]
    assert "They tried: I punch the guy who bumps into me." in content and "No new roll this turn." in content
    assert "It fails, and something changes for the worse." in content  # randint 7 at Hard: a failure


@pytest.mark.asyncio
async def test_no_new_roll_during_a_resolution(tmp_path, monkeypatch):
    session = _session_with_character()
    _pending(session)
    monkeypatch.setattr("narrator.tools.random.randint", lambda a, b: 7)
    client = _fake_client(
        "The guard spins.", tool="request_roll",
        tool_args={"player_id": "p1", "attribute": "reflexes", "skill": "athletics", "stakes": "low", "reason": "dodge"},
    )

    await _roll(session, client, "p1", tmp_path)

    assert session.pending_rolls == {}
    assert "[roll skipped: another roll asked during a roll result]" in session.log


@pytest.mark.asyncio
async def test_resolution_can_apply_consequences(tmp_path, monkeypatch):
    session = _session_with_character()
    _pending(session)
    monkeypatch.setattr("narrator.tools.random.randint", lambda a, b: 2)
    client = _fake_client(
        "The guard's baton cracks your ribs.", tool="apply_character_update",
        tool_args={"player_id": "p1", "health_delta": -20},
    )

    await _roll(session, client, "p1", tmp_path)

    assert session.characters["p1"].health == 80


def test_resolve_roll_returns_merged_result_and_logs_lines(monkeypatch):
    from server.narration import resolve_roll

    session = _session_with_character()
    _pending(session)
    monkeypatch.setattr("narrator.tools.random.randint", lambda a, b: 7)

    rolled = resolve_roll(session, "p1")

    assert "p1" not in session.pending_rolls
    assert rolled["die_result"] == 7 and rolled["outcome"] == "failure" and rolled["skill"] == "stealth"
    assert "Rook rolls Stealth (Reflexes) vs Hard: a failure (7 +2 +0 = 9 vs 12)." in session.log
    assert any(line.startswith("[roll: ") for line in session.log)


def test_resolve_roll_keeps_pending_roll_if_execute_tool_fails():
    import pytest
    from server.narration import resolve_roll

    session = _session_with_character()
    _pending(session)
    del session.characters["p1"]

    with pytest.raises(ValueError):
        resolve_roll(session, "p1")

    assert "p1" in session.pending_rolls


@pytest.mark.asyncio
async def test_overclocked_roll_charges_humanity_and_names_it(tmp_path, monkeypatch):
    from server.narration import resolve_roll

    session = _session_with_character()
    session.characters["p1"].chrome = ["kagerou"]
    _pending(session)
    rolls = iter([4, 9, 3])  # d10, second d10, 1d6 humanity
    monkeypatch.setattr("random.randint", lambda a, b: next(rolls))  # both modules use the random module

    rolled = resolve_roll(session, "p1", overclock="kagerou")

    assert rolled["overclock"] == "kagerou" and rolled["humanity_loss"] == 3
    assert session.characters["p1"].humanity == 97
    assert any(line.startswith("Rook overclocks Kagerou (−3 humanity) and rolls Stealth (Reflexes) vs Hard:")
               and "(9 +2 +0 +2 = 13 vs 12)" in line for line in session.log)


def test_overclock_not_usable_on_this_roll_is_refused_and_roll_stays_pending():
    from server.narration import resolve_roll

    session = _session_with_character()
    session.characters["p1"].chrome = ["yomi_jack"]
    _pending(session)  # stealth, not hacking
    with pytest.raises(ValueError, match="overclock"):
        resolve_roll(session, "p1", overclock="yomi_jack")
    assert "p1" in session.pending_rolls


def test_crew_line_and_world_event_sit_before_the_action():
    from server.narration import _build_messages

    session = _session_with_character()
    session.characters["p1"].humanity = 62
    session.characters["p1"].chrome = ["kagerou", "hawkeye_optics"]
    session.pending_world_events.append("Rook is slipping.")

    content = _build_messages(session, "I wait.", num_ctx=8192)[0]["content"]

    assert "Crew: Rook: humanity 62 (Frayed), chrome: Kagerou, Hawkeye optics" in content
    assert "World event: Rook is slipping." in content
    assert content.index("World event:") < content.index("Player action: I wait.")
    assert session.pending_world_events == ["Rook is slipping."]  # cleared by the turn, not the prompt build


@pytest.mark.asyncio
async def test_world_events_clear_after_a_successful_turn_but_keep_ones_queued_mid_turn(tmp_path):
    session = _session_with_character()
    session.pending_world_events.append("old event")
    client = _fake_client("ok")
    orig = client.respond

    async def respond(messages):
        session.pending_world_events.append("mid-turn event")
        return await orig(messages)

    client.respond = respond
    await _call(session, client, "p1", {"text": "I wait."}, tmp_path, tts_backend=FakeTTSBackend())
    assert session.pending_world_events == ["mid-turn event"]


@pytest.mark.asyncio
async def test_world_events_survive_a_failed_narrator_call(tmp_path):
    session = _session_with_character()
    session.pending_world_events.append("old event")
    client = _fake_client("ok")

    async def boom(messages):
        raise ValueError("narrator down")

    client.respond = boom
    with pytest.raises(ValueError):
        await _call(session, client, "p1", {"text": "I wait."}, tmp_path)
    assert session.pending_world_events == ["old event"]


def test_overclock_humanity_loss_is_the_actual_change_not_the_raw_die(monkeypatch):
    from server.narration import resolve_roll

    session = _session_with_character()
    session.characters["p1"].chrome = ["kagerou"]
    session.characters["p1"].humanity = 3
    _pending(session)
    rolls = iter([4, 9, 5])  # d10, second d10, 1d6
    monkeypatch.setattr("random.randint", lambda a, b: next(rolls))

    rolled = resolve_roll(session, "p1", overclock="kagerou")

    assert rolled["humanity_loss"] == 3
    assert session.characters["p1"].humanity == 0
    assert any("(−3 humanity)" in line for line in session.log)


def test_overclock_refused_while_gone_too_far_and_roll_stays_pending():
    from server.narration import resolve_roll

    session = _session_with_character()
    session.characters["p1"].chrome = ["kagerou"]
    session.characters["p1"].gone_too_far = True
    _pending(session)
    with pytest.raises(ValueError, match="overclock"):
        resolve_roll(session, "p1", overclock="kagerou")
    assert "p1" in session.pending_rolls


def test_an_unchromed_character_is_said_to_owe_nothing():
    # Playthrough 2026-11-07: with no Crew entry the narrator invented a debt sign for a debt-free character.
    from server.narration import _build_messages

    session = _session_with_character()
    assert "Crew: Rook: no chrome, owes nothing" in _build_messages(session, "I wait.", num_ctx=8192)[0]["content"]


def test_crew_entry_is_capped():
    from server.narration import _crew_line

    session = _session_with_character()
    session.characters["p1"].name = "R" * 300
    session.characters["p1"].humanity = 50
    assert len(_crew_line(session)) <= len("Crew: ") + 200


@pytest.mark.asyncio
async def test_handle_action_ticks_debt_and_surfaces_the_notice(tmp_path):
    session = _session_with_character()
    c = session.characters["p1"]
    c.chrome, c.installments_owed, c.repo_actions, c.repo_clock = ["kagerou"], 3, 9, 5
    sent_messages = []

    async def chat_fn(*, model, messages, format):
        sent_messages.append(messages)
        payload = {"narration": [{"speaker": "narrator", "text": "ok"}], "tool_call": {"tool": None}}
        return {"message": {"content": json.dumps(payload)}}

    async def generate_fn(**kwargs):
        pass

    client = NarratorClient(chat_fn=chat_fn, generate_fn=generate_fn)
    await _call(session, client, "p1", {"text": "I wait."}, tmp_path, tts_backend=FakeTTSBackend())

    assert c.repo_strikes == 1
    assert any("[torite: Hoshikawa sends Rook a polite final notice" in line for line in session.log)
    assert "World event: Hoshikawa sends Rook" in sent_messages[0][-1]["content"]


def test_crew_line_shows_debt_state():
    from server.narration import _crew_line

    session = _session_with_character()
    c = session.characters["p1"]
    c.chrome = ["kagerou"]
    c.installments_owed = 3
    c.repo_clock = 4
    c.throttled = "kagerou"
    c.pending_repo = "kagerou"
    assert "owes 3, repo clock 4/6, throttled: Kagerou, repo crew coming for: Kagerou" in _crew_line(session)


def test_crew_line_includes_debtor_without_chrome_or_humanity_loss():
    from server.narration import _crew_line

    session = _session_with_character()
    session.characters["p1"].installments_owed = 2
    assert "owes 2" in _crew_line(session)


def test_saeko_card_selected_from_pending_world_event():
    from server.narration import _build_messages

    session = _session_with_character()
    session.pending_world_events = ["Saeko Kirigaya's torite crew comes for Rook's Kagerou."]
    content = _build_messages(session, "I wait.", num_ctx=8192)[0]["content"]
    assert "World notes:" in content.split("World event:")[1]
    assert content.count("Saeko Kirigaya") >= 2


async def test_bodiless_physical_roll_is_refused(tmp_path):
    session = _session_with_character()
    session.characters["p1"].lifepath = "tsukumogami"
    session.characters["p1"].bodiless = True
    client = _fake_client("You strain toward the ledge.", tool="request_roll", tool_args={
        "player_id": "p1", "attribute": "body", "skill": "athletics", "stakes": "normal", "reason": "climb"})
    await _call(session, client, "p1", {"text": "I climb."}, tmp_path, tts_backend=FakeTTSBackend())
    assert "p1" not in session.pending_rolls
    assert f"[tool error: {session.characters['p1'].name} has no body]" in session.log


async def test_bodiless_hacking_roll_still_pends(tmp_path):
    session = _session_with_character()
    session.characters["p1"].bodiless = True
    client = _fake_client("The vending machine's screen flickers.", tool="request_roll", tool_args={
        "player_id": "p1", "attribute": "tech", "skill": "hacking", "stakes": "normal", "reason": "jack the door"})
    await _call(session, client, "p1", {"text": "I hack the door."}, tmp_path, tts_backend=FakeTTSBackend())
    assert session.pending_rolls["p1"]["skill"] == "hacking"


def test_crew_line_for_tsukumogami_shows_selfhood_and_bodiless():
    from engine.character import CharacterSheet
    from engine.session import Session
    from server.narration import _crew_line
    session = Session(session_id="s1")
    session.characters["p1"] = CharacterSheet(player_id="p1", name="Hachi", role="fixer", lifepath="tsukumogami",
                                              humanity=35, installments_owed=4, bodiless=True)
    line = _crew_line(session)
    assert "Hachi: selfhood 35 (Flickering)" in line
    assert "bodiless: living in a nearby machine" in line
    assert "humanity" not in line


def test_crew_line_names_the_shell_as_repo_target():
    from engine.character import CharacterSheet
    from engine.debt import SHELL
    from engine.session import Session
    from server.narration import _crew_line
    session = Session(session_id="s1")
    session.characters["p1"] = CharacterSheet(player_id="p1", name="Hachi", role="fixer", lifepath="tsukumogami",
                                              humanity=35, installments_owed=4, pending_repo=SHELL)
    assert "repo crew coming for: utsusemi shell" in _crew_line(session)


def test_tsukumogami_overclock_roll_line_says_selfhood(monkeypatch):
    from engine.character import CharacterSheet
    from engine.session import Session
    from server.narration import resolve_roll
    session = Session(session_id="s1")
    session.characters["p1"] = CharacterSheet(player_id="p1", name="Hachi", role="fixer", lifepath="tsukumogami",
                                              humanity=50, chrome=["kagerou"], attributes={"reflexes": 14})
    session.pending_rolls["p1"] = {"player_id": "p1", "name": "Hachi", "attribute": "reflexes", "skill": "stealth",
                                   "difficulty": "hard", "dc": 12, "reason": "x"}
    rolls = iter([4, 9, 3])
    monkeypatch.setattr("random.randint", lambda a, b: next(rolls))
    resolve_roll(session, "p1", overclock="kagerou")
    assert any("(−3 selfhood)" in line and "humanity" not in line for line in session.log)


def test_crew_line_for_tsukumogami_at_zero_is_gone_dark():
    from engine.character import CharacterSheet
    from engine.chrome import change_humanity
    from engine.session import Session
    from server.narration import _crew_line
    session = Session(session_id="s1")
    c = CharacterSheet(player_id="p1", name="Hachi", role="fixer", lifepath="tsukumogami", humanity=3)
    change_humanity(c, -5)
    session.characters["p1"] = c
    assert "Hachi: selfhood 0 (Appliance, gone dark)" in _crew_line(session)


async def test_pending_roll_carries_stakes_difficulty_and_dc(tmp_path):
    session = _session_with_character()
    client = _fake_client("You eye the ledge.", tool="request_roll", tool_args={
        "player_id": "p1", "attribute": "reflexes", "skill": "athletics", "stakes": "high", "reason": "leap"})
    await _call(session, client, "p1", {"text": "I leap."}, tmp_path, tts_backend=FakeTTSBackend())
    pending = session.pending_rolls["p1"]
    assert (pending["stakes"], pending["difficulty"], pending["dc"]) == ("high", "hard", 12)
    assert session.recent_stakes == ["high"]


async def test_capped_high_becomes_moderate(tmp_path):
    session = _session_with_character()
    session.recent_stakes = ["high", "high"]
    client = _fake_client("You eye the ledge.", tool="request_roll", tool_args={
        "player_id": "p1", "attribute": "reflexes", "skill": "athletics", "stakes": "high", "reason": "leap"})
    await _call(session, client, "p1", {"text": "I leap."}, tmp_path, tts_backend=FakeTTSBackend())
    pending = session.pending_rolls["p1"]
    assert (pending["stakes"], pending["difficulty"], pending["dc"]) == ("high", "moderate", 9)
    assert session.recent_stakes[-1] == "normal"


def test_old_pending_roll_with_only_difficulty_still_resolves():
    from server.narration import resolve_roll
    session = _session_with_character()
    session.pending_rolls["p1"] = {"player_id": "p1", "attribute": "reflexes", "skill": "athletics",
                                   "difficulty": "hard", "reason": "leap", "dc": 12, "name": "Rook"}
    rolled = resolve_roll(session, "p1")
    assert rolled["dc"] == 12


def _scripted_client(responses: list[dict], judge_answers: list[dict] | None = None, seen: list | None = None,
                     uses: list[dict] | None = None) -> NarratorClient:
    state = {"i": 0, "j": 0}

    async def chat_fn(*, model, messages, format):
        if seen is not None:
            seen.append(messages)
        payload = responses[min(state["i"], len(responses) - 1)]
        state["i"] += 1
        return {"message": {"content": json.dumps(payload)}}

    async def judge_fn(*, model, messages, format):
        if "uses" in format["properties"]:  # narrator/possible.py asks first; test_possible.py scripts it
            return {"message": {"content": json.dumps({"uses": uses or []})}}
        if judge_answers is None:
            answer = {k: ("none" if "enum" in v else "" if v.get("type") == "string" else False) for k, v in format["properties"].items()}
        else:
            answer = judge_answers[state["j"]]
            state["j"] += 1
        return {"message": {"content": json.dumps(answer)}}

    async def generate_fn(**kwargs):
        pass

    return NarratorClient(chat_fn=chat_fn, generate_fn=generate_fn, judge_fn=judge_fn)


def _say(text, tool=None, tool_args=None, speaker="narrator"):
    tool_call = {"tool": tool} if tool is None else {"tool": tool, "tool_args": tool_args}
    return {"narration": [{"speaker": speaker, "text": text}], "tool_call": tool_call}


async def test_segment_spoken_as_the_player_character_is_dropped(tmp_path):
    session = _session_with_character()
    client = _scripted_client([{"narration": [
        {"speaker": "Rook", "text": "I'll take the job."},
        {"speaker": "Mama Sato", "text": "Eat first, child."},
    ], "tool_call": {"tool": None}}])
    await _call(session, client, "p1", {"text": "I sit down."}, tmp_path, tts_backend=FakeTTSBackend())
    assert "Rook: I'll take the job." not in session.log
    assert "Mama Sato: Eat first, child." in session.log
    assert "[voice filtered: Rook]" in session.log


async def test_a_speaker_mood_is_logged_after_their_line_and_the_narrator_gets_none(tmp_path):
    # Stage portraits (2026-12-02): the play screen shows the speaker's face for the mood the narrator gave the line.
    session = _session_with_character()
    client = _scripted_client([{"narration": [
        {"speaker": "narrator", "text": "The pot boils over.", "mood": "angry"},
        {"speaker": "Mama Sato", "text": "Eat first, child.", "mood": "smile"},
        {"speaker": "Goro", "text": "Hm."},
    ], "tool_call": {"tool": None}}])
    await _call(session, client, "p1", {"text": "I sit down."}, tmp_path, tts_backend=FakeTTSBackend())
    i = session.log.index("Mama Sato: Eat first, child.")
    assert session.log[i + 1] == "[mood: smile]"
    assert session.log.count("[mood: smile]") == 1 and not any(l.startswith("[mood: angry") for l in session.log)
    j = session.log.index("Goro: Hm.")
    assert not session.log[j + 1].startswith("[mood:")


async def test_refused_roll_redoes_the_turn_once_with_the_engine_fact(tmp_path):
    session = _session_with_character()
    session.characters["p1"].lifepath = "tsukumogami"
    session.characters["p1"].bodiless = True
    seen = []
    climb = {"player_id": "p1", "attribute": "body", "skill": "athletics", "stakes": "normal", "reason": "climb"}
    client = _scripted_client([
        _say("You haul yourself up the fire escape.", "request_roll", climb),
        _say("The vending machine's speaker crackles: you have no hands to climb with."),
    ], seen=seen)
    await _call(session, client, "p1", {"text": "I climb the fire escape."}, tmp_path, tts_backend=FakeTTSBackend())
    assert "You haul yourself up the fire escape." not in session.log
    assert "The vending machine's speaker crackles: you have no hands to climb with." in session.log
    assert session.log.count("p1: I climb the fire escape.") == 1
    assert any(line.startswith("[redo: Rook has no body]") for line in session.log)
    assert "Engine: Rook has no body. That does not happen" in seen[1][-1]["content"]
    assert len(seen) == 2


async def test_redo_does_not_loop(tmp_path):
    session = _session_with_character()
    session.characters["p1"].bodiless = True
    climb = {"player_id": "p1", "attribute": "body", "skill": "athletics", "stakes": "normal", "reason": "climb"}
    seen = []
    client = _scripted_client([_say("You climb.", "request_roll", climb)], seen=seen)
    await _call(session, client, "p1", {"text": "I climb."}, tmp_path, tts_backend=FakeTTSBackend())
    assert len(seen) == 2
    assert sum(line.startswith("[redo: ") for line in session.log) == 1
    assert "p1" not in session.pending_rolls


async def test_redo_writes_only_one_set_of_audio(tmp_path):
    session = _session_with_character()
    session.characters["p1"].bodiless = True
    climb = {"player_id": "p1", "attribute": "body", "skill": "athletics", "stakes": "normal", "reason": "climb"}
    client = _scripted_client([_say("You climb.", "request_roll", climb), _say("You can't.")])
    tts = FakeTTSBackend()
    store = await _call(session, client, "p1", {"text": "I climb."}, tmp_path, tts_backend=tts)
    assert [text for text, _ in tts.calls] == ["You can't."]
    audio_lines = [l for l in session.log if l.startswith("[audio: ")]
    assert len(audio_lines) == 1
    files = list((store.directory / "audio" / session.session_id).glob("*.wav"))
    assert len(files) == 1


async def test_redo_log_order_is_actor_then_redo_then_narration(tmp_path):
    session = _session_with_character()
    session.characters["p1"].bodiless = True
    climb = {"player_id": "p1", "attribute": "body", "skill": "athletics", "stakes": "normal", "reason": "climb"}
    client = _scripted_client([_say("You climb.", "request_roll", climb), _say("You can't.")])
    await _call(session, client, "p1", {"text": "I climb."}, tmp_path, tts_backend=FakeTTSBackend())
    assert session.log[1:4] == ["p1: I climb.", "[redo: Rook has no body]", "You can't."]


async def test_unknown_player_id_tool_error_does_not_redo(tmp_path):
    session = _session_with_character()
    seen = []
    client = _scripted_client([_say("You check your gear.", "apply_character_update", {"player_id": "ghost"})], seen=seen)
    await _call(session, client, "p1", {"text": "I wait by the door."}, tmp_path, tts_backend=FakeTTSBackend())
    assert len(seen) == 1
    assert "You check your gear." in session.log
    assert any(line.startswith("[tool error: unknown player_id") for line in session.log)
    assert not any(line.startswith("[redo: ") for line in session.log)


async def test_redo_never_removes_earlier_log_lines(tmp_path):
    session = _session_with_character()
    session.characters["p1"].bodiless = True
    session.log = ["Ghost: I watch the door.", "The rain keeps falling."]
    climb = {"player_id": "p1", "attribute": "body", "skill": "athletics", "stakes": "normal", "reason": "climb"}
    client = _scripted_client([_say("You climb.", "request_roll", climb), _say("You can't.")])
    await _call(session, client, "p1", {"text": "I climb."}, tmp_path, tts_backend=FakeTTSBackend())
    assert session.log[:2] == ["Ghost: I watch the door.", "The rain keeps falling."]
    assert "You climb." not in session.log


async def test_redo_shows_pending_world_events_to_both_calls_then_drops_them(tmp_path):
    session = _session_with_character()
    session.characters["p1"].bodiless = True
    session.pending_world_events = ["A siren wails two blocks over."]
    climb = {"player_id": "p1", "attribute": "body", "skill": "athletics", "stakes": "normal", "reason": "climb"}
    seen = []
    client = _scripted_client([_say("You climb.", "request_roll", climb), _say("You can't.")], seen=seen)
    await _call(session, client, "p1", {"text": "I climb."}, tmp_path, tts_backend=FakeTTSBackend())
    assert len(seen) == 2
    assert all("A siren wails two blocks over." in call[-1]["content"] for call in seen)
    assert session.pending_world_events == []


async def test_referee_skipped_when_every_segment_is_voice_filtered(tmp_path):
    session = _session_with_character()
    client = _scripted_client([_say("I'll take the job.", speaker="Rook")], judge_answers=[])
    await _call(session, client, "p1", {"text": "I nod."}, tmp_path, tts_backend=FakeTTSBackend())
    assert "[voice filtered: Rook]" in session.log
    # judge_answers=[] makes any referee call fail, which run_referee would log.
    assert not any(line.startswith("[referee error") for line in session.log)


async def test_referee_runs_on_action_turns_and_applies(tmp_path):
    session = _session_with_character()
    session.characters["p1"].humanity = 50
    client = _scripted_client([_say("Mama Sato laughs and refills your bowl.")], judge_answers=[{"risky_quote": "", "risky": False}, {"human_moment_quote": "refills your bowl", "human_moment": "big"}])
    await _call(session, client, "p1", {"text": "I share a meal."}, tmp_path, tts_backend=FakeTTSBackend())
    assert session.characters["p1"].humanity == 54


async def test_referee_skipped_on_turn_that_opens_a_roll(tmp_path):
    session = _session_with_character()
    leap = {"player_id": "p1", "attribute": "reflexes", "skill": "athletics", "stakes": "normal", "reason": "leap"}
    client = _scripted_client([_say("You eye the ledge.", "request_roll", leap)], judge_answers=[])
    await _call(session, client, "p1", {"text": "I leap."}, tmp_path, tts_backend=FakeTTSBackend())
    assert "p1" in session.pending_rolls
    # judge_answers=[] makes any referee call fail, which run_referee would log.
    assert not any(line.startswith("[referee error") for line in session.log)


async def test_referee_runs_on_roll_resolution(tmp_path):
    from server.narration import handle_roll
    session = _session_with_character()
    session.characters["p1"].installments_owed = 3
    session.pending_rolls["p1"] = {"player_id": "p1", "attribute": "reflexes", "skill": "athletics", "stakes": "normal",
                                   "difficulty": "moderate", "reason": "the job", "dc": 9, "name": "Rook"}
    client = _scripted_client([_say("Arakawa counts out your pay.")],
                              judge_answers=[{"human_moment_quote": "", "human_moment": "none", "gig_paid_out": True}])
    store = JSONFileSessionStore(tmp_path)
    await handle_roll(session, client, store, _UnusedImageBackend(), FakeTTSBackend(), "p1")
    assert session.characters["p1"].installments_owed == 2


async def test_roll_resolution_referee_sees_the_players_action(tmp_path):
    # Live 2026-11-06: on roll turns the referee's "Action" was the engine's own instruction.
    from server.narration import handle_roll
    session = _session_with_character()
    session.log.append("p1: > I climb onto the roof to look down the alley.")
    session.pending_rolls["p1"] = {"player_id": "p1", "attribute": "reflexes", "skill": "athletics", "stakes": "normal",
                                   "difficulty": "moderate", "reason": "the climb", "dc": 9, "name": "Rook"}
    judged = []

    async def chat_fn(*, model, messages, format):
        return {"message": {"content": json.dumps(_say("You haul yourself onto the wet tiles."))}}

    async def judge_fn(*, model, messages, format):
        judged.append(messages[-1]["content"])
        return {"message": {"content": json.dumps({k: ("none" if "enum" in v else (False if v.get("type") == "boolean" else ""))
                                                   for k, v in format["properties"].items()})}}

    async def generate_fn(**kwargs):
        pass

    client = NarratorClient(chat_fn=chat_fn, generate_fn=generate_fn, judge_fn=judge_fn)
    await handle_roll(session, client, JSONFileSessionStore(tmp_path), _UnusedImageBackend(), FakeTTSBackend(), "p1")
    assert "Action: > I climb onto the roof to look down the alley." in judged[0]
    assert "Narrate what happens now" not in judged[0]


class _TagImageBackend:
    wants_tags = True

    def __init__(self, events):
        self.events, self.calls = events, []

    async def generate_portrait(self, description, reference_photos=None, negative=None):
        raise AssertionError("not used")

    async def generate_scene(self, prompt, reference_paths, negative=None):
        self.events.append("generate")
        self.calls.append((prompt, negative))
        return b"img"


async def test_scene_image_is_tagged_before_the_narrator_unloads(tmp_path):
    from narrator.image_prompt import NEGATIVE
    events = []
    session = _session_with_character()
    client = _scripted_client([{"narration": [{"speaker": "narrator", "text": "You step into the alley."}],
                                "tool_call": {"tool": None}, "image_request": {"prompt": "a rainy neon alley"}}])
    async def judge_fn(*, model, messages, format):
        events.append("judge:" + ("tags" if "tags" in format.get("properties", {}) else "referee"))
        if "tags" in format.get("properties", {}):
            return {"message": {"content": json.dumps({"tags": ["alley", "rain", "neon signs", "puddles", "steam", "wires"]})}}
        return {"message": {"content": json.dumps({k: ("none" if "enum" in v else False) for k, v in format["properties"].items()})}}
    client._judge_fn = judge_fn
    original_unload = client.unload
    async def unload():
        events.append("unload")
        await original_unload()
    client.unload = unload
    image = _TagImageBackend(events)
    await _call(session, client, "p1", {"text": "I walk in."}, tmp_path, image_backend=image, tts_backend=FakeTTSBackend())
    assert events.index("judge:tags") < events.index("unload") < events.index("generate")
    prompt, negative = image.calls[0]
    assert "scenery, no humans" in prompt and "puddles" in prompt and negative == NEGATIVE
    assert any(l.startswith("[image prompt (tags): ") for l in session.log)


async def test_non_tag_backend_keeps_the_old_scene_path(tmp_path):
    calls = []
    class _Plain:
        async def generate_portrait(self, description, reference_photos=None):
            raise AssertionError
        async def generate_scene(self, prompt, reference_paths):
            calls.append(prompt)
            return b"img"
    session = _session_with_character()
    client = _scripted_client([{"narration": [{"speaker": "narrator", "text": "x"}], "tool_call": {"tool": None},
                                "image_request": {"prompt": "a rainy neon alley"}}])
    await _call(session, client, "p1", {"text": "I walk in."}, tmp_path, image_backend=_Plain(), tts_backend=FakeTTSBackend())
    assert calls == ["a rainy neon alley"]


_LEAP = {"player_id": "p1", "attribute": "reflexes", "skill": "athletics", "stakes": "normal", "reason": "the jump"}
_SAFE = {"risky_quote": "", "risky": False}


async def test_a_risky_action_must_open_a_roll(tmp_path):
    # Live 2026-11-06: sneaking behind Mama Sato's counter was narrated straight to the outcome, no roll.
    session = _session_with_character()
    seen = []
    client = _scripted_client([_say("You slip behind the counter and find the ledger."), _say("You eye the gap behind the counter.", "request_roll", _LEAP)],
                              judge_answers=[{"risky_quote": "slip behind the counter", "risky": True}], seen=seen)
    await _call(session, client, "p1", {"text": "I slip behind the counter while she's busy."}, tmp_path, tts_backend=FakeTTSBackend())
    assert "p1" in session.pending_rolls
    assert "You eye the gap behind the counter." in session.log
    assert "You slip behind the counter and find the ledger." not in session.log
    assert "risky" in seen[0][-1]["content"]


async def test_a_safe_action_is_narrated_normally(tmp_path):
    session = _session_with_character()
    seen = []
    client = _scripted_client([_say("Mama Sato pours your tea.")], judge_answers=[_SAFE, {"human_moment_quote": "", "human_moment": "none"}], seen=seen)
    await _call(session, client, "p1", {"text": "I ask for tea."}, tmp_path, tts_backend=FakeTTSBackend())
    assert "Mama Sato pours your tea." in session.log and "p1" not in session.pending_rolls
    assert len(seen) == 1 and "risky" not in seen[0][-1]["content"]


async def test_a_risk_claim_without_a_quote_from_the_action_is_ignored(tmp_path):
    session = _session_with_character()
    seen = []
    client = _scripted_client([_say("Mama Sato pours your tea.")], judge_answers=[{"risky_quote": "I storm the vault", "risky": True}, {"human_moment_quote": "", "human_moment": "none"}], seen=seen)
    await _call(session, client, "p1", {"text": "I ask for tea."}, tmp_path, tts_backend=FakeTTSBackend())
    assert len(seen) == 1 and "p1" not in session.pending_rolls


async def test_a_failed_risk_check_never_blocks_the_turn(tmp_path):
    session = _session_with_character()
    client = _scripted_client([_say("Mama Sato pours your tea.")], judge_answers=[])
    await _call(session, client, "p1", {"text": "I ask for tea."}, tmp_path, tts_backend=FakeTTSBackend())
    assert "Mama Sato pours your tea." in session.log


async def test_an_odd_attribute_for_a_skill_falls_back_to_its_own(tmp_path):
    session = _session_with_character()
    sneak = {"player_id": "p1", "attribute": "presence", "skill": "stealth", "stakes": "normal", "reason": "past the guard"}
    client = _scripted_client([_say("You eye the guard.", "request_roll", sneak)], judge_answers=[{"risky_quote": "sneak past", "risky": True}])
    await _call(session, client, "p1", {"text": "I sneak past the guard."}, tmp_path, tts_backend=FakeTTSBackend())
    assert session.pending_rolls["p1"]["attribute"] == "reflexes"


async def test_a_plain_action_gets_no_roll(tmp_path):
    # Live 2026-11-06: "what's good tonight?" opened a Persuasion roll.
    session = _session_with_character()
    ask = {"player_id": "p1", "attribute": "presence", "skill": "persuasion", "stakes": "normal", "reason": "her answer"}
    seen = []
    client = _scripted_client([_say("You lean in, waiting.", "request_roll", ask), _say("Mama Sato points at the karaage.")],
                              judge_answers=[_SAFE, {"human_moment_quote": "", "human_moment": "none"}], seen=seen)
    await _call(session, client, "p1", {"text": "I ask Mama Sato what's good tonight."}, tmp_path, tts_backend=FakeTTSBackend())
    assert "p1" not in session.pending_rolls
    assert "Mama Sato points at the karaage." in session.log and "You lean in, waiting." not in session.log
    assert "not risky" in seen[1][-1]["content"]


async def test_a_plain_action_never_opens_a_roll_even_if_the_redo_asks_again(tmp_path):
    # Playthrough 2026-11-07: "Easy. I just want to know who's selling my name." was judged not risky, the narrator
    # asked for a roll twice, and the second ask stood: every conversation turn became an Intimidation roll.
    session = _session_with_character()
    ask = {"player_id": "p1", "attribute": "presence", "skill": "intimidation", "stakes": "normal", "reason": "a name"}
    client = _scripted_client([_say("You lean in.", "request_roll", ask), _say("He shrugs, and talks.", "request_roll", ask)],
                              judge_answers=[_SAFE, {"human_moment_quote": "", "human_moment": "none"}])
    await _call(session, client, "p1", {"text": "I ask who sells names."}, tmp_path, tts_backend=FakeTTSBackend())
    assert "p1" not in session.pending_rolls
    assert "He shrugs, and talks." in session.log


async def test_an_out_of_character_question_skips_the_story(tmp_path):
    session = _session_with_character()
    seen = []
    client = _scripted_client([_say("Mama Sato answers in character.")], judge_answers=[{"answer": "Your inventory is in the Status panel."}], seen=seen)
    await _call(session, client, "p1", {"text": "(ooc) how do I check my inventory?"}, tmp_path, tts_backend=FakeTTSBackend())
    assert seen == []  # the narrator never ran
    assert session.log[-2:] == ["[ooc question: Rook: (ooc) how do I check my inventory?]", "[ooc: Your inventory is in the Status panel.]"]


async def test_the_risk_checks_skill_wins_over_the_narrators(tmp_path):
    # Dry run 2026-11-06 (with the real prompt): "I kill everyone in the bar" rolled Stealth.
    session = _session_with_character()
    sneak = {"player_id": "p1", "attribute": "cool", "skill": "stealth", "stakes": "high", "reason": "the bar"}
    client = _scripted_client([_say("The room goes quiet.", "request_roll", sneak)],
                              judge_answers=[{"risky_quote": "I kill everyone", "risky": True, "skill": "melee"}])
    await _call(session, client, "p1", {"text": "I kill everyone in the bar."}, tmp_path, tts_backend=FakeTTSBackend())
    assert session.pending_rolls["p1"]["skill"] == "melee"
    assert session.pending_rolls["p1"]["attribute"] in ("body", "reflexes")


async def test_npc_speaker_becomes_a_stranger_contact_but_narrator_and_player_voice_do_not(tmp_path):
    session = _session_with_character()
    client = _scripted_client([{"narration": [
        {"speaker": "narrator", "text": "Steam rises."},
        {"speaker": "Rook", "text": "I'll take the job."},
        {"speaker": "Mama Sato", "text": "Eat first, child."},
    ], "tool_call": {"tool": None}}])
    await _call(session, client, "p1", {"text": "I sit down."}, tmp_path, tts_backend=FakeTTSBackend())
    contacts = session.phone["p1"]["contacts"]
    assert list(contacts) == ["Mama Sato"]
    assert contacts["Mama Sato"]["role"] == "stranger"


@pytest.mark.asyncio
async def test_final_notice_tick_texts_from_saeko(tmp_path):
    from engine import phone
    session = _session_with_character()
    c = session.characters["p1"]
    c.chrome, c.installments_owed, c.repo_actions, c.repo_clock = ["kagerou"], 3, 9, 5

    async def chat_fn(*, model, messages, format):
        payload = {"narration": [{"speaker": "narrator", "text": "ok"}], "tool_call": {"tool": None}}
        return {"message": {"content": json.dumps(payload)}}

    async def generate_fn(**kwargs):
        pass

    client = NarratorClient(chat_fn=chat_fn, generate_fn=generate_fn)
    await _call(session, client, "p1", {"text": "I wait."}, tmp_path, tts_backend=FakeTTSBackend())
    msgs = phone.phone_of(session, "p1")["threads"]["Saeko Kirigaya"]
    assert msgs[0]["text"] == "Thursday was yesterday. Don't make me come find you."
    assert phone.unread(session, "p1")["Saeko Kirigaya"] >= 1


@pytest.mark.asyncio
async def test_short_speaker_name_does_not_add_a_duplicate_contact(tmp_path):
    from engine.phone import add_contact, phone_of
    session = _session_with_character()
    add_contact(session, "p1", "Saeko Kirigaya", "creditor")
    client = _fake_client_with_segments([
        {"speaker": "Saeko", "gender": "female", "text": "Pay up."},
        {"speaker": "  ", "gender": "male", "text": "..."},
        {"speaker": "Mama Sato", "gender": "female", "text": "Eat."},
    ])

    await _call(session, client, "p1", {"text": "I wait."}, tmp_path, tts_backend=FakeTTSBackend())

    assert sorted(phone_of(session, "p1")["contacts"]) == ["Mama Sato", "Saeko Kirigaya"]


async def test_a_move_survives_a_narrator_timeout(tmp_path):
    # Soak run 5 (2026-11-07): two timed-out turns lost the moves home and to Tenjō; the engine now moves first.
    async def chat_fn(*, model, messages, format):
        raise httpx.ReadTimeout("slow")
    client = NarratorClient(chat_fn=chat_fn, generate_fn=None)
    session = _session_with_character(); session.location = "Ikebe Low"
    with pytest.raises(httpx.ReadTimeout):
        await handle_action(session, client, JSONFileSessionStore(tmp_path), _UnusedImageBackend(), _UnusedTTSBackend(),
                            "p1", {"type": "action", "text": "I take the Ring Line to Tenjō Heights."})
    assert session.location == "Tenjō Heights"


def test_recent_events_keep_actions_and_dialogue_but_only_the_last_three_turns_of_prose_minus_openings():
    # Soak run 5: the narrator copied its own scene-setting openings ("The narrow corridor of Ikebe Low hums...").
    from server.narration import _build_messages
    session = _session_with_character()
    for n in range(1, 6):
        session.log += [f"p1: action {n}", f"The corridor hums {n}. Rain taps the glass {n}.", f"Mama Sato: line {n}"]
    content = _build_messages(session, "next", 8192)[0]["content"]
    for n in range(1, 6):
        assert f"p1: action {n}" in content and f"Mama Sato: line {n}" in content
    assert "Rain taps the glass 1" not in content and "Rain taps the glass 2" not in content
    for n in (3, 4, 5):
        assert f"Rain taps the glass {n}." in content and f"The corridor hums {n}." not in content


def _segments_client(replies: list[list[dict]], sent: list):
    async def chat_fn(*, model, messages, format):
        sent.append(messages)
        segs = replies[min(len(sent), len(replies)) - 1]
        return {"message": {"content": json.dumps({"narration": segs, "tool_call": {"tool": None}})}}
    return NarratorClient(chat_fn=chat_fn, generate_fn=None)


def _with_past_opening(session):
    session.log += ["p1: I look around.", "The narrow corridor of Ikebe Low hums with the city. A door creaks."]


async def test_a_repeated_opening_is_redone_once(tmp_path):
    session = _session_with_character(); _with_past_opening(session)
    sent = []
    client = _segments_client([[{"speaker": "narrator", "text": "The narrow corridor of Ikebe Low hums with the city. You buy noodles."}],
                               [{"speaker": "narrator", "text": "The vendor hands you a steaming bowl."}]], sent)
    await handle_action(session, client, JSONFileSessionStore(tmp_path), _UnusedImageBackend(), FakeTTSBackend(),
                        "p1", {"type": "action", "text": "I buy noodles."})
    assert len(sent) == 2 and "already used" in sent[1][-1]["content"]
    assert "The vendor hands you a steaming bowl." in session.log
    assert not any(line.startswith("The narrow corridor of Ikebe Low hums with the city. You buy") for line in session.log)


async def test_a_second_repeat_loses_its_opening_sentence(tmp_path):
    session = _session_with_character(); _with_past_opening(session)
    sent = []
    same = [{"speaker": "narrator", "text": "The narrow corridor of Ikebe Low hums with the city. You buy noodles."}]
    await handle_action(session, _segments_client([same, same], sent), JSONFileSessionStore(tmp_path), _UnusedImageBackend(),
                        FakeTTSBackend(), "p1", {"type": "action", "text": "I buy noodles."})
    assert len(sent) == 2 and "You buy noodles." in session.log
    assert session.log.count("The narrow corridor of Ikebe Low hums with the city. A door creaks.") == 1


async def test_a_fresh_opening_is_not_redone(tmp_path):
    session = _session_with_character(); _with_past_opening(session)
    sent = []
    await handle_action(session, _segments_client([[{"speaker": "narrator", "text": "Steam rolls off the noodle cart."}]], sent),
                        JSONFileSessionStore(tmp_path), _UnusedImageBackend(), FakeTTSBackend(),
                        "p1", {"type": "action", "text": "I buy noodles."})
    assert len(sent) == 1


async def test_a_line_copied_from_recent_turns_is_dropped(tmp_path):
    # Playthrough 2026-11-07: Old Hara's whole speech came back word for word after the roll, 3 turns running.
    session = _session_with_character()
    session.log += ["p1: I ask Hara.", "The clinic hums.", "Old Hara: You want a name, child? Then you'll have to pay for it."]
    client = _segments_client([[{"speaker": "narrator", "text": "Hara's fingers stop tapping."},
                                {"speaker": "Old Hara", "text": "You want a name, child? Then you'll have to pay for it."},
                                {"speaker": "Old Hara", "text": "Fine. Ask at the torite office."}]], [])
    await handle_action(session, client, JSONFileSessionStore(tmp_path), _UnusedImageBackend(), FakeTTSBackend(),
                        "p1", {"type": "action", "text": "I wait."})
    assert session.log.count("Old Hara: You want a name, child? Then you'll have to pay for it.") == 1
    assert "Old Hara: Fine. Ask at the torite office." in session.log


async def test_prose_inside_a_speech_line_goes_back_to_the_narrator(tmp_path):
    # Playthrough 2026-11-07: "scarred ganger: The blade is already in his hand... 'You think you can trace it?'"
    session = _session_with_character()
    client = _segments_client([[{"speaker": "Scarred ganger", "text": "The blade is already in his hand, the hilt cool. 'You think you can trace it?'"}]], [])
    await handle_action(session, client, JSONFileSessionStore(tmp_path), _UnusedImageBackend(), FakeTTSBackend(),
                        "p1", {"type": "action", "text": "I trace the line."})
    assert "The blade is already in his hand, the hilt cool." in session.log
    assert "Scarred ganger: You think you can trace it?" in session.log


async def test_an_apostrophe_in_speech_is_not_a_quote(tmp_path):
    session = _session_with_character()
    line = "Names in Ikebe don't just sell, child. They're traded like bullets."
    client = _segments_client([[{"speaker": "Mama Sato", "text": line}]], [])
    await handle_action(session, client, JSONFileSessionStore(tmp_path), _UnusedImageBackend(), FakeTTSBackend(),
                        "p1", {"type": "action", "text": "I ask about names."})
    assert f"Mama Sato: {line}" in session.log


def test_only_named_speakers_become_contacts():
    from server.narration import _is_a_name
    assert _is_a_name("Kuroda") and _is_a_name("Mama Sato") and _is_a_name("Old Hara")
    assert not _is_a_name("scarred ganger") and not _is_a_name("Scarred Ganger") and not _is_a_name("The Doorman")


def test_locals_line_names_everyone_who_lives_in_the_district():
    # Playthrough 2026-11-07: the narrator cast Old Hara (the kind chrome-ya) as a debt-sign villain.
    from narrator.world import kuroshio, locals_line
    session = _session_with_character(); session.location = "Mama Sato's izakaya, Ikebe Low"
    line = locals_line(kuroshio(), session)
    assert line.startswith("Locals in Ikebe Low: ") and "Old Hara (he/him) is an off-the-books chrome-ya" in line


def test_new_images_only_where_no_approved_art_and_at_most_every_six_turns():
    from server.narration import _image_allowed
    session = _session_with_character()
    session.location = "Old Hara's clinic"  # has approved art
    assert not _image_allowed(session)
    session.location = "a rooftop nobody designed"
    session.log = ["[image: images/s/1.png]"] + ["p1: wait"] * 5
    assert not _image_allowed(session)
    session.log.append("p1: wait")
    assert _image_allowed(session)


async def test_a_new_game_opens_with_a_scene_and_jun_s_first_job(tmp_path):
    # Playthrough 2026-11-07: a new player joined to an empty feed and no goal.
    from server.narration import open_scene
    session = _session_with_character()
    session.characters["p1"].lifepath = "streetkid"
    sent = []
    client = _segments_client([[{"speaker": "narrator", "text": "Rain hammers the tin awning over the noodle stall."}]], sent)
    await open_scene(session, client, JSONFileSessionStore(tmp_path), _UnusedImageBackend(), FakeTTSBackend(), "p1")
    assert session.location == "Ikebe Low"
    assert "Rain hammers the tin awning over the noodle stall." in session.log
    assert "opening scene" in sent[0][-1]["content"]
    jun = session.phone["p1"]["threads"]["Jun Arakawa"]
    assert "Hachi" in jun[-1]["text"] and jun[-1]["deliver_at"] == session.phone["p1"]["turn"]
    assert any(line.startswith("[phone: Jun Arakawa: ") and "Hachi" in line for line in session.log)
    assert session.active_objectives == ["Pick up Jun's case from Hachi at Kuroshio Docks"]


async def test_joining_a_game_under_way_gets_no_opening(tmp_path):
    from server.narration import open_scene
    session = _session_with_character(); session.log = ["The bar is loud."]
    sent = []
    await open_scene(session, _segments_client([[{"speaker": "narrator", "text": "x"}]], sent),
                     JSONFileSessionStore(tmp_path), _UnusedImageBackend(), FakeTTSBackend(), "p1")
    assert sent == [] and session.active_objectives == []


async def test_child_stays_mama_satos_word_and_asterisks_go(tmp_path):
    session = _session_with_character()
    client = _segments_client([[{"speaker": "Hachi", "text": "Child, you've come at the right time. It still *wakes*."},
                                {"speaker": "Old Hara", "text": "You want a name, child? Pay first."},
                                {"speaker": "Mama Sato", "text": "Sit, child."}]], [])
    await handle_action(session, client, JSONFileSessionStore(tmp_path), _UnusedImageBackend(), FakeTTSBackend(),
                        "p1", {"type": "action", "text": "I wait."})
    assert "Hachi: You've come at the right time. It still wakes." in session.log
    assert "Old Hara: You want a name? Pay first." in session.log
    assert "Mama Sato: Sit, child." in session.log


_LIE = {"player_id": "p1", "attribute": "cool", "skill": "persuasion", "stakes": "normal", "reason": "the lie"}
_LEAKED = "You tell him Arakawa sent you. He buys it and steps aside."


async def test_a_set_up_that_shows_the_outcome_is_redone_once(tmp_path):
    # Playthrough 2026-11-07: the lie was believed in the set-up, before the roll.
    session = _session_with_character()
    seen = []
    client = _scripted_client([_say(_LEAKED, "request_roll", _LIE), _say("You tell him Arakawa sent you, and wait.", "request_roll", _LIE)],
                              judge_answers=[{"risky_quote": "I lie", "risky": True, "skill": "persuasion"},
                                             {"evidence": "He buys it", "result": "succeeded"},
                                             {"evidence": "", "result": "not_shown"}], seen=seen)
    await _call(session, client, "p1", {"text": "I lie to the guard."}, tmp_path, tts_backend=FakeTTSBackend())
    assert "You tell him Arakawa sent you, and wait." in session.log and _LEAKED not in session.log
    assert "He buys it" in seen[1][-1]["content"] and "p1" in session.pending_rolls


async def test_a_second_leak_is_cut_at_the_outcome(tmp_path):
    session = _session_with_character()
    client = _scripted_client([_say(_LEAKED, "request_roll", _LIE)],
                              judge_answers=[{"risky_quote": "I lie", "risky": True, "skill": "persuasion"},
                                             {"evidence": "He buys it", "result": "succeeded"},
                                             {"evidence": "He buys it", "result": "succeeded"}])
    await _call(session, client, "p1", {"text": "I lie to the guard."}, tmp_path, tts_backend=FakeTTSBackend())
    assert "You tell him Arakawa sent you." in session.log and _LEAKED not in session.log
    assert '[set-up cut: "He buys it"]' in session.log and "p1" in session.pending_rolls


async def test_turns_without_a_roll_skip_the_outcome_check(tmp_path):
    session = _session_with_character()
    seen = []
    client = _scripted_client([_say("Mama Sato pours your tea.")], judge_answers=[_SAFE, {"human_moment_quote": "", "human_moment": "none"}], seen=seen)
    await _call(session, client, "p1", {"text": "I ask for tea."}, tmp_path, tts_backend=FakeTTSBackend())
    assert "Mama Sato pours your tea." in session.log


async def _no_assess(*args, **kwargs):
    raise AssertionError("a chip turn must not run the risk check")


def _chip(**kw):
    base = {"id": "c1", "text": "I talk the doorman down.", "skill": "persuasion", "attribute": "presence",
            "stakes": "high", "difficulty": "hard", "chance": 10}
    return base | kw


async def test_a_tagged_chip_holds_exactly_its_roll(tmp_path, monkeypatch):
    monkeypatch.setattr("server.narration.assess", _no_assess)  # assess swallows errors itself, so patch it out
    session = _session_with_character()
    session.suggestions["p1"] = [_chip()]
    other = {"player_id": "p1", "attribute": "body", "skill": "athletics", "stakes": "low", "reason": "shove"}
    # No judge list: the outcome check gets the default "none" answer, so nothing is cut.
    client = _scripted_client([_say("The doorman folds his arms.", "request_roll", other)])
    await _call(session, client, "p1", {"text": "anything", "chip": "c1"}, tmp_path, tts_backend=FakeTTSBackend())
    pending = session.pending_rolls["p1"]
    assert (pending["skill"], pending["attribute"], pending["difficulty"]) == ("persuasion", "presence", "hard")
    assert pending["reason"] == "I talk the doorman down."
    assert "p1: I talk the doorman down." in session.log
    assert "[action source: chip]" in session.log
    assert session.suggestions == {}


async def test_a_tagged_chip_rolls_even_when_the_narrator_asks_none(tmp_path):
    session = _session_with_character()
    session.suggestions["p1"] = [_chip()]
    client = _scripted_client([_say("The doorman looks you over.")])
    await _call(session, client, "p1", {"text": "x", "chip": "c1"}, tmp_path, tts_backend=FakeTTSBackend())
    assert session.pending_rolls["p1"]["skill"] == "persuasion"


async def test_a_tagged_chip_keeps_its_capped_difficulty(tmp_path):
    session = _session_with_character()
    session.recent_stakes = ["high", "high"]  # difficulty_for would cap a fresh "high" to normal
    session.suggestions["p1"] = [_chip()]
    client = _scripted_client([_say("The doorman looks you over.")])
    await _call(session, client, "p1", {"text": "x", "chip": "c1"}, tmp_path, tts_backend=FakeTTSBackend())
    assert session.pending_rolls["p1"]["difficulty"] == "hard"


async def test_a_plain_chip_never_rolls(tmp_path, monkeypatch):
    monkeypatch.setattr("server.narration.assess", _no_assess)
    session = _session_with_character()
    session.suggestions["p1"] = [_chip(id="c2", text="I look around.", skill=None, attribute=None, stakes=None,
                                       difficulty=None, chance=None)]
    roll = {"player_id": "p1", "attribute": "cool", "skill": "perception", "stakes": "normal", "reason": "look"}
    client = _scripted_client([_say("Neon hums.", "request_roll", roll)])
    await _call(session, client, "p1", {"text": "x", "chip": "c2"}, tmp_path, tts_backend=FakeTTSBackend())
    assert "p1" not in session.pending_rolls


async def test_a_stale_chip_is_refused(tmp_path):
    session = _session_with_character()
    client = _scripted_client([_say("unused")])
    with pytest.raises(ValueError, match="those options have expired"):
        await _call(session, client, "p1", {"text": "x", "chip": "gone"}, tmp_path, tts_backend=FakeTTSBackend())


async def test_a_typed_action_clears_chips_and_is_logged_as_typed(tmp_path):
    session = _session_with_character()
    session.suggestions["p1"] = [_chip()]
    client = _scripted_client([_say("The alley is quiet.")])
    await _call(session, client, "p1", {"text": "I wait."}, tmp_path, tts_backend=FakeTTSBackend())
    assert session.suggestions == {}
    assert "[action source: typed]" in session.log


async def test_refresh_makes_checked_chips_from_the_story():
    session = _session_with_character()
    session.log = ["p1: I sit down.", "[audio: x.wav]", "Mama Sato pours tea."]
    seen = []
    client = _scripted_client([_say("unused")], judge_answers=[{"plain": "I ask about the collector.", "risky": [
        {"text": "I talk her into a discount.", "skill": "persuasion", "attribute": "presence", "stakes": "low"},
    ]}])
    await refresh_suggestions(session, client, "p1")
    chips = session.suggestions["p1"]
    assert [c["text"] for c in chips] == ["I ask about the collector.", "I talk her into a discount."]
    assert chips[1]["difficulty"] == "easy"


async def test_refresh_makes_no_chips_while_a_roll_waits():
    session = _session_with_character()
    session.log = ["Mama Sato pours tea."]
    session.pending_rolls["p1"] = {"skill": "persuasion"}
    session.suggestions["p1"] = [{"id": "old", "text": "I wait."}]
    await refresh_suggestions(session, _scripted_client([_say("unused")], judge_answers=[]), "p1")
    assert "p1" not in session.suggestions


async def test_a_failed_suggest_logs_and_shows_no_chips():
    session = _session_with_character()
    session.log = ["Mama Sato pours tea."]
    client = _scripted_client([_say("unused")], judge_answers=[])  # IndexError inside the judge
    await refresh_suggestions(session, client, "p1")
    assert "p1" not in session.suggestions
    assert any(line.startswith("[chips error:") for line in session.log)


async def test_a_plain_chip_cannot_roll_even_on_the_opening_redo(tmp_path, monkeypatch):
    monkeypatch.setattr("server.narration.assess", _no_assess)
    session = _session_with_character()
    session.log += ["p1: I wait.", "Neon hums over the stalls."]
    session.suggestions["p1"] = [_chip(id="c2", text="I look around.", skill=None, attribute=None, stakes=None,
                                       difficulty=None, chance=None)]
    roll = {"player_id": "p1", "attribute": "cool", "skill": "perception", "stakes": "normal", "reason": "look"}
    client = _scripted_client([_say("Neon hums over the stalls."), _say("Rain needles the tarp.", "request_roll", roll)])
    await _call(session, client, "p1", {"text": "x", "chip": "c2"}, tmp_path, tts_backend=FakeTTSBackend())
    assert "p1" not in session.pending_rolls


async def test_a_tool_call_spoken_as_a_line_never_reaches_the_story(tmp_path):
    # Soak 2026-11-18 turn 25: the narrator "said" its own tool call: "request_roll: request_roll (melee, normal stakes)".
    session = _session_with_character()
    client = _scripted_client([{"narration": [
        {"speaker": "narrator", "text": "The man bumps into you."},
        {"speaker": "request_roll", "text": "request_roll (melee, normal stakes)"},
        {"speaker": "narrator", "text": "update_world: location Ikebe Low"},
    ], "tool_call": {"tool": None}}])
    await _call(session, client, "p1", {"text": "I wait."}, tmp_path, tts_backend=FakeTTSBackend())
    assert "The man bumps into you." in session.log
    assert not any("request_roll" in line or "update_world" in line for line in session.log if not line.startswith("["))


def test_one_player_is_you_and_a_crew_is_named():
    # CPU soak 2026-11-18: the narration switched between "Rin" and "you" with no rule either way.
    from server.narration import _build_messages
    session = Session(session_id="s")
    session.characters["p1"] = CharacterSheet(player_id="p1", name="Rin", role="netrunner", lifepath="streetkid")
    solo = _build_messages(session, "I wait.", num_ctx=8192)[0]["content"]
    assert 'call Rin "you"' in solo
    session.characters["p2"] = CharacterSheet(player_id="p2", name="Kai", role="solo", lifepath="nomad")
    crew = _build_messages(session, "I wait.", num_ctx=8192)[0]["content"]
    assert "by name (Rin, Kai)" in crew and 'call Rin "you"' not in crew


def test_a_sentence_reusing_a_recent_sensory_phrase_is_cut():
    # 8-turn replay 2026-11-19: "the scent of soy sauce" and "the hum of the city" turn after turn.
    from narrator.client import NarrationSegment
    from server.narration import _drop_repeated_senses
    session = Session(session_id="s")
    session.characters["rin"] = CharacterSheet(player_id="rin", name="Rin", role="netrunner", lifepath="streetkid")
    session.log += ["rin: I sit down.", "The scent of soy sauce hangs over the counter.", "Mama Sato: Eat."]

    class R:
        narration = [NarrationSegment(speaker="narrator", text="Rain taps the glass. The scent of soy sauce drifts by."),
                     NarrationSegment(speaker="Mama Sato", text="The smell of soy is my secret.")]

    _drop_repeated_senses(R, session)
    assert [s.text for s in R.narration] == ["Rain taps the glass.", "The smell of soy is my secret."]
    R.narration = [NarrationSegment(speaker="narrator", text="The scent of soy sauce again.")]
    _drop_repeated_senses(R, session)
    assert R.narration[0].text == "The scent of soy sauce again."  # never an empty turn


def test_cutting_a_repeated_opening_never_empties_the_turn():
    # Soak 2026-11-19 turn 2 came back with no story at all.
    from narrator.client import NarrationSegment
    from server.narration import _drop_opening

    class R:
        narration = [NarrationSegment(speaker="narrator", text="You step into the izakaya.")]

    _drop_opening(R)
    assert [s.text for s in R.narration] == ["You step into the izakaya."]


async def test_a_dropped_chip_is_logged():
    from server.narration import refresh_suggestions
    session = Session(session_id="s", log=["rin: I wait.", "Mama Sato wipes the counter."])
    session.characters["rin"] = CharacterSheet(player_id="rin", name="Rin", role="netrunner", lifepath="streetkid",
                                               skills={"hacking": 2})

    class Judge:
        async def judge(self, messages, schema):
            return {"plain": "I wait.", "risky": [
                {"text": "I hack the till.", "skill": "hacking", "attribute": "tech", "stakes": "normal"},
                {"text": "I ask Old Hara for help.", "skill": "persuasion", "attribute": "cool", "stakes": "normal"}]}

    await refresh_suggestions(session, Judge(), "rin")
    assert [c["text"] for c in session.suggestions["rin"]] == ["I wait.", "I hack the till."]
    assert session.log[-1] == "[chips dropped: I ask Old Hara for help. (persuasion)]"


def test_narrator_sentences_copied_from_a_recent_line_are_cut():
    # Cast probe 2026-11-20: "I wake up" opened with three sentences lifted from the middle of the sleep turn.
    from narrator.client import NarrationSegment
    from server.narration import _drop_repeated_lines
    session = Session(session_id="s")
    session.log += ["rin: I go home and sleep.",
                    "You slip into your room. The city hums outside, distant and muffled. You fall into your bed, "
                    "the sheets cool against your skin."]

    class R:
        narration = [NarrationSegment(speaker="narrator", text="The city hums outside, distant and muffled. You fall "
                                      "into your bed, the sheets cool against your skin. You sit up, rubbing your eyes."),
                     NarrationSegment(speaker="narrator", text="The news ticker flickers to life.")]

    _drop_repeated_lines(R, session)
    assert [s.text for s in R.narration] == ["You sit up, rubbing your eyes.", "The news ticker flickers to life."]
    R.narration = [NarrationSegment(speaker="narrator", text="The city hums outside, distant and muffled.")]
    _drop_repeated_lines(R, session)
    assert R.narration[0].text == "The city hums outside, distant and muffled."  # never an empty turn


def test_a_character_repeating_a_sentence_has_it_cut_whatever_the_apostrophe():
    # Soak 2026-11-21: Hoshikawa Rei said "You're not supposed to be here." three times in four turns.
    from narrator.client import NarrationSegment
    from server.narration import _drop_repeated_lines
    session = Session(session_id="s")
    session.log += ["rin: I step closer.", "Hoshikawa Rei: You're not supposed to be here at all. Leave now."]

    class R:
        narration = [NarrationSegment(speaker="Hoshikawa Rei",
                                      text="You’re not supposed to be here at all. But I like that you try.")]

    _drop_repeated_lines(R, session)
    assert [s.text for s in R.narration] == ["I like that you try."]



def test_a_line_from_long_ago_quoted_again_is_still_cut():
    # Soak 2026-11-22: Wataru's turn-11 line came back word for word 12-15 turns later, past the 40-line window.
    from narrator.client import NarrationSegment
    from server.narration import _drop_repeated_lines
    session = Session(session_id="s")
    session.log += ["rin: I tell him I paid.", "Wataru Ono: The ledger says otherwise. You've paid, yes. But the "
                    "records are not so easily erased."]
    session.log += [f"The rain keeps falling on street number {i}." for i in range(60)]

    class R:
        narration = [NarrationSegment(speaker="narrator", text="A message: 'You've paid, yes. But the records are not "
                                      "so easily erased.' The screen goes dark.")]

    _drop_repeated_lines(R, session)
    assert "erased" not in R.narration[0].text

async def test_update_world_moves_the_player_only_to_a_place_the_scene_names(tmp_path):
    # Soak 2026-11-21 turn 8: "I tell Mama Sato I was just looking for the bathroom" set the location to Ikebe Low,
    # taking Rin (and Mama Sato) out of the izakaya though nobody left.
    session = _session_with_character()
    session.location = "Mama Sato's izakaya"
    client = _fake_client("You slip past the counter toward the back.", tool="update_world",
                          tool_args={"location": "Ikebe Low"})
    await handle_action(session, client, JSONFileSessionStore(tmp_path), _UnusedImageBackend(), FakeTTSBackend(),
                        "p1", {"type": "action", "text": "I tell Mama Sato I was just looking for the bathroom."})
    assert session.location == "Mama Sato's izakaya"
    assert "[update_world: location Ikebe Low not in the scene, ignored]" in session.log
    client = _fake_client("You step out into the rain of Ikebe Low.", tool="update_world",
                          tool_args={"location": "Ikebe Low"})
    await handle_action(session, client, JSONFileSessionStore(tmp_path), _UnusedImageBackend(), FakeTTSBackend(),
                        "p1", {"type": "action", "text": "I leave."})
    assert session.location == "Ikebe Low"


def test_near_copies_are_cut_through_quotes_new_starts_and_within_one_reply():
    # Soak 2026-11-21 turns 27-33.
    from narrator.client import NarrationSegment
    from server.narration import _drop_repeated_lines
    session = Session(session_id="s")
    session.characters["rin"] = CharacterSheet(player_id="rin", name="Rin", role="netrunner", lifepath="streetkid")
    session.log += ["rin: I step back from the curtain and look for the light behind the noren curtain.",
                    "The curtain shimmers, and for a moment, you see a face—half-formed, shifting like smoke.",
                    "An auditor smiles. 'If you’re looking for answers, you’ll have to pay for them.'"]

    class R:
        narration = [NarrationSegment(speaker="narrator", text="The screen flickers, and for a moment, you see a "
                                      "face—half-formed, shifting like smoke. You look for the light behind the "
                                      "noren curtain again."),
                     NarrationSegment(speaker="Hoshikawa auditor", text="If you're looking for answers, you'll have "
                                      "to pay for them. The ledgers are never empty, and the city always collects."),
                     NarrationSegment(speaker="narrator", text="The ledgers are never empty, and the city always "
                                      "collects. Rain falls.")]

    _drop_repeated_lines(R, session)
    assert [s.text for s in R.narration] == [
        "You look for the light behind the noren curtain again.",  # the player's own words may come back
        "The ledgers are never empty, and the city always collects.", "Rain falls."]


def test_the_prompt_carries_this_turns_voices():
    from server.narration import _build_messages
    session = _session_with_character()
    session.location, session.cast_location, session.present = "Mama Sato's izakaya", "Mama Sato's izakaya", ["Mama Sato"]
    prompt = _build_messages(session, "I sit down.", num_ctx=8192)[0]["content"]
    present = prompt.index("Present: Mama Sato.")
    voices_at = prompt.index("Voices this turn (how they sound; never repeat these lines word for word):\n- Mama Sato will ")
    assert present < voices_at


def test_a_copied_sample_line_is_cut_and_logged():
    from narrator.client import NarrationSegment
    from server.narration import _drop_repeated_lines
    session = Session(session_id="s", voice_lines=["I don't take payment plans. I've seen where payment plans go."])

    class R:
        narration = [NarrationSegment(speaker="Old Hara",
                                      text="I don't take payment plans. I've seen where payment plans go. Sit down.")]

    _drop_repeated_lines(R, session)
    assert [s.text for s in R.narration] == ["Sit down."]
    assert any(line.startswith("[sample line cut: ") for line in session.log)
    R.narration = [NarrationSegment(speaker="Old Hara", text="I don't take payment plans. I've seen where payment plans go.")]
    _drop_repeated_lines(R, session)
    assert R.narration[0].text.startswith("I don't take payment plans.")  # never an empty turn


def test_a_whole_line_of_short_sentences_repeated_later_is_cut():
    # Soak 2026-11-22: "Records go missing. Old paper, damp walls. Terrible shame." came back 13 turns later; no
    # sentence is long enough for the 8-word check, so the whole line is matched.
    from narrator.client import NarrationSegment
    from server.narration import _drop_repeated_lines
    session = Session(session_id="s")
    session.log += ["rin: I climb.", "Wataru Ono: Records go missing. Old paper, damp walls. Terrible shame."]
    session.log += [f"Line {n} of filler prose." for n in range(60)]
    class R: pass
    r = R(); r.narration = [NarrationSegment(speaker="narrator", text="The terminal dies."),
                            NarrationSegment(speaker="Wataru Ono", text="Records go missing. Old paper, damp walls. Terrible shame.")]
    assert _drop_repeated_lines(r, session) is False
    assert [s.text for s in r.narration] == ["The terminal dies."]


async def test_a_reply_that_only_repeats_is_redone_once(tmp_path):
    # Soak 2026-11-22 turn 33: the roll's whole outcome was Wataru's line from turn 30, kept as "better than empty".
    session = _session_with_character()
    line = "You think you're tracing a trail, but you're just another name in the ledger."
    session.log += ["p1: I trace the data.", f"Wataru Ono: {line}"]
    sent = []
    client = _segments_client([[{"speaker": "Wataru Ono", "text": line}],
                               [{"speaker": "narrator", "text": "The terminal goes dark under your hand."}]], sent)
    await handle_action(session, client, JSONFileSessionStore(tmp_path), _UnusedImageBackend(), FakeTTSBackend(),
                        "p1", {"type": "action", "text": "I follow the pulse."})
    assert len(sent) == 2 and "repeated earlier lines" in sent[1][-1]["content"]
    assert "The terminal goes dark under your hand." in session.log and "[repeat redo]" in session.log
    assert session.log.count(f"Wataru Ono: {line}") == 1


async def test_when_the_redo_repeats_too_only_one_sentence_of_the_stale_reply_stays(tmp_path):
    # Soak 2026-11-22 turn 26: reply and redo both copied turns 24-25, and the whole three-line reply was kept.
    session = _session_with_character()
    a = "The man's blade slips free, and he draws it with a flick of his wrist. He is not backing down."
    b = "He steps closer, the blade catching the flicker of the shrine's lanterns tonight."
    session.log += ["p1: I punch him.", a, b]
    sent = []
    client = _segments_client([[{"speaker": "narrator", "text": a}, {"speaker": "narrator", "text": b}],
                               [{"speaker": "narrator", "text": b}]], sent)
    await handle_action(session, client, JSONFileSessionStore(tmp_path), _UnusedImageBackend(), FakeTTSBackend(),
                        "p1", {"type": "action", "text": "I help him up."})
    after = session.log[session.log.index("[repeat redo]") + 1:]
    prose = [l for l in after if not l.startswith(("[", "p1: "))]
    assert len(prose) == 1 and prose[0] in (b, "The man's blade slips free, and he draws it with a flick of his wrist.")


def test_engine_notes_do_not_push_story_lines_out_of_the_repeat_window():
    # Soak 2026-11-22 turn 25: Mama Sato's turn-7 line came back word for word; 18 turns of [notes] filled the window.
    from narrator.client import NarrationSegment
    from server.narration import _drop_repeated_lines
    session = Session(session_id="s")
    line = "Child, you've made your choice. The Kuze-gumi will come for you. Or you can run, and I'll call them now."
    session.log += ["rin: I steal.", f"Mama Sato: {line}"]
    session.log += [l for n in range(100) for l in (f"Line {n} of filler prose.", f"[referee: note {n}]")]
    class R: pass
    r = R(); r.narration = [NarrationSegment(speaker="narrator", text="The punch lands clean."),
                            NarrationSegment(speaker="Mama Sato", text=line)]
    assert _drop_repeated_lines(r, session) is False
    assert [s.text for s in r.narration] == ["The punch lands clean."]


def test_a_copied_sample_line_is_remembered_so_it_is_not_shown_again():
    from narrator.client import NarrationSegment
    from server.narration import _drop_repeated_lines
    line = "Sit. Eat the eel while it's hot, child. Questions taste better on a full stomach."
    session = Session(session_id="s", voice_lines=[line, "A rumor costs a favor."])

    class R:
        narration = [NarrationSegment(speaker="Mama Sato", text="Eat the eel while it's hot, child. Then we talk.")]

    _drop_repeated_lines(R, session)
    assert session.copied_lines == [line]


def test_a_reply_that_is_only_the_copied_sample_is_remembered_too():
    from narrator.client import NarrationSegment
    from server.narration import _drop_repeated_lines
    line = "Sit. Eat the eel while it's hot, child. Questions taste better on a full stomach."
    session = Session(session_id="s", voice_lines=[line])

    class R:
        narration = [NarrationSegment(speaker="Mama Sato", text=line)]

    assert _drop_repeated_lines(R, session) is True
    assert session.copied_lines == [line]


async def test_a_wait_across_daybreak_logs_its_clock_line_after_the_action(tmp_path):
    # Review 2026-11-24: clock.wait ran before the actor line was logged, so the recap filed "I wait until evening"
    # under the next night.
    from narrator import recap
    session = _session_with_character()
    session.stretch = 4  # first train, the night's last stretch
    client = _scripted_client([_say("You wait out the dawn in a doorway.")], judge_answers=[])
    await _call(session, client, "p1", {"text": "I wait until evening."}, tmp_path, tts_backend=FakeTTSBackend())
    assert session.night == 2
    act = next(i for i, l in enumerate(session.log) if l.startswith("p1: "))
    clock_at = next(i for i, l in enumerate(session.log) if l.startswith("[clock: night 2"))
    assert act < clock_at and [t["night"] for t in recap.turns(session)] == [1]


def test_a_tag_of_short_sentences_repeated_inside_a_new_line_is_cut():
    # Soak 2026-11-24 (19): Mama Sato ended six lines with "Sit. Eat. Then we'll talk." Each sentence is under 5 words
    # and the lines around it were new, so neither the sentence nor the whole-line check saw it.
    from narrator.client import NarrationSegment
    from server.narration import _drop_repeated_lines
    session = Session(session_id="s")
    session.log += ["rin: I sit.", "Mama Sato: Child, you look like you've been running. Sit. Eat. Then we’ll talk."]

    class R:
        narration = [NarrationSegment(speaker="Mama Sato",
                                      text="You're looking for trouble, child. Trouble has a price. Sit. Eat. Then we'll talk.")]

    assert _drop_repeated_lines(R, session) is False
    assert [s.text for s in R.narration] == ["You're looking for trouble, child. Trouble has a price."]


def test_a_short_sentence_tag_copied_from_a_voice_sample_is_cut_and_retired():
    # Review: a sample tag goes even on first use, and is recorded so narrator/voices.py stops showing it.
    from narrator.client import NarrationSegment
    from server.narration import _drop_repeated_lines
    session = Session(session_id="s")
    session.log += ["rin: I sit."]
    session.voice_lines = ["Sit. Eat. Then we'll talk."]

    class R:
        narration = [NarrationSegment(speaker="Mama Sato", text="You look tired, child. Sit. Eat. Then we'll talk.")]

    assert _drop_repeated_lines(R, session) is False
    assert [s.text for s in R.narration] == ["You look tired, child."]
    assert session.copied_lines == ["Sit. Eat. Then we'll talk."]


async def test_a_question_nobody_answered_is_redone_once(tmp_path):
    # Live check 2026-12-28: "Who was at this crane tonight?" and Hachi only held her map.
    for present, calls in ((["Hachi"], 2), ([], 1)):
        session = _session_with_character()
        session.present = list(present)
        sent = []
        client = _segments_client([[{"speaker": "narrator", "text": "Hachi stands at the edge, her map in one hand."}],
                                   [{"speaker": "Hachi", "text": "A man with a burned hand. He left by the depot."}]], sent)
        await handle_action(session, client, JSONFileSessionStore(tmp_path), _UnusedImageBackend(), FakeTTSBackend(),
                            "p1", {"type": "action", "text": 'I ask Hachi: "Who was at this crane tonight?"'})
        assert len(sent) == calls, present
        assert ("Hachi: A man with a burned hand. He left by the depot." in session.log) is (calls == 2)


async def test_when_the_storyteller_dodges_the_witness_still_says_what_she_saw(tmp_path):
    session = _session_with_character()
    session.location, session.present, session.events_used = "Kuroshio Docks", ["Hachi"], {"crane-jam": 1}
    sent = []
    client = _segments_client([[{"speaker": "Hachi", "text": "The signal is not a person. It is a place."}]] * 2, sent)
    await handle_action(session, client, JSONFileSessionStore(tmp_path), _UnusedImageBackend(), FakeTTSBackend(),
                        "p1", {"type": "action", "text": 'I ask Hachi: "Who was at the crane tonight?"'})
    assert "Teppei" in sent[0][-1]["content"]
    assert any(line.startswith("Hachi: ") and "Teppei" in line for line in session.log) and session.clues == {"crane-jam": ["Hachi"]}


def test_a_question_said_back_is_not_an_answer():
    from types import SimpleNamespace

    from server.narration import _drop_echo, _tidy

    def say(text, speaker="Mama Sato", mood="smile"):
        return SimpleNamespace(speaker=speaker, text=text, mood=mood)
    r = SimpleNamespace(narration=[say("Rain falls.", "narrator", None), say("Smile, child. What is good tonight? Always.")])
    _tidy(r)
    assert r.narration[1].text == "What is good tonight? Always."
    r.narration[1].text = "What is good tonight? Always."
    _drop_echo(r, 'I ask Mama Sato: "What is good tonight?"')
    assert [s.speaker for s in r.narration] == ["narrator"]
    r = SimpleNamespace(narration=[say("What are you cooking? Oden, and it is nearly done.")])
    _drop_echo(r, 'I ask: "What are you cooking?"')
    assert r.narration[0].text == "Oden, and it is nearly done."
    r = SimpleNamespace(narration=[say("Rain.", "narrator", None), say("My nephew?")])
    _drop_echo(r, 'I ask: "How is your nephew?"')
    assert len(r.narration) == 1
    r = SimpleNamespace(narration=[say("Smile, or they will think you owe them.", mood="neutral")])
    _tidy(r)
    assert r.narration[0].text.startswith("Smile, or")


async def test_someone_asked_answers_even_when_the_storyteller_forgets(tmp_path):
    session = _session_with_character()
    session.location, session.present = "Mama Sato's izakaya", ["Mama Sato"]
    client = _segments_client([[{"speaker": "narrator", "text": "The rain taps on the roof."}]] * 2, [])
    real = client.judge

    async def judge(messages, schema):
        if "answer" in schema["properties"]:
            return {"answer": "He's safe, child. Now eat."}
        return await real(messages, schema)

    client.judge = judge
    await handle_action(session, client, JSONFileSessionStore(tmp_path), _UnusedImageBackend(), FakeTTSBackend(),
                        "p1", {"type": "action", "text": 'I ask Mama Sato: "How is your nephew?"'})
    assert "Mama Sato: He's safe, child. Now eat." in session.log and "[answer redo]" not in session.log


async def test_going_home_ends_the_last_scene(tmp_path):
    session = _session_with_character()
    session.location, session.present = "Hachi's pier", ["Hachi"]
    client = _scripted_client([_say("You shut the door of your room.")])
    await _call(session, client, "p1", {"text": "I go home and sleep."}, tmp_path, tts_backend=FakeTTSBackend())
    assert session.present == []  # alone in their own room, whoever the story thought of
    from narrator.movement import HOMES
    assert session.location == HOMES[session.characters["p1"].lifepath] and "Hachi" not in session.present


async def test_a_cut_off_redo_keeps_the_first_reply():
    class Cut:
        async def respond(self, messages):
            raise ValueError("model returned invalid structured output")
    from server.narration import _again
    assert await _again(Cut(), [], "first") == "first"
