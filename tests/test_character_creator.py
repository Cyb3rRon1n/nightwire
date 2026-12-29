import base64
import datetime as dt
import email
import http.client
import http.server
import io
import json
import os
import re
import threading
import urllib.error

import pytest

from narrator import designs as design_records
from narrator.design_sheets import EXPRESSION_SIZE
from narrator.designs import load_designs
from narrator.face_import import ADULT_NEGATIVE, EDIT_FACE, EDIT_W, LIKENESS
from tools import character_creator as cc
from tools import design_studio
from tools.image_studio import BadRequest, Busy, Comfy, Studio

GOOD = {"name": "Vex", "presentation": "feminine", "hair": "silver hair", "signature": "katana"}


class FakeComfy:
    def __init__(self):
        self.submitted, self.others_running, self.current, self.done, self.uploads = [], False, None, {}, {}
        self.freed = self.ollama_freed = 0
        self.down = self.refuse = False
        self.image_error = self.submit_error = None
        self.cancelled, self.interrupted, self.pending = [], [], False
        self.forgotten, self.forget_error = [], None

    def queue(self):
        if self.down:
            raise urllib.error.URLError("down")
        running = (["someone-else"] if self.others_running else []) + ([self.current] if self.current else [])
        if self.pending:
            return {"queue_running": [], "queue_pending": [[0, c] for c in running]}
        return {"queue_running": [[0, c] for c in running], "queue_pending": []}

    def submit(self, wf):
        if self.refuse:
            raise urllib.error.HTTPError("http://comfy/prompt", 400, "bad workflow", None, None)
        if self.submit_error:
            raise self.submit_error
        self.submitted.append(wf)
        self.current = f"c{len(self.submitted)}"
        return self.current

    def history(self, cid):
        return self.done.get(cid)

    def image(self, ref):
        if self.image_error:
            raise self.image_error
        return b"PNG:" + ref["filename"].encode()

    def forget(self, cid):
        if self.forget_error:
            raise self.forget_error
        self.forgotten.append(cid)

    def upload(self, name, data, subfolder="character_creator"):
        self.uploads[name] = data
        return f"{subfolder}/{name}"

    def free_ollama(self):
        self.ollama_freed += 1

    def free_comfy(self):
        self.freed += 1

    def cancel(self, cid):
        self.cancelled.append(cid)

    def interrupt(self, cid):
        self.interrupted.append(cid)

    def finish(self):
        node = next(k for k, n in self.submitted[int(self.current[1:]) - 1].items() if n["class_type"] == "SaveImage")
        self.done[self.current] = {"status": {"completed": True, "status_str": "success"},
                                   "outputs": {node: {"images": [{"filename": f"{self.current}.png", "subfolder": "character_creator", "type": "output"}]}}}
        self.current = None

    def fail(self):
        self.done[self.current] = {"status": {"completed": False, "status_str": "error"}, "outputs": {}}
        self.current = None

    def lose(self):
        self.current = None


@pytest.fixture(autouse=True)
def no_quiet_wait(monkeypatch):
    # The real wait has its own tests below. Everywhere else a tick acts at once.
    monkeypatch.setattr(cc, "QUIET_CHECKS", 1)
    monkeypatch.setattr(cc, "QUIET_SECONDS", 0)


@pytest.fixture
def comfy():
    return FakeComfy()


@pytest.fixture
def creator(tmp_path, comfy):
    return cc.Creator(tmp_path, comfy)


def render(creator, comfy):
    for _ in range(50):
        creator.tick()
        if not comfy.current:
            return
        comfy.finish()
    raise AssertionError("the queue never emptied")


def with_round(creator, comfy, **answers):
    cid = creator.create("player", {**GOOD, **answers}, by_owner=False)["id"]
    creator.generate(cid)
    render(creator, comfy)
    return cid


def classes(wf):
    return {n["class_type"] for n in wf.values()}


def text(wf, node="6"):
    return wf[node]["inputs"]["text"]


def http_error(code):
    return urllib.error.HTTPError("http://comfy/x", code, "no", None, None)


def in_line(creator, comfy):
    cid = creator.create("player", GOOD, by_owner=False)["id"]
    creator.generate(cid)
    return cid


def test_lost_renders_count_as_attempts_and_the_third_fails_the_batch(creator, comfy):
    cid, other = in_line(creator, comfy), in_line(creator, comfy)
    for _ in range(3):
        creator.tick()
        assert comfy.current
        comfy.lose()
    creator.tick()
    got = creator.get(cid)["queue"]
    assert got["position"] is None and "3" in got["error"]
    assert len(comfy.submitted) == 3 + 1   # three tries, then the next batch in line got its turn
    assert creator.get(other)["queue"]["position"] == 1


def test_retry_gives_a_failed_batch_fresh_attempts(creator, comfy):
    cid = in_line(creator, comfy)
    for _ in range(3):
        creator.tick()
        comfy.lose()
    creator.tick()
    assert creator.get(cid)["queue"]["error"]
    creator.retry(cid)
    render(creator, comfy)
    assert len(creator.get(cid)["rounds"]) == 1


def test_attempts_are_per_item_and_survive_a_restart(tmp_path, comfy):
    first = cc.Creator(tmp_path, comfy)
    cid = in_line(first, comfy)
    for _ in range(2):
        first.tick()
        comfy.lose()
    again = cc.Creator(tmp_path, comfy)
    again.tick()
    comfy.lose()
    again.tick()
    assert again.get(cid)["queue"]["error"]
    # A batch whose items each take a few tries still finishes.
    fresh = in_line(again, comfy)
    for _ in range(4):
        again.tick()
        comfy.lose()
        again.tick()
        comfy.finish()
    render(again, comfy)
    assert len(again.get(fresh)["rounds"]) == 1


def test_a_4xx_from_view_fails_the_batch_at_once_and_frees_the_queue(creator, comfy):
    cid, other = in_line(creator, comfy), in_line(creator, comfy)
    comfy.image_error = http_error(404)
    creator.tick()
    comfy.finish()
    creator.tick()
    assert "404" in creator.get(cid)["queue"]["error"]
    comfy.image_error = None
    creator.tick()
    render(creator, comfy)
    assert len(creator.get(other)["rounds"]) == 1
    creator.retry(cid)   # still retryable: the render is simply done again
    render(creator, comfy)
    assert len(creator.get(cid)["rounds"]) == 1


def test_a_500_from_view_is_retried_then_fails_the_batch(creator, comfy):
    cid = in_line(creator, comfy)
    creator.tick()
    comfy.finish()
    comfy.image_error = http_error(500)
    with pytest.raises(OSError):
        creator.tick()
    assert creator.get(cid)["queue"]["error"] == ""
    creator.tick()   # the third attempt on this item: one render, two fetches
    assert creator.get(cid)["queue"]["error"]


def test_a_500_from_submit_is_retried_then_fails_the_batch(creator, comfy):
    cid, other = in_line(creator, comfy), in_line(creator, comfy)
    comfy.submit_error = http_error(500)
    for _ in range(2):
        with pytest.raises(OSError):
            creator.tick()
    assert creator.get(cid)["queue"]["error"] == ""
    creator.tick()
    assert creator.get(cid)["queue"]["error"] and creator.get(other)["queue"]["position"] == 1


@pytest.mark.parametrize("damage", ["{broken", '"not a record"', '{"id": "x"}'])
def test_an_unreadable_record_fails_its_batch_and_the_queue_moves_on(creator, comfy, damage):
    cid, other = in_line(creator, comfy), in_line(creator, comfy)
    path = creator.root / "characters" / cid / "character.json"
    for _ in range(3):
        creator.tick()
        comfy.finish()
    creator.tick()
    path.write_text(damage)
    comfy.finish()
    creator.tick()
    jobs = {j["character"]: j for j in creator._jobs()}
    assert jobs[cid]["status"] == "failed" and "record" in jobs[cid]["error"]
    render(creator, comfy)
    assert len(creator.get(other)["rounds"]) == 1
    assert path.read_text() == damage   # never overwritten


def test_retry_after_a_bad_record_finishes_without_rendering_again(creator, comfy):
    cid = in_line(creator, comfy)
    path = creator.root / "characters" / cid / "character.json"
    good = path.read_text()
    for _ in range(3):
        creator.tick()
        comfy.finish()
    creator.tick()
    path.write_text("{broken")
    comfy.finish()
    creator.tick()
    path.write_text(good)
    before = len(comfy.submitted)
    creator.retry(cid)
    creator.tick()
    assert len(comfy.submitted) == before and len(creator.get(cid)["rounds"]) == 1 and creator.get(cid)["queue"] is None


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


@pytest.fixture
def waiting(tmp_path, comfy, monkeypatch):
    monkeypatch.setattr(cc, "QUIET_CHECKS", 3)
    monkeypatch.setattr(cc, "QUIET_SECONDS", 6)
    clock = Clock()
    return cc.Creator(tmp_path, comfy, clock=clock), clock


def test_the_quiet_wait_needs_three_checks_and_six_seconds(waiting, comfy):
    creator, clock = waiting
    in_line(creator, comfy)
    for t in (0, 2, 4):
        clock.t = t
        creator.tick()
        assert comfy.submitted == []   # three checks, but only four seconds
    clock.t = 6
    creator.tick()
    assert len(comfy.submitted) == 1


def test_the_quiet_wait_needs_three_checks_however_long_it_took(waiting, comfy):
    creator, clock = waiting
    in_line(creator, comfy)
    for t, submitted in ((0, 0), (100, 0), (200, 1)):
        clock.t = t
        creator.tick()
        assert len(comfy.submitted) == submitted


def test_a_gap_in_the_owners_batch_doesnt_let_a_render_in(waiting, comfy):
    creator, clock = waiting
    in_line(creator, comfy)
    for t, busy in ((0, False), (2, False), (4, True), (6, False), (8, False), (10, True), (12, False), (14, False)):
        clock.t = t
        comfy.others_running = busy
        creator.tick()
        assert comfy.submitted == [], t
    clock.t = 18
    creator.tick()
    assert len(comfy.submitted) == 1


def test_the_quiet_wait_applies_between_our_own_images(waiting, comfy):
    creator, clock = waiting
    in_line(creator, comfy)
    for t in (0, 2, 4, 6):
        clock.t = t
        creator.tick()
    comfy.finish()
    for t in (8, 10, 12):
        clock.t = t
        creator.tick()
        assert len(comfy.submitted) == 1
    clock.t = 14
    creator.tick()
    assert len(comfy.submitted) == 2


def test_the_gpu_is_only_handed_back_after_the_quiet_wait(waiting, comfy):
    creator, clock = waiting
    cid = in_line(creator, comfy)
    for t in range(0, 200, 2):
        clock.t = t
        creator.tick()
        if comfy.current:
            comfy.finish()
        if len(creator.get(cid)["rounds"]) == 1:
            break
    assert comfy.freed == 0
    comfy.others_running = True   # the owner's next image arrives during the wait
    for _ in range(5):
        clock.t += 2
        creator.tick()
    comfy.others_running = False
    assert comfy.freed == 0
    for elapsed, freed in ((0, 0), (2, 0), (4, 0), (6, 1), (8, 1)):
        clock.t += 2
        creator.tick()
        assert comfy.freed == freed, elapsed


def test_free_ollama_runs_once_per_batch_not_per_image(creator, comfy):
    cid = with_round(creator, comfy)
    assert comfy.ollama_freed == 1 and len(comfy.submitted) == 4
    creator.generate(cid)
    render(creator, comfy)
    assert comfy.ollama_freed == 2


def test_generate_queues_four_and_tick_renders_one_at_a_time(creator, comfy):
    cid = creator.create("player", GOOD, by_owner=False)["id"]
    creator.generate(cid)
    assert comfy.submitted == [] and creator.get(cid)["rounds"] == []
    creator.tick()
    assert len(comfy.submitted) == 1 and comfy.ollama_freed == 1
    creator.tick()   # still rendering: nothing new
    assert len(comfy.submitted) == 1
    for done in range(1, 4):
        comfy.finish()
        creator.tick()
        assert len(comfy.submitted) == done + 1
    assert creator.get(cid)["rounds"] == []   # a round appears once it's complete
    comfy.finish()
    creator.tick()
    got = creator.get(cid)
    assert got["queue"] is None and len(got["rounds"]) == 1 and got["rounds"][0]["type"] == "reroll"
    images = got["rounds"][0]["images"]
    assert len(images) == 4 and all(cc.NAME.fullmatch(i) for i in images)
    assert creator.image_path(cid, images[0]).read_bytes() == b"PNG:c1.png"
    assert len({wf["3"]["inputs"]["seed"] for wf in comfy.submitted}) == 4
    assert all("katana" in text(wf) and "silver hair" in text(wf) and "nude" in text(wf, "7") for wf in comfy.submitted)


