from narrator.designs import load_designs
from narrator.souls import play, souls_line
from narrator.world import kuroshio


def test_everyone_in_the_world_has_an_inner_life():
    assert [n.name for n in kuroshio().npcs if not play(n.name)] == []


def test_only_two_people_at_once_and_no_secrets():
    text = souls_line(["Hachi", "Mama Sato", "Jun Arakawa"])
    assert "- Hachi:" in text and "- Mama Sato:" in text and "Jun" not in text
    assert not any(s in text for s in load_designs()["hachi"].soul_secret)
    assert souls_line(["Somebody New"]) == "" and souls_line([]) == ""


def test_the_ledger_keeps_what_they_hide():
    from narrator.ties import kuroshio_ties
    public = " ".join(t.what for t in kuroshio_ties() if not t.secret)
    assert "her rented shell" not in public and "eleven years" not in public and "records for them" not in public
