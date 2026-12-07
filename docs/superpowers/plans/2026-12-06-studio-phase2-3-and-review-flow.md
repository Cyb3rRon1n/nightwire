# Studio phase 2-3 + review flow additions: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Finish the approved Studio restructure (Library room, Make tiles + board, Lab with live status, retire old pages, one look) and add five owner-approved review/Home features (session progress, opinion hidden until answered, phone swipe, pick-the-better-of-two, Home showing mode).

**Architecture:** Static pages on gpu-box-4u nginx (`~/anvil-deploy/stack/dashboard`, served on :8080) built from two repos: homelab-ops `gpubox/dashboard/` (Home, Make, Lab, Library, Systems, Train, `studio-ui/` shared modules, `gpubox/nginx/nginx.conf`) and nightwire `tools/review/inbox.html` (the Review page, built by `python -m tools.review build` and published by the nightwire-aa session). Pages share `/studio-ui/` (model.js helpers with node tests, topbar.js, studio.css + topbar.css). Every page reads live JSON (`/review/items.json`, `/designs/api/images`, `/designs/api/picks`, `/designs/api/batch`, `/svc/comfy/queue`, `/train/api/status`); there is no build step for homelab-ops pages.

**Tech Stack:** plain HTML + ES modules + CSS, nginx config, node `--test` for `studio-ui/model.test.js`, pytest for nightwire `tests/test_review_*.py`.

**Spec:** `docs/superpowers/specs/2026-12-05-studio-restructure-design.md` (sections 5.1, 5.6, 5.7, 5.8, 5.9 and phases 2-3) for Tasks 1-6. Tasks 7-10 have no separate spec: the owner approved them from this list on 2026-12-06 ("all group 1 and all of group 2. continue what you think is best"), research notes are in Task text.

## Global Constraints

- Owner dislikes page scrolling and empty space: Home stays one screen (no page scroll at 1280x650 and up, phone = still + Next up only). Other rooms may scroll but fill the width; no big empty bands.
- Rooms open in the SAME tab (no `target="_blank"` on room links); the shared top bar (`mountTopBar(room)` from `/studio-ui/topbar.js`) is on every room; its Library tab must point at `/library/` once Task 1 lands.
- Look: dark glass panels, Rajdhani display / Inter body, colour tokens from `studio-ui/studio.css` `:root` (`--ans-keep` green, `--ans-fix` yellow, `--ans-redo` orange, `--ans-reject` red, `--ans-agree` blue). Touch targets >= 44px. Phone width (390px): no horizontal overflow.
- Never use the GPU. Never open or mention the `mature-lab` folder or anything mature in design-data.
- Host files: before overwriting any live file on 192.168.10.41, `ls -la` it and copy to `<file>.bak-20261206d`; never `>` over a file; never `rm -rf` a variable path. Archive, never delete: retired pages move to `~/anvil-deploy/stack/dashboard/_archive/2026-12-06/`.
- Staging: new or changed homelab-ops pages are first installed under `/next/<room>/` on the box (e.g. `~/anvil-deploy/stack/dashboard/next/library/`) for the owner to look at; the controller promotes them. Implementers do NOT install anything live and do NOT reload nginx.
- Review page (nightwire `tools/review/inbox.html`): implementers commit on branch `studio-phase2` in the worktree only; never publish/rsync; the controller merges and tells nightwire-aa, whose next publish carries it.
- Commits: no Co-Authored-By or any AI trailer. homelab-ops never gets mature/mediabox content.
- `design-data/` is gitignored in nightwire: never `git add` it.

## Review Focus

1. Library with zero kept stills or an unreachable `/world/index.html` / `/approved/index.html`: page still renders its other tabs with a plain "nothing here yet" line, no blank page.
2. Redirects must not break the data fetches: Home and Library read `/world/index.html` and `/approved/index.html` (exact files), while `/world/` and `/approved/` (the room URLs) 301 to `/library/...`.
3. Review opinion hidden until answered: a card with no opinion, a card the owner already answered (opinion shown), the quick-agree lane (it needs the opinion: must stay usable after reveal).
4. Swipe: vertical scrolling on a phone must still scroll; only a clear horizontal swipe (> 80px, mostly horizontal) answers, and it can be undone like a key answer.
5. Pairwise on a card with 2 pictures (one comparison), 3 (odd count), and 8; cancelling half-way changes nothing.

---

### Task 1: Library room (`/library/`)

