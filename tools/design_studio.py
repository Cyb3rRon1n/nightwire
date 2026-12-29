"""Phase 19b design studio CLI: render, approve and export Kuroshio's
character model sheets and location designs.

    python -m tools.design_studio candidates mama-sato | --all-drafts | --rerolls
    python -m tools.design_studio approve mama-sato 3
    python -m tools.design_studio reroll mama-sato "older, thinner"
    python -m tools.design_studio sheets mama-sato | --approved-missing
    python -m tools.design_studio gallery
    python -m tools.design_studio export

Runbook: the owner picks at http://192.168.10.41:8080/designs/ (see
docs/design-studio-resume.md). `approve` defaults to the round the last gallery showed,
else the latest; pass `--round <r>` to override.
Don't run two batches at once -- they share the GPU and the design TOMLs.
"""

import argparse
import asyncio
import datetime as dt
import html
import io
import json
import os
import random
import re
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

from narrator.comfyui_backend import ComfyUIBackend
from tools.batch_status import Batch, batch_url
from narrator.design_sheets import (
    CHARACTER_SHEETS, EXPRESSION_SIZE, LOCATION_SHEETS, MOOD_SUFFIXES, candidate_prompt, candidate_workflow,
    AROUND_VIEW_NEGATIVE, around_view_canvas, around_view_pose, around_view_workflow,
    ANGLE_VIEWS, HEAD_ANGLE_EDITS, angle_prompt, head_angle_edit_prompt, nearly_same, plain_ground, corner_grey, edit_marks, edit_workflow, expression_edit_prompt, expressions_for, fit_panel, keep_colour, pasted_views_workflow, three_view_canvas,
    face_workflow, front_figure, head_angle_prompts, body_view_prompts, kept_portrait_prompt, kept_style_workflow, height_pose, lift_blacks, natural_scene_workflow, portrait_prompt, scene_prompt, scene_workflow, upscale_workflow, SCENE_MOOD, SCENE_SIZE, _join,
    height_lineup, colour_guide, figure_spans, keep_skeleton_figures, state_props_prompt, expression_grid, expression_prompts, extract_palette, flatten_background, join_strip, sheet_prompt, sheet_workflow,
)
from narrator.designs import DESIGNS_DIR, Design, load_design, load_designs, save_design
from narrator.world import kuroshio

_CANDIDATE = re.compile(r"^r(\d+)-c(\d+)-(\d+)\.png$")
CANDIDATES_PER_ROUND = 4


def _today() -> str:
    return dt.date.today().isoformat()


def next_round(slug_dir: Path) -> int:
    rounds = [int(m.group(1)) for p in (slug_dir / "candidates").glob("*.png") if (m := _CANDIDATE.match(p.name))]
    return max(rounds, default=0) + 1


def _latest_candidates(slug_dir: Path, round_no: int | None = None) -> tuple[int, dict[int, Path]]:
    found: dict[int, dict[int, Path]] = {}
    for p in (slug_dir / "candidates").glob("*.png"):
        if m := _CANDIDATE.match(p.name):
            found.setdefault(int(m.group(1)), {})[int(m.group(2))] = p
    if not found:
        return 0, {}
    r = round_no or max(found)
    return r, found.get(r, {})


def _gpu_etiquette(comfyui_url: str, before: bool) -> None:
    try:
        if before:
            host = os.environ.get("OLLAMA_HOST", "http://192.168.10.41:11434").rstrip("/")
            if "://" not in host:
                host = f"http://{host}"
            try:
                r = urllib.request.urlopen(urllib.request.Request(f"{host}/api/ps"), timeout=10)
                models = [m["name"] for m in json.loads(r.read()).get("models", [])]
            except Exception:
                models = [os.environ.get("NIGHTWIRE_MODEL", "qwen3:8b")]
            for model in models:
                body = {"model": model, "keep_alive": 0}
                urllib.request.urlopen(urllib.request.Request(f"{host}/api/generate", data=json.dumps(body).encode()), timeout=30)
        else:
            body = {"unload_models": True, "free_memory": True}
            urllib.request.urlopen(urllib.request.Request(f"{comfyui_url.rstrip('/')}/free", data=json.dumps(body).encode(),
                                                          headers={"Content-Type": "application/json"}), timeout=30)
    except Exception as e:  # best-effort: never block a render batch
        print(f"gpu etiquette skipped: {e}", file=sys.stderr)


async def cmd_candidates(designs: dict[str, Design], slugs: list[str], args, backend) -> int:
    failed = 0
    batch = Batch("Candidates", len(slugs), getattr(args, "batch_url", None))
    for slug in slugs:
        try:
            await _candidates_one(slug, args, backend)
            batch.step(designs[slug].name)
        except Exception as e:
            failed += 1
            batch.step(designs[slug].name, failed=True)
            print(f"{slug}: FAILED: {e}", file=sys.stderr)
    return 1 if failed else 0


async def _candidates_one(slug: str, args, backend) -> None:
    d = load_design(args.designs_dir / f"{slug}.toml")  # pick up hand edits made mid-batch
    slug_dir = args.design_dir / slug
    (slug_dir / "candidates").mkdir(parents=True, exist_ok=True)
    r = next_round(slug_dir)
    pos, neg = candidate_prompt(d)
    for n in range(1, CANDIDATES_PER_ROUND + 1):
        seed = random.randint(1, 2**32 - 1)
        png = await backend.run_workflow(candidate_workflow(pos, neg, seed))
        (slug_dir / "candidates" / f"r{r}-c{n}-{seed}.png").write_bytes(png)
        print(f"{slug}: round {r} candidate {n} (seed {seed})", flush=True)
    if d.status != "approved":
        d.status = "candidates"
    d.notes.append(f"{_today()} round {r}: {CANDIDATES_PER_ROUND} candidates")
    save_design(d, args.designs_dir / f"{slug}.toml")


def cmd_approve(designs, slug: str, n: int, round_no: int | None, args) -> int:
    d = designs[slug]
    if round_no is None:  # approve the round the owner saw in the gallery
        try:
            round_no = json.loads((args.design_dir / "gallery" / "rounds.json").read_text()).get(slug)
        except (OSError, ValueError):
            pass
    r, cands = _latest_candidates(args.design_dir / slug, round_no)
    print(f"{slug}: using round {r}")
    if n not in cands:
        print(f"{slug}: no candidate #{n} in round {r}", file=sys.stderr)
        return 1
    d.seed = int(_CANDIDATE.match(cands[n].name).group(3))
    d.status = "approved"
    d.palette = []
    sheets = CHARACTER_SHEETS if d.kind == "character" else LOCATION_SHEETS
    for sheet in sheets:  # stale sheets were rendered from the old seed
        (args.design_dir / slug / f"{sheet}.png").unlink(missing_ok=True)
    d.notes.append(f"{_today()} approved r{r} #{n} (seed {d.seed})")
    save_design(d, args.designs_dir / f"{slug}.toml")
    return 0


