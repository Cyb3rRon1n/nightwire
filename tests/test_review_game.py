from narrator.ties import Tie
from narrator.world import kuroshio
from tools.review.game import card_html, checks_html, ledger, page


def test_ties_show_both_ways_and_secrets_wait_for_a_tap():
    ties = (Tie("Rin", "Ayame", "owes", "strong", True, "a debt from the docks"), Tie("Mama Sato", "Rin", "shelters", "weak", False, "a back room"))
    html = ledger(ties)
    assert html.count("a debt from the docks") == 2  # under Rin and under Ayame
    assert html.count("Secret tie · tap to show") == 2
    assert "<option" in html and html.count("<ul") == 3  # Ayame, Mama Sato, Rin


def test_a_cards_secret_sentence_sits_behind_a_tap():
    html = card_html("Runs the izakaya. Secret: she pays both gangs. Voice: warm, scolding.")
    assert '<details class="secret"><summary>Secret · tap to show</summary>Secret: she pays both gangs.</details>' in html
    assert html.startswith("Runs the izakaya.") and html.endswith("Voice: warm, scolding.")


def test_checks_score_the_latest_run_by_arm():
    rows = [{"run": "a", "kind": "ask", "arm": "with", "passed": False}, {"run": "b", "kind": "ask", "arm": "with", "passed": True},
            {"run": "b", "kind": "ask", "arm": "without", "passed": False}]
    html = checks_html(rows)
    assert "Latest run: b" in html and "<td>1/1</td><td>0/1</td>" in html
    assert "No check results" in checks_html([])


def test_the_page_builds_from_the_real_world_and_reads_status_through_the_studio():
    html = page((), kuroshio(), [])
    assert "/svc/nightwire/status" in html and "No game running" in html and "mountTopBar(\"game\"" in html
    assert "Mama Sato" in html
