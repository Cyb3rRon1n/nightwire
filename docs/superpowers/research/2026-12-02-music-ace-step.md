# Research: game music with ACE-Step 1.5 (2026-12-02)

Owner yes ("yes yes") to music with ACE-Step 1.5 once the GPU is free. One researcher pass, plus checks on gpu-box.
[V] means seen in a source or on the box; [I] means inference.

## The model
- **What it is.** ACE-Step 1.5 is a 2B DiT with turbo (8 steps), base and sft variants (50 steps), plus a Qwen3-based
  5 Hz "LM planner" (0.6B, 1.7B or 4B).
  - Code and weights are MIT; the card allows commercial use of generated music [V]
    (https://github.com/ACE-Step/ACE-Step-1.5, https://huggingface.co/ACE-Step/Ace-Step1.5).
  - The Comfy-Org repackage is tagged apache-2.0 [V] (https://huggingface.co/Comfy-Org/ACE-Step-1.5).
- **Training data.** "Licensed, royalty-free and MIDI-synthesised" per the vendor, with no audit. The README asks users
  to check originality and disclose AI use [V].
- **VRAM.**
  - The DiT alone needs 6 GB or less, or under 4 GB with INT8 and offload [V].
  - At 12 GB, the 0.6B or 1.7B LM fits, with up to 8 minutes per piece [V]
    (https://github.com/ACE-Step/ACE-Step-1.5/blob/main/docs/en/GPU_COMPATIBILITY.md).
  - The XL (4B DiT) is marginal on 12 GB [V].
- **Speed.** Vendor figures are under 10 s per song on a 3090 [V]. There's no 4070 figure, so it needs timing.
- **On gpu-box.**
  - ComfyUI 0.45.2 already has `TextEncodeAceStepAudio1.5` and `EmptyAceStep1.5LatentAudio` [V].
  - The all-in-one `ace_step_1.5_turbo_aio.safetensors` (10.0 GB) is downloading to `models/checkpoints/` [V].
  - Template: Template Library → Audio → "ACE-Step 1.5 Music Generation AIO" [V]
    (https://docs.comfy.org/tutorials/audio/ace-step/ace-step-v1-5).

## Making game loops
- **Instrumental prompting.** Put `[Instrumental]` in the lyrics field and keep vocal words out of the caption. The
  caption says instruments, style and mood; BPM goes through its own parameter (60-180 is stable). 30-60 s and 2-4 min
  lengths are stable; very long ones drift [V]
  (https://huggingface.co/aTrapDeer/ace-step15-endpoint/blob/main/docs/Tutorial.md).
- **Loops.** No source documents an ACE-Step loop workflow [V]. The plan [I]:
  1. Generate 60-90 s at a fixed BPM, several seeds each.
  2. Find a loop point with PyMusicLooper (MIT from v2.5 [V], https://pypi.org/project/pymusiclooper).
  3. Crossfade tail into head if there's no clean point.
- **Loudness and format.**
  - There's no authoritative per-track BGM rule. Meta says -16 LUFS for Quest and -18 for PCVR; PlayStation says -24
    (console) and -18 (mobile) for the whole mix [V].
  - For a web game: about -16 LUFS integrated, -1 dBTP, encoded as OGG or Opus [I].

## Alternatives (licence first)
| Model | Licence | Fit |
|---|---|---|
| ACE-Step 1.5 | MIT, commercial OK [V] | Use |
| Stable Audio Open 1.0 | Stability Community licence [V] | Max 47 s instrumental; stingers at most |
| MusicGen | Weights CC-BY-NC 4.0 [V] | Avoid (non-commercial) |
| YuE2 | CC-BY-NC with conditions; 24 GB [V] | Too big, licence conditions |
| DiffRhythm | Apache 2.0 [V] | Vocal songs; untested |
| SongGeneration / LeVo | Unclear, repos reported offline | Avoid |

## First run (after the LoRA retrain frees the GPU)
- **Tracks:** three test tracks — a main menu theme, a calm district loop and a tense loop.
- **Settings:** turbo at 8 steps, 60-90 s, four seeds each.
- **Timing:** time it on the 4070.
- **Review:** the owner hears them on one Dailies card per track (audio support needed there: an `<audio>` player per
  take).
