# Face Import Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Players can start their Nightwire character from a photo of their own face, and anyone with a link can get their
face put into up to 3 pictures they like, in each picture's own style, both behind a flag that stays off until the owner
opens it.

**Architecture:** Both live in the existing creator service (`tools/character_creator.py`, standard library only), which
already has private links, a one-at-a-time ComfyUI worker, the content filter and owner delete. Every picture operation
(depth map, mask, paste) happens inside the ComfyUI workflow, so nothing but the uploaded JPEGs and the results is ever
stored. Workflow builders live in a new pure module `narrator/face_import.py`.

**Tech Stack:** Python 3.14 standard library (creator), ComfyUI workflows (Qwen-Image-Edit-2511 GGUF, NoobAI-XL v-pred,
`DepthAnythingV2Preprocessor`, core mask nodes), Ollama `qwen3-vl:4b`, plain HTML/JS page like `tools/character_creator.html`.

**Spec:** `docs/superpowers/specs/2026-12-22-face-import-design.md`, which extends
`docs/superpowers/specs/2026-12-02-player-character-prep-design.md` section 4. Read both.

## Global Constraints

- The creator stays standard library only (it runs in a bare python container). No PIL, numpy or requests in
  `tools/character_creator.py` or anything it imports.
- Flag: environment variable `NIGHTWIRE_PHOTOS=1` turns photo routes on. Off (unset) = every photo route answers 404 and
  pages hide the photo options. Default off.
- Uploads: JPEG only (starts `FF D8 FF`, ends `FF D9`). Face photos ≤ 1024 px on the long side and ≤ 1.5 MB; pictures for
  face-in-picture ≤ 2048 px and ≤ 3 MB. Width and height are read from the JPEG SOF marker with the standard library.
  1-3 face photos; 1-3 pictures.
- Stored names are random (`uuid4().hex + ".jpg"`), never the uploader's file name. ComfyUI input names are random too
  (the existing `source` upload already does this).
- Consent is required before any upload: the body carries `{"consent": {"own_face": true, "adult": true, "stored": true}}`
  once per character or picture session; the record stores `consent_at`. A missing or false field = 400.
- Photos and face-in-picture results are deleted on the delete button, at lock-in (face photos only) and 30 days after
  upload (daily purge in the worker tick). `from_photo = true` stays on a character for good.
- `from_photo` characters always get the general rating and these extra negatives:
  `nude, nsfw, cleavage, revealing clothes, see-through, suggestive, lighter skin`.
- Never read or store age, gender or ethnicity from a photo. Skin tone is the player's own swatch answer.
- No face embeddings or geometry are computed or stored anywhere.
- Commit messages: plain, no AI trailers or footers.

---

## File Structure

- Create `narrator/face_import.py`: pure workflow builders and the attribute vocabulary.
- Modify `tools/character_creator.py`: photo store, consent, purge, attributes, photo rounds, picture sessions, routes.
- Modify `tools/character_creator.html`: the optional photo step.
- Create `tools/face_picture.html`: the face-in-picture page, served by the creator at `/create/face/`.
- Tests: `tests/test_face_import.py` (new), `tests/test_character_creator.py`, `tests/test_character_creator_api.py`,
  `tests/test_character_creator_page.py`.

---

### Task 1: Workflow builders and vocabulary (`narrator/face_import.py`)

**Interfaces (produces):**
- `VOCAB: dict[str, list]` and `attribute_tags(a: dict) -> list[str]`: copy `VOCAB`, `TAG` and `tags()` from
  `tools/photo_first/face_trial.py` (the trial uses them as written). Unknown or out-of-vocabulary values are dropped, not
  raised.
