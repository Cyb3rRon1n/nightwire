"""Who is talking, and with whose voice. The owner, playing 2026-12-29: a woman's words sat inside the story's paragraph
("'The tea is better here,' she says"), so she had no name, no picture and no voice of her own. As in a novel, somebody who
speaks gets a line. No model calls."""

import re
from functools import cache

from engine.session import Session
from narrator.designs import kuroshio_designs
from narrator.people import _MENS, _WOMENS
from narrator.tts_backend import casting
from narrator.world import _mentions, _normalize, kuroshio

_WOMAN = r"woman|girl|lady|waitress|hostess|grandmother|granny|mother|sister|daughter|auntie|aunt|nun|madam|seamstress|actress|geisha|miko|queen|wife|mom|mum|grandma|girlfriend"
_MAN = r"man|boy|guy|waiter|grandfather|grandpa|father|brother|son|uncle|monk|salaryman|gentleman|priest|king|husband|bouncer|dad|papa|boyfriend"
_ANYONE = (r"guard|vendor|cook|chef|bartender|driver|officer|clerk|auditor|courier|ganger|thug|dealer|fixer|doctor|nurse|kid|teenager|stranger|figure|"
           r"runner|worker|mechanic|merchant|keeper|owner|attendant|android|soldier|agent|enforcer|collector|drunk|customer|singer|dancer|barber|member|fisher(?:man|woman)?|sailor")
_PERSON = re.compile(rf"\b(?:the|a|an|another|one)\s+((?:[\w-]+\s+){{0,3}}?(?:{_WOMAN}|{_MAN}|{_ANYONE}))\b((?:\s+(?:in|with|behind|at|by)\s+(?:the|a|an|her|his|their)?\s*[\w-]+(?:\s+(?:coat|suit|jacket|apron|hoodie|mask|dress|kimono|hat|scar|arm|eyes?))?)?)", re.I)
_SAYS = r"(?:says?|asks?|whispers?|murmurs?|mutters?|adds?|repl(?:y|ies)|answers?|calls?(?: out)?|shouts?|laughs?|continues?|warns?|sighs?|breathes?|growls?|snaps?)"
_NOT_SPEECH = re.compile(r"(?:\b(?:signs?|screens?|labels?|posters?|billboards?|letters?|notes?|messages?|text|words?|banners?|displays?|stickers?|graffiti|neon|menu|reads?|reading|written|says?|called|named|titled)\b[^.!?]*|\b[Yy]ou (?:say|ask|whisper|call|answer|tell|shout|murmur)\b[^.!?]*)$")
_SHE, _HE = re.compile(r"\b(?:she|her|hers|herself)\b", re.I), re.compile(r"\b(?:he|him|his|himself)\b", re.I)


@cache
def _known() -> dict[str, str]:
    """The city's own people, from their approved designs or, without one, their card."""
    out = {d.name: {"feminine": "female", "masculine": "male"}.get(d.presentation or "") for d in kuroshio_designs().values()}
    for npc in kuroshio().npcs:
        if not out.get(npc.name):
            she, he = len(_SHE.findall(npc.card)), len(_HE.findall(npc.card))
            out[npc.name] = "female" if she > he else "male" if he > she else None
    return {k: v for k, v in out.items() if v}


def known(speaker: str) -> str | None:
    """The city's own person this name means: "Jun" is Jun Arakawa."""
    said = _normalize(speaker)
    return next((npc.name for npc in kuroshio().npcs if _mentions(npc, said)), None)


def cast(speaker: str) -> dict:
    """The voice and pace written for one of the city's own people; {} for anybody else."""
    return casting()["characters"].get(known(speaker) or "", {})


def gender(session: Session, speaker: str, story: str = "") -> str | None:
    """"male", "female", or None when nothing says so. `story` is this reply: its he or she decides for a stranger."""
    if name := known(speaker):
        return _known().get(name)
    who = " ".join([speaker, str(session.people.get(speaker, {}).get("who", ""))]).lower()
    woman, man = re.search(rf"\b(?:{_WOMAN})\b", who), re.search(rf"\b(?:{_MAN})\b", who)
    if bool(woman) != bool(man):
        return "female" if woman else "male"
    first = speaker.split()[0] if speaker.split() else ""
    if first in _WOMENS or first in _MENS:
        return "female" if first in _WOMENS else "male"
    she, he = bool(_SHE.search(story)), bool(_HE.search(story))
    return ("female" if she else "male") if she != he else None


