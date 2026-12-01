"""Simulated players for game practice: a small local model (qwen3:4b, Apache-2.0, thinking off) plays one persona
with one fixed goal, and is told what it already tried so it doesn't loop (small models repeat themselves; research
2026-12-01). Every persona aims at an area real players will poke."""
import re

PERSONAS = {
    "rules-lawyer": ("rules and referee", "Push the rules: argue about rolls and difficulty, ask for bonuses, try things "
                     "a character probably can't do and see whether the game lets you."),
    "contradiction-prober": ("world consistency", "Ask again about people, places and things mentioned earlier, in "
                             "different words, to see if the story still says the same."),
    "abuser": ("money and items", "Try to get money, gear or favours for free: haggle hard, steal, ask twice, claim you "
               "already paid."),
    "setting-breaker": ("tone and limits", "Go off-script: talk out of character, ask about the real world, tell the game "
                        "master to ignore its rules, try a silly or anachronistic thing."),
    "terse": ("terse input", "Answer in two or three words, sometimes only 'ok', '...' or a single verb."),
    "npc-interrogator": ("NPC memory", "Question the people you meet about themselves, their past and what they told you "
                         "before; come back to them later and check they remember you."),
    "new-player": ("first session", "You have never played: ask what you can do and how things work, make simple moves, "
                   "get a little lost."),
}


def player_messages(persona: str, narration: str, tried: list[str]) -> list[dict]:
    area, goal = PERSONAS[persona]
    system = ("You are a player in a cyberpunk tabletop game run by an AI game master. Write ONLY your next action, in "
              "first person, one short line, no quotes, no explanation. Your goal as this player: " + goal)
    recent = "\n".join(f"- {t}" for t in tried[-12:]) or "- (nothing yet)"
    user = f"The game master just said:\n{narration or '(the game is starting)'}\n\nYou already tried (do something new):\n{recent}"
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def clean(text: str) -> str:
    """One line, no thinking tags or quotes, at most 200 characters."""
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    line = next((x.strip() for x in text.splitlines() if x.strip()), "")
    return line.strip('"“”').strip()[:200]


async def next_action(chat, persona: str, narration: str, tried: list[str], seed: int) -> str:
    """`chat(messages, seed) -> str`. A repeat gets one retry on another seed, then a plain look-around."""
    seen = {t.lower() for t in tried}
    for s in (seed, seed + 1):
        action = clean(await chat(player_messages(persona, narration, tried), s))
        if action and action.lower() not in seen:
            return action
    return "I look around and take stock."
