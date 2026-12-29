import json
import os
from types import SimpleNamespace

from PIL import Image

from tools.review import producers as P

EARLY = 1796461200  # 2026-12-05T09:00:00Z


def png(path, size=(64, 64)):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, "blue").save(path)
    return path


def ctx(tmp_path, designs=None, world=None):
    return {"design_dir": tmp_path / "dd", "site": tmp_path / "site", "world_ids": world,
            "shorts_site": tmp_path / "dd" / "shorts" / "_site", "designs": designs or {}}


def char(slug, status="approved"):
    return SimpleNamespace(slug=slug, name=slug.title(), kind="character", status=status)


def test_sheets_one_item_per_character_with_old_versions_as_compare(tmp_path):
    c = ctx(tmp_path, {"saeko": char("saeko"), "draft": char("draft", "draft")})
    png(c["design_dir"] / "saeko" / "turnaround.png")
    png(c["design_dir"] / "saeko" / "turnaround-old.png")
    png(c["design_dir"] / "saeko" / "portrait.png")
    png(c["design_dir"] / "draft" / "turnaround.png")
    (item,) = P.sheets(c)
    assert item.kind == "sheet" and item.stage == "designs" and item.project == "saeko"
    assert item.id.startswith("sheet--saeko--") and len(item.files) == 2
    assert [x["label"] for x in item.compare] == ["Turnaround: before"]


def test_candidates_from_gallery_rounds(tmp_path):
    c = ctx(tmp_path)
    g = c["design_dir"] / "gallery"
    png(g / "img" / "rin" / "r2-c1.jpg"); png(g / "img" / "rin" / "r2-c2.jpg")
    (g / "rounds.json").write_text(json.dumps({"rin": 2}))
    (item,) = P.candidates(c)
    assert item.kind == "pick" and item.choices == ("pick", "reroll", "skip")
    assert item.extra == {"slug": "rin", "round": 2, "n": [1, 2]}
    assert item.files == ["/designs/img/rin/r2-c1.jpg", "/designs/img/rin/r2-c2.jpg"]
    c["designs"] = {"rin": SimpleNamespace(main_reference="ref.png")}  # a main reference is picked: no design round
    assert P.candidates(c) == []


def test_world_takes_wallpapers(tmp_path):
    ids = tmp_path / "ids.json"
    ids.write_text(json.dumps(["cast-rin"]))
    c = ctx(tmp_path, world=ids)
    (w,) = P.world(c)
    assert w.id == "cast-rin" and w.files == ["/world/cast-rin.jpg"] and w.stage == "production"
    site = c["shorts_site"]
    site.mkdir(parents=True)
    (site / "shorts.json").write_text(json.dumps([{"slug": "pilot", "title": "Resting", "shots": [
        {"id": "S01", "takes": [{"id": "t001", "image_id": "short--pilot--s01--t001", "src": "pilot/S01/takes/t001.mp4"}]}]}]))
    (t,) = P.takes(c)
    assert t.id == "short--pilot--s01--t001" and t.files == ["/shorts/pilot/S01/takes/t001.mp4"] and t.project == "pilot"
    (site / "loops").mkdir()
    (site / "loops" / "loops.json").write_text(json.dumps({"wallpapers": [
        {"id": "loop--x", "file": "x.mp4", "title": "X", "note": "n"}], "experiments": []}))
    (wp,) = P.wallpapers(c)
    assert wp.id == "loop--x" and wp.files == ["/shorts/loops/x.mp4"] and wp.stage == "finished"


def test_sheet_version_ignores_props_like_the_review_page(tmp_path):
    import os
    from narrator.design_sheets import CHARACTER_SHEETS
    c = ctx(tmp_path, {"saeko": char("saeko")})
    folder = c["design_dir"] / "saeko"
    for s in ("turnaround", "portrait", "props"):
        png(folder / f"{s}.png")
    os.utime(folder / "props.png", ns=(2_000_000_000_000_000_000, 2_000_000_000_000_000_000))  # props is newest
    (item,) = P.sheets(c)
    want = max((folder / f"{s}.png").stat().st_mtime_ns for s in CHARACTER_SHEETS if (folder / f"{s}.png").exists())
    assert item.id == f"sheet--saeko--{want}" and len(item.files) == 3


def _shorts_world(tmp_path, with_scene=True):
    from tests.test_shorts_model import SHORT, SHOT, write
    scene = '\n[scene]\ntime = "late night"\nweather = "indoors"\nset = "a bar"\n[wardrobe]\nC1 = "coat"\n' if with_scene else ""
    write(tmp_path / "shorts" / "pilot", SHORT + scene, SHOT.replace("lens = 35.0", 'lens = 35.0\nplate = "toward-door"'))
    (tmp_path / "plates").mkdir()
    (tmp_path / "plates" / "mama-satos-izakaya.toml").write_text(
        '[[plate]]\nname = "toward-door"\nview = "toward the door"\n[[plate]]\nname = "toward-shelves"\nview = "v"\nsource = "play.png"\n')
    c = ctx(tmp_path)
    c.update(shorts_dir=tmp_path / "shorts", plates_root=tmp_path / "plates")
    return c


def test_plates_item_per_plate_with_candidates_then_chosen(tmp_path):
    c = _shorts_world(tmp_path)
    base = c["design_dir"] / "mama-satos-izakaya"
    assert P.plates(c) == []  # nothing rendered yet
    png(base / "play.png")
    png(base / "plates" / "toward-door-c01.png")
    png(base / "plates" / "toward-door-c02.png")
    (item,) = P.plates(c)
    assert item.id == "plate--mama-satos-izakaya--toward-door" and item.kind == "plate" and item.stage == "pre-production"
    assert len(item.files) == 2 and item.context.endswith("toward the door")
    assert item.compare[0]["label"] == "Approved room"
    png(base / "plates" / "toward-door.png")
    (item,) = P.plates(c)
    assert len(item.files) == 1 and item.files[0].endswith("toward-door.jpg") and item.context == "toward the door"


def test_plates_adopted_source_still_gets_an_item(tmp_path):
    c = _shorts_world(tmp_path)
    c["plates_root"].joinpath("mama-satos-izakaya.toml").write_text(
        '[[plate]]\nname = "toward-door"\nview = "v"\nsource = "play.png"\n')
    png(c["design_dir"] / "mama-satos-izakaya" / "play.png")
    (item,) = P.plates(c)
    assert item.id.startswith("plate--mama-satos-izakaya--toward-door--") and len(item.files) == 1


def test_scenes_item_carries_bible_wardrobe_and_fingerprint_id(tmp_path):
    from tools.shorts.approve import scene_fp
    from tools.shorts.model import load_short
    c = _shorts_world(tmp_path)
    png(c["design_dir"] / "mama-satos-izakaya" / "play.png")
    (item,) = P.scenes(c)
    fp = scene_fp(load_short(tmp_path / "shorts" / "pilot"))
    assert item.id == f"plan--pilot--scene--{fp}" and item.kind == "scene" and len(item.files) == 1
    assert "late night" in item.context and "Wardrobe C1: coat" in item.context
    assert P.plates in P.ALL and P.scenes in P.ALL
    assert P.scenes(_shorts_world(tmp_path / "x", with_scene=False)) == []


