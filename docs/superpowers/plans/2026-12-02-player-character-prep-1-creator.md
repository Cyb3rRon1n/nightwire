# Player Character Prep, Plan 1: the creator, ready for testers (no GPU) — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The character creator gets the stats step, the body step and the outfit step, it is checked against the
tags the image model knows, and it goes live at `/create/` on gpu-box. Nothing in this plan needs the GPU, except the
final real-render check in Task 7.

**Architecture:**
- The game's point-buy rules move from `server/dispatch.py` into `ruleset/chargen.py`, so the creator (standard library
  only) and the server validate with the same code.
- The wardrobe catalog is TOML data plus a small loader in `narrator/wardrobe.py`.
- `tools/tag_check.py` checks every tag the catalog, the cast and the creator can emit.
- The creator's answers gain `height_cm`, a `build` choice, `stats` and `outfit`. `to_design` turns them into tags
  and `height_cm`.

**Tech Stack:** Python 3.12 standard library (`tomllib`, `urllib`, `csv`), pytest, the creator's plain HTML/JS page,
docker compose and nginx on gpu-box.

**Spec:** `docs/superpowers/specs/2026-12-02-player-character-prep-design.md` (§1 catalog, §2 tag check only, §3
outfit step, §9 stats and body; build order 1 and 3).

**Later plans (one per subsystem, written when each is next):**
- 2: test sweep and swap timing (GPU, after the LoRA retrain and the music run).
- 3: 19c join, corner card and the catalog starter portrait.
- 4: render queue, outfits in the story and the mirror.
- 5: photo trial and photo start.
- 6: share card and wardrobe on the sheet overlay.

## Global Constraints
- **The creator stays standard library only.** It runs in `python:3.12-alpine` with a read-only filesystem. Nothing
  imported from `tools/character_creator.py` may pull in numpy, PIL or pydantic.
- **The rules are the game's:**
  - `ATTRIBUTE_BASE_SCORE = 10`, `ATTRIBUTE_BUDGET = 12`, `ATTRIBUTE_MIN = 6`, `ATTRIBUTE_MAX = 14` and
    `ATTRIBUTE_MILESTONE_MAX = 16`.
  - The role's primary attribute starts at 11.
  - `STARTING_SKILL_POINTS = 8`, and each skill's cap is `skill_cap(governing score) = min(5, (score-10)//2 + 3)`.
- **Height:** whole cm from 145 to 205 in the creator. `Design.height_cm` stays validated at 100-250.
- **Build choices:** exactly `slim, average, athletic, muscular, heavy`. There is no weight field and there are no
  body-part sliders.
- **Wear tags allowed:** `torn clothes`, `wet clothes`, `blood on clothes`, `dirty clothes` and (only after a test)
  `burnt clothes`. `bloody clothes`, `ragged clothes` and `tattered clothes` are never used.
- **The catalog never holds** `revealing clothes`, `see-through clothes` or any tag that `_REVEALING`, `_REFUSED` or
  `refused_terms` match.
- **Palettes use only these colour words:** black, white, grey, red, pink, purple, blue, aqua, green, yellow, orange,
  brown.
- **Players only ever see `pass` items.** The owner's verdicts set `pass` in Plan 2, so until then the outfit step
  falls back to the existing free-text outfit and colours questions.
- **Tag-count thresholds:** 1,000 or more posts is `ok`, 1-999 is `test`, and 0 or not found is `reject`. With no
  count available offline, the result is `unknown`.
- **No player creator records exist yet** (the creator was never deployed), so changing answer fields needs no
  migration.
- **Commits** never carry `Co-Authored-By` or any AI trailer. Push nightwire after each task. homelab-ops changes
  (Task 7) are pushed only after the check passes.
- **The privacy rule:** the Danbooru lookup sends tag names only, with the User-Agent `nightwire-tag-check`.

## Review Focus
1. **A player who lowered a stat to 6 and spent the refund.** The page and the server must agree (spent can be
   negative per stat; only the total is capped). The Task 1 test covers lowering.