def whole_name(session: Session, speaker: str) -> str:
    """"Dais, male, smirk" is Daisuke: the storyteller wrote its own notes into the name (twice in one night, live 2026-12-31)."""
    name = re.sub(r",\s*(?:male|female|neutral|smirk|angry|sad|happy)\b.*$", "", speaker, flags=re.I).strip()
    name = re.sub(r"^(?:legs?|hands?|arms?|sleeve|shadow|back) of (?:an? |the )?(?=\w)", "", name, flags=re.I)  # "legs of a drunk: Mia, you're late." (live, 2026-12-31)
    if name == speaker or not name:
        return speaker
    return next((n for n in [*session.present, *session.people] if n.lower().startswith(name.lower())), name)


def _label(m: re.Match) -> str:
    # "Warm from the pocket of a man who died" made a speaker called "pocket of a man" (live, 2027-01-01)
    # "The rain slows to a drizzle as a man in a soaked trench coat steps in": he was called "drizzle as a man in soaked" (live, 2027-01-01)
    said = re.sub(r"\b(?:in|with|behind|at|by) (?:the|a|an) ", lambda x: x[0].split()[0] + " ", re.sub(r"^.*\bas (?:an?|the) ", "", re.sub(r"^.*\bof (?:an?|the) ", "", " ".join((m[1] + m[2]).split()))))
    return re.sub(r"^speaker is an? | (?:in|with|behind|at|by) \w+-\w+$", "", said)  # "woman in neon-lit"


def _same(a: str, b: str) -> bool:
    words = [set(re.findall(r"\w+", x.lower())) - {"the", "a", "an", "in", "with", "at", "by", "behind"} for x in (a, b)]
    return bool(words[0] and words[1]) and (words[0] <= words[1] or words[1] <= words[0])


def _people_in(text: str, session: Session, players: set[str]) -> list[tuple[int, str]]:
    """Everybody this text points at, in order: names of those here, and "the woman in the kimono"."""
    found = [(m.start(), _label(m)) for m in _PERSON.finditer(text)]
    for name in session.present:
        first = name.split()[0]
        if name not in players and (hits := [m.start() for m in re.finditer(rf"\b(?:{re.escape(name)}|{re.escape(first)})\b", text)]):
            found += [(at, name) for at in hits]
    return sorted(found)


_QUOTE = re.compile(r"(?:(?<=\s)|^)(?P<open>['‘\"“])(?P<said>(?=[A-Z0-9…ŌŪĀ]|because|but|and|so|or|if|that)(?:(?<=\w)['’](?=\w)|[^'‘’\"“”])+?)(?P<close>['’\"”](?=\s|$|[.,;!?—-])|$)")
_TAG = re.compile(rf"^\s*(?:(?:[Tt]he|[Aa]n?)\s+[\w -]{{2,40}}?|[Ss]he|[Hh]e|[Tt]hey|(?!You\b|I\b)[A-Z][\w' -]{{1,30}}?)\s+{_SAYS}\s*(?P<end>[.,:;]|$)\s*")
_TAG_BEFORE = re.compile(rf"(?:^|(?<=[.!?]\s))(?:(?:[Tt]he|[Aa]n?)\s+[\w -]{{2,40}}?|[Ss]he|[Hh]e|[Tt]hey|(?!You\b|I\b)[A-Z][\w' -]{{1,30}}?)\s+{_SAYS}\s*[,:]\s*$")

# "She leans in, voice low, and says, 'Wataru Ono.'": her words, though "says" stands right before them (live, 2026-12-31).
_SAYS_LATE = re.compile(rf"(?:^|(?<=[.!?]\s))(?!You\b)[A-Z](?:(?!\b(?:signs?|screens?|labels?|posters?|letters?|notes?|messages?|text|banners?|displays?|graffiti|neon|menu|you)\b)[^.!?])*,\s+(?:and\s+)?{_SAYS},?\s*$")
_A_VOICE = re.compile(r"\b(?:(?:a|another|the)\s+(?:[\w-]+,?\s+){0,3}voice|somebody|someone|(?P<thing>drone|machine|crane|robot|terminal|intercom|speaker)['’]s\s+voice)\b[^.!?]*[.!?,:]?\s*$", re.I)