def cmd_reroll(designs, slug: str, note: str, args) -> int:
    d = designs[slug]
    if d.status == "approved":
        d.status = "candidates"
    d.notes.append(f"{_today()} reroll: {note}")
    save_design(d, args.designs_dir / f"{slug}.toml")
    return 0


async def cmd_sheets(designs, slugs: list[str], args, backend) -> int:
    failed = 0
    only = getattr(args, "only", None)
    batch = Batch(f"{only.capitalize()} sheets" if only else "Sheets", len(slugs), getattr(args, "batch_url", None))
    for slug in slugs:
        try:
            if getattr(args, "state", None):
                await _state_sheets_one(slug, args, backend)
            else:
                await _sheets_one(slug, args, backend)
            batch.step(designs[slug].name)
        except Exception as e:
            failed += 1
            batch.step(designs[slug].name, failed=True)
            print(f"{slug}: FAILED: {e}", file=sys.stderr)
    return 1 if failed else 0


async def _sheets_one(slug: str, args, backend) -> None:
    d = load_design(args.designs_dir / f"{slug}.toml")  # pick up hand edits made mid-batch
    if d.status != "approved":
        print(f"{slug}: not approved, skipping", file=sys.stderr)
        return
    slug_dir = args.design_dir / slug
    slug_dir.mkdir(parents=True, exist_ok=True)
    sheets = CHARACTER_SHEETS if d.kind == "character" else LOCATION_SHEETS
    for sheet in sheets:
        if getattr(args, "only", None) not in (None, sheet):
            continue
        if sheet == "moodkeys":
            frames = []
            for mood in MOOD_SUFFIXES:
                pos, neg = sheet_prompt(d, sheet, mood=mood)
                frames.append(await backend.run_workflow(sheet_workflow(pos, neg, d.seed, high_res=False, cfg=3.5)))
            png = join_strip(frames)
        elif sheet == "expressions":
            panels = []
            for label, pos, neg in expression_prompts(d):
                wf = candidate_workflow(pos, neg, d.seed)
                wf["5"]["inputs"].update(width=EXPRESSION_SIZE[0], height=EXPRESSION_SIZE[1])
                panels.append((label, await backend.run_workflow(wf)))
            png = expression_grid(panels)
        elif sheet == "colorguide":
            source = (slug_dir / "turnaround.png").read_bytes()
            png = colour_guide(source, extract_palette(source), _front_head(source))
        else:
            pos, neg = sheet_prompt(d, sheet)
            size = EXPRESSION_SIZE if sheet == "portrait" else None
            pose = await _turnaround_pose(d, backend) if sheet == "turnaround" else None
            options = {"cfg": 3.5} if d.kind == "location" and sheet != "props" else {}
            png = await backend.run_workflow(sheet_workflow(pos, neg, getattr(args, "seed", None) or d.seed, size=size, pose=pose, **options))
            if d.kind == "character" and sheet != "portrait":
                png = flatten_background(png)
        (slug_dir / f"{sheet}.png").write_bytes(png)
        print(f"{slug}: {sheet}", flush=True)
    key = "turnaround" if d.kind == "character" else "establishing"
    if (slug_dir / f"{key}.png").exists():
        d.palette = extract_palette((slug_dir / f"{key}.png").read_bytes(), skip_background=d.kind == "character")
    save_design(d, args.designs_dir / f"{slug}.toml")


# views first: the turnaround is drawn around the kept front view (2026-12-04), and the colour guide is cut from the turnaround
# expressions last: they are edited from the portrait, on another model than the rest
STATE_SHEETS = ("views", "turnaround", "portrait", "props", "colorguide", "headangles", "expressions")
# Turnarounds whose side and back come from the edit model (owner 2026-12-05): the same-canvas draw put the mechanical
# arm on the wrong side from behind (Daichi, Goro), cut long hair short (Kaede, Shinji), lost the pose (Old Hara) or
# dropped the fur coat (Rei). Add a character here when the same-canvas draw fails the same way.
EDITED_TURNAROUND = frozenset({"daichi-tanabe", "goro-bessho", "kaede-mori", "shinji-okubo", "old-hara", "hoshikawa-rei"})
_SINGLES = {"headangles": (head_angle_prompts, EXPRESSION_SIZE), "views": (body_view_prompts, (832, 1216))}


async def _state_sheets_one(slug: str, args, backend) -> None:
    """v2 sheet set per wardrobe state, in neutral light, into wardrobe/<state>/. The top-level originals are never touched."""
    d = load_design(args.designs_dir / f"{slug}.toml")
    if d.kind != "character" or not d.wardrobe:
        raise ValueError("--state needs a character with wardrobe states")
    states = list(d.wardrobe) if args.state == "all" else [args.state]
    if unknown := [s for s in states if s not in d.wardrobe]:
        raise ValueError(f"no wardrobe state {unknown[0]!r} (has: {', '.join(d.wardrobe)})")
    seed = getattr(args, "seed", None) or d.seed
    failed = []
    for state in states:
        try:
            await _one_state(slug, d, state, seed, args, backend)
        except Exception as e:  # one bad state must not stop the others
            failed.append(state)
            print(f"{slug}/{state}: FAILED: {e}", file=sys.stderr)
    if failed:
        raise RuntimeError(f"states failed: {', '.join(failed)}")


