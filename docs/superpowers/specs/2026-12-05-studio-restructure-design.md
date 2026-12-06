# Nightwire Studio restructure: five rooms, one look, one review queue

Approved approach: owner, 2026-12-05 ("B", after A patch / B five rooms / C one-app rebuild were offered). Owner also
asked for better ways to present information and my opinions during review; those proposals are section 4 and are
marked as my calls. Full design (a project).

## 1. Why

The owner gets lost in the Studio. On the home page Continue, Fixes and Dailies all open the same `/review/` page
(hover only changes the side panel), Continue "has nothing", and the Fixes cards open empty pages. Behind that, the
Studio grew one page at a time: about 25 pages, three visual families, six separate places that judge pictures, four
ways to "start something", four descriptions of the stages with names that don't match, and stale galleries.

Success: the owner opens the Studio and always knows (a) what is waiting for them, (b) where each thing they asked to
be fixed stands, and (c) where finished work lives, without having to remember which page does what. Deciding a card
should be faster and better informed than today.

## 2. Goals, non-goals, anti-goals

Goals
- Five rooms (Home, Review, Make, Library, Lab) plus a small Systems utility, one shared look, on every page.
- One review queue for everything the owner judges, with tabs instead of separate entry points.
- Every menu item goes somewhere different and lands on something useful.
- My opinions are presented so the owner can decide quickly and knows how far to trust them (section 4).
- The three card-model problems the cast-refresh session hit are fixed (section 5).
- Hidden hazards fixed: missing pages that look alive, a publish that can delete live folders, publishers that still
  point at the retired laptop (.19).

Non-goals
- No change to how pictures are made (renders, LoRAs, Qwen edits) or to the verdict store's data format beyond the
  additive fields below.
- No accounts, no multi-user features, no new server framework.
- No new "background maker" or other features that don't exist today; coming-soon tiles are removed, not built.

Anti-goals (would make this a failure even if it works)
- Losing or changing any saved answer. Verdicts, picks, notes and marks in the design-picks store stay as they are.
- Breaking the cast-refresh session's publish flow (`python -m tools.review build` + rsync) while it is mid-work.
- A second place to judge pictures creeping back. A new kind of work gets a producer, never a page (registry.py rule).
- Hiding pictures the owner must check: carried keeps are collapsed, never skipped silently.

## 3. Constraints

- Static pages served by nginx on gpu-box-4u (192.168.10.41:8080) from `~/anvil-deploy/stack/dashboard/`; plain HTML
  and ES modules, no build step or framework (current practice). Shared code lives in `/studio-ui/`.
- Answers go to the design-picks service (`tools/design_picks.py`, :8766, `/designs/api/*`). Other services stay:
  image studio :8767, character creator :8768, trainer :8190, ComfyUI :8188.
- Sources of truth: home, studio-ui, make, lab, pipeline, productions, systems, train pages in homelab-ops
  `gpubox/dashboard/`; the review site in nightwire `tools/review/` (built, then rsynced); other pages as listed in the
  inventory (section 9).
- Host files: `ls -la` and back up (`.bak-YYYYMMDD`) before overwriting anything on the box; never `>` over a file.
- Coordinate with the cast-refresh session (nightwire-aa) before editing inbox.html, studio-ui or the home page; it
  has confirmed it has no open changes to them. Before `tools.review build`, check experiments/ for unfinished
  folders (the build publishes every folder).
- Phone and desktop both work; 16px gutters, no horizontal scroll; thumb-sized buttons.
- Retired pages are moved to an archive folder on the box, not deleted.

## 4. Approaches (decided)

- A. Patch: fix links, give Continue and Fixes their own screens, delete dead pages. Cheap, leaves 25 pages and three
  looks. Not chosen.
- **B. Five rooms, one look, built in three phases. Chosen** (owner, 2026-12-05). Each phase is usable on its own;
  phase 1 alone removes the confusion.
- C. Rebuild as one single-page app. Most uniform, largest job, disrupts the other session's publishing for little
  gain over B. Not chosen.

## 5. The design

### 5.1 Rooms and navigation

Every page gets the same top bar: Studio name (links Home), the five room tabs, and a status light on the right
(GPU idle / busy / in use, what is rendering, Train run) that opens Systems. The stage strip moves off the top bar
into Make's board.