def split(text: str, session: Session, before: str = "", last: str | None = None) -> list[tuple[str, str]]:
    """[(speaker or "narrator", text)] for a paragraph of story with somebody's words in it; [] when it is story alone or it
    isn't clear who spoke. `before` is the story just above it, `last` whoever spoke last."""
    players = {c.name for c in session.characters.values()}
    out: list[tuple[str, str]] = []
    at, speaker = 0, None
    for m in _QUOTE.finditer(text):
        said, lead = m["said"].strip(), text[at:m.start()]
        joined = out and out[-1][0] != "narrator" and not lead.strip()
        if not joined and (len(said.split()) < 3 or _NOT_SPEECH.search(lead.rstrip(" ,:")) and not _TAG_BEFORE.search(lead) and not _SAYS_LATE.search(lead)):
            return []
        after = text[m.end():]
        tag = _TAG.match(after)
        if not joined and not re.search(r"[.!?…,—-]$", said) and m["close"]:
            return []
        if speaker is None:
            told = f"{before}\n{text[:m.start()]}" + (tag[0] if tag else "")
            who = [n for _, n in _people_in(told, session, players)]
            pronoun = "female" if re.search(r"\b[Ss]he\b", tag[0] if tag else lead) else "male" if re.search(r"\b[Hh]e\b", tag[0] if tag else lead) else None
            if pronoun:
                who = [n for n in who if gender(session, n) in (None, pronoun)] or ([last] if last and gender(session, last) in (None, pronoun) else [])
            speaker = who[-1] if who else None
            heard = _A_VOICE.search(lead)
            if speaker is None and not pronoun and not tag and (heard or not lead.strip()):  # "'Hey, new face.' A woman in the corner booth leans forward": named after her words
                speaker = heard and heard["thing"] and heard["thing"].lower() or next(
                    (n for _, n in _people_in(re.split(r"(?<=[.!?])\s", after.strip())[0], session, players)), "stranger" if heard else None)
            if speaker is None and not lead.strip() and (m2 := re.match(r"\s*(He|She)\b", after)):  # "'Records go missing.' He tilts his head": the one he or she here
                here = [n for n in session.present if gender(session, n) == ("female" if m2[1] == "She" else "male")]
                speaker = here[0] if len(here) == 1 else None
            speaker = speaker or last
            if speaker is None:
                return []
            if last and _same(speaker, last):
                speaker = last
        lead = _TAG_BEFORE.sub("", lead).strip()
        if lead:
            out.append(("narrator", lead))
        if tag:  # "she says," goes: her name is on the line now
            if tag["end"] == "" and after[tag.end():].strip():
                return []
            at = m.end() + tag.end()
        else:
            at = m.end()
        if tag and said.endswith(",") and tag["end"] != ",":
            said = said[:-1] + "."
        if out and out[-1][0] == speaker:
            out[-1] = (speaker, f"{out[-1][1]} {said}")
        else:
            out.append((speaker, said))
    if speaker is None:
        return []
    if (rest := text[at:].strip()):
        if not re.match(r"[A-ZŌŪĀ'‘\"“]", rest):
            return []
        out.append(("narrator", rest))
    return out


def not_from_a_player(text: str, session: Session, before: str = "", last: str | None = None) -> str:
    """"'It's not dead,' she murmurs." with nobody there but the players: words put in a player's mouth go (two players, 2026-12-31)."""
    players = {c.name for c in session.characters.values()}
    first = "|".join(re.escape(n.split()[0]) for n in players)
    alone = not session.present and not last and not _people_in(f"{before}\n{text}", session, players)
    who = rf"(?:{first}|[Ss]he|[Hh]e|[Tt]hey)" if alone else rf"(?:{first})"
    said = r"['‘\"“][A-Z](?:(?<=\w)['’](?=\w)|[^'‘’\"“”])+['’\"”]"
    out = re.sub(rf"(?:^|(?<=\s)){said}\s+{who}\s+{_SAYS}\b[^.!?'‘\"“]*[.!?,](?:\s+{said})?", "", text) if first else text
    return " ".join(out.split()) if out != text else text


def she_or_he(text: str, session: Session) -> str:
    """"Hachi's got a job for you. But he's got a price." (4 of 100 games, 2026-12-31). Only when the last person named before it is
    one of the city's own, and only he, him and his: "her" could be either."""
    names = {n.name: n.name.split() for n in kuroshio().npcs}
    others = "|".join(re.escape(c.name.split()[0]) for c in session.characters.values())
    out, sex = [], None
    for part in re.split(r"(\b[\w'’-]+\b)", text):
        word = re.sub(r"['’]s$", "", part)
        if word[:1].isupper() and (who := next((n for n, w in names.items() if word in w and word not in ("Mama", "Old", "Captain")), None)):
            sex = _known().get(who)
        elif others and re.fullmatch(others, word) or re.fullmatch(rf"(?:{_WOMAN}|{_MAN}|{_ANYONE}|who|somebody|someone|nephew)", word, re.I):
            sex = None
        elif sex == "female" and (m := re.fullmatch(r"(he|him|his)(['’](?:s|ll|d))?", part, re.I)):
            new = {"he": "she", "him": "her", "his": "her"}[m[1].lower()]
            part = (new.capitalize() if m[1][0].isupper() else new) + (m[2] or "")
        elif sex == "male" and (m := re.fullmatch(r"(she)(['’](?:s|ll|d))?", part, re.I)):
            part = ("He" if m[1][0].isupper() else "he") + (m[2] or "")
        out.append(part)
    return re.sub(r"\b([Ss]he['’]s not the (?:kind|sort)) of man\b", r"\1", "".join(out))