**Files:**
- Create: homelab-ops `gpubox/dashboard/library/index.html`
- Modify: homelab-ops `gpubox/dashboard/studio-ui/topbar.js` (Library href `/library/`), `gpubox/dashboard/studio-ui/bar.js` (ROOM map: `library: 'library'`), `gpubox/dashboard/studio-ui/studio.css` (a scoped `.library` block)
- Modify: homelab-ops `gpubox/dashboard/index.html` (Home): fetch `/world/index.html` instead of `/world/`, `/approved/index.html` instead of `/approved/`; hero and "All stills" link to `/library/#stills`, cast heading link to `/library/#cast`.

**Interfaces:**
- Produces: `/library/` with anchors `#stills`, `#cast`, `#places`, `#shorts`; Task 4 redirects old URLs to these.

- [ ] Page uses `studio.css`, `mountTopBar('library')`, the same kept-still rule as Home (`/designs/api/images` verdict keep|original AND id is a `figure[data-id]` in `/world/index.html`, title from `figcaption strong`, newest first; images `/world/<id>.jpg`, full `/world/<id>-full.jpg`).
- [ ] Tabs (buttons, not page scroll sections): Stills (grid of kept stills + filter chips: All plus one chip per cast first-name that appears in any title, case-insensitive), Cast (portraits parsed from `/approved/index.html` `#chars figure`: `c-<slug>.jpg`, name, turnaround link `t-<slug>-full.jpg`), Places (`/approved/index.html` `#places figure`), Shorts (cards linking `/shorts/` and `/shorts/loops/`). The tab in the URL hash is opened on load and kept in the hash on change.
- [ ] Clicking any picture opens an in-page viewer (full-screen overlay, the `-full.jpg`, title, prev/next buttons and arrow keys, Esc / close button, swipe left/right on touch); never a new tab.
- [ ] Empty/unreachable source: that tab shows one plain line ("No kept stills yet: keep stills in Review and they show here"), other tabs work.
- [ ] Verify with a headless check or a small node/JS test of any pure helper you add (e.g. filter-chip extraction) in `studio-ui/model.js` + `model.test.js` (`node --test gpubox/dashboard/studio-ui/model.test.js` passes).
- [ ] Stage: copy to the box as `~/anvil-deploy/stack/dashboard/next/library/index.html` (create dir), and report the URL `http://192.168.10.41:8080/next/library/`. Do not touch live files.
- [ ] Commit on homelab-ops branch `studio-phase2`.

### Task 2: Make room (tiles + production board)

**Files:** Modify homelab-ops `gpubox/dashboard/make/index.html`; read `gpubox/dashboard/productions/index.html` for the board.