async def _one_state(slug: str, d: Design, state: str, seed: int, args, backend) -> None:
    out = args.design_dir / slug / "wardrobe" / state
    out.mkdir(parents=True, exist_ok=True)
    ref = getattr(args, "style_ref", None) if getattr(args, "style_weight", 0) > 0 else None
    if ref:  # house drawing style (owner 2026-12-01: Hachi's and Kaede's linework), style only, not content
        ref = await backend.upload_image(f"style-{ref.name}", ref.read_bytes())
    styled = lambda wf: kept_style_workflow(wf, ref, args.style_weight) if ref else wf
    edited = {}  # sheet -> its edit-model panels, which get the house line once every edit is done
    for sheet in STATE_SHEETS:
        if getattr(args, "only", None) not in (None, sheet):
            continue
        target = out / f"{sheet}.png"
        if target.exists() and not getattr(args, "redo", False):
            continue
        if sheet == "expressions" and (face := next((f for f in (out / "headangles" / "front.png", out / "portrait.png") if f.exists()), None)):
            edited[sheet] = await _expressions_from_face(d, state, face, seed, backend)
            png = expression_grid(edited[sheet])
        elif sheet == "expressions":  # no face picture to edit yet: drawn from words
            panels = []
            for label, pos, neg in expression_prompts(d, state):
                wf = candidate_workflow(pos, neg, seed)
                wf["5"]["inputs"].update(width=EXPRESSION_SIZE[0], height=EXPRESSION_SIZE[1])
                panels.append((label, await backend.run_workflow(styled(wf))))
            png = expression_grid(panels)
        elif sheet == "headangles" and (front := out / "headangles" / "front.png").exists():
            edited[sheet] = await _headangles_from_front(d, state, front, seed, backend)
            png = join_strip(edited[sheet])
        elif sheet in _SINGLES:  # single images (the face model trains on these) plus a strip for review
            prompts, size = _SINGLES[sheet]
            (out / sheet).mkdir(exist_ok=True)
            panels = []
            for label, pos, neg in prompts(d, state):
                wf = candidate_workflow(pos, neg, seed)
                wf["5"]["inputs"].update(width=size[0], height=size[1])
                panels.append(await backend.run_workflow(styled(wf)))
                (out / sheet / f"{label.lower().replace(' ', '-')}.png").write_bytes(panels[-1])
            png = join_strip(panels)
        elif sheet == "colorguide":
            source = (out / "turnaround.png").read_bytes()
            png = colour_guide(source, extract_palette(source), _front_head(source))
        elif sheet == "props":
            png = await backend.run_workflow(sheet_workflow(*state_props_prompt(d, state), seed))
        elif sheet == "portrait" and getattr(args, "look", "grey") == "kept":
            png = await backend.run_workflow(kept_style_workflow(
                sheet_workflow(*kept_portrait_prompt(d, state), seed, size=EXPRESSION_SIZE),
                await _portrait_reference(slug, getattr(args, "portrait_ref", None), backend)))
        elif sheet == "turnaround" and (front := out / "views" / "three-quarter-front.png").exists():
            draw = _turnaround_edited_views if slug in EDITED_TURNAROUND else _turnaround_around_view
            png = await draw(d, state, seed, front, styled, backend)
        else:
            pos, neg = sheet_prompt(d, sheet, state=state)
            pose = await _turnaround_pose(d, backend) if sheet == "turnaround" else None
            size = EXPRESSION_SIZE if sheet == "portrait" else None
            png = await backend.run_workflow(styled(sheet_workflow(pos, neg, seed, size=size, pose=pose)))
            if sheet == "turnaround":
                png = keep_skeleton_figures(flatten_background(png), figure_spans(_pose_file(d).read_bytes()))
        if target.exists():  # the review card shows it beside the redraw (spec 2026-12-03-review-redo-loop)
            (out / "before").mkdir(exist_ok=True)
            shutil.copy(target, out / "before" / target.name)  # dated now: the page copy must refresh
        target.write_bytes(png)
        print(f"{slug}/{state}: {sheet}", flush=True)
    if not getattr(args, "house_line", True):
        return
    line = lambda png, prompt: _house_line(png, prompt, seed, styled, backend)
    if heads := edited.get("headangles"):
        heads = [await line(p, prompt) for p, prompt in zip(heads, head_angle_prompts(d, state))]
        for (name, _, _), png in zip(HEAD_ANGLE_EDITS, heads[1:]):  # front.png is the kept source and stays as kept
            (out / "headangles" / f"{name}.png").write_bytes(png)
        (out / "headangles.png").write_bytes(join_strip(heads))
    if faces := edited.get("expressions"):
        prompts = expression_prompts(d, state)
        (out / "expressions.png").write_bytes(expression_grid([(label, await line(p, prompt)) for (label, p), prompt in zip(faces, prompts)]))


HOUSE_LINE_DENOISE = 0.25  # owner kept 2026-12-06 (Mama Sato off-duty heads); 0.55 made faces other people


async def _house_line(png: bytes, prompt: tuple[str, str, str], seed: int, styled, backend) -> bytes:
    """The turnaround's light refine on one edit-model panel: the house ink line, crisp lips and hair strands, with the
    face, eyes and clothes kept. `prompt` is the panel's (label, positive, negative). Compare eyes before and after on
    sets with hand recolours (Shinji's grey eye): the character tags can pull them back, so keep_colour puts the
    panel's own colour back where the pass recoloured a patch."""
    _, pos, neg = prompt
    up = await backend.upload_image("nightwire_house_line.png", png)
    wf = pasted_views_workflow(styled(sheet_workflow(pos, neg, seed)), up)
    wf["34"]["inputs"]["denoise"] = HOUSE_LINE_DENOISE
    return keep_colour(png, fit_panel(await backend.run_workflow(wf)))


async def _turnaround_around_view(d: Design, state: str, seed: int, front: Path, styled, backend) -> bytes:
    """The kept front body view becomes the turnaround's first figure; only the side and back are drawn (design_sheets)."""
    pose = around_view_pose(_pose_file(d).read_bytes(), blank_back_head=d.presentation != "masculine")
    canvas, mask = around_view_canvas(flatten_background(front.read_bytes()), pose)
    name = f"nightwire_around_{d.slug}_{state}"
    up = [await backend.upload_image(f"{name}_{k}.png", b) for k, b in (("pose", pose), ("canvas", canvas), ("mask", mask))]
    pos, neg = sheet_prompt(d, "turnaround", state=state)
    wf = around_view_workflow(styled(sheet_workflow(pos, f"{neg}, {AROUND_VIEW_NEGATIVE}", seed, pose=up[0])), up[1], up[2])
    return keep_skeleton_figures(flatten_background(await backend.run_workflow(wf)), figure_spans(pose))


async def _portrait_reference(slug: str, ref: Path | None, backend) -> str:
    """--portrait-ref: another cast member's kept-look portrait as the look, for a character whose own kept still is
    drawn differently (Nagi's is semi-real) or who has none (Goro). Pick one with the same hair colour: it leaks."""
    if ref:
        return await backend.upload_image(f"portrait-ref-{ref.name}", ref.read_bytes())
    return await _kept_reference(slug, backend)