- `attribute_schema() -> dict`: the JSON schema `face_trial.attrs()` sends to Ollama.
- `FROM_PHOTO_NEGATIVE: str` (the Global Constraints list).
- `photo_start_workflow(method: str, positive: str, negative: str, seed: int, photo: str = "") -> dict`:
  - `method="A"`: NoobAI img2img from the photo (denoise 0.65) with `noob_sdxl_controlnet_depth.safetensors` at 0.7 until
    0.7, the depth map made inside the graph by `DepthAnythingV2Preprocessor` from the loaded photo. Start from
    `narrator.design_sheets.candidate_workflow(positive, negative, seed)` and wire it like `face_trial.anime_wf`, sized
    896x1152.
  - `method="B"`: Qwen-Image-Edit-2511 photo→anime (`narrator.design_sheets.edit_workflow` with `face_trial.EDIT_B`), its
    decoded image scaled to 896x1152 and repainted by the NoobAI graph of method A at denoise 0.5 (depth from the edited
    image). One workflow, node ids not clashing.
  - The photo `LoadImage` node id is `"40"` in both (the creator's existing upload slot). `SaveImage` prefix
    `character_creator/c`.
- `face_picture_workflow(picture: str, face: str, box: tuple[float, float, float, float], seed: int) -> dict`:
  - `face_trial.two_picture_wf` (picture node `"40"`, face node `"41"`), then the decoded edit scaled back to the picture's
    size (`GetImageSize` + `ImageScale`), and pasted over the original with `ImageCompositeMasked` through a mask that is
    0 everywhere and 1 in `box` grown for hair (x by 60% of the box width each side, up by 90% of its height, down by
    50%), feathered by a sixth of the box width (`SolidMask`, `MaskComposite` add, `FeatherMask`). `box` is fractions
    (x0, y0, x1, y1) of the picture; the builder needs the picture's pixel size, so the signature also takes
    `size: tuple[int, int]` as the last argument.
  - `SaveImage` prefix `character_creator/f`.

- [ ] Tests in `tests/test_face_import.py`: tags match the trial's for the two cases in its docstring run; every link in
  every workflow points at an existing node (pattern: `tests/test_design_sheets.py` line ~660); method A has the depth
  preprocessor and ControlNet; method B has the Qwen UNet and a NoobAI checkpoint; denoise 0.65 / 0.5; the face-picture
  mask box maths for a known box and size; an unknown method raises `ValueError`.
- [ ] Implement, run `python -m pytest tests/test_face_import.py -q`, commit.

### Task 2: Photo store, consent, flag and purge (creator backend)

**Interfaces:**
- `Creator(..., photos: bool = False)`; `make_server` routes only when `creator.photos`.
- `Creator.add_photo(cid, body) -> dict`: body `{"consent": {...}, "photo": "<base64 JPEG>"}`; validates as Global
  Constraints; stores under `<character dir>/photos/<random>.jpg`, at most 3 (a 4th = 400); sets `from_photo`,
  `consent_at`, `photo_at` (first upload). Player characters only; not after lock.
- `Creator.delete_photos(cid) -> dict`: removes the folder, keeps `from_photo`.
- `lock()` also deletes photos.
- `Creator.purge(now)`: deletes photos (and Task 4's picture sessions) older than 30 days; called from `tick()` at most
  once an hour.
- `get()` view gains `photos: n`, `from_photo`, `photo_days_left`.
- Routes (POST JSON, same origin/JSON guards): `characters/<cid>/photo` (add), `DELETE characters/<cid>/photo`.
  `MAX_BODY` stays 16 KiB for every other route; photo routes allow 4.5 MiB.
- `_jpeg_size(data: bytes) -> tuple[int, int]` (standard library SOF parse), raising `BadRequest`.

- [ ] Tests: flag off = 404; consent missing = 400; non-JPEG, too big, too many = 400; NPC = 403/400; lock deletes; purge at
  30 days and not at 29; `from_photo` survives delete; JPEG size parse on a real tiny JPEG (make it in the test with
  `base64` constant bytes).
- [ ] Implement, run the creator tests, commit.

### Task 3: Attributes and photo candidates

**Interfaces:**
- `Creator.read_photo(cid) -> dict`: sends the first photo to Ollama `/api/chat` with `qwen3-vl:4b`, `attribute_schema()`,
  temperature 0 (the creator already takes `--ollama`; add a `vision(image_b64, prompt, schema)` call to the `Comfy`
  client class in `tools/image_studio.py` or a small helper in the creator). Returns `{"attributes": {...},
  "tags": [...]}` and stores them on the record as `photo_attributes`. Ollama down = 502 with a friendly message; the
  player can skip.
- `Creator.generate_from_photo(cid, note="") -> dict`: a candidates round whose items use
  `photo_start_workflow(PHOTO_METHOD, pos, neg, seed)`, with `item["source"]` = the first photo's file name (the existing
  `_submit` upload path, generalised so `source` can be a photo under `photos/`). `pos` = the player's confirmed look
  answers as today plus `attribute_tags` of `photo_attributes` the player kept; `neg` += `FROM_PHOTO_NEGATIVE`; rating
  forced general.
- `PHOTO_METHOD = "A"` constant (the trial may change it; one line).
- Action names: `read_photo`, `generate_photo` in `PUBLIC_ACTIONS`, only when photos are on.

- [ ] Tests with the existing fake Comfy / fake Ollama patterns in `tests/test_character_creator.py`: the round has
  `CANDIDATES_PER_ROUND` items using node 40 with the uploaded random name; negatives contain the from-photo list; a
  character without a photo = 400; attributes stored; out-of-vocabulary answers from the model dropped.
- [ ] Implement, run tests, commit.

### Task 4: Face-in-picture sessions

**Interfaces:**
- A session is a record with `kind = "picture"` (not listed with characters, not exportable), created by
  `POST /create/api/pictures` with the consent body; returns its private id.
- `add_face(pid, body)` (≤3, face photo rules), `add_picture(pid, body)`: body `{"picture": b64, "box": [x0,y0,x1,y1]}`
  (fractions, 0 ≤ x0 < x1 ≤ 1, same for y; the box must be at least 2% of each side), ≤3 pictures, picture rules.
- `make(pid)`: enqueues one batch: for each picture, 3 tries with `face_picture_workflow` using the first face photo
  (later faces are only extra references the person can choose: `make` takes optional `face` index). Item uploads: node
  40 = picture, node 41 = face; generalise `_submit` from one `source` to `uploads: {node_id: file name}`.
- `keep(pid, name)` marks a result kept; results are served like character images; `DELETE pictures/<pid>` removes all.
- Purge at 30 days (Task 2's purge).
- Results of a picture session always get the general-rating guard: none possible in-graph, so the page says results are
  reviewed by the owner (the owner list shows sessions with thumbnails and a delete button).

- [ ] Tests: consent, limits, box validation, the batch's items and uploads, results served only with the right id,
  owner list and delete, purge.
- [ ] Implement, run tests, commit.

### Task 5: Pages

- `tools/character_creator.html`: when `options().photos` is true, an optional "Start from a photo" step before Look:
  one-screen "what happens to your photo" panel (own face, 18+, stored on the owner's server, deleted at lock-in or in 30
  days, delete any time), consent checkboxes, file input, a square-ish head-and-shoulders crop in a `<canvas>`, re-encode
  to JPEG ≤1024 px (canvas `toBlob("image/jpeg", 0.9)` drops metadata), upload, then "Read my photo" pre-fills the Look
  swatches from `photo_attributes` (the player can change any), then "Make from my photo". A "delete my photo now" button
  and "deleted in N days" line. Skin tone is never pre-filled.
- `tools/face_picture.html` served at `/create/face/` (and its private session at `/create/face/?s=<id>`): consent, add
  up to 3 face photos and up to 3 pictures, on each picture the person drags a box over the face to replace (reuse the
  review page's box drawing idea: fractions of the picture), Make, results grid with Keep/download, Delete everything.
  Phone first; one screen per step.
- `options()` gains `photos: bool`.

- [ ] Tests in `tests/test_character_creator_page.py` style: photo step absent when the flag is off; consent text present;
  no skin pre-fill code path; face page served at `/create/face/`.
- [ ] Implement, run the full suite (`python -m pytest tests/ -q`), commit.

### Task 6: Deploy dark, docs

- Deploy the creator to gpu-box with `NIGHTWIRE_PHOTOS` unset (homelab-ops `gpubox/character-creator`), check the routes
  404 and the pages hide the photo options.
- Add a "Your face in a picture" tile to `/tools/` marked "coming soon" until the flag is on.
- `docs/character-pipeline.md`: a short "Photos" section (rules, flag, gates). `ROADMAP.md` line under the 12-02 item.
- [ ] Commit, push; homelab-ops PR.