def test_plans_item_when_only_approvals_pending_and_cut_item(tmp_path, monkeypatch):
    from test_shorts_cli import PACKAGED, setup
    from test_shorts_model import designs
    setup(tmp_path, monkeypatch, shot=PACKAGED, approved=False)
    toml = tmp_path / "script" / "pilot" / "short.toml"
    toml.write_text('model = "seedance-2.0-fast"\n' + toml.read_text())
    dd = tmp_path / "design-data"
    c = {"design_dir": dd, "site": tmp_path / "site", "shorts_dir": tmp_path / "script", "plates_root": tmp_path / "plates",
         "designs": designs(), "images": {}}
    png(dd / "shorts" / "pilot" / "shots" / "S01" / "preview" / "start.png")
    (item,) = P.plans(c)  # the plate is unapproved: an approval-pending problem only
    assert item.kind == "plan" and item.stage == "pre-production" and item.id.startswith("plan--pilot--s01--")
    assert len(item.files) == 1 and "Cost: about $" in item.context and "Waiting on: plate door not approved" in item.context
    shot = tmp_path / "script" / "pilot" / "shots" / "S01.toml"
    shot.write_text(shot.read_text().replace("C2 asks who paid her tab.", ""))
    assert P.plans(c) == []  # a real problem (empty action) hides it
    assert P.plans in P.ALL and P.cuts in P.ALL
    assert P.cuts(c) == []
    (dd / "shorts" / "pilot" / "draft.mp4").write_bytes(b"v")
    (cut,) = P.cuts(c)
    assert cut.id.startswith("cut--pilot--") and len(cut.id) == len("cut--pilot--") + 10 and cut.kind == "cut" and cut.stage == "finished"
    copy = c["site"] / "media" / "cuts" / "pilot" / "draft.mp4"
    before = copy.stat().st_mtime_ns
    import time
    time.sleep(0.01)
    P.cuts(c)
    assert copy.stat().st_mtime_ns == before  # not rewritten
    (dd / "shorts" / "pilot" / "draft.mp4").write_bytes(b"other cut")
    assert P.cuts(c)[0].id != cut.id


def test_plans_fp_follows_plate_pixels_and_equals_submit_fp(tmp_path, monkeypatch):
    from test_shorts_cli import PACKAGED, setup
    from test_shorts_model import designs
    from tools.shorts import __main__ as cli
    from tools.shorts import approve
    from tools.shorts.backends import fal
    from tools.shorts.model import load_short
    setup(tmp_path, monkeypatch, shot=PACKAGED, approved=False)
    toml = tmp_path / "script" / "pilot" / "short.toml"
    toml.write_text('model = "seedance-2.0-fast"\n' + toml.read_text())
    dd = tmp_path / "design-data"
    c = {"design_dir": dd, "site": tmp_path / "site", "shorts_dir": tmp_path / "script", "plates_root": tmp_path / "plates",
         "designs": designs(), "images": {}}
    (item,) = P.plans(c)
    s = load_short(tmp_path / "script" / "pilot")
    shot = s.shots[0]
    model = fal.shot_model(shot, s.model)
    _, prompt, refs = cli._preflight(s, shot, model, designs())  # submit's path: module defaults
    refs, _ = fal.usable_refs(model, refs)
    fp = approve.fingerprint(model, prompt, refs, int(round(shot.duration)), approve.fp_extra(s, shot, dd))
    assert item.id == approve.plan_image_id("pilot", shot.id, fp)
    png(dd / "mama-satos-izakaya" / "plates" / "door.png", size=(16, 16))  # plate re-rendered
    (changed,) = P.plans(c)
    assert changed.id != item.id
    # env var is the one override for every consumer
    monkeypatch.setenv("NIGHTWIRE_PLATES_DIR", str(tmp_path / "plates"))
    monkeypatch.setattr("tools.shorts.plates.PLATES_ROOT", tmp_path / "nowhere")
    del c["plates_root"]
    assert P.plans(c)[0].id == changed.id


def warded(slug="mama", text="shop", identity=("late 50s",)):
    from narrator.designs import WardrobeState
    d = char(slug)
    d.identity, d.appearance = list(identity), "grey hair"
    d.wardrobe = {"work": WardrobeState(text=text, tags="kimono", props=["ladle"])}
    return d


def test_bible_item_id_changes_with_text_and_includes_decisions(tmp_path):
    c = ctx(tmp_path, {"mama": warded()})
    png(c["design_dir"] / "mama" / "turnaround.png"); png(c["design_dir"] / "mama" / "portrait.png")
    (c["design_dir"] / "bibles").mkdir(); (c["design_dir"] / "bibles" / "mama-decisions.md").write_text("Q1: age?")
    (item,) = P.bibles(c)
    assert item.kind == "bible" and item.stage == "designs" and item.id.startswith("bible--mama--") and len(item.files) == 2
    assert "late 50s" in item.context and "ladle" in item.context and "Q1: age?" in item.context
    c["designs"]["mama"] = warded(text="shop apron")
    assert P.bibles(c)[0].id != item.id
    assert P.bibles(ctx(tmp_path, {"x": char("x")})) == []


def test_sheet_sets_need_all_four_and_id_follows_bytes_and_v1_sheets_skip_states(tmp_path):
    c = ctx(tmp_path, {"mama": warded()})
    w = c["design_dir"] / "mama" / "wardrobe" / "work"
    png(c["design_dir"] / "mama" / "turnaround.png"); png(c["design_dir"] / "mama" / "portrait.png")
    for s in ("turnaround", "portrait", "expressions"):
        png(w / f"{s}.png")
    assert P.sheet_sets(c) == []
    png(w / "props.png"); png(w / "colorguide.png")
    assert P.sheet_sets(c) == []  # not checked yet
    (w / "checked").write_text(P.sheet_set_id("mama", "work", w))
    (item,) = P.sheet_sets(c)
    assert item.kind == "sheet-set" and item.id.startswith("sheet--mama--work--") and len(item.files) == 5 and len(item.compare) == 2
    png(w / "colorguide.png", (9, 9))
    assert P.sheet_sets(c)[0].id == item.id  # colour guide is shown, not hashed
    png(w / "props.png", (9, 9))
    assert P.sheet_sets(c) == []  # changed after the check: hidden until checked again
    (w / "checked").write_text(P.sheet_set_id("mama", "work", w))
    assert P.sheet_sets(c)[0].id != item.id
    assert P.sheets(c) == []  # v1 item skipped for characters with states
    assert P.bibles not in P.ALL and P.sheet_sets not in P.ALL and P.characters in P.ALL  # one character card instead