async def _kept_reference(slug: str, backend) -> str:
    """The character's main reference, uploaded: the look for --look kept. Fresh start (owner 2026-12-22): the old
    November library stills are no longer the truth; the one main picture is."""
    main = Path(load_designs()[slug].main_reference or "")
    if not main.is_file():
        raise ValueError(f"{slug} has no main reference for --look kept")
    return await backend.upload_image(f"main-{slug}{main.suffix}", main.read_bytes())


HOUSE_STYLE = Path(__file__).parent / "poses" / "house_style.png"  # owner pick 2026-12-01: Hachi/Kaede linework


async def _turnaround_edited_views(d: Design, state: str, seed: int, front: Path, styled, backend) -> bytes:
    """The kept front body view plus the edit model's side and back views of it, pasted on one sheet and given the house
    line by the refine pass. The two edited views are kept in `angles/`; delete one to have it drawn again."""
    folder = front.parent.parent / "angles"
    folder.mkdir(exist_ok=True)
    figures, source = [flatten_background(front.read_bytes())], None
    for name, view in ANGLE_VIEWS:
        if not (folder / f"{name}.png").exists():
            source = source or await backend.upload_image(f"nightwire_front_{d.slug}_{state}.png", front.read_bytes())
            (folder / f"{name}.png").write_bytes(await backend.run_workflow(edit_workflow(source, angle_prompt(view), seed, angles=0.9)))
        figures.append(flatten_background((folder / f"{name}.png").read_bytes()))
    canvas, spans = three_view_canvas(figures, around_view_pose(_pose_file(d).read_bytes()))
    up = await backend.upload_image(f"nightwire_views_{d.slug}_{state}.png", canvas)
    pos, neg = sheet_prompt(d, "turnaround", state=state)
    wf = pasted_views_workflow(styled(sheet_workflow(pos, f"{neg}, {AROUND_VIEW_NEGATIVE}", seed)), up)
    return keep_skeleton_figures(flatten_background(await backend.run_workflow(wf)), spans)


async def _expressions_from_face(d: Design, state: str, face: Path, seed: int, backend) -> list[tuple[str, bytes]]:
    """Every expression is an edit of one kept face picture (owner 2026-12-05), so the face, hair and collar are the
    same in each panel; drawn from words, each panel was a new drawing of the character. That picture is the neutral
    panel. It is the front head angle, in the sheets' grey light, before the portrait: a portrait in the kept stills'
    dark look gave six cyan-washed panels (Old Hara, Rin; pilot 2026-12-05). The neutral panel goes through the same edit
    as the others: kept as the untouched face it was drawn by another hand than its five siblings (finer eyes, rust
    lashes, a hard nose highlight; Hachi, owner and Style reviewer 2026-12-22)."""
    small = fit_panel(face.read_bytes())
    source = await backend.upload_image(f"nightwire_face_{d.slug}_{state}.png", small)
    own = bool(d.expressions)  # a design's own words replace the built-in edit text
    return [(label, fit_panel(await backend.run_workflow(edit_workflow(
        source, expression_edit_prompt(label, edit_marks(d.required), words if own else None), seed)))) for label, words in expressions_for(d)]


async def _headangles_from_front(d: Design, state: str, front: Path, seed: int, backend) -> list[bytes]:
    """The other four head angles are edits of the kept front head (owner 2026-12-05), so all five are one drawing of the
    character; drawn from words they were five (Old Hara: white or black mask, dark or clear monocle). The heads they
    replace go to before/headangles/. Known limits: which way the profile faces is not controlled, and a one-sided mark
    can be lost when the head turns (Shinji's grey eye)."""
    small = fit_panel(front.read_bytes())
    source = await backend.upload_image(f"nightwire_head_{d.slug}_{state}.png", small)
    before = front.parent.parent / "before" / "headangles"
    before.mkdir(parents=True, exist_ok=True)
    panels = [small]
    for name, view, strength in HEAD_ANGLE_EDITS:
        target = front.parent / f"{name}.png"
        if target.exists():
            shutil.copy(target, before / target.name)
        draw = lambda s: backend.run_workflow(edit_workflow(source, head_angle_edit_prompt(view), seed, angles=s))
        png = fit_panel(await draw(strength))
        if nearly_same(small, png) and "low-angle" not in view:  # the head did not turn (broad men, hats): once more, stronger.
            # Not for from-below: its bare prompt turns at 1.0, and the measure calls a gentle chin-up a copy.
            png = fit_panel(await draw(strength + 0.3))
        if "low-angle" in view and not plain_ground(png):  # the bare prompt put a sky or ceiling behind the head
            # Another seed cleared it and kept the tilt (Old Hara, 2026-12-06); naming the ground can hold the head still, so it comes last.
            for prompt, s in ((head_angle_edit_prompt(view), seed + 1), (head_angle_edit_prompt(view) + ", plain grey background", seed)):
                png = fit_panel(await backend.run_workflow(edit_workflow(source, prompt, s, angles=strength)))
                if plain_ground(png):
                    break
        if "low-angle" in view:  # a faint tiled ceiling can pass plain_ground (Old Hara, 2026-12-06): paint the ground flat
            try:
                png = fit_panel(flatten_background(png, grey=corner_grey(png)))
            except ValueError:  # no head found: keep the drawing rather than a blank panel
                pass
        panels.append(png)
        target.write_bytes(png)
    return panels


def _pose_file(d: Design) -> Path:
    return Path(__file__).parent / "poses" / f"turnaround_{'masculine' if d.presentation == 'masculine' else 'feminine'}.png"


async def _turnaround_pose(d: Design, backend) -> str:
    """Everyone's turnaround is drawn on one front, side and back skeleton, so every sheet has the same three views."""
    return await backend.upload_image(f"nightwire_{_pose_file(d).name}", _pose_file(d).read_bytes())


