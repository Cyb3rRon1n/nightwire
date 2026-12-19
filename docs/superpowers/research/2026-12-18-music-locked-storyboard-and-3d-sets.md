# Music-locked storyboards and 3D location sets: research notes (2026-12-18)

From the owner's Facebook-links scout (decisions log 2026-12-17). Two quick research passes, few searches each:
**treat everything here as candidates to test, not verified facts.** Licences marked "check" were not read.

## 1. Storyboard locked to a music track, clips chained

- **Cut list from the track:** All-In-One / `allin1` (github.com/mir-aidj/all-in-one, arXiv 2307.16425) gives BPM,
  beats, downbeats and labelled sections in one pass (licence: check; needs demucs + NATTEN; convert MP3 to WAV
  first, decoders shift beats 20-40 ms). librosa (ISC) `beat_track` is a fallback grid. madmom's models are
  CC BY-NC-SA, essentia is AGPL: avoid. ACE-Step tracks hold a steady tempo, so bars can be computed: 4/4 bar = 240/BPM s.
- **Cut on phrases and section changes, not every beat** (every beat feels frantic). Generate half a bar extra at
  each end and trim onto the beat in the edit, not in generation.
- **Chaining:** plain last-frame → next-first-frame drifts (colour, brightness, face). Better: FLF2V (Wan 2.2 first+last
  frame, Comfy template `video_wan2_2_14B_flf2v`) with our own stills as both ends, so drift can't build; colour
  match every frame to the original still (KJNodes Color Match). SVI / "SVI Pro" (wanx-troopers.github.io/svi.html):
  each clip conditioned on the original image plus ~3 overlap frames, the fallback if drift remains.
- Ready-made reference: "LTX 2.3 Music Video Creator" ComfyUI workflow (huggingface.co/vrgamedevgirl84/...).
- **Smallest test:** allin1 on one finished ACE-Step track; a 3-shot, ~15 s stretch with two kept stills per cut;
  FLF2V vs plain last-frame chaining for the same 3 hops; colour match; judge brightness and face drift at hop 3.

## 2. 3D location sets (Blender depth → NoobAI v-pred stills)

- NoobAI ControlNets are named `<prediction>-<preprocessor>`; the depth ones found are **eps**, e.g.
  Eugeoter `noob-sdxl-controlnet-depth_midas-v1-1` (fair-ai-public-license-1.0-sd; ComfyUI name
  `noobaiXLControlnet_epsDepthMidasV11.safetensors`). Whether eps ControlNets hold on our **v-pred** model is unproven.
- Fallback: xinsir `controlnet-union-sdxl-1.0` ProMax, depth mode (licence: check; "works with Illustrious/NoobAI"
  is a listing's claim, not a test).
- Rendered Blender depth: normalise the Z-pass over the visible range, invert so near = white, a 1/depth curve so
  mid-distance keeps contrast; if flat, run the render through Depth Anything V2 Small (already in tools/loop_still).
- Watch for washed or red colours with ControlNets on v-pred; Euler, not Karras.
- **Smallest test:** one alley camera, Blender Z-pass, same prompt and seed with depth off vs on (strength 0.6,
  end 0.7); then xinsir if it fails; once one angle holds, the other two with the same prompt and seed. Later:
  Qwen-Image-Edit multiple-angles LoRA on a kept location still as the no-3D alternative.