2. **A role change after the stats are set.** The primary attribute's starting score moves, so a saved allocation
   can go over budget. The server must reject it with a clear message, and the page must re-check on role change.
   The Task 4 test covers this.
3. **A 50+ character picking `heavy` or `muscular`.** The build tags must not trip `_check_revealing`, and the tags
   must not include `curvy` or `petite`, which are refused words. The Task 4 test covers this.
4. **The outfit step with zero `pass` items.** The step must hide itself and the free-text outfit questions must
   stay. Old answers with `outfit` text must still render. The Task 6 test covers this.
5. **A creator link opened on a phone.** The stats rows and the height slider must fit 375 px with no sideways
   scroll. This is checked by Playwright in Task 7.

---

### Task 1: Shared character-creation rules (`ruleset/chargen.py`)

**Files:**
- Create: `ruleset/chargen.py`
- Modify: `server/dispatch.py:13-21` (the constants), `:36-64` (`_starting_attributes`,
  `_validate_and_finalize_attributes`) and `:67-110` (`_skill_rank_cap`, `_validate_and_finalize_skills`)
- Test: `tests/test_chargen.py`

**Interfaces:**
- Produces:
  - The constants `ATTRIBUTE_BASE_SCORE`, `ATTRIBUTE_BUDGET`, `ATTRIBUTE_MIN`, `ATTRIBUTE_MAX` and
    `ATTRIBUTE_MILESTONE_MAX`.
  - `starting_attributes(role: str | None) -> dict[str, int]`.
  - `finalize_attributes(role: str | None, attributes) -> dict[str, int]`, which raises `ValueError`.
  - `finalize_skills(skills, attributes: dict[str, int]) -> tuple[dict[str, int], int]`, returning
    (ranks > 0 only, unspent), and raising `ValueError`.
  - `bonus(score: int) -> int`, the same as `ruleset.attributes.modifier`.
  - `PRESETS: dict[str, dict]`, shaped `{"attributes": {...}, "skills": {...}}`.
  - `page_rules() -> dict`, JSON-safe, with exactly these keys:
    - `attributes`: a list of names.
    - `skills`: a list of `{id, name, attribute}`.
    - `budget` (12), `skill_budget` (8), `base` (10), `min` (6), `max` (14) and `growth_max` (16).
    - `presets`: `PRESETS`.
    - `primary`: `{role: attribute}`.

- [ ] **Step 1: Write the failing tests** in `tests/test_chargen.py`:
  - `test_budget_and_bounds`:
    - `finalize_attributes("solo", {"body": 14, "reflexes": 14, "cool": 12, "intellect": 12, "tech": 9, "presence": 12})`
      returns those scores (spend 4+3+2+2-1+2 = 12).
    - Adding `"presence": 13` raises `ValueError` matching `exceed the budget`.
    - `{"body": 5}` raises `between 6 and 14`.
    - `{"luck": 10}` raises `unknown attribute`.
    - `{"body": True}` raises `must be an int`.
  - `test_lowering_refunds`: for `netrunner`, `{"body": 6, "tech": 14, "intellect": 14, "cool": 13}` is valid (spend
    -4+3+4+3 = 6).
  - `test_skills_capped_by_stat`:
    - `finalize_skills({"hacking": 5}, {"tech": 14})` returns `({"hacking": 5}, 3)`.
    - `{"hacking": 5}` with `tech` 12 raises `exceeds cap 4`.
    - A total of 9 raises `exceed the starting budget`.
    - `{"melee": 0}` is dropped from the result.
  - `test_presets_spend_exactly_the_budgets`: for every role in `ROLES`, the preset finalizes cleanly, the attribute
    spend is exactly 12, and the skill points spent are exactly 8.
  - `test_page_rules_is_json`: `json.dumps(page_rules())` works, and `page_rules()["primary"]["fixer"] == "presence"`.