async def cmd_scene(d: Design, slug: str, what: str, name: str, args, backend) -> int:
    """One solo scene in the approved medium dark look, by default a natural shot started from --place. --standing is the old full-body recipe."""
    from tools.scene_images import square_on_blur
    from tools.review.producers import kept_turnaround
    turnaround = kept_turnaround(args.design_dir, slug)
    if d.kind != "character" or not d.height_cm or not turnaround.exists():
        print(f"{slug}: needs a character with a height and a turnaround", file=sys.stderr)
        return 1
    ref = await backend.upload_image(f"nightwire_scene_ref_{slug}.png", square_on_blur(front_figure(turnaround.read_bytes())))
    pos, neg = scene_prompt(d, what)
    if args.standing:
        kind = "masculine" if d.presentation == "masculine" else "feminine"
        pose = await backend.upload_image(f"nightwire_scene_pose_{slug}.png", height_pose((Path(__file__).parent / "poses" / f"turnaround_{kind}.png").read_bytes(), d.height_cm))
        wf = scene_workflow(pos, neg, d.seed, pose, ref)
    else:
        place = await _upload_place(args.place, slug, backend) if args.place else None
        wf = natural_scene_workflow(f"{what}, detailed background, {pos}", neg, d.seed, ref, place)
    png = await _scene_face(d, slug, await backend.run_workflow(wf), backend)
    upscaled = await backend.run_workflow(upscale_workflow(await backend.upload_image(f"nightwire_scene_up_{slug}.png", png)))
    out = args.design_dir / "scenes" / f"{slug}--{name}.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(lift_blacks(upscaled))
    print(out)
    return 0


async def _upload_place(path: Path, slug: str, backend) -> str:
    from PIL import Image
    buf = io.BytesIO()
    Image.open(path).convert("RGB").resize(SCENE_SIZE).save(buf, "PNG")
    return await backend.upload_image(f"nightwire_scene_place_{slug}.png", buf.getvalue())


async def _scene_face(d: Design, slug: str, png: bytes, backend) -> bytes:
    from tools.scene_images import face_box, paste_face
    box = face_box(png)
    if not box:
        print(f"{slug}: no head found, skipping the face pass", file=sys.stderr)
        return png
    from PIL import Image
    crop = Image.open(io.BytesIO(png)).convert("RGB").crop(box).resize((1024, 1024), Image.LANCZOS)
    buf = io.BytesIO()
    crop.save(buf, "PNG")
    name = await backend.upload_image(f"nightwire_scene_face_{slug}.png", buf.getvalue())
    pos, neg = portrait_prompt(d)
    face = await backend.run_workflow(face_workflow(_join(pos, SCENE_MOOD), neg, d.seed, name))
    return paste_face(png, face, box)


def _front_head(png: bytes) -> tuple[int, int, int, int] | None:
    """The turnaround's leftmost head, its front view."""
    from imgutils.detect import detect_heads
    from PIL import Image
    heads = detect_heads(Image.open(io.BytesIO(png)).convert("RGB"))
    return tuple(min((h[0] for h in heads), key=lambda b: b[0])) if heads else None


def _sheets_present(d: Design, slug_dir: Path) -> bool:
    sheets = CHARACTER_SHEETS if d.kind == "character" else LOCATION_SHEETS
    return all((slug_dir / f"{s}.png").exists() for s in sheets)


def _web_copy(src: Path, dest: Path) -> None:
    from PIL import Image
    """A quick-loading preview at dest, and the whole image beside it for tapping through (see _full_name)."""
    im = Image.open(src).convert("RGB")
    dest.parent.mkdir(parents=True, exist_ok=True)
    im.save(dest.with_name(_full_name(dest.name)), "JPEG", quality=92)
    im.thumbnail((1100, 1100))
    im.save(dest, "JPEG", quality=84)


def _full_name(preview: str) -> str:
    return preview.removesuffix(".jpg") + "-full.jpg"


GALLERY_STYLE = """
:root{color-scheme:dark;--bg:#0d0b14;--panel:#16121f;--text:#e9e4f2;--dim:#a79fb8;--line:#3de8ff55;--pink:#ff3d9a;--pick:#ffe14d}
*{box-sizing:border-box}
body{background:var(--bg);color:var(--text);font:15px/1.5 system-ui,sans-serif;margin:0 auto;padding:0 24px 48px;max-width:1500px}
a{color:#3de8ff}
#bar{position:sticky;top:0;z-index:5;display:flex;flex-wrap:wrap;gap:8px 14px;align-items:center;min-height:52px;padding:8px 0;background:#0d0b14f2;border-bottom:1px solid var(--line);font-weight:600}
#bar .err{color:#ff8a8a}
h1{margin:24px 0 2px;font-size:1.7rem}
.lede{color:var(--dim);margin:0 0 8px}
h2.group{font-size:1.3rem;color:var(--pink);border-bottom:1px solid var(--line);margin:28px 0 0;padding-bottom:4px}
details.group>summary{font-size:1.3rem;font-weight:700;color:var(--pink);border-bottom:1px solid var(--line);margin-top:36px;padding:6px 0;cursor:pointer}
section{margin:22px 0 34px;scroll-margin-top:64px}
section.decided h3::after{content:"  ✓";color:var(--pick)}
h3{font-size:1.2rem;margin:0}
h3 small{color:var(--dim);font-size:.8rem;font-weight:400;margin-left:6px}
.role{color:var(--dim);margin:0 0 10px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:10px;margin-top:10px}
figure{margin:0;background:var(--panel);outline:3px solid transparent;outline-offset:-1px;display:flex;flex-direction:column}
figure.picked{outline-color:var(--pick)}
img{width:100%;height:auto;display:block}
button.zoom{all:unset;display:block;cursor:zoom-in;aspect-ratio:3/2;background:#000}
button.zoom:focus-visible{outline:2px solid #3de8ff;outline-offset:-2px}
button.zoom img{height:100%;object-fit:contain}
figcaption{padding:8px;color:var(--pick);display:flex;align-items:center;justify-content:space-between;gap:8px;flex:1}
button,input{font:600 14px system-ui,sans-serif;min-height:40px}
button{background:#16121f;color:var(--text);border:1px solid var(--line);border-radius:6px;padding:0 14px;cursor:pointer}
button:hover:not(:disabled){border-color:#3de8ff}
button:focus-visible,input:focus-visible{outline:2px solid #3de8ff;outline-offset:1px}
button:disabled,input:disabled{opacity:.45;cursor:default}
button.pick{flex:1}
button.pick[aria-pressed=true],.ctl button.on{background:var(--pick);border-color:var(--pick);color:#0d0b14}
.ctl{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-top:10px}
.ctl input{flex:1 1 240px;min-width:0;max-width:520px;background:var(--bg);color:var(--text);border:1px solid var(--line);border-radius:6px;padding:0 10px;font-weight:400}
.state{color:var(--dim);font-size:13px;overflow-wrap:anywhere}
details.more{margin-top:8px;color:var(--dim);font-size:13px}
details.more summary{cursor:pointer}
.tags{font:12px/1.5 ui-monospace,monospace}
details.more ul{margin:6px 0;padding-left:18px}
dialog{background:var(--bg);color:var(--text);border:1px solid var(--line);padding:12px;width:min(96vw,1500px);max-height:96vh}
dialog::backdrop{background:#000c}
dialog[open]{display:flex;flex-direction:column;gap:10px}
.zoom-top,.zoom-nav{display:flex;align-items:center;justify-content:space-between;gap:10px}
.zoom-nav{justify-content:center}
.zoom-nav .pick{flex:0 1 220px}
#zoom-img{flex:1;min-height:0;width:100%;max-height:calc(96vh - 130px);object-fit:contain}
@media(max-width:600px){body{padding:0 16px 32px}.grid{grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}button.pick{padding:0 6px}}
"""


