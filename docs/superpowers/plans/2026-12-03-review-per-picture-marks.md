# Review: answer per picture, boxes on the spot — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let the owner answer each picture on a review card (Keep / Needs a fix / Reject + note) and drag boxes with notes over problem spots, and let me turn those boxes into area fixes and LoRA training-set exclusions.

**Architecture:** The existing verdict store record gains `parts` (per picture URL). The server validates it and, on save, derives the card verdict, so every existing reader keeps working. The build writes `sources.json` (picture URL → source PNG). `tools/review/marks.py` turns parts into boxes in source pixels for the CLI and for `lora_data.py`. The page (`inbox.html`) gets per-picture controls and a box-drawing layer in the viewer.

**Tech Stack:** Python stdlib http server (`tools/design_picks.py`), PIL, plain JS in one HTML file, pytest.

**Spec:** `docs/superpowers/specs/2026-12-03-review-per-picture-marks-design.md`

## Global Constraints

- No new dependencies. Plain JS in `tools/review/inbox.html`, with the same look and keys as now.
- Every existing reader of a card's answer must keep working unchanged: `verdict` stays keep, fix or reject on a saved card.
- Box coordinates are fractions (0–1) of the picture.
- Limits: at most 64 parts; at most 20 marks per part; part note up to 500 characters (MAX_NOTE); mark note up to 200 characters.
- A part with verdict fix needs its own note or at least one mark with a note.
- Nightwire commits never carry Co-Authored-By or any AI trailer.

## Review Focus

- A whole-card K, F or R on the list after a draft: it replaces the record (the parts are dropped) and must still save. Tested in Task 1.
- An old record with no `parts` (every verdict saved so far) must read and render exactly as before. Tested in Tasks 1 and 3.
- A box dragged past the edge of the picture: the page clamps it to 0–1, and the server refuses anything outside. Tested in Task 1.
- A picture URL in the store with no entry in `sources.json` (a card built before this change): the marks tool says so and carries on. Tested in Task 2.
- A body larger than the old 4 KB limit (18 pictures with boxes) must save. Tested in Task 1.

---

### Task 1: Store accepts parts and derives the card verdict

**Files:**
- Modify: `tools/design_picks.py` (`MAX_BODY`, `validate_image`, plus a new `card_verdict`)
- Test: `tests/test_design_picks.py`

**Interfaces:**
- Produces: `card_verdict(parts: dict) -> tuple[str, str]`, which returns (verdict, note).
- Produces: the record shape `{"verdict": str|None, "note": str, "parts": {url: {"verdict", "note", "marks": [{"x","y","w","h","note"}]}}}`.

- [ ] **Step 1: Write the failing tests.** In `tests/test_design_picks.py`:
  - `test_card_verdict_from_parts`:
    - all parts keep → `("keep", "")`;
    - all parts reject → `("reject", "")`;
    - `{a: keep, b: fix, c: reject}` → `("fix", "2 of 3 pictures need a fix")`.
  - `test_parts_draft_and_save(api)`:
    - PUT `{"parts": {"/review/media/x.jpg": {"verdict": "fix", "marks": [{"x": .1, "y": .1, "w": .2, "h": .2, "note": "chest too big"}]}}}` → 200. The stored record has `verdict` None and the parts kept, with an empty part note allowed.
    - The same body plus `"save": true` → stored `verdict == "fix"` and `note == "1 of 1 pictures need a fix"`.
  - `test_parts_are_validated(api)`, parametrised. Each case → 400 and nothing saved:
    - a mark with `x + w > 1`;
    - 21 marks;
    - 65 parts;
    - a part verdict `"original"`;
    - a fix part with no note and no mark note;
    - a mark note of 201 characters.
  - `test_a_big_parts_body_saves(api)`: 18 parts with 5 marks each, each mark note 100 characters, body over 4096 bytes → 200.
  - `test_whole_card_answer_replaces_a_draft(api)`: a draft with parts, then PUT `{"verdict": "keep"}` → the stored record has no `parts`.

- [ ] **Step 2: Run the tests and confirm they fail.** Run `.venv/bin/python -m pytest tests/test_design_picks.py -q`. Expected: the new tests fail.

