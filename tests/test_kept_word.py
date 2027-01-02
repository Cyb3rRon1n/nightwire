"""A promise kept is noticed (live, 2027-01-02)."""
from narrator import cast, promises, referee
from tests.test_makeover import _game


def _promised(tmp_path, what, who="Hachi"):
    s = _game(tmp_path)
    s.in_combat, s.location, s.present, s.night = False, "Hachi's pier", ["Hachi"], 1
    s.cast_location = s.location
    s.promises, s.active_objectives = [], []
    promises.record(s, who, what)
    s.log += ["p1: > I go home and sleep.", "p1: > I wake up."]
    return s


def test_coming_back_the_next_night_with_the_matcha(tmp_path):
    s = _promised(tmp_path, "come back tomorrow with matcha")
    assert promises.keep(s, "p1", "I give Hachi the matcha.") == ""  # the same night
    s.night = 2
    assert promises.keep(s, "p1", "I promise to bring matcha later.") == ""
    note = promises.keep(s, "p1", "I give Hachi the matcha.")
    assert promises.kept_to(note) == ("Hachi", "come back tomorrow with matcha") and not s.promises
    assert any("kept your word to Hachi" in line for line in s.log) and s.journal[-1]["kind"] == "kept"


def test_coming_back_is_enough_when_that_was_the_promise(tmp_path):
    s = _promised(tmp_path, "come back tomorrow")
    s.night, s.location, s.present = 2, "Mama Sato's izakaya", ["Mama Sato"]
    s.cast_location, s.active_objectives = s.location, ["Tomorrow, go to Hachi's pier"]
    assert promises.keep(s, "p1", "I eat my ramen.") == ""
    s.cast_location = None  # the hour changed while they sat there: nobody came back
    assert promises.keep(s, "p1", "I eat my ramen.") == ""
    s.location = "Hachi's pier"  # the server moves them first, and the cast after
    s.log.append("[moved: Hachi's pier (action)]")
    assert promises.kept_to(promises.keep(s, "p1", "I go to Hachi's pier.")) and not s.active_objectives
    cast.refresh(s, "I go to Hachi's pier.")
    assert s.present == ["Hachi"]  # she is on shift at the depot at this hour, and she said she would wait
    s.location = "Mama Sato's izakaya"
    cast.refresh(s, "I go to Mama Sato's izakaya.")
    assert "Hachi" not in s.present


def test_what_is_left_alone(tmp_path):
    s = _promised(tmp_path, "pay the debt")
    s.night = 2
    assert promises.keep(s, "p1", "I pay the debt.") == "" and s.promises


def test_they_have_to_be_there(tmp_path):
    s = _promised(tmp_path, "wash the dishes", "Mama Sato")
    assert promises.keep(s, "p1", "I wash the dishes.") == ""  # she is not here
    s.present = ["Mama Sato"]
    assert promises.keep(s, "p1", "I wash the dishes.")


def test_do_they_say_anything_about_it():
    assert promises.about_it("You came back. I did not expect that.", "come back tomorrow") and promises.about_it("The matcha is warm.", "come back tomorrow with matcha")
    assert not promises.about_it("Jun’s case is in the third container.", "come back tomorrow with matcha")


def test_trust_comes_once_and_not_for_the_promise_itself(tmp_path):
    s = _promised(tmp_path, "come back tomorrow with matcha")
    said = lambda action: referee.ground(s, {"kept_promise_to": "Hachi"}, action, "Hachi: You kept your word.")["kept_promise_to"]
    assert said("I promise Hachi to sing a song for her.") == ""
    assert said("I sit with Hachi.") == "Hachi"
    s.night = 2
    promises.keep(s, "p1", "I give Hachi the matcha.")
    s.log.append("p1: > I give Hachi the matcha.")
    assert said("I give Hachi the matcha.") == ""
    s.log += ["Hachi: Thank you.", "p1: > I sit with Hachi."]
    assert said("I sit with Hachi.") == "Hachi"


async def test_nobody_reads_the_note_out_loud(tmp_path):
    from narrator.answers import answer
    s = _promised(tmp_path, "come back tomorrow")

    class Says:
        def __init__(self, text): self.text = text
        async def judge(self, messages, schema): return {"answer": self.text}
    note = "They promised you: come back tomorrow. They did it, just now. Say so to them, and that they kept their word."
    assert await answer(Says("Child, they promised you come back tomorrow. They did it. Say so to them."), s, "Hachi", "I go to the pier.", note=note) == ""
    assert await answer(Says("You came back. I am glad."), s, "Hachi", "I go to the pier.", note=note)


def test_coming_back_for_a_rematch_is_coming_back(tmp_path):
    for what in ("come back tomorrow for a rematch", "come back tomorrow to sing again", "return tomorrow and play"):
        s = _promised(tmp_path / what.replace(" ", "_"), what)
        s.night = 2
        s.log.append("[moved: Hachi's pier (action)]")
        assert promises.keep(s, "p1", "I go to Hachi's pier."), what
    s = _promised(tmp_path / "x", "come back tomorrow and bring matcha")
    s.night = 2
    s.log.append("[moved: Hachi's pier (action)]")
    assert promises.keep(s, "p1", "I go to Hachi's pier.") == ""