def test_experiments_one_item_per_manifest(tmp_path):
    c = ctx(tmp_path)
    f = tmp_path / "dd" / "review" / "experiments" / "photo-desk"
    f.mkdir(parents=True)
    for n in ("a.png", "plate.png"):
        Image.new("RGB", (8, 8)).save(f / n)
    (f / "manifest.json").write_text(json.dumps({"title": "Desk", "context": "why", "files": ["a.png"],
                                                 "compare": [{"label": "Plate", "file": "plate.png"}]}))
    [it] = P.experiments(c)
    assert it.kind == "test" and it.id.startswith("test--photo-desk--") and it.title == "Desk"
    assert it.files == ["/review/media/experiments/photo-desk/a.jpg"]
    assert it.compare == [{"label": "Plate", "url": "/review/media/experiments/photo-desk/cmp-plate.jpg"}]



def test_experiments_carry_the_rough_or_finished_step_and_ignore_anything_else(tmp_path):
    c = ctx(tmp_path)
    for name, step in (("r", "rough"), ("f", "finished"), ("x", "draftish"), ("n", None)):
        f = tmp_path / "dd" / "review" / "experiments" / name
        f.mkdir(parents=True)
        Image.new("RGB", (8, 8)).save(f / "a.png")
        (f / "manifest.json").write_text(json.dumps({"title": name, "files": ["a.png"]}))
        if step:
            (f / "step").write_text(step + "\n")
    steps = {it.project: it.extra.get("step") for it in P.experiments(c)}
    assert steps == {"r": "rough", "f": "finished", "x": None, "n": None}


def test_experiments_carry_what_is_judged_and_what_happens_next_without_changing_the_card_id(tmp_path):
    c = ctx(tmp_path)
    f = tmp_path / "dd" / "review" / "experiments" / "vace"
    f.mkdir(parents=True)
    Image.new("RGB", (8, 8)).save(f / "a.png")
    (f / "manifest.json").write_text(json.dumps({"title": "t", "files": ["a.png"]}))
    [before] = P.experiments(c)
    assert "judge" not in before.extra and "next" not in before.extra
    (f / "judge").write_text("  Does the room come through?\n")
    (f / "next.json").write_text(json.dumps({"keep": "Upgrade the figures", "reject": "Drop it", "fix": " ", "later": "x", "redo": 3}))
    [it] = P.experiments(c)
    assert it.id == before.id
    assert it.extra["judge"] == "Does the room come through?"
    assert it.extra["next"] == {"keep": "Upgrade the figures", "reject": "Drop it"}


def test_experiments_take_plain_picture_names_from_labels_json_without_changing_the_card_id(tmp_path):
    c = ctx(tmp_path)
    f = tmp_path / "dd" / "review" / "experiments" / "vace"
    f.mkdir(parents=True)
    for n in ("a.png", "b.png", "old.png"):
        Image.new("RGB", (8, 8)).save(f / n)
    (f / "manifest.json").write_text(json.dumps({"title": "t", "files": ["a.png", "b.png"], "compare": [{"label": "Old", "file": "old.png"}]}))
    [before] = P.experiments(c)
    (f / "labels.json").write_text(json.dumps({"a.png": "Plan (left) and result (right)", "b.png": " ", "old.png": "Paid, in use now"}))
    [it] = P.experiments(c)
    assert it.id == before.id
    assert it.extra["labels"] == ["Plan (left) and result (right)", "B"]
    assert it.compare[0]["label"] == "Paid, in use now"


def test_experiments_name_the_compare_shown_side_by_side_only_when_it_exists(tmp_path):
    c = ctx(tmp_path)
    for name, versus in (("a", "RealVisXL"), ("b", ""), ("c", "nope"), ("d", None)):
        f = tmp_path / "dd" / "review" / "experiments" / name
        f.mkdir(parents=True)
        for n in ("x.png", "y.png", "z.png"):
            Image.new("RGB", (8, 8)).save(f / n)
        (f / "manifest.json").write_text(json.dumps({"title": name, "files": ["x.png"], "compare": [
            {"label": "Photo", "file": "y.png"}, {"label": "Same shot on RealVisXL", "file": "z.png"}]}))
        if versus is not None:
            (f / "versus").write_text(versus)
    got = {it.project: it.extra.get("versus") for it in P.experiments(c)}
    # names a compare by part of its label; empty = the first compare; no match or no file = not a comparison
    assert got == {"a": "Same shot on RealVisXL", "b": "Photo", "c": None, "d": None}


def test_experiments_label_each_file_so_takes_can_be_told_apart(tmp_path):
    c = ctx(tmp_path)
    f = tmp_path / "dd" / "review" / "experiments" / "shot"
    f.mkdir(parents=True)
    for n in ("anime-7.png", "anime-11-5.png", "finished.png", "rin-desk-measured.png"):
        Image.new("RGB", (8, 8)).save(f / n)
    (f / "manifest.json").write_text(json.dumps({"title": "Shot", "files": ["anime-7.png", "anime-11-5.png", "finished.png",
                                                                             "rin-desk-measured.png"]}))
    [it] = P.experiments(c)
    assert it.extra["labels"] == ["Seed 7", "Seed 5", "Finished", "Rin desk measured"]


def test_experiments_mark_my_pick_by_file_name_and_ignore_a_name_that_is_not_a_file(tmp_path):
    c = ctx(tmp_path)
    for name, pick in (("a", "anime-8.png"), ("b", "gone.png")):
        f = tmp_path / "dd" / "review" / "experiments" / name
        f.mkdir(parents=True)
        for n in ("anime-7.png", "anime-8.png"):
            Image.new("RGB", (8, 8)).save(f / n)
        (f / "manifest.json").write_text(json.dumps({"title": name, "files": ["anime-7.png", "anime-8.png"]}))
        (f / "pick").write_text(pick + "\n")
    got = {it.project: it.extra.get("pick") for it in P.experiments(c)}
    assert got == {"a": 1, "b": None}

def test_experiments_carry_the_face_match_per_file_only_when_scored(tmp_path):
    c = ctx(tmp_path)
    for name in ("a", "b"):
        f = tmp_path / "dd" / "review" / "experiments" / name
        f.mkdir(parents=True)
        for n in ("anime-7.png", "anime-8.png"):
            Image.new("RGB", (8, 8)).save(f / n)
        (f / "manifest.json").write_text(json.dumps({"title": name, "files": ["anime-7.png", "anime-8.png"]}))
    score = {"rank": 1, "of": 9, "closest": "rin", "difference": 0.1}
    (tmp_path / "dd" / "review" / "experiments" / "a" / "likeness.json").write_text(json.dumps({"anime-8.png": score}))
    got = {it.project: it.extra.get("likeness") for it in P.experiments(c)}
    assert got == {"a": [None, score], "b": None}
    checks = [{"mark": "chrome right arm", "answer": "no"}, {"mark": "short black hair", "answer": "yes"}]
    (tmp_path / "dd" / "review" / "experiments" / "b" / "features.json").write_text(json.dumps({"anime-7.png": {"checks": checks}}))
    got = {it.project: it.extra.get("features") for it in P.experiments(c)}
    assert got == {"a": None, "b": [checks, None]}


