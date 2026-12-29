# Studio Checks and Review Panel Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every character sheet view and expression panel passes measured checks and a panel of narrow, blind reviewers
before it reaches the owner, and every character emotes in their own recorded way.

**Architecture:** `tools/sheet_check.py` measures each take on CPU (deepghs detectors + EVA02 tagger) and judges it with
pure functions; calibration against past owner verdicts decides which checks may hold a take back. `tools/review_panel.py`
writes one brief per reviewer (only the inputs that reviewer may see), validates and stores their answers, and turns
identity/learned issues into card notes; the lead artist dispatches each brief to a fresh subagent, and
`tools/nuc_juror.py` sends the Model and Continuity briefs to Qwen3-VL on the NUC. Per-character expression sets live in
each design TOML and drive the expression sheet, the export and the Acting reviewer.

**Tech Stack:** Python 3, Pillow, dghs-imgutils + onnxruntime (QA venv `~/.cache/nightwire-qa`), Ollama HTTP API on the
NUC, pytest.

**Spec:** `docs/superpowers/specs/2026-12-21-studio-checks-design.md`, plus `docs/character-expressions.md` (draft sets).

## Global Constraints

- CPU only for checks; the 4070 renders. Measurements run in `~/.cache/nightwire-qa/bin/python`; tests run in `.venv` with
  measurements faked (imgutils imported lazily inside `measure`).
- No new downloads beyond the imgutils models already cached and `qwen3-vl:30b` already on the NUC.
- Fits the review registry: per-picture notes go in the card folder's `checks.json` (`{file: {"notes": [...]}}`), which
  `tools/review/producers.py` already reads; extra keys (`numbers`, `held`) are allowed and ignored there.
- A check may hold a take only with at least 10 owner-kept views of that view type and zero flags on them; colour checks
  calibrate on pier-recipe views only; the face rule holds on back views only, tqb gets a flag at most.
- Reviewers never see the lead artist's lean, notes, method or another reviewer's answer. Severity: `identity` and
  `learned` hold a take; `cosmetic` is listed at most (owner 2026-12-21: small differences don't matter unless they hurt
  future images).
- Cards: plain words, one short line of check results; no new review rounds for the owner. Nothing in use changes without
  the owner's Keep. Never delete; held takes stay on disk with reasons.
- Expression edit words are face-only (brows, eyes, mouth, head tilt): "words the edit model reads are words it draws"
  (`expression_edit_prompt` docstring). Props, hands and places stay out of them.
- Full `python -m pytest tests/` before each commit; commit by path; no AI trailers; push the branch, never merge PR #2.

## Review Focus

1. A design with no `expressions` field (most locations, older characters): expression sheets and the export must behave
   exactly as today (shared EXPRESSIONS / AI_EXPRESSIONS). Test in Task 1.