def test_tick_waits_while_someone_elses_job_is_in_comfyui(creator, comfy):
    comfy.others_running = True
    cid = creator.create("player", GOOD, by_owner=False)["id"]
    creator.generate(cid)
    creator.tick()
    assert comfy.submitted == [] and creator.get(cid)["queue"]["position"] == 1
    comfy.others_running = False
    creator.tick()
    assert len(comfy.submitted) == 1


def test_tick_waits_between_items_if_someone_else_got_in(creator, comfy):
    cid = creator.create("player", GOOD, by_owner=False)["id"]
    creator.generate(cid)
    creator.tick()
    comfy.finish()
    comfy.others_running = True
    creator.tick()
    assert len(comfy.submitted) == 1
    assert (creator.root / "characters" / cid / "candidates").is_dir()


def test_one_batch_per_character_and_twelve_overall(creator, comfy):
    ids = [creator.create("player", GOOD, by_owner=False)["id"] for _ in range(13)]
    creator.generate(ids[0])
    with pytest.raises(Busy):
        creator.generate(ids[0])
    for cid in ids[1:12]:
        creator.generate(cid)
    assert [creator.get(c)["queue"]["position"] for c in ids[:3]] == [1, 2, 3]
    with pytest.raises(Busy, match="12"):
        creator.generate(ids[12])
    creator.tick()
    comfy.fail()
    creator.tick()   # a failed batch isn't waiting, so it frees a place
    creator.generate(ids[12])


def test_failed_render_marks_batch_failed_keeps_old_rounds_and_retry_works(creator, comfy):
    cid = with_round(creator, comfy)
    first = creator.get(cid)["rounds"]
    other = creator.create("player", GOOD, by_owner=False)["id"]
    creator.generate(cid)
    creator.generate(other)
    creator.tick()
    comfy.finish()
    creator.tick()
    comfy.fail()
    creator.tick()
    got = creator.get(cid)
    assert got["rounds"] == first and "error" in got["queue"]["error"] and got["queue"]["position"] is None
    assert len(comfy.submitted) == 4 + 2 + 1   # the failed batch doesn't hold up the next one
    render(creator, comfy)
    assert len(creator.get(other)["rounds"]) == 1
    before = len(comfy.submitted)
    creator.retry(cid)
    assert creator.get(cid)["queue"]["error"] == ""
    render(creator, comfy)
    got = creator.get(cid)
    assert len(got["rounds"]) == 2 and got["queue"] is None
    assert len(comfy.submitted) == before + 3   # the finished candidate isn't rendered again
    assert all(creator.image_path(cid, i).exists() for i in got["rounds"][1]["images"])
    with pytest.raises(BadRequest):
        creator.retry(cid)


def test_new_batch_replaces_a_failed_one(creator, comfy):
    cid = creator.create("player", GOOD, by_owner=False)["id"]
    creator.generate(cid)
    creator.tick()
    comfy.fail()
    creator.tick()
    creator.generate(cid)
    assert creator.get(cid)["queue"]["error"] == ""
    render(creator, comfy)
    assert len(creator.get(cid)["rounds"]) == 1 and creator.get(cid)["queue"] is None


def test_finished_without_an_image_fails_the_batch(creator, comfy):
    cid = creator.create("player", GOOD, by_owner=False)["id"]
    creator.generate(cid)
    creator.tick()
    comfy.done["c1"] = {"status": {"completed": True}, "outputs": {}}
    comfy.current = None
    creator.tick()
    assert "without an image" in creator.get(cid)["queue"]["error"]


def test_a_workflow_comfyui_refuses_fails_instead_of_blocking_everyone(creator, comfy):
    cid = creator.create("player", GOOD, by_owner=False)["id"]
    other = creator.create("player", GOOD, by_owner=False)["id"]
    creator.generate(cid)
    creator.generate(other)
    comfy.refuse = True
    creator.tick()
    assert creator.get(cid)["queue"]["error"] and creator.get(other)["queue"]["position"] == 1
    comfy.refuse = False
    creator.tick()
    assert len(comfy.submitted) == 1


def test_comfyui_down_leaves_jobs_waiting(creator, comfy):
    cid = creator.create("player", GOOD, by_owner=False)["id"]
    creator.generate(cid)
    comfy.down = True
    with pytest.raises(OSError):
        creator.tick()
    assert creator.get(cid)["queue"] == {"position": 1, "label": "candidates", "error": ""}
    comfy.down = False
    render(creator, comfy)
    assert len(creator.get(cid)["rounds"]) == 1


def test_restart_requeues_a_render_that_comfyui_lost(tmp_path, comfy):
    first = cc.Creator(tmp_path, comfy)
    cid = first.create("player", GOOD, by_owner=False)["id"]
    first.generate(cid)
    first.tick()
    comfy.lose()
    again = cc.Creator(tmp_path, comfy)
    assert again.get(cid)["queue"]["error"] == ""
    again.tick()
    assert len(comfy.submitted) == 2 and comfy.submitted[0] == comfy.submitted[1]
    assert again.get(cid)["queue"]["error"] == ""
    render(again, comfy)
    assert len(again.get(cid)["rounds"]) == 1 and len(comfy.submitted) == 5


def test_restart_picks_up_a_render_still_running_and_waiting_jobs(tmp_path, comfy):
    first = cc.Creator(tmp_path, comfy)
    cid = first.create("player", GOOD, by_owner=False)["id"]
    first.generate(cid)
    first.tick()
    again = cc.Creator(tmp_path, comfy)
    again.tick()
    assert len(comfy.submitted) == 1
    comfy.finish()
    render(again, comfy)
    assert len(again.get(cid)["rounds"]) == 1 and len(comfy.submitted) == 4


def test_vary_uploads_source_and_uses_image_to_image(creator, comfy):
    cid = with_round(creator, comfy)
    source = creator.get(cid)["rounds"][0]["images"][1]
    for strength, denoise, round_no in (("subtle", 0.35, 2), ("strong", 0.6, 3)):
        creator.vary(cid, 1, 2, strength, note="longer coat")
        creator.tick()
        wf = comfy.submitted[-1]
        loaded = wf["40"]["inputs"]["image"].removeprefix("character_creator/")
        assert comfy.uploads[loaded] == creator.image_path(cid, source).read_bytes()
        assert wf["41"] == {"class_type": "VAEEncode", "inputs": {"pixels": ["40", 0], "vae": ["4", 2]}}
        assert wf["3"]["inputs"]["latent_image"] == ["41", 0] and wf["3"]["inputs"]["denoise"] == denoise
        assert "EmptyLatentImage" not in classes(wf) and "longer coat" in text(wf)
        render(creator, comfy)
        got = creator.get(cid)["rounds"][-1]
        assert got["n"] == round_no and got["type"] == "vary" and got["from"] == source and got["note"] == "longer coat"
        assert len(got["images"]) == 4
    with pytest.raises(BadRequest):
        creator.vary(cid, 1, 2, "wild")
    with pytest.raises(BadRequest):
        creator.vary(cid, 9, 1, "subtle")


def test_uploads_cant_collide_or_name_the_character(creator, comfy):
    cid, other = with_round(creator, comfy), with_round(creator, comfy)
    for c in (cid, other):
        creator.vary(c, 1, 1, "subtle")
    render(creator, comfy)
    assert len(comfy.uploads) == 8 and not any(c in n for n in comfy.uploads for c in (cid, other))


@pytest.mark.parametrize("note", ["nude", "(nude:1.4)", 5])
def test_notes_are_screened_like_answers(creator, comfy, note):
    cid = with_round(creator, comfy)
    with pytest.raises(BadRequest):
        creator.generate(cid, note=note)
    with pytest.raises(BadRequest):
        creator.vary(cid, 1, 1, "subtle", note=note)


def test_fifty_plus_renders_with_the_safe_rating_everywhere(creator, comfy):
    cid = with_round(creator, comfy, age="50+")
    creator.pick(cid, 1, 1)
    creator.lock(cid)
    render(creator, comfy)
    assert len(comfy.submitted) == 4 + 7   # the colour guide is built, not rendered
    for wf in comfy.submitted:
        assert "sensitive" not in text(wf) and "safe" in text(wf) and "seductive" in text(wf, "7")
    draft = creator.create("player", GOOD, by_owner=False)["id"]
    with pytest.raises(BadRequest, match="50"):
        creator.update_answers(draft, {**GOOD, "age": "50+", "outfit": "lingerie"})


def test_fifty_plus_note_is_refused_when_it_asks_for_revealing_tags(creator, comfy):
    cid = with_round(creator, comfy, age="50+")
    for call in (lambda: creator.generate(cid, note="lingerie"), lambda: creator.vary(cid, 1, 1, "subtle", note="lingerie")):
        with pytest.raises(BadRequest, match="50"):
            call()


def test_under_fifty_keeps_the_normal_rating(creator, comfy):
    with_round(creator, comfy)
    assert "sensitive" in text(comfy.submitted[0])


def test_reroll_note_reaches_the_prompt_cleaned(creator, comfy):
    cid = with_round(creator, comfy)
    creator.generate(cid, note="(red scarf:1.5)")
    creator.tick()
    assert "red scarf" in text(comfy.submitted[-1]) and "1.5" not in text(comfy.submitted[-1])


def test_nothing_private_reaches_comfyui_filenames(creator, comfy):
    cid = with_round(creator, comfy)
    assert all(cid not in wf["9"]["inputs"]["filename_prefix"] for wf in comfy.submitted)


def test_earlier_round_can_be_picked_and_unknown_image_refused(creator, comfy):
    cid = with_round(creator, comfy)
    creator.generate(cid)
    render(creator, comfy)
    first = creator.get(cid)["rounds"][0]["images"]
    assert creator.pick(cid, 1, 3)["picked"] == first[2]
    assert creator.get(cid)["seed"] == int(first[2].rsplit("-", 1)[1].removesuffix(".png"))
    for round_no, n in ((1, 5), (3, 1), (1, 0), ("1", 1), (1, True)):
        with pytest.raises(BadRequest):
            creator.pick(cid, round_no, n)
    assert creator.get(cid)["picked"] == first[2]


def test_favourite_toggles_and_survives_later_rounds(creator, comfy):
    cid = with_round(creator, comfy)
    name = creator.get(cid)["rounds"][0]["images"][0]
    assert creator.favourite(cid, 1, 1)["favourites"] == [name]
    creator.generate(cid)
    render(creator, comfy)
    assert creator.get(cid)["favourites"] == [name]
    assert creator.favourite(cid, 1, 1)["favourites"] == []


def test_lock_needs_a_pick_then_queues_all_sheets(creator, comfy):
    cid = with_round(creator, comfy)
    with pytest.raises(BadRequest):
        creator.lock(cid)
    creator.pick(cid, 1, 2)
    seed = creator.get(cid)["seed"]
    before = len(comfy.submitted)
    assert creator.lock(cid)["status"] == "locked"
    assert creator.get(cid)["queue"]["label"] == "sheets"
    render(creator, comfy)
    sheets = comfy.submitted[before:]
    assert len(sheets) == 7   # turnaround + 6 expressions; the colour guide is built from the turnaround
    assert "turnaround" in text(sheets[0]) and "UpscaleModelLoader" in classes(sheets[0])
    assert "1girl" in text(sheets[1]) and "close-up" in text(sheets[1])
    for wf in sheets[1:]:
        assert (wf["5"]["inputs"]["width"], wf["5"]["inputs"]["height"]) == EXPRESSION_SIZE
        assert "katana" not in text(wf, "7") and "katana" not in text(wf)   # can't float, can't negate
    assert "katana" in text(sheets[0])
    assert all("katana" not in text(wf, "7") for wf in sheets)
    assert {wf["3"]["inputs"]["seed"] for wf in sheets} == {seed}   # the picked image's seed, as in approve then sheets
    got = creator.get(cid)
    # the fake's turnaround isn't a real image, so no guide; test_colour_guide_is_built_from_the_turnaround covers it
    assert got["sheets"] == {"turnaround": "turnaround.png", "colorguide": None,
                             "expressions": [f"expression-{i}.png" for i in range(1, 7)]}
    for name in ("turnaround.png", "expression-6.png"):
        assert creator.image_path(cid, name).exists()


def test_the_picked_rounds_note_reaches_every_sheet(creator, comfy):
    cid = creator.create("player", GOOD, by_owner=False)["id"]
    creator.generate(cid, note="(red scarf:1.5)")
    render(creator, comfy)
    creator.generate(cid, note="blue scarf")
    render(creator, comfy)
    creator.pick(cid, 1, 1)
    before = len(comfy.submitted)
    creator.lock(cid)
    render(creator, comfy)
    sheets = comfy.submitted[before:]
    assert len(sheets) == 7
    assert all("red scarf" in text(wf) and "blue scarf" not in text(wf) and "1.5" not in text(wf) for wf in sheets)
    creator.redo_sheet(cid, "turnaround")
    render(creator, comfy)
    assert "red scarf" in text(comfy.submitted[-1])


