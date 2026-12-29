# Studio departments Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Check every character sheet item by item and part by part, hold any flagged card from the owner, and draw all views on one canvas.

**Architecture:** A per-character inventory (`design-data/<slug>/inventory/<state>.json`) is the single list every checker works from. `tools/parts.py` cuts views into part crops; `tools/part_check.py` runs measured checks (side, colour, tags) and writes the card's `checklist.json`; `tools/review_panel.py` gains Hair, Clothes and Accessories reviewers that see one part's crops beside the main reference. The review build holds cards with open flags. `tools/photo_first/sheet_canvas.py` draws the sheet in one image with the turnaround LoRA.

**Tech Stack:** Python 3.12, pytest, Pillow, numpy/OpenCV and dghs-imgutils in the `qa` venv (`~/.cache/nightwire-qa/bin/python`), ComfyUI (Qwen-Image-Edit 2511 GGUF + LoRAs) on 192.168.10.41.

**Spec:** docs/superpowers/specs/2026-12-22-studio-departments-design.md

## Global Constraints

- Sides in the inventory are the character's own: `right`, `left`, `both`, `centre`. Image side per view: front/tqf: character's left = image right; back/tqb: character's left = image left; side views: decided from the picture (which way the face points), never from the file name.
- Never mirror a view (no `flip` / `ImageOps.mirror` on a sheet view anywhere in the pipeline).
- Severities stay `identity`, `learned`, `cosmetic`; only identity and learned hold.
- Card ids hash `manifest.json`; new card data goes in side files (`checklist.json`), never in the manifest.
- Heavy imports (imgutils, cv2, numpy) stay lazy so `.venv` tests run without the `qa` extra.
- No AI trailers in commits; run the full pytest before each commit.

---

### Task 1: Inventory

**Files:** Create `tools/inventory.py`, `tests/test_inventory.py`

**Interfaces:**
- Produces: `Row(id: str, part: str, item: str, side: str, colour: str | None, source: str)`;
  `load(slug: str, state: str, root: Path = DESIGN_DIR) -> list[Row]`; `save(slug, state, rows, root=DESIGN_DIR) -> Path`;
  `expected_side(side: str, view: str, facing: str | None = None) -> str | None` returning `"image-left"`, `"image-right"`, `"both"`, `"hidden"` or `None` (centre/unknown);
  `PARTS = ("hair", "face", "top", "bottom", "feet", "hands", "accessory")`.

