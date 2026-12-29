from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

from tools import finish_check


def _pic(path: Path, blur: float = 0, bg: int = 60) -> Path:
    rng = np.random.default_rng(1)
    a = np.full((256, 256, 3), bg, np.uint8)
    a[64:192, 64:192] = rng.integers(0, 255, (128, 128, 1)).repeat(3, 2)  # the "head": busy lines
    im = Image.fromarray(a)
    (im.filter(ImageFilter.GaussianBlur(blur)) if blur else im).save(path)
    return path


def test_a_set_crisper_than_the_kept_sheet_is_flagged_whole(tmp_path, monkeypatch):
    monkeypatch.setattr(finish_check, "_heads", lambda im: [im.crop((64, 64, 192, 192))])
    kept = _pic(tmp_path / "kept.png", blur=1.5)
    soft = {v: _pic(tmp_path / f"{v}.png", blur=1.5) for v in ("front", "side")}
    assert finish_check.check(soft, kept) == {}
    hard = {v: _pic(tmp_path / f"h{v}.png") for v in ("front", "side")}
    out = finish_check.check(hard, kept)
    assert set(out) == {"front", "side"} and all("whole set" in n[0] for n in out.values())
    assert finish_check.check(hard, None) == {}  # no kept sheet yet: nothing to match


def test_a_background_off_from_its_siblings_is_flagged(tmp_path, monkeypatch):
    monkeypatch.setattr(finish_check, "_heads", lambda im: [])
    files = {v: _pic(tmp_path / f"{v}.png", bg=60) for v in ("a", "b", "c")}
    files["d"] = _pic(tmp_path / "d.png", bg=90)
    out = finish_check.check(files, None)
    assert list(out) == ["d"] and "background" in out["d"][0]


def test_one_view_softer_than_its_siblings_is_flagged(tmp_path, monkeypatch):
    monkeypatch.setattr(finish_check, "_heads", lambda im: [im.crop((64, 64, 192, 192))])
    kept = _pic(tmp_path / "kept.png", blur=0.6)
    files = {v: _pic(tmp_path / f"{v}.png", blur=0.6) for v in ("a", "b", "c")}
    assert finish_check.check(files, kept) == {}
    files["d"] = _pic(tmp_path / "d.png", blur=3)
    out = finish_check.check(files, kept)
    assert list(out) == ["d"] and "softer than its siblings" in out["d"][0]


def test_an_edit_on_an_edit_is_held(tmp_path):
    from narrator.design_sheets import edits, mark_edit
    from PIL import Image
    import io
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), (40, 60, 70)).save(buf, "PNG")
    once = mark_edit(buf.getvalue(), buf.getvalue())
    twice = mark_edit(once, once)
    assert (edits(buf.getvalue()), edits(once), edits(twice)) == (0, 1, 2)
    (tmp_path / "a.png").write_bytes(once)
    (tmp_path / "b.png").write_bytes(twice)
    from tools.finish_check import check
    out = check({"a": tmp_path / "a.png", "b": tmp_path / "b.png"}, None)
    assert "a" not in out and "edited 2 times" in out["b"][0]
