import shutil

from narrator.world import _KUROSHIO_PATH, load_world
from tools.apply_npcs import append_npcs, kept_npcs
from tools.review.producers import npc_id

PROPOSED = '''[[npc]]
name = "Testa Example"
aliases = ["Testa"]
home = "Ikebe Low"
card = "Testa Example is a noodle runner in Ikebe Low. Wants: a stall. Voice: quick."
'''


def test_kept_proposals_join_the_world_once_and_rejected_ones_do_not(tmp_path):
    world = tmp_path / "kuroshio.toml"
    shutil.copy(_KUROSHIO_PATH, world)
    proposed = tmp_path / "proposed.toml"
    proposed.write_text(PROPOSED + PROPOSED.replace("Testa", "Other"))
    keep = {npc_id("Testa Example", "Testa Example is a noodle runner in Ikebe Low. Wants: a stall. Voice: quick."): {"verdict": "keep"}}
    entries = kept_npcs(proposed, keep)
    assert [e["name"] for e in entries] == ["Testa Example"]
    assert append_npcs(world, entries) == ["Testa Example"]
    w = load_world(world)
    assert any(n.name == "Testa Example" and n.home == "Ikebe Low" and n.aliases == ("Testa",) for n in w.npcs)
    assert append_npcs(world, entries) == []  # already there


def test_a_kept_cast_design_becomes_an_npc_design(tmp_path):
    from tools.apply_npcs import mark_designs_npc
    (tmp_path / "testa-example.toml").write_text('name = "Testa Example"\nsource = "new:Testa Example"\nkind = "character"\n')
    (tmp_path / "other.toml").write_text('name = "Other"\nsource = "new:Other"\n')
    assert mark_designs_npc(tmp_path, ["Testa Example"]) == ["testa-example.toml"]
    assert 'source = "npc:Testa Example"' in (tmp_path / "testa-example.toml").read_text()
    assert 'source = "new:Other"' in (tmp_path / "other.toml").read_text()
    assert mark_designs_npc(tmp_path, ["Testa Example"]) == []
