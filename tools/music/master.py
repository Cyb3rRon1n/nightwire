"""Master ACE-Step takes into gapless game loops (plan 2026-12-02-music-first-run.md, step 4). CPU only.

    ~/.cache/nightwire-music/bin/python tools/music/master.py design-data/music/raw/*.flac

Per take: two-pass loudnorm to -16 LUFS (44.1 kHz WAV), PyMusicLooper loop points, seam check (equal-power crossfade
if it fails), then WebM-Opus, Ogg Vorbis and M4A plus <take>.json {loop_start, loop_end, sample_rate, lufs, seam} and an
MP3 preview for the review card (the loop body twice, seam in the middle) under design-data/music/master/<take>/.
Runs in its own venv (PyMusicLooper 3.8.0, MIT) so librosa stays out of the main one.
"""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

SR = 44100
WINDOW = 0.05  # seconds each side of the join
LOOPER = Path.home() / ".cache/nightwire-music/bin/pymusiclooper"
OUT = Path("design-data/music/master")


def seam(x: np.ndarray, start: int, end: int, sr: int = SR) -> dict:
    """How the jump from x[end-1] back to x[start] sounds: loudness step (dB) and a click (jump vs local slope)."""
    n = int(WINDOW * sr)
    tail, head = x[end - n:end], x[start:start + n]
    rms = lambda a: float(np.sqrt(np.mean(a ** 2)) + 1e-9)
    db = float(abs(20 * np.log10(rms(tail) / rms(head))))
    jump = float(abs(x[start] - x[end - 1]))
    local = float(max(np.abs(np.diff(tail)).max(), np.abs(np.diff(head)).max()))
    return {"db": round(db, 2), "jump": round(jump, 4), "local": round(local, 4),
            "ok": bool(db <= 1.0 and jump <= 2 * local + 1e-4)}


def crossfade(x: np.ndarray, start: int, end: int, sr: int = SR, seconds: float = 0.03) -> np.ndarray:
    """Equal-power blend of the tail into the audio that leads into start, so the end flows into x[start]."""
    n = min(int(seconds * sr), start)
    y = x.copy()
    th = np.linspace(0, np.pi / 2, n)
    shape = (n,) + (1,) * (x.ndim - 1)
    y[end - n:end] = x[end - n:end] * np.cos(th).reshape(shape) + x[start - n:start] * np.sin(th).reshape(shape)
    return y


def _loudnorm(src: Path, wav: Path) -> float:
    base = "loudnorm=I=-16:TP=-1.5:LRA=11"
    first = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(src), "-af", f"{base}:print_format=json", "-f", "null", "-"],
                           capture_output=True, text=True, check=True).stderr
    m = json.loads(first[first.rindex("{"):first.rindex("}") + 1])
    second = (f"{base}:measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}"
              f":measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true:print_format=json")
    out = subprocess.run(["ffmpeg", "-hide_banner", "-y", "-i", str(src), "-af", second, "-ar", str(SR), str(wav)],
                         capture_output=True, text=True, check=True).stderr
    return float(json.loads(out[out.rindex("{"):out.rindex("}") + 1])["output_i"])


def _candidates(wav: Path) -> list[tuple[int, int]]:
    out = subprocess.run([str(LOOPER), "export-points", "--path", str(wav), "--alt-export-top", "5"],
                         capture_output=True, text=True, check=True).stdout
    return [(int(p[0]), int(p[1])) for p in (line.split() for line in out.splitlines()) if len(p) == 5 and p[0].isdigit()]


def master(src: Path) -> dict:
    import soundfile as sf
    take = src.stem
    out = OUT / take
    out.mkdir(parents=True, exist_ok=True)
    wav = out / f"{take}-norm.wav"
    lufs = _loudnorm(src, wav)
    x, sr = sf.read(wav, always_2d=True)
    mono = x.mean(axis=1)
    pairs = _candidates(wav)
    if not pairs:
        raise RuntimeError(f"{take}: PyMusicLooper found no loop")
    start, end = pairs[0]
    report, faded = seam(mono, start, end, sr), False
    for a, b in pairs:  # first candidate with a clean seam wins
        if (s := seam(mono, a, b, sr))["ok"]:
            start, end, report = a, b, s
            break
    else:  # none clean: fade the best one and check again
        x = crossfade(x, start, end, sr)
        report, faded = seam(x.mean(axis=1), start, end, sr), True
    body = x[:end]
    sf.write(out / f"{take}.wav", body, sr)
    sf.write(out / "preview.wav", np.concatenate([x[start:end], x[start:end]]), sr)
    for args, name in ((["-c:a", "libopus", "-b:a", "128k"], f"{take}.webm"), (["-c:a", "libvorbis", "-q:a", "5"], f"{take}.ogg"),
                       (["-c:a", "aac", "-b:a", "160k"], f"{take}.m4a")):
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(out / f"{take}.wav"), *args, str(out / name)], check=True)
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(out / "preview.wav"), "-c:a", "libmp3lame", "-q:a", "2",
                    str(out / "preview.mp3")], check=True)
    for tmp in (wav, out / f"{take}.wav", out / "preview.wav"):
        tmp.unlink()
    info = {"loop_start": start, "loop_end": end, "sample_rate": sr, "lufs": lufs, "loop_seconds": round((end - start) / sr, 2),
            "seam": report, "crossfaded": faded}
    (out / f"{take}.json").write_text(json.dumps(info, indent=2))
    return info


if __name__ == "__main__":
    for path in sys.argv[1:]:
        print(Path(path).stem, json.dumps(master(Path(path))), flush=True)
