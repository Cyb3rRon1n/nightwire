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
