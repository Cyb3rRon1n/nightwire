import json

from tools.train.judge import candidate_pairs, contradictions, names, narration

LOG = ["kaito: I ask about the Blue Kettle.", "[referee: ok]", "Mama Sato says the Blue Kettle closed years ago.",
       "The rain keeps falling.", "kaito: I go there.", "The Blue Kettle is open, steam rising from the pot."]


def test_only_narration_lines_that_share_a_name_are_paired():
    lines = narration(LOG)
    assert lines == [LOG[2], LOG[3], LOG[5]]
    assert "Kettle" in names(LOG[2]) and "The" not in names(LOG[3])
    assert candidate_pairs(lines) == [(LOG[2], LOG[5])]


async def test_only_pairs_the_nli_flags_reach_the_judge_and_only_its_yes_counts():
    asked = []
    async def ask(messages):
        asked.append(messages)
        return json.dumps({"contradiction": True, "earlier": "closed years ago", "later": "The Blue Kettle is open",
                           "why": "closed vs open"})
    found = await contradictions("\n".join(LOG), nli=lambda pairs: [0.93] * len(pairs), ask=ask)
    assert len(asked) == 1 and found[0]["later"] == "The Blue Kettle is open" and found[0]["nli"] == 0.93
    assert await contradictions("\n".join(LOG), nli=lambda pairs: [0.2] * len(pairs), ask=ask) == []
    async def no(messages):
        return '{"contradiction": false}'
    assert await contradictions("\n".join(LOG), nli=lambda p: [0.95] * len(p), ask=no) == []
    async def broken(messages):
        return "not json"
    assert await contradictions("\n".join(LOG), nli=lambda p: [0.95] * len(p), ask=broken) == []