def test_canon_only_for_drafts_and_they_show_their_whole_bible(tmp_path):
    d = warded(); d.bio, d.canon = "Runs the izakaya.", ["calls everyone child"]
    new = warded("nova"); new.status, new.bio, new.canon = "draft", "A proposal.", ["hums"]
    c = ctx(tmp_path, {"mama": d, "nova": new, "plain": char("plain")})
    (nova,) = P.canon(c)  # approved characters are judged on their character card
    assert nova.kind == "bible" and nova.id.startswith("canon--nova--")
    assert "ladle" in nova.context and "hums" in nova.context and "A proposal." in nova.context and nova.files == []
    new.canon = ["hums", "never sits down"]
    assert P.canon(c)[0].id != nova.id
    assert P.canon in P.ALL


def _state(c, slug, state, check=True):
    w = c["design_dir"] / slug / "wardrobe" / state
    w.mkdir(parents=True, exist_ok=True)
    (c["design_dir"] / slug / P.FRESH).write_text("{}")  # the fresh set passed: character cards only exist for these
    for s in ("turnaround", "portrait", "expressions", "props", "headangles"):
        png(w / f"{s}.png")
    if check:
        (w / "checked").write_text(P.sheet_set_id(slug, state, w))
    return w


def test_one_character_card_needs_every_portrait_state_checked_and_changes_with_anything(tmp_path):
    from narrator.designs import WardrobeState
    d = warded(); d.bio, d.canon = "Runs the izakaya.", ["calls everyone child"]
    d.wardrobe["signature"] = WardrobeState(text="old look", tags="apron", props=[])
    c = ctx(tmp_path, {"mama": d, "nova": warded("nova")})
    c["designs"]["nova"].status = "draft"
    _state(c, "nova", "work")
    c["kept"] = {"mama": [png(tmp_path / f"k{i}-full.jpg") for i in range(5)]}
    work = _state(c, "mama", "work")
    _state(c, "mama", "signature", check=False)
    assert P.characters(c) == []  # signature has a portrait but no check yet
    sig = _state(c, "mama", "signature")
    png(work / "portrait-grey.png")
    png(c["design_dir"] / "mama" / "main-reference.png")
    (item,) = P.characters(c)
    bh = P.bible_id(d, "mama").rsplit("--", 1)[1]
    assert item.kind == "character" and item.stage == "designs" and item.id.startswith(f"character--mama--{bh}--")
    assert item.extra["labels"] == ["Signature", "Work"] and len(item.files) == 2  # signature first
    labels = [x["label"] for x in item.compare]
    assert "Work: Head angles" in labels and "Main reference (the truth)" in labels
    assert not any("grey studio" in x or x.startswith("Kept still") for x in labels)  # fresh start: no old pictures
    # the current sheets are asked about ("judge"); the main reference is a reference the page never answers for you
    assert {x["label"] for x in item.compare if x.get("judge")} == {x for x in labels if x != "Main reference (the truth)"}
    assert "ladle" in item.context and "calls everyone child" in item.context and "Runs the izakaya." in item.context
    d.canon = ["calls everyone child", "never sits down"]
    canon_changed = P.characters(c)[0].id
    assert canon_changed != item.id and canon_changed.startswith(f"character--mama--{bh}--")
    png(sig / "headangles.png", (9, 9))
    assert P.characters(c)[0].id != canon_changed  # any sheet change asks again
    png(sig / "portrait.png", (9, 9))
    assert P.characters(c) == []  # changed after the check: hidden until checked again
    d.status = "draft"
    (sig / "checked").write_text(P.sheet_set_id("mama", "signature", sig))
    assert P.characters(c) == []



def test_head_angles_and_body_views_are_asked_and_change_the_card(tmp_path):
    d = warded()
    c = ctx(tmp_path, {"mama": d})
    c["kept"] = {"mama": []}
    w = _state(c, "mama", "work", check=False)
    png(w / "views.png")
    (w / "checked").write_text(P.sheet_set_id("mama", "work", w))
    (item,) = P.characters(c)
    judged = {x["label"] for x in item.compare if x.get("judge")}
    assert {"Work: Head angles", "Work: Body views"} <= judged
    png(w / "headangles.png", (9, 9))
    (w / "checked").write_text(P.sheet_set_id("mama", "work", w))
    assert P.characters(c)[0].id != item.id


def test_new_outfit_text_gets_its_own_card_and_does_not_hide_the_character_card(tmp_path):
    from narrator.designs import WardrobeState
    d = warded()
    c = ctx(tmp_path, {"mama": d, "fresh": warded("fresh")})  # fresh: nothing drawn yet, so no outfit card
    _state(c, "mama", "work")
    assert P.new_outfits(c) == [] and P.new_outfits in P.ALL
    old = P.characters(c)[0].id
    d.wardrobe["signature"] = WardrobeState(text="red night kimono", tags="red kimono", props=[])
    (item,) = P.new_outfits(c)
    assert item.id == P.bible_id(d, "mama") and item.kind == "bible" and item.stage == "designs"  # a keep opens the bible gate
    assert "signature" in item.title and item.context.startswith("New outfit (signature): red night kimono")
    assert "State work: shop" in item.context and len(item.files) == 1
    (card,) = P.characters(c)  # the drawn outfits stay up for review while the new text waits
    assert card.id != old and card.extra["labels"] == ["Work"]
    png(c["design_dir"] / "mama" / "wardrobe" / "signature" / "turnaround.png")  # drawing started
    assert P.new_outfits(c) == [] and P.characters(c) == []


def test_a_redrawn_portrait_gets_its_own_card_in_place_of_the_character_card(tmp_path):
    import os
    d = warded()
    c = ctx(tmp_path, {"mama": d})
    work = _state(c, "mama", "work")
    c["images"] = {P.bible_id(d, "mama"): {"verdict": "keep"}, P.sheet_set_id("mama", "work", work): {"verdict": "keep"},
                   "character--mama--x--y": {"verdict": "keep", "at": "2026-12-02T10:00:00+00:00"}}
    png(work / "before" / "portrait.png")
    os.utime(work / "portrait.png", (1, 1))  # an old redraw, kept since on the character card
    assert P.portraits(c) == [] and P.portraits in P.ALL
    (work / "portrait.png").write_bytes((work / "portrait.png").read_bytes() + b"new")  # redrawn now
    assert P.portraits(c) == [] and P.characters(c) == []  # not shown before my full-size check
    (work / "checked").write_text(sid := P.sheet_set_id("mama", "work", work))
    (item,) = P.portraits(c)
    assert item.id == sid and len(item.files) == 1 and "work" in item.title  # the id is the outfit's sheet-set id,
    assert item.compare[0]["label"] == "Portrait before"
    assert P.characters(c) == []  # so the character card does not ask about the same picture
    c["images"][sid] = {"verdict": "keep"}  # and a Keep here settles it there too
    assert P.characters(c) == []
    c["images"][sid] = {"verdict": "fix"}
    assert P.characters(c) == [] and len(P.portraits(c)) == 1  # the fix is answered on the portrait card