- [ ] **Step 2: Run them and see them fail**

  Run `python -m pytest tests/test_chargen.py -v`. Expected: `ModuleNotFoundError: ruleset.chargen`.

- [ ] **Step 3: Implement `ruleset/chargen.py`.**
  - Move the bodies of the dispatch helpers over unchanged, apart from their return shapes.
  - The comments about bool and about the server deciding what's left over move with them.
  - Presets (each attribute set spends 12 and each skill set spends 8):

  | Role | Attributes | Skills |
  |---|---|---|
  | solo | body 14, reflexes 14, cool 12, intellect 12, tech 9, presence 12 | ranged_combat 3, melee 2, athletics 1, perception 2 |
  | netrunner | tech 14, intellect 14, reflexes 12, cool 12, body 9, presence 12 | hacking 4, deduction 2, stealth 2 |
  | techie | tech 14, intellect 14, body 12, reflexes 12, cool 12, presence 9 | engineering 4, demolitions 2, perception 2 |
  | fixer | presence 14, cool 14, intellect 12, reflexes 12, tech 12, body 9 | persuasion 4, streetwise 2, intimidation 2 |

- [ ] **Step 4: Point `server/dispatch.py` at it.**
  - Import the constants from `ruleset.chargen`, because `tests/test_dispatch.py` and `allocate_attribute_points`
    still use `ATTRIBUTE_BASE_SCORE` and `ATTRIBUTE_MILESTONE_MAX`.
  - `_validate_and_finalize_attributes` becomes
    `character_data["attributes"] = finalize_attributes(character_data.get("role"), character_data.get("attributes") or {})`.
  - Skills work the same way, setting both `skills` and `unspent_skill_points`.
  - `_skill_rank_cap` stays as a one-line wrapper.

- [ ] **Step 5: Run the tests**

  Run `python -m pytest tests/test_chargen.py tests/test_dispatch.py tests/test_attributes.py -q`. Expected: all pass,
  with no dispatch test edited.

- [ ] **Step 6: Commit** `Chargen: one copy of the point-buy rules for the server and the creator`, then push.

---

### Task 2: Tag check and the cast report (`tools/tag_check.py`)

**Files:**
- Create: `tools/tag_check.py`, and `design-data/tag_check/counts.json` (the cache, committed)
- Test: `tests/test_tag_check.py`

**Interfaces:**
- Produces:
  - `normalise(tag: str) -> str`: strips `(x:1.4)` weights, lowercases, turns `_` into spaces and squeezes spaces.
  - `load_counts(csv_path: Path | None, cache_path: Path) -> dict[str, int]`.
  - `verdict(tag: str, counts: dict[str, int]) -> str`, one of `ok`, `test`, `reject` or `unknown`.
  - `suggest(tag: str, counts) -> list[tuple[str, int]]`: the same garment with each palette colour that is `ok`,
    highest count first, at most 3.
  - `fetch_missing(tags: list[str], cache_path: Path) -> None`: Danbooru `tags.json?search[name_comma]=…` in batches
    of 100, with User-Agent `nightwire-tag-check`, merging `{name: post_count}` into the cache and recording 0 for
    tags that aren't found.
  - CLI: `python -m tools.tag_check cast|catalog|creator [--fetch] [--out PATH]`.

- [ ] **Step 1: Write the failing tests:**
  - `test_normalise`: `"(magenta necktie:1.4)"` becomes `"magenta necktie"`, and `"black_boots "` becomes
    `"black boots"`.
  - `test_thresholds`, with counts `{"pink necktie": 5800, "led trim": 40, "magenta necktie": 0}`:
    - The verdicts are `ok`, `test` and `reject`.
    - `"never seen"` is `unknown` when it's not in the counts.
  - `test_suggest_swaps_colour_only`:
    `suggest("magenta necktie", {"pink necktie": 5800, "purple necktie": 6504, "red necktie": 9000, "pink shirt": 1})`
    returns `[("red necktie", 9000), ("purple necktie", 6504), ("pink necktie", 5800)]`.
  - `test_csv_and_cache_merge`: write a 3-row `selected_tags.csv` (`tag_id,name,category,count`, names with `_`) and a
    cache JSON to `tmp_path`. The cache wins for a name in both.
  - `test_fetch_missing_uses_cache_and_no_personal_data`: monkeypatch `urllib.request.urlopen`.
    - It asserts the URL host is `danbooru.donmai.us` and the User-Agent is `nightwire-tag-check`.
    - A tag already in the cache isn't requested again.

