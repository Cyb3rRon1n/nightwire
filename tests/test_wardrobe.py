import pytest

from narrator import wardrobe as w
from ruleset.lifepaths import LIFEPATHS
from ruleset.roles import ROLES
from tools import character_answers as ca

TINY = """
[palettes.p]
colours = ["black", "grey"]
accent = "red"
[role_pieces]
solo = "vest"
[wear.torn]
tags = "torn clothes"
[items.hat]
slot = "head"
tags = "{colour} cap"
styles = ["corpo"]
test = "pass"
[items.shirt]
slot = "top"
tags = "{colour} shirt"
styles = ["corpo"]
test = "pass"
[items.pants]
slot = "bottom"
tags = "{colour} pants"
styles = ["corpo"]
test = "pass"
[items.suit]
slot = "onepiece"
tags = "black suit"
styles = ["corpo"]
test = "pass"
[items.vest]
slot = "accessory"
tags = "{colour} vest"
styles = ["corpo"]
test = "pass"
[items.scarf]
slot = "accessory"
tags = "{colour} scarf"
styles = ["corpo"]
[looks.a]
lifepath = "corpo"
palette = "p"
[looks.a.slots]
head = "hat"
top = "shirt"
bottom = "pants"
"""


def tiny(tmp_path, extra=""):
    f = tmp_path / "w.toml"
    f.write_text(TINY + extra)
    return w.load_catalog(f)


def test_shipped_catalog_loads_and_is_sized():
    cat = w.load_catalog()
    assert len(cat.items) >= 40
    assert len(cat.looks) == 8
    assert all(sum(lk.lifepath == lp for lk in cat.looks.values()) == 2 for lp in LIFEPATHS)
    assert set(cat.role_pieces) == set(ROLES)
    for p in cat.palettes.values():
        assert 2 <= len(p.colours) <= 3 and all(c in w.COLOURS for c in [*p.colours, p.accent])


@pytest.mark.parametrize("extra, name", [
    ('[items.x]\nslot = "cape"\ntags = "cape"\nstyles = ["corpo"]\n', "x"),
    ('[items.x]\nslot = "head"\ntags = "cap"\nstyles = ["pirate"]\n', "x"),
    ('[items.x]\nslot = "head"\ntags = "cap"\nstyles = ["corpo"]\ntest = "maybe"\n', "x"),
    ('[items.x]\nslot = "top"\ntags = "revealing clothes"\nstyles = ["corpo"]\n', "x"),
    ('[wear.rag]\ntags = "tattered clothes"\n', "rag"),
    ('[looks.b]\nlifepath = "corpo"\npalette = "p"\n[looks.b.slots]\nhead = "ghost"\n', "ghost"),
])
def test_validation_rejects(tmp_path, extra, name):
    with pytest.raises(ValueError, match=name):
        tiny(tmp_path, extra)


def test_onepiece_blocks_top_and_bottom(tmp_path):
    cat = tiny(tmp_path)
    assert w.look_tags(cat, "a", "p", None) == "black cap, grey shirt, black pants"
    assert w.look_tags(cat, "a", "p", None, {"onepiece": "suit"}) == "black cap, black suit"


def test_role_piece_gets_accent(tmp_path):
    cat = tiny(tmp_path)
    assert w.look_tags(cat, "a", "p", "solo").endswith(", red vest")
    assert "vest" not in w.look_tags(cat, "a", "p", None)


def test_only_pass_items_are_offered(tmp_path):
    cat = tiny(tmp_path, '[looks.b]\nlifepath = "corpo"\npalette = "p"\n[looks.b.slots]\nhead = "hat"\naccessory1 = "scarf"\n')
    assert [lk.id for lk in w.ready_looks(cat, "corpo")] == ["a"]
    assert [i.id for i in w.swap_choices(cat, "corpo", "accessory1")] == ["vest"]
    assert w.swap_choices(cat, "nomad", "head") == []


def test_tags_pass_the_creator_screening():
    for tag in w.catalog_tags(w.load_catalog()):
        assert ca.clean_text(tag, "catalog") == tag
        ca._check_revealing(tag, "catalog")


def test_env_override(tmp_path, monkeypatch):
    f = tmp_path / "w.toml"
    f.write_text(TINY)
    monkeypatch.setenv("NIGHTWIRE_WARDROBE", str(f))
    assert set(w.load_catalog().items) == {"hat", "shirt", "pants", "suit", "vest", "scarf"}


def test_bad_tag_checks_every_part_of_a_list():
    assert w._bad_tag("torn clothes, tattered clothes") and w._bad_tag("cap, lingerie")
    assert not w._bad_tag("torn clothes, black cap")


def test_looks_need_only_their_own_items(tmp_path):
    cat = tiny(tmp_path)   # the solo piece (vest) passes but no other role has a piece: the look is still ready
    assert [lk.id for lk in w.ready_looks(cat, "corpo")] == ["a"]
