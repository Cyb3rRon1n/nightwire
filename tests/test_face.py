import base64
import io

import pytest
from PIL import Image, ImageStat

from narrator import face
from narrator.comfyui_backend import PHOTO_STRENGTH, _BLANK, ComfyUIBackend
from tests.test_comfyui_backend import _FakeComfyClient, _FakeResponse, _no_sleep

RUTH = {"people": "one", "sex": "woman", "age": "40s", "skin": "pale", "hair_colour": "red", "hair_style": "long curly",
        "facial_hair": "none", "eye_colour": "green", "glasses": "round gold", "marks": "freckles"}
OMAR = {"people": "one", "sex": "man", "age": "50s", "skin": "dark brown", "hair_colour": "none", "hair_style": "bald",
        "facial_hair": "gray and black beard/mustache", "eye_colour": "brown", "glasses": "none", "marks": "none"}
_BUF = io.BytesIO()
Image.effect_noise((900, 1200), 90).convert("RGB").save(_BUF, "JPEG")
PHOTO = "data:image/jpeg;base64," + base64.b64encode(_BUF.getvalue()).decode()


class _Eyes:
    def __init__(self, answer):
        self.answer = answer

    async def look(self, image, question, schema):
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


def test_the_face_becomes_tags():
    ruth, omar = face.tags(RUTH), face.tags(OMAR)
    assert ruth[0] == "1girl" and {"copper orange hair", "(curly hair:1.2)", "(gold-framed eyewear:1.2)", "green eyes", "glasses", "round eyewear", "(freckles:1.2)"} <= set(ruth)
    assert omar[0] == "1boy" and "(bald:1.2)" in omar and any("dark-skinned male" in t for t in omar)
    assert any("grey beard" in t for t in omar) and any("wrinkled" in t for t in omar)
    assert not any("none" in t or "glasses" in t for t in omar)
    assert face.tags(RUTH, "masculine")[0] == "1boy"  # the player's own choice wins


def test_no_tattoos():
    assert "tattoo" not in str(face.tags({**RUTH, "marks": "neck tattoo"}))


def test_the_vision_model_cannot_smuggle_prompt_syntax():
    out = ", ".join(face.tags({**RUTH, "marks": "scar:9), (nude:2"}))
    assert ":9" not in out and "(nude" not in out


@pytest.mark.parametrize("answer, words", [
    ({**RUTH, "people": "nobody"}, "no clear face"), ({**RUTH, "people": "several"}, "more than one person"),
    ({**RUTH, "age": "child"}, "adults only"), ({**RUTH, "age": "teenager"}, "adults only"),
    ({}, "no clear face"), (OSError("down"), "couldn't read")])
async def test_an_unusable_photo_is_said_out_loud(answer, words):
    with pytest.raises(face.PhotoError, match=words):
        await face.describe(_Eyes(answer), b"x")


class _Comfy(_FakeComfyClient):
    async def post(self, url, json=None, files=None, data=None):
        self.calls.append(("post", url, json or files))
        if url == "/upload/image":
            return _FakeResponse(json_data={"name": files["image"][0]})
        return _FakeResponse(json_data={"prompt_id": self.prompt_id})


async def test_the_portrait_starts_from_the_photo_and_the_photo_is_wiped():
    client = _Comfy()
    await ComfyUIBackend(client=client, sleep_fn=_no_sleep, profile="noobai").generate_portrait("a fixer", reference_photos=[PHOTO])
    uploads = [c[2]["image"] for c in client.calls if c[1] == "/upload/image"]
    assert [u[1] for u in uploads] == [face.flatten(_BUF.getvalue()), _BLANK] and uploads[0][0] == uploads[1][0]
    graph = next(c[2]["prompt"] for c in client.calls if c[1] == "/prompt")
    assert graph["70"]["inputs"]["image"] == uploads[0][0] and graph["3"]["inputs"]["denoise"] == PHOTO_STRENGTH
    Image.open(io.BytesIO(_BLANK)).load()


async def test_a_picture_maker_that_cannot_use_photos_says_so():
    with pytest.raises(ValueError, match="can't draw from a photo"):
        await ComfyUIBackend(client=_Comfy(), sleep_fn=_no_sleep).generate_portrait("a fixer", reference_photos=[PHOTO])


async def test_a_cut_off_reply_is_asked_for_again():
    from narrator.client import NarratorClient
    replies = ['{"narration": [', '{"narration": [{"speaker": "narrator", "text": "Rain."}], "tool_call": {"tool": null}}']

    async def chat(**kw):
        return {"message": {"content": replies.pop(0)}}
    assert (await NarratorClient(chat_fn=chat).respond([])).narration[0].text == "Rain."


