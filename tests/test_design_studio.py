import io
import json
import zipfile

import pytest
from PIL import Image

from narrator.designs import Design, load_design, save_design
from tools import design_studio as ds


def _png(color=(200, 50, 50), size=(64, 48)):
    buf = io.BytesIO(); Image.new("RGB", size, color).save(buf, "PNG"); return buf.getvalue()


class FakeBackend:
    def __init__(self):
        self.workflows = []

    async def upload_image(self, name, png):
        return name

    async def run_workflow(self, workflow):
        self.workflows.append(workflow)
        return _png()


@pytest.fixture(autouse=True)
def no_segmentation_models(monkeypatch):
    monkeypatch.setattr(ds, "flatten_background", lambda png, grey=128: png)
    monkeypatch.setattr(ds, "_front_head", lambda png: None)


@pytest.fixture
def studio(tmp_path):
    designs = tmp_path / "designs"; data = tmp_path / "data"
    designs.mkdir(); data.mkdir()
    save_design(Design(name="Mama Sato", kind="character", source="npc:Mama Sato", presentation="feminine",
                       tags="grey hair, hair bun, apron"), designs / "mama-sato.toml")
    save_design(Design(name="Izakaya", kind="location", source="place:Izakaya", tags="izakaya, lanterns",
                       alt_tags="indoors, counter", props=["lantern", "ramen bowl"]), designs / "izakaya.toml")
    return designs, data


def _args(studio, *rest):
    designs, data = studio
    return ["--designs-dir", str(designs), "--design-dir", str(data), "--no-gpu-etiquette", *rest]


async def test_candidates_writes_four_and_updates_status(studio):
    designs, data = studio
    backend = FakeBackend()
    assert await ds.main(_args(studio, "candidates", "mama-sato"), backend=backend) == 0
    files = sorted((data / "mama-sato" / "candidates").glob("r1-c*-*.png"))
    assert [f.name.split("-")[1] for f in files] == ["c1", "c2", "c3", "c4"]
    d = load_design(designs / "mama-sato.toml")
    assert d.status == "candidates" and d.notes[-1].endswith("round 1: 4 candidates")
    assert len(backend.workflows) == 4
    await ds.main(_args(studio, "candidates", "mama-sato"), backend=backend)
    assert len(list((data / "mama-sato" / "candidates").glob("r2-c*-*.png"))) == 4


async def test_all_drafts_and_rerolls_selection(studio):
    designs, _ = studio
    backend = FakeBackend()
    await ds.main(_args(studio, "candidates", "--all-drafts"), backend=backend)
    assert len(backend.workflows) == 8
    await ds.main(_args(studio, "reroll", "izakaya", "warmer light"))
    backend.workflows.clear()
    await ds.main(_args(studio, "candidates", "--rerolls"), backend=backend)
    assert len(backend.workflows) == 4
    assert "reroll: warmer light" in load_design(designs / "izakaya.toml").notes[-2]


async def test_approve_sets_seed_from_candidate(studio):
    designs, data = studio
    await ds.main(_args(studio, "candidates", "mama-sato"), backend=FakeBackend())
    c3 = next((data / "mama-sato" / "candidates").glob("r1-c3-*.png"))
    seed = int(c3.stem.split("-")[2])
    assert await ds.main(_args(studio, "approve", "mama-sato", "3")) == 0
    d = load_design(designs / "mama-sato.toml")
    assert d.status == "approved" and d.seed == seed and "approved r1 #3" in d.notes[-1]


async def test_approve_unknown_candidate_fails(studio):
    assert await ds.main(_args(studio, "approve", "mama-sato", "2")) == 1


async def test_sheets_for_character_and_location(studio):
    designs, data = studio
    backend = FakeBackend()
    for slug in ("mama-sato", "izakaya"):
        await ds.main(_args(studio, "candidates", slug), backend=backend)
        await ds.main(_args(studio, "approve", slug, "1"))
    backend.workflows.clear()
    assert await ds.main(_args(studio, "sheets", "--approved-missing"), backend=backend) == 0
    assert sorted(p.name for p in (data / "mama-sato").glob("*.png")) == ["colorguide.png", "expressions.png", "portrait.png", "turnaround.png"]
    assert sorted(p.name for p in (data / "izakaya").glob("*.png")) == ["alternate.png", "establishing.png", "moodkeys.png", "props.png"]
    # turnaround + portrait + 6 expression panels + establishing + alternate + props + 3 mood renders; colorguide is built
    assert len(backend.workflows) == 14
    assert load_design(designs / "mama-sato.toml").palette
    backend.workflows.clear()
    await ds.main(_args(studio, "sheets", "--approved-missing"), backend=backend)
    assert backend.workflows == []


