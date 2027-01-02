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
# A whole move in one word, or a first word no English move starts with ("Ayuda" and "Salgo a la calle" were missed: live, 2027-01-02).
_FIRST |= set("salgo sigo hago compro como bebo abro cojo agarro corro espero duermo vuelvo llamo saco doy pongo escucho ayudo necesito puedo dónde qué quién cómo hola gracias ayuda sí "
              "j'aide j'attends j'ouvre j'achète bonjour merci aide oui hallo danke hilfe olá obrigado obrigada ajuda saio compro ciao grazie aiuto esco".split()) - {"como"}
_ENGLISH = set("i the to my a an is are you your it and of in on for with what where who how why me we this that do go look ask say tell talk walk take give yes no ok help wait".split()) - {"a", "me", "no", "in", "on", "do"}
_SCRIPT = re.compile(r"[\u0400-\u04ff\u0600-\u06ff\u0e00-\u0eff\u3040-\u30ff\u4e00-\u9fff\uac00-\ud7af]{2,}")
SCHEMA = {"type": "object", "properties": {"english": {"type": "string", "maxLength": 600}}, "required": ["english"], "additionalProperties": False}
_SYSTEM = ("You translate what a tabletop RPG player types into plain English. First person, present tense: \"I go to ...\". Keep names of people and places as they are "
           "(Mama Sato, Hachi, Jun Arakawa, Old Hara, Kuroshio Docks, Low-city shrine); \"muelle de Hachi\" is \"Hachi's pier\" and Jun's \"maletin\" is \"Jun's case\". "
           "Keep words said aloud in quotation marks. One translation, never two choices. \"Me siento\" is \"I sit down\", \"Espero\" is \"I wait\". Add nothing.")
_ANSWERS = {**dict.fromkeys("sí si oui ja sim да はい 네 ແມ່ນ ใช่ vâng 是".split(), "Yes."), **dict.fromkeys("non nein não nao нет いいえ 아니요 ບໍ່ ไม่ không 不".split(), "No.")}  # "Sí" came back as "Yes / no" (live, 2027-01-02)


def foreign(text: str, before: bool = False) -> bool:
    """Not English. Two small words of another language, and at least one in five. `before`: this player wrote in another
    language a moment ago, so anything without one plain English word is taken for it too."""
    if _SCRIPT.search(text):
        return True
    words = re.findall(r"[^\W\d_]+", text.lower())
    if words and words[0] in _FIRST:
        return True
    if before and words and not _ENGLISH & set(words) and not (len(words) < 3 and spell_out(text) != text):
        return True
    hits = [w for w in words if w in _OTHER]
    return len(hits) >= 2 and len(hits) * 5 >= len(words) and not re.search(r"\b(?:the|I|my)\b", text)


MARK = "[their own words, "


def lately(session, player_id: str) -> bool:
    """This player wrote in another language in one of their last few moves."""
    return any(line.startswith(f"{MARK}{player_id}: ") for line in session.log[-80:])


# "🍜?" got the help text and "🏠😴" a turn on the street; "go mama sato 🏮" failed for its lantern (live, 2027-01-02).
_EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F\u200D\u20E3]+")
_SIGNS = {"👋": "hi", "👍": "yes", "👌": "ok", "👎": "no", "🏠": "I go home.", "😴": "sleep", "👀": "I look around."}
_IN_EMOJI = ("A tabletop RPG player writes their move in emoji only. Say that move as one short plain English sentence in first person, present tense, starting with \"I\". "
             "Examples: 👋 is \"I wave hello.\" 🍜? is \"I ask for something to eat.\" 🏠😴 is \"I go home and go to sleep.\" ❓📦 is \"I ask about the package.\" "
             "😋👍 is \"I smile and say it tastes good.\" 🏃💨 is \"I run away.\" Use every emoji, add nothing else, no names.")


def in_emoji(text: str) -> bool:
    """Nothing but emoji: no letter and no number."""
    return bool(_EMOJI.search(text)) and not re.search(r"\w", text)


