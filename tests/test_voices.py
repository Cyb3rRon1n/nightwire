import json
import random

import pytest

from engine.persistence import JSONFileSessionStore
from engine.session import Session
from narrator.voices import HEADER, Line, load_voices, voice_block, voices
from narrator.world import kuroshio


def test_the_shipped_voices_load():
    v = voices()
    assert len(v.characters) == 12 and len(v.types) == 8
    assert v.characters["Mama Sato"].lines[2] == Line("warn", "Kuze boys drink at that table. Kaminari boys drink at "
                                                              "this one. You drink at the counter.")


@pytest.mark.parametrize("toml", [
    '[[character]]\nname = "Nobody Real"\nlines = [{move="a",text="x"},{move="b",text="y"},{move="c",text="z"}]',
    '[[character]]\nname = "Mama Sato"\nlines = [{move="a",text="x"},{move="b",text="y"}]',
    '[[character]]\nname = "Mama Sato"\nlines = [{move="a",text="x"},{move="a",text="y"},{move="c",text="z"}]',
    '[[type]]\nname = "Vendor"\nmatch = []\nvoice = "busy"\nlines = ["a", "b", "c"]',
])
def test_bad_voice_data_is_refused(tmp_path, toml):
    path = tmp_path / "voices.toml"
    path.write_text(toml)
    with pytest.raises(ValueError):
        load_voices(path, kuroshio())


def test_a_present_character_gets_one_line_and_never_the_same_move_twice():
    random.seed(7)
    s = Session(session_id="s", present=["Mama Sato"])
    hers = {line.text: line.move for line in voices().characters["Mama Sato"].lines}
    moves = []
    for _ in range(6):
        block = voice_block(s, "I wait.")
        assert block.startswith(HEADER)
        entries = [line for line in block.splitlines()[1:] if line.startswith("- Mama Sato will ")]
        assert len(entries) == 1 and s.voice_lines[0] in hers and f'"{s.voice_lines[0]}"' in entries[0]
        moves.append(hers[s.voice_lines[0]])
    assert all(a != b for a, b in zip(moves, moves[1:]))


def test_a_mentioned_type_gets_its_voice_and_lines_rotate():
    s = Session(session_id="s", log=["A noodle vendor waves you over."])
    vendor = next(t for t in voices().types if t.name == "Street vendor")
    shown = []
    for _ in range(3):
        block = voice_block(s, "I walk up.")
        assert "- A street vendor (busy, practical, gossipy; wants a sale and a quiet night) sounds like: " in block
        shown += s.voice_lines
    assert shown == list(vendor.lines)


def test_nobody_with_a_sheet_means_no_block():
    s = Session(session_id="s", voice_lines=["stale"])
    assert voice_block(s, "I look around.") == "" and s.voice_lines == []


def test_caps_and_unknowns():
    s = Session(session_id="s", present=["Mama Sato", "Old Hara", "Kenta", "Hachi", "Mitsu"],
                last_moves={"Gone": "warn"}, log=["The install hums. A cop and a racer argue. An auditor waits."])
    block = voice_block(s, "I wait.")
    entries = block.splitlines()[1:]
    assert sum(" will " in e for e in entries) == 3 and not any("Kenta" in e for e in entries)
    assert sum(e.startswith("- A ") for e in entries) == 2  # at most 2 types
    assert "street vendor" not in block  # "install" is not "stall"


def test_the_new_session_fields_load_from_an_old_save(tmp_path):
    store = JSONFileSessionStore(tmp_path)
    store.save(Session(session_id="s"))
    path = next(tmp_path.glob("*.json"))
    data = json.loads(path.read_text())
    for key in ("last_moves", "type_turns", "voice_lines", "copied_lines"):
        data.pop(key)
    path.write_text(json.dumps(data))
    loaded = store.load("s")
    assert loaded.last_moves == {} and loaded.type_turns == {} and loaded.voice_lines == [] and loaded.copied_lines == []


def test_a_named_character_replaces_their_type_and_a_bare_faction_word_is_not_a_person():
    # Review 2026-11-22: "officer" beside Captain Ide gave two officer voices; "torite" is said in most narration.
    s = Session(session_id="s", present=["Captain Ide"], log=["An officer stamps a form."])
    assert "ōgane heavy officer" not in voice_block(s, "I wait.")
    s = Session(session_id="s", log=["The torite took his arm last week."])
    assert voice_block(s, "I wait.") == ""
    s = Session(session_id="s", log=["A torite crew member blocks the door."])
    assert "torite crew member" in voice_block(s, "I wait.")


def test_a_redo_reuses_the_turns_voices():
    # Review 2026-11-22: a redo rebuilt the prompt and rerolled the lines the kept reply was checked against.
    from server.narration import _build_messages
    s = Session(session_id="s", present=["Mama Sato"])
    block = voice_block(s, "I sit.")
    lines, moves = list(s.voice_lines), dict(s.last_moves)
    for _ in range(3):
        assert block in _build_messages(s, "I sit.", 8192, block)[0]["content"]
    assert s.voice_lines == lines and s.last_moves == moves


def test_a_copied_line_is_not_shown_again():
    # Soak 17: Mama Sato's eel line was copied (and cut) 4 times, the sea line 3 times; a copied line gets copied again.
    random.seed(1)
    hers = [line.text for line in voices().characters["Mama Sato"].lines]
    s = Session(session_id="s", present=["Mama Sato"], copied_lines=hers[:2])
    for _ in range(4):
        voice_block(s, "I wait.")
        assert s.voice_lines in ([hers[2]], [])
    s.copied_lines = hers  # all copied: the move and no line to copy
    block = voice_block(s, "I wait.")
    assert "- Mama Sato will " in block and '"' not in block and s.voice_lines == []


def test_a_copied_type_line_is_skipped_in_the_rotation():
    vendor = next(t for t in voices().types if t.name == "Street vendor")
    s = Session(session_id="s", log=["A noodle vendor waves you over."], copied_lines=[vendor.lines[0]])
    shown = []
    for _ in range(3):
        voice_block(s, "I walk up.")
        shown += s.voice_lines
    assert shown == [vendor.lines[1], vendor.lines[2], vendor.lines[1]]  # never the same line twice running
    s.copied_lines = list(vendor.lines)
    assert "sounds like" not in voice_block(s, "I walk up.") and s.voice_lines == []


@pytest.mark.parametrize("action, asked", [
    ("I ask Jun who he owes money to.", True), ("Who pays you?", True), ("I ask Mama Sato if it's a quiet night.", True),
    ("I ask Old Hara about the shell.", True), ("I ask Jun for a drink.", False), ("I ask Jun to wait.", False),
    ("I sit down.", False)])
def test_a_question_gets_an_answer_not_a_sample_line(action, asked):
    # Ties check 2026-12-27: 4 of 5 wrong answers were the sample line itself ("Who I talk to? Everybody.").
    s = Session(session_id="s", present=["Jun Arakawa"])
    block = voice_block(s, action)
    assert ("- Jun Arakawa answers what they are asked, in their own new words" in block) == asked
    assert (s.voice_lines == []) == asked


def test_a_question_keeps_how_a_stranger_sounds_but_not_the_line():
    s = Session(session_id="s")
    block = voice_block(s, "I ask a dockworker who guards this place.")
    assert "tired, blunt" in block and "sounds like" not in block and s.voice_lines == []
    assert "sounds like" in voice_block(s, "I walk past the dockworker.")
