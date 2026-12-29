"""Faults found in the live game's own records, 2026-12-28."""
from types import SimpleNamespace

from engine.character import CharacterSheet
from engine.session import Session
from narrator import director, memory, mysteries
from narrator.tools import execute_tool
from server.narration import _tidy


def _s(**kw):
    s = Session(session_id="f", **kw)
    s.characters["p1"] = CharacterSheet("p1", "Ruth", "fixer", "streetkid")
    return s


def test_a_solved_mystery_does_not_start_again():
    s = _s(location="Kuroshio Docks")
    crane = next(e for e in director.events() if e["id"] == "crane-jam")
    seen = {}
    for e in director.events():
        if e["id"] != "crane-jam":
            s.events_used[e["id"]] = 0  # only the crane is left to happen
    seen["before"] = (director.pick(s, "p1") or {}).get("id")
    s.clues["crane-jam"] = [t["who"] for t in mysteries.truths()["crane-jam"]["says"]]
    assert mysteries.solved(s, crane["id"])
    assert seen["before"] in ("crane-jam", None) and (director.pick(s, "p1") or {}).get("id") != "crane-jam"


def test_the_nephew_is_mama_satos():
    s = _s()
    execute_tool(s, "remember_npc", {"name": "Mama Sato", "fact": "offered to help find Ruth's nephew in exchange for a favor"})
    assert [f["text"] for f in s.npc_memory["Mama Sato"]] == ["offered to help find their own nephew in exchange for a favor"]
    execute_tool(s, "remember_npc", {"name": "Goro Bessho", "fact": "Ruth's nephew owes him"})
    assert "Ruth's nephew" in s.npc_memory["Goro Bessho"][0]["text"]  # nothing about a nephew on his card


def test_the_same_note_in_other_words_is_kept_once():
    s = _s()
    for t in ("offered to help find the nephew in exchange for a favor; knows Jun owes the Kuze-gumi",
              "offered to help find the nephew in exchange for a favor", "offered to help find the nephew for a favor",
              "offered to help find the nephew in exchange for 2 favors"):
        memory.remember(s, "Mama Sato", t)
    assert [f["text"] for f in s.npc_memory["Mama Sato"]] == [
        "offered to help find the nephew in exchange for a favor; knows Jun owes the Kuze-gumi", "offered to help find the nephew in exchange for 2 favors"]


def test_a_company_is_not_money():
    r = SimpleNamespace(narration=[SimpleNamespace(speaker="Hachi", mood=None, text="It's two ōgane for the trip."),
                                   SimpleNamespace(speaker="narrator", mood=None, text="Two Ōgane patrols pass.")])
    _tidy(r)
    assert [s.text for s in r.narration] == ["It's two thousand yen for the trip.", "Two Ōgane patrols pass."]


def test_the_same_short_line_with_other_stops_is_dropped():
    from server.narration import _drop_repeated_lines
    s = _s(present=["Mei Lan"])
    s.log += ["ruth: > I go to the club stage.", "Mei Lan: You’re late. Again. Sit."]
    seg = lambda who, text: SimpleNamespace(speaker=who, mood=None, text=text)  # noqa: E731
    r = SimpleNamespace(narration=[seg("narrator", "The curtain parts."), seg("Mei Lan", "You're late again. Sit.")])
    assert _drop_repeated_lines(r, s) is False and [x.text for x in r.narration] == ["The curtain parts."]
    assert _drop_repeated_lines(SimpleNamespace(narration=[seg("Mei Lan", "You're late again. Sit.")]), s) is True
    r = SimpleNamespace(narration=[seg("Jun Arakawa", "You're late again. Sit."), seg("Mei Lan", "Sit down.")])
    assert _drop_repeated_lines(r, s) is False and len(r.narration) == 2  # someone else, and two words, are fine