def _gallery_section(slug: str, d: Design, r: int, figs: list[str], pick: bool) -> str:
    name = html.escape(d.name)
    role = next((n.split("draft:", 1)[1].strip() for n in d.notes if "draft:" in n), "")
    notes = "".join(f"<li>{html.escape(n)}</li>" for n in d.notes[-3:])
    attrs = f'data-slug="{html.escape(slug)}" data-name="{name}" data-round="{r}"' + (" data-pick" if pick else "")
    return (f'<section {attrs}><h3>{name} <small>{d.kind} · round {r}</small></h3>'
            + (f'<p class="role">{html.escape(role)}</p>' if role else "")
            + f'<div class="grid">{"".join(figs)}</div>'
            f'<details class="more"><summary>Prompt tags and history</summary>'
            f'<p class="tags">{html.escape(d.tags)}</p><ul>{notes}</ul></details></section>')


def _approved_candidate(d: Design, slug_dir: Path) -> tuple[int, int, Path] | None:
    won = [m for note in d.notes for m in re.findall(r"approved r(\d+) #(\d+)", note)]
    if not won:
        return None
    r, n = map(int, won[-1])
    return r, n, _latest_candidates(slug_dir, r)[1].get(n)


def _bio(d: Design) -> str:
    """The record's bio, else the world card. A card's secret stays out: this page is for art review, not the game's answers."""
    if d.bio:
        return d.bio
    npc = next((n for n in kuroshio().npcs if n.name == d.name), None)
    return npc.card.split("Secret:")[0].strip() if npc else ""


def _lineup(designs, args, out: Path) -> str:
    """The cast's height line-up, or nothing until someone has both a height and a turnaround."""
    from tools.review.producers import kept_turnaround
    refs = {slug: kept_turnaround(args.design_dir, slug) for slug, d in designs.items() if d.kind == "character"}
    entries = [(d.name, d.height_cm, refs[slug].read_bytes()) for slug, d in sorted(designs.items())
               if d.kind == "character" and d.height_cm and refs[slug].exists()]
    if not entries:
        return ""
    src = args.design_dir / "lineup.png"
    src.write_bytes(height_lineup(entries))
    _web_copy(src, out / "img" / "lineup.jpg")
    return ('<section><h3>Height line-up</h3><figure><a href="../img/lineup-full.jpg" target="_blank" rel="noopener"><img src="../img/lineup.jpg" '
            'alt="Every character at one scale on one ground line" loading="lazy"></a></figure></section>')


def _review_page(designs, args, out: Path) -> dict[str, str]:
    """review/index.html: the approved art beside each sheet's old and new version, with the checker's flags.
    Returns {slug: sheet version}, so the dashboard can count what's still unreviewed."""
    report_path = args.design_dir / "qa" / "report.json"
    report = json.loads(report_path.read_text()) if report_path.exists() else {}
    cards, versions = [], {}
    for slug, d in sorted(designs.items()):
        slug_dir = args.design_dir / slug
        sheet = slug_dir / "expressions.png"
        if d.kind != "character" or d.status != "approved" or not sheet.exists():
            continue
        name = html.escape(d.name)
        figures = []
        won = _approved_candidate(d, slug_dir)
        if won and won[2]:
            figures.append(("Approved design", f"r{won[0]}-c{won[1]}.jpg", won[2]))
        for s, title in (("portrait", "Portrait"), ("expressions", "Expressions"), ("turnaround", "Turnaround"), ("colorguide", "Colour guide"), ("props", "Hands and props")):
            if (slug_dir / f"{s}-old.png").exists():
                figures.append((f"{title}: before", f"{s}-old.jpg", slug_dir / f"{s}-old.png"))
            if (slug_dir / f"{s}.png").exists():
                figures.append((f"{title}: now", f"{s}.jpg", slug_dir / f"{s}.png"))
        figs = []
        for label, rel, src in figures:
            _web_copy(src, out / "img" / slug / rel)
            figs.append(f'<figure><a href="../img/{slug}/{_full_name(rel)}" target="_blank" rel="noopener"><img src="../img/{slug}/{rel}" '
                        f'alt="{name}: {label}" loading="lazy"></a><figcaption>{label}</figcaption></figure>')
        entry = report.get(slug)
        flags = entry["flags"] if entry else []
        if entry is None:
            check = '<p class="state">Not checked yet.</p>'
        elif flags:
            check = '<ul class="flags">' + "".join(f"<li>{html.escape(f)}</li>" for f in flags) + "</ul>"
        else:
            check = '<p class="state">The automatic check found nothing. It can miss small details, so still look.</p>'
        unchecked = entry["unchecked"] if entry else []
        if unchecked:
            check += f'<p class="state">Too small or specific to check: {html.escape(", ".join(unchecked))}</p>'
        versions[slug] = str(max((slug_dir / f"{s}.png").stat().st_mtime_ns for s in CHARACTER_SHEETS if (slug_dir / f"{s}.png").exists()))
        about = (f"<p><strong>Height:</strong> {d.height_cm} cm</p>" if d.height_cm else "") + (f"<p>{html.escape(_bio(d))}</p>" if _bio(d) else "")
        cards.append((not flags, f'<section data-slug="{html.escape(slug)}" data-v="{versions[slug]}"><h3>{name}</h3>{about}'
                      f'<div class="grid">{"".join(figs)}</div>{check}<div class="ctl">'
                      '<button type="button" class="ok">Looks right</button><input type="text" maxlength="500" '
                      f'aria-label="What needs fixing on {name}" placeholder="What needs fixing?">'
                      '<button type="button" class="fix">Needs a fix</button><span class="state" role="status"></span></div></section>'))
    body = _lineup(designs, args, out) + "".join(c for _, c in sorted(cards, key=lambda c: c[0]))
    template = Path(__file__).with_name("design_review.html").read_text()
    (out / "review").mkdir(parents=True, exist_ok=True)
    (out / "review" / "index.html").write_text(template.replace("/*STYLE*/", GALLERY_STYLE).replace("<!--CARDS-->", body))
    return versions


