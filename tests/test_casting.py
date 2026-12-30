import re

from narrator.speakers import _known, cast
from narrator.tts_backend import KokoroBackend, casting, said_right
from narrator.world import kuroshio


def test_everybody_in_the_city_has_a_voice_of_their_own():
    parts = casting()["characters"]
    assert set(parts) == {n.name for n in kuroshio().npcs}
    assert len({p["voice"] for p in parts.values()}) == len(parts)
    assert all(0.8 <= p["speed"] <= 1.2 for p in parts.values())
    for name, sex in _known().items():
        kinds = {v[1] for v in re.findall(r"[abj][fm]_\w+", parts[name]["voice"])}
        assert kinds == {sex[0]}, name


def test_a_first_name_finds_the_voice_and_a_stranger_has_none():
    assert cast("Jun") == casting()["characters"]["Jun Arakawa"] and cast("woman in kimono") == {}


def test_names_are_said_right():
    assert said_right("Go to Ikebe Low. Ikebe's ours.") == "Go to [Ikebe](/ikˈAbA/) Low. [Ikebe](/ikˈAbA/)'s ours."
    assert said_right("The Kuze-gumi, not Ideal.") == "The [Kuze-gumi](/kˈuzA ɡˈumi/), not Ideal."


async def test_a_line_comes_with_the_time_of_each_word(monkeypatch):
    import httpx
    seen = {}

    def answer(request):
        import json
        seen.update(json.loads(request.content), path=request.url.path)
        return httpx.Response(200, json={"audio": "UklGRg==", "timestamps": [
            {"word": "Rain", "start_time": 0.0123, "end_time": 0.4}, {"word": ".", "start_time": 0.4, "end_time": 0.5}]})
    real = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(answer)))
    audio, words = await KokoroBackend().perform("Rain.", "bm_lewis(2)+am_michael(1)", 0.86)
    assert audio == b"RIFF" and words == [["Rain", 0.01, 0.4]]
    assert seen["path"] == "/dev/captioned_speech" and seen["speed"] == 0.86 and seen["lang_code"] == "b" and seen["stream"] is False
