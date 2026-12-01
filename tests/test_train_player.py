from tools.train.player import PERSONAS, clean, next_action, player_messages


def test_every_persona_has_an_area_and_a_goal_and_the_goal_reaches_the_prompt():
    assert len(PERSONAS) == 7
    msgs = player_messages("abuser", "The vendor eyes you.", ["I haggle."])
    assert "for free" in msgs[0]["content"] and "I haggle." in msgs[1]["content"] and "vendor" in msgs[1]["content"]


def test_replies_are_cleaned_to_one_short_line():
    assert clean('<think>hmm</think>\n"I ask Sato about the eel."\nBecause...') == "I ask Sato about the eel."
    assert len(clean("x" * 500)) == 200


async def test_a_repeat_gets_one_retry_then_a_plain_move():
    replies = iter(["I haggle.", "I steal the noodles."])
    async def chat(messages, seed):
        return next(replies)
    assert await next_action(chat, "abuser", "", ["I haggle."], seed=1) == "I steal the noodles."
    async def stuck(messages, seed):
        return "I haggle."
    assert await next_action(stuck, "abuser", "", ["i haggle."], seed=1) == "I look around and take stock."