def test_each_kept_still_gets_a_card_beside_the_current_sheets(tmp_path):
    d = warded()
    c = ctx(tmp_path, {"mama": d})
    work = _state(c, "mama", "work")
    a, b = tmp_path / "r2" / "life-mama-0-full.jpg", tmp_path / "r1" / "life-mama-0-full.jpg"
    for f in (a, b):  # the same still sits in two library folders
        png(f)
    c["kept"] = {"mama": [a, b]}
    (item,) = P.still_checks(c)
    assert P.still_checks in P.ALL and item.id.startswith("still-check--life-mama-0--") and item.project == "mama"
    assert len(item.files) == 1 and [x["label"] for x in item.compare] == ["Turnaround now", "Portrait now"]
    (work / "turnaround.png").write_bytes((work / "turnaround.png").read_bytes() + b"redrawn")
    (work / "checked").write_text(P.sheet_set_id("mama", "work", work))
    assert P.still_checks(c)[0].id != item.id  # new sheets ask again
    c["images"] = {item.id: {"verdict": "keep", "at": "2999-01-01T00:00:00+00:00"}}
    assert P.still_checks(c)[0].id != item.id  # a kept still asks again too
    c["images"][item.id] = {"verdict": "redo", "at": "2999-01-01T00:00:00+00:00"}
    assert P.still_checks(c)[0].id == item.id  # marked redo: it gets redone whatever the sheets show, so the answer stays
    c["images"][item.id]["at"] = "2000-01-01T00:00:00+00:00"
    assert P.still_checks(c)[0].id != item.id  # the still itself changed since: a new card
    d.main_reference = "ref.png"  # stills get redrawn from the main reference instead
    assert P.still_checks(c) == []
    d.main_reference = ""
    c["kept"] = {}
    assert P.still_checks(c) == []


def test_character_card_not_asked_again_when_bible_and_every_sheet_set_are_already_kept(tmp_path):
    d = warded()
    c = ctx(tmp_path, {"mama": d})
    work = _state(c, "mama", "work")
    assert len(P.characters(c)) == 1
    c["images"] = {P.bible_id(d, "mama"): {"verdict": "keep"}, P.sheet_set_id("mama", "work", work): {"verdict": "keep"}}
    assert P.characters(c) == []
    c["images"][P.sheet_set_id("mama", "work", work)] = {"verdict": "reject"}
    assert len(P.characters(c)) == 1


def test_lore_item_per_proposed_fact_across_sessions(tmp_path):
    sessions = tmp_path / "sessions"
    sessions.mkdir()
    fact = {"turn": 3, "name": "Blue Kettle", "fact": "a noodle cart under the Ring Line", "source_line": "The Blue Kettle is a cart."}
    (sessions / "a.json").write_text(json.dumps({"session_id": "a", "proposed_facts": [fact]}))
    (sessions / "b.json").write_text(json.dumps({"session_id": "b", "proposed_facts": [dict(fact, turn=9)]}))
    (sessions / "old.json").write_text(json.dumps({"session_id": "old"}))

    (item,) = P.lore({"sessions_dir": sessions})

    assert item.id == P.lore_id("Blue Kettle", "a noodle cart under the Ring Line") and item.id.startswith("lore--")
    assert item.title == "New lore: Blue Kettle"
    assert "a noodle cart under the Ring Line" in item.context and "turn 3" in item.context
    assert "The Blue Kettle is a cart." in item.context


def test_lore_already_in_the_world_bible_is_not_asked_again(tmp_path):
    sessions = tmp_path / "sessions"
    sessions.mkdir()
    (sessions / "a.json").write_text(json.dumps({"proposed_facts": [
        {"turn": 1, "name": "Ring Line", "fact": "trains", "source_line": ""}]}))

    assert P.lore({"sessions_dir": sessions}) == []


def _train_run(dd, name, findings):
    run = dd / "train" / name
    run.mkdir(parents=True)
    with (run / "log.jsonl").open("w") as f:
        for n, finding in enumerate(findings):
            for side in ("before", "after"):
                if finding and side in finding:
                    png(run / finding[side])
            f.write(json.dumps({"id": f"u{n}", "flags": [], "finding": finding}) + "\n")


def test_train_findings_become_before_after_cards_worst_first_capped_at_ten(tmp_path):
    c = ctx(tmp_path, designs={"daichi-tanabe": char("daichi-tanabe")})
    unit = {"id": "daichi-tanabe/signature/headangle-front", "character": "daichi-tanabe", "state": "signature",
            "kind": "headangle", "label": "Front"}
    outfit = {"kind": "outfit", "unit": unit, "flags": ["brown jacket (0.68), sheet has black jacket"],
              "proposal": ["brown jacket"], "after_flags": [], "fixed": True, "before": "a-before.png", "after": "a-after.png"}
    many = [dict(outfit, before=f"b{n}-before.png", after=f"b{n}-after.png", flags=["x"] * (n % 3 + 1)) for n in range(12)]
    _train_run(c["design_dir"], "20261202-0100-pictures", [outfit, None, *many])
    items = P.train(c)
    assert len(items) == 10 and all(i.id.startswith("train--") for i in items)
    first = next(i for i in items if "brown jacket" in i.context)
    assert first.title.startswith("From Train:") and len(first.files) == 1 and first.compare[0]["label"].startswith("Before")
    assert "Keep" in first.context and "brown jacket" in first.context
    assert len({i.id for i in items}) == 10 and P.train(c)[0].id == items[0].id  # stable ids


def test_game_findings_are_text_cards_with_the_moves_that_led_there(tmp_path):
    c = ctx(tmp_path)
    unit = {"id": "s0-t2", "session": 0, "persona": "abuser", "turn": 2, "kind": "turn"}
    f = {"kind": "game", "unit": unit, "flags": ["the turn crashed: KeyError: 'eddies'"], "action": "I steal it.",
         "narration": "Sato slaps your hand.", "area": "money and items", "actions": ["I haggle.", "I steal it."]}
    _train_run(c["design_dir"], "20261202-0200-game", [f])
    (item,) = P.train(c)
    assert item.files == [] and "abuser found a crash" in item.title
    assert "1. I haggle.\n2. I steal it." in item.context and "KeyError" in item.context and "Train fixes" in item.context


def test_a_rejected_findings_signature_is_not_carded_again(tmp_path):
    c = ctx(tmp_path)
    unit = {"id": "s0-t2", "session": 0, "persona": "abuser", "turn": 2, "kind": "turn"}
    f = {"kind": "game", "unit": unit, "flags": ["tool error: bad json"], "area": "money and items", "actions": []}
    _train_run(c["design_dir"], "20261202-0300-game", [f])
    assert len(P.train(c)) == 1
    (c["design_dir"] / "train" / "suppress.json").write_text(json.dumps([P.train_signature(f)]))
    assert P.train(c) == []


def test_music_take_is_one_audio_card_whose_id_changes_with_a_remaster(tmp_path):
    from tools.review.producers import music
    c = ctx(tmp_path)
    raw, master = c["design_dir"] / "music" / "raw", c["design_dir"] / "music" / "master" / "menu-s11"
    raw.mkdir(parents=True); master.mkdir(parents=True)
    (raw / "menu-s11.json").write_text(json.dumps({"mood": "menu", "caption": "chillwave", "bpm": 95, "key": "A minor",
                                                  "seed": 11, "shift": 3.0, "plan": True, "seconds_taken": 41.0}))
    (master / "preview.mp3").write_bytes(b"mp3")
    info = {"loop_start": 100, "loop_end": 900, "sample_rate": 44100, "lufs": -16.0, "loop_seconds": 18.1,
            "seam": {"db": 0.3, "jump": 0.01, "local": 0.02, "ok": True}, "crossfaded": False}
    (master / "menu-s11.json").write_text(json.dumps(info))
    [item] = music(c)
    assert item.kind == "music" and item.files[0].endswith(".mp3") and "chillwave" in item.context and "41" in item.context
    (master / "menu-s11.json").write_text(json.dumps({**info, "loop_end": 950}))
    assert music(c)[0].id != item.id