async def test_gallery_and_export(studio):
    designs, data = studio
    await ds.main(_args(studio, "candidates", "mama-sato"), backend=FakeBackend())
    await ds.main(_args(studio, "approve", "mama-sato", "1"))
    await ds.main(_args(studio, "sheets", "mama-sato"), backend=FakeBackend())
    await ds.main(_args(studio, "candidates", "izakaya"), backend=FakeBackend())
    assert await ds.main(_args(studio, "gallery")) == 0
    html = (data / "gallery" / "index.html").read_text()
    assert "Mama Sato" in html and "Izakaya" in html and "#4" in html
    assert (data / "gallery" / "img").is_dir()
    # Only undecided candidates can be picked, and the picker needs no claude.ai login.
    assert 'data-slug="izakaya" data-name="Izakaya" data-round="1" data-pick' in html
    assert 'data-slug="mama-sato" data-name="Mama Sato" data-round="1" data-pick' not in html
    assert "window.claude" not in html and 'const API = "api/picks"' in html
    status = json.loads((data / "gallery" / "status.json").read_text())
    assert status["needs_pick"] == {"izakaya": 1} and list(status["review"]) == ["mama-sato"]
    review = (data / "gallery" / "review" / "index.html").read_text()
    assert 'data-slug="mama-sato"' in review and 'data-slug="izakaya"' not in review
    assert "Approved design" in review and "Turnaround: now" in review and "before" not in review and "Not checked yet" in review
    # The old sheet and the checker's flags appear once they exist, flagged characters first.
    (data / "mama-sato" / "expressions-old.png").write_bytes((data / "mama-sato" / "expressions.png").read_bytes())
    (data / "qa").mkdir()
    (data / "qa" / "report.json").write_text(json.dumps({"mama-sato": {"flags": ["cigarette: shows in 2 of 6 panels"], "unchecked": ["x"]}}))
    await ds.main(_args(studio, "gallery"))
    review = (data / "gallery" / "review" / "index.html").read_text()
    assert "Expressions: before" in review and "cigarette: shows in 2 of 6 panels" in review and "Too small or specific to check: x" in review
    assert await ds.main(_args(studio, "export")) == 0
    zips = list((data / "exports").glob("nightwire-designs-*.zip"))
    names = zipfile.ZipFile(zips[0]).namelist()
    assert "mama-sato/design.toml" in names and "mama-sato/turnaround.png" in names
    assert not any(n.startswith("izakaya/") for n in names) and "index.html" in names


async def test_reapprove_clears_sheets_and_rerenders(studio):
    designs, data = studio
    backend = FakeBackend()
    await ds.main(_args(studio, "candidates", "mama-sato"), backend=backend)
    await ds.main(_args(studio, "approve", "mama-sato", "1"))
    await ds.main(_args(studio, "sheets", "mama-sato"), backend=backend)
    assert load_design(designs / "mama-sato.toml").palette
    await ds.main(_args(studio, "reroll", "mama-sato", "older"))
    assert load_design(designs / "mama-sato.toml").status == "candidates"
    await ds.main(_args(studio, "candidates", "mama-sato"), backend=backend)
    await ds.main(_args(studio, "approve", "mama-sato", "2"))
    d = load_design(designs / "mama-sato.toml")
    assert d.palette == [] and not list((data / "mama-sato").glob("*.png"))
    backend.workflows.clear()
    await ds.main(_args(studio, "sheets", "--approved-missing"), backend=backend)
    assert len(backend.workflows) == 8  # the colour guide is built from the turnaround
    assert load_design(designs / "mama-sato.toml").palette