def test_a_note_is_cleaned_again_on_its_way_to_the_sheets(creator, comfy):
    cid = creator.create("player", GOOD, by_owner=False)["id"]
    creator.generate(cid, note="red scarf")
    render(creator, comfy)
    creator.pick(cid, 1, 1)
    path = creator.root / "characters" / cid / "character.json"
    path.write_text(path.read_text().replace('"note": "red scarf"', '"note": "nude"'))
    with pytest.raises(BadRequest, match="nude"):
        creator.lock(cid)
    assert creator.get(cid)["status"] == "draft"


def test_no_warning_when_the_sheets_can_follow_the_picked_image(creator, comfy):
    cid = with_round(creator, comfy)
    assert creator.get(cid)["lock_warning"] == ""
    assert creator.pick(cid, 1, 1)["lock_warning"] == ""


def test_warns_when_answers_changed_since_the_picked_image(creator, comfy):
    cid = with_round(creator, comfy)
    creator.pick(cid, 1, 1)
    got = creator.update_answers(cid, {**GOOD, "outfit": "trench coat"})
    assert "redrawn from the answers" in got["lock_warning"] and "changed" in got["lock_warning"]
    creator.generate(cid)
    render(creator, comfy)
    assert creator.pick(cid, 2, 1)["lock_warning"] == ""   # the new round was drawn from the new answers
    assert creator.pick(cid, 1, 1)["lock_warning"]


def test_warns_when_the_picked_image_is_a_variation(creator, comfy):
    cid = with_round(creator, comfy)
    creator.vary(cid, 1, 1, "subtle")
    render(creator, comfy)
    got = creator.pick(cid, 2, 1)
    assert "redrawn from the answers" in got["lock_warning"] and "variation" in got["lock_warning"]
    assert creator.lock(cid)["lock_warning"] == ""   # nothing left to warn about


def test_locked_character_can_redo_a_sheet_but_nothing_else(creator, comfy):
    cid = with_round(creator, comfy)
    creator.pick(cid, 1, 1)
    with pytest.raises(BadRequest):
        creator.redo_sheet(cid, "turnaround")   # not locked yet
    creator.lock(cid)
    with pytest.raises(Busy):
        creator.redo_sheet(cid, "turnaround")   # its sheets are still in line
    render(creator, comfy)
    old = creator.image_path(cid, "turnaround.png").read_bytes()
    before = len(comfy.submitted)
    creator.redo_sheet(cid, "turnaround")
    creator.tick()
    comfy.fail()
    creator.tick()
    assert creator.image_path(cid, "turnaround.png").read_bytes() == old
    assert creator.get(cid)["sheets"]["turnaround"] == "turnaround.png"
    creator.retry(cid)
    render(creator, comfy)
    assert creator.image_path(cid, "turnaround.png").read_bytes() != old
    assert comfy.submitted[-1]["3"]["inputs"]["seed"] != creator.get(cid)["seed"]   # a redo must look different
    creator.redo_sheet(cid, "expressions")
    render(creator, comfy)
    assert len(comfy.submitted) == before + 2 + 6
    with pytest.raises(BadRequest):
        creator.redo_sheet(cid, "nope")
    for change in (lambda: creator.generate(cid), lambda: creator.vary(cid, 1, 1, "subtle"), lambda: creator.pick(cid, 1, 2),
                   lambda: creator.lock(cid), lambda: creator.update_answers(cid, GOOD)):
        with pytest.raises(BadRequest):
            change()


def test_lock_waits_for_a_running_batch(creator, comfy):
    cid = with_round(creator, comfy)
    creator.pick(cid, 1, 1)
    creator.generate(cid)
    with pytest.raises(Busy):
        creator.lock(cid)
    assert creator.get(cid)["status"] == "draft"


def test_update_answers_screens_and_keeps_the_old_ones_when_refused(creator):
    cid = creator.create("player", GOOD, by_owner=False)["id"]
    with pytest.raises(BadRequest, match="nude"):
        creator.update_answers(cid, {**GOOD, "outfit": "nude"})
    assert "outfit" not in creator.get(cid)["answers"]
    assert creator.update_answers(cid, {**GOOD, "outfit": "trench coat"})["answers"]["outfit"] == "trench coat"


def test_suggestion_renders_nothing_until_accepted(creator, comfy):
    s = creator.create("npc", GOOD, by_owner=False)
    assert s["status"] == "suggested"
    with pytest.raises(BadRequest):
        creator.generate(s["id"])
    creator.tick()
    assert comfy.submitted == []
    assert creator.accept(s["id"])["status"] == "accepted"
    creator.generate(s["id"])
    creator.tick()
    assert len(comfy.submitted) == 1
    with pytest.raises(BadRequest):
        creator.accept(s["id"])


def test_declined_suggestion_keeps_the_note_and_never_renders(creator):
    s = creator.create("ai", GOOD, by_owner=False)
    got = creator.decline(s["id"], "too close to Mei Lan")
    assert got["status"] == "declined" and got["note"] == "too close to Mei Lan"
    with pytest.raises(BadRequest):
        creator.generate(s["id"])
    with pytest.raises(BadRequest):
        creator.accept(s["id"])
    with pytest.raises(BadRequest):
        creator.decline(creator.create("player", GOOD, by_owner=False)["id"], "no")


def test_player_cannot_create_npc_directly_as_owner(creator):
    assert creator.create("npc", GOOD, by_owner=False)["status"] == "suggested"
    assert creator.create("npc", GOOD, by_owner=True)["status"] == "draft"
    assert creator.create("player", GOOD, by_owner=False)["status"] == "draft"
    for kind in ("owner", "character", None, ["npc"]):
        with pytest.raises(BadRequest):
            creator.create(kind, GOOD, by_owner=True)


def test_image_path_refuses_traversal(creator, comfy):
    cid = with_round(creator, comfy)
    for name in ("../character.json", "character.json", "../../queue.json", "r1-c1-1.png\n", "r1-c1-1.png/../x", "turnaround.png"):
        with pytest.raises(KeyError):
            creator.image_path(cid, name)


def test_ids_are_private_length_and_unknown_id_is_keyerror(creator):
    cid = creator.create("player", GOOD, by_owner=False)["id"]
    assert len(cid) == 32 and cc.TOKEN.fullmatch(cid)
    for bad in ("x" * 32, "../" + cid, cid + "\n", ""):
        for call in (creator.get, creator.generate, creator.delete):
            with pytest.raises(KeyError):
                call(bad)


def test_delete_removes_the_character_and_its_queued_work(creator, comfy):
    cid = creator.create("player", GOOD, by_owner=False)["id"]
    creator.generate(cid)
    creator.tick()
    creator.delete(cid)
    with pytest.raises(KeyError):
        creator.get(cid)
    assert not (creator.root / "characters" / cid).exists()
    assert comfy.interrupted == ["c1"] and comfy.cancelled == []
    comfy.finish()
    creator.tick()
    assert len(comfy.submitted) == 1 and not (creator.root / "characters" / cid).exists()


def test_delete_cancels_a_render_still_waiting_in_comfyui(creator, comfy):
    cid = in_line(creator, comfy)
    creator.tick()
    comfy.pending = True
    creator.delete(cid)
    assert comfy.cancelled == ["c1"] and comfy.interrupted == []


def test_delete_of_a_job_not_yet_submitted_leaves_comfyui_alone(creator, comfy):
    first, second = in_line(creator, comfy), in_line(creator, comfy)
    creator.tick()
    creator.delete(second)
    assert comfy.cancelled == [] and comfy.interrupted == []
    assert creator.get(first)["queue"]["position"] == 1
    assert [j["character"] for j in creator._jobs()] == [first]


def test_delete_doesnt_touch_someone_elses_render(creator, comfy):
    cid = in_line(creator, comfy)
    creator.tick()
    comfy.lose()              # ours has gone
    comfy.others_running = True
    creator.delete(cid)
    assert comfy.cancelled == [] and comfy.interrupted == []


def test_delete_works_with_comfyui_down(creator, comfy):
    cid = in_line(creator, comfy)
    creator.tick()
    comfy.down = True
    creator.delete(cid)
    assert not (creator.root / "characters" / cid).exists() and creator._jobs() == []


def test_deleting_the_last_job_still_hands_the_gpu_back(creator, comfy):
    cid = in_line(creator, comfy)
    creator.tick()
    creator.delete(cid)
    comfy.lose()
    creator.tick()
    assert comfy.freed == 1


