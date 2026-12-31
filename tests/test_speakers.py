import pytest

from engine.character import CharacterSheet
from engine.session import Session
from narrator.speakers import gender, is_story, split


def _s(*present):
    s = Session(session_id="s", present=list(present))
    s.characters["kar"] = CharacterSheet(player_id="kar", name="Kar", role="solo", lifepath="corpo")
    return s


W = "woman in kimono"


def test_words_inside_the_story_become_the_speakers_own_line():  # the owner's game, 2026-12-29
    text = ("A woman in a kimono sits by the window, her hands folded in her lap. She looks up as you enter, her eyes sharp and knowing. "
            "'The tea is better here,' she says, 'because the silence is paid for in advance.'")
    assert split(text, _s()) == [
        ("narrator", "A woman in a kimono sits by the window, her hands folded in her lap. She looks up as you enter, her eyes sharp and knowing."),
        (W, "The tea is better here, because the silence is paid for in advance.")]


def test_the_same_person_keeps_one_name():
    text = "She gestures toward the lantern above. 'The lanterns are run by the Hoshikawa family. But you'll need someone who remembers how to light them.'"
    got = split(text, _s(), "The woman in the kimono tilts her head.", W)
    assert got[1] == (W, "The lanterns are run by the Hoshikawa family. But you'll need someone who remembers how to light them.")
    assert split("'The Hoshikawa family does not speak of its secrets.'", _s(), "", W) == [(W, "The Hoshikawa family does not speak of its secrets.")]


def test_an_unfinished_quote_still_counts():
    assert split("She leans back. 'The Hoshikawa family has its own lights, Kar.", _s(), "", W) == [
        ("narrator", "She leans back."), (W, "The Hoshikawa family has its own lights, Kar.")]


def test_somebody_here_is_known_by_name():
    assert split('Jun taps his ledger. "Page one is mine," he says. "Read it."', _s("Jun Arakawa")) == [
        ("narrator", "Jun taps his ledger."), ("Jun Arakawa", "Page one is mine. Read it.")]


@pytest.mark.parametrize("text", [
    "The sign reads 'Open until the last train.'",
    "Rain runs down the glass. Nobody speaks.",
    "They call it 'the quiet floor' and nobody goes there.",
    "You say, 'I am looking for the data broker.'",
    "It's the Kuze-gumi's street, and the guard's coat says so.",
])
def test_story_alone_stays_whole(text):
    assert split(text, _s(), "The guard watches you.", "guard") == []


def test_nobody_to_say_it_leaves_it_alone():
    assert split("'The last train is gone for good.'", _s()) == []


def test_man_or_woman():
    s = _s()
    assert gender(s, W) == "female" and gender(s, "man in a trench coat") == "male"
    assert gender(s, "Mama Sato") == "female" and gender(s, "Jun") == "male"
    assert gender(s, "Tomo Kashiwagi") is None  # drawn as neither
    assert gender(s, "Hoshikawa Auditor") is None
    assert gender(s, "guard", "The guard lowers his baton.") == "male"
    s.people["Yuzu"] = {"who": "old woman with a broom"}
    assert gender(s, "Yuzu") == "female"


def test_the_room_does_not_speak():
    assert is_story("The lantern above flickers once more, then dies. The room is left in darkness, save for the faint glow of the broken roof above.")
    assert not is_story("The lanterns are run by the Hoshikawa family.")
    assert not is_story("The rain falls on you too.")


def test_the_story_never_says_i():
    from narrator.speakers import is_speech
    assert is_speech("You don’t even know what you’re asking for. And I don’t have time for stories.")
    assert not is_speech("You step inside. The rain stays behind you.") and not is_speech("He shrugs. 'I told you.'")


def test_a_written_person_keeps_their_name_and_a_new_name_fits():
    from narrator import episode, people
    s = _s()
    episode.begin(s, next(iter(episode.nights())))
    assert people.meet(s, "the pawnbroker", "talked") is None
    s = _s()
    s.location = "Ikebe Low"
    s.log += ["The mechanic wipes his hands. He nods at you."]
    assert people.meet(s, "tired mechanic with an oily rag", "talked") not in people._WOMENS