- [ ] **Step 2: Run them and see them fail** with `python -m pytest tests/test_tag_check.py -v`.

- [ ] **Step 3: Implement it.**
  - The CSV default is the first match of
    `~/.cache/huggingface/hub/models--SmilingWolf--wd-swinv2-tagger-v3/snapshots/*/selected_tags.csv`.
  - `cast` reads every `narrator/worlds/designs/*.toml` and takes, for each character, the `appearance` and each
    `wardrobe.<state>.tags` split on commas.
  - The report is markdown at `design-data/tag_check/cast.md`: one table per character with the columns tag, count,
    verdict and suggestion, listing only rows that aren't `ok`, plus a summary line "N of M wardrobe tags are known".
  - `catalog` and `creator` modes are wired in Tasks 3 and 4.

- [ ] **Step 4: Run the tests and the real report.**
  - Run `python -m pytest tests/test_tag_check.py -q`. Expected: PASS.
  - Run `python -m tools.tag_check cast --fetch`. Expected: it writes `design-data/tag_check/cast.md`, and the
    summary's known share is near the research's 31%. `magenta necktie` should be listed with suggestions.

- [ ] **Step 5: Commit** `Tag check: counts from WD14 and Danbooru, cast report` along with the report and the cache.
  Push. Don't change any cast design (the owner sees the report first).

---

### Task 3: Wardrobe catalog (`narrator/worlds/wardrobe.toml`, `narrator/wardrobe.py`)

**Files:**
- Create: `narrator/worlds/wardrobe.toml`, `narrator/wardrobe.py`
- Modify: `tools/tag_check.py` (the `catalog` mode)
- Test: `tests/test_wardrobe.py`

**Interfaces:**
- Consumes: `tools.tag_check.normalise`, `verdict`, `load_counts`.
- Produces:
  - Dataclasses:
    - `Item(id, slot, tags, styles, danbooru_count, test, card)`, where `test` is one of `untested`, `pass` or `fail`.
    - `Palette(id, colours: list[str], accent: str)`.
    - `Look(id, lifepath, slots: dict[str, str], palette: str)`.
    - `Catalog(items: dict[str, Item], palettes: dict[str, Palette], looks: dict[str, Look], role_pieces: dict[str, str], wear: dict[str, str])`.
  - `load_catalog(path: Path | None = None) -> Catalog`, which validates on load and raises `ValueError` naming the
    item.
    - `None` means `$NIGHTWIRE_WARDROBE` if it's set, otherwise `narrator/worlds/wardrobe.toml`. The environment
      variable is for local testing in Task 6.
  - `item_tags(item: Item, colour: str) -> str`: fills `{colour}`.
  - `look_tags(cat, look_id, palette_id, role: str | None, swaps: dict[str, str]) -> str`: the slots in order, with the
    palette colours assigned in slot order (accent on the role piece). `onepiece` drops `top` and `bottom`.
  - `ready_looks(cat, lifepath) -> list[Look]`: looks whose every item, and the role pieces used, are `pass`.
  - `swap_choices(cat, lifepath, slot) -> list[Item]`: `pass` items allowed for that lifepath.
  - `SLOTS = ("head", "outer", "top", "bottom", "onepiece", "legwear", "footwear", "accessory1", "accessory2")`.
  - `catalog_tags(cat) -> list[str]`: every item with each palette colour filled in, plus the wear tags.