def test_comfy_interrupt_names_the_render():
    calls = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            calls.append((self.path, self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(200)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
    try:
        Comfy(f"http://127.0.0.1:{server.server_port}", "http://127.0.0.1:9").interrupt("abc")
    finally:
        server.shutdown()
    assert calls == [("/interrupt", b'{"prompt_id": "abc"}')]


@pytest.mark.parametrize("damage", ["{broken", '"not a record"', '{"id": "x"}', "[]", None])
def test_list_all_flags_a_bad_entry_and_keeps_the_rest(creator, damage):
    good = creator.create("player", GOOD, by_owner=False)["id"]
    bad = creator.create("player", GOOD, by_owner=False)["id"]
    path = creator.root / "characters" / bad / "character.json"
    if damage is None:
        path.unlink()   # half-deleted
    else:
        path.write_text(damage)
    got = {c["id"]: c for c in creator.list_all()}
    assert set(got) == {good, bad}
    assert got[bad]["damaged"] is True and got[bad]["status"] == "damaged" and "damaged" not in got[good]
    assert creator.list_all()[0]["id"] == bad   # first, so it's seen
    creator.delete(bad)
    assert [c["id"] for c in creator.list_all()] == [good]
    if damage is not None:
        assert not path.exists()


def test_list_all_skips_stray_files(creator):
    cid = creator.create("player", GOOD, by_owner=False)["id"]
    (creator.root / "characters" / "stray.tmp").write_text("x")
    assert [c["id"] for c in creator.list_all()] == [cid]


def test_list_all_survives_a_damaged_queue_file(creator):
    cid = creator.create("player", GOOD, by_owner=False)["id"]
    creator.queue_file.write_text("{broken")
    assert [c["id"] for c in creator.list_all()] == [cid]
    assert creator.queue_file.read_text() == "{broken"


def test_store_caps_have_a_clear_message(creator, monkeypatch):
    assert cc.MAX_CHARACTERS == 500 and cc.MAX_SUGGESTIONS == 50
    monkeypatch.setattr(cc, "MAX_SUGGESTIONS", 2)
    monkeypatch.setattr(cc, "MAX_CHARACTERS", 4)
    first = creator.create("npc", GOOD, by_owner=False)["id"]
    creator.create("ai", GOOD, by_owner=False)
    with pytest.raises(Busy, match="suggestions"):
        creator.create("npc", GOOD, by_owner=False)
    assert creator.create("npc", GOOD, by_owner=True)["status"] == "draft"   # the owner's own aren't suggestions
    creator.accept(first)    # one fewer waiting
    creator.create("player", GOOD, by_owner=False)
    with pytest.raises(Busy, match="4"):
        creator.create("player", GOOD, by_owner=False)
    with pytest.raises(Busy, match="4"):
        creator.create("npc", GOOD, by_owner=True)


def test_list_all_is_everyone_without_leaking_workflows(creator):
    one = creator.create("player", GOOD, by_owner=False)["id"]
    creator.generate(one)
    two = creator.create("npc", {**GOOD, "name": "Aki"}, by_owner=False)["id"]
    got = creator.list_all()
    assert [c["id"] for c in got] == [two, one] and got[1]["queue"]["position"] == 1
    assert "workflow" not in repr(got) and "workflow" not in repr(creator.get(one))


def test_corrupt_state_is_never_overwritten(creator, comfy):
    cid = creator.create("player", GOOD, by_owner=False)["id"]
    path = creator.root / "characters" / cid / "character.json"
    path.write_text("{broken")
    with pytest.raises(ValueError):
        creator.generate(cid)
    assert path.read_text() == "{broken" and comfy.submitted == []


def test_gpu_is_handed_back_when_queue_empties(creator, comfy):
    cid = creator.create("player", GOOD, by_owner=False)["id"]
    creator.tick()
    assert comfy.freed == 0   # idle: nothing to hand back
    creator.generate(cid)
    creator.tick()
    comfy.finish()
    creator.tick()
    assert comfy.freed == 0   # three more to go
    render(creator, comfy)
    assert comfy.freed == 1
    creator.tick()
    assert comfy.freed == 1


def test_gpu_isnt_freed_while_someone_elses_job_runs(creator, comfy):
    cid = creator.create("player", GOOD, by_owner=False)["id"]
    creator.generate(cid)
    for _ in range(4):
        creator.tick()
        comfy.finish()
    comfy.others_running = True
    creator.tick()
    assert len(creator.get(cid)["rounds"]) == 1 and comfy.freed == 0


def test_best_effort_gpu_calls_cant_stop_a_render(creator, comfy):
    def broken():
        raise OSError("no")
    comfy.free_ollama = comfy.free_comfy = broken
    cid = with_round(creator, comfy)
    assert len(creator.get(cid)["rounds"]) == 1


def test_worker_logs_errors_and_keeps_going(creator, comfy, capsys):
    stop = threading.Event()
    calls = []

    def tick():
        calls.append(1)
        if len(calls) == 2:
            stop.set()
        raise OSError("ComfyUI is down")

    creator.tick = tick
    cc.run_worker(creator, stop, interval=0)
    assert len(calls) == 2 and "ComfyUI is down" in capsys.readouterr().err


@pytest.mark.parametrize("kwargs,folder", [({}, "character_creator"), ({"subfolder": "nw_photos"}, "nw_photos")])
def test_comfy_upload_posts_multipart_to_comfyui(kwargs, folder):
    seen = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            seen.update(path=self.path, msg=email.message_from_bytes(f"Content-Type: {self.headers['Content-Type']}\r\n\r\n".encode() + body))
            self.send_response(200)
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(b"{}")

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        got = Comfy(f"http://127.0.0.1:{server.server_port}", "http://127.0.0.1:9").upload("a.png", b"\x89PNG\r\n\x00", **kwargs)
    finally:
        server.shutdown()
    assert got == f"{folder}/a.png" and seen["path"] == "/upload/image"
    parts = {p.get_param("name", header="content-disposition"): p for p in seen["msg"].get_payload()}
    assert parts["subfolder"].get_payload() == folder and parts["overwrite"].get_payload() == "true"
    assert parts["image"].get_filename() == "a.png" and parts["image"].get_payload(decode=True) == b"\x89PNG\r\n\x00"


def picked_npc(creator, comfy, **answers):
    cid = creator.create("npc", {**GOOD, "world_role": "ramen cook", "home": "Dock Nine", **answers}, by_owner=True)["id"]
    creator.generate(cid)
    render(creator, comfy)
    creator.pick(cid, 1, 2)
    return cid


def run_export(creator, cid, tmp_path):
    designs, data = tmp_path / "designs", tmp_path / "design-data"
    designs.mkdir(exist_ok=True)
    return cc.export(creator.root, cid, designs, data), designs, data


@pytest.mark.parametrize("kind", ["npc", "ai"])
def test_export_writes_an_approved_design_and_its_image(creator, comfy, tmp_path, kind):
    cid = creator.create(kind, {**GOOD, "world_role": "ramen cook", "home": "Dock Nine"}, by_owner=True)["id"]
    creator.generate(cid)
    render(creator, comfy)
    record = creator.pick(cid, 1, 2)
    path, designs, data = run_export(creator, cid, tmp_path)
    assert path == designs / "vex.toml"
    d = load_designs(designs)["vex"]
    assert d.status == "approved" and d.seed == record["seed"] and d.source == f"creator:{kind}" and d.kind == "character"
    assert d.required == ["silver hair"] and d.held == [] and "katana" in d.tags and d.presentation == "feminine"
    assert any("katana" in n and "held" in n for n in d.notes)   # the studio's close-ups don't know it's a signature item
    assert any("ramen cook" in n and "Dock Nine" in n for n in d.notes)
    copied = data / "vex" / "candidates" / f"r1-c1-{d.seed}.png"
    assert copied.read_bytes() == creator.image_path(cid, record["picked"]).read_bytes()
    # What `gallery` and `sheets --approved-missing` look for.
    assert design_studio._latest_candidates(data / "vex")[1] == {1: copied}
    assert not design_studio._sheets_present(d, data / "vex")


def test_export_note_is_the_one_image_studio_shows_as_the_role(creator, comfy, tmp_path):
    cid = picked_npc(creator, comfy)
    _, designs, _ = run_export(creator, cid, tmp_path)
    role = Studio(tmp_path / "jobs.json", comfy, designs=lambda: load_designs(designs)).options()["characters"][0]["role"]
    assert role.startswith("ramen cook")


def test_export_refuses_players_characters_without_a_pick_and_existing_slugs(creator, comfy, tmp_path):
    player = with_round(creator, comfy)
    creator.pick(player, 1, 1)
    with pytest.raises(BadRequest, match="player"):
        run_export(creator, player, tmp_path)
    unpicked = creator.create("npc", GOOD, by_owner=True)["id"]
    with pytest.raises(BadRequest, match="pick"):
        run_export(creator, unpicked, tmp_path)
    assert not list((tmp_path / "designs").iterdir()) and not (tmp_path / "design-data").exists()
    first = picked_npc(creator, comfy)
    run_export(creator, first, tmp_path)
    before = (tmp_path / "designs" / "vex.toml").read_text()
    second = picked_npc(creator, comfy, hair="green hair")
    with pytest.raises(BadRequest, match="vex"):
        run_export(creator, second, tmp_path)
    assert (tmp_path / "designs" / "vex.toml").read_text() == before


def test_export_refuses_an_image_folder_with_no_design_yet(creator, comfy, tmp_path):
    cid = picked_npc(creator, comfy)
    (tmp_path / "design-data" / "vex").mkdir(parents=True)
    with pytest.raises(BadRequest, match="vex"):
        run_export(creator, cid, tmp_path)
    assert not (tmp_path / "designs" / "vex.toml").exists()


def test_export_refuses_a_name_with_no_usable_slug(creator, comfy, tmp_path):
    cid = picked_npc(creator, comfy, name="夜")
    with pytest.raises(BadRequest, match="name"):
        run_export(creator, cid, tmp_path)


def test_export_checks_the_image_before_creating_anything(creator, comfy, tmp_path):
    cid = picked_npc(creator, comfy)
    creator.image_path(cid, creator.get(cid)["picked"]).unlink()
    with pytest.raises(BadRequest, match="image"):
        run_export(creator, cid, tmp_path)
    assert not (tmp_path / "design-data").exists() and list((tmp_path / "designs").iterdir()) == []


def test_export_leaves_no_temp_files_and_a_failed_write_leaves_no_toml(creator, comfy, tmp_path, monkeypatch):
    cid = picked_npc(creator, comfy)
    with monkeypatch.context() as m:
        m.setattr(cc, "save_design", lambda d, path: (path.write_text("half"), (_ for _ in ()).throw(OSError("full")))[1])
        with pytest.raises(OSError):
            run_export(creator, cid, tmp_path)
    assert list((tmp_path / "designs").iterdir()) == []
    path, designs, _ = run_export(creator, cid, tmp_path)
    assert [p.name for p in designs.iterdir()] == ["vex.toml"] and path.read_text().startswith("name")


def test_export_unknown_character_is_a_keyerror(creator, tmp_path):
    with pytest.raises(KeyError):
        run_export(creator, "x" * 32, tmp_path)


def test_exported_characters_dont_count_as_world_card_designs(creator, comfy, tmp_path, monkeypatch):
    cid = picked_npc(creator, comfy)
    _, designs, _ = run_export(creator, cid, tmp_path)
    monkeypatch.setattr(design_records, "DESIGNS_DIR", designs)
    design_records.kuroshio_designs.cache_clear()
    try:
        assert design_records.kuroshio_designs() == {}
    finally:
        monkeypatch.undo()
        design_records.kuroshio_designs.cache_clear()


def test_export_command_line(creator, comfy, tmp_path, capsys):
    cid = picked_npc(creator, comfy)
    args = ["export", cid, "--state", str(creator.root), "--designs-dir", str(tmp_path / "d"), "--design-dir", str(tmp_path / "data")]
    (tmp_path / "d").mkdir()
    cc.main(args)
    assert "vex.toml" in capsys.readouterr().out and (tmp_path / "d" / "vex.toml").exists()
    with pytest.raises(SystemExit, match="vex"):
        cc.main(args)
    with pytest.raises(SystemExit, match="no character"):
        cc.main(["export", "x" * 32, *args[2:]])


def test_colour_guide_is_built_from_the_turnaround(creator, comfy):
    # like the cast's: two renders never agreed on hair and outfit, so the guide is cut from the turnaround
    import io
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (192, 96), (40, 120, 200)).save(buf, "PNG")
    comfy.image = lambda ref: buf.getvalue()
    cid = with_round(creator, comfy)
    creator.pick(cid, 1, 1)
    creator.lock(cid)
    render(creator, comfy)
    assert creator.get(cid)["sheets"]["colorguide"] == "colorguide.png"
    guide = Image.open(creator.image_path(cid, "colorguide.png"))
    assert guide.width > 192   # turnaround plus the palette column
    before = len(comfy.submitted)
    creator.redo_sheet(cid, "colorguide")
    assert len(comfy.submitted) == before   # rebuilt on the spot, nothing sent to ComfyUI


def test_colour_guide_is_built_when_head_detection_cannot_load(creator, comfy, monkeypatch):
    # the deployed container has Pillow only: the optional close-up's imports (httpx, imgutils) must not stall the batch
    import io
    import sys
    from PIL import Image
    monkeypatch.setitem(sys.modules, "tools.design_studio", None)   # makes the import raise ImportError
    buf = io.BytesIO()
    Image.new("RGB", (192, 96), (40, 120, 200)).save(buf, "PNG")
    comfy.image = lambda ref: buf.getvalue()
    cid = with_round(creator, comfy)
    creator.pick(cid, 1, 1)
    creator.lock(cid)
    render(creator, comfy)
    sheets = creator.get(cid)["sheets"]
    assert sheets["colorguide"] == "colorguide.png" and sheets["turnaround"]


def test_colour_guide_redo_waits_for_a_turnaround(creator, comfy):
    cid = with_round(creator, comfy)
    creator.pick(cid, 1, 1)
    creator.lock(cid)   # queued, not rendered yet
    with pytest.raises(BadRequest, match="turnaround"):
        creator.redo_sheet(cid, "colorguide")


# Photos

CONSENT = {"own_face": True, "adult": True, "stored": True}


def jpeg(width=640, height=480, sof=0xC0, pad=0):
    """The smallest thing the size reader sees as a JPEG: SOI, APP0, SOF, EOI (pad goes in comment segments)."""
    app0 = b"\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
    comments = b""
    while pad > 0:
        n = min(pad, 65000)
        comments += b"\xff\xfe" + (n + 2).to_bytes(2, "big") + bytes(n)
        pad -= n
    frame = bytes([0xFF, sof]) + b"\x00\x0b\x08" + height.to_bytes(2, "big") + width.to_bytes(2, "big") + b"\x01\x01\x11\x00"
    return b"\xff\xd8" + app0 + comments + frame + b"\xff\xd9"


def upload(data=None, consent=CONSENT):
    return {"consent": consent, "photo": base64.b64encode(jpeg() if data is None else data).decode()}


class Today:
    def __init__(self):
        self.day = 0

    def __call__(self):
        return (dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc) + dt.timedelta(days=self.day)).isoformat()


@pytest.fixture
def photo(tmp_path, comfy):
    today, clock = Today(), Clock()
    creator = cc.Creator(tmp_path, comfy, now=today, clock=clock, photos=True, vision=FakeVision())
    return creator, creator.create("player", GOOD, by_owner=False)["id"], today, clock


def stored(creator, cid):
    return sorted((creator.root / "characters" / cid / "photos").glob("*"))


def test_jpeg_size_reads_baseline_and_progressive():
    assert cc._clean_jpeg(jpeg(640, 480))[1] == (640, 480)
    assert cc._clean_jpeg(jpeg(30, 1000, sof=0xC2))[1] == (30, 1000)


@pytest.mark.parametrize("data", [
    b"", b"PNG", b"\xff\xd8\xff\xd9", jpeg()[:-2], b"\x00" + jpeg(), jpeg(0, 10), jpeg(sof=0xC4),
    b"\xff\xd8\xff\xe0\x00\x00\xff\xd9", b"\xff\xd8\xff\xc0\x00\x0b\x08\xff\xd9", b"\xff\xd8\xffjunk\xff\xd9"])
def test_jpeg_size_refuses_anything_malformed(data):
    with pytest.raises(BadRequest):
        cc._clean_jpeg(data)


def test_a_photo_is_stored_under_a_random_name(photo):
    creator, cid, today, _ = photo
    view = creator.add_photo(cid, upload())
    assert view["photos"] == 1 and view["from_photo"] is True and view["photo_days_left"] == 30
    (path,) = stored(creator, cid)
    assert re.fullmatch(r"[0-9a-f]{32}\.jpg", path.name) and path.read_bytes() == jpeg()
    assert view["consent_at"] == view["photo_at"] == today()
    today.day = 3
    view = creator.add_photo(cid, upload())
    assert view["photos"] == 2 and view["photo_days_left"] == 27   # counted from the first upload