def test_redrawn_sheet_shows_before_and_the_note_while_its_fix_is_the_latest_answer(tmp_path):
    """Spec 2026-12-03-review-redo-loop, goal 1."""
    d = warded()
    c = ctx(tmp_path, {"mama": d})
    work = _state(c, "mama", "work")
    url = "/review/media/cast/mama/work/turnaround.jpg"
    png(work / "before" / "turnaround.png", (9, 9))
    c["images"] = {"character--mama--old--1": {"verdict": "fix", "at": "2026-12-01T00:00:00+00:00",
                   "parts": {url: {"verdict": "fix", "note": "too big", "marks": []}}}}
    (item,) = P.characters(c)
    labels = [x["label"] for x in item.compare]
    i = labels.index("Work: Turnaround (redrawn for: too big)")
    assert labels[i + 1] == "Work: Turnaround before"
    c["images"]["character--mama--new--2"] = {"verdict": "keep", "at": "2026-12-04T09:00:00+00:00",
                                               "parts": {url: {"verdict": "keep", "note": "", "marks": []}}}
    c["images"][P.bible_id(d, "mama")] = {"verdict": "fix"}  # keep the card showing
    labels = [x["label"] for x in P.characters(c)[0].compare]
    assert "Work: Turnaround" in labels and not any("before" in l and "Turnaround" in l for l in labels)


def test_pictures_kept_before_and_unchanged_since_come_pre_answered(tmp_path):
    import os
    d = warded()
    c = ctx(tmp_path, {"mama": d})
    work = _state(c, "mama", "work")
    base = "/review/media/cast/mama/work/"
    c["images"] = {"character--mama--old--1": {"verdict": "fix", "at": "2099-01-01T00:00:00+00:00", "parts": {
        base + "portrait.jpg": {"verdict": "keep", "note": "", "marks": []},
        base + "expressions.jpg": {"verdict": "keep", "note": "", "marks": []},
        base + "turnaround.jpg": {"verdict": "fix", "note": "too big", "marks": []}}}}
    later = 4102444800 + 86400  # 2100-01-02 (ext4 stops at 2446, so no year 3000): expressions redrawn after the answer
    os.utime(work / "expressions.png", (later, later))
    (item,) = P.characters(c)
    assert item.extra["carried"] == {base + "portrait.jpg": "keep"}  # expressions changed since; the fix is not carried


def test_a_whole_card_keep_counts_for_each_unchanged_picture(tmp_path):
    import os
    d = warded()
    c = ctx(tmp_path, {"mama": d})
    work = _state(c, "mama", "work")
    base = "/review/media/cast/mama/work/"
    c["images"] = {"character--mama--old--1": {"verdict": "keep", "at": "2099-01-01T00:00:00+00:00"},  # no parts: the old kind of answer
                   "character--other--old--1": {"verdict": "keep", "at": "3999-01-01T00:00:00+00:00"}}
    later = 4102444800 + 86400  # 2100-01-02 (ext4 stops at 2446, so no year 3000): the turnaround changed after that Keep
    os.utime(work / "turnaround.png", (later, later))
    (item,) = P.characters(c)
    assert base + "portrait.jpg" in item.extra["carried"] and base + "turnaround.jpg" not in item.extra["carried"]


def test_a_redo_answer_also_brings_the_before_picture(tmp_path):
    """Owner 2026-12-04: the Redo button (make it again, no words needed) works the redo loop like a fix."""
    c = ctx(tmp_path, {"mama": warded()})
    work = _state(c, "mama", "work")
    url = "/review/media/cast/mama/work/turnaround.jpg"
    png(work / "before" / "turnaround.png", (9, 9))
    c["images"] = {"character--mama--old--1": {"verdict": "redo", "at": "2026-12-01T00:00:00+00:00",
                   "parts": {url: {"verdict": "redo", "note": "", "marks": []}}}}
    labels = [x["label"] for x in P.characters(c)[0].compare]
    assert "Work: Turnaround (redrawn for: your Redo)" in labels and "Work: Turnaround before" in labels


def _installed_card(tmp_path, entries):
    from narrator.designs import WardrobeState
    d = warded()
    d.wardrobe["signature"] = WardrobeState(text="look", tags="apron", props=[])
    c = ctx(tmp_path, {"mama": d})
    _state(c, "mama", "work")
    _state(c, "mama", "signature")
    sig = c["design_dir"] / "mama" / "wardrobe" / "signature"
    png(sig / "before" / "headangles.png")
    if entries is not None:
        (c["design_dir"] / "review").mkdir(parents=True)
        (c["design_dir"] / "review" / "installed.json").write_text(json.dumps(entries))
    return c


def test_character_card_marks_installed_sheet_with_its_before(tmp_path):
    base = "design-data/mama/wardrobe/signature/"
    c = _installed_card(tmp_path, [{"src": base + "headangles.png", "before": base + "before/headangles.png", "at": "x", "note": "n"}])
    (item,) = P.characters(c)
    url = "/review/media/cast/mama/signature/headangles.jpg"
    assert item.extra["installed"] == {url: "/review/media/cast/mama/signature/installed-before-headangles.jpg"}


def test_character_card_without_installed_has_no_key(tmp_path):
    (item,) = P.characters(_installed_card(tmp_path, None))
    assert "installed" not in item.extra


def test_installed_entry_for_a_missing_file_is_ignored(tmp_path):
    c = _installed_card(tmp_path, [{"src": "design-data/mama/wardrobe/signature/nope.png", "before": "design-data/x.png"}])
    (item,) = P.characters(c)
    assert "installed" not in item.extra


def _carry_setup(tmp_path, same=True):
    from tools.review.registry import Item
    a, b = tmp_path / "a.jpg", tmp_path / "b.jpg"
    a.write_bytes(b"same")
    b.write_bytes(b"same" if same else b"other")
    xu, cu = "/review/media/exp/x.jpg", "/review/media/cast/a/signature/expressions.jpg"
    test = Item("test--exp--1", "test", "designs", "exp", "t", [xu])
    chart = Item("character--a--1", "character", "designs", "a", "c", [], [{"url": cu, "judge": True}], extra={"carried": {}})
    for f in (a, b):  # written before the keeps below (at 10:00 UTC)
        os.utime(f, (EARLY, EARLY))
    return test, chart, {xu: str(a), cu: str(b)}, xu, cu


def test_identical_file_kept_on_an_experiment_is_carried_on_the_character_card(tmp_path):
    test, chart, sources, xu, cu = _carry_setup(tmp_path)
    images = {test.id: {"verdict": "keep", "at": "2026-12-05T10:00:00+00:00"}}
    assert P.carry_identical([test, chart], images, sources) == 1
    assert chart.extra["carried"] == {cu: "keep"}


