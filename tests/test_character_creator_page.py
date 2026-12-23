import re
import shutil
import subprocess
import tomllib
from pathlib import Path

import pytest

REPO = Path(__file__).parent.parent
PAGE = REPO / "tools" / "character_creator.html"


@pytest.fixture
def page():
    return PAGE.read_text()


def test_page_ships_as_package_data():
    assert PAGE.is_file()
    config = tomllib.loads((REPO / "pyproject.toml").read_text())
    assert "character_creator.html" in config["tool"]["setuptools"]["package-data"]["tools"]


def test_page_depends_on_nothing_outside_itself(page):
    assert "window.claude" not in page
    assert not re.search(r"""\bsrc\s*=\s*["']?(https?:)?//""", page)
    assert not re.search(r"""href\s*=\s*["']?(https?:)?//""", page)
    assert "http://" not in page and "https://" not in page
    assert "@import" not in page and "<script src" not in page and "<link" not in page


def test_player_values_never_become_markup(page):
    for risky in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval("):
        assert risky not in page


def test_the_photo_step_is_absent_with_photos_off(page):
    assert 'options.photos && kind === "player"' in page                     # the form step
    assert 'options.photos && record.kind === "player"' in page              # the panel on the character
    assert page.count('type: "file"') == 1 and page.count("photoPanel(") == 3   # one upload field, reached only those two ways
    assert "count: options.photos && record ? record.photos : 0" in page     # a saved photo shows nothing either
    assert '!options.photos ? null : el("div", {class: "row"}, el("button", {class: "go", text: "Make from my photo"' in page


@pytest.mark.parametrize("name", ["character_creator.html", "face_picture.html"])
def test_consent_comes_before_any_upload(name):
    text = (REPO / "tools" / name).read_text()
    stored = {"character_creator.html": "I understand it is stored up to 30 days and deleted at lock-in or when I press Delete.",
              "face_picture.html": "I understand it is stored up to 30 days, and deleted when I press Delete everything."}
    for words in ("This is my own face.", "I am 18 or older.", stored[name]):
        assert words in text
    assert 'imageOrientation: "from-image"' in text and '"image/jpeg"' in text


def test_skin_tone_is_never_taken_from_the_photo(page):
    assert not re.search(r"values\.skin\s*=(?!=)|values\[.skin.\]|skin:", page)   # read, never written


def test_a_photo_start_asks_for_the_players_skin_tone(page):
    assert 'const SKIN_NEEDED = "Needed for a photo start: we never guess it from your photo.";' in page
    assert 'q.id === "skin" && photo.read ? SKIN_NEEDED : q.hint' in page and "photo.read = true;" in page
    # before anything is sent, in the server's own words
    check = 'if (photo.count && !values.skin) return say(message, "Choose a skin tone first: we never guess it from your photo.", true);'
    assert check in page and page.index(check) < page.index("await onSubmit(values, photo);")


def test_lock_in_of_a_photo_character_says_sheets_come_from_the_answers(page):
    assert "record.from_photo" in page and "Sheets are drawn from your answers; write the look you kept into them." in page


def shared(text):
    return text[text.index("/* ---------- Photos:"):text.index("/* ---------- Photos: end of the shared block")]


def test_both_pages_prepare_photos_the_same_way(page):
    assert shared(page) == shared((REPO / "tools" / "face_picture.html").read_text())


def test_face_page_keeps_the_page_rules():
    face = (REPO / "tools" / "face_picture.html").read_text()
    for risky in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "confirm(", "alert(", "<script src", "<link",
                  "http://", "https://"):
        assert risky not in face
    for rule in ('name="viewport"', 'content="no-referrer"', "#ff4fa3", "?s=", "nothing_passed", "Delete everything",
                 "/face`", "/picture`", "/make`", "/keep`", "/remove`", "/retry`", "picture: i"):
        assert rule in face


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_box_fractions_size_and_quality(page):
    pure = "".join(re.findall(r"/\* pure: start.*?\*/(.*?)/\* pure: end \*/", page, re.S))
    pure += re.findall(r"/\* pure: start \*/(.*?)/\* pure: end \*/", (REPO / "tools" / "face_picture.html").read_text(), re.S)[-1]
    script = 'const EXTRA_TAGS = ["glasses", "beard"];\n' + pure + r"""
const assert = require("assert");
assert.deepStrictEqual(fitSize(4000, 3000, 1024), [1024, 768]);
assert.deepStrictEqual(fitSize(800, 600, 1024), [800, 600]);
assert.deepStrictEqual(boxFrom([0.6, 0.7], [0.2, 0.1], 1000, 1000), [0.2, 0.1, 0.6, 0.7]);   // dragged backwards
assert.deepStrictEqual(boxFrom([-1, -1], [2, 2], 10, 10), [0, 0, 1, 1]);                     // dragged off the picture
assert.deepStrictEqual(boxFrom([0.5, 0.5], [0.5, 0.5], 1000, 2000), [0.375, 0.4375, 0.625, 0.5625]);   // a tap
for (const [w, h] of [[2048, 300], [2048, 100], [100, 2048]])   // the server's 2%, whatever the shape and wherever the tap
  for (let i = 0; i <= 1000; i++) {
    const [x0, y0, x1, y1] = boxFrom([i / 1000, i / 1000], [i / 1000, i / 1000], w, h);
    assert(0 <= x0 && x0 < x1 && x1 <= 1 && 0 <= y0 && y0 < y1 && y1 <= 1 && x1 - x0 >= 0.02 && y1 - y0 >= 0.02, `${w}x${h} ${i}`);
  }
assert.deepStrictEqual(headBox(100, 200), [0, 0.1, 1, 0.6]);      // portrait: full width, near the top
assert.deepStrictEqual(headBox(200, 100), [0.25, 0, 0.75, 1]);   // landscape: the middle
assert.deepStrictEqual(consentBody({own_face: true, adult: false}), {own_face: true, adult: false, stored: false});
assert.strictEqual(batchNote(null), "");
assert(batchNote({position: 1}).includes("being made") && batchNote({position: null}).includes("failed"));
assert.deepStrictEqual(lookFromTags(["black hair", "short hair", "green eyes", "glasses"]),
  {hair: "black hair, short hair", eyes: "green eyes", face_extras: "glasses"});
assert.strictEqual(dropNever("glasses, beard, red lipstick", ["glasses", "facial hair"]), "red lipstick");
(async () => {
  const tried = [];
  const blob = await encodeUnder(async (w, h, q) => { tried.push([w, q]); return {size: w * h * q}; }, 1000, 1000, 600000);
  assert(blob.size <= 600000);
  assert.deepStrictEqual(tried[0], [1000, 0.9]);                    // best first
  assert.deepStrictEqual(tried[tried.length - 1], [1000, 0.6]);     // quality gives way before size
  assert((await encodeUnder(async (w, h) => ({size: w * h}), 1000, 1000, 500000)).size <= 500000);
  await assert.rejects(encodeUnder(async () => ({size: 9}), 1000, 1000, 1));
})().catch(e => { console.error(e); process.exit(1); });
"""
    run = subprocess.run(["node", "-e", script], capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    for name in ("toJpeg(bitmap, crop, 1024, 1500000)", "consentBody(ticks)"):
        assert name in page
    assert "toJpeg(original, null, 2048, 3000000)" in (REPO / "tools" / "face_picture.html").read_text()


@pytest.mark.parametrize("path", ["/create/api", "/options", "/characters", "/answers", "/generate", "/vary", "/pick", "/favourite",
                                  "/lock", "/sheet", "/retry", "/image/", "/photo`", "/read_photo", "/generate_photo", "/owner/", "/accept", "/decline"])
def test_every_api_path_is_used(page, path):
    assert path in page


def test_page_offers_never_as_a_choice_list(page):
    assert '"multi"' in page and 'type: "checkbox"' in page


def test_delete_says_what_it_removes_and_what_may_remain(page):
    assert "from the creator" in page and "image generator" in page and "cleaned up" in page


def test_task_6_keeps_private_links_out_of_nginx_logs():
    plan = (REPO / "docs/superpowers/plans/2026-11-01-character-creator.md").read_text()
    step = next(line for line in plan.splitlines() if "Add nginx routes" in line)
    assert step.count("access_log off;") == 2


def test_page_marks_damaged_entries_with_a_delete(page):
    assert "c.damaged" in page and "Damaged" in page


def test_page_warns_before_lock_in(page):
    assert "lock_warning" in page


def test_page_keeps_the_shared_rules(page):
    for rule in ("#07060d", "#ff4fa3", "#3fd5ff", ":focus-visible", 'name="viewport"', 'content="no-referrer"', "visibilitychange"):
        assert rule in page
    assert "confirm(" not in page and "alert(" not in page   # confirmations happen on the page
    assert "suggest" in page and "/create/owner/" in page and "/create/c/" in page


def test_stats_step_shows_bonus_and_points_left(page):
    assert '["stats", "Stats"]' in page
    for text in ("} left", "through play", "growth_max", "Suggested for", "Choose a role on Basics to set your stats.", "player_only"):
        assert text in page


def test_height_is_a_range_input(page):
    assert 'type: "range"' in page and "cm" in page


def test_no_weight_field(page):
    from tools import character_answers as ca

    assert not any("weight" in (q["id"] + q["label"]).lower() for q in ca.QUESTIONS)
    assert "Weight" not in page and " kg" not in page


def test_outfit_step_has_shuffle_and_two_swaps(page):
    for word in ("outfit", "Shuffle", "Role piece", "up to 2"):
        assert word in page


def test_outfit_falls_back_to_free_text(page):
    assert "looks.length" in page


def test_outfit_step_is_readable_and_stats_pluralise(page):
    for word in ("Role piece: ", "l.pieces", "pl.colours", "Shoes", "Accessory 1", "max-width:100%", "JSON.parse(JSON.stringify(values.outfit_pick))"):
        assert word in page
    assert 'left === 1 ? "point"' in page


def test_form_steps_skip_empty_steps(page):
    assert "const steps = STEPS.filter(([id]) => questions.some(q => q.step === id))" in page
    assert "STEPS.length" not in page and "STEPS[" not in page


def test_answer_list_shows_numbers_and_objects(page):
    assert "function answerText(" in page and "`${value} cm`" in page and 'q.kind === "stats"' in page


def test_options_failure_shows_an_error(page):
    assert "Couldn't reach the server" in page and "if (!response.ok) throw" in page


def test_role_piece_only_offered_when_ready(page):
    assert "found.ready" in page


def face_page():
    return (REPO / "tools" / "face_picture.html").read_text()


def test_unticking_consent_drops_the_chosen_photo_and_stops_the_upload(page):
    assert "if (!all) chosen.replaceChildren();" in page and "mustAgree();" in page
    for text in (page, face_page()):
        assert "consentBody(ticks)" in text and "consentBody()" not in text
        assert 'if (!agreed) throw new Error("Tick all three boxes first.")' in text


def test_the_box_canvas_stays_small_enough_for_a_phone(page):
    for text in (page, face_page()):
        assert "fitSize(bitmap.width, bitmap.height, 2048)" in text and 'el("canvas", {width: bitmap.width' not in text


def test_a_photo_can_be_chosen_again_and_starts_on_the_head(page):
    for text, field in ((page, "file"), (face_page(), "input")):
        assert f'{field}.value = "";' in text and "Use whole photo" not in text
        assert "onBox(picker.place(headBox(bitmap.width, bitmap.height)));" in text


def test_a_new_character_says_why_nothing_is_being_drawn(page):
    assert page.count("`draw-error:${id}`") == 3


def test_the_poll_keeps_a_chosen_photo_and_the_delete_is_confirmed(page):
    assert 'document.querySelector(".chosen canvas")' in page and "!choosing && keyOf(current) !== shownKey" in page
    assert 'await changed("Your photo is deleted.")' in page


def test_face_page_make_button_follows_the_batch():
    face = face_page()
    assert 'id: "make"' in face and 'id: "batch"' in face
    assert "make.disabled = !session.pictures.length || isActive();" in face


def test_face_page_offers_start_again_only_for_a_dead_link():
    face = face_page()
    assert "const gone = error.status === 404;" in face and '"Try again", onclick: () => location.reload()' in face


def test_face_page_takes_only_a_real_session_key():
    from tools.character_creator import TOKEN
    assert f"/{TOKEN.pattern}/.test(wanted" in face_page()