def test_a_character_without_photos_says_so(creator):
    view = creator.create("player", GOOD, by_owner=False)
    assert view["photos"] == 0 and view["from_photo"] is False and view["photo_days_left"] is None


@pytest.mark.parametrize("consent", [None, True, {}, {**CONSENT, "adult": False}, {**CONSENT, "stored": "yes"},
                                     {"own_face": True, "adult": True}])
def test_no_upload_without_full_consent(photo, consent):
    creator, cid, _, _ = photo
    with pytest.raises(BadRequest, match="consent|agree"):
        creator.add_photo(cid, upload(consent=consent))
    assert not stored(creator, cid) and not creator.get(cid)["from_photo"]


@pytest.mark.parametrize("value", [None, 7, "not base64!", "é", base64.b64encode(b"GIF89a").decode(),
                                   base64.b64encode(jpeg(1025, 10)).decode(), base64.b64encode(jpeg(10, 1025)).decode(),
                                   base64.b64encode(jpeg(pad=1_600_000)).decode()],
                         ids=["none", "number", "not-base64", "not-ascii", "gif", "too-wide", "too-tall", "too-heavy"])
def test_only_a_small_enough_jpeg_is_taken(photo, value):
    creator, cid, _, _ = photo
    with pytest.raises(BadRequest):
        creator.add_photo(cid, {"consent": CONSENT, "photo": value})
    assert not stored(creator, cid)


def test_three_photos_at_most(photo):
    creator, cid, _, _ = photo
    for _ in range(3):
        creator.add_photo(cid, upload())
    with pytest.raises(BadRequest, match="3"):
        creator.add_photo(cid, upload())
    assert len(stored(creator, cid)) == 3


def test_photos_are_for_player_characters_before_lock_in(photo, comfy):
    creator, cid, _, _ = photo
    npc = creator.create("npc", GOOD, by_owner=True)["id"]
    with pytest.raises(BadRequest, match="player"):
        creator.add_photo(npc, upload())
    creator.generate(cid)
    render(creator, comfy)
    creator.pick(cid, 1, 1)
    creator.add_photo(cid, upload())
    view = creator.lock(cid)
    assert view["photos"] == 0 and view["from_photo"] is True and not stored(creator, cid)
    with pytest.raises(BadRequest, match="locked"):
        creator.add_photo(cid, upload())


def test_deleting_the_photos_keeps_from_photo(photo):
    creator, cid, _, _ = photo
    creator.add_photo(cid, upload())
    view = creator.delete_photos(cid)
    assert view["photos"] == 0 and view["from_photo"] is True and view["photo_days_left"] is None
    assert not (creator.root / "characters" / cid / "photos").exists()


def test_photos_go_after_30_days_not_29(photo):
    creator, cid, today, clock = photo
    creator.add_photo(cid, upload())
    today.day = 29
    creator.tick()
    assert len(stored(creator, cid)) == 1 and creator.get(cid)["photo_days_left"] == 1
    today.day, clock.t = 30, 3599
    creator.tick()
    assert len(stored(creator, cid)) == 1   # looked less than an hour ago
    clock.t = 3600
    creator.tick()
    view = creator.get(cid)
    assert not stored(creator, cid) and view["photos"] == 0 and view["from_photo"] is True


def test_purge_removes_photos_it_cant_date_and_carries_on(photo):
    creator, cid, today, _ = photo
    broken = creator.create("player", GOOD, by_owner=False)["id"]
    for c in (cid, broken):
        creator.add_photo(c, upload())
    (creator.root / "characters" / broken / "character.json").write_text("{broken")
    today.day = 30
    creator.purge(today())
    assert not stored(creator, broken) and not stored(creator, cid)


# Photo start: reading attributes, photo rounds and the copies left in ComfyUI's input folder.

READ = {"hair_colour": "black", "hair_length": "short", "hair_style": "curly", "eye_colour": "brown", "glasses": True,
        "facial_hair": "beard", "freckles": False}


SAFE = {"clothed": True, "suggestive": False}


class FakeVision:
    def __init__(self, answer=READ):
        self.answer, self.calls = answer, []
        self.ratings, self.rated = [], []   # ratings are used up in order, then everything is safe
        self.timeouts = []

    def __call__(self, image_b64, prompt, schema, *timeout):
        self.timeouts.extend(timeout)
        if "clothed" in schema["properties"]:
            self.rated.append((base64.b64decode(image_b64), schema))
            verdict = self.ratings.pop(0) if self.ratings else SAFE
            if isinstance(verdict, Exception):
                raise verdict
            return verdict
        self.calls.append((image_b64, prompt, schema))
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


VEX = {"name": "Vex", "presentation": "feminine", "skin": "brown skin"}   # a photo start needs the player's skin tone


@pytest.fixture
def shot(tmp_path, comfy):
    today, clock, inputs = Today(), Clock(), tmp_path / "nw_photos"
    inputs.mkdir()
    outputs = tmp_path / "comfy-out"   # a mount can be named anything
    outputs.mkdir()
    creator = cc.Creator(tmp_path / "state", comfy, now=today, clock=clock, photos=True, comfy_input=inputs,
                         vision=FakeVision(), comfy_output=outputs)
    # like ComfyUI, put what's uploaded into its input folder
    plain = comfy.upload

    def upload_to_disk(name, data, subfolder="character_creator"):
        if subfolder == "nw_photos":
            (inputs / name).write_bytes(data)
        return plain(name, data, subfolder)

    comfy.upload = upload_to_disk
    cid = creator.create("player", VEX, by_owner=False)["id"]
    creator.add_photo(cid, upload())
    return creator, cid, inputs


def test_a_photo_round_uploads_the_photo_and_uses_node_40(shot, comfy):
    creator, cid, inputs = shot
    view = creator.generate_from_photo(cid, "smiling")
    assert view["queue"]["label"] == "candidates"
    for _ in range(cc.CANDIDATES_PER_ROUND):
        creator.tick()
        wf = comfy.submitted[-1]
        image = wf["40"]["inputs"]["image"]
        assert re.fullmatch(r"nw_photos/[0-9a-f]{32}\.jpg", image)
        assert comfy.uploads[image.split("/")[1]] == jpeg()
        assert wf["110"]["inputs"]["image2"] == ["142", 0] and wf["142"]["inputs"]["image"] == ["40", 0]
        assert "upper body, looking at viewer" in text(wf) and "turnaround" not in text(wf)
        assert cc.FROM_PHOTO_NEGATIVE in text(wf, "7") and "smiling" in text(wf)
        assert wf["9"]["inputs"]["filename_prefix"] == "character_creator/c"
        comfy.finish()
    creator.tick()
    assert len(creator.get(cid)["rounds"][0]["images"]) == cc.CANDIDATES_PER_ROUND
    assert not list(inputs.iterdir())


def test_no_photo_round_without_a_photo(shot):
    creator, cid, _ = shot
    creator.delete_photos(cid)
    for call in (creator.generate_from_photo, creator.read_photo):
        with pytest.raises(BadRequest, match="photo"):
            call(cid)


def test_reading_a_photo_stores_only_the_vocabulary(shot):
    creator, cid, _ = shot
    creator.vision.answer = {**READ, "hair_colour": "plaid", "glasses": 1, "freckles": [], "age": 40, "gender": "f"}
    result = creator.read_photo(cid)
    kept = {"hair_length": "short", "hair_style": "curly", "eye_colour": "brown", "facial_hair": "beard"}
    assert result["attributes"] == kept and creator.get(cid)["photo_attributes"] == kept
    assert result["tags"] == ["short hair", "curly hair", "brown eyes", "beard"]
    ((image, prompt, schema),) = creator.vision.calls
    assert base64.b64decode(image) == jpeg() and "skin" not in prompt and schema == cc.attribute_schema()
    assert "photo_attributes" not in creator.delete_photos(cid)


@pytest.mark.parametrize("answer", [urllib.error.URLError("down"), KeyError("message"), ValueError("not json"), ["no"]])
def test_a_reader_that_is_down_or_garbled_can_be_skipped(shot, answer):
    creator, cid, _ = shot
    creator.vision.answer = answer
    for _ in range(2):   # and it isn't left busy
        with pytest.raises(cc.VisionDown, match="skip"):
            creator.read_photo(cid)
    assert "photo_attributes" not in creator.get(cid)


def test_photos_deleted_while_being_read_leave_no_attributes(shot):
    creator, cid, _ = shot

    def vision(*_):
        creator.delete_photos(cid)
        return READ

    creator.vision = vision
    with pytest.raises(BadRequest, match="photo"):
        creator.read_photo(cid)
    assert "photo_attributes" not in creator.get(cid)


def photo_prompt(creator, comfy, cid, **kw):
    creator.generate_from_photo(cid, **kw)
    creator.tick()
    return text(comfy.submitted[-1])


def test_read_attributes_reach_the_prompt(shot, comfy):
    creator, cid, _ = shot
    creator.read_photo(cid)
    pos = photo_prompt(creator, comfy, cid)
    assert all(t in pos for t in ("black hair", "(curly hair:1.3)", "brown eyes", "glasses", "beard"))
    assert "goatee" in text(comfy.submitted[-1], "7")
    assert "Keep their glasses and beard exactly as in picture 2." in comfy.submitted[-1]["110"]["inputs"]["prompt"]


def test_the_read_age_and_face_shape_are_drawn_and_the_players_age_wins(shot, comfy):
    creator, cid, _ = shot
    creator.vision.answer = {**READ, "age_band": "20s", "face_shape": "round"}
    pos, neg, _ = page_start(creator, comfy, cid)   # the page sends no attributes
    assert "25 years old" in pos and "round face, full cheeks, soft jawline" in pos
    assert "round face" not in neg.split(", ") and "baby face" in neg and "underage" in neg
    pos, _, _ = page_start(creator, comfy, cid, age="50+")
    assert "55 years old" in pos and "crow's feet" in pos and "25 years old" not in pos
    assert not any(t in creator.get(cid)["answers"].get("face_extras", "") for t in ("20s", "round"))


def test_the_players_own_answers_beat_the_photo(shot, comfy):
    creator, cid, _ = shot
    creator.read_photo(cid)
    creator.update_answers(cid, {**VEX, "hair": "silver hair", "eyes": "red eyes", "face_extras": "eyeliner"})
    pos = photo_prompt(creator, comfy, cid)
    assert "glasses" in pos and not any(t in pos for t in ("black hair", "curly hair", "brown eyes", "beard"))
    # and in the face edit: the drawing's hair stays, and the photo's beard isn't asked for (the player's face words win)
    edit = comfy.submitted[-1]["110"]["inputs"]["prompt"]
    assert edit == EDIT_FACE + " Keep their glasses exactly as in picture 2." + LIKENESS and "and hair" not in edit


# What the page's lookFromTags writes into the look answers from READ.
AS_READ = {"hair": "black hair, short hair, curly hair", "eyes": "brown eyes", "face_extras": "glasses, beard"}


def page_start(creator, comfy, cid, **look):
    """The page: the look answers as the reading filled them (or as the player changed them), no attributes."""
    creator.read_photo(cid)
    creator.update_answers(cid, {**VEX, **AS_READ, **look})
    pos = photo_prompt(creator, comfy, cid, attributes={})
    wf = comfy.submitted[-1]
    render(creator, comfy)
    return pos, text(wf, "7"), wf["110"]["inputs"]["prompt"]


def test_answers_still_as_read_are_drawn_from_the_reading(shot, comfy):
    creator, cid, _ = shot
    pos, neg, edit = page_start(creator, comfy, cid)
    assert "(curly hair:1.3)" in pos and pos.count("curly hair") == 1 and pos.count("black hair") == 1
    assert "goatee" in neg and "mustache" not in neg   # a beard still allows a moustache
    assert edit == EDIT_W + " Keep their glasses and beard exactly as in picture 2." + LIKENESS
    # the same after the server's own normalisation of the words
    pos, _, edit = page_start(creator, comfy, cid, hair="Black hair,short hair ,  curly hair")
    assert "(curly hair:1.3)" in pos and edit.startswith(EDIT_W)


def test_hair_the_player_changed_is_theirs(shot, comfy):
    creator, cid, _ = shot
    pos, neg, edit = page_start(creator, comfy, cid, hair="silver hair, long hair")
    assert "silver hair" in pos and "black hair" not in pos and "curly hair" not in pos
    assert edit == EDIT_FACE + " Keep their glasses and beard exactly as in picture 2." + LIKENESS
    assert "brown eyes" in pos and "goatee" in neg   # the untouched answers still come from the reading


def test_face_words_the_player_changed_are_theirs(shot, comfy):
    creator, cid, _ = shot
    pos, neg, edit = page_start(creator, comfy, cid, face_extras="beard")   # took the glasses out
    assert edit == EDIT_W + " Keep their beard exactly as in picture 2." + LIKENESS
    assert "glasses" not in pos and "beard" in pos and "goatee" not in neg