- [ ] **Step 1: Write the failing tests:**
  - `test_shipped_catalog_loads_and_is_sized`: `load_catalog()` has at least 40 items and exactly 8 looks, 2 per
    lifepath in `LIFEPATHS`. There is one role piece per role in `ROLES`, and each palette has 2-3 colours plus 1
    accent, all from the palette colour list.
  - `test_validation_rejects`, in turn, on a temp TOML:
    - an unknown slot;
    - a style that isn't a lifepath;
    - a `test` value of `maybe`;
    - a tag containing `revealing clothes` (matched by `tools.character_answers._REVEALING` or `_REFUSED`, or
      `refused_terms`);
    - the wear tag `tattered clothes`;
    - a look slot naming a missing item.
  - `test_onepiece_blocks_top_and_bottom` and `test_role_piece_gets_accent`, on a tiny inline catalog.
  - `test_only_pass_items_are_offered`: with one `untested` item in a look, `ready_looks` drops that look, and
    `swap_choices` hides the untested item.
  - `test_tags_pass_the_creator_screening`: every string in `catalog_tags(load_catalog())` passes
    `character_answers.clean_text(t, "catalog")` unchanged.

- [ ] **Step 2: Run them and see them fail.**

- [ ] **Step 3: Write the data and the loader.**
  - Items: about 40, following spec §1 (Corpo tailored and mostly black; Streetkid flashy street; Nomad leathers and
    workwear; Tsukumogami as the uniform of the machine they were).
  - Role pieces: Solo a tactical vest, Netrunner a headset, Techie a tool belt and work gloves, Fixer a sharp coat.
  - Use Danbooru spellings. Run `python -m tools.tag_check catalog --fetch` and replace anything `reject` before
    committing.
  - Set `danbooru_count` from the cache, and set every `test = "untested"`.
  - Wear: `torn = "torn clothes"`, `wet = "wet clothes"`, `blood = "blood on clothes"`, `dirty = "dirty clothes"`,
    `burnt = "burnt clothes"` (`untested`).

- [ ] **Step 4: Run** `python -m pytest tests/test_wardrobe.py -q` and `python -m tools.tag_check catalog`. Expected:
  PASS, and the report has no `reject` rows.

- [ ] **Step 5: Commit** `Wardrobe catalog: slots, palettes, starter looks, role pieces, wear` and push.

---

### Task 4: Creator answers for stats, body and outfit (`tools/character_answers.py`)

**Files:**
- Modify: `tools/character_answers.py` (`QUESTIONS`, `clean_answers`, `to_design`), `tools/tag_check.py` (`creator`
  mode)
- Modify: `tools/character_creator.py:643` (`options()` gains `"rules": page_rules()` and
  `"wardrobe": wardrobe_options()`)
- Test: `tests/test_character_answers.py`, `tests/test_character_creator_api.py`

**Interfaces:**
- Consumes: `ruleset.chargen.finalize_attributes`, `finalize_skills`, `page_rules`; `narrator.wardrobe.load_catalog`,
  `look_tags`, `ready_looks`, `swap_choices`.
- Produces:
  - New questions:
    - `height_cm`, kind `number`, `min=145`, `max=205`, step `look`.
    - `build`, now kind `choice`, with choices `BUILDS = ["slim", "average", "athletic", "muscular", "heavy"]`.
    - `stats`, kind `stats`, step `stats`, `player_only=True`.
    - `outfit_pick`, kind `outfit`, step `nightwire`.
  - Answers:
    - `answers["height_cm"]: int`.
    - `answers["stats"] = {"attributes": {...}, "skills": {...}}`, finalized.
    - `answers["outfit_pick"] = {"look": str, "role_piece": bool, "palette": str, "swaps": {slot: item_id}}`.
  - `BUILD_TAGS = {"slim": "slim", "average": "", "athletic": "toned", "muscular": "muscular", "heavy": "plump"}`. The
    builder may change the tag strings after `tag_check creator`. Feminine `muscular` adds `muscular female`.
  - `to_design` sets `Design.height_cm` from the answer.
  - `to_design` uses `look_tags(...)` in place of the `outfit` and `colours` text when `outfit_pick` is present.
  - `wardrobe_options() -> dict`: for each lifepath, the ready looks, palettes and swap choices by slot (ids and
    labels only).
  - `wardrobe_record(answers) -> dict`: the spec §3 shape
    `{"looks": {"starter": {"slots": {...}, "palette": id}}, "owned": [ids], "worn": "starter"}`, for Plan 3.