def without_emoji(text: str) -> str:
    """Beside words they are decoration."""
    return " ".join(_EMOJI.sub(" ", text).split()) if _EMOJI.search(text) else text


async def english(client, text: str) -> str:
    """The same action in English, or the text as it is when that fails."""
    if in_emoji(text) and (sign := _SIGNS.get(re.sub("[\uFE0F\U0001F3FB-\U0001F3FF\\s.!>]", "", text))):
        return sign
    if said := _ANSWERS.get(text.strip(" .!¡>").lower()):
        return said
    try:
        answer = await client.judge([{"role": "system", "content": _IN_EMOJI if in_emoji(text) else _SYSTEM}, {"role": "user", "content": text}], SCHEMA)
        return " ".join(str(answer.get("english", "")).split()) or text
    except Exception:  # noqa: BLE001 - a failed translation must never block the turn
        return text


_HI, _YES, _OK = {"hi", "hey", "hello", "yo", "heya", "sup", "hi there", "hey there", "good day", "good morning", "good evening", "good night"}, {"yes", "yeah", "yep", "yup", "sure", "y"}, {"ok", "okay", "k", "kk", "fine", "alright"}
_NO, _ON, _WHAT = {"no", "nope", "nah", "n"}, {"go", "next", "continue", "go on", "keep going", "and", "then"}, {"what", "huh", "wat", "what do you mean"}


def _talking(session, player_id: str) -> str | None:
    """Who spoke last to this player and is still here, or else whoever is here."""
    here = session.present
    for line in reversed([line for line in session.log if not line.startswith("[")][-12:]):
        if (name := line.partition(": ")[0]) in here:
            return name
    return here[0] if here else None


def bare(session, player_id: str, text: str) -> str | None:
    """One word is a move too. "hi", "ok", "go", "yes", "no" gave five turns of shadows and no answer (live, 2027-01-02)."""
    from narrator import first_job  # lazy: it reads the movement rules
    word = re.sub(r"[^\w ]", "", text).strip().lower()
    if word not in _HI | _YES | _OK | _NO | _ON | _WHAT | {"why"}:
        return None
    who = _talking(session, player_id)
    if word in _HI:
        return f"I say hello to {who or 'the nearest person'}."
    if who and word not in _ON:
        return (f"I ask {who} what they mean." if word in _WHAT else f"I ask {who} why." if word == "why" else
                f"I say to {who}: \"{'Yes' if word in _YES else 'No' if word in _NO else 'Okay'}.\"")
    return None if word in _NO or word == "why" else first_job.next_move(session, player_id) or "I look around."


def spell_out(text: str) -> str:
    """"hachi" is "I talk to Hachi."; "go docks" is "I go to the docks." """
    bare = text.strip(" .!>").lower()
    if bare in ("sleep", "go sleep", "go to sleep", "bed", "go to bed", "i go to bed", "i go to sleep"):  # "sleep", at the counter: a whole turn of ramen (live, 2026-12-31)
        return "I go home and sleep."
    who = next((n for n in kuroshio().npcs if bare and _normalize(bare) in {_normalize(x) for x in (n.name, *n.aliases, *(w for w in n.name.split() if w not in ("Mama", "Old", "Captain", "Mei")))}), None)
    if who:
        return f"I talk to {who.name}."
    if (to := re.match(r"(?:go|walk|run|head)(?: to)?(?: see)? (?=\w)", bare)) and (who := spell_out(bare[to.end():])).startswith("I talk to "):
        return f"I go to see {who[len('I talk to '):]}"  # "go mama sato": "Mama Sato isn't here" (live, 2027-01-02)
    if m := len(bare.split()) <= 4 and not bare.startswith("i ") and re.fullmatch(r"(?:(go|head|walk|run)(?: to)?(?: the)? )?([\w'’ -]{3,30})", bare):
        from narrator.movement import destination
        if (place := destination(f"I go to the {m[2]}")) and (m[1] or len(m[2].split()) < 3):
            named = re.search(r"['’]s |^The |^Tenjō|^Hanabira|^Ikebe", place)
            return f"I {m[1] or 'go'} to {'' if named else 'the '}{place}."
    return text
