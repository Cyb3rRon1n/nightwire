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


def test_big_head_moves_are_named():
    from types import SimpleNamespace as N
    from tools.cast_check import posed
    d = {"a": N(kind="character", expressions=["angry/Commanding: head tipped back, chin raised high, hard glare",
                                                "smile/Host: small smile, head tilted a little"])}
    assert posed(d) == [("a", "Commanding", "tipped back, chin raised")]