def test_a_clean_shaven_reading_left_alone_rules_out_facial_hair(shot, comfy):
    creator, cid, _ = shot
    creator.vision.answer = {**READ, "glasses": False, "facial_hair": "none"}
    _, neg, edit = page_start(creator, comfy, cid, face_extras="")
    assert neg.endswith("beard, goatee, mustache, stubble") and edit == EDIT_W + LIKENESS


def test_a_photo_start_needs_the_players_skin_tone(shot, comfy):
    creator, cid, _ = shot
    creator.update_answers(cid, {"name": "Vex", "presentation": "feminine"})
    with pytest.raises(BadRequest, match="Choose a skin tone first: we never guess it from your photo."):
        creator.generate_from_photo(cid)
    creator.update_answers(cid, {**VEX, "skin": "dark skin"})
    assert "dark skin" in photo_prompt(creator, comfy, cid)


def test_no_outfit_answered_draws_the_trials_black_jacket(shot, comfy):
    creator, cid, _ = shot
    assert "black jacket" in photo_prompt(creator, comfy, cid)
    creator.update_answers(cid, {**VEX, "outfit": "red hoodie"})
    render(creator, comfy)
    pos = photo_prompt(creator, comfy, cid)
    assert "red hoodie" in pos and "black jacket" not in pos


def test_only_the_attributes_the_player_kept_are_used(shot, comfy):
    creator, cid, _ = shot
    creator.read_photo(cid)
    pos = photo_prompt(creator, comfy, cid, attributes={"eye_colour": "green", "glasses": False})
    assert "green eyes" in pos and not any(t in pos for t in ("glasses", "black hair", "beard"))
    with pytest.raises(BadRequest):
        creator.generate_from_photo(cid, attributes=["glasses"])


def picked_photo_character(shot, comfy):
    creator, cid, _ = shot
    creator.delete_photos(cid)   # from_photo stays
    creator.generate(cid)
    render(creator, comfy)
    creator.pick(cid, 1, 1)
    return creator, cid, len(comfy.submitted)


def test_from_photo_variations_keep_the_adult_guard(shot, comfy):
    creator, cid, before = picked_photo_character(shot, comfy)
    creator.vary(cid, 1, 1, "strong")
    render(creator, comfy)
    made = comfy.submitted[before:]
    assert made and all(ADULT_NEGATIVE in text(wf, "7") for wf in made)


def test_from_photo_sheets_keep_the_adult_guard(shot, comfy):
    creator, cid, before = picked_photo_character(shot, comfy)
    creator.lock(cid)
    render(creator, comfy)
    creator.redo_sheet(cid, "turnaround")
    render(creator, comfy)
    made = comfy.submitted[before:]
    assert len(made) == 8 and all(ADULT_NEGATIVE in text(wf, "7") for wf in made)


def test_a_character_without_a_photo_gets_no_age_shape_or_photo_guard(creator, comfy):
    with_round(creator, comfy)
    for wf in comfy.submitted:
        pos, neg = text(wf), text(wf, "7")
        assert ADULT_NEGATIVE not in neg
        assert not any(t in pos for t in ("years old", "round face", "oval face", "square jaw", "long face"))


def test_from_photo_characters_are_general_rated_everywhere(shot, comfy):
    creator, cid, _ = shot
    creator.delete_photos(cid)   # from_photo stays
    creator.generate(cid)
    render(creator, comfy)
    creator.pick(cid, 1, 1)
    creator.vary(cid, 1, 1, "subtle")
    render(creator, comfy)
    creator.lock(cid)
    render(creator, comfy)
    assert len(comfy.submitted) > 8
    for wf in comfy.submitted:
        assert cc.FROM_PHOTO_NEGATIVE in text(wf, "7")
        assert cc.CHARACTER_QUALITY not in text(wf) and cc.QUALITY in text(wf)


@pytest.mark.parametrize("end", ["fail", "refuse", "delete", "delete_photos"])
def test_the_comfyui_copy_goes_however_the_job_ends(shot, comfy, end):
    creator, cid, inputs = shot
    creator.generate_from_photo(cid)
    if end == "refuse":
        comfy.refuse = True
    creator.tick()
    if end == "fail":
        assert len(list(inputs.iterdir())) == 1
        comfy.fail()
        creator.tick()
    elif end == "delete":
        creator.delete(cid)
    elif end == "delete_photos":
        creator.delete_photos(cid)
    assert comfy.uploads and not list(inputs.iterdir())


def test_the_hourly_purge_sweeps_old_comfyui_copies(shot):
    creator, _, inputs = shot
    now = dt.datetime.fromisoformat(creator.now()).timestamp()
    for name, age in (("old.jpg", 3601), ("new.jpg", 3599)):
        (inputs / name).write_bytes(b"x")
        os.utime(inputs / name, (now - age, now - age))
    creator.tick()
    assert [p.name for p in inputs.iterdir()] == ["new.jpg"]


def test_without_comfy_input_nothing_is_swept(photo, tmp_path):
    creator, _, today, _ = photo
    bystander = tmp_path / "old.jpg"
    bystander.write_bytes(b"x")
    os.utime(bystander, (0, 0))
    creator.purge(today())
    assert creator.comfy_input is None and bystander.exists()


def test_purge_says_so_when_a_folder_will_not_go(photo, monkeypatch, capsys):
    creator, cid, today, _ = photo
    creator.add_photo(cid, upload())
    monkeypatch.setattr(cc.shutil, "rmtree", lambda *a, **k: None)
    today.day = 30
    creator.purge(today())
    err = capsys.readouterr().err
    assert err.count("\n") == 1 and "photo" in err and cid not in err


def test_lock_saves_before_dropping_photos(photo, comfy, monkeypatch):
    creator, cid, _, _ = photo
    creator.add_photo(cid, upload())
    creator.generate(cid)
    render(creator, comfy)
    creator.pick(cid, 1, 1)

    def broken(record):
        raise OSError("disk")

    monkeypatch.setattr(creator, "_drop_photos", broken)
    with pytest.raises(OSError):
        creator.lock(cid)
    assert creator.get(cid)["status"] == "locked"


def test_a_busy_lock_keeps_the_photos(photo, comfy):
    creator, cid, _, _ = photo
    creator.add_photo(cid, upload())
    creator.generate(cid)
    render(creator, comfy)
    creator.pick(cid, 1, 1)
    creator.generate(cid)
    with pytest.raises(Busy):
        creator.lock(cid)
    assert len(stored(creator, cid)) == 1


def segment(marker, payload):
    return bytes([0xFF, marker]) + (len(payload) + 2).to_bytes(2, "big") + payload


def test_no_location_metadata_reaches_disk(photo):
    creator, cid, _, _ = photo
    exif = segment(0xE1, b"Exif\0\0GPS-SECRET")
    plain = jpeg()
    frame_end = len(plain) - 2
    scan = segment(0xDA, b"\x01\x01\x00\x00\x3f\x00") + b"\x12\xff\x00\x34\xff\xd0\x56"
    dirty = (plain[:2] + exif + segment(0xFE, b"GPS-SECRET") + plain[2:frame_end] + segment(0xED, b"GPS-SECRET") + scan + exif + b"\xff\xd9"
             + b"\xff\xd8" + exif + b"\xff\xd9")   # a second picture stuck on the end, as some phones do
    creator.add_photo(cid, upload(dirty))
    (path,) = stored(creator, cid)
    assert path.read_bytes() == plain[:frame_end] + scan + b"\xff\xd9"


@pytest.mark.parametrize("progressive", [False, True])
def test_a_real_jpeg_still_opens_once_stripped(progressive):
    Image = pytest.importorskip("PIL.Image")
    picture = Image.effect_noise((64, 48), 90).convert("RGB")
    exif = Image.Exif()
    exif[0x010E] = "GPS-SECRET"
    raw = io.BytesIO()
    picture.save(raw, "JPEG", progressive=progressive, exif=exif)
    clean = cc._photo(base64.b64encode(raw.getvalue()).decode())
    assert b"GPS-SECRET" in raw.getvalue() and b"GPS-SECRET" not in clean
    stripped, original = Image.open(io.BytesIO(clean)), Image.open(io.BytesIO(raw.getvalue()))
    assert stripped.tobytes() == original.tobytes() and not stripped.getexif()


def test_the_reader_asks_ollama_for_the_schema(monkeypatch):
    seen = {}

    def fake(req, timeout):
        seen.update(url=req.full_url, body=json.loads(req.data), timeout=timeout)
        return io.BytesIO(json.dumps({"message": {"content": json.dumps(READ)}}).encode())

    monkeypatch.setattr(cc.urllib.request, "urlopen", fake)
    assert cc.ollama_vision("http://ollama:1/")("aW1n", "look", {"type": "object"}) == READ
    assert seen["url"] == "http://ollama:1/api/chat" and seen["timeout"] >= 120
    assert seen["body"] == {"model": "qwen3-vl:4b", "stream": False, "format": {"type": "object"}, "options": {"temperature": 0},
                            "messages": [{"role": "user", "content": "look", "images": ["aW1n"]}]}


@pytest.mark.parametrize("words", ["lingerie, sexy, cleavage", "bikini, seductive"])
def test_from_photo_characters_refuse_revealing_words_on_every_render(shot, comfy, words):
    creator, cid, _ = shot
    creator.generate(cid)
    render(creator, comfy)
    creator.pick(cid, 1, 1)
    for call in (lambda: creator.generate(cid, words), lambda: creator.vary(cid, 1, 1, "subtle", words),
                 lambda: creator.generate_from_photo(cid, words)):
        with pytest.raises(BadRequest, match="revealing way"):
            call()
    with pytest.raises(BadRequest, match="revealing way"):
        creator.update_answers(cid, {**VEX, "outfit": words})
    record = creator._load(cid)   # as if saved before the photo was added
    record["answers"]["outfit"] = words
    creator._save(record)
    for call in (lambda: creator.generate(cid), lambda: creator.vary(cid, 1, 1, "subtle"),
                 lambda: creator.generate_from_photo(cid), lambda: creator.lock(cid)):
        with pytest.raises(BadRequest, match="revealing way"):
            call()
    assert creator.get(cid)["status"] == "draft" and creator.get(cid)["photos"] == 1


def test_a_note_on_the_picked_round_is_checked_for_the_sheets(shot, comfy):
    creator, cid, _ = shot
    plain = creator.create("player", GOOD, by_owner=False)["id"]
    creator.generate(plain, "bikini")   # fine without a photo
    render(creator, comfy)
    creator.pick(plain, 1, 1)
    creator.add_photo(plain, upload())
    with pytest.raises(BadRequest, match="revealing way"):
        creator.lock(plain)


def test_from_photo_renders_keep_swimwear_out(shot, comfy):
    creator, cid, _ = shot
    creator.generate(cid)
    creator.tick()
    assert "lingerie, bikini, swimsuit" in text(comfy.submitted[-1], "7")


def test_what_must_never_be_there_is_not_asked_for(shot, comfy):
    creator, cid, _ = shot
    creator.read_photo(cid)
    for never, shown in ((["glasses"], "glasses"), (["facial hair"], "facial hair")):
        creator.update_answers(cid, {**VEX, "never": never})
        with pytest.raises(BadRequest, match=f"Your photo shows {shown}, but you chose never {shown}: change one of them."):
            creator.generate_from_photo(cid)
    creator.vision.answer = {**READ, "glasses": False, "facial_hair": "none"}
    creator.read_photo(cid)
    creator.update_answers(cid, {**VEX, "never": ["glasses", "facial hair"]})
    pos = photo_prompt(creator, comfy, cid)
    assert "black hair" in pos and "glasses" not in pos and "beard" not in pos


@pytest.mark.parametrize("error", [http.client.IncompleteRead(b""), RecursionError()])
def test_a_broken_answer_from_the_reader_can_be_skipped(shot, error):
    creator, cid, _ = shot
    creator.vision.answer = error
    with pytest.raises(cc.VisionDown):
        creator.read_photo(cid)


def test_one_vanished_file_does_not_end_the_sweep(shot, monkeypatch, capsys):
    creator, _, inputs = shot
    for name in ("a.jpg", "b.jpg", "c.jpg"):
        (inputs / name).write_bytes(b"x")
        os.utime(inputs / name, (0, 0))
    real, seen = cc.Path.is_file, []

    def flaky(path):
        if path.parent == inputs and not seen:
            seen.append(path)
            raise FileNotFoundError(2, "gone")
        return real(path)

    monkeypatch.setattr(cc.Path, "is_file", flaky)
    creator.purge(creator.now())
    assert list(inputs.iterdir()) == seen


