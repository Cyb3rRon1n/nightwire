# Plan: first music run with ACE-Step 1.5 (2026-12-02)

The owner approved music with ACE-Step 1.5 (it runs after the LoRA retrain). Research:
`docs/superpowers/research/2026-12-02-music-ace-step.md` (both passes). Nothing here runs until the GPU is handed back
and the retrain has finished.

## Goal
Three test moods: main menu, calm district and tense. Each needs a gapless loop the owner can hear on a Dailies card.
Each loop is about -16 LUFS, comes as WebM-Opus, Ogg Vorbis and M4A, and has its loop points stored beside the files.

## Step 1: fetch audio from ComfyUI (small code change)
- `narrator/comfyui_backend.py` `run_workflow` returns the first entry under `images`. It should also accept `audio`
  outputs, which SaveAudio and SaveAudioAdvanced put under `audio`.
  - This is a one-line change in the shared function, so `gentle.py` (cool-down and 45 s rests) works for music
    unchanged.
- Test: a fake history holding only an `audio` output returns its bytes.

## Step 2: `tools/music/generate.py`
- Build the API workflow from the gpu-box template's values:
  - CheckpointLoaderSimple loads `ace_step_1.5_turbo_aio.safetensors`.
  - ModelSamplingAuraFlow uses shift 3.
  - KSampler: euler/simple, 8 steps, CFG 1. The negative goes through ConditioningZeroOut.
  - Then EmptyAceStep1.5LatentAudio, VAEDecodeAudio and SaveAudioAdvanced (flac).
- Encoder fields: caption, `[Instrumental]`, seed, bpm, duration, timesignature 4, keyscale, planner on or off,
  cfg_scale 2.0, temperature 0.85 and top_p 0.9.
- Input is a moods file (TOML in `design-data/music/moods.toml`). Output is `design-data/music/raw/<mood>-s<seed>[-noplan].flac`
  plus a JSON with every setting and the seconds taken.
- Run it through `tools/photo_first/gentle.py`, after `python -m tools.taste` (house rule, even though it's audio).

## Step 3: the moods (first drafts; the owner tunes them)
The owner's reference (2026-12-02) is a "synthwave radio, beats to chill/game to" stream: relaxed retro synthwave, no
vocals. All three moods stay in that family. Captions describe the style only, never the stream, channel or any artist.

| Mood | Caption (tempo and key go in their own fields) | BPM | Key | Length |
|---|---|---|---|---|
| menu | Instrumental chillwave synthwave track, warm analog pads, soft arpeggiated bass, gated reverb drums, gentle lead synth, nostalgic neon mood, steady groove, no vocals, no fade | 95 | A minor | 60 s |
| calm district | Instrumental ambient chillwave, lush slow analog pads, mellow plucked arpeggio, light soft drum machine, dreamy retro warmth, rain on neon streets, constant gentle energy, no vocals, no build, no fade | 82 | D minor | 60 s |
| tense | Instrumental darksynth, driving arpeggiated bass, gritty analog synth stabs, tight gated reverb snare, dark brooding pads, relentless pulse, no vocals, no breakdown, no fade | 118 | E minor | 60 s |
- Lyrics are plain `[Instrumental]`, with no Intro or Outro tags (third research pass). Planner on, temperature 0.7
  (steadier than 0.85), cfg_scale 2.0, top_p 0.9.
- There are 3 seeds per mood. The menu mood also gets one A/B on the same seed with shift 5 instead of 3 (shift 3 can
  sound dry), which makes 10 renders in total.
- The loop is cut from the middle, a whole number of bars long (16 bars at 95 BPM is about 40.4 s); measure the real
  BPM first.
- The first render is timed on the 4070. If one take takes over 2 minutes, drop to 2 seeds.

## Step 4: `tools/music/master.py` (CPU, workstation)
- PyMusicLooper is MIT, at version 3.8.0. It goes in its own venv, `~/.cache/nightwire-music`, so librosa stays out
  of the main venv.
- For each take:
  1. Run ffmpeg `loudnorm` in two passes: I=-16, TP=-1.5, LRA=11, `linear=true`, to 44.1 kHz WAV.
  2. Run `pymusiclooper -i export-points` and keep the best pair, in samples.
  3. Check the seam: RMS of the 50 ms each side within about 1 dB, plus no click spike in the first difference at
     the join.
     - A failed seam gets a short equal-power crossfade of the tail into the head, and is checked again.
  4. Encode WebM-Opus at 128k, Ogg Vorbis q5 and M4A (AAC 160k).
     - The loop points stay in sample units of the decoded 44.1 kHz audio, so encoder padding doesn't matter.
     - They're written to `<mood>.json`: `{loop_start, loop_end, sample_rate, lufs}`.
- Test: the seam check flags a made-up file with a step at the join and passes a clean sine loop.

## Step 5: review
- One Dailies card per take (rule: one card per shot), from a producer in `tools/review/producers.py`.
- The card plays a preview: the loop body played twice, with the seam in the middle, so a gap or click is audible.
  The text gives the caption, settings, seed, planner on or off, time taken and seam numbers.
- Claude's lean and reason go in `opinions.json`, as on every card.
- The owner keeps one take per mood, or asks for changes to the caption.

## Step 6: in-game playback (UI change, needs the owner's yes first)
- Frontend (Next.js): a small music module in plain Web Audio, without a library.
  - It decodes the first format `canPlayType` accepts and loops an `AudioBufferSourceNode` with the stored points.
  - Mood changes use two gain nodes and an equal-power crossfade: 2-4 s by default, 1-2 s into tense, 4-6 s into calm.
  - Music starts after the first click (the browser rule), sits on its own volume and mute control, and plays about
    4 dB under SFX.
  - The game master's scene state picks the mood.
- Test on a real iPhone, because Opus and Vorbis support in Safari is only partly confirmed.

## Not in v1
- Vertical layers or stems: separate ACE-Step takes don't line up in time.
- Vocal songs, stingers, and the XL model (marginal on 12 GB).