| Room | URL | Holds |
|---|---|---|
| Home | `/` | "Next up" screen (5.2) |
| Review | `/review/` | the one queue (5.3) |
| Make | `/make/` | start something new + the production board |
| Library | `/library/` (new) | finished work: cast, approved stills, places, shorts, live wallpapers |
| Lab | `/lab/` | experiments (tests waiting, decided), Train, "How it's made" |
| Systems (utility) | `/systems/` | services, GPU, Free GPU; reached from the status light, not a tab |

Old URLs redirect (nginx 301) to their new home so bookmarks keep working:
`/productions/` → `/make/#board`, `/pipeline/` → `/lab/#how`, `/approved/` → `/library/`, `/world/` →
`/library/#places`, `/designs/review/` → `/review/`, `/train/` stays (Lab links it).

### 5.2 Home: "Next up"

- One large primary button, chosen in this order:
  1. "Review N cards" when anything waits → `/review/?tab=new&open=next` (opens the first waiting card directly).
  2. "Check N redraws" when fixes came back → `/review/?tab=fixes&open=next`.
  3. Otherwise "All caught up", with the most useful next thing (a running render or Train run, else a link to Make).
- Under it, three counters: Waiting for you, Fixes open, Done this week; each links to the matching Review tab.
- One attention banner only when something is wrong (a service down, a failed batch, the GPU hot).
- Recent decisions row stays (it is liked), with links that open that exact card (`/review/?card=<id>`), not a
  project filter.
- The hover-panel menu is removed.

### 5.3 Review: one queue

Tabs, each a URL (`?tab=`):
- **New**: everything waiting for the owner's answer (today's waiting list).
- **Fixes**: every picture the owner marked fix/redo/reject-with-note, as a ticket: *waiting for redraw* →
  *redrawn, check it* → *done* (a newer answer kept it). A ticket whose card was replaced points to the newest card
  that holds that picture (match by project + picture label, latest first); if none exists it still shows, with its
  thumbnail and note, as "waiting for redraw". Fixes the 27 of 44 broken links.
- **In use**: changes another session already installed after its own check (5.5 c). Kept separate so the owner sees
  what changed without having been asked first.
- **Done**: answered in the last 14 days, newest first; older answers in an archive link.

Opening a card:
- `open=next` opens the first card of the tab in the one-at-a-time view; after an answer it moves to the next card
  automatically (already the behaviour once inside; now also from Home).
- `?card=<id>` opens that card directly (deep links from Home, Fixes, Recent).
- Existing filters (`kind`, `project`, `lean`) stay, inside a collapsed "Filter" control.
- Keys stay and get a visible legend: K keep, F fix, R redo, X reject, A agree with Claude, ←/→ pictures,
  J/↓ next card, C compare, ? legend.

### 5.4 Presenting information and my opinions (my calls; the owner asked for improvements)

1. **Headline first.** Each card's top line: my lean as a coloured chip, a confidence word (sure / fairly sure /
   unsure) and a one-line headline (≤ 15 words). The 3–5 sentence "why" opens on click, as today. New optional
   fields in `opinions.json`: `headline`, `confidence` (`high|medium|low`). Cards without them show the first
   sentence of `why` as the headline and no confidence word.
2. **What's new on this card.** A line under the headline: "1 new picture to check · 14 carried from your keeps".
   Carried pictures sit in a collapsed group at the end of the strip; the view opens on the first new one.
3. **Per-picture marks from me.** In the picture strip each picture gets a small dot from my per-picture lean
   (green fine, amber look closely, red needs fixing). `parts` values may be a string (as now) or
   `{"text", "lean"}`; a string counts as "fine" unless my card lean is fix/redo.
4. **Reference rail.** On every card about a character, the kept portrait and turnaround of that outfit are pinned
   beside the picture being judged (already partly there as compare entries). **Compare (C)** shows the picture and
   the chosen reference at the same height with synced zoom and pan, so a face or arm can be checked side by side.
5. **Two lanes in New.** "Quick agrees": cards where I lean keep with high confidence and no picture is amber/red,
   shown as a thumbnail grid with one "Agree with these N" (undo for 10 seconds, each tile can be opened to judge it
   alone). "Needs your eye": everything else, one card at a time. Full-size review stays available on every tile.