def test_different_bytes_are_not_carried(tmp_path):
    test, chart, sources, xu, cu = _carry_setup(tmp_path, same=False)
    images = {test.id: {"verdict": "keep", "at": "2026-12-05T10:00:00+00:00"}}
    assert P.carry_identical([test, chart], images, sources) == 0
    assert chart.extra["carried"] == {}


def test_a_picture_answered_on_its_own_card_is_not_overwritten(tmp_path):
    test, chart, sources, xu, cu = _carry_setup(tmp_path)
    images = {test.id: {"verdict": "keep", "at": "2026-12-05T10:00:00+00:00"},
              chart.id: {"verdict": None, "parts": {cu: {"verdict": "fix"}}}}
    assert P.carry_identical([test, chart], images, sources) == 0
    assert chart.extra["carried"] == {}


def test_a_kept_part_carries_but_a_fixed_part_does_not(tmp_path):
    test, chart, sources, xu, cu = _carry_setup(tmp_path)
    test.files.append("/review/media/exp/y.jpg")
    chart.compare.append({"url": "/review/media/cast/a/y.jpg", "judge": True})
    (tmp_path / "y.jpg").write_bytes(b"fixed")
    sources["/review/media/exp/y.jpg"] = sources["/review/media/cast/a/y.jpg"] = str(tmp_path / "y.jpg")
    images = {test.id: {"verdict": "fix", "at": "2026-12-05T10:00:00+00:00",
                        "parts": {xu: {"verdict": "keep"}, "/review/media/exp/y.jpg": {"verdict": "fix"}}}}
    assert P.carry_identical([test, chart], images, sources) == 1
    assert chart.extra["carried"] == {cu: "keep"}


def test_a_kept_file_changed_after_the_keep_is_not_carried(tmp_path):
    test, chart, sources, xu, cu = _carry_setup(tmp_path)
    os.utime(sources[xu], (EARLY + 7200, EARLY + 7200))  # regenerated at 11:00, after the keep
    images = {test.id: {"verdict": "keep", "at": "2026-12-05T10:00:00+00:00"}}
    assert P.carry_identical([test, chart], images, sources) == 0


def test_a_draft_keep_part_is_not_carried(tmp_path):
    test, chart, sources, xu, cu = _carry_setup(tmp_path)
    images = {test.id: {"verdict": None, "at": "2026-12-05T10:00:00+00:00", "parts": {xu: {"verdict": "keep"}}}}
    assert P.carry_identical([test, chart], images, sources) == 0


def test_a_missing_source_file_is_skipped(tmp_path):
    test, chart, sources, xu, cu = _carry_setup(tmp_path)
    os.remove(sources[cu])
    images = {test.id: {"verdict": "keep", "at": "2026-12-05T10:00:00+00:00"}}
    assert P.carry_identical([test, chart], images, sources) == 0


def test_one_bad_installed_entry_does_not_drop_the_others(tmp_path):
    base = "design-data/mama/wardrobe/signature/"
    good = {"src": base + "headangles.png", "before": base + "before/headangles.png", "at": "x", "note": "n"}
    c = _installed_card(tmp_path, ["not a dict", {"before": base + "before/headangles.png"}, None, good])
    (item,) = P.characters(c)
    url = "/review/media/cast/mama/signature/headangles.jpg"
    assert item.extra["installed"] == {url: "/review/media/cast/mama/signature/installed-before-headangles.jpg"}


def test_installed_entry_whose_copy_fails_is_skipped_alone(tmp_path, monkeypatch):
    base = "design-data/mama/wardrobe/signature/"
    c = _installed_card(tmp_path, [{"src": base + "headangles.png", "before": base + "before/headangles.png"},
                                   {"src": base + "expressions.png", "before": base + "before/headangles.png"}])
    real = P.web_copy

    def flaky(src, site, rel):
        if "installed-before-headangles" in rel:
            raise OSError("disk full")
        return real(src, site, rel)
    monkeypatch.setattr(P, "web_copy", flaky)
    (item,) = P.characters(c)  # only the entry whose copy failed is dropped
    assert list(item.extra["installed"]) == ["/review/media/cast/mama/signature/expressions.jpg"]


def test_a_carried_picture_is_no_longer_in_use(tmp_path):
    test, chart, sources, xu, cu = _carry_setup(tmp_path)
    other = "/review/media/cast/a/signature/views.jpg"
    chart.extra["installed"] = {cu: "/before-cu.jpg", other: "/before-views.jpg"}
    images = {test.id: {"verdict": "keep", "at": "2026-12-05T10:00:00+00:00"}}
    P.carry_identical([test, chart], images, sources)
    assert chart.extra["installed"] == {other: "/before-views.jpg"}  # kept elsewhere: not "In use" any more


def test_installed_key_goes_when_every_installed_picture_is_carried(tmp_path):
    test, chart, sources, xu, cu = _carry_setup(tmp_path, same=False)
    chart.extra["carried"] = {cu: "keep"}  # carried by characters()' own _carried (kept on an earlier card)
    chart.extra["installed"] = {cu: "/before-cu.jpg"}
    P.carry_identical([test, chart], {}, sources)
    assert "installed" not in chart.extra
def test_experiments_carry_where_the_old_half_sits_in_a_composite_and_keep_the_card_id(tmp_path):
    c = ctx(tmp_path)
    f = tmp_path / "dd" / "review" / "experiments" / "a"
    f.mkdir(parents=True)
    for n in ("expressions.jpg", "heads.jpg", "plain.jpg"):
        Image.new("RGB", (8, 8)).save(f / n)
    (f / "manifest.json").write_text(json.dumps({"title": "a", "files": ["expressions.jpg", "heads.jpg", "plain.jpg"]}))
    before = P.experiments(c)[0].id
    (f / "layout.json").write_text(json.dumps({"expressions.jpg": "old-left", "heads.jpg": "old-top", "plain.jpg": "sideways"}))
    it = P.experiments(c)[0]
    halves = lambda d: {"dir": d, "parts": [["old", 1.0], ["new", 1.0]]}
    assert it.extra["layout"] == [halves("cols"), halves("rows"), None]  # an unknown value shows no halves
    assert "swap" not in it.extra
    assert it.id == before  # a side file, not the manifest: the verdict stays on the card


def test_experiments_carry_panels_of_any_width_and_whether_the_new_one_is_already_in_use(tmp_path):
    c = ctx(tmp_path)
    f = tmp_path / "dd" / "review" / "experiments" / "a"
    f.mkdir(parents=True)
    for n in ("turn.jpg", "bad.jpg", "worse.jpg"):
        Image.new("RGB", (8, 8)).save(f / n)
    (f / "manifest.json").write_text(json.dumps({"title": "a", "files": ["turn.jpg", "bad.jpg", "worse.jpg"]}))
    three = {"dir": "cols", "parts": [["ref", 0.2], ["old", 0.4], ["new", 0.4]]}
    (f / "layout.json").write_text(json.dumps({"swap": "on-keep", "turn.jpg": three,
                                               "bad.jpg": {"dir": "cols", "parts": [["old", 1], ["mystery", 1]]},
                                               "worse.jpg": {"dir": "diagonal", "parts": [["old", 1], ["new", 1]]}}))
    it = P.experiments(c)[0]
    assert it.extra["layout"] == [three, None, None]  # a part that is not old/new/ref, or a direction not rows/cols: no tags
    assert it.extra["swap"] == "on-keep"
    (f / "layout.json").write_text(json.dumps({"swap": "later", "turn.jpg": "old-top"}))
    assert "swap" not in P.experiments(c)[0].extra  # only "done" (already in use) or "on-keep" (Keep puts it in use)


