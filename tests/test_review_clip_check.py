import json

import cv2
import numpy as np

from tools.review import clip_check as C

H, W = 120, 160
YELLOW = (0, 220, 255)  # BGR


def still_and_matte():
    """A grey figure with a yellow stripe on a dark street; the matte covers the figure."""
    img = np.full((H, W, 3), 30, np.uint8)
    img[20:110, 60:100] = (200, 200, 200)
    img[50:100, 85:92] = YELLOW
    matte = np.zeros((H, W), bool)
    matte[20:110, 60:100] = True
    return img, matte


def clip(still, n=32, lose=(), shift=True):
    """n frames of the still, the figure swaying a pixel or two; the stripe gone on the frames in `lose`."""
    out = []
    for i in range(n):
        f = still.copy()
        if i in lose:
            f[50:100, 85:92] = (200, 200, 200)
        if shift:
            f = np.roll(f, int(round(2 * np.sin(2 * np.pi * i / n))), axis=1)
        out.append(f)
    return np.stack(out)


def write_video(frames, path, fps):
    w = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (frames.shape[2], frames.shape[1]))
    for f in frames:
        w.write(f)
    w.release()


def test_an_outfit_colour_that_fades_for_a_while_is_named_with_when():
    still, matte = still_and_matte()
    notes = C.notes(C.measure(clip(still, lose=range(10, 20)), still, matte, fps=16))
    assert any("yellow" in n and "0.6 s" in n for n in notes), notes


def test_a_one_frame_flicker_or_a_kept_outfit_is_not_flagged():
    still, matte = still_and_matte()
    assert not [n for n in C.notes(C.measure(clip(still, lose=[12]), still, matte, fps=16)) if "yellow" in n]
    assert C.notes(C.measure(clip(still), still, matte, fps=16)) == []


def test_a_clip_where_she_does_not_move_says_so():
    still, matte = still_and_matte()
    notes = C.notes(C.measure(clip(still, shift=False), still, matte, fps=16))
    assert any("barely moves" in n for n in notes), notes


def test_a_jump_where_the_loop_wraps_is_flagged():
    still, matte = still_and_matte()
    frames = clip(still)
    frames[-1] = np.roll(frames[-1], 25, axis=1)  # the last frame lands far from the first
    assert any("jump" in n for n in C.notes(C.measure(frames, still, matte, fps=16)))


def test_check_folder_writes_checks_json_for_each_video_file(tmp_path):
    still, matte = still_and_matte()
    s = tmp_path / "still.png"
    cv2.imwrite(str(s), still)
    cv2.imwrite(str(tmp_path / "still.matte.png"), matte.astype(np.uint8) * 255)
    f = tmp_path / "card"
    f.mkdir()
    for name, frames in (("kept.mp4", clip(still)), ("lost.mp4", clip(still, lose=range(8, 24)))):
        write_video(frames, f / name, fps=16)
    (f / "manifest.json").write_text(json.dumps({"title": "t", "files": ["kept.mp4", "lost.mp4", "x.png"], "compare": []}))
    C.check_folder(f, s)
    got = json.loads((f / "checks.json").read_text())
    assert set(got) == {"kept.mp4", "lost.mp4"}
    assert got["kept.mp4"]["notes"] == [] and got["lost.mp4"]["notes"]


def test_a_clip_that_slowly_brightens_and_snaps_back_at_the_wrap_is_flagged():
    still, matte = still_and_matte()
    frames = clip(still).astype(np.float32)
    frames *= np.linspace(1.0, 1.06, len(frames))[:, None, None, None]  # Wan 2.2 Q4 brightens about 6% by its last frame
    notes = C.notes(C.measure(np.clip(frames, 0, 255).astype(np.uint8), still, matte, fps=16))
    assert any("brightness" in n for n in notes), notes