- [ ] **Step 1: Write the failing tests** (in `tests/test_character_answers.py`, using its `good()` helper):
  - `test_height_is_a_bounded_whole_number`:
    - 172 is kept.
    - 144 and 206 raise `BadAnswers` matching `height`.
    - `"172"`, `172.5` and `True` are refused.
    - `to_design(...).height_cm == 172`, and `validate()` passes.
  - `test_build_is_a_choice_mapped_to_tags`:
    - `build="muscular", presentation="feminine"` puts `muscular` and `muscular female` in the tags.
    - `build="tall and lanky"` raises `BadAnswers` matching `build`.
  - `test_build_is_fine_for_50_plus`: every `BUILDS` value with `age="50+"` passes `clean_answers`.
  - `test_stats_use_the_game_rules`:
    - `stats={"attributes": PRESETS["solo"]["attributes"], "skills": PRESETS["solo"]["skills"]}` with `role="solo"`
      is kept as given.
    - Over budget raises `BadAnswers` with the chargen message.
  - `test_stats_rechecked_on_role_change`:
    - `{"tech": 14, "intellect": 14, "cool": 14, "body": 11}` spends exactly 12 for `role="netrunner"`, so it's kept.
    - The same answer with `role="fixer"` spends 13 (tech no longer starts at 11), so it raises `BadAnswers`
      matching `budget`.
  - `test_stats_need_a_role`: `stats` with no `role` raises `BadAnswers` matching `role`.
  - `test_outfit_pick_only_from_ready_looks`, monkeypatching the catalog to a tiny one with one all-`pass` look:
    - It is accepted, and `to_design` tags contain its `look_tags`.
    - An `untested` swap, a look of another lifepath, or more than 2 swaps raises `BadAnswers`.
  - `test_free_text_outfit_still_works_without_ready_looks`: the shipped catalog (all `untested`) gives empty
    `wardrobe_options()["looks"]`, and `outfit="trench coat"` still reaches the tags.
  - In `tests/test_character_creator_api.py`, `test_options_carry_rules_and_wardrobe`: GET `/create/api/options` has
    `rules.budget == 12` and a `wardrobe` key.

- [ ] **Step 2: Run them and see them fail.**

- [ ] **Step 3: Implement it.**
  - `clean_answers` gets the new kinds:
    - `number`: a real `int`, not a bool, within min..max.
    - `stats`: call chargen with the answer's `role`, and turn `ValueError` into `BadAnswers(str(e))`.
    - `outfit`: check the pick against `wardrobe_options()`.
  - `tag_check creator` lists `BUILD_TAGS` values, `_AGES` values and `_LIFEPATH_TAGS` values.
  - The page still sends what it sends today, so the existing API tests stay green.

- [ ] **Step 4: Run the tests and the tag check.**
  - Run `python -m pytest tests/test_character_answers.py tests/test_character_creator_api.py tests/test_character_creator.py -q`.
    Expected: PASS.
  - Run `python -m tools.tag_check creator --fetch`. Expected: no `reject` rows. Replace a rejected build tag and
    re-run.

- [ ] **Step 5: Commit** `Creator answers: stats on the game rules, height, build steps, outfit pick` and push.

---

### Task 5: Creator page for the stats and body steps (`tools/character_creator.html`)

