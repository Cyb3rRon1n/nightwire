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


def _fake_urlopen(seen, tags=(), aliases=()):
    class Resp:
        def __init__(self, body):
            self.body = body

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return json.dumps(self.body).encode()

    def fake(req, timeout=0):
        seen.append(req)
        return Resp(list(aliases) if "tag_aliases" in req.full_url else list(tags))

    return fake


def test_fetch_missing_uses_cache_and_no_personal_data(tmp_path, monkeypatch):
    cache = tmp_path / "counts.json"
    cache.write_text(json.dumps({"have it": 5}))
    seen = []
    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen(seen, tags=[{"name": "new_tag", "post_count": 42}]))
    monkeypatch.setattr(tc.time, "sleep", lambda s: None)
    tc.fetch_missing(["have it", "new tag", "gone tag", "in csv"], cache, {"in csv": 9})
    first = seen[0]
    assert "danbooru.donmai.us" in first.full_url and "tags.json" in first.full_url
    assert "have_it" not in first.full_url and "in_csv" not in first.full_url
    assert all(r.get_header("User-agent") == "nightwire-tag-check" for r in seen)
    data = json.loads(cache.read_text())
    assert data["have it"] == 5 and data["new tag"] == 42 and data["gone tag"] == 0 and "in csv" not in data


def test_alias_resolves_to_target_count(tmp_path, monkeypatch):
    cache = tmp_path / "counts.json"
    seen = []
    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen(
        seen, tags=[{"name": "tall_body", "post_count": 5000}],
        aliases=[{"antecedent_name": "old_name", "consequent_name": "tall_body"}]))
    monkeypatch.setattr(tc.time, "sleep", lambda s: None)
    tc.fetch_missing(["old name"], cache)
    assert any("tag_aliases.json" in r.full_url for r in seen)
    assert tc.load_aliases(cache) == {"old name": "tall body"}
    counts = tc.load_counts(tmp_path / "none.csv", cache)
    assert tc.verdict("old name", counts) == "ok"


def test_zero_from_cache_does_not_override_csv(tmp_path):
    csv_path = tmp_path / "t.csv"
    csv_path.write_text("tag_id,name,category,count\n1,silver_hair,0,5000\n")
    cache = tmp_path / "counts.json"
    cache.write_text(json.dumps({"silver hair": 0}))
    assert tc.load_counts(csv_path, cache)["silver hair"] == 5000


def test_no_suggestions_for_body_colours():
    assert tc.suggest("silver hair", {"red hair": 9000, "pink hair": 9000}) == []


def test_aliased_tags_are_listed_even_when_ok(monkeypatch):
    monkeypatch.setattr(tc, "creator_tags", lambda: ["old name", "plain"])
    counts = {"old name": 5000, "plain": 5000}
    report = tc.creator_report(counts, {"old name": "new name"})
    assert "| old name | 5000 | ok | use new name |" in report and "plain" not in report.split("tag | count")[1]