def cmd_gallery(designs, args) -> int:
    out = args.design_dir / "gallery"
    groups: dict[str, list[str]] = {"candidates": [], "approved": [], "other": []}
    rounds = {}
    for slug, d in sorted(designs.items()):
        slug_dir = args.design_dir / slug
        r, cands = _latest_candidates(slug_dir)
        if cands:
            rounds[slug] = r
        pick = d.status == "candidates" and bool(cands)
        name = html.escape(d.name)
        figs = []
        for n, p in sorted(cands.items()):
            rel = f"img/{slug}/r{r}-c{n}.jpg"
            _web_copy(p, out / rel)
            won = d.status == "approved" and any(re.search(rf"approved r{r} #{n}\b", note) for note in d.notes)
            button = f'<button type="button" class="pick">Pick #{n}</button>' if pick else f"#{n}" + (" ✓ approved" if won else "")
            figs.append(f'<figure data-n="{n}"><button type="button" class="zoom" aria-label="Enlarge {name} candidate {n}">'
                        f'<img src="{rel}" data-full="{_full_name(rel)}" alt="{name} candidate {n}" loading="lazy"></button><figcaption>{button}</figcaption></figure>')
        # props.png is made by hand (crops of approved images), so it's shown but not rendered here.
        sheets = (*CHARACTER_SHEETS, "props") if d.kind == "character" else LOCATION_SHEETS
        for s in sheets:
            if (slug_dir / f"{s}.png").exists():
                rel = f"img/{slug}/{s}.jpg"
                _web_copy(slug_dir / f"{s}.png", out / rel)
                figs.append(f'<figure><button type="button" class="zoom" aria-label="Enlarge {name} {s}">'
                            f'<img src="{rel}" data-full="{_full_name(rel)}" alt="{name} {s}" loading="lazy"></button><figcaption>{s}</figcaption></figure>')
        city = slug_dir.parent / "scenes" / f"{slug}--city.png"
        if d.kind == "character" and d.status == "approved" and city.exists():
            rel = f"img/{slug}/city.jpg"
            _web_copy(city, out / rel)
            figs.append(f'<figure><button type="button" class="zoom" aria-label="Enlarge {name} in the city">'
                        f'<img src="{rel}" data-full="{_full_name(rel)}" alt="{name} in the city" loading="lazy"></button><figcaption>in the city</figcaption></figure>')
        group = "candidates" if pick else "approved" if d.status == "approved" else "other"
        groups[group].append(_gallery_section(slug, d, r, figs, pick))
    body = '<div id="bar" role="status">Loading picks…</div><h1>Kuroshio Design Studio</h1>'
    body += '<p class="lede"><a href="/">← AI Lab</a> · <a href="review/">Review sheets</a> · Tap an image to see it full size. Pick one for each character, or ask for a reroll with a note. Picks save as you go.</p>'
    if groups["candidates"]:
        body += f'<h2 class="group">Needs your pick ({len(groups["candidates"])})</h2>' + "".join(groups["candidates"])
    if groups["other"]:
        body += f'<h2 class="group">In progress ({len(groups["other"])})</h2>' + "".join(groups["other"])
    if groups["approved"]:
        body += (f'<details class="group"><summary>Approved ({len(groups["approved"])})</summary>'
                 + "".join(groups["approved"]) + "</details>")
    picker = Path(__file__).with_name("design_picker.html").read_text()
    page = ('<!doctype html><html lang="en"><meta charset=utf-8>'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            f"<title>Kuroshio Design Studio</title><style>{GALLERY_STYLE}</style><body>{body}{picker}</body></html>")
    out.mkdir(parents=True, exist_ok=True)
    (out / "index.html").write_text(page)
    (out / "rounds.json").write_text(json.dumps(rounds))
    (out / "characters.json").write_text(json.dumps({
        slug: {"name": d.name, "tags": [t.strip() for t in d.tags.split(",") if t.strip()]}
        for slug, d in designs.items() if d.kind == "character"}))
    needs_pick = sorted(s for s, d in designs.items() if d.status == "candidates" and s in rounds)
    review = _review_page(designs, args, out)
    (out / "status.json").write_text(json.dumps({"needs_pick": {s: rounds[s] for s in needs_pick}, "review": review}))  # dashboard badges
    print(out / "index.html")
    return 0


def cmd_export(designs, args) -> int:
    exports = args.design_dir / "exports"
    exports.mkdir(parents=True, exist_ok=True)
    path = exports / f"nightwire-designs-{_today()}.zip"
    index = []
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for slug, d in designs.items():
            slug_dir = args.design_dir / slug
            if d.status != "approved" or not _sheets_present(d, slug_dir):
                continue
            z.write(args.designs_dir / f"{slug}.toml", f"{slug}/design.toml")
            sheets = CHARACTER_SHEETS if d.kind == "character" else LOCATION_SHEETS
            for s in sheets:
                z.write(slug_dir / f"{s}.png", f"{slug}/{s}.png")
            index.append(f'<li><a href="{slug}/">{html.escape(d.name)}</a> ({d.kind})</li>')
        z.writestr("index.html", "<!doctype html><meta charset=utf-8><title>Nightwire designs</title><ul>"
                   + "".join(index) + "</ul>")
    print(path)
    return 0


def cmd_bible_draft(designs, slugs: list[str], args) -> int:
    """Owner-readable bible text per character into design-data/bibles/<slug>.md."""
    from tools.review.producers import bible_text
    out = args.design_dir / "bibles"
    out.mkdir(parents=True, exist_ok=True)
    for slug in slugs or [s for s, d in designs.items() if d.kind == "character" and (d.identity or d.wardrobe)]:
        d = designs[slug]
        won = _approved_candidate(d, args.design_dir / slug)
        img = f"Approved candidate: {won[2]}" if won and won[2] else "Approved candidate: none"
        (out / f"{slug}.md").write_text(f"# {d.name}\n\n{img}\n\n{bible_text(d)}\n")
        print(out / f"{slug}.md")
    return 0


