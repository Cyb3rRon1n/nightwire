import io

from PIL import Image, ImageDraw

from narrator.design_sheets import AI_EXPRESSIONS, EXPRESSIONS, expression_grid
from tools.export_character_art import FACE, MOODS, export, faces


def _grid(labels, size=200):
    """An expression sheet whose panel i is filled with grey level 40*i, so each crop can be told apart."""
    panels = []
    for i, label in enumerate(labels):
        im = Image.new("RGB", (size, size), (40 * i,) * 3)
        out = io.BytesIO()
        im.save(out, "PNG")
        panels.append((label, out.getvalue()))
    return expression_grid(panels)


def _level(jpg: bytes) -> int:
    im = Image.open(io.BytesIO(jpg)).convert("L")
    return im.getpixel((im.width // 2, im.height // 2))


def test_each_mood_is_cut_from_its_own_panel_without_the_label():
    out = faces(_grid([label for label, _ in EXPRESSIONS]), {})
    assert list(out) == list(MOODS)
    for i, mood in enumerate(MOODS):
        assert abs(_level(out[mood]) - 40 * i) < 6, mood
        im = Image.open(io.BytesIO(out[mood]))
        assert im.size == (FACE, FACE)
        assert max(im.convert("L").crop((0, 0, FACE // 3, FACE // 12)).getdata()) < 40 * i + 30  # no white label text


def test_an_android_maps_the_six_moods_onto_her_restrained_faces():
    out = faces(_grid([label for label, _ in AI_EXPRESSIONS]), {"tags": "android"})
    labels = [label for label, _ in AI_EXPRESSIONS]
    assert abs(_level(out["smile"]) - 40 * labels.index("Polite")) < 6
    assert abs(_level(out["sad"]) - 40 * labels.index("Almost sad")) < 6


def test_export_uses_the_first_checked_state_and_skips_unchecked_ones(tmp_path):
    designs, data, art = tmp_path / "designs", tmp_path / "data", tmp_path / "art"
    designs.mkdir()
    (designs / "testa.toml").write_text('kind = "character"\nstatus = "approved"\ntags = "1girl"\n'
                                        '[wardrobe.signature]\ntags = "coat"\n[wardrobe.work]\ntags = "apron"\n')
    (designs / "other.toml").write_text('kind = "character"\nstatus = "approved"\ntags = "1boy"\n[wardrobe.work]\ntags = "x"\n')
    for slug, state, checked in (("testa", "signature", False), ("testa", "work", True), ("other", "work", False)):
        f = data / slug / "wardrobe" / state
        f.mkdir(parents=True)
        (f / "expressions.png").write_bytes(_grid([label for label, _ in EXPRESSIONS]))
        Image.new("RGB", (64, 64)).save(f / "portrait.png")
        if checked:
            (f / "checked").write_text("x")
    done = export(designs, data, art, is_checked=lambda slug, state, folder: (folder / "checked").exists())
    assert done == {"testa": "work"}
    assert sorted(p.name for p in (art / "testa").iterdir()) == sorted(f"{m}.jpg" for m in MOODS)
    assert (art / "testa.jpg").exists() and not (art / "other").exists()


def test_export_prefers_the_signature_outfit_wherever_the_file_lists_it(tmp_path):
    designs, data, art = tmp_path / "designs", tmp_path / "data", tmp_path / "art"
    designs.mkdir()
    (designs / "testa.toml").write_text('kind = "character"\nstatus = "approved"\ntags = "1girl"\n'
                                        '[wardrobe.work]\ntags = "apron"\n[wardrobe.signature]\ntags = "coat"\n')
    for state in ("work", "signature"):
        f = data / "testa" / "wardrobe" / state
        f.mkdir(parents=True)
        (f / "expressions.png").write_bytes(_grid([label for label, _ in EXPRESSIONS]))
        Image.new("RGB", (64, 64)).save(f / "portrait.png")
    assert export(designs, data, art, is_checked=lambda *a: True) == {"testa": "signature"}


def test_faces_maps_moods_from_design():
    labels = ["Neutral", "Trying to smile", "Processing", "Listening", "Almost sad", "Worried"]
    hachi = ["neutral/Neutral: a", "smile,smirk/Trying to smile: b", "angry/Processing: c", "surprised/Listening: d",
             "sad/Almost sad: e", "/Worried: f"]
    out = faces(_grid(labels), {"expressions": hachi})
    assert set(out) == set(MOODS)  # smile and smirk both crop "Trying to smile"
    assert abs(_level(out["smile"]) - 40) < 6 and abs(_level(out["smirk"]) - 40) < 6
    assert abs(_level(out["sad"]) - 160) < 6


def test_fresh_only_skips_characters_without_a_passed_fresh_set_and_backs_up(tmp_path):
    designs, data, art = tmp_path / "designs", tmp_path / "data", tmp_path / "art"
    designs.mkdir()
    (designs / "testa.toml").write_text('kind = "character"\nstatus = "approved"\n[wardrobe.signature]\ntext = "x"\n')
    assert export(designs, data, art, is_checked=lambda *a: True, fresh_only=True) == {}
