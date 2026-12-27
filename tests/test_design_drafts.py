from narrator.designs import kuroshio_designs
from narrator.world import kuroshio


def test_all_36_drafts_load():
    designs = kuroshio_designs()
    assert len(designs) == 36  # 24 drafted from the world card + 9 kept 2026-12-02 + Ryo, Tomo, Asuka (2026-12-27)
    assert sum(d.kind == "character" for d in designs.values()) == 24


def test_character_sources_match_world_npcs():
    npc_names = {n.name for n in kuroshio().npcs}
    sources = {d.source.removeprefix("npc:") for d in kuroshio_designs().values() if d.kind == "character"}
    assert sources == npc_names


def test_district_sources_match_world_districts():
    districts = {d.name for d in kuroshio().districts}
    sources = {d.source.removeprefix("district:") for d in kuroshio_designs().values() if d.source.startswith("district:")}
    assert sources == districts


def test_drafts_follow_the_writing_rules():
    for d in kuroshio_designs().values():
        tags = [t.strip() for t in d.tags.split(",")]
        assert 12 <= len(tags) <= 25, d.name
        assert any(n.split(" ", 1)[1].startswith(("draft", "PROPOSAL")) for n in d.notes), d.name  # owner notes may come first
        if d.kind == "location":
            assert d.alt_tags and 3 <= len(d.props) <= 5, d.name
            assert "scenery" not in d.tags, d.name
        if "mechanical left arm" in d.tags or "mechanical right arm" in d.tags:
            assert "two mechanical arms" in d.negative, d.name
