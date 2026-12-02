import json
import urllib.request

from tools import tag_check as tc


def test_normalise():
    assert tc.normalise("(magenta necktie:1.4)") == "magenta necktie"
    assert tc.normalise("black_boots ") == "black boots"


def test_thresholds():
    counts = {"pink necktie": 5800, "led trim": 40, "magenta necktie": 0}
    assert tc.verdict("pink necktie", counts) == "ok"
    assert tc.verdict("led trim", counts) == "test"
    assert tc.verdict("magenta necktie", counts) == "reject"
    assert tc.verdict("never seen", counts) == "unknown"


def test_suggest_swaps_colour_only():
    counts = {"pink necktie": 5800, "purple necktie": 6504, "red necktie": 9000, "pink shirt": 1}
    assert tc.suggest("magenta necktie", counts) == [("red necktie", 9000), ("purple necktie", 6504), ("pink necktie", 5800)]


def test_csv_and_cache_merge(tmp_path):
    csv_path = tmp_path / "selected_tags.csv"
    csv_path.write_text("tag_id,name,category,count\n1,black_boots,0,100\n2,red_hair,0,5\n3,blue_eyes,0,7\n")
    cache = tmp_path / "counts.json"
    cache.write_text(json.dumps({"red hair": 999, "x y": 3}))
    counts = tc.load_counts(csv_path, cache)
    assert counts == {"black boots": 100, "red hair": 999, "blue eyes": 7, "x y": 3}


def test_fetch_missing_uses_cache_and_no_personal_data(tmp_path, monkeypatch):
    cache = tmp_path / "counts.json"
    cache.write_text(json.dumps({"have it": 5}))
    seen = []

    class Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return json.dumps([{"name": "new_tag", "post_count": 42}]).encode()

    def fake(req, timeout=0):
        seen.append(req)
        return Resp()

    monkeypatch.setattr(urllib.request, "urlopen", fake)
    monkeypatch.setattr(tc.time, "sleep", lambda s: None)
    tc.fetch_missing(["have it", "new tag", "gone tag"], cache)
    assert len(seen) == 1
    assert "danbooru.donmai.us" in seen[0].full_url
    assert "have_it" not in seen[0].full_url
    assert seen[0].get_header("User-agent") == "nightwire-tag-check"
    assert json.loads(cache.read_text()) == {"have it": 5, "new tag": 42, "gone tag": 0}
