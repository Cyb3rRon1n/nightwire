import re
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


def test_nothing_accepts_an_upload(page):
    assert 'type="file"' not in page and "FormData" not in page and "'file'" not in page and '"file"' not in page


@pytest.mark.parametrize("path", ["/create/api", "/options", "/characters", "/answers", "/generate", "/vary", "/pick", "/favourite",
                                  "/lock", "/sheet", "/retry", "/image/", "/owner/", "/accept", "/decline"])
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