def test_only_what_the_player_took_up_becomes_an_errand():
    from narrator.aims import took_up
    assert not took_up("Ask Mama Sato about the eel", "I go to Mama Sato's izakaya and sit at the counter.")
    assert not took_up("Look for the man in a trench coat", "I go to Hanabira-chō and look around.")
    assert took_up("Find Hoshikawa family to light lanterns", "I ask about the lanterns and who runs them.")


def test_what_somebody_does_is_story_and_what_they_say_is_speech():
    from narrator.speakers import is_story
    from server.narration import _speech_and_story
    assert is_story("He tilts his head.") and is_story("A man with a soot-stained apron leans over, watching you. His voice is a rasp of smoke.")
    assert not is_story("He runs the docks. Ask him.") and not is_story("She smiles at me every night.") and not is_story("The knives stay here.")
    assert _speech_and_story("He tilts his head. \"Or maybe you're the one who'll cry.\"") == [(False, "He tilts his head."), (True, "Or maybe you're the one who'll cry.")]
    assert _speech_and_story("You're early.\" She glances at you. \"The tide is high.")[0] == (True, "You're early.")


@pytest.mark.parametrize("text, who", [  # twelve beginner games, 2026-12-31
    ("A voice cuts through the noise. 'That’s not yours to open, stranger.'", "stranger"),
    ("A voice cuts through the noise. 'That one is not yours.' A woman in a raincoat steps into view.", "woman in raincoat"),
    ("'Hey, new face, what is the deal?' A woman in a neon-lit corner booth leans forward.", "woman"),
    ("The patrol drone’s voice cuts through the din: 'Crane 7-B is offline. Proceed to checkpoint.'", "drone"),
    ("The gang member leans in. His voice is a growl. 'This is not your street, friend.' The bartender looks away.", "gang member"),
])
def test_a_voice_nobody_named_still_gets_its_own_line(text, who):
    said = [w for w, _ in split(text, _s()) if w != "narrator"]
    assert said == [who]


def test_leaning_in_and_saying_is_speech_and_a_sign_is_not():
    s = _s("Mama Sato")
    assert ("Mama Sato", "Wataru Ono. He knows who did it.") in split("Mama Sato turns to you. She leans in, voice low, and says, 'Wataru Ono. He knows who did it.'", s)
    assert split("The sign above the door, half dead, says, 'No chrome past this point.'", s) == []


def test_no_words_are_put_in_a_players_mouth():
    from narrator.speakers import not_from_a_player
    text = "The panel flickers. 'It’s still powered down,' she murmurs. 'But it’s not dead. It’s waiting.' The hum goes on."
    assert not_from_a_player(text, _s()) == "The panel flickers. The hum goes on."
    assert not_from_a_player(text, _s("Hachi")) == text  # it may be hers
    assert not_from_a_player("'I will take it,' Kar says.", _s("Hachi")) == ""


def test_hachi_is_she_in_everybodys_mouth():
    from narrator.speakers import she_or_he
    assert she_or_he("Hachi’s got a job for you. But he’s got a price.", _s()) == "Hachi’s got a job for you. But she’s got a price."
    assert she_or_he("Hachi’s waiting. And he’s not the kind of man who likes to wait.", _s()) == "Hachi’s waiting. And she’s not the kind who likes to wait."
    for right in ("Hachi’s got the details. But you’ll need Wataru Ono. He answers the phone.", "Hachi saw a man. He ran.", "Ask Jun. He knows."):
        assert she_or_he(right, _s()) == right


def test_notes_are_no_part_of_a_name():
    from narrator.speakers import whole_name
    s = _s()
    s.present = ["Daisuke"]
    assert whole_name(s, "Dais, male, smirk") == "Daisuke" and whole_name(s, "Mama Sato") == "Mama Sato" and whole_name(s, "man, old") == "man, old"
