import numpy as np

from tools.loop_still import over_video as O


def clip(n=33, h=48, w=64, drift=0.0):
    """A first = last frame clip: a bar sweeping across and back, the whole picture brightening by `drift` towards the end."""
    out = []
    for i in range(n):
        f = np.full((h, w, 3), 90, np.float32)
        x = int(round((w - 8) * np.sin(np.pi * i / (n - 1))))
        f[:, x:x + 8] = 200
        out.append(np.clip(f * (1 + drift * i / (n - 1)), 0, 255))
    return np.stack(out).astype(np.uint8)


def test_the_cycle_drops_the_repeated_last_frame_and_rain_falls_on_every_frame():
    frames = clip()
    out = list(O.rain_frames(frames, "steady", seed=1))
    assert len(out) == len(frames) - 1
    assert all(o.shape == frames[0].shape and o.dtype == np.uint8 for o in out)
    assert all((o.astype(int) - f.astype(int)).max() > 0 for o, f in zip(out, frames))  # rain added on top, every frame


def test_a_clip_that_brightens_towards_its_end_is_brought_back_so_the_wrap_does_not_pop():
    frames = clip(drift=0.06)
    out = np.stack(list(O.rain_frames(frames, "none", seed=1))).astype(np.float32)
    assert abs(out[-1].mean() - out[0].mean()) / out[0].mean() < 0.01
    raw = frames.astype(np.float32)
    assert abs(raw[-2].mean() - raw[0].mean()) / raw[0].mean() > 0.05  # the input really did pop


def test_rain_sound_repeats_without_a_jump_and_is_quiet():
    a = O.rain_sound(2.0, sr=16000, seed=3)
    assert a.shape == (32000, 2)
    step = np.abs(np.diff(a, axis=0)).mean()
    assert np.abs(a[0] - a[-1]).max() < 6 * step  # the wrap is no bigger than an ordinary step
    rms_db = 20 * np.log10(np.sqrt((a ** 2).mean()))
    assert -32 < rms_db < -28 and np.abs(a).max() < 1


def test_upscale_job_doubles_the_clip_with_the_anime_upscaler_and_keeps_its_fps():
    g = O.upscale_graph("in.mp4", 768, 544)
    assert g["3"]["inputs"]["model_name"] == "realesr-animevideov3.pth"
    assert (g["5"]["inputs"]["width"], g["5"]["inputs"]["height"]) == (1536, 1088)
    assert g["6"]["inputs"]["fps"] == ["2", 2] and g["7"]["class_type"] == "SaveVideo"
