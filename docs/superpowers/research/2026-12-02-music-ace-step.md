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
  - The all-in-one `ace_step_1.5_turbo_aio.safetensors` (10,025,478,736 bytes) is in `models/checkpoints/` [V].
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

## Second pass (2026-12-02, GPU paused; one researcher pass plus checks on the box)
- **The template on gpu-box** (`audio_ace_step_1_5_checkpoint.json`, read from the container) [V]:
  - CheckpointLoaderSimple (turbo AIO) → ModelSamplingAuraFlow shift 3 → KSampler euler/simple, 8 steps, CFG 1,
    denoise 1. The negative is ConditioningZeroOut, so negative prompts do nothing on turbo.
  - TextEncodeAceStepAudio1.5 takes tags, lyrics, seed, bpm, duration, timesignature, keyscale, generate_audio_codes
    (the LM planner, on by default), cfg_scale 2.0, temperature 0.85 and top_p 0.9.
  - The template's caption is a prose paragraph. Tempo and key go in their own fields, not the caption
    (https://huggingface.co/aTrapDeer/ace-step15-endpoint/blob/main/docs/Tutorial.md) [V].
  - If 8 steps sound noisy, try 10-12 (https://comfy.org/hub/workflows/ace-step-1-5xl-turbo-text-to-music-9851c174a194/) [V].
- **The planner on instrumentals:** no source tested it. A/B it on the same seed and caption [I].
- **Vocals leaking:** the base model may sing unless told not to [V] (https://huggingface.co/TTS-AGI/acestep-vocals-lora).
  - Keep `[Instrumental]` in the lyrics. Add "no vocals" to the caption and avoid words like "anthem" or "choir" [I].
- **Loops:**
  - PyMusicLooper is MIT (https://github.com/arkrow/PyMusicLooper); 3.8.0 is on PyPI [V].
  - `pymusiclooper -i export-points --path x.wav` prints loop points [V].
  - Use those points as Web Audio `loopStart`/`loopEnd` instead of cutting and re-encoding the file [I].
- **Browser playback:**
  - `<audio loop>` is not sample-accurate (https://bugzilla.mozilla.org/show_bug.cgi?id=654787) [V].
  - MP3 and AAC carry encoder padding, and browsers trim it differently
    (https://web.dev/articles/mse-seamless-playback, https://github.com/WebAudio/web-audio-api/discussions/2505) [V].
  - So: decode with `decodeAudioData` and loop an `AudioBufferSourceNode` [V/I].
  - Vorbis plays on iOS from 17.4 (Safari 17.4 release notes) [V]. Opus is full on iOS from 18.4 (https://caniuse.com/opus) [V].
  - Ship WebM-Opus, then Ogg Vorbis, then M4A as the fallback, and test on a real iPhone [I].
- **Mood changes:**
  - Horizontal re-sequencing (swap loops) versus vertical layers (synced stems); Sackboy mixed both
    (https://www.gamedeveloper.com/game-platforms/hybrid-horizontal-vertical-structure-for-game-music-composers-from-spyder-to-sackboy-gdc-2021-) [V].
  - Separately generated ACE-Step stems won't line up, so v1 is one loop per mood with an equal-power crossfade [I].
  - The crossfade is 2-4 s by default, 1-2 s into tension and 4-6 s into ambient; no source gives durations [I].
  - Plain Web Audio (two gain nodes) is enough. Howler.js is MIT but adds no loop-point or state features [V/I].
- **Loudness:** -16 LUFS integrated and -1.5 dBTP on the file [V: ITU-R BS.2434; Defold forum, https://forum.defold.com/t/optimization-of-sounds-in-web-games/81860], with the music bus about 4 dB under SFX in the game [I].
  - The ffmpeg `loudnorm` two-pass options (I, TP, LRA, measured_I/TP/LRA/thresh, offset, linear) were checked on the
    local ffmpeg [V].
  - ffmpeg and its encoders are on the workstation (libopus, libvorbis, libfdk_aac); gpu-box has no ffmpeg [V].

## Third pass: synthwave prompting (2026-12-02, after the owner's synthwave reference)
- **Captions:** name genre, mood, instruments and timbre; conflicting styles degrade output; about 512 characters max;
  BPM and key in their own fields [V] (https://huggingface.co/aTrapDeer/ace-step15-endpoint/blob/main/docs/Tutorial.md).
  Synthwave vocabulary such as "retro 80s analog synths, gated reverb drums" [V]
  (https://huggingface.co/ryanontheinside/synthwave-acestep1.5-v1, a synthwave LoRA; not downloaded, licence unchecked).
- **Avoid:** "song", "singer", "chorus", "radio", "anthem", "vocal chops" (vocal risk) [I]; `[Intro]`, `[Outro - fade
  out]`, `[Fade Out]` tags (fades break loops) [V tags exist / I effect]. Lyrics = plain `[Instrumental]`; the official
  instrumental flag forces no vocals [V] (https://github.com/ACE-Step/ACE-Step-1.5).
- **Turbo:** CFG is not used (KSampler CFG 1 is right); `cfg_scale` in the node is the planner's; shift 3 can sound
  dry [V]. BPM is an anchor (120 may land 118-122): measure it after [V].
- **Loops:** no community workflow exists; Comfy's Repaint is "coming soon" [V]. Use a middle section that is a whole
  number of bars, cut on a downbeat at a zero crossing, crossfade [I].