def _bible_gate(designs, slugs: list[str]) -> str | None:
    """Why `sheets --state` may not render yet, else None: each bible's current text needs a keep in the review store,
    on its bible card or on a character card made from the same text (character--<slug>--<bible hash>--*)."""
    from tools.review.producers import bible_id
    from tools.shorts.__main__ import _images_api
    api = _images_api()
    if api is None:
        return "can't reach the review store, so bible approval can't be checked; nothing was spent (--force skips the check)"
    for slug in slugs:
        bid = bible_id(designs[slug], slug)
        card = f"character--{slug}--{bid.rsplit('--', 1)[1]}--"
        if not any(v.get("verdict") == "keep" for k, v in api.items() if k == bid or k.startswith(card)):
            return f"{slug}: bible text not approved yet (needs a keep on {bid} or on its character card {card}*); nothing was spent (--force skips the check)"
    return None


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m tools.design_studio")
    p.add_argument("--designs-dir", type=Path, default=DESIGNS_DIR)
    p.add_argument("--design-dir", type=Path, default=Path(os.environ.get("NIGHTWIRE_DESIGN_DIR", "design-data")))
    p.add_argument("--comfyui-url", default=os.environ.get("COMFYUI_URL", "http://192.168.10.41:8188"))
    p.add_argument("--no-gpu-etiquette", action="store_true")
    sub = p.add_subparsers(dest="command", required=True)
    c = sub.add_parser("candidates"); c.add_argument("slugs", nargs="*")
    c.add_argument("--all-drafts", action="store_true"); c.add_argument("--rerolls", action="store_true")
    a = sub.add_parser("approve"); a.add_argument("slug"); a.add_argument("n", type=int); a.add_argument("--round", type=int)
    r = sub.add_parser("reroll"); r.add_argument("slug"); r.add_argument("note")
    s = sub.add_parser("sheets"); s.add_argument("slugs", nargs="*"); s.add_argument("--approved-missing", action="store_true")
    s.add_argument("--only", choices=(*CHARACTER_SHEETS, *LOCATION_SHEETS, "props", "headangles", "views"), help="redo just this sheet; keeps the others")
    s.add_argument("--seed", type=int, help="render with this seed instead of the design's; not saved")
    s.add_argument("--state", help="render the v2 sheet set for this wardrobe state (or 'all') into wardrobe/<state>/; originals untouched")
    s.add_argument("--force", action="store_true", help="with --state: render even without a keep on the current bible text")
    s.add_argument("--redo", action="store_true", help="with --state: overwrite existing state sheets")
    s.add_argument("--style-ref", type=Path, default=HOUSE_STYLE,
                   help="with --state: an image whose drawing style the sheets follow (IPAdapter style transfer); "
                        "default: the house style, Kaede's head angle in greyscale so no colour leaks")
    s.add_argument("--style-weight", type=float, default=0.4, help="strength of --style-ref; 0 turns it off")
    s.add_argument("--house-line", action=argparse.BooleanOptionalAction, default=True,
                   help="with --state: give edit-model head angles and expressions the house line (light refine at 0.25)")
    s.add_argument("--portrait-ref", type=Path, help="with --look kept: use this portrait's look instead of the kept still")
    s.add_argument("--look", choices=("grey", "kept"), default="grey",
                   help="with --state: kept = the portrait in the kept library stills' look (the other sheets stay grey)")
    sc = sub.add_parser("scene"); sc.add_argument("slug"); sc.add_argument("what", help="place and action tags"); sc.add_argument("--name", required=True, help="file name, e.g. alley")
    sc.add_argument("--place", type=Path, help="empty location image to start from, so the character takes its light")
    sc.add_argument("--standing", action="store_true", help="old recipe: full-body skeleton, no starting image")
    b = sub.add_parser("bible-draft"); b.add_argument("slugs", nargs="*")
    sub.add_parser("gallery"); sub.add_parser("export")
    return p


async def main(argv: list[str], backend=None) -> int:
    args = _parser().parse_args(argv)
    designs = load_designs(args.designs_dir)
    for slug in getattr(args, "slugs", []) or ([args.slug] if hasattr(args, "slug") else []):
        if slug not in designs:
            print(f"unknown design {slug!r}", file=sys.stderr)
            return 1
    if args.command == "bible-draft":
        return cmd_bible_draft(designs, list(args.slugs), args)
    if args.command in ("candidates", "sheets"):
        if args.command == "candidates":
            slugs = list(args.slugs)
            if args.all_drafts:
                slugs += [s for s, d in designs.items() if d.status == "draft"]
            if args.rerolls:
                slugs += [s for s, d in designs.items() if d.notes and " reroll: " in d.notes[-1]]
        else:
            slugs = list(args.slugs)
            if args.approved_missing:
                slugs += [s for s, d in designs.items()
                          if d.status == "approved" and not _sheets_present(d, args.design_dir / s)]
        slugs = list(dict.fromkeys(slugs))
        if not slugs:
            print("nothing to do")
            return 0
        if args.command == "sheets" and args.state and not args.force and (why := _bible_gate(designs, slugs)):
            print(why, file=sys.stderr)
            return 1
        args.batch_url = None if backend else batch_url()
        backend = backend or ComfyUIBackend(base_url=args.comfyui_url, profile="noobai", timeout=600.0)
        if not args.no_gpu_etiquette:
            _gpu_etiquette(args.comfyui_url, before=True)
        try:
            if args.command == "candidates":
                return await cmd_candidates(designs, slugs, args, backend)
            return await cmd_sheets(designs, slugs, args, backend)
        finally:
            if not args.no_gpu_etiquette:
                _gpu_etiquette(args.comfyui_url, before=False)
    if args.command == "scene":
        backend = backend or ComfyUIBackend(base_url=args.comfyui_url, profile="noobai", timeout=1200.0)
        if not args.no_gpu_etiquette:
            _gpu_etiquette(args.comfyui_url, before=True)
        try:
            return await cmd_scene(designs[args.slug], args.slug, args.what, args.name, args, backend)
        finally:
            if not args.no_gpu_etiquette:
                _gpu_etiquette(args.comfyui_url, before=False)
    if args.command == "approve":
        return cmd_approve(designs, args.slug, args.n, args.round, args)
    if args.command == "reroll":
        return cmd_reroll(designs, args.slug, args.note, args)
    if args.command == "gallery":
        return cmd_gallery(designs, args)
    return cmd_export(designs, args)


if __name__ == "__main__":
    sys.exit(asyncio.run(main(sys.argv[1:])))