- [ ] **Step 3: Implement.**
  - Raise `MAX_BODY` to 65536.
  - Add `card_verdict(parts)`. Note format: `f"{n} of {len(parts)} pictures need a fix"`, where n counts fix and reject parts.
  - In `validate_image`: when `parts` is present, validate it under the Global Constraints limits. Part keys are strings of 1–300 characters. Mark x, y, w and h are numbers with x, y ≥ 0, w, h > 0, x + w ≤ 1 + 1e-6 and y + h ≤ 1 + 1e-6. Return `{"verdict": None, "note": "", "parts": ...}`, or, with `save: true`, the verdict and note from `card_verdict`. The body's own verdict and note are ignored when parts are present.
  - Without `parts`, behaviour is unchanged.

- [ ] **Step 4: Run all of `tests/test_design_picks.py` and confirm everything passes.**

- [ ] **Step 5: Commit:** `Review store: an answer per picture, with boxes`.

### Task 2: Source map and the marks reader

**Files:**
- Modify: `tools/review/registry.py` (`web_copy` records the source; a new `write_sources`)
- Modify: `tools/review/__main__.py` (`build` writes `sources.json`; a new `marks` subcommand)
- Create: `tools/review/marks.py`
- Test: `tests/test_review_marks.py`

**Interfaces:**
- Consumes: the record shape from Task 1.
- Produces:
  - `registry.SOURCES: dict[str, str]` (URL → source path);
  - `write_sources(site: Path) -> Path`, which writes `site/sources.json`;
  - `marks.Mark` (dataclass: `card`, `url`, `source: Path | None`, `verdict`, `note`, `box: tuple[int, int, int, int] | None` in source pixels as x0, y0, x1, y1, `box_note`);
  - `marks.fix_marks(store: dict, sources: dict) -> list[Mark]`;
  - `marks.boxes_by_source(ms: list[Mark]) -> dict[Path, list[tuple]]`.
  - A fix or reject part with no marks yields one Mark whose box is the whole picture.

- [ ] **Step 1: Write the failing tests** in `tests/test_review_marks.py`:
  - `test_web_copy_records_its_source(tmp_path)`.
  - `test_fix_marks_scale_boxes_to_source_pixels(tmp_path)`: on a 1000×500 PNG, mark `{x: .1, y: .2, w: .3, h: .4}` → box `(100, 100, 400, 300)`.
  - `test_a_fix_without_boxes_marks_the_whole_picture`.
  - `test_keep_parts_and_plain_verdicts_are_ignored`.
  - `test_unknown_url_gives_source_none_and_no_crash`.

- [ ] **Step 2: Run the tests and confirm they fail.**

- [ ] **Step 3: Implement.**
  - `web_copy` sets `SOURCES[url] = str(src)` on every call.
  - `build` calls `write_sources(site)` after `write_items`.
  - `marks` subcommand, `python -m tools.review marks [--card ID]`:
    - it fetches the store through `_fetch_images()` and reads `design-data/review/_site/sources.json`;
    - it prints one block per picture: card, source, verdict, note;
    - it prints one line per box with its note and `--shape x0,y0 x1,y0 x1,y1 x0,y1`.

- [ ] **Step 4: Run the tests and confirm they pass.** Run `.venv/bin/python -m pytest tests/test_review_marks.py tests/test_review_registry.py tests/test_review_cli.py -q`.

- [ ] **Step 5: Commit:** `Review: source map and marks reader for area fixes`.

### Task 3: The page, with per-picture answers and boxes

**Files:**
- Modify: `tools/review/inbox.html`

**Interfaces:**
- Consumes: the Task 1 API. A draft is `PUT {parts}`; saving the card is `PUT {parts, save: true}`.

- [ ] **Step 1: Card state.**
  - `done(it)` now requires `verdicts[it.id]?.verdict`, so a draft is not done.
  - Each picture is keyed by its frame URL (`frames(it)[i].url`), for own files and compare sheets alike.

