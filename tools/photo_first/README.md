# Photo-first test scripts

The owner's photo-first method: paint a realistic person into the background plate first, then repaint the photo in the anime style.

- `v1_whole_plate.py` - photo by img2img over the whole plate (RealVisXL, denoise 0.75), then a plain NoobAI anime pass with a depth ControlNet at denoise 0.55 or 0.70. **The owner's favourite results came from this version** (2026-11-16); **Locked: anime pass at denoise 0.70** (owner picked #3 - the stronger repaint - in desk, bed and bar). Depth ControlNet 0.7 until 70%, NoobAI base recipe, photo img2img 0.75.
- `v2_house_look.py` - same photo, finished with the locked "medium dark" house recipe (kept).
- `v3_masked.py` - photo painted only inside a soft mask so the room stays exactly the plate (rejected 2026-11-17: see-through people where bright lights sit under the soft mask edge).
- `v4_new_shots.py` - 12 new character/location shots on the v3 photo step plus the house anime pass and a hands pass.
- `gentle.py` - wrapper that keeps the laptop GPU cool: pause at 74°C until 62°C, rest 45 s after every job.

Run from the repo root: `.venv/bin/python tools/photo_first/gentle.py tools/photo_first/v1_whole_plate.py stage1 desk`. Outputs go to `tools/photo_first/out/` (git-ignored). `URL` points at the old laptop GPU box; change it when the 4U box is up.
- `v5_guided.py` - (2026-11-28) the pose is set first: a grey library figure is placed on the plate (sized by the plate's camera, with what stands in front of it cut away) and its OpenPose skeleton + depth steer the photo step through ControlNet Union ProMax (`xinsir-union-sdxl-promax.safetensors`, Apache-2.0); the anime step is v1's locked recipe. Fixes Rin sitting inside her desk. `guides` → check board.png, `photo SHOT` → pick a photo, `anime SHOT SEED`.
- `v6_posed_anime.py` - (2026-11-28) the anime step keeps the pose: the grey figure's own skeleton (not one detected on the photo, which puts a face on the back of the head) guides NoobAI through `noob_openpose_pre`; back views drop eye words and forbid a face. `pose_check.py` (QA venv) flags a result that is not where the figure was, the wrong size, not from behind, or has extra people.
- `v7_measured.py` - (2026-11-28) figures sized from a measured thing in the plate (a `ruler`: two points on something of known size at the figure's distance) instead of the guessed 1.5 m camera, which made Saeko half size on the bar stool. Then v5 photos and the v6 anime step. Owner: "character height and body proportion in relation to the environment".
- `v8_overnight.py` - (2026-11-29) overnight batch of 7 story stills on the v7 recipe (one per cast member, non-frontal, measured rulers); every result is a Dailies card `overnight-<shot>`. The pose check flags profile shots as "not from behind" by mistake (Jun).
- `v9_zimage.py` - (2026-11-29) model test: Z-Image-Turbo + Fun ControlNet Union 2.1 lite (pose then depth) as the photo step, v8 guides and v6 anime step unchanged. Much better prompt adherence (phone in hand, eating a skewer, leaning on the machine); cards `zimage-<shot>`. Run `v8` first: v9 reuses its guides.