6. **Trust meter per kind.** Next to "Agree with these N": "you agreed with Claude on 52 of 55 expression sheets
   this month". Computed live from verdicts versus opinions (extends today's `agreement()`), per item kind.
7. **When you disagree.** After an answer that goes against my lean, an optional one-tap reason row appears for
   3 seconds (e.g. "face", "outfit", "body", "style", "other"); saved as the verdict note prefix only if tapped. It
   tells me what I'm missing. Never blocks the next card.
8. **Fix text ready.** Pressing Fix on a picture I marked amber/red pre-fills my suggested fix in the note
   (editable), as Agree does today.

### 5.5 Card-model changes (from the cast-refresh session)

a. **One question per change.** When a picture's file is identical (content hash) to one the owner already kept on
   any card (for example a compare card), it is carried as kept on the character card (`extra.carried`), so a sheet
   change is asked about once. Today carrying only matches the same character card's previous version.
b. **Head angles and body views count.** They are part of the character card's checked set and id hash, so a change
   to them re-opens the card (with everything unchanged carried).
c. **"Already in use" state.** An item may carry `extra.installed: {<url>: <url of the version it replaced>}`.
   Such cards go to the In use tab, show "In use now · Reject puts the old one back" and the old version beside the
   new. A Reject is saved as a normal verdict; the producing session reads it and restores the old file on its next
   run (no restore code in the Studio). The Fixes tab lists such rejects as "put the old one back" until done.

### 5.6 Make, Library, Lab

- **Make**: tiles that each go to a working tool: Cast designs (`/designs/` pick rounds), Player character
  (`/create/`), Image studio (`/studio/`), Blender stages (`/stages/`), plus the production board (today's
  `/productions/` content, with the stage strip) below. "Coming soon" tiles are removed. Character and Place no
  longer both point at `/designs/`.