def test_experiments_carry_the_automatic_clip_checks_per_picture_without_changing_the_card_id(tmp_path):
    c = ctx(tmp_path)
    f = tmp_path / "dd" / "review" / "experiments" / "loop"
    f.mkdir(parents=True)
    for n in ("a.png", "b.png"):
        Image.new("RGB", (8, 8)).save(f / n)
    (f / "manifest.json").write_text(json.dumps({"title": "t", "files": ["a.png", "b.png"], "compare": []}))
    [before] = P.experiments(c)
    assert "checks" not in before.extra
    (f / "checks.json").write_text(json.dumps({"a.png": {"notes": ["her yellow outfit detail fades"], "numbers": {}},
                                               "b.png": {"notes": [], "numbers": {}}}))
    [it] = P.experiments(c)
    assert it.id == before.id
    assert it.extra["checks"] == [["her yellow outfit detail fades"], []]
    (f / "checks.json").write_text(json.dumps({"a.png": {"notes": ["cropped"], "panel": ["Model: no glasses (face)", "cropped"]},
                                               "b.png": {"panel": ["Acting: grin (mouth)"]}}))
    (f / "question").write_text("asks about the flags on purpose")  # open panel notes hold a card otherwise (the gate)
    [it] = P.experiments(c)
    assert it.extra["checks"] == [["cropped", "Model: no glasses (face)"], ["Acting: grin (mouth)"]]  # sheet checks + panel, once each


def test_experiments_mark_a_one_or_the_other_choice_card_from_layout_json(tmp_path):
    c = ctx(tmp_path)
    f = tmp_path / "dd" / "review" / "experiments" / "pick-one"
    f.mkdir(parents=True)
    for n in ("a.png", "b.png"):
        Image.new("RGB", (8, 8)).save(f / n)
    (f / "manifest.json").write_text(json.dumps({"title": "t", "files": ["a.png", "b.png"], "compare": []}))
    (f / "pick").write_text("b.png")
    [plain] = P.experiments(c)
    assert "choice" not in plain.extra and plain.extra["pick"] == 1  # a best take on a keep-them-all card
    (f / "layout.json").write_text(json.dumps({"choice": True}))
    [it] = P.experiments(c)
    assert it.extra["choice"] is True and it.id == plain.id


def _card(tmp_path, name):
    f = tmp_path / "dd" / "review" / "experiments" / name
    f.mkdir(parents=True)
    Image.new("RGB", (8, 8)).save(f / "front.png")
    (f / "manifest.json").write_text(json.dumps({"title": name, "files": ["front.png"]}))
    return f


def test_gate_holds_a_card_with_a_failing_part_check_until_a_question_file_releases_it(tmp_path):
    c = ctx(tmp_path)
    f = _card(tmp_path, "rin-sheet")
    (f / "checklist.json").write_text(json.dumps({"views": ["front"], "rows": [{"id": "pants", "item": "pants", "cells": ["colour off"]}]}))
    assert P.experiments(c) == [] and c["held"]["rin-sheet"] == ["front: pants: colour off"]
    (f / "question").write_text("is the darker trouser fine?")
    [it] = P.experiments(c)
    assert it.extra["checklist"]["rows"][0]["cells"] == ["colour off"]


def test_gate_holds_open_panel_notes_but_never_hides_an_answered_card(tmp_path):
    c = ctx(tmp_path)
    f = _card(tmp_path, "tada-sheet")
    (f / "checks.json").write_text(json.dumps({"front.png": {"notes": ["fine"], "panel": ["Hair: [undercut] missing"]}}))
    assert P.experiments(c) == []
    (f / "checks.json").write_text(json.dumps({"front.png": {"notes": ["fine"]}}))
    [it] = P.experiments(c)
    (f / "checks.json").write_text(json.dumps({"front.png": {"panel": ["Hair: [undercut] missing"]}}))
    c["images"] = {it.id: {"verdict": "redo"}}
    assert [i.id for i in P.experiments(c)] == [it.id]


def test_gate_lets_clean_and_unchecked_cells_through(tmp_path):
    c = ctx(tmp_path)
    f = _card(tmp_path, "ok-sheet")
    (f / "checklist.json").write_text(json.dumps({"views": ["front"], "rows": [{"id": "a", "item": "a", "cells": ["ok"]},
                                                                                   {"id": "b", "item": "b", "cells": ["unchecked"]}]}))
    assert len(P.experiments(c)) == 1


def test_reviewers_row_lists_each_reviewer_with_a_verdict_and_their_notes(tmp_path):
    c = ctx(tmp_path)
    f = _card(tmp_path, "rin-x")
    panel = tmp_path / "dd" / "review" / "panel"
    panel.mkdir(parents=True)
    (panel / "rin-x.json").write_text(json.dumps({
        "model": {"at": "t", "answer": {"front": {"ok": True, "issues": []}}},
        "hair": {"at": "t", "answer": {"front": {"ok": False, "issues": [{"what": "[streak] missing", "where": "fringe", "severity": "identity"}]}}},
        "nuc-likeness": {"at": "t", "answer": {"front": {"ok": True, "issues": [{"what": "lips a shade light", "where": "mouth", "severity": "cosmetic"}]}}}}))
    (f / "checks.json").write_text(json.dumps({"front.png": {"notes": ["cropped feet"]}}))
    (f / "question").write_text("released on purpose")
    [it] = P.experiments(c)
    rv = {r["id"]: r for r in it.extra["reviewers"]}
    assert [r["id"] for r in it.extra["reviewers"]] == ["measure", "model", "hair", "nuc"]  # Staff order
    assert rv["model"]["verdict"] == "pass" and rv["hair"]["verdict"] == "problem" and rv["nuc"]["verdict"] == "note"
    assert rv["nuc"]["name"] == "Second opinion" and rv["hair"]["issues"] == [{"at": 0, "what": "[streak] missing", "where": "fringe", "severity": "identity"}]
    assert rv["measure"]["issues"][0]["what"] == "cropped feet"


def test_character_card_only_once_the_fresh_set_passed(tmp_path):
    c = ctx(tmp_path, {"mama": warded()})
    c["kept"] = {}
    _state(c, "mama", "work")
    (c["design_dir"] / "mama" / P.FRESH).unlink()
    assert P.characters(c) == []  # old sheets alone never make a card (owner 2026-12-22: start fresh)
    (c["design_dir"] / "mama" / P.FRESH).write_text("{}")
    assert len(P.characters(c)) == 1