2. A take whose tagger vocabulary lacks a detail word (Jun's "thick gold chain necklace"): listed as unchecked, never
   counted as passed or missing. Test in Task 2.
3. A whole-card Redo/Keep with no per-picture verdicts and no boxes (Rin, Kenji, Mei on 2026-12-21): calibration must use
   the card verdict for every view and never count a boxed view as kept. Test in Task 3.
4. A reviewer answer that is not valid JSON or names a view that was not on the card: rejected with a message, nothing
   stored. Test in Task 4.
5. The NUC is down or slow (Ollama timeout): the juror reports "NUC unavailable" and the card is made without it, never a
   crash or a silent pass. Test in Task 6.

---

### Task 1: Per-character expression sets in the design

**Files:**
- Modify: `narrator/designs.py` (Design fields, `_ORDER`, `_ART`, validate)
- Modify: `narrator/design_sheets.py` (`expressions_for`, `expression_prompts`, `expression_edit_prompt`)
- Modify: `tools/export_character_art.py` (`faces`)
- Modify: `tools/design_studio.py:389` (pass the description)
- Test: `tests/test_designs.py`, `tests/test_design_sheets.py`, `tests/test_export_character_art.py`

**Interfaces:**
- Produces: `Design.expressions: list[str]`, each `"moods/Label: face words"` (moods comma-separated from
  `MOODS` in export_character_art: neutral, smile, angry, surprised, sad, smirk; every mood in exactly one entry);
  `Design.expression_tell: str`; `Design.expression_never: list[str]` (booru tags).
- Produces: `parse_expression(entry: str) -> tuple[list[str], str, str]` (moods, label, face words) in `narrator/designs.py`.
- Produces: `expressions_for(d) -> tuple[tuple[str, str], ...]` unchanged shape: `(label, face words)` from the design when
  set, else today's lists. `expression_edit_prompt(label, marks=(), words: str | None = None)` uses `words` when given.
- Produces: `faces(sheet_png, d) -> dict[str, bytes]` (takes the design dict from the export instead of `android`).

- [ ] **Step 1: Write the failing tests**

```python
def test_expressions_round_trip_and_validate(tmp_path):
    d = _character(expressions=["neutral/Neutral: level, half-lidded, mouth closed",
                                "smile,smirk/Trying to smile: both mouth corners lift evenly, eyes unchanged",
                                "angry/Processing: eyes unfocused to one side", "surprised/Listening: head tilted a few degrees",
                                "sad/Almost sad: lids a little lower, mouth unchanged", "/Worried: blank face, eyes looking down"],
                   expression_tell="a smile that stops at the mouth", expression_never=["laughing", "open mouth", "tears"])
    save_design(d, tmp_path / "x.toml")
    assert load_design(tmp_path / "x.toml").expressions == d.expressions
    assert parse_expression(d.expressions[1]) == (["smile", "smirk"], "Trying to smile", "both mouth corners lift evenly, eyes unchanged")

def test_expressions_must_cover_each_mood_once():
    with pytest.raises(ValueError, match="angry"):
        validate(_character(expressions=["neutral/N: a", "smile,smirk/S: b", "surprised/U: c", "sad/D: e"]))
    with pytest.raises(ValueError, match="smile"):
        validate(_character(expressions=["neutral/N: a", "smile/S: b", "smile,smirk/T: b", "angry/A: c", "surprised/U: c", "sad/D: e"]))

def test_expressions_for_uses_design_then_falls_back():
    assert expressions_for(_character(expressions=HACHI))[1] == ("Trying to smile", "both mouth corners lift evenly, eyes unchanged")
    assert expressions_for(_character(tags="android")) == AI_EXPRESSIONS
    assert expressions_for(_character()) == EXPRESSIONS

def test_never_words_join_the_expression_negative():
    neg = expression_prompts(_character(expressions=HACHI, expression_never=["laughing", "tears"]))[0][2]
    assert "laughing" in neg and "tears" in neg

def test_edit_prompt_uses_own_words():
    assert "both mouth corners lift evenly" in expression_edit_prompt("Trying to smile", words="both mouth corners lift evenly")

def test_faces_maps_moods_from_design():
    labels = ["Neutral", "Trying to smile", "Processing", "Listening", "Almost sad", "Worried"]
    out = faces(_grid(labels), {"expressions": HACHI})
    assert set(out) == set(MOODS)  # smile and smirk both crop "Trying to smile"
```

(`_character`, `_grid`, `HACHI` are small helpers in the test files; `_grid` already exists in
`tests/test_export_character_art.py`. Update the two existing `faces(..., android=...)` calls to pass
`{"tags": "android"}` / `{}`.)

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/bin/python -m pytest tests/test_designs.py tests/test_design_sheets.py tests/test_export_character_art.py -q`
Expected: FAIL (`parse_expression` not defined, unknown field `expressions`).

- [ ] **Step 3: Implement**

Add the three fields to `Design` after `routine`, to `_ORDER` after `routine` and to `_ART` (characters only, skipped
when empty). `validate`: when `expressions` is set, every MOODS name appears in exactly one entry's moods (entries with
no moods are allowed, at most 6 entries in all); error names the missing or repeated mood. Keep `MOODS` where it is and
import it into `narrator/designs.py` only if that creates no cycle; otherwise move the tuple to `narrator/designs.py`
and import it from there in export_character_art. `expression_prompts` appends `expression_never`; the studio's
`_expressions_from_face` passes each entry's words to `expression_edit_prompt`.

- [ ] **Step 4: Run the tests until they pass, then the full suite**

Run: `.venv/bin/python -m pytest tests/ -q`
Expected: all pass (2305+ passed).

- [ ] **Step 5: Commit**

```bash
git add -- narrator/designs.py narrator/design_sheets.py tools/export_character_art.py tools/design_studio.py tests/test_designs.py tests/test_design_sheets.py tests/test_export_character_art.py
git commit -m "Designs carry their own expression set, tell and never-list" -- <same paths>
```

### Task 2: Measured checks for one take (`tools/sheet_check.py`)

**Files:**
- Create: `tools/sheet_check.py`
- Test: `tests/test_sheet_check.py`

**Interfaces:**
- Consumes: `tools.image_gate.required_for(d, state)`, `tools.design_check.judge_tags`, `REQUIRED_MIN` (0.35),
  `FORBIDDEN_MIN` (0.5), `COLOURS`.
- Produces: `measure(path: Path) -> dict` with keys `tags` ({tag: score}), `faces` (list of confidences), `person`
  ([x0, y0, x1, y1] or None), `size` ([w, h]). Lazy imports: `imgutils.tagging.get_wd14_tags(model_name="EVA02_Large")`,
  `imgutils.detect.detect_faces`, `imgutils.detect.detect_person`.
- Produces: `detail_words(d, state) -> list[str]` (required_for + outfit tags, weights and brackets stripped, expanded
  through `SYNONYMS`), `view_of(path: Path) -> str` (from the `sheet-<who>-<outfit>-<view>` folder or a file stem of
  front/tqf/side/tqb/back).
- Produces: `judge(view: str, m: dict, d, state: str, start: dict | None = None, height: float | None = None) -> dict`
  returning `{"notes": [str], "numbers": {name: float}, "flags": [check name]}`; check names are `full_body`,
  `face_away`, `looking_back`, `gender`, `shape`, `height`, `ears`, `colour`, `detail`.

Pinned values (from the 2026-12-21 spike; calibration may only tighten which ones hold, not change them):
`FULL_BODY_MIN = 0.5`, `FACING_AWAY_MIN = 0.5`, `FACE_MIN = 0.5`, `HEIGHT_TOL = 0.08` (person-box height vs the median
of the five views), `SHAPE_TOL = 0.25` (relative change of person-box width/height vs the start image's),
`GENDER_MIN = 0.5`, `EARS_MIN = 0.5`. `SYNONYMS = {"thick gold chain necklace": ["chain necklace", "gold chain"]}` to
start. `HIDDEN_FROM_BEHIND` (skipped on back and tqb): eyes, eyebrows, lips, mouth, beard, goatee, stubble, glasses,
earring, necktie, tie, shirt, necklace, beauty mark, mole (substring match on the detail word).

- [ ] **Step 1: Write the failing tests** (fake measurements; no imgutils)

```python
def test_back_view_with_a_face_is_flagged():
    m = {"tags": {"facing away": 0.20, "full body": 0.9}, "faces": [0.79], "person": [100, 50, 400, 1300], "size": [896, 1344]}
    assert "face_away" in judge("back", m, JUN, "signature")["flags"]

def test_tqb_face_is_looking_back_never_face_away():
    m = {"tags": {"looking back": 0.7, "full body": 0.9}, "faces": [0.87], "person": [100, 50, 400, 1300], "size": [896, 1344]}
    assert judge("tqb", m, JUN, "signature")["flags"] == ["looking_back"]

def test_shin_cropped_take_fails_full_body():
    assert "full_body" in judge("tqf", {"tags": {"full body": 0.01}, "faces": [0.9], "person": None, "size": [896, 1344]}, JUN, "signature")["flags"]

def test_blue_shirt_on_white_shirt_design_is_colour_flag():
    m = {"tags": {"full body": 0.9, "white shirt": 0.03, "blue shirt": 0.84}, "faces": [0.9], "person": [1, 1, 300, 1300], "size": [896, 1344]}
    r = judge("front", m, JUN, "signature")
    assert "colour" in r["flags"] and any("blue shirt" in n for n in r["notes"])

def test_girl_drawn_for_a_masculine_design_and_squashed_shape():
    start = {"person": [300, 40, 600, 1320]}
    m = {"tags": {"full body": 0.9, "1girl": 0.8}, "faces": [0.9], "person": [380, 40, 520, 1320], "size": [896, 1344]}
    assert {"gender", "shape"} <= set(judge("front", m, IDE, "work", start=start)["flags"])

def test_unknown_detail_word_is_unchecked_not_passed():
    r = judge("front", {"tags": {"full body": 0.9, "chain necklace": 0.6}, "faces": [0.9], "person": [1, 1, 300, 1300], "size": [896, 1344]}, JUN, "signature")
    assert "detail" not in r["flags"] and r["numbers"]["details_unchecked"] >= 1

def test_back_view_skips_face_and_shirt_front_words():
    m = {"tags": {"full body": 0.9, "facing away": 0.9}, "faces": [], "person": [1, 1, 300, 1300], "size": [896, 1344]}
    assert "detail" not in judge("back", m, JUN, "signature")["flags"]

def test_animal_ears_flagged_unless_designed():
    m = {"tags": {"full body": 0.9, "animal ears": 0.7}, "faces": [0.9], "person": [1, 1, 300, 1300], "size": [896, 1344]}
    assert "ears" in judge("front", m, JUN, "signature")["flags"]

def test_view_of_reads_render_folder_and_card_file():
    assert view_of(Path("out/v13-pier/x/sheet-jun-arakawa-signature-tqb/33-w0.3-h0.6.png")) == "tqb"
    assert view_of(Path("design-data/review/experiments/kenji-sheet-pier/side.jpg")) == "side"
```

(`JUN`, `IDE`: `load_designs()["jun-arakawa"]`, `["captain-ide"]`.)

- [ ] **Step 2: Run to see them fail** — `.venv/bin/python -m pytest tests/test_sheet_check.py -q`, FAIL (module missing).
- [ ] **Step 3: Implement** `measure`, `detail_words`, `view_of`, `judge` with the values above. Colour words: for each
  `COLOURS` word followed by a noun in the detail words ("white shirt"), the tag must reach `REQUIRED_MIN`; the same noun
  with another colour reaching `FORBIDDEN_MIN` is a contradiction note ("shirt reads blue shirt, design says white").
  Gender: `presentation` masculine expects no `1girl` ≥ GENDER_MIN, feminine no `1boy`; androgynous skipped. Height is
  passed in by the caller (`height` = this view's box height / median), judged against HEIGHT_TOL.
- [ ] **Step 4: Run tests, then the full suite** — all pass.
- [ ] **Step 5: Commit** `tools/sheet_check.py tests/test_sheet_check.py` — "sheet_check: measured model, colour and detail checks per take".

### Task 3: Calibration decides what may hold

**Files:**
- Modify: `tools/sheet_check.py` (add `calibration_rows`, `may_hold`, `calibrate` subcommand)
- Create (generated, committed): `tools/sheet_check_holds.json`
- Test: `tests/test_sheet_check.py`

**Interfaces:**
- Consumes: store records (`/designs/api/images` JSON: `{card_id: {"verdict", "parts": {url: {"verdict", "marks"}}}}`),
  `design-data/review/experiments/*/` card folders, `judge`, `measure`.
- Produces: `calibration_rows(store: dict, exp_dir: Path) -> list[dict]` rows `{"card", "file", "view", "pier": bool,
  "kept": bool}` for cards whose id contains `sheet`; per-picture verdict when present, else the card verdict; a picture
  with marks is left out; `keep`/`original` count as kept.
- Produces: `may_hold(results: list[dict]) -> dict[str, list[str]]` from rows extended with `"flags"`: check → views where
  it may hold. Rule: ≥ 10 kept views of that view type in the eligible rows and zero flags on them; `colour` and `detail`
  use pier rows only; `face_away` only ever for `back`; `looking_back` never.
- Produces: `holds() -> dict[str, list[str]]` reading `tools/sheet_check_holds.json` (missing file = nothing holds).

- [ ] **Step 1: Failing tests**

```python
def test_whole_card_verdict_applies_to_unmarked_views_and_marked_views_are_left_out(tmp_path):
    store = {"test--rin-sheet-pier--1": {"verdict": "keep", "parts": {"/review/media/experiments/rin-sheet-pier/back.jpg": {"verdict": "keep", "marks": [[0, 0, 5, 5]]}}}}
    _card(tmp_path, "rin-sheet-pier", ["front.png", "back.png"])
    rows = calibration_rows(store, tmp_path)
    assert [(r["view"], r["kept"]) for r in rows] == [("front", True)]

def test_may_hold_needs_ten_clean_kept_views():
    rows = [{"view": "back", "pier": True, "kept": True, "flags": []}] * 10
    assert may_hold(rows)["face_away"] == ["back"]
    assert "face_away" not in may_hold(rows[:9])
    assert "face_away" not in may_hold(rows + [{"view": "back", "pier": True, "kept": True, "flags": ["face_away"]}])

def test_colour_calibrates_on_pier_only_and_looking_back_never_holds():
    rows = [{"view": "front", "pier": False, "kept": True, "flags": []}] * 12 + [{"view": "tqb", "pier": True, "kept": True, "flags": []}] * 12
    h = may_hold(rows)
    assert "front" not in h.get("colour", []) and "looking_back" not in h
```

- [ ] **Step 2: Run, see FAIL.**
- [ ] **Step 3: Implement**; `python tools/sheet_check.py calibrate` (QA venv) fetches the store, measures every row's
  card picture (cache the measurements in `~/.cache/nightwire-qa/sheet-measure.json` by file hash), writes the holds
  file, and prints per check: kept views, flags on kept, flags on not-kept (the catch rate).
- [ ] **Step 4: Run tests and the full suite; then run the real calibration once**

Run: `~/.cache/nightwire-qa/bin/python tools/sheet_check.py calibrate`
Expected: a table per check; `tools/sheet_check_holds.json` written. Copy the table into the research doc under
"Calibration 2026-12-xx". If no check reaches the bar, the file is `{}` and cards say "all checks are flags only".
- [ ] **Step 5: Commit** the tool, tests, holds file and research doc — "sheet_check: calibration against owner verdicts".

### Task 4: Run on takes and cards; the one-line strip

**Files:**
- Modify: `tools/sheet_check.py` (CLI `TAKE... [--design SLUG:OUTFIT] [--start DIR] [--card DIR]`, `strip_line`)
- Test: `tests/test_sheet_check.py`

**Interfaces:**
- Produces: `check_takes(paths: list[Path], d, state: str, start_dir: Path | None, measure=measure) -> dict[str, dict]`
  `{file name: {"notes", "numbers", "held": bool}}`; heights compared across one take per view (the median of all
  takes' box heights per view); `held` only when a flag's check holds for that view in `holds()`.
- Produces: `strip_line(results: dict[str, dict]) -> str`, e.g. `"Model ok, colour ok, details 9/10 (3 unchecked);
  flagged: tqb looks back"`, and `"all checks are flags only"` appended when `holds()` is empty.
- Writes `checks.json` beside the takes, and with `--card` merges `{card file: {"notes": [...]}}` into the card
  folder's `checks.json` without dropping other keys already there.

- [ ] **Step 1: Failing tests** — `check_takes` with a fake `measure` returning the spike's two Jun backs (one with a
  face): the face take has a `face_away` note and `held` True only when holds() says `{"face_away": ["back"]}`
  (monkeypatch `holds`); `strip_line` on {one clean front, one tqb flag} equals
  `"Model ok, colour ok, details 2/2; flagged: tqb looks back"`; writing a card merges into an existing checks.json
  that already has a `clip` key for another file and keeps it.
- [ ] **Step 2: Run, see FAIL.** **Step 3: Implement.** **Step 4: tests + full suite pass.**
- [ ] **Step 5: Real run** on the seven 2026-12-21 sheets (picks in
  `~/.cache/nightwire-heads-2026-12-05/turn-1216/sheet-picks-2026-12-21.json`): every pick gets a strip line; any flag on a
  view the owner already kept is written into the research doc as a false alarm.
- [ ] **Step 6: Commit** — "sheet_check: CLI for takes and cards, one-line result".

### Task 5: Review panel briefs and answers (`tools/review_panel.py`)

**Files:**
- Create: `tools/review_panel.py`
- Test: `tests/test_review_panel.py`

**Interfaces:**
- Consumes: `load_designs()`, `Design.identity`, `required_for`, `parse_expression` (Task 1), `check_takes` numbers (Task 4).
- Produces: `REVIEWERS: dict[str, dict]` for `layout`, `model`, `colour`, `continuity`, `acting`, `style`, each with
  `"asks"` (the spec's Review panel "Asks" text, verbatim) and `"sees"` (which inputs: `views`, `reference`, `identity`,
  `colours`, `locked`, `sides`, `expressions`, `pier`).
- Produces: `brief(reviewer: str, who: str, state: str, views: dict[str, Path], facts: dict[str, list[str]]) -> str`:
  the full prompt for one fresh subagent: the asks, absolute paths to Read, the design words its `sees` allows, the
  measured facts ("measurements are facts; say if you disagree"), and the answer format. Never contains anything from
  `opinions.json`, a card's `judge`/`next.json`, or another reviewer's answer.
- Produces: `parse_answer(text: str, views: list[str]) -> dict` (accepts the JSON inside a fenced block or bare; raises
  `ValueError` naming the problem); `save(card: str, reviewer: str, answer: dict) -> Path` to
  `design-data/review/panel/<card>.json` (`{reviewer: answer}`, one file per card); `card_notes(card: str) -> dict[str,
  list[str]]` view → notes for identity/learned issues, prefixed by the reviewer's plain name ("Model: hair is long, the
  design says short"); `held_views(card) -> set[str]`.
- CLI: `python -m tools.review_panel brief REVIEWER WHO:OUTFIT --views DIR`, `save CARD REVIEWER ANSWER_FILE`,
  `notes CARD --card DIR` (merges into the card's checks.json like Task 4).

Answer format (pinned): `{"<view>": {"ok": true|false, "issues": [{"what": str, "where": str, "severity":
"identity"|"learned"|"cosmetic"}]}}`.

- [ ] **Step 1: Failing tests**

```python
def test_brief_is_blind(tmp_path):
    b = brief("model", "jun-arakawa", "signature", {"front": tmp_path / "front.png"}, {"front": ["full body 0.91"]})
    for leak in ("lean", "I lean", "opinions.json", "pier recipe", "INIT"):
        assert leak not in b
    assert str(tmp_path / "front.png") in b and "full body 0.91" in b

def test_continuity_brief_names_one_sided_details():
    b = brief("continuity", "captain-ide", "work", {"side": Path("/x/side.png")}, {})
    assert "armband" in b and "left" in b

def test_acting_brief_carries_the_characters_own_set():
    assert "a smile that stops at the mouth" in brief("acting", "hachi", "signature", {"Neutral": Path("/x/n.png")}, {})

def test_parse_answer_rejects_bad_json_and_unknown_views():
    with pytest.raises(ValueError, match="JSON"):
        parse_answer("looks fine to me", ["front"])
    with pytest.raises(ValueError, match="back"):
        parse_answer('{"back": {"ok": true, "issues": []}}', ["front"])
    with pytest.raises(ValueError, match="severity"):
        parse_answer('{"front": {"ok": false, "issues": [{"what": "x", "where": "y", "severity": "big"}]}}', ["front"])

def test_only_identity_and_learned_become_notes_and_holds(tmp_path, monkeypatch):
    monkeypatch.setattr(review_panel, "PANEL_DIR", tmp_path)
    save("c1", "model", {"front": {"ok": False, "issues": [{"what": "long bangs", "where": "hair", "severity": "identity"}]},
                         "side": {"ok": False, "issues": [{"what": "earring glow", "where": "ear", "severity": "cosmetic"}]}})
    assert card_notes("c1") == {"front": ["Model: long bangs (hair)"]} and held_views("c1") == {"front"}
```

- [ ] **Step 2: Run, see FAIL.** **Step 3: Implement.** One-sided details come from the design's `identity` and
  `look_logic` lines that name a side ("left", "right"); the brief quotes those lines. Ide's design names no side yet:
  add to his `look_logic` "Locked details: one armband, on his left upper arm only" (as on his main reference; check
  the picture first, and back up the toml), and audit the other designs for one-sided details with no side named
  (Hachi's left wrist date is already named); list any found in the commit message. Acting uses `expression_tell`,
  `expressions` and `expression_never`. **Step 4: tests + full suite pass.**
- [ ] **Step 5: Commit** — "Review panel: blind per-reviewer briefs, answer checks, card notes".

### Task 6: NUC juror (`tools/nuc_juror.py`)

**Files:**
- Create: `tools/nuc_juror.py`
- Test: `tests/test_nuc_juror.py`

**Interfaces:**
- Consumes: `brief`, `parse_answer`, `save` (Task 5).
- Produces: `ask(prompt: str, images: list[Path], host: str = NUC, model: str = "qwen3-vl:30b", timeout: float = 600)
  -> str` (POST `/api/chat`, images base64, `"format": "json"`, `"think": false`, `"stream": false`; raises
  `JurorUnavailable` on connection error or timeout); `NUC = "http://192.168.10.21:11434"`.
- Produces: `judge_card(card: str, reviewer: str, prompt: str, images: dict[str, Path]) -> dict | None` stores the answer
  as reviewer `nuc-<reviewer>`; returns None and prints "NUC unavailable" on `JurorUnavailable`. Only `model` and
  `continuity` are allowed (ValueError otherwise).
- Produces: `controls(who: str, state: str) -> list[tuple[str, Path, bool]]` negative controls: another character's
  front view (expected ok False on model) and the character's own front hue-shifted 120° (expected ok False on colour
  words in continuity), written to `~/.cache/nightwire-qa/controls/`.

- [ ] **Step 1: Failing tests** with `urllib.request.urlopen` monkeypatched: a canned JSON reply is parsed and saved as
  `nuc-model`; a `TimeoutError` gives None and "NUC unavailable" on stdout; `judge_card(..., "style", ...)` raises
  ValueError; `controls` returns two entries whose expected flag is False.
- [ ] **Step 2: Run, see FAIL.** **Step 3: Implement.** **Step 4: tests + full suite pass; one live call on Jun's front
  view prints a parsed answer (or "NUC unavailable" if the NUC is off; then note it and go on).**
- [ ] **Step 5: Commit** — "NUC juror: Qwen3-VL answers the model and continuity briefs".

### Task 7: Score reviewers against the owner

**Files:**
- Modify: `tools/review/agreement.py` (add `panel_rows`, `panel_summary`, `panel_report`)
- Modify: `tools/review/__main__.py` (`agreement --panel`)
- Test: `tests/test_review_agreement.py`

**Interfaces:**
- Consumes: panel files (Task 5), store records, `opinions.json` leans.
- Produces: `panel_rows(panels: dict[str, dict], store: dict, opinions: dict) -> list[dict]` one row per (card, reviewer,
  view) with an owner per-view verdict: `{"card", "reviewer", "view", "said_ok", "owner_ok", "lead_ok"}`; `owner_ok` is the
  part verdict keep/original, else the card verdict when no part verdict exists; `lead_ok` is the lead's card lean == keep.
- Produces: `panel_summary(rows) -> dict[str, dict]`: per reviewer `answered`, `agreed`, `lead_agreed` (on the same rows),
  `caught` (owner not ok, lead ok, reviewer not ok), `verdict`: `"keep"`, `"drop"` (≥ 20 answered, agreed ≤ lead_agreed
  and caught == 0) or `"too few"`.

- [ ] **Step 1: Failing tests** — a reviewer that says not ok on a view the owner redid while the lead leaned keep has
  `caught == 1`; 20 rows where the reviewer agrees less than the lead and catches nothing give `"drop"`; 19 give
  `"too few"`.
- [ ] **Step 2: Run, see FAIL.** **Step 3: Implement**; `panel_report` prints one line per reviewer in plain words.
  **Step 4: tests + full suite pass.**
- [ ] **Step 5: Commit** — "agreement --panel: each reviewer scored against owner verdicts".

### Task 8: Fill every character's expression set

**Files:**
- Modify: `narrator/worlds/designs/*.toml` (24 characters with a main reference)
- Modify: `docs/character-expressions.md` (status line: "in the designs since <date>")
- Test: existing `tests/test_designs.py` load-all test

**Interfaces:**
- Consumes: Task 1 fields and validation; `docs/character-expressions.md`.

- [ ] **Step 1:** Back up the designs folder to `~/.cache/nightwire-heads-2026-12-05/designs-bak-<date>/`.
- [ ] **Step 2:** For each character, write `expression_tell`, `expression_never` (booru tags: "laughing", "open mouth",
  "tears", "frown", ...) and six `expressions` entries rewritten face-only from the draft (Hachi "Worried: eyes drop to
  her left wrist" becomes `"/Worried: blank face, eyes looking down and to the side, mouth closed"`), each MOODS name in
  exactly one entry. Kenji's and Shinji's eye questions stay open: write their entries without the mechanical eye.
- [ ] **Step 3:** Run `.venv/bin/python -m pytest tests/ -q`; all designs load and validate.
- [ ] **Step 4: Commit** the designs and doc — "Every character gets their own expression set".

### Task 9: Pipeline doc and the first run through the panel

**Files:**
- Modify: `docs/character-pipeline.md` (phases table from the spec; where `sheet_check`, the panel and the NUC juror run;
  retake routing: the lead artist names the phase from the owner's boxes and the next card's first line says it)
- Modify: `docs/superpowers/research/2026-12-21-studio-checks.md` (calibration table, first panel scores)

- [ ] **Step 1:** Write the doc sections; each phase names its command.
- [ ] **Step 2: First run, Hachi's expressions.** Render her six panels from her own set (studio `_expressions_from_face`,
  `gentle.py`, one picture at a time, ping after each). Run `sheet_check` (model checks only), then dispatch the Acting
  and Model briefs as two fresh subagents, plus `nuc_juror` on Model. Card with the strip line and panel notes; the
  lead artist's lean written before reading the panel answers (opinions.json timestamp earlier than the panel file).
- [ ] **Step 3: Second run, the next character's sheet** with all six reviewers.
- [ ] **Step 4:** `python -m tools.review agreement --panel` after the owner answers; record it.
- [ ] **Step 5: Commit** docs — "Pipeline: studio phases, checks and review panel".
