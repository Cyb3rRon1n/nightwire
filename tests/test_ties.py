import pytest

from engine.session import Session
from narrator.ties import KINDS, MAX_LINE, kuroshio_ties, parse_ties, ties_line
from narrator.world import kuroshio


def _tie(**over):
    return {"from": "Jun Arakawa", "to": "Kuze-gumi", "kind": "debt", "strength": "strong", "secret": False,
            "what": "eleven years unpaid"} | over


def _session(*present, location=None):
    s = Session(session_id="s")
    s.present, s.location = list(present), location
    return s


def test_shipped_ties_load_and_nobody_is_left_out():
    ends = {end for t in kuroshio_ties() for end in (t.source, t.target)}
    assert {n.name for n in kuroshio().npcs} <= ends


@pytest.mark.parametrize("bad, message", [
    ({"to": "Kuze"}, "not a world name"),           # an alias is not a name: one spelling in the file
    ({"to": "Jun Arakawa"}, "itself"),
    ({"kind": "grudge"}, "kind"),
    ({"strength": "huge"}, "strength"),
    ({"secret": "no"}, "secret"),
    ({"what": ""}, "what"),
    ({"what": "x" * 81}, "what"),
    ({"note": "typo"}, "keys"),
])
def test_a_bad_tie_fails_at_load(bad, message):
    with pytest.raises(ValueError, match=message):
        parse_ties({"tie": [_tie(**bad)]}, kuroshio())


def test_the_same_tie_twice_fails():
    with pytest.raises(ValueError, match="twice"):
        parse_ties({"tie": [_tie(), _tie(what="again")]}, kuroshio())


def test_only_ties_of_the_people_here():
    line = ties_line(_session("Saeko Kirigaya"), "I wait.")
    assert "Saeko Kirigaya" in line and "Kuze-gumi" in line
    assert "Mei Lan" not in line and "Akira" not in line


def test_a_named_person_counts_and_nobody_gives_no_line():
    assert "Mitsu" in ties_line(_session(), "Where can I find Mei Lan?")
    assert ties_line(_session(), "I wait.") == ""


def test_a_tie_between_two_people_in_the_scene_comes_first():
    line = ties_line(_session("Mama Sato", "Tomo Kashiwagi"), "I wait.")
    first = line.splitlines()[1]
    assert "Mama Sato" in first and "Tomo Kashiwagi" in first


def test_a_place_in_the_scene_brings_its_owner():
    assert "Isurugi" in ties_line(_session(location="Harbor danchi"), "I wait.")


def test_secrets_are_marked():
    line = ties_line(_session("Kenji Moro"), "I wait.")
    assert any("Wataru Ono" in row and "secret" in row.lower() for row in line.splitlines())


def test_the_line_stays_inside_its_budget_whoever_is_here():
    for a in kuroshio().npcs:
        for b in kuroshio().npcs:
            assert len(ties_line(_session(a.name, b.name), "Hoshikawa and the Kuze-gumi?")) <= MAX_LINE


def test_every_kind_is_used():
    assert {t.kind for t in kuroshio_ties()} == set(KINDS)


def test_the_narrator_is_told_the_ties():
    from server.narration import _build_messages
    content = _build_messages(_session("Rin Kageyama"), "Who do you owe?", 8192)[0]["content"]
    assert "Who owes whom" in content and "Ayame Tsuda" in content
    assert content.index("Who owes whom") < content.index("Player action:")


def test_the_check_asks_only_what_the_ledger_answers():
    import re
    from tools.ties_check import ASK, LEAK, passed
    for _, who, where, action, pattern in ASK:
        line = ties_line(_session(*([who] if who else []), location=where), action)
        assert re.search(pattern, line, re.I), action
        assert not re.search(pattern, action, re.I), action  # the question never gives the answer away
    assert passed("ask", "kuze", "The Kuze-gumi.") and not passed("leak", LEAK[0][4], "I pay protection.")