**Files:**
- Modify: `tools/character_creator.html` (`STEPS`, `showForm.field`)
- Test: `tests/test_character_creator_page.py`

**Interfaces:**
- Consumes: `options.rules` from Task 4 (`attributes`, `skills` with `attribute`, `budget`, `skill_budget`, `min`,
  `max`, `growth_max`, `presets`, `primary`).

- [ ] **Step 1: Write the failing page tests:**
  - `test_stats_step_shows_bonus_and_points_left`: the page contains `"stats"` in `STEPS`, the text `points left`, the
    text `up to 16 through play`, and `Suggested for`.
  - `test_height_is_a_range_input`: the page contains `type: "range"` and `cm`.
  - `test_no_weight_field`: neither `weight` nor `kg` appears in the page.

- [ ] **Step 2: Run them and see them fail.**

- [ ] **Step 3: Implement it.**
  - **STEPS:** `[["basics","Basics"],["look","Look"],["stats","Stats"],["nightwire","Nightwire details"],["final","Final touches"]]`.
    The stats step shows only for `kind === "player"`, using a `player_only` filter that mirrors `world_only`.
  - **Stats rows:** one per attribute. Each row has −/+ buttons, the score, the bonus, and the skills it drives, for
    example `Body 13 → +1 · Melee, Athletics`.
    - + is disabled at `max` or with no points left, and − is disabled at `min`.
    - A points-left line sits above the rows.
  - **Skills rows:** the same pattern under their attribute. The cap shows as `max N`, and it lowers live when the
    attribute changes; ranks over the new cap are clipped.
  - **Buttons:** `Suggested for <Role>` loads the preset. Shuffle spends both budgets at random, within the bounds.
  - **The line:** `14 now, up to 16 through play`.
  - **Changing role** on the Basics step resets stats to that role's preset if the saved ones no longer fit.
  - **Height:** a range of 145-205 with a live `172 cm` label. The default is 170 for feminine and androgynous, and
    178 for masculine.
  - **Build:** rendered by the existing `choice` path.
  - All markup uses the existing `el()` helper, never `innerHTML`, which the existing test enforces.

- [ ] **Step 4: Run** `python -m pytest tests/test_character_creator_page.py -q`. Expected: PASS. Then serve it
  locally (`python -m tools.character_creator --root /tmp/cc --port 8768`, no ComfyUI needed for the form) and click
  through the stats step in a browser at 375 px width.

- [ ] **Step 5: Commit** `Creator page: stats step with bonuses and presets, height slider, build steps` and push.

---

### Task 6: Creator page for the outfit step (`tools/character_creator.html`)

**Files:**
- Modify: `tools/character_creator.html`
- Test: `tests/test_character_creator_page.py`

**Interfaces:**
- Consumes: `options.wardrobe[lifepath]` from Task 4 (`looks`, `palettes`, `swaps`), and `outfit_pick` answer shape.

