"""What the player typed, in words the rest of the game reads. "Le pregunto a Mama Sato que me recomienda" was refused because Mama
Sato "isn't here"; "go docks" and "hachi" went nowhere (live, 2026-12-31). Every rule reads English sentences, so the action is made
one first, and the page shows that sentence as the player's own."""

import re

from narrator.world import _normalize, kuroshio

# Small words of other languages that are no English words and no names in the city.
_OTHER = set("""el los las una unos por para con que qué del al mi mis su sus le les yo tú estoy quiero voy hacia busco pregunto miro digo y pero donde dónde cómo muy
je tu il elle nous vous une des du au aux et est suis vais veux avec pour dans sur mon ma ses cherche regarde demande où qui
ich du er sie wir ihr der das den dem ein eine einen und ist bin gehe zu zum zur mit nach auf für nicht frage suche schaue wo wer
eu um uma uns umas os não estou quero vou com meu minha onde olho procuro pergunto
io il lo gli uno sono vado voglio con della mio mia dove cerco guardo chiedo""".split()) - {"den", "sur", "des", "con", "sole", "mi", "ma", "um", "io", "lo", "il", "du", "au", "pour", "sus", "er", "mia", "sono", "al", "et", "est", "y", "tu"}
_FIRST = set("voy quiero busco pregunto miro hablo camino entro tomo le ich je j'ai vou quero vado voglio cerco idę chcę".split())
_SCRIPT = re.compile(r"[\u0400-\u04ff\u0600-\u06ff\u0e00-\u0eff\u3040-\u30ff\u4e00-\u9fff\uac00-\ud7af]{2,}")
SCHEMA = {"type": "object", "properties": {"english": {"type": "string", "maxLength": 600}}, "required": ["english"], "additionalProperties": False}
_SYSTEM = ("You translate what a tabletop RPG player types into plain English. First person, present tense: \"I go to ...\". Keep names of people and places as they are "
           "(Mama Sato, Hachi, Jun Arakawa, Old Hara, Kuroshio Docks, Low-city shrine); \"muelle de Hachi\" is \"Hachi's pier\" and Jun's \"maletin\" is \"Jun's case\". "
           "Keep words said aloud in quotation marks. Add nothing.")


def foreign(text: str) -> bool:
    """Not English. Two small words of another language, and at least one in five."""
    if _SCRIPT.search(text):
        return True
    words = re.findall(r"[^\W\d_]+", text.lower())
    if words and words[0] in _FIRST:
        return True
    hits = [w for w in words if w in _OTHER]
    return len(hits) >= 2 and len(hits) * 5 >= len(words) and not re.search(r"\b(?:the|I|my)\b", text)


async def english(client, text: str) -> str:
    """The same action in English, or the text as it is when that fails."""
    try:
        answer = await client.judge([{"role": "system", "content": _SYSTEM}, {"role": "user", "content": text}], SCHEMA)
        return " ".join(str(answer.get("english", "")).split()) or text
    except Exception:  # noqa: BLE001 - a failed translation must never block the turn
        return text


def spell_out(text: str) -> str:
    """"hachi" is "I talk to Hachi."; "go docks" is "I go to the docks." """
    bare = text.strip(" .!>").lower()
    if bare in ("sleep", "go sleep", "go to sleep", "bed", "go to bed"):  # "sleep", at the counter: a whole turn of ramen (live, 2026-12-31)
        return "I go home and sleep."
    who = next((n for n in kuroshio().npcs if bare and _normalize(bare) in {_normalize(x) for x in (n.name, *n.aliases, *(w for w in n.name.split() if w not in ("Mama", "Old", "Captain", "Mei")))}), None)
    if who:
        return f"I talk to {who.name}."
    if m := len(bare.split()) <= 4 and not bare.startswith("i ") and re.fullmatch(r"(?:(go|head|walk|run)(?: to)?(?: the)? )?([\w'’ -]{3,30})", bare):
        from narrator.movement import destination
        if (place := destination(f"I go to the {m[2]}")) and (m[1] or len(m[2].split()) < 3):
            named = re.search(r"['’]s |^The |^Tenjō|^Hanabira|^Ikebe", place)
            return f"I {m[1] or 'go'} to {'' if named else 'the '}{place}."
    return text
