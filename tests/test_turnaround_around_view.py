"""The turnaround is drawn around the kept front body view (owner 2026-12-04): the kept figure sits in the picture
and only the side and back are drawn, so they copy it."""
import io
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from narrator import design_sheets as ds

POSES = Path("tools/poses")


def _lit(png: bytes) -> np.ndarray:
    return np.array(Image.open(io.BytesIO(png)).convert("RGB")).max(2) > 30


def _figure(width: int = 300, height: int = 900) -> bytes:
    """A red figure on the sheets' flat grey, as flatten_background leaves a body view."""
    im = Image.new("RGB", (832, 1216), (128, 128, 128))
    im.paste((200, 30, 30), (416 - width // 2, 150, 416 + width // 2, 150 + height))
    out = io.BytesIO()
    im.save(out, "PNG")
    return out.getvalue()


@pytest.mark.parametrize("name", ["masculine", "feminine"])
def test_skeleton_is_narrowed_and_keeps_three_figures(name):
    pose = (POSES / f"turnaround_{name}.png").read_bytes()
    new = ds.around_view_pose(pose, blank_back_head=name == "feminine")
    before, after = ds.figure_spans(pose), ds.figure_spans(new)
    assert len(after) == len(before) == 3
    assert (after[0][1] - after[0][0]) < (before[0][1] - before[0][0])  # the front figure is narrower
    assert _lit(new).any(1).nonzero()[0][0] > _lit(pose).any(1).nonzero()[0][0]  # heads are smaller, so they start lower


def test_back_figure_loses_its_face_points_only_when_asked():
    pose = (POSES / "turnaround_feminine.png").read_bytes()
    w = ds.BASE_SIZE[0]

    def head_rows(png):  # lit rows of the last figure above the front figure's first row plus a head's worth
        s, e = ds.figure_spans(png)[-1]
        col = _lit(png)[:, int(s * w):int(e * w) + 1]
        return int(col[:190].any(1).sum())

    assert head_rows(ds.around_view_pose(pose, blank_back_head=True)) < head_rows(ds.around_view_pose(pose))


def test_canvas_holds_the_kept_figure_and_the_mask_covers_only_the_rest():
    pose = ds.around_view_pose((POSES / "turnaround_masculine.png").read_bytes())
    canvas, mask = ds.around_view_canvas(_figure(), pose)
    c = np.array(Image.open(io.BytesIO(canvas)).convert("RGB")).astype(int)
    m = np.array(Image.open(io.BytesIO(mask)).convert("L"))
    assert c.shape[:2] == m.shape == (ds.BASE_SIZE[1], ds.BASE_SIZE[0])
    red = (c[..., 0] > 150) & (c[..., 1] < 80)
    assert red.any()
    spans = ds.figure_spans(pose)
    xs = np.where(red.any(0))[0]
    assert xs[-1] < spans[1][0] * ds.BASE_SIZE[0]          # the kept figure stays left of the side figure
    assert m[red].max() == 0                               # nothing of the kept figure is redrawn
    for s, e in spans[1:]:                                 # the side and back figures are drawn in full
        assert m[:, int(s * ds.BASE_SIZE[0]):int(e * ds.BASE_SIZE[0])].min() == 255


def test_workflow_starts_from_the_canvas_and_draws_only_the_mask():
    wf = ds.around_view_workflow(ds.sheet_workflow("p", "n", 1, pose="pose.png"), "canvas.png", "mask.png")
    start = wf[wf["3"]["inputs"]["latent_image"][0]]
    assert start["class_type"] == "SetLatentNoiseMask"
    assert wf[start["inputs"]["samples"][0]]["class_type"] == "VAEEncode"
    names = {n["inputs"].get("image") for n in wf.values() if n["class_type"] in ("LoadImage", "LoadImageMask")}
    assert {"canvas.png", "mask.png", "pose.png"} <= names
    assert wf["3"]["inputs"].get("denoise", 1.0) == 1.0    # the two new figures are drawn from nothing


# The edit model (owner 2026-12-05): side and back views redrawn from the kept view, expressions from the portrait.

def test_three_views_sit_side_by_side_at_one_height_and_wide_ones_shrink_together():
    pose = ds.around_view_pose((POSES / "turnaround_masculine.png").read_bytes())
    for width in (300, 800):  # 800: three such figures are wider than the sheet
        canvas, spans = ds.three_view_canvas([_figure(width)] * 3, pose)
        red = np.array(Image.open(io.BytesIO(canvas)).convert("RGB"))[..., 0] > 150
        assert red.shape == (ds.BASE_SIZE[1], ds.BASE_SIZE[0])
        cols = np.where(red.any(0))[0]
        assert len(np.where(np.diff(cols) > 10)[0]) == 2 and cols[0] > 10 and cols[-1] < ds.BASE_SIZE[0] - 10  # three, apart
        assert all(a[1] < b[0] for a, b in zip(spans, spans[1:]))
        rows = [np.where(red[:, int(s * ds.BASE_SIZE[0]) + 2])[0] for s, _ in spans]
        assert len({(r[0], r[-1]) for r in rows}) == 1  # same head line and foot line


def test_pasted_views_skip_the_first_pass_and_keep_the_refine():
    wf = ds.pasted_views_workflow(ds.kept_style_workflow(ds.sheet_workflow("p", "n", 1), "style.png", 0.4), "canvas.png")
    samplers = [n for n in wf.values() if n["class_type"] == "KSampler"]
    assert len(samplers) == 1 and samplers[0]["inputs"]["denoise"] == 0.2  # light: the views stay as kept
    assert wf[wf["31"]["inputs"]["image"][0]]["inputs"]["image"] == "canvas.png"
    assert all(ref[0] in wf for n in wf.values() for ref in n["inputs"].values() if isinstance(ref, list))  # nothing dangles


def test_edit_workflow_loads_the_angles_add_on_only_for_a_new_angle():
    plain, turned = ds.edit_workflow("a.png", "p", 1), ds.edit_workflow("a.png", ds.angle_prompt("back view"), 1, angles=0.9)
    loras = lambda wf: [n["inputs"]["lora_name"] for n in wf.values() if n["class_type"] == "LoraLoaderModelOnly"]
    assert loras(plain) == [ds.EDIT_LIGHTNING] and set(loras(turned)) == {ds.EDIT_LIGHTNING, ds.EDIT_ANGLES}
    for wf in (plain, turned):
        assert all(ref[0] in wf for n in wf.values() for ref in n["inputs"].values() if isinstance(ref, list))


def test_every_expression_after_neutral_has_an_edit():
    for label, _ in (*ds.EXPRESSIONS[1:], *ds.AI_EXPRESSIONS[1:]):
        prompt = ds.expression_edit_prompt(label)
        assert "Change only the facial expression" in prompt and "tear" not in prompt and not {"sad", "angry", "not"} & set(prompt.lower().replace(":", " ").split())  # named = drawn


def test_only_marks_on_the_edited_features_are_named():
    marks = ds.edit_marks(["grey eyes", "black lips", "sidecut", "ear piercing", "monocle", "mechanical right eye", "white eyebrows", "gold tooth", "blank eyes"])
    assert marks == ["black lips", "white eyebrows", "gold tooth"]
    assert "Keep the black lips." in ds.expression_edit_prompt("Smile", ["black lips"])


def test_head_angle_edits_cover_the_four_other_heads_and_looking_up_or_down_runs_stronger():
    names = [label.lower().replace(" ", "-") for label, _ in ds.HEAD_ANGLES[1:]]
    assert [n for n, _, _ in ds.HEAD_ANGLE_EDITS] == names  # same file names as the heads drawn from words
    strength = {n: s for n, _, s in ds.HEAD_ANGLE_EDITS}
    assert strength["from-below"] > strength["profile"] and strength["from-above"] > strength["three-quarter"]
    assert all(ds.head_angle_edit_prompt(v).startswith(f"<sks> {v} close-up") for _, v, _ in ds.HEAD_ANGLE_EDITS)
    below = ds.head_angle_edit_prompt("front view low-angle shot")
    assert below == "<sks> front view low-angle shot close-up" and strength["from-below"] == 1.0  # looking up: the exact trigger only


def test_a_head_that_came_back_as_the_front_is_told_from_one_that_turned():
    def head(x):  # a dark head on a light ground, its left edge at x
        im, out = Image.new("RGB", (512, 512), (230, 230, 230)), io.BytesIO()
        im.paste((20, 20, 20), (x, 100, x + 200, 400))
        im.save(out, "PNG")
        return out.getvalue()
    assert ds.nearly_same(head(100), head(104)) and not ds.nearly_same(head(100), head(260))


def test_a_head_with_a_place_behind_it_is_told_from_one_on_the_flat_ground():
    def head(ground):
        im, out = ground.copy(), io.BytesIO()
        im.paste((20, 20, 20), (312, 200, 712, 1024))
        im.save(out, "PNG")
        return out.getvalue()
    flat = Image.new("RGB", (1024, 1024), (230, 230, 230))
    sky = Image.new("RGB", (1024, 1024), (120, 170, 230))
    ceiling = flat.copy()
    for x in range(0, 1024, 24):
        ceiling.paste((60, 60, 60), (x, 0, x + 3, 600))
    assert ds.plain_ground(head(flat)) and not ds.plain_ground(head(sky)) and not ds.plain_ground(head(ceiling))