async def test_gpu_etiquette_scheme_and_all_models(monkeypatch):
    calls = []

    class Resp:
        def read(self):
            return b'{"models": [{"name": "a:1"}, {"name": "b:2"}]}'

    def fake(req, timeout=None):
        calls.append((req.full_url, req.data))
        return Resp()

    monkeypatch.setenv("OLLAMA_HOST", "10.0.0.5:11434")
    monkeypatch.setattr(ds.urllib.request, "urlopen", fake)
    ds._gpu_etiquette("http://c:8188", before=True)
    assert all(u.startswith("http://10.0.0.5:11434/") for u, _ in calls)
    unloads = [json.loads(b) for u, b in calls if u.endswith("/api/generate")]
    assert [x["model"] for x in unloads] == ["a:1", "b:2"] and all(x["keep_alive"] == 0 for x in unloads)


class FailingBackend(FakeBackend):
    def __init__(self, fail_marker):
        super().__init__(); self.fail_marker = fail_marker; self.current = None

    async def run_workflow(self, workflow):
        if self.fail_marker in json.dumps(workflow):
            raise RuntimeError("boom")
        return await super().run_workflow(workflow)


async def test_candidates_continue_after_failure(studio):
    designs, data = studio
    rc = await ds.main(_args(studio, "candidates", "mama-sato", "izakaya"), backend=FailingBackend("lantern"))
    assert rc == 1
    assert len(list((data / "mama-sato" / "candidates").glob("*.png"))) == 4
    assert load_design(designs / "mama-sato.toml").status == "candidates"


async def test_sheets_continue_after_failure(studio):
    designs, data = studio
    for slug in ("mama-sato", "izakaya"):
        await ds.main(_args(studio, "candidates", slug), backend=FakeBackend())
        await ds.main(_args(studio, "approve", slug, "1"))
    rc = await ds.main(_args(studio, "sheets", "izakaya", "mama-sato"), backend=FailingBackend("lantern"))
    assert rc == 1
    assert load_design(designs / "mama-sato.toml").palette


async def test_batch_reloads_design_from_disk(studio):
    designs, _ = studio

    class EditingBackend(FakeBackend):
        async def run_workflow(self, workflow):
            if not self.workflows:  # first render of the batch: hand-edit the second design
                d = load_design(designs / "izakaya.toml"); d.tags = "izakaya, edited-tag"
                save_design(d, designs / "izakaya.toml")
            return await super().run_workflow(workflow)

    await ds.main(_args(studio, "candidates", "mama-sato", "izakaya"), backend=EditingBackend())
    d = load_design(designs / "izakaya.toml")
    assert d.tags == "izakaya, edited-tag" and d.status == "candidates"


async def test_gallery_publishes_a_preview_and_a_full_size_copy(studio):
    _, data = studio
    await ds.main(_args(studio, "candidates", "mama-sato"), backend=FakeBackend())
    await ds.main(_args(studio, "approve", "mama-sato", "1"))
    await ds.main(_args(studio, "sheets", "mama-sato"), backend=FakeBackend())
    await ds.main(_args(studio, "gallery"))
    img = data / "gallery" / "img" / "mama-sato"
    assert (img / "turnaround.jpg").exists() and (img / "turnaround-full.jpg").exists()
    assert "turnaround-full.jpg" in (data / "gallery" / "review" / "index.html").read_text()
    assert 'data-full="img/mama-sato/turnaround-full.jpg"' in (data / "gallery" / "index.html").read_text()


async def test_gallery_writes_rounds_and_approve_uses_them(studio):
    designs, data = studio
    backend = FakeBackend()
    await ds.main(_args(studio, "candidates", "mama-sato"), backend=backend)
    await ds.main(_args(studio, "gallery"))
    assert json.loads((data / "gallery" / "rounds.json").read_text()) == {"mama-sato": 1}
    await ds.main(_args(studio, "candidates", "mama-sato"), backend=backend)  # round 2, unseen by owner
    assert await ds.main(_args(studio, "approve", "mama-sato", "3")) == 0
    assert "approved r1 #3" in load_design(designs / "mama-sato.toml").notes[-1]
    assert await ds.main(_args(studio, "approve", "mama-sato", "2", "--round", "2")) == 0
    assert "approved r2 #2" in load_design(designs / "mama-sato.toml").notes[-1]