def test_players_see_plain_errors():
    from server.app import _plain_error
    assert _plain_error(face.PhotoError("Use one with only you in it.")) == "Use one with only you in it."
    for e in (ValueError("model returned invalid structured output: x"), RuntimeError("CUDA out of memory")):
        assert "try again" in _plain_error(e)


async def test_a_refused_photo_is_not_an_alarm():
    from server.status import is_refusal
    for answer, refused in (({**RUTH, "people": "nobody"}, True), (OSError("down"), False)):
        with pytest.raises(face.PhotoError) as e:
            await face.describe(_Eyes(answer), b"x")
        assert is_refusal(e.value) is refused


def test_the_photo_is_smoothed_and_darkened_and_a_broken_one_is_refused():
    before, after = Image.open(_BUF).convert("L"), Image.open(io.BytesIO(face.flatten(_BUF.getvalue()))).convert("L")
    assert ImageStat.Stat(after).mean[0] < ImageStat.Stat(before).mean[0] - 20 and max(after.size) <= 1216
    assert ImageStat.Stat(after).stddev[0] < ImageStat.Stat(before).stddev[0] / 2
    with pytest.raises(face.PhotoError, match="couldn't be opened"):
        face.flatten(b"not a picture")


async def test_one_bad_answer_does_not_refuse_a_good_photo():
    class _Once:
        n = 0

        async def look(self, *a):
            self.n += 1
            if self.n == 1:
                raise ValueError("cut off")
            return RUTH
    assert "glasses" in await face.describe(_Once(), b"x")


async def test_portraits_use_the_house_style_when_it_is_installed():
    class _WithHouse(_Comfy):
        async def get(self, url, params=None):
            if url == "/object_info/LoraLoader":
                return _FakeResponse(json_data={"LoraLoader": {"input": {"required": {"lora_name": [["nw_house.safetensors"]]}}}})
            return await super().get(url, params)
    for client, there in ((_WithHouse(), True), (_Comfy(), False)):
        await ComfyUIBackend(client=client, sleep_fn=_no_sleep, profile="noobai").generate_portrait("a fixer")
        graph = next(c[2]["prompt"] for c in client.calls if c[1] == "/prompt")
        assert ("81" in graph) is there and (graph["21"]["inputs"]["model"] == ["81", 0]) is there


async def test_a_portrait_has_a_quiet_background():
    from narrator.image_prompt import PORTRAIT_STYLE, resolve

    class _Tagger:
        async def judge(self, messages, schema):
            return {"tags": ["leather jacket", "neon signs", "rainy street", "gold earring", "wet pavement"]}
    prompt, _, source = await resolve(_Tagger(), "portrait", "x")
    assert PORTRAIT_STYLE in prompt and "leather jacket, gold earring" in prompt and source == "tags"
    assert "neon" not in prompt and "pavement" not in prompt


def test_a_reply_that_ran_too_long_keeps_what_was_finished():
    from narrator.client import _finished_part
    got = _finished_part('{"narration": [{"speaker": "narrator", "text": "The lights go out."}, {"speaker": "Mr. Ueda", "text": "I am here. The silence stret')
    assert [(s.speaker, s.text) for s in got.narration] == [("narrator", "The lights go out."), ("Mr. Ueda", "I am here.")] and got.tool is None
    assert _finished_part('{"narration": [{"speaker": "narr') is None and _finished_part("sorry, no") is None


def test_the_sketch_is_told_only_what_the_photo_shows():
    # "the same glasses and facial hair" put glasses on everybody and stubble on a woman (invented faces, 2026-12-29).
    from narrator.face import sketch_prompt, tags
    base = {"people": "one", "age": "30s", "skin": "tan", "eye_colour": "brown", "marks": "none", "hair_colour": "dark brown"}
    her = tags({**base, "sex": "woman", "hair_style": "long, straight", "facial_hair": "none", "glasses": "none"})
    said = sketch_prompt("solo", seen=her)
    assert "straight" not in said and "warm tan skin" in said and not any(w in said for w in ("glasses", "beard", "stubble", "facial hair"))
    him = tags({**base, "sex": "man", "hair_style": "closely cropped buzz cut", "facial_hair": "stubble", "glasses": "round, black"})
    assert "buzz cut" in him and not {"closely hair", "cropped hair", "cut hair", "buzz hair"} & set(him)
    assert "glasses" in sketch_prompt("solo", seen=him) and "stubble" in sketch_prompt("solo", seen=him)