- [ ] Rule for profiles (by construction: from the front, turning the nose to image-left swings the character's right shoulder away and the left shoulder toward the camera): a profile facing image-left shows the character's LEFT side; facing image-right shows the RIGHT side. Profiles return `"visible"` or `"hidden"`.
- [ ] Tests: `expected_side("right","front") == "image-left"`; `("right","back") == "image-right"`; `("left","tqb") == "image-left"`; `("right","side",facing="image-right") == "visible"`; `("right","side",facing="image-left") == "hidden"`; `("both","side",facing="image-left") == "visible"`; `("centre","front") is None`; a profile with `facing=None` returns None. `load` round-trips `save`; `load` rejects an unknown part or side with ValueError naming the row id.
- [ ] Implement as a dataclass plus JSON `{"rows": [...]}`; DESIGN_DIR from `tools.review.__main__.design_dir()`-style lookup (`ROOT/"design-data"`).
- [ ] Run `.venv/bin/python -m pytest tests/test_inventory.py -q`; commit "Inventory: the model-sheet keeper's list, with each detail's expected side per view".

### Task 2: Parts cutter

**Files:** Create `tools/parts.py`, `tests/test_parts.py`

**Interfaces:**
- Produces: `bands(person: tuple[int,int,int,int], head: tuple[int,int,int,int] | None, size: tuple[int,int]) -> dict[str, tuple[int,int,int,int]]` with keys `head, top, bottom, feet` (head = head box padded 25%; top = head bottom to 52% of person height; bottom = 48%-90%; feet = 86%-100%, all clipped, x = person box padded 8%); `facing(head_box, person_box) -> "image-left" | "image-right" | "front"` from the head box centre offset vs person centre (>4% of person width); `cut(path: Path) -> dict` returning `{"size", "person", "head", "boxes": {part: box}}` (lazy imgutils `detect_person`, `detect_heads`); `crop(path, box) -> PIL.Image` at native pixels.
- [ ] Tests on synthetic boxes: band order top-to-bottom, all inside the image, head band contains the head box; facing thresholds both ways.
- [ ] Implement; run tests; commit "Parts cutter: head, top, bottom and feet crops from the person box".

### Task 3: Measured checks and the checklist

**Files:** Create `tools/part_check.py`, `tests/test_part_check.py`

**Interfaces:**
- Consumes: Task 1 `Row`, `expected_side`; Task 2 `cut`, `crop`.
- Produces: `colour_side(rgb: "np.ndarray", hex_colour: str, tol: float = 22.0) -> tuple[str | None, int]` (image side of the matching pixels' centroid vs the crop centre, None under 40 px; count); `delta_e(a_rgb, b_rgb) -> float` (CIE76 in Lab via OpenCV); `dominant(rgb, mask=None) -> tuple[int,int,int]` (median of the brightest half); `check_sheet(views: dict[str, Path], rows: list[Row], ref: Path) -> dict` returning `{"cells": {row_id: {view: "ok"|"wrong side"|"missing"|"hidden"|"unchecked"}}, "notes": {view: [str]}, "colour": {view: {part: float}}}`; `write_checklist(card_dir: Path, result: dict, rows) -> Path` writing `checklist.json` `{"views": [...], "rows": [{"item", "cells": [...]}]}` and merging notes into `checks.json` per file name.
- [ ] Tests (numpy arrays): pink pixels on the left half give `"image-left"`; none gives `(None, 0)`; `delta_e` of identical colours is 0 and black-white > 90; a row whose expected side is image-left but found image-right yields `"wrong side"`; hidden rows give `"hidden"` without looking.
- [ ] CLI: `~/.cache/nightwire-qa/bin/python -m tools.part_check CARD_DIR --who SLUG --state STATE` prints one line per problem and writes the files. Colour threshold `COLOUR_FLAG = 12.0` (CIE76; calibrate later), measured on head/top/bottom/feet dominant colours vs the front view.
- [ ] Run tests; commit "Measured part checks: sides by colour, part colours, written to the card's checklist".

### Task 4: Part reviewers

**Files:** Modify `tools/review_panel.py`; test in `tests/test_review_panel.py`

**Interfaces:**
- Consumes: Task 1 rows, Task 2 crops.
- Produces: `PART_REVIEWERS = {"hair": ["hair", "face"], "clothes": ["top", "bottom", "feet", "hands"], "accessories": ["accessory"]}` (inventory parts each reviewer owns) and crop part per inventory part (`hair`/`face`/`accessory` → head crop unless the row says otherwise; `top`/`hands` → top; `bottom` → bottom; `feet` → feet); `part_brief(reviewer, who, state, crops: dict[str, Path], ref_crops: dict[str, Path], rows, expect: dict[str, dict[str, str]]) -> str`; answers in the existing panel format so `card_notes` works unchanged (`missing`/`different`/`extra` → issue with severity `learned`, or `identity` for hair and face rows).
- [ ] Brief text: one closed question per row per view: "present and matches / missing / different (say how) / extra / not visible from this angle"; expected image side given per view; also "anything in this part that is not on the list (an extra item)".
- [ ] Tests: the brief lists each row once per view, names the expected image side, and never contains the words "character's left/right"; PLAIN gains Hair, Clothes, Accessories.
- [ ] CLI: `python -m tools.review_panel partbrief REVIEWER SLUG:STATE --views DIR --out DIR` writes crops (native pixels) and the brief.
- [ ] Run tests; commit "Hair, Clothes and Accessories reviewers: one part at a time beside the main reference".

### Task 5: The gate and the checklist on cards

**Files:** Modify `tools/review/producers.py` (experiments), `tools/review/__main__.py` (print held), `tools/review/inbox.html` (grid); tests in `tests/test_review_gate.py`

**Interfaces:**
- Produces: `held(folder: Path, answered: bool) -> list[str]`: the reasons a card is held: open identity/learned notes from continuity, model, hair, clothes or accessories (`review_panel.card_notes`), and any `"wrong side"`/`"missing"` cell in `checklist.json`; empty when the card is answered, or has a `question` file. `experiments()` skips held cards; build prints `held: <folder>: <n> reasons`. `extra["checklist"]` = the checklist file content.
- [ ] Tests: a folder with a continuity learned note and no verdict is held; the same with a verdict is not; a `question` file releases it; a checklist "wrong side" cell holds it.
- [ ] Page: a small table under the automatic checks: rows = items, columns = views, cells ✓ ✗ ↔ (wrong side) – (hidden) · (unchecked); fits a phone (font 12px, horizontal scroll inside the card only).
- [ ] Run tests (`pytest`, `node --test tools/review/session.test.mjs` if touched); commit "Review gate: flagged cards wait for the lead; cards show the item-by-view checklist".

### Task 6: Staff room departments

**Files:** Modify `tools/review/staff.py`, `tests/test_review_staff.py`

- [ ] STAFF entries gain a department; new members: keeper ("Model-sheet keeper", Design), hair, clothes, accessories (Checking), measure renamed in words to include sides and colour (Colour and finishing). Departments in order: Direction (director, lead), Design (keeper), Drawing (model, layout, style, acting), Checking (continuity, hair, clothes, accessories), Colour and finishing (colour, measure), Second opinion (nuc, loops). The page groups cards under department headings; each card keeps its score line.
- [ ] Test: every STAFF member appears once under exactly one department; departments in that order.
- [ ] Commit "Staff room: the studio as departments, with the new checkers".

### Task 7: One-canvas sheets

**Files:** Create `tools/photo_first/sheet_canvas.py`; modify `narrator/design_sheets.py` (`edit_workflow` gains `loras: tuple[tuple[str, float], ...] = ()`, `size: tuple[int,int] | None`); test in `tests/test_design_sheets.py`

- [ ] `edit_workflow(..., loras=(("character-turnaround-sheet-qwen-edit-2511.safetensors", 1.0),))` chains extra LoraLoaderModelOnly nodes after the lightning LoRA; with `size` the output latent is an `EmptySD3LatentImage`-sized canvas via `ImageScale` of the input onto a padded canvas (input 600x1080, output 3000x1080 per the LoRA card). Test: the workflow holds each LoRA once in a chain and the sampler's model input is the last one.
- [ ] Script: `sheet_canvas.py WHO:OUTFIT SEED...` uploads the main reference (front edit from `qedit/front-<FRONT>.png` when FRONT is set), prompt `"Character turnaround sheet. <KEEP> <GROUND>. Empty hands, no props."`, writes `turn-1216/<who>/<outfit>/canvas/<seed>.png`, stretches width by 1.2 (LoRA card), then cuts panels by person boxes into `canvas/<seed>/<n>.png` with each panel's facing from Task 2.
- [ ] Run on Rin through `gentle.py`; commit "One-canvas turnaround sheets with the turnaround add-on".

### Task 8: Rin end to end, docs

- [ ] Draft Rin's inventory with a subagent from her main reference and design text; check it; save.
- [ ] Calibrate: run Task 3 on Rin's rejected v4/v5 card folders; it must flag her undercut side in back/side, the sleeve hardware and knee pads mismatch, and trouser colour. Tune bands/thresholds until it does without flagging her front.
- [ ] Draw Rin with Task 7; check, panel (model, continuity, style, hair, clothes, accessories) plus measured checks; card only when the gate passes.
- [ ] Docs: `docs/character-pipeline.md` (inventory, never mirror, one canvas, gate), staff page republished, ledger and now.md updated; full pytest; push.