def test_only_a_nw_photos_folder_is_swept(tmp_path, comfy, capsys):
    (tmp_path / "old.jpg").write_bytes(b"x")
    os.utime(tmp_path / "old.jpg", (0, 0))
    creator = cc.Creator(tmp_path / "state", comfy, comfy_input=tmp_path)
    creator.purge(creator.now())
    assert (tmp_path / "old.jpg").exists() and capsys.readouterr().err.count("\n") == 1


def finish_with_file(creator, comfy):
    """Render the next item, leaving ComfyUI's output file on disk next to someone else's."""
    creator.tick()
    name = f"{comfy.current}.png"
    (creator.comfy_output / name).write_bytes(b"x")
    comfy.finish()
    creator.tick()


def test_fetched_pictures_leave_comfyui(shot, comfy):
    creator, cid, _ = shot
    (creator.comfy_output / "bystander.png").write_bytes(b"x")
    creator.generate_from_photo(cid)
    finish_with_file(creator, comfy)
    assert [p.name for p in creator.comfy_output.iterdir()] == ["bystander.png"]
    assert comfy.forgotten == ["c1"]


def test_sheets_of_a_photo_character_leave_comfyui_too(shot, comfy):
    creator, cid, _ = shot
    creator.generate(cid)
    render(creator, comfy)
    creator.pick(cid, 1, 1)
    creator.lock(cid)
    comfy.forgotten.clear()
    finish_with_file(creator, comfy)
    assert not list(creator.comfy_output.iterdir()) and len(comfy.forgotten) == 1
    assert len(creator.vision.rated) == 4   # the candidates; sheets aren't rated


def test_characters_without_a_photo_are_left_alone(shot, comfy):
    creator, _, _ = shot
    cid = with_round(creator, comfy)
    assert comfy.forgotten == [] and creator.vision.rated == [] and len(creator.get(cid)["rounds"]) == 1


def test_a_failed_cleanup_does_not_fail_the_job(shot, comfy, capsys):
    creator, cid, _ = shot
    comfy.forget_error = urllib.error.URLError("down")
    (creator.comfy_output / "c1.png").mkdir()   # can't be unlinked
    creator.generate_from_photo(cid)
    render(creator, comfy)
    assert len(creator.get(cid)["rounds"][0]["images"]) == 4
    err = capsys.readouterr().err
    assert "wasn't removed" in err and cid not in err


def test_an_unsafe_candidate_is_drawn_once_more_with_a_new_seed(shot, comfy):
    creator, cid, _ = shot
    creator.vision.ratings = [{"clothed": False, "suggestive": False}]
    creator.generate_from_photo(cid)
    render(creator, comfy)
    seeds = [wf["3"]["inputs"]["seed"] for wf in comfy.submitted]
    images = creator.get(cid)["rounds"][0]["images"]
    assert len(seeds) == 5 and seeds[1] != seeds[0] and len(images) == 4
    assert [wf["113"]["inputs"]["seed"] for wf in comfy.submitted] == seeds   # the face edit is reseeded too
    assert images[0].endswith(f"-{seeds[1]}.png") and creator.image_path(cid, images[0])
    assert creator.vision.rated[0][1]["required"] == ["clothed", "suggestive"]


@pytest.mark.parametrize("ratings,renders", [
    ([{"clothed": True, "suggestive": True}] * 2, 5),
    ([{"clothed": "yes", "suggestive": False}] * 2, 5),
    ([urllib.error.URLError("down")], 4),
    ([{"clothed": True}], 4),
], ids=["twice-suggestive", "not-a-boolean", "reader-down", "half-an-answer"])
def test_a_candidate_that_cannot_pass_is_dropped(shot, comfy, ratings, renders):
    creator, cid, inputs = shot
    creator.vision.ratings = list(ratings)
    creator.generate_from_photo(cid)
    render(creator, comfy)
    images = creator.get(cid)["rounds"][0]["images"]
    assert len(comfy.submitted) == renders and len(images) == 3 and not list(inputs.iterdir())
    assert sorted(p.name for p in (creator.root / "characters" / cid / "candidates").iterdir()) == sorted(images)


def test_variations_are_rated_too(shot, comfy):
    creator, cid, _ = shot
    creator.generate(cid)
    render(creator, comfy)
    creator.vary(cid, 1, 1, "subtle")
    render(creator, comfy)
    assert len(creator.vision.rated) == 8


@pytest.mark.parametrize("ratings,renders", [
    ([urllib.error.URLError("down")] * 4, 4),
    ([{"clothed": False, "suggestive": True}] * 8, 8),
], ids=["reader-down", "failed-twice"])
def test_nothing_passing_fails_the_batch_and_retry_draws_again(shot, comfy, ratings, renders):
    creator, cid, inputs = shot
    creator.vision.ratings = list(ratings)
    creator.generate_from_photo(cid)
    render(creator, comfy)
    view = creator.get(cid)
    assert view["rounds"] == [] and not list(inputs.iterdir())
    assert view["queue"]["error"] == (cc.CHECK_DOWN if isinstance(ratings[0], Exception) else cc.UNSAFE)
    assert len(comfy.submitted) == renders
    creator.retry(cid)
    render(creator, comfy)
    seeds = [wf["3"]["inputs"]["seed"] for wf in comfy.submitted]
    assert len(seeds) == renders + 4 and len(set(seeds)) == len(seeds)   # nothing is submitted twice
    images = creator.get(cid)["rounds"][0]["images"]
    assert [int(n.rsplit("-", 1)[1].removesuffix(".png")) for n in images] == seeds[renders:]


def test_the_store_is_not_locked_while_a_picture_is_checked(shot, comfy):
    creator, cid, _ = shot
    free = []

    def vision(*_):
        other = threading.Thread(target=lambda: free.append(creator.get(cid)))
        other.start()
        other.join(2)
        creator.delete(cid)   # and a delete meanwhile leaves nothing behind
        return SAFE

    creator.generate_from_photo(cid)
    creator.vision = vision
    render(creator, comfy)
    assert free and not (creator.root / "characters" / cid).exists() and creator._jobs() == []


def test_comfy_forget_deletes_the_history_entry(monkeypatch):
    seen = {}

    def fake(req, timeout):
        seen.update(url=req.full_url, body=json.loads(req.data), method=req.get_method())
        return io.BytesIO(b"")

    monkeypatch.setattr(cc.urllib.request, "urlopen", fake)
    Comfy("http://comfy:1", "http://ollama:1").forget("p1")
    assert seen == {"url": "http://comfy:1/history", "body": {"delete": ["p1"]}, "method": "POST"}


@pytest.mark.parametrize("state", ["waiting", "rendering", "failed"])
def test_adding_a_photo_drops_what_was_queued_before_it(photo, comfy, state):
    creator, cid, _, _ = photo
    other = creator.create("player", GOOD, by_owner=False)["id"]
    creator.generate(cid, "bikini")
    creator.generate(other)
    if state != "waiting":
        creator.tick()
    if state == "failed":
        comfy.fail()
        creator.tick()   # fails this one, and starts the other's
    view = creator.add_photo(cid, upload())
    assert view["queue"] is None and [j["character"] for j in creator._jobs()] == [other]
    assert comfy.interrupted == (["c1"] if state == "rendering" else [])


def test_a_refused_photo_leaves_the_queue_alone(photo):
    creator, cid, _, _ = photo
    creator.generate(cid)
    with pytest.raises(BadRequest):
        creator.add_photo(cid, upload(b"GIF89a"))
    assert creator.get(cid)["queue"]["position"] == 1


# Picture sessions: the player's face in pictures they upload.

BOX = [0.4, 0.2, 0.6, 0.45]


def picture_upload(data=None, box=BOX):
    return {"picture": base64.b64encode(jpeg(1600, 1200) if data is None else data).decode(), "box": box}


def face_upload(data=None):
    return {"photo": base64.b64encode(jpeg() if data is None else data).decode()}


@pytest.fixture
def session(shot):
    creator, _, inputs = shot
    pid = creator.create_session({"consent": CONSENT})["id"]
    creator.add_face(pid, face_upload())
    creator.add_picture(pid, picture_upload())
    return creator, pid, inputs


def pdir(creator, pid):
    return creator.root / "pictures" / pid


@pytest.mark.parametrize("consent", [None, {}, {**CONSENT, "adult": False}, {**CONSENT, "stored": 1}])
def test_a_picture_session_needs_full_consent(shot, consent):
    creator = shot[0]
    with pytest.raises(BadRequest, match="agree"):
        creator.create_session({"consent": consent})
    assert not list((creator.root / "pictures").glob("*"))


def test_a_picture_session_is_not_a_character(session):
    creator, pid, _ = session
    view = creator.get_session(pid)
    assert view["kind"] == "picture" and view["faces"] == 1 and view["days_left"] == 30 and view["consent_at"]
    assert pid not in [c["id"] for c in creator.list_all()]
    for call in (creator.get, creator.generate, creator.lock, creator.delete, creator.retry):
        with pytest.raises(KeyError):
            call(pid)
    cid = creator.create("player", GOOD, by_owner=False)["id"]
    with pytest.raises(KeyError):
        creator.get_session(cid)


def test_three_faces_and_three_pictures_at_most(session):
    creator, pid, _ = session
    for _ in range(2):
        creator.add_face(pid, face_upload())
        creator.add_picture(pid, picture_upload())
    with pytest.raises(BadRequest, match="at most"):
        creator.add_face(pid, face_upload())
    with pytest.raises(BadRequest, match="at most"):
        creator.add_picture(pid, picture_upload())
    assert len(list((pdir(creator, pid) / "photos").iterdir())) == 3
    assert len(list((pdir(creator, pid) / "pictures").iterdir())) == 3


def test_picture_and_face_size_rules(session):
    creator, pid, _ = session
    creator.add_picture(pid, picture_upload(jpeg(2048, 2048, pad=2_500_000)))
    for data in (jpeg(2049, 100), jpeg(pad=3_000_001), b"nope"):
        with pytest.raises(BadRequest):
            creator.add_picture(pid, picture_upload(data))
    for data in (jpeg(1025, 100), jpeg(pad=1_500_001)):
        with pytest.raises(BadRequest):
            creator.add_face(pid, face_upload(data))


@pytest.mark.parametrize("box", [None, "box", [0, 0, 1], [0, 0, 1, "1"], [0, 0, 1, True], [0.5, 0, 0.5, 1], [0.6, 0, 0.5, 1],
                                 [-0.1, 0, 1, 1], [0, 0, 1.1, 1], [0, 0, 0.019, 1], [0, 0, 1, 0.019],
                                 [float("nan"), 0, 1, 1]])
def test_a_bad_face_box_is_refused(session, box):
    creator, pid, _ = session
    with pytest.raises(BadRequest, match="box"):
        creator.add_picture(pid, picture_upload(box=box))
    assert len(creator.get_session(pid)["pictures"]) == 1


def test_make_draws_three_tries_per_picture_from_the_chosen_face(session, comfy):
    creator, pid, inputs = session
    second = jpeg(320, 320)
    creator.add_face(pid, face_upload(second))
    creator.add_picture(pid, picture_upload())
    for bad in (2, -1, True, "0"):
        with pytest.raises(BadRequest):
            creator.make(pid, face=bad)
    assert creator.make(pid, face=1)["queue"]["position"] == 1
    render(creator, comfy)
    assert len(comfy.submitted) == 6
    for wf in comfy.submitted:
        picture, face = (wf[n]["inputs"]["image"] for n in ("40", "41"))
        assert re.fullmatch(r"nw_photos/[0-9a-f]{32}\.jpg", picture) and re.fullmatch(r"nw_photos/[0-9a-f]{32}\.jpg", face)
        assert comfy.uploads[picture.split("/")[1]] == jpeg(1600, 1200) and comfy.uploads[face.split("/")[1]] == second
        assert wf["67"]["inputs"]["filename_prefix"] == "character_creator/f"
    view = creator.get_session(pid)
    assert [len(p["results"]) for p in view["pictures"]] == [3, 3] and view["queue"] is None
    assert not list(inputs.iterdir()) and len(comfy.forgotten) == 6
    for name in view["pictures"][0]["results"]:
        assert creator.session_image(pid, name).read_bytes().startswith(b"PNG:")


def test_make_needs_a_face_and_a_picture(shot):
    creator = shot[0]
    pid = creator.create_session({"consent": CONSENT})["id"]
    with pytest.raises(BadRequest, match="face"):
        creator.make(pid)
    creator.add_face(pid, face_upload())
    with pytest.raises(BadRequest, match="picture"):
        creator.make(pid)


