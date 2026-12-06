# Studio restructure, phase 1 (Home + Review) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Home always shows one clear next step and Review is one queue with tabs (New, Fixes, In use, Done), deep links,
better-presented opinions, and the card-model fixes, plus a real 404 page and a publish without `--delete`.

**Architecture:** Two repos. nightwire `tools/review/` (Python build → `_site/`, page `inbox.html`) gets the card-model
changes and the new review UI. homelab-ops `gpubox/dashboard/` gets pure helpers in `studio-ui/model.js` (node-tested,
shared by Home and Review), a shared top bar `studio-ui/topbar.js`, the new Home `index.html`, a `404.html`, and the
nginx change. Review imports `/studio-ui/model.js` and `/studio-ui/topbar.js` from the same host.

**Tech Stack:** Python 3 + pytest (nightwire `.venv`), plain ES modules + `node --test` (node 24), nginx.

**Spec:** `docs/superpowers/specs/2026-12-05-studio-restructure-design.md` (sections 5.2, 5.3, 5.4, 5.5, 5.8 first two
bullets, 7, 7b).

## Global Constraints

- Plain HTML and ES modules, no build step, no framework, no new dependency.
- Never lose or change a saved answer: no code path may PUT or DELETE a verdict the owner did not just make in this
  page session (batch-agree undo deletes only records it wrote and whose `at` still matches).
- `studio-ui/model.js` changes are additive: every existing export keeps its signature and behaviour (old pages keep
  importing it until phase 2/3).
- Phone and desktop: 16 px gutters, no horizontal scroll, thumb-sized buttons (min 44 px tall).
- Wording: plain, short, no jargon. Confidence words exactly: `high` → "sure", `medium` → "fairly sure", `low` →
  "unsure". Part leans exactly: `fine` (green), `look` (amber, "look closely"), `fix` (red, "needs fixing").
- Keys (legend text, spec 5.3): K keep, F fix, R redo, X reject, A agree with Claude, ←/→ pictures, J/↓ next card,
  C compare, ? legend. D stays as a silent alias for redo.
- Answer colours (owner, 2026-12-05), one CSS token each in `studio-ui/tokens.css` (or the page's `:root` if that file
  does not exist): keep = green, fix = yellow, redo = orange, reject = red, agree with Claude = blue. Use the same
  colour on the answer button, its key cap in the legend and `.keys` lines, the verdict badge/dot on a card, and the
  Claude lean chip. Colour is never the only cue: every button and badge keeps its word. Text on yellow/orange is dark.
- Host files: `ls -la` and copy to `<file>.bak-20261205` before overwriting anything on 192.168.10.41; never `>` over
  a file; `nginx -t` before reload.
- Before any `python -m tools.review build`: list `design-data/review/experiments/` and ask nightwire-aa about any
  folder newer than the live `items.json` (the build publishes every folder).
- Claim inbox.html, studio-ui and the home page with nightwire-aa (SendMessage) before the first edit; release after
  promotion.
- Commits: no Co-Authored-By or any AI trailer. design-data is gitignored (never `git add` it).
- Kill scratch servers by port PID only; ports 8765 or 8777 (8766 is taken).

## Review Focus

1. A card with draft per-picture answers and no verdict must never land in "Quick agrees" (a batch agree would replace
   the drafts). → test `isQuickAgree excludes drafts` (Task 4).
2. Undo after "Agree with these N" when the owner changed one of those cards meanwhile must leave that card alone. →
   test `undoable keeps changed records` (Task 4).