- [ ] Tiles, each to a working tool: Cast designs (`/designs/`), Player character (`/create/`), Image studio (`/studio/`), Blender stages (`/stages/`). Remove any "coming soon" tile. Character and Place no longer both point at `/designs/`.
- [ ] The production board (today's `/productions/` content incl. the stage strip) below the tiles, at anchor `#board`, live data as productions does today.
- [ ] `mountTopBar('make')`, same tab links. Stage at `/next/make/`. Commit.

### Task 3: Lab room (experiments, Train, How it's made, live Running now)

**Files:** Modify homelab-ops `gpubox/dashboard/lab/index.html`; read `gpubox/dashboard/pipeline/index.html` for the explainer; `lab/running.json` stops being read.

- [ ] Experiments: from `/review/items.json` items with `kind === 'test'` and verdicts (`/designs/api/images` merged with `pickVerdicts(items, picks)` exactly as Home does): counts Waiting / Decided, and the newest 8 waiting as small cards linking `/review/?card=<id>`.
- [ ] Train card linking `/train/` with the live `trainingChip(/train/api/status)` line.
- [ ] Running now from `nowRendering(/designs/api/batch, /svc/comfy/queue)` (model.js), hidden when idle.
- [ ] "How it's made" section at `#how` with the pipeline explainer content folded in. Link to `/shorts/library/` (grey-box poses) here.
- [ ] `mountTopBar('lab')`. Stage at `/next/lab/`. Commit.

### Task 4: Retire, archive, redirects (nginx)

**Files:** Modify homelab-ops `gpubox/nginx/nginx.conf` (repo copy only; controller installs). Write the archive commands into the task report for the controller to run.

- [ ] 301s: `/productions/` → `/make/#board`, `/pipeline/` → `/lab/#how`, `= /approved/` → `/library/#cast`, `= /world/` → `/library/#stills`, `/designs/review/` → `/review/`. Exact-match locations for `/approved/` and `/world/` so `/approved/index.html`, `/approved/*.jpg`, `/world/index.html`, `/world/*.jpg` keep serving.
- [ ] Remove the `/lab-ui/` location (502, unused).
- [ ] List the archive moves for the controller: `style/`, `sky/`, `shorts/local-tests/`, `shorts/saeko-rin-izakaya/sheet/`, `designs/review/` into `_archive/2026-12-06/` (check each exists first; leave anything not listed).
- [ ] Validate the config text in a throwaway container if docker is available locally (`docker run --rm -v $PWD/gpubox/nginx/nginx.conf:/etc/nginx/conf.d/default.conf:ro nginx:alpine nginx -t`), else report that the controller must run `nginx -t` on the box. Commit.

### Task 5: Home showing mode

**Files:** Modify homelab-ops `gpubox/dashboard/index.html`, `studio-ui/studio.css`.

- [ ] A button on the hero ("Show", 44px, beside the arrows) puts the hero section into the browser's full screen (`requestFullscreen`), stills keep cycling, a larger caption and the cast faces strip along the bottom; Esc or the button leaves. Hidden when the Fullscreen API is missing.
- [ ] Home stays one screen. Stage at `/next/home/` (index.html with its css path pointed at a staged copy as before: `/next/home/studio.css`). Commit.

### Task 6: One look on the remaining homelab-ops rooms

**Files:** homelab-ops `gpubox/dashboard/train/index.html`, `systems/index.html`, `404.html`.

- [ ] Train and Systems use the shared tokens/fonts/glass panels from studio.css and `mountTopBar` (Systems: `mountTopBar('')` with the status light; its tiles may keep opening in new tabs, the bar must not). Keep Systems' city background. No behaviour change beyond the look.
- [ ] Generated nightwire pages (designs, create, studio, shorts, world) are out of scope here (Ruling: they already carry the bar via nginx; restyling them means changing nightwire generators the nightwire-aa session publishes).
- [ ] Stage at `/next/train/`, `/next/systems/`. Commit.

### Task 7: Review session progress + done screen (nightwire)

**Files:** nightwire `tools/review/inbox.html`, tests as fit (`tests/test_review_*.py` already check the built page; follow their pattern).

- [ ] When the owner works through the New tab (including `?open=next` flow), show "N of M" (answered this sitting / waiting when the sitting started) as a slim progress strip under the top bar.
- [ ] After 20 answers in a sitting, or when nothing is left, show a done screen: "Done for today" with counts kept/fix/redo/reject this sitting and buttons "Keep going" (only when cards remain) and "Home" (`/`).
- [ ] Commit on nightwire branch `studio-phase2`.

### Task 8: Claude's opinion hidden until the owner answers (nightwire)

- [ ] On unanswered cards my lean (headline, confidence, per-picture reasons) is collapsed behind a "Claude's view" button; it opens automatically once the owner has answered that card (any verdict), showing agreement. Already-answered cards show it as today.
- [ ] The quick-agree lane (spec 5.4.4) stays: its button reads "Show Claude's view and agree" on unanswered cards, or keep it as is if it only lists cards already revealed; record the ruling in the report.
- [ ] Commit.

### Task 9: Phone swipe (nightwire)

- [ ] On touch devices, on the open card's picture: swipe right = Keep, swipe left = Reject, using the same answer path and undo as the K / X keys. Threshold 80px and |dx| > 2|dy|, so vertical scrolling is untouched. A brief green/red edge flash confirms. Keys legend mentions it.
- [ ] Commit.

### Task 10: Pick the better of two (nightwire)

- [ ] On a card with 2+ pictures, a "Pick the better" button runs a knockout: shows two pictures side by side full-height (phone: stacked), the owner taps the better (or presses 1/2); winners meet until one is left (odd count: a bye). Cancel at any time changes nothing.
- [ ] Result is applied through the existing per-picture answer path (spec 2026-12-03-review-per-picture-marks): winner = keep, others = reject, shown for one confirm ("Save: keep A, reject B C D"), then saved like a normal answer. For `kind === 'pick'` cards the winner is the pick.
- [ ] Test the knockout order as a pure function (2, 3, 8 items; cancel) wherever the page's JS tests live, or add a small node test.
- [ ] Commit.
