import json

from narrator.world import load_world
from tools.apply_lore import append_lore, kept_lore
from tools.review.producers import lore_id

WORLD = 'primer = "A test city."\n\n[[district]]\nname = "Ikebe Low"\naliases = []\ncard = "Old alleys."\n'


def _sessions(tmp_path):
    folder = tmp_path / "sessions"
    folder.mkdir(exist_ok=True)
    facts = [{"turn": 2, "name": "Blue Kettle", "fact": 'a noodle cart, "open late"', "source_line": ""},
             {"turn": 4, "name": "Red Gate", "fact": "a gang", "source_line": ""}]
    (folder / "a.json").write_text(json.dumps({"session_id": "a", "proposed_facts": facts}))
    return folder


def test_only_kept_lore_is_appended_and_the_world_still_loads(tmp_path):
    world = tmp_path / "w.toml"
    world.write_text(WORLD)
    verdicts = {lore_id("Blue Kettle", 'a noodle cart, "open late"'): {"verdict": "keep"},
                lore_id("Red Gate", "a gang"): {"verdict": "reject"}}

    added = append_lore(world, kept_lore(_sessions(tmp_path), verdicts))

    assert added == ["Blue Kettle"]
    (entry,) = load_world(world).lore
    assert entry.card == 'Blue Kettle: a noodle cart, "open late"'
    assert 'source = "play"' in world.read_text()


def test_lore_already_in_the_file_is_not_added_twice(tmp_path):
    world = tmp_path / "w.toml"
    world.write_text(WORLD)
    verdicts = {lore_id("Blue Kettle", 'a noodle cart, "open late"'): {"verdict": "keep"}}
    append_lore(world, kept_lore(_sessions(tmp_path), verdicts))

    assert append_lore(world, kept_lore(_sessions(tmp_path), verdicts)) == []