- [ ] **Step 2: Per-picture row in the viewer.**
  - In one-at-a-time mode only, a row shows Keep / Needs a fix / Reject for this picture, plus a note input.
  - In the viewer, K, F and R act on the picture on screen. Shift+K is Keep the rest.
  - The footer shows counts ("6 keep · 1 fix · 11 not yet"), a **Keep the rest** button and a **Save card** button. Save card is enabled once every picture has an answer.
  - Each change saves a draft right away. Keep the rest fills in Keep for every picture still unanswered, then saves the card.
  - The whole-card row stays on the list.

- [ ] **Step 3: Boxes.**
  - When the picture's answer is fix and it is an image, wrap the img in a `position: relative` span with an overlay. Pointer down, move and up draw a box in fractions of the img's rendered rectangle, clamped to 0–1. Boxes smaller than 1% on either side are ignored.
  - Boxes are numbered. Each one has a note input and a ✕ in the footer list. Clicking a box focuses its input. A note saves on Enter or blur.
  - Click-to-zoom is off while marking.
  - Videos and audio get answers only, no boxes.

- [ ] **Step 4: Badges.**
  - Strip thumbnails show ✓, ! or ✗ for each picture's answer.
  - A list card with a draft shows "Draft: 6 keep · 1 fix · 11 not yet".
  - "Your answer" lines are unchanged.

- [ ] **Step 5: Verify in a browser.**
  - Start a scratch server: `/review/` serves a fresh `python -m tools.review build` site, and `/designs/api/` goes to a local `design_picks.make_server` on a temp store.
  - In Chrome, open a character card and check:
    - mark one picture fix with two boxes and notes;
    - reload: the draft is still there;
    - Keep the rest saves the card;
    - the store shows `verdict: "fix"` and the parts;
    - Undo clears it;
    - an old plain-verdict card still shows its answer.
  - Check the console for errors.

- [ ] **Step 6: Commit:** `Review page: answer each picture, box the problem spot`.

### Task 4: LoRA set skips marked panels

**Files:**
- Modify: `tools/photo_first/lora_data.py`
- Test: `tests/test_lora_data_marks.py`

**Interfaces:**
- Consumes: `marks.fix_marks` and `marks.boxes_by_source` (Task 2).
- Produces: `hit(boxes: list[tuple], crop: tuple) -> bool`, true when any box overlaps the crop rectangle.

- [ ] **Step 1: Write the failing tests:**
  - `test_hit_overlap_and_miss`.
  - `test_strip_offsets`: on `headangles.png`, a box over the second panel hits only that subfolder image. Panels are laid left to right in `HEAD_ANGLES` and `BODY_VIEWS` order, at their own widths (`join_strip`).

- [ ] **Step 2: Implement.** `build()` takes `boxes: dict[Path, list]` and skips, printing `skipped <file> panel <n>: <note>`:
  - the portrait, when the portrait is boxed;
  - an expression panel whose crop is hit;
  - a headangles or views image whose strip slot is hit;
  - a turnaround figure whose crop is hit;
  - a kept still whose source is boxed.

  `__main__` builds the boxes from the store and `sources.json`. With no `sources.json` it warns and goes on unfiltered.

- [ ] **Step 3: Run the tests and confirm they pass.**

- [ ] **Step 4: Commit:** `LoRA data: leave out panels the owner boxed`.

### Task 5: Deploy and record

- [ ] **Step 1: Run the full suite.** Run `.venv/bin/python -m pytest -q`. Expected: everything passes.
- [ ] **Step 2: Deploy the store.** On gpu-box:
  - back up the deployed copy: `cp ~/anvil-deploy/stack/design-picks/design_picks.py{,.bak-20261203}`;
  - copy the new file over;
  - restart: `docker compose restart design-picks` in `~/anvil-deploy/stack`.
  - Check: a GET of `/designs/api/images` still returns the old verdicts.
- [ ] **Step 3: Publish the page.** Run `python -m tools.review build`, then the printed rsync. Load `:8080/review/` and open one card to check.
- [ ] **Step 4: Record it.**
  - Add one line to the AI Lab reviews section of `CLAUDE.md`: per-picture parts, and `python -m tools.review marks`.
  - Add a decisions entry.
  - Commit and push.