async def test_approve_without_rounds_json_uses_latest(studio):
    designs, _ = studio
    backend = FakeBackend()
    await ds.main(_args(studio, "candidates", "mama-sato"), backend=backend)
    await ds.main(_args(studio, "candidates", "mama-sato"), backend=backend)
    assert await ds.main(_args(studio, "approve", "mama-sato", "1")) == 0
    assert "approved r2 #1" in load_design(designs / "mama-sato.toml").notes[-1]


def test_modules_import_without_pillow():
    import subprocess, sys
    r = subprocess.run([sys.executable, "-c", "import sys; sys.modules['PIL']=None; "
                        "import narrator.design_sheets, tools.design_studio"], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


async def test_only_redoes_one_sheet_and_keeps_the_others(studio):
    designs, data = studio
    backend = FakeBackend()
    await ds.main(_args(studio, "candidates", "mama-sato"), backend=backend)
    await ds.main(_args(studio, "approve", "mama-sato", "1"))
    await ds.main(_args(studio, "sheets", "mama-sato"), backend=backend)
    before = (data / "mama-sato" / "turnaround.png").stat().st_mtime_ns
    backend.workflows.clear()
    assert await ds.main(_args(studio, "sheets", "mama-sato", "--only", "expressions"), backend=backend) == 0
    assert len(backend.workflows) == 6
    assert (data / "mama-sato" / "turnaround.png").stat().st_mtime_ns == before


async def test_sheets_seed_overrides_one_render_without_saving(studio):
    designs, data = studio
    backend = FakeBackend()
    await ds.main(_args(studio, "candidates", "mama-sato"), backend=backend)
    await ds.main(_args(studio, "approve", "mama-sato", "1"))
    saved = load_design(designs / "mama-sato.toml").seed
    backend.workflows.clear()
    assert await ds.main(_args(studio, "sheets", "mama-sato", "--only", "portrait", "--seed", "777"), backend=backend) == 0
    assert any(n["inputs"].get("seed") == 777 for wf in backend.workflows for n in wf.values())
    assert load_design(designs / "mama-sato.toml").seed == saved


async def test_gallery_shows_a_characters_city_scene(studio):
    designs, data = studio
    backend = FakeBackend()
    await ds.main(_args(studio, "candidates", "mama-sato"), backend=backend)
    await ds.main(_args(studio, "approve", "mama-sato", "1"))
    await ds.main(_args(studio, "sheets", "mama-sato"), backend=backend)
    (data / "scenes").mkdir()
    (data / "scenes" / "mama-sato--city.png").write_bytes((data / "mama-sato" / "portrait.png").read_bytes())
    assert await ds.main(_args(studio, "gallery")) == 0
    assert "in the city" in (data / "gallery" / "index.html").read_text()
    assert (data / "gallery" / "img" / "mama-sato" / "city.jpg").exists()


async def test_gallery_and_review_show_a_hand_made_props_sheet(studio):
    designs, data = studio
    backend = FakeBackend()
    await ds.main(_args(studio, "candidates", "mama-sato"), backend=backend)
    await ds.main(_args(studio, "approve", "mama-sato", "1"))
    await ds.main(_args(studio, "sheets", "mama-sato"), backend=backend)
    (data / "mama-sato" / "props.png").write_bytes((data / "mama-sato" / "portrait.png").read_bytes())
    assert await ds.main(_args(studio, "gallery")) == 0
    assert (data / "gallery" / "img" / "mama-sato" / "props.jpg").exists()
    assert "Hands and props: now" in (data / "gallery" / "review" / "index.html").read_text()


async def _warded_studio(studio):
    from narrator.designs import WardrobeState
    designs, data = studio
    backend = FakeBackend()
    await ds.main(_args(studio, "candidates", "mama-sato"), backend=backend)
    await ds.main(_args(studio, "approve", "mama-sato", "1"))
    d = load_design(designs / "mama-sato.toml")
    d.identity = ["mole under eye"]
    d.appearance = "grey hair, hair bun"
    d.wardrobe = {"work": WardrobeState(text="shop", tags="kimono", props=["ladle"]), "rest": WardrobeState(text="home", tags="yukata")}
    save_design(d, designs / "mama-sato.toml")
    return designs, data, backend


async def test_state_sheets_go_to_wardrobe_folder_never_the_originals(studio):
    designs, data, backend = await _warded_studio(studio)
    await ds.main(_args(studio, "sheets", "mama-sato"), backend=backend)
    orig = {p.name: p.read_bytes() for p in (data / "mama-sato").glob("*.png")}
    backend.workflows.clear()
    assert await ds.main(_args(studio, "sheets", "mama-sato", "--state", "work", "--redo", "--force"), backend=backend) == 0
    out = data / "mama-sato" / "wardrobe" / "work"
    assert sorted(p.name for p in out.glob("*.png")) == ["colorguide.png", "expressions.png", "headangles.png", "portrait.png", "props.png", "turnaround.png", "views.png"]
    assert {p.name: p.read_bytes() for p in (data / "mama-sato").glob("*.png")} == orig
    # turnaround, portrait, expressions (6 edits of the front head, the neutral panel included), props, head angles, views,
    # then the house line on the six expression panels
    assert len(backend.workflows) == 1 + 1 + 6 + 1 + 5 + 2 + 6
    edits = [wf for wf in backend.workflows if any(n["class_type"] == "TextEncodeQwenImageEditPlus" for n in wf.values())]
    assert len(edits) == 6 and backend.workflows[-12:-6] == edits  # together, so the edit model loads once
    assert sorted(p.name for p in (out / "headangles").glob("*.png")) == ["from-above.png", "from-below.png", "front.png", "profile.png", "three-quarter.png"]
    backend.workflows.clear()
    await ds.main(_args(studio, "sheets", "mama-sato", "--state", "work", "--force"), backend=backend)
    assert backend.workflows == []  # skips existing without --redo


async def test_state_all_and_unknown_state(studio):
    designs, data, backend = await _warded_studio(studio)
    assert await ds.main(_args(studio, "sheets", "mama-sato", "--state", "all", "--force"), backend=backend) == 0
    assert (data / "mama-sato" / "wardrobe" / "rest" / "turnaround.png").exists()
    assert (data / "mama-sato" / "wardrobe" / "work" / "props.png").exists()
    assert not (data / "mama-sato" / "turnaround.png").exists()
    assert await ds.main(_args(studio, "sheets", "mama-sato", "--state", "nope", "--force"), backend=backend) == 1


async def test_one_failing_state_does_not_stop_the_others(studio):
    designs, data, backend = await _warded_studio(studio)
    real = backend.run_workflow
    async def flaky(wf):
        if "kimono" in str(wf):
            raise RuntimeError("boom")
        return await real(wf)
    backend.run_workflow = flaky
    assert await ds.main(_args(studio, "sheets", "mama-sato", "--state", "all", "--force"), backend=backend) == 1
    assert (data / "mama-sato" / "wardrobe" / "rest" / "colorguide.png").exists()


async def test_state_render_needs_keep_on_current_bible(studio, monkeypatch, capsys):
    from tools.review import producers
    designs, data, backend = await _warded_studio(studio)
    bid = producers.bible_id(load_design(designs / "mama-sato.toml"), "mama-sato")
    backend.workflows.clear()
    monkeypatch.setattr("tools.shorts.__main__._images_api", lambda: None)
    assert await ds.main(_args(studio, "sheets", "mama-sato", "--state", "work"), backend=backend) == 1
    assert "review store" in capsys.readouterr().err and backend.workflows == []
    monkeypatch.setattr("tools.shorts.__main__._images_api", lambda: {"bible--mama-sato--0000000000": {"verdict": "keep"}, bid: {"verdict": "fix"}})
    assert await ds.main(_args(studio, "sheets", "mama-sato", "--state", "work"), backend=backend) == 1
    assert "bible" in capsys.readouterr().err and backend.workflows == []
    stale = {"character--mama-sato--0000000000--0123456789": {"verdict": "keep"}}  # a keep on a card of older bible text
    monkeypatch.setattr("tools.shorts.__main__._images_api", lambda: stale)
    assert await ds.main(_args(studio, "sheets", "mama-sato", "--state", "work"), backend=backend) == 1
    assert "character card" in capsys.readouterr().err and backend.workflows == []
    card = f"character--mama-sato--{bid.rsplit('--', 1)[1]}--0123456789"  # one character card approves its bible text too
    monkeypatch.setattr("tools.shorts.__main__._images_api", lambda: {card: {"verdict": "keep"}})
    assert await ds.main(_args(studio, "sheets", "mama-sato", "--state", "work"), backend=backend) == 0
    monkeypatch.setattr("tools.shorts.__main__._images_api", lambda: None)
    assert await ds.main(_args(studio, "sheets", "mama-sato", "--state", "rest", "--force"), backend=backend) == 0


async def test_bible_draft_writes_markdown(studio):
    designs, data, backend = await _warded_studio(studio)
    assert await ds.main(_args(studio, "bible-draft", "mama-sato")) == 0
    text = (data / "bibles" / "mama-sato.md").read_text()
    assert "grey hair" in text and "ladle" in text and "work" in text


async def test_style_ref_draws_every_rendered_state_sheet_in_its_style_but_props(studio, tmp_path):
    designs, data, backend = await _warded_studio(studio)
    ref = tmp_path / "kaede.png"; ref.write_bytes(_png())
    backend.workflows.clear()
    assert await ds.main(_args(studio, "sheets", "mama-sato", "--state", "work", "--redo", "--force",
                               "--style-ref", str(ref), "--style-weight", "0.4"), backend=backend) == 0
    styled = [wf for wf in backend.workflows if "63" in wf]
    assert len(styled) == len(backend.workflows) - 1 - 6  # all but props and the six expression edits (they copy the portrait's style)
    assert {wf["63"]["inputs"]["weight"] for wf in styled} == {0.4}
    assert styled[0]["62"]["inputs"]["image"] == "style-kaede.png"


async def test_state_sheets_use_the_house_style_by_default_and_weight_zero_turns_it_off(studio):
    designs, data, backend = await _warded_studio(studio)
    backend.workflows.clear()
    await ds.main(_args(studio, "sheets", "mama-sato", "--state", "work", "--redo", "--force", "--only", "headangles"), backend=backend)
    assert all(wf["62"]["inputs"]["image"] == "style-house_style.png" for wf in backend.workflows)
    backend.workflows.clear()
    await ds.main(_args(studio, "sheets", "mama-sato", "--state", "work", "--redo", "--force", "--only", "headangles",
                        "--style-weight", "0"), backend=backend)
    assert not any("63" in wf for wf in backend.workflows)


async def test_a_portrait_reference_replaces_the_kept_still_for_the_kept_look(studio, tmp_path):
    designs, data, backend = await _warded_studio(studio)
    ref = tmp_path / "mei.png"; ref.write_bytes(_png())
    backend.workflows.clear()
    assert await ds.main(_args(studio, "sheets", "mama-sato", "--state", "work", "--redo", "--force", "--only", "portrait",
                               "--look", "kept", "--portrait-ref", str(ref)), backend=backend) == 0
    assert backend.workflows[0]["62"]["inputs"]["image"] == "portrait-ref-mei.png"


async def test_redo_keeps_the_sheet_it_replaces_in_before(studio):
    """Spec 2026-12-03-review-redo-loop: the review card shows the old sheet beside the redraw."""
    designs, data, backend = await _warded_studio(studio)
    await ds.main(_args(studio, "sheets", "mama-sato", "--state", "work", "--force", "--only", "turnaround"), backend=backend)
    out = data / "mama-sato" / "wardrobe" / "work"
    old = (out / "turnaround.png").read_bytes()
    assert not (out / "before").exists()  # a first render replaces nothing
    await ds.main(_args(studio, "sheets", "mama-sato", "--state", "work", "--redo", "--force", "--only", "turnaround"), backend=backend)
    assert (out / "before" / "turnaround.png").read_bytes() == old


async def test_before_copy_is_dated_now_so_the_review_page_refreshes_it(studio):
    """Review 2026-12-03: copy2 kept the old date, so web_copy (newer-source rule) kept showing the first 'before'."""
    import os
    designs, data, backend = await _warded_studio(studio)
    await ds.main(_args(studio, "sheets", "mama-sato", "--state", "work", "--force", "--only", "turnaround"), backend=backend)
    out = data / "mama-sato" / "wardrobe" / "work"
    os.utime(out / "turnaround.png", (1e9, 1e9))  # an old sheet
    await ds.main(_args(studio, "sheets", "mama-sato", "--state", "work", "--redo", "--force", "--only", "turnaround"), backend=backend)
    assert (out / "before" / "turnaround.png").stat().st_mtime > 1e9 + 1


async def test_edited_heads_and_expressions_get_the_house_line_pass_after_the_edits(studio):
    """Owner kept 2026-12-06 (card house-line-pass-mama-sato-offduty-heads): edit-model panels get the turnaround's light
    house-line refine, at 0.25 so the face stays; after every edit, so the edit model loads once."""
    designs, data, backend = await _warded_studio(studio)
    await ds.main(_args(studio, "sheets", "mama-sato", "--state", "work", "--force", "--only", "headangles"), backend=backend)
    out = data / "mama-sato" / "wardrobe" / "work"
    front = (out / "headangles" / "front.png").read_bytes()
    backend.workflows.clear()
    await ds.main(_args(studio, "sheets", "mama-sato", "--state", "work", "--redo", "--force", "--only", "headangles"), backend=backend)
    lined = [wf for wf in backend.workflows if "70" in wf]
    assert len(lined) == 5 and backend.workflows[-5:] == lined
    assert {wf["34"]["inputs"]["denoise"] for wf in lined} == {0.25}
    assert "front view" in lined[0]["6"]["inputs"]["text"] and "from side" in lined[2]["6"]["inputs"]["text"]
    assert (out / "headangles" / "front.png").read_bytes() == front  # the kept source stays as kept
    backend.workflows.clear()
    await ds.main(_args(studio, "sheets", "mama-sato", "--state", "work", "--redo", "--force", "--only", "expressions"), backend=backend)
    assert len(backend.workflows) == 6 + 6 and all("70" in wf for wf in backend.workflows[-6:])
    backend.workflows.clear()
    await ds.main(_args(studio, "sheets", "mama-sato", "--state", "work", "--redo", "--force", "--only", "headangles",
                        "--no-house-line"), backend=backend)
    assert backend.workflows and not any("70" in wf for wf in backend.workflows)


async def test_the_from_below_head_is_put_on_its_own_ground_colour(studio, monkeypatch):
    """A faint tiled ceiling passed plain_ground on Old Hara's from-below heads (2026-12-06): that head is always
    flattened onto the grey of its own top corners, so a ceiling that slips through is painted out."""
    designs, data, backend = await _warded_studio(studio)
    calls = []
    monkeypatch.setattr(ds, "flatten_background", lambda png, grey=128: calls.append(grey) or png)
    monkeypatch.setattr(ds, "corner_grey", lambda png: 211)
    await ds.main(_args(studio, "sheets", "mama-sato", "--state", "work", "--force", "--only", "headangles"), backend=backend)
    calls.clear()
    await ds.main(_args(studio, "sheets", "mama-sato", "--state", "work", "--redo", "--force", "--only", "headangles",
                        "--no-house-line"), backend=backend)
    assert calls == [211]  # only the from-below head, on its corner grey


async def test_a_from_below_head_the_segmenter_cannot_find_is_kept_as_drawn(studio, monkeypatch):
    designs, data, backend = await _warded_studio(studio)
    def no_figure(png, grey=128):
        raise ValueError("no figure found to keep; refusing to write a blank sheet")
    await ds.main(_args(studio, "sheets", "mama-sato", "--state", "work", "--force", "--only", "headangles"), backend=backend)
    monkeypatch.setattr(ds, "flatten_background", no_figure)
    await ds.main(_args(studio, "sheets", "mama-sato", "--state", "work", "--redo", "--force", "--only", "headangles",
                        "--no-house-line"), backend=backend)
    assert (data / "mama-sato" / "wardrobe" / "work" / "headangles" / "from-below.png").exists()


async def test_every_expression_panel_is_an_edit_neutral_included(tmp_path):
    """Owner 2026-12-22 (Hachi): a Neutral kept as the untouched face looked drawn by another hand than its edited
    siblings, so all panels, Neutral first, go through the same edit."""
    from narrator.design_sheets import expressions_for
    d = Design(name="Mama Sato", kind="character", source="npc:Mama Sato", presentation="feminine", tags="grey hair")
    face = tmp_path / "face.png"; face.write_bytes(_png())
    b = FakeBackend()
    panels = await ds._expressions_from_face(d, "signature", face, 7, b)
    assert [p[0] for p in panels] == [label for label, _ in expressions_for(d)]
    assert len(b.workflows) == len(panels)
    assert "calm and expressionless" in json.dumps(b.workflows[0])