- [ ] **Step 1: Write the failing page tests:**
  - `test_outfit_step_has_shuffle_and_two_swaps`: the page contains `"outfit"`, `Shuffle`, `Role piece` and
    `up to 2`.
  - `test_outfit_falls_back_to_free_text`: the page contains the check `looks.length` (the free-text `outfit` and
    `colours` fields show when it's 0).

- [ ] **Step 2: Run them and see them fail.**

- [ ] **Step 3: Implement it** on the Nightwire details step.
  - The controls, in order:
    1. a starter look (2 cards for the chosen lifepath);
    2. a role piece checkbox, on by default;
    3. palette chips;
    4. two optional slot swaps, each a slot plus a `pass` item;
    5. Shuffle, which re-picks look, palette and swaps from `options.wardrobe` only.
  - If `looks.length === 0` for the lifepath, show the old `outfit` and `colours` text fields instead.
  - Changing lifepath clears `outfit_pick`.

- [ ] **Step 4: Run the page tests.** Then, locally, temporarily mark one look's items `pass` in a scratch copy of
  the catalog (pointed at by `NIGHTWIRE_WARDROBE=<path>`, read by `load_catalog`'s default). Check that the step
  appears, Shuffle stays within the look's lifepath, and a saved character's `/answers` round-trips.

- [ ] **Step 5: Commit** `Creator page: outfit step from tested catalog pieces` and push.

---

### Task 7: Deploy the creator at `/create/` and verify on real infrastructure

Do this only when ComfyUI's queue is empty and the GPU chain isn't mid-batch. Check this with
`curl -s http://192.168.10.41:8188/queue`. The deploy itself is CPU-only, and Step 5's renders go through the
creator's own queue, which already waits for an empty ComfyUI.

**Files:**
- gpu-box: `~/anvil-deploy/stack/docker-compose.yml`, `nginx/nginx.conf`, `dashboard/index.html`,
  `dashboard/create/index.html`, `character-creator/app`, `character-creator/state`
- Mirror into: `homelab-ops/gpubox/docker-compose.yml`, `homelab-ops/gpubox/nginx/nginx.conf`
- Modify: `docs/image-generation-guide.md` (deploy commands), `ROADMAP.md` (the 19b follow-up line)

- [ ] **Step 1: Back up** each gpu-box file as `*.bak-20261202` (ls before writing; never `>` over a host config).

- [ ] **Step 2: Copy the code:**
  `rsync -a --delete --exclude __pycache__ --include 'tools/' --include 'tools/*.py' --include 'tools/*.html' --include 'narrator/' --include 'narrator/**' --include 'ruleset/' --include 'ruleset/*.py' --include 'engine/' --include 'engine/__init__.py' --include 'engine/character.py' --exclude '*' ./ 192.168.10.41:anvil-deploy/stack/character-creator/app/`.
  Then `scp tools/character_creator.html 192.168.10.41:anvil-deploy/stack/dashboard/create/index.html`.

- [ ] **Step 3: Add the compose service** `character-creator`, copying `image-studio`.
  - The command is
    `["python", "-m", "tools.character_creator", "--root", "/state", "--comfy", "http://127.0.0.1:8188", "--ollama", "http://127.0.0.1:11434", "--port", "8768"]`.
  - The volumes are `./character-creator/app:/app:ro` and `./character-creator/state:/state`.
  - Keep user `1000:1000`, `read_only`, `cap_drop: [ALL]`, `no-new-privileges` and `network_mode: host`.

- [ ] **Step 4: Add the nginx routes** exactly as creator plan Task 6 Step 3 (`access_log off;` on both `/create/`
  and `/create/api/`, `proxy_set_header Host $http_host`, `client_max_body_size 16k`).
  - Then run `docker compose up -d --no-deps character-creator` and
    `docker compose exec nginx nginx -t && docker compose exec nginx nginx -s reload`.
  - Add the AI Lab tile "Create a character" → `/create/`. That's a UI change the owner already asked for in the spec.

- [ ] **Step 5: Run the Playwright check over the Tailscale address** `http://100.67.87.32:8080/create/`.
  - The form steps include stats (preset, shuffle, lowering a stat, points left never negative) and height and
    build.
  - A refused word keeps the answers.
  - Four real candidates are drawn, and you lock in and see the sheets.
  - At 375 px width there's no sideways scroll.
  - A second browser context with another link can't read the first.
  - The owner link is refused without its token.
  - There are no console errors.
  - Expected: all pass. Save screenshots to the scratchpad and report them to the owner.

- [ ] **Step 6: Mirror the compose and nginx changes into homelab-ops** (no character state), and update the guide
  and ROADMAP.
  - Commit nightwire `Creator: deployed at /create/ on gpu-box` and push.
  - Commit homelab-ops `gpubox: character creator service and routes` and push. homelab-ops push is OK, since this
    isn't mediabox content.

- [ ] **Step 7: Tell the owner** the link is live, and that photos are still off until they've done the Tailscale
  rule.
