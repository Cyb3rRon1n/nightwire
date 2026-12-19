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

## 3. Follow-up pass (2026-12-19): checked at the source

Licences and dates below were read from each GitHub repo on 2026-12-19. Other facts are from the research pass,
marked where unverified.

**Already on the gpu-box, so no downloads are needed:** `noob_sdxl_controlnet_depth`, `xinsir-union-sdxl-promax`,
`Z-Image-Turbo-Fun-Controlnet-Union-2.1-lite`, the Qwen-Image-Edit-2511 Multiple-Angles LoRA, and KJNodes (ColorMatch:
mkl, hm, reinhard, mvgd, ...). Depth guides on NoobAI v-pred are **already in use** (`tools/shorts/keyframes.py`,
`tools/photo_first/v1_whole_plate.py`), so section 2's "unproven on v-pred" is out of date. Blender here is 4.5.16
LTS (`~/opt/blender/blender`); the gpu-box has none.

### 3D sets: the open problem is the same look from every angle, not depth
Per-angle generation invents new signs, colours and clutter each time. Ranked:
1. **StableGen** (github.com/sakalond/StableGen, GPL-3.0, v0.5.0 2026-11-04, ~1.9k stars). A Blender add-on that drives
   an existing ComfyUI. It places cameras around the scene and makes one view per camera with depth (later views see
   earlier ones). It then projects the views onto the geometry, blends them by angle and bakes UV textures. Any new
   angle renders from the baked set, so signs stay put. Blender 4.2-4.5 or 5.1+ (our 4.5 fits). About 8 GB of VRAM
   for SDXL; Qwen Image needs 16 GB+ and is out. **Unverified: whether our v-pred NoobAI loads in its workflows.** It is
   a Blender add-on talking to ComfyUI over HTTP, so its GPL doesn't reach Nightwire's code.
2. **Hand projection, same idea without the add-on:** one kept hero still projected from its camera onto the
   greybox (Project from View or a camera-projection shader). Render the other angles, then NoobAI tile/depth img2img
   at denoise 0.3-0.45. Hidden and oblique surfaces smear; add a 2nd or 3rd projection camera for them. Uses only
   what we have. This is the fallback if StableGen won't take v-pred.
3. **Qwen-Image-Edit Multiple-Angles on a location still:** a cheap probe only. The card is about clear subjects; there
   is no evidence it keeps whole-scene clutter.
4. Skip: HunyuanWorld-1.0 (panoramic worlds, not tight alleys; reported crashing at 24 GB; licence excludes EU/UK/KR,
   not the US). World Labs Marble (hosted, paid; mesh/splat export on paid plans). MV-Adapter and Hunyuan3D-Paint
   (single objects).
- **Building the set:** extend our own bpy greybox builder with kit-bashed props (AC units, pipes, sign planes, door,
  wet-ground material). That is more reliable than an agent. blender-mcp (MIT) exists, but users report timeouts, and
  its telemetry must be off. CC0 assets: Poly Haven, ambientCG, Kenney, Quaternius (CC0 per secondary sources;
  check each).
- **Smallest test:** one alley with 6 landmarks (3 distinct signs, AC unit, pipe run, door) and 3 cameras 30-40 degrees
  apart. StableGen with NoobAI and depth, bake, render 3 new angles, then a low-denoise anime pass with the sign
  planes masked. Judge with crops of each landmark side by side (sign shape and colour, AC position, pipe route);
  pass = 5 of 6 landmarks the same in every angle.
- **Expected failures:** seams on oblique walls, sign text turning into gibberish, reflections baked from the wrong
  view, and the anime pass re-inventing signs.

### Music storyboards: corrections
- **allin1** is MIT, but there have been no pushes since 2024-05; NATTEN now wants PyTorch >= 2.7, and the weights
  licence is unstated. **Prefer beat_this** (github.com/CPJKU/beat_this, MIT code and weights, active 2026-05; beats and
  downbeats only; some training data is restricted, so check before commercial use). Our ACE-Step moods already set the
  BPM (`design-data/music/moods.toml`), so bars can be computed and beat_this only confirms the downbeat.
- **Drift:** **SVI** (github.com/vita-epfl/Stable-Video-Infinity, MIT, ICLR 2026). LoRAs for long Wan video with
  error recycling; `svi_wan22` branch, in Kijai's WanVideoWrapper; needs a different seed per clip. VRAM unstated
  (tested on A100 80 GB).
- **Colour:** KJNodes ColorMatch (GPL-3.0, already installed) against the kept still.
- **Reference workflow:** "LTX 2.3 Music Video Creator" V5.1 exists (huggingface.co/vrgamedevgirl84/...). Z-Image
  Turbo + LTX 2.3 image-to-video, beat timing, stitching. Licence "other", VRAM unstated: read it for ideas only.

### Paid option and other projects
- **HappyWan** (Comfy partner node since 2026-12-07; needs ComfyUI >= 0.47.4, the box is on 0.45.2, so updating
  needs the owner's OK). Text, image, reference (up to 50 images, 10 videos, 10 audio clips) and edit/extend; 2-45 s,
  extend to 90 s; audio built in; 480P-1080P; billed per second, price not published in the docs. A/B it against
  Seedance in the next paid round.
- **Home Assistant:** go2rtc has been built into HA core since 2024.11 (WebRTC live view; forum reports: HLS about
  13 s, LL-HLS 6-7 s, WebRTC about 1 s, not measured). The official MCP server is HA's `mcp_server` integration (Assist
  intents, read and control); `ha-mcp` (homeassistant-ai/ha-mcp, MIT, active) is unofficial with many more tools.

### 3D sets: first StableGen run (2026-12-19), card test--stablegen-alley-3d
- StableGen 0.5.0 in local Blender 4.5.16 drives the gpu-box ComfyUI as-is; nothing was installed on the box (it
  already had IPAdapter Plus and the CLIP vision models). The 4-camera sequential depth pass took about 2 min 15 s.
- **Needed to work:** Generate is a modal operator, so run Blender with a window under `xvfb-run` and `--online-mode`
  (this run only). NoobAI v-pred gives **pure noise** with StableGen's graph (CLIP -1, no CFG rescale): set
  `clip_skip = 2` and add ModelSamplingDiscrete(v_prediction, zsnr) + RescaleCFG 0.6 (patched locally in
  `_queue_prompt`). The projection material uses OSL, so render with **Cycles + OSL on the CPU** (Eevee renders black).
  About 17 s per 1216x832 frame at 16 samples.
- **Result:** the palette and wall look carry over to 3 unpainted angles. But the model ignored what the boxes are
  (no recognisable signs, AC unit or door), it painted crates and signs flat onto walls, slanted walls smear, and
  unseen faces render black. The landmark check fails as is.
- **Next round, if kept:** a prompt per object for the landmark boxes, 2 more cameras for slanted walls, and a light
  anime pass per new angle. Drop the route if 5 of 6 landmarks still don't hold.
- Scripts and the painted .blend: `design-data/research/stablegen-alley/` (local only).