- **Library**: built live from items + verdicts (no snapshot): Cast (links to today's `/review/cast/`), Approved
  stills (every kept picture, filter by character / place), Places, Shorts, Live wallpapers. `/shorts/`,
  `/shorts/loops/`, film pages stay as sub-pages with the shared top bar.
- **Lab**: experiment cards (waiting, decided) read from items (kind test), Train (links `/train/`), and the "How
  it's made" explainer folded in as a section. The always-empty "Running now" comes from the live status instead of
  `running.json`.

### 5.7 Retire and archive

Move to `~/anvil-deploy/stack/dashboard/_archive/2026-12-05/` (not deleted): `/style/`, `/sky/`,
`/shorts/local-tests/`, `/shorts/saeko-rin-izakaya/sheet/` (stubs), `/designs/review/` (superseded by Review),
`/world/` rating page and `/approved/` snapshot (superseded by Library). `/shorts/library/` (grey-box poses) gets
linked from Lab instead of being orphaned. `/lab-ui/` nginx location (502, unused) removed.

### 5.8 Safety fixes

- nginx: missing paths return a real 404 page (with the top bar and a link Home) instead of the home page with 200.
- `tools.shorts page` stops using `rsync --delete` on the whole `/shorts/` tree (publish only its own files).
- Publishers that still target 192.168.10.19 (`world/gen_approved.py`, `gen_world.py`, `gen_bg.py` and READMEs) are
  pointed at gpu-box-4u or retired with their pages.

### 5.9 One look

`/studio-ui/studio.css` + `shell.js` (top bar, tabs, status light, cards, chips, buttons) used by every page. The
review page moves from its own dark system-ui style to the shared one. Background video stays on Home only; other
rooms use the plain dark surface for legibility.

## 6. Phases

1. **Home + Review** (the confusion fix): 5.2, 5.3, 5.4, 5.5, the shared top bar on these two pages, and 5.8's nginx
   404 and rsync fix (cheap, protective).
2. **Make, Library, Lab** + redirects + retire/archive (5.1, 5.6, 5.7, rest of 5.8).
3. **One look everywhere**: shared top bar and styles on the remaining pages (studio, create, designs, systems,
   train, shorts, cast).

Each phase ends with the owner looking at it on the live site before the next starts.

## 7. Testing

- `node` tests for studio-ui logic (extend `model.test.js`: next-up choice, fix-ticket status and re-pointing,
  quick-agree lane, trust meter, in-use routing).
- pytest for nightwire `tools/review` changes (carry by content hash, checked set incl. head angles/views,
  `installed` passthrough, opinions with headline/confidence/part leans, old string parts still accepted).
- Live check after each phase: every top-bar link and old URL returns the right page (and missing ones a 404), and a
  waiting card opens straight from Home.

## 7b. Decisions from the builder check (my calls)

1. **"In use" contract** (5.5c). The installing session (nightwire-aa) keeps the replaced file in the existing
   `wardrobe/<state>/before/<sheet>.png` and appends `{"src": <installed file, repo-relative>, "before": <before
   file>, "at": <iso time>, "note": ...}` to `design-data/review/installed.json`. The character producer reads it,
   web-copies the before file and sets `extra.installed: {<url>: <before url>}` on the card that shows `src`. On a
   Reject of that picture the session restores `before` and removes the entry; the next build drops the state.
   No restore code in the Studio. Confirmed by nightwire-aa 2026-12-05. Head angles: one entry per outfit for the strip
   (`headangles.png`); the five single heads in `headangles/` and `before/headangles/` restore together. Body views
   follow the same pattern (`views.png` + `views/`). The session starts appending entries with today's installs.
2. **Carry by identical file** (5.5a). Build-time only, no store change: the build hashes each judged file and
   builds an index of hashes the owner kept (from the verdict store's per-card `parts` and whole-card keeps over the
   current items and their copied files). Matches are on identical bytes across all cards, not "same project" (experiment
   cards use the folder name as project, so that rule would never match); identical bytes are the same picture, so
   a different person's picture can't be hidden.
3. **Fix tickets** (5.3). `fixes.json` already carries card, title, label, url, note. Re-pointing: the newest card
   of the same project that has a picture with the same label (labels from `compare[].label` and `extra.labels`).
   Status: no such newer card → *waiting for redraw*; newer card's picture unanswered → *redrawn, check it* (opens
   that card at that picture); newer answer keep → *done*; newer answer fix → the old ticket closes and the new fix
   is its own ticket (today's `again`). "Next" in any tab follows the page's existing order (stage sections).
4. **Numbers in the browser.** Home and Review share `studio-ui/model.js` (pure, node-tested) and
   `shell.js loadData()` which already fetches `/review/items.json` (~400 KB), `/designs/api/images` and picks; the
   trust meter extends `agreement()` in model.js with a per-kind breakdown and an `opinion` lookup.
5. **Batch agree and undo** (5.4.5). N single PUTs (the store has no bulk endpoint; N is small). Undo within 10
   seconds sends DELETE for exactly the verdicts that action wrote, and only if each is still the one it wrote
   (same `at`). It never touches earlier answers. Cards without `confidence` go to "Needs your eye", so the lane
   starts small; this session backfills `headline` and `confidence` for waiting cards during phase 1, and both
   sessions write them from then on.
6. **Status light** polls the same proxied endpoints Home uses today (`/svc/comfy/*`, `/designs/api/batch`,
   `/train/api/status`), every 10 s, from `shell.js`; no new service.
7. **Phase 1 review styling.** inbox.html keeps its own CSS in phase 1 with colour tokens aligned to studio.css; it
   gets the shared top bar as a module. Full restyle is phase 3.
8. **Deploying.** The builder deploys to the box (rsync, nginx edit after `ls -la` + `.bak-YYYYMMDD`, reload with
   `nginx -t` first). Phases are gated: each ends with the owner checking it live before the next starts.

## 8. Left to the builder

Exact visual styling within the existing Studio palette and fonts; how the reference rail lays out on phones; the
undo mechanism for batch agree; file layout inside studio-ui; the exact wording of hints and empty states (plain,
short, no jargon); the nginx syntax for redirects and the 404.

## 9. Current-state reference

Inventory of 2026-12-05 (read-only survey): pages, generators, APIs and problems are summarised in the session notes;
key facts used above: `/review/` supports only `?kind`, `?project`, `?lean`; home Fixes links use
`card.split('--')[1]` which is not a project for still-check cards; producers already exist for world, wallpapers,
takes, plates, scenes, keyframes, boards and experiments, so their separate rating pages are redundant.