_TO_YOU = re.compile(r"(?:That['’]s not (?:a|for|your)\b|But if you['’]re\b|When you['’]re ready\b|\w+['’]s not going to like\b|The \w+['’]s (?:not yours|broken)\b)")
_THEIR_STEPS = re.compile(r"\bYou step (?:closer|back|into|inside|through)\b")


def calls_player(session: Session, text: str) -> bool:
    """"You'll find it in the alley, Mia." is said to Mia, not told about her. Only for somebody who plays alone: friends are told by name."""
    if len(session.characters) != 1 or re.search(r"[\"“”]|(?:^|\s)['‘]\w", text):
        return False
    name = re.escape(next(iter(session.characters.values())).name.split()[0])
    return bool(re.search(rf", {name}[.!?]", text)) and bool(re.search(r"\byou\b|\byour\b|\byou['’]", text, re.I))


def is_speech(text: str) -> bool:
    """"You don't even know what you're asking for. And I don't have time for stories.", logged as story (live, 2026-12-29).
    The story itself never says I. Nor "That's not for you." (live, 2026-12-31)."""
    if len(text.split()) <= 14 and _TO_YOU.match(text):
        return True
    return bool(re.search(r"\bI\b|\b(?:my|me)\b", text)) and not re.search(r"[\"“”]|(?:^|\s)['‘]\w", text) and "You say" not in text


_ROOM = re.compile(r"^(?:The|A|An)\s+(?:\w+\s+){0,2}?(?:lanterns?|lights?|neon|rain|air|silence|room|steam|smoke|flame|hum|wind|shadows?|music|crowd|door|street|city)\b"
                   r"(?:\s+\w+){0,2}?\s+(?:flickers?|dies|dims?|fades?|hums?|falls?|settles?|drifts?|hangs?|sputters?|stretch(?:es)?|glows?|creaks?|thickens?|swells?|goes|is left|buzz(?:es)?)\b")


_BODY = re.compile(r"^(?:(?:He|She|They|(?:The|A|An)\s+[\w -]{2,45}?)\s+(?:\w+ly\s+)?(?:tilts?|leans?|nods?|shrugs?|smiles?|grins?|smirks?|glances?|pauses?|sighs?|frowns?|blinks?|"
                   r"exhales?|chuckles?|squints?|straightens?|gestures?|(?:shakes?|lowers?|raises?|turns?|lifts?|folds?|crosses|narrows?|wipes?|taps?)\s+(?:his|her|their)|watch(?:es)? you)\b"
                   r"|(?:He|She)\s+(?:taps|waves|cracks|drums|wipes|sets|pours|slides|pushes|studies|stirs)\s+(?:his|her|the|a|you)\b"  # "Jun Arakawa: He taps the table, counting." (live, 2027-01-02)
                   r"|(?:His|Her|Their)\s+(?:voice (?:is|drops?|softens?)|(?:eyes?|gaze) (?:narrows?|flicks?|flickers?|softens?|drifts?)))")


def is_story(text: str) -> bool:
    """"woman in kimono: The lantern above flickers once more, then dies.": the room, put in somebody's mouth. Or what
    they do: "pawnbroker: He tilts his head." (live, 2026-12-29)."""
    if re.match(r"(?:A (?:smile|pause|look|nod|sigh|laugh|beat|glance|grin|smirk)|The kind that doesn['’]t reach)\b", text) and not re.search(r"\b(?:I|me|my|we)\b|[?]", text):
        return True  # "Mei Lan: A smile, soft and fleeting, as if she knows you're watching." (live, 2026-12-31)
    if _THEIR_STEPS.search(text) and not re.search(r"\b(?:I|me|my|we)\b|[?]", text):
        return True  # "Wataru Ono: The shrine's bell tolls once. You step closer, and the hum grows louder." (live, 2026-12-31)
    if _BODY.match(text):
        return not re.search(r"\b(?:I|me|my|we|us|our)\b|[?\"“]", text, re.I)
    return bool(_ROOM.match(text)) and not re.search(r"\b(?:I|me|my|we|us|our|you|your)\b|[?\"“]", text, re.I)