def test_a_try_is_rerolled_once_then_dropped_and_a_picture_can_have_nothing(session, comfy):
    creator, pid, _ = session
    creator.add_picture(pid, picture_upload())
    creator.vision.ratings = [{"clothed": False, "suggestive": False}] * 3   # every try of the first picture: no re-roll
    creator.make(pid)
    render(creator, comfy)
    assert len(comfy.submitted) == 6
    seeds = [wf["13"]["inputs"]["seed"] for wf in comfy.submitted]
    assert len(set(seeds)) == 6
    first, second = creator.get_session(pid)["pictures"]
    assert first["results"] == [] and first["nothing_passed"]
    assert len(second["results"]) == 3 and not second["nothing_passed"]
    creator.make(pid, picture=0)   # Retry, for that picture alone
    render(creator, comfy)
    assert len(comfy.submitted) == 9
    first, again = creator.get_session(pid)["pictures"]
    assert len(first["results"]) == 3 and not first["nothing_passed"] and again == second


def test_an_unchecked_result_is_never_kept(session, comfy):
    creator, pid, _ = session
    creator.vision.ratings = [OSError("down")] * 3
    creator.make(pid)
    render(creator, comfy)
    view = creator.get_session(pid)
    assert view["queue"]["error"] == cc.CHECK_DOWN and not view["pictures"][0]["nothing_passed"]
    assert not list(pdir(creator, pid).glob("candidates/*"))
    creator.retry_session(pid)
    render(creator, comfy)
    assert len(creator.get_session(pid)["pictures"][0]["results"]) == 3


def test_keeping_a_result_saves_it_from_the_next_make(session, comfy):
    creator, pid, _ = session
    creator.make(pid)
    render(creator, comfy)
    old = creator.get_session(pid)["pictures"][0]["results"]
    with pytest.raises(BadRequest):
        creator.keep(pid, "r1-c1-1.png")
    assert creator.keep(pid, old[1])["pictures"][0]["kept"] == [old[1]]
    creator.make(pid)
    render(creator, comfy)
    new = creator.get_session(pid)["pictures"][0]["results"]
    assert new[0] == old[1] and len(new) == 4
    assert sorted(p.name for p in (pdir(creator, pid) / "candidates").iterdir()) == sorted(new)
    with pytest.raises(KeyError):
        creator.session_image(pid, old[0])


def test_a_failed_picture_batch_can_be_retried(session, comfy):
    creator, pid, inputs = session
    with pytest.raises(BadRequest):
        creator.retry_session(pid)
    creator.make(pid)
    creator.tick()
    comfy.fail()
    creator.tick()
    assert creator.get_session(pid)["queue"]["error"] and not list(inputs.iterdir())
    creator.retry_session(pid)
    render(creator, comfy)
    assert len(creator.get_session(pid)["pictures"][0]["results"]) == 3


def test_the_owner_list_is_ids_dates_and_counts_only(session, comfy):
    creator, pid, _ = session
    creator.make(pid)
    render(creator, comfy)
    assert creator.list_sessions() == [{"id": pid, "created": creator.now(), "faces": 1, "pictures": 1, "results": 3}]
    (pdir(creator, pid) / "session.json").write_text("{")
    assert creator.list_sessions() == [{"id": pid, "damaged": True}]


def test_deleting_a_session_removes_everything_and_stops_its_render(session, comfy):
    creator, pid, inputs = session
    creator.make(pid)
    creator.tick()
    creator.delete_session(pid)
    assert not pdir(creator, pid).exists() and not list(inputs.iterdir()) and creator._jobs() == []
    assert comfy.interrupted == ["c1"]
    with pytest.raises(KeyError):
        creator.delete_session(pid)


def test_a_session_goes_after_30_days(session):
    creator, pid, _ = session
    creator.make(pid)
    creator.purge(creator.now())
    assert pdir(creator, pid).exists()
    creator.now.day = 29
    creator.purge(creator.now())
    assert pdir(creator, pid).exists()
    creator.now.day = 30
    creator.purge(creator.now())
    assert not pdir(creator, pid).exists() and creator._jobs() == []


@pytest.mark.parametrize("damage", ["{", "[]", "{}"])
def test_purge_removes_a_session_it_cant_date(session, damage):
    creator, pid, _ = session
    (pdir(creator, pid) / "session.json").write_text(damage)
    creator.purge(creator.now())
    assert not pdir(creator, pid).exists()


def old_and_new(folder, now):
    folder.mkdir(exist_ok=True)
    stamp = dt.datetime.fromisoformat(now).timestamp()
    (folder / "sub").mkdir()
    for name, age in (("old.png", 3601), ("new.png", 3599), ("sub/old.png", 9999)):
        (folder / name).write_bytes(b"x")
        os.utime(folder / name, (stamp - age, stamp - age))
    return lambda: sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file())


def test_the_hourly_purge_sweeps_old_renders_but_never_below_the_folder(tmp_path, comfy):
    today = Today()
    creator = cc.Creator(tmp_path / "state", comfy, now=today, comfy_output=tmp_path / "character_creator")
    left = old_and_new(tmp_path / "character_creator", today())
    creator.purge(today())
    assert left() == ["new.png", "sub/old.png"]


def test_an_output_folder_with_another_name_is_not_swept(tmp_path, comfy, capsys):
    today = Today()
    creator = cc.Creator(tmp_path / "state", comfy, now=today, comfy_output=tmp_path / "output")
    left = old_and_new(tmp_path / "output", today())
    creator.purge(today())
    assert left() == ["new.png", "old.png", "sub/old.png"]
    assert "COMFY_OUTPUT" in capsys.readouterr().err


def test_the_next_batch_removes_result_files_nothing_lists(session, comfy):
    creator, pid, _ = session
    creator.make(pid)
    creator.tick()
    comfy.finish()
    creator.tick()   # one result saved, then the batch is failed and replaced
    creator.tick()
    comfy.fail()
    creator.tick()
    assert list(pdir(creator, pid).glob("candidates/*"))
    creator.make(pid)
    render(creator, comfy)
    assert sorted(p.name for p in pdir(creator, pid).glob("candidates/*")) == \
        sorted(creator.get_session(pid)["pictures"][0]["results"])


def test_a_remake_that_passes_nothing_says_so_and_keeps_the_old_results(session, comfy):
    creator, pid, _ = session
    creator.make(pid)
    render(creator, comfy)
    old = creator.get_session(pid)["pictures"][0]["results"]
    creator.vision.ratings = [{"clothed": False, "suggestive": False}] * 3
    creator.make(pid)
    render(creator, comfy)
    picture = creator.get_session(pid)["pictures"][0]
    assert picture["nothing_passed"] and picture["results"] == old
    creator.make(pid)
    render(creator, comfy)
    assert not creator.get_session(pid)["pictures"][0]["nothing_passed"]


@pytest.mark.parametrize("what", ["session", "character"])
def test_deleting_forgets_a_finished_render_that_was_never_fetched(session, comfy, what):
    creator, pid, _ = session
    if what == "session":
        creator.make(pid)
        delete = creator.delete_session
    else:
        pid = creator.create("player", {**GOOD, "skin": "tan"}, by_owner=False)["id"]
        creator.add_photo(pid, upload())
        creator.generate_from_photo(pid)
        delete = creator.delete
    creator.tick()
    comfy.finish()
    output = creator.comfy_output / "c1.png"
    output.write_bytes(b"x")
    delete(pid)
    assert comfy.forgotten == ["c1"] and not output.exists()


@pytest.mark.parametrize("what", ["session", "character"])
def test_a_damaged_queue_doesnt_stop_a_delete(session, what):
    creator, pid, _ = session
    if what == "session":
        folder, delete = pdir(creator, pid), creator.delete_session
    else:
        pid = creator.create("player", GOOD, by_owner=False)["id"]
        folder, delete = creator.root / "characters" / pid, creator.delete
    creator.queue_file.write_text("{")
    delete(pid)
    assert not folder.exists()


def test_six_kept_results_per_picture_and_removing_one(session, comfy):
    creator, pid, _ = session
    for _ in range(3):
        creator.make(pid)
        render(creator, comfy)
        for name in creator.get_session(pid)["pictures"][0]["results"]:
            picture = creator.get_session(pid)["pictures"][0]
            if name not in picture["kept"] and len(picture["kept"]) < 6:
                creator.keep(pid, name)
    picture = creator.get_session(pid)["pictures"][0]
    assert len(picture["kept"]) == 6
    extra = next(n for n in picture["results"] if n not in picture["kept"])
    with pytest.raises(BadRequest, match="remove one first"):
        creator.keep(pid, extra)
    gone = picture["kept"][0]
    after = creator.remove_result(pid, gone)["pictures"][0]
    assert gone not in after["results"] + after["kept"] and not (pdir(creator, pid) / "candidates" / gone).exists()
    assert extra in creator.keep(pid, extra)["pictures"][0]["kept"]
    with pytest.raises(BadRequest):
        creator.remove_result(pid, gone)


# Final review fixes.

@pytest.mark.parametrize("ending", ["job ends", "delete"])
def test_a_variation_of_a_photo_character_leaves_no_copy(shot, comfy, ending):
    creator, cid, inputs = shot
    creator.generate_from_photo(cid)
    render(creator, comfy)
    creator.vary(cid, 1, 1, "subtle")
    creator.tick()
    assert comfy.submitted[-1]["40"]["inputs"]["image"].startswith("nw_photos/") and len(list(inputs.iterdir())) == 1
    creator.delete(cid) if ending == "delete" else render(creator, comfy)
    assert not list(inputs.iterdir())


@pytest.mark.parametrize("verdict,error,words", [
    ({"clothed": False, "suggestive": False}, BadRequest, "fully clothed"),
    ({"clothed": True, "suggestive": True}, BadRequest, "fully clothed"),
    (OSError("down"), cc.VisionDown, "try again later"),
])
def test_an_uploaded_picture_is_checked_first(session, verdict, error, words):
    creator, pid, _ = session
    creator.vision.ratings = [verdict]
    creator.vision.timeouts.clear()
    with pytest.raises(error, match=words):
        creator.add_picture(pid, picture_upload())
    assert len(creator.get_session(pid)["pictures"]) == 1 and len(list((pdir(creator, pid) / "pictures").iterdir())) == 1
    assert creator.vision.timeouts == [cc.VISION_SECONDS]


def test_nothing_is_queued_while_the_vision_model_is_down(shot, comfy):
    creator, cid, _ = shot
    pid = creator.create_session({"consent": CONSENT})["id"]
    creator.add_face(pid, face_upload())
    creator.add_picture(pid, picture_upload())
    creator.vision.up = lambda: False
    for call in (lambda: creator.generate_from_photo(cid), lambda: creator.generate(cid), lambda: creator.make(pid)):
        with pytest.raises(cc.VisionDown, match="try again later"):
            call()
    assert creator._jobs() == []
    with_round(creator, comfy)   # a character without a photo doesn't need it


def test_a_photo_character_cant_save_revealing_answers(shot):
    creator, cid, _ = shot
    with pytest.raises(BadRequest, match="made with a photo"):
        creator.update_answers(cid, {**VEX, "outfit": "bikini"})
    assert "outfit" not in creator.get(cid)["answers"]


def test_the_sweep_leaves_the_copies_of_a_job_in_line(shot, comfy):
    creator, cid, inputs = shot
    creator.generate_from_photo(cid)
    creator.tick()
    (copy,) = inputs.iterdir()
    stray = inputs / "old.jpg"
    stray.write_bytes(b"x")
    for path in (copy, stray):
        os.utime(path, (0, 0))
    creator.purge(creator.now())
    assert copy.exists() and not stray.exists()


def test_deleting_the_photos_drops_the_batch_drawn_from_them(shot, comfy):
    creator, cid, inputs = shot
    creator.generate_from_photo(cid)
    creator.tick()
    view = creator.delete_photos(cid)
    assert view["queue"] is None and creator._jobs() == [] and comfy.interrupted == ["c1"] and not list(inputs.iterdir())


def test_prompts_carry_the_client_id_only_when_there_is_one(monkeypatch):
    sent = []

    def fake(req, timeout):
        sent.append(json.loads(req.data))
        return io.BytesIO(b'{"prompt_id": "p1"}')

    monkeypatch.setattr(cc.urllib.request, "urlopen", fake)
    Comfy("http://comfy:1", "http://ollama:1", client_id="me").submit({})
    Comfy("http://comfy:1", "http://ollama:1").submit({})
    assert sent == [{"prompt": {}, "client_id": "me"}, {"prompt": {}}]


def test_the_vision_model_is_up_only_if_ollama_lists_it(monkeypatch):
    listed = [{"name": cc.VISION_MODEL}]
    monkeypatch.setattr(cc.urllib.request, "urlopen", lambda url, timeout: io.BytesIO(json.dumps({"models": listed}).encode()))
    clock = [1000.0]
    monkeypatch.setattr(cc.time, "monotonic", lambda: clock[0])
    up = cc.ollama_vision("http://ollama:1").up
    assert up()
    listed.clear()
    assert up()   # cached for 30 s: it runs under the store lock
    clock[0] += 31
    assert not up()
