from types import SimpleNamespace as N

from tools.cast_check import clashes


def char(*ex):
    return N(kind="character", expressions=list(ex))


def test_cast_check_names_a_face_another_character_could_wear():
    d = {"a": char("smile/Warm: soft smile, eyes crinkled, head tilted"),
         "b": char("smile/Kind: soft smile, eyes crinkled, head tilted"),
         "c": char("smile/Stage: half-closed eyes, lips in a knowing curve")}
    assert [(s, o) for s, _, o, _, _ in clashes(d)] == [("a", "b"), ("b", "a")]
    assert clashes(d, ["c"]) == []
