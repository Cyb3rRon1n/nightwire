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