3. A fix ticket whose old card is gone and whose URL is on no current card still shows (thumbnail, note, "waiting for
   redraw"), never disappears or links nowhere. → test `fixTicket without any card` (Task 4).
4. A still-check ticket (card id second part is not a project) re-points by URL, not by `card.split('--')[1]`. → test
   `fixTicket re-points a still-check by url` (Task 4).
5. Old `opinions.json` entries (string `parts`, no `headline`/`confidence`) render exactly as before plus a headline
   from the first sentence of `why`. → test `partView accepts plain strings` and `headlineOf falls back` (Task 4).

---

### Task 0: Claim, branches, worktree

**Files:** none (git and messages only).

- [ ] **Step 1:** SendMessage to nightwire-aa: "Claiming inbox.html, tools/review/{producers,marks,__main__}.py,
  homelab-ops studio-ui/ and dashboard index.html for Studio phase 1 (spec 2026-12-05). I'll tell you before each
  review build/publish. installed.json contract unchanged." Wait for an answer before Task 1.
- [ ] **Step 2:** nightwire: create worktree `.claude/worktrees/studio-phase1` on new branch `studio-phase1` from
  `main` (superpowers:using-git-worktrees). Symlink `design-data` from the main checkout if the build needs it.
- [ ] **Step 3:** homelab-ops: `git -C homelab-ops switch -c studio-phase1`.
- [ ] **Step 4:** Baseline: `node --test studio-ui/model.test.js` (in `homelab-ops/gpubox/dashboard`) → all pass;
  `.venv/bin/python -m pytest tests/test_review_*.py tests/test_shorts_cli.py -q` (nightwire worktree) → all pass.

---

### Task 1: "In use" passthrough (spec 5.5c, 7b.1)

**Files:**
- Modify: `tools/review/producers.py` (`characters`, around line 211-258)
- Test: `tests/test_review_producers.py`

**Interfaces:**
- Consumes: `design-data/review/installed.json` = list of `{"src", "before", "at", "note"}`, `src`/`before` repo-relative
  paths starting with `design-data/` (example entry already on disk).
- Produces: character `Item.extra["installed"] = {<picture url>: <before url>}` only when non-empty; before copies at
  `cast/<slug>/<state>/installed-before-<name>.jpg`.

- [ ] **Step 1: failing test** `test_character_card_marks_installed_sheet_with_its_before` — reuse the existing
  character fixture helpers (around line 330); write `dd/<slug>/wardrobe/signature/headangles.png` and
  `.../before/headangles.png`, and `dd/review/installed.json` with one entry whose `src` is
  `design-data/<slug>/wardrobe/signature/headangles.png` (resolve against `ctx["design_dir"]` by stripping the leading
  `design-data/`). Assert:
  ```python
  (item,) = P.characters(c)
  url = "/review/media/cast/mama/signature/headangles.jpg"
  assert item.extra["installed"] == {url: "/review/media/cast/mama/signature/installed-before-headangles.jpg"}
  ```
  Second test `test_character_card_without_installed_has_no_key`: no installed.json → `"installed" not in item.extra`.
  Third `test_installed_entry_for_a_missing_file_is_ignored`: `src` that is not on the card → no key, no error.
- [ ] **Step 2:** run `.venv/bin/python -m pytest tests/test_review_producers.py -k installed -v` → FAIL (KeyError).
- [ ] **Step 3:** implement `_installed(design_dir: Path, src: dict[str, Path], site: Path, rel: str) -> dict[str, str]`
  in producers.py: read installed.json (missing or invalid JSON → `{}`), map each entry's `src` path to the card URL via
  `src` (compare resolved paths), web_copy `before` when it exists; set on the Item only when non-empty.
- [ ] **Step 4:** rerun → PASS; whole `tests/test_review_producers.py` → PASS.
- [ ] **Step 5:** commit `Review: a sheet another session already installed is marked in use, with the one it replaced`.

### Task 2: Carry a keep by identical file (spec 5.5a, 7b.2)

**Files:**
- Modify: `tools/review/producers.py` (new function after `_carried`), `tools/review/__main__.py` (call after
  `build_items`, before `attach_opinions`)
- Modify: spec `docs/superpowers/specs/2026-12-05-studio-restructure-design.md` 7b.2 (see ruling)
- Test: `tests/test_review_producers.py`

**Interfaces:**
- Consumes: `registry.SOURCES` (`{url: source path}`, filled by `web_copy` during the build), the store
  `ctx["images"]`, the built `items`.
- Produces: `carry_identical(items: list[Item], images: dict, sources: dict[str, str]) -> int` (number of pictures
  newly carried). Adds `url: "keep"` to `extra["carried"]` of `character` items for asked pictures (files + compare
  with `judge`) that have no saved answer and whose source file's sha256 equals the source of a picture the owner kept
  (a part with verdict keep, or every asked picture of a whole-card keep without parts) on any other item.

Ruling written into spec 7b.2: match on identical bytes across all cards, not "same project": experiment cards (where
the peer shows sheet changes) use the folder name as project, so a same-project rule would never match; identical bytes
are by definition the same picture, so a different person's picture cannot be hidden.

- [ ] **Step 1: failing tests**
  - `test_identical_file_kept_on_an_experiment_is_carried_on_the_character_card`: two Items, a `test` item with
    `files=["/review/media/exp/x.jpg"]` and a `character` item with compare entry `{"url": "/review/media/cast/a/signature/expressions.jpg", "judge": True}`;
    `sources` maps both URLs to two different paths with identical bytes; `images = {test_id: {"verdict": "keep", "at": "2026-12-05T10:00:00+00:00"}}`.
    Assert return `1` and `char.extra["carried"] == {"/review/media/cast/a/signature/expressions.jpg": "keep"}`.
  - `test_different_bytes_are_not_carried` → returns 0, carried unchanged.
  - `test_a_picture_answered_on_its_own_card_is_not_overwritten`: character record has a part on that URL with verdict
    fix → not carried.
  - `test_a_kept_part_carries_but_a_fixed_part_does_not`: the experiment record has `parts` keep on one URL, fix on
    another.
- [ ] **Step 2:** run `-k "identical or carried or different_bytes"` → FAIL (AttributeError).
- [ ] **Step 3:** implement; hash each source once (dict cache); skip URLs without a source or a missing file.
- [ ] **Step 4:** call it in `__main__.main` and print `carried N identical picture(s)` when N > 0; tests PASS; full
  review tests PASS.
- [ ] **Step 5:** edit spec 7b.2 as ruled; commit `Review: a picture kept on any card is not asked again when the same file shows up on a character card`.

### Task 3: Small build fixes (spec 5.5b, 5.8, 7b.3)

**Files:**
- Modify: `tools/review/marks.py` (`fix_list`), `tools/review/__main__.py` (pass projects), `tools/shorts/__main__.py:440`
- Test: `tests/test_review_marks.py`, `tests/test_review_producers.py`, `tests/test_shorts_cli.py`

**Interfaces:**
- Produces: `fix_list(store, sources, titles, projects: dict[str, str] | None = None)`; each entry gains
  `"project": projects.get(card)` (None when the card is no longer built). `__main__` passes `{i.id: i.project for i in items}`.

- [ ] **Step 1: failing tests**
  - `test_fix_list_carries_the_card_project` (marks): `projects={"still-check--ed-kaede-mori-82--abc": "kaede-mori"}` →
    entry `project == "kaede-mori"`; a card not in `projects` → `project is None`.
  - `test_head_angles_and_body_views_are_asked_and_change_the_card` (producers): extend the existing character fixture
    with `headangles.png` and `views.png`; assert their compare entries have `judge: True`, and rewriting
    `headangles.png` with other bytes changes `item.id`. (Pins 5.5b, which the current code already does.)
  - `test_shorts_page_publish_line_does_not_delete` (shorts cli): run `cmd_page` the way the existing page test does
    (or `capsys` on `main(["page"])` with a tmp data dir) and assert `"--delete" not in out` and
    `"rsync -a " in out`.
- [ ] **Step 2:** run them → the marks and shorts tests FAIL, the head-angles test PASSES (already true; keep it).
- [ ] **Step 3:** implement both changes (drop `--delete` from the printed line; add a comment that the shorts tree
  holds other publishers' files).
- [ ] **Step 4:** `.venv/bin/python -m pytest tests/test_review_*.py tests/test_shorts_cli.py -q` → PASS.
- [ ] **Step 5:** commit `Review fixes list knows each card's project; shorts publish no longer deletes other pages`.

### Task 4: Shared review helpers in model.js (spec 5.2, 5.3, 5.4, 7b.3–7b.6)

**Files:**
- Modify: `homelab-ops/gpubox/dashboard/studio-ui/model.js` (append), `pickVerdicts` (add `at`)
- Test: `homelab-ops/gpubox/dashboard/studio-ui/model.test.js`

**Interfaces (Produces, all pure, exported):**
- `isDone(rec) -> boolean`: `!!(rec?.verdict || (rec && !rec.parts && rec.note))` (the review page's current rule).
- `tabOf(it, rec, now = Date.now()) -> 'new'|'inuse'|'done'|'archive'`: not done → `'inuse'` when
  `Object.keys(it.extra?.installed || {}).length`, else `'new'`; done → `'done'` when `rec.at` missing or within 14 days,
  else `'archive'`.
- `headlineOf(o) -> string`: `o.headline` or the first sentence of `o.why` (split on `/(?<=\.)\s/`), `''` without `o`.
- `confidenceWord(o) -> string`: `{high:'sure', medium:'fairly sure', low:'unsure'}[o?.confidence] || ''`.
- `partView(o, url) -> {text, lean} | null`: `o.parts[url]` as string → `{text, lean: ['fix','redo','reject'].includes(o.lean) ? 'look' : 'fine'}`;
  as object → `{text: p.text || '', lean: ['fine','look','fix'].includes(p.lean) ? p.lean : 'fine'}`; missing → null.
- `askedUrls(it) -> string[]`: `it.files` + `it.compare.filter(c => c.judge).map(c => c.url)` (same as inbox `asked`).
- `whatsNew(it) -> {fresh: number, carried: number}`: asked URLs split by `it.extra?.carried`.
- `isQuickAgree(it, rec) -> boolean`: `!rec` (no record at all, so no drafts) and `it.kind !== 'pick'` and no
  `extra.installed` and `o.lean === 'keep'` and `o.confidence === 'high'` and `askedUrls(it).length` and every asked
  URL's `partView` lean is `fine` or absent.
- `undoable(written, verdicts) -> string[]`: `written` = `[{id, at}]` recorded right after each batch PUT; returns ids
  whose current `verdicts[id]?.at === at`.
- `fixTicket(f, items, verdicts) -> {status, card, url, restore}`:
  target = last item (in list order) whose files or compare URLs contain `f.url` and that is not done, else last such
  item at all, else last item with `project === f.project` (when `f.project`) that has a frame whose label equals
  `f.label` or starts with `f.label + ' '` (that frame's URL becomes `url`); `status`: `'done'`/`'again'` from the
  existing `fixStatus`; else `'redrawn'` when target exists, `target.id !== f.card` and the target record has no part
  for `url`; else `'redrawn'` when `f.changed > f.at`; else `'waiting'`. `card` = target id or null. `restore` =
  `f.verdict === 'reject'` and some item has `extra.installed[f.url]`.
- `nextUp({fresh, inuse, redrawn}) -> {label, href}`: fresh > 0 → `Review ${n} card(s)` / `/review/?tab=new&open=next`;
  else inuse > 0 → `Check ${n} change(s) already in use` / `/review/?tab=inuse&open=next`; else redrawn > 0 →
  `Check ${n} redraw(s)` / `/review/?tab=fixes&open=next`; else `All caught up` / `/make/`.
- `statusLight({sys, queue, batch, training}) -> {state: 'idle'|'busy'|'in use'|'down', text}`: same rules as today's
  home `status()` (busy when ComfyUI runs, a batch runs or a Train run is `running`; in use when VRAM used > 1.5 GB;
  down when `sys` is null); `text` names what runs (reuse `nowRendering` and `trainingChip`).
- `pickVerdicts`: each value also gets `at: p.at` (additive).

- [ ] **Step 1: failing tests** — one `test()` per function with the spec's values, including the Review Focus ones:
  ```js
  test('isQuickAgree excludes drafts', () => {
    const it = { id: 'a', kind: 'character', files: ['/u1'], compare: [], extra: { opinion: { lean: 'keep', confidence: 'high' } } };
    assert.equal(isQuickAgree(it, undefined), true);
    assert.equal(isQuickAgree(it, { verdict: null, parts: { '/u1': { verdict: 'fix' } } }), false);
    assert.equal(isQuickAgree({ ...it, extra: { opinion: { lean: 'keep', confidence: 'medium' } } }, undefined), false);
    assert.equal(isQuickAgree({ ...it, extra: { opinion: { lean: 'keep', confidence: 'high', parts: { '/u1': { text: 'arm', lean: 'look' } } } } }, undefined), false);
  });
  test('undoable keeps changed records', () =>
    assert.deepEqual(undoable([{ id: 'a', at: 't1' }, { id: 'b', at: 't2' }], { a: { at: 't1' }, b: { at: 't9' } }), ['a']));
  test('fixTicket without any card', () =>
    assert.deepEqual(fixTicket({ card: 'x--gone--1', url: '/old.jpg', label: 'L', at: 't', verdict: 'fix' }, [], {}),
      { status: 'waiting', card: null, url: '/old.jpg', restore: false }));
  test('fixTicket re-points a still-check by url', () => {
    const items = [{ id: 'still-check--ed-kaede-mori-82--new', project: 'kaede-mori', files: ['/s.jpg'], compare: [], extra: {} }];
    assert.equal(fixTicket({ card: 'still-check--ed-kaede-mori-82--old', url: '/s.jpg', label: 'x', at: 't', verdict: 'fix' }, items, {}).card, items[0].id);
  });
  test('partView accepts plain strings', () => {
    assert.deepEqual(partView({ lean: 'keep', parts: { '/u': 'fine hands' } }, '/u'), { text: 'fine hands', lean: 'fine' });
    assert.deepEqual(partView({ lean: 'fix', parts: { '/u': 'arm' } }, '/u'), { text: 'arm', lean: 'look' });
  });
  test('headlineOf falls back', () => assert.equal(headlineOf({ why: 'Face matches. Hair too.' }), 'Face matches.'));
  ```
  plus `tabOf` (new / inuse / done at 13 days / archive at 15 days), `confidenceWord` (three words + ''),
  `whatsNew` ({fresh: 1, carried: 2} case), `fixTicket` (redrawn on a newer card; done after a newer keep part;
  restore flag; label fallback by project), `nextUp` (four branches, singular/plural), `statusLight` (down, busy,
  in use, idle), `pickVerdicts` includes `at`.
- [ ] **Step 2:** `node --test studio-ui/model.test.js` → FAIL (not exported).
- [ ] **Step 3:** implement in model.js.
- [ ] **Step 4:** rerun → all PASS (old tests included).
- [ ] **Step 5:** commit (homelab-ops) `Studio: shared review helpers (tabs, fix tickets, quick agrees, next up, status light)`.

### Task 5: Shared top bar and 404 page (spec 5.1 top bar, 5.8, 7b.6)

**Files:**
- Create: `homelab-ops/gpubox/dashboard/studio-ui/topbar.js`, `homelab-ops/gpubox/dashboard/404.html`
- Modify: `homelab-ops/gpubox/dashboard/studio-ui/studio.css` (top bar block), `homelab-ops/gpubox/nginx/nginx.conf`
  (`location /`)

**Interfaces:**
- Consumes: `statusLight` (Task 4).
- Produces: `mountTopBar(current: 'home'|'review'|'make'|'library'|'lab') -> void` — prepends
  `<header class="topbar">` to `document.body`: "Nightwire Studio" link `/`, five tabs, status light (`<a href="/systems/">`)
  polling `/svc/comfy/system_stats`, `/svc/comfy/queue`, `/designs/api/batch`, `/train/api/status` every 10 s.
  Phase-1 hrefs: Home `/`, Review `/review/`, Make `/make/`, Library `/approved/` (becomes `/library/` in phase 2), Lab `/lab/`.
  Exported `ROOMS` array so phase 2 changes one line.

- [ ] **Step 1:** add a node test `ROOMS has five rooms in order` (ids `home, review, make, library, lab`) to
  model.test.js importing from `./topbar.js` — guard DOM use so the module imports in node (only touch `document`
  inside `mountTopBar`). Run → FAIL.
- [ ] **Step 2:** implement topbar.js + CSS (sticky, wraps to two rows under 600 px, current tab underlined, light
  dot green/amber/blue/red for idle/busy/in use/down, `aria-current="page"`).
- [ ] **Step 3:** `404.html`: same fonts and studio.css, `mountTopBar('home')`, "Nothing here", link Home and Review.
- [ ] **Step 4:** nginx `location /`: `try_files $uri $uri/ =404;` and server-level `error_page 404 /404.html;`
  (keep every other location). Tests PASS.
- [ ] **Step 5:** commit `Studio: shared top bar with status light; real 404 page`.

### Task 6: Home "Next up" (spec 5.2)

**Files:**
- Modify: `homelab-ops/gpubox/dashboard/index.html` (rewrite body and script; keep background, fonts, Recent row)
- Modify: `studio-ui/studio.css` (next-up block)

**Interfaces:**
- Consumes: `loadData()` (shell.js), `tabOf`, `fixTicket`, `nextUp`, `statusLight`, `agreement`, `mountTopBar('home')`;
  `/review/fixes.json`.

Content, top to bottom: top bar; attention banner only when `statusLight` is `down`, the batch has `failed`, or a
service check fails (reuse the `/svc/*/health` endpoints); one primary button from `nextUp` with a line under it
(while a render or Train run is going, its title from `nowRendering`/`trainingChip`); three counters linking to
`/review/?tab=new`, `?tab=fixes`, `?tab=done` — "Waiting for you" (new + inuse), "Fixes open" (tickets not done),
"Done this week" (verdicts with `at` in the last 7 days); Recent decisions (12, as today) with
`href="/review/?card=<id>"`; footer keeps "Studio words" and Pause background. Removed: the hover menu and side panel,
stage strip (moves to Make in phase 2), `/lab/running.json` fetch.

- [ ] **Step 1:** write the page.
- [ ] **Step 2:** check with a scratch server: `python3 -m http.server 8777` in `gpubox/dashboard` cannot proxy the
  APIs, so instead deploy to staging in Task 10; here only check the page loads without module errors in Chrome with
  the APIs failing (empty state "All caught up", no exceptions in console). Kill the server by port PID.
- [ ] **Step 3:** commit `Studio home: one Next up button, three counters, recent decisions open their card`.

### Task 7: Review — tabs, deep links, legend (spec 5.3, 7b.7)

**Files:**
- Modify: `nightwire/tools/review/inbox.html`

**Interfaces:**
- Consumes: from `/studio-ui/model.js`: `isDone`, `tabOf`, `fixTicket`, `pickVerdicts`, `askedUrls`;
  `mountTopBar('review')`.
- Produces (inside inbox.html, used by Tasks 8–9): `TAB` (current tab), `openCard(id, url?)`.

Changes:
- `<script>` → `<script type="module">`; import the helpers; `done(it)` becomes `isDone(merged[it.id])` where
  `merged = {...verdicts, ...pickVerdicts(items, picks)}` (picks still saved through their own endpoint).
- Colour tokens aligned with studio.css (copy the `--` variables it uses; keep the page's own layout CSS).
- Tabs row under the top bar: New · Fixes · In use · Done, each with a count; `?tab=` in the URL (default `new`;
  unknown → `new`); switching uses `history.replaceState`.
  - New / In use: today's sectioned grid filtered by `tabOf`.
  - Done: `tabOf === 'done'`, newest first, plus a closed `<details>` "Older answers" with `archive`.
  - Fixes: tickets from `fixes.json` through `fixTicket` (drop `again`), grouped *redrawn, check it* → *waiting for
    redraw* → *put the old one back* (restore) → *done*; each tile shows the thumbnail, title · label, note, status
    chip; tile opens `openCard(ticket.card, ticket.url)` or, without a card, the picture big with the note.
- `?card=<id>[&pic=<url>]` opens that card in the viewer at that picture (switching to its tab); unknown id → toast
  "That card is gone" and the tab stays.
- `?open=next` opens the first card of the tab in page order; after each answer the viewer moves to the next card of
  the same tab (today's `goOn`/`nextCard`, restricted to the tab). In Fixes, "next" walks *redrawn* tickets.
- Filters (kind, project, Claude suggests) move into a closed `<details>` "Filter"; they still read/write `?kind`,
  `?project`, `?lean`.
- Keys per Global Constraints: add `x` reject, `r` redo (D alias), `c` compare (Task 9 fills it; until then no-op),
  `ArrowDown` = J, `?` toggles a legend overlay listing every key. Update both `.keys` lines to match.

- [ ] **Step 1:** implement.
- [ ] **Step 2:** `.venv/bin/python -m pytest tests/test_review_*.py -q` → PASS (build still copies the page).
- [ ] **Step 3:** commit `Review: one queue with New, Fixes, In use and Done tabs; card links; key legend`.

### Task 8: Review — opinions presented (spec 5.4.1–3, 5.4.7, 5.4.8)

**Files:**
- Modify: `nightwire/tools/review/inbox.html` (`take`, `drawView`, `card`, `pictureRow`, answer paths)

**Interfaces:**
- Consumes: `headlineOf`, `confidenceWord`, `partView`, `whatsNew` (Task 4).

Changes:
- `take(it)`: top line = lean chip + confidence word + headline; "why" still opens on click; the per-picture list uses
  `partView(o, url).text`.
- Card body and viewer: "What's new" line `"N new to check · M carried from your keeps"` (omit the second half when
  M = 0). In the viewer strip, carried asked pictures move to the end inside a collapsed "M carried ▸" toggle; the
  viewer opens on the first fresh asked picture.
- Strip and side-by-side captions: a dot per picture from `partView(...).lean` (class `dot fine|look|fix`, title
  "Claude: fine / look closely / needs fixing").
- Fix prefill: pressing Fix (button or F) on a picture whose lean is `look`/`fix` puts `partView(...).text` (else
  `o.fix`) into that picture's empty note, editable.
- Disagree reason: after a saved answer whose keep/needs-work side differs from my lean (same rule as `agreement`), a
  row "What did I miss? face · outfit · body · style · other" shows for 3 s in the viewer footer (it never blocks J or
  the auto-advance). A tap re-sends the body just saved with `"<word>: "` prefixed: whole-card answers → the note;
  per-picture answers → the note of the first asked picture whose verdict differs from my part lean (else the first
  asked picture). Sent only if `verdicts[id].at` still equals the `at` returned by the save.

- [ ] **Step 1:** implement.
- [ ] **Step 2:** pytest as in Task 7 → PASS.
- [ ] **Step 3:** commit `Review: headline and confidence first, what's new on each card, my per-picture dots, fix text ready, one-tap disagree reason`.

### Task 9: Review — Quick agrees, trust meter, compare (spec 5.4.4–6, 7b.5)

**Files:**
- Modify: `nightwire/tools/review/inbox.html`

**Interfaces:**
- Consumes: `isQuickAgree`, `undoable`, `agreement`, `claudeAnswer`/`saveAgree` (existing in inbox.html).

Changes:
- New tab: two lanes. "Quick agrees" (cards where `isQuickAgree`) as a thumbnail grid with one button
  `Agree with these N` and, beside it, the trust line for the lane's kinds:
  `you agreed with Claude on S of T <kind> cards this month` from `agreement(items.filter(kind), merged, now, 30)`
  (one line per kind present; omitted when T = 0). Each tile opens the card alone. Below: "Needs your eye", today's
  grid with every other New card.
- Agree with these N: for each card, `saveAgree(it)` (N single PUTs, in order), recording `{id, at: verdicts[id].at}`
  after each; a toast "Saved N · Undo" for 10 s; Undo sends DELETE for `undoable(written, verdicts)` only, then
  reloads verdicts. A failed PUT stops nothing else and is reported ("Not saved: k of N").
- The old "Agree with Claude on N…" checklist dialog stays for the "Needs your eye" lane (unchanged).
- Reference rail (one-at-a-time view, character and still-check cards): the item's non-asked compare entries whose
  label matches `/turnaround|portrait|kept still/i`, at most 3, as a narrow column (a row under the picture on
  phones); clicking one makes it the compare reference.
- Compare (C or a button): the current picture and the chosen reference (default: the rail's first) side by side at
  the same height; wheel/pinch zoom and drag pan apply the same `transform` to both; C or Esc leaves.

- [ ] **Step 1:** implement.
- [ ] **Step 2:** pytest → PASS.
- [ ] **Step 3:** commit `Review: quick agrees lane with undo and a trust line; reference rail and side-by-side compare`.

### Task 9b: Auto-refresh and new tabs (owner request 2026-12-05, relayed by nightwire-aa)

**Files:**
- Modify: `homelab-ops/gpubox/dashboard/index.html` (Home), `nightwire/tools/review/inbox.html` (Review)

Owner's words: "can you have nightwire studio auto refresh page after certain amounts of time? also when i click
section can it open new tab?"

- Home: every 60 s while `document.visibilityState === 'visible'` (and once on becoming visible again), re-run the
  data load and re-render the Next up button, counters, banner and Recent decisions in place (no page reload). Failed
  fetches keep the last good numbers.
- Home: every link that leaves Home (top bar rooms, Next up, counters, Recent decisions, footer links) opens in a new
  tab: `target="_blank" rel="noopener"`. `mountTopBar` gains an optional second argument `{newTab: true}` used only by
  Home (other pages keep same-tab navigation).
- Review: every 60 s while visible, re-fetch `items.json`, verdicts and picks; when anything changed, re-draw the
  current tab (counts, sections) only when the owner is not mid-answer: viewer closed, no input/textarea focused, no
  box being drawn, no dialog open, and no key or pointer input for 60 s. Otherwise wait for the next tick. Keep tab,
  filters and scroll position. Show a small "updated hh:mm" note in the tabs row after a re-draw. Never PUT or DELETE
  from the refresh path.
- Interval is one constant per page (`REFRESH_MS = 60000`).

- [ ] **Step 1:** implement both pages.
- [ ] **Step 2:** node --test (homelab-ops) and pytest review tests PASS; headless check: Home re-renders on a forced
  tick; Review re-draws on a changed items.json only when idle, never while the viewer is open; no PUT/DELETE.
- [ ] **Step 3:** commit each repo: `Studio home refreshes itself every minute; its links open in a new tab` and
  `Review refreshes itself every minute when you are not mid-answer`.

### Task 10: Opinions backfill, staging, live checks, promotion (spec 6, 7, 7b.5, 7b.8)

**Files:**
- Modify (data, not committed): `design-data/review/opinions.json` (single keys after a fresh read)
- Host: `~/anvil-deploy/stack/dashboard/{studio-ui,next,review-next,404.html}`, `~/anvil-deploy/stack/nginx/nginx.conf`

- [ ] **Step 1: backfill.** For every waiting card (New + In use on the live items), add `headline` (≤ 15 words) and
  `confidence` to its opinion; for keep leans with no doubts, `parts` stay strings. Write any missing opinions in full
  (lean, 3–5 sentence why, parts per picture, fix/answer for fix/redo).
- [ ] **Step 2: deploy shared code (additive).** On the box `ls -la` and `.bak-20261205` copies of `studio-ui/*`; rsync
  `studio-ui/` (model.js, topbar.js, studio.css) and `404.html`. Old home still works (spot-check `/` in Chrome).
- [ ] **Step 3: stage.** Check experiments/ (Global Constraints), tell nightwire-aa, build from the worktree, rsync
  `_site/` to `dashboard/review-next/`; copy the new `index.html` to `dashboard/next/index.html`.
- [ ] **Step 4: check staging in Chrome, read-only** (answer nothing; real store): `/next/` shows the right button and
  counts matching `/review-next/` tab counts; `?tab=new&open=next` opens the first card; each tab renders; a Fixes
  ticket for a still-check opens its card; `?card=` from Recent opens that card; legend `?`; compare with synced zoom;
  phone width (resize to 390 px): no horizontal scroll. Console clean.
- [ ] **Step 5: owner gate.** Send the owner the two staging links and what to try; wait for their OK.
- [ ] **Step 6: promote.** `.bak-20261205` of `index.html`, `review/index.html` and `nginx.conf`; copy home to `/`,
  rsync `_site/` to `review/`; nginx edit, `docker exec <nginx container> nginx -t`, reload; check `/nope` → 404 page
  with status 404 (`curl -o /dev/null -w '%{http_code}'`), `/review/`, `/`, `/productions/`, `/approved/`, `/lab/`,
  `/designs/`, `/create/`, `/studio/`, `/shorts/` → 200. Move `next/` and `review-next/` to
  `_archive/2026-12-05/staging/`.
- [ ] **Step 7:** merge `studio-phase1` into main in both repos (no force-push), push; tell nightwire-aa the claim is
  released and that the review page now imports `/studio-ui/`.
