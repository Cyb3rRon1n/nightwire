"""Just dinner, or just a song. In 18 of 82 turns of eating, drinking or listening to the rain somebody talked business, and two bowls of noodles gave
three new goals: "what goes into the broth?", "you'll need to talk to Rin Kageyama … She takes payment" (counted in the saved games, 2027-01-02)."""

import re

from engine.session import Session
from narrator.ooc import unwrap

MARK = "is only here to eat and rest"
_FOOD = r"(?:noodles?|ramen|soup|broth|bowls?|eel|squid|fish|rice|dumplings?|tea|sake|beer|matcha|coffee|water|drinks?|snacks?|food|dinner|supper|breakfast|meal|dish|helping|plate|cup|something to (?:eat|drink))"
_QUIET = re.compile(rf"^\W*I\s+(?:(?:just|slowly|quietly|happily|then)\s+)*(?:(?:eat|drink|sip|slurp|taste|finish|enjoy|order|have|get|share|try)\b[^.?!]*\b{_FOOD}\b|eat\b|"
                    rf"(?:ask for|ask (?:her|him|them|\w+(?: Sato)?) for)\b[^.?!]*\b{_FOOD}\b|ask\b[^.?!]*\b(?:what(?:['’]s| is| goes)?|how)\b[^.?!]*\b{_FOOD}\b|"
                    r"(?:close my eyes and )?(?:listen to|watch) the (?:rain|music|steam|lanterns)|(?:sit|rest)\b[^.?!]*\b(?:quiet|while|silence|eyes)\b|say nothing|smile and say it tastes)", re.I)
_MORE = re.compile(r"\b(?:case|job|jun|hachi|work|docks?|pier|courier|deal|debts?|owe|find|who|where|when|news|trouble|repo|crew|kuze|kaminari|steal|poison|slip|follow|spy|overhear|eavesdrop|bribe|buy (?:him|her|them)|"
                   r"fight|punch|throw|hide|secret|robot|android|invite|for (?:everyone|everybody)|about|look(?:ing)? (?:at|for|closely)|check|inspect|study|smell)\b", re.I)
_BUSINESS = re.compile(r"\b(?:kaminari|kuze|torite|keiretsu|repo(?: (?:crews?|men|boys|man))?|docks|hachi|jun|jun['’]s|goro|ryo|cases?|debts?|owes?|favou?rs?|jobs?|deal|data|status lights?|payment|price|"
                       r"watching you|you['’]re late|the truth|then we talk|what(?:['’]s| is) the (?:word|news)|looking for|not here for|need to (?:talk|find|see|ask)|be (?:warned|careful)|find (?:him|her|them)|more than coins|third shift|dangerous|(?:shadow|figure)s?\b[^.!?]*\b(?:watch\w*|linger\w*|moves?|edge)|the next move|what comes next|for the road|need your strength|why you(?:['’]re| are) here|knowing (?:smile|look|nod)|^choose(?=[.!]?$)|hoshikawa|[ōo]gane|sigil|(?:a|not just a \w+[—,-]+ ?it['’]s a) (?:warning|mark)|your own grave|stay alive|running from|slip of paper|folded (?:note|slip)|a name and a (?:time|date)|took something|care for art|scare the|your bones|left in the dark|ran away|who ran)\b", re.I)


# A street musician under the expressway: "You'll find him at the third shift", "You'll need more than coins", and not a word about the
# song; in older games a shadow watched from the edge of the light, and a ballad was "for the debt" (live, 2027-01-02).
TUNE = "is making music, and that is the whole scene"
_MUSIC = r"(?:song|songs|tune|melody|ballad|lullaby|music|guitar|violin|flute|harmonica|drums?|piano|chorus|duet|encore|verse)"
_PLAYS = re.compile(rf"^\W*I\s+(?:(?:just|softly|quietly|slowly|then|keep)\s+)*(?:(?:sing|singing|hum|strum|humming|strumming)\b|(?:play|perform|start|finish|write|tune|practi[sc]e|take out|pick up)\b[^.?!]*\b{_MUSIC}\b)", re.I)
_ENCORE = re.compile(rf"^\W*I\s+(?:play (?:it|another|one more|for|on)\b|ask\b[^.?!]*\b(?:hear|want) (?:to hear )?(?:another|more)\b|(?:ask|look|see|watch|check|count|bow|thank|smile)\b[^.?!]*(?:\b{_MUSIC}|\b(?:stopped|listen\w*|liked|clap\w*|coins|tips|crowd|audience|hat)\b)|bow\b)", re.I)
_PLOT = re.compile(r"\b(?:distract|so that|while (?:\w+ )?(?:steal|slip|sneak|search)|steal|sneak|slip|signal|warn|lure|secret|code|hypnoti|jun['’]s case|courier|follow|attack|hide|badly on purpose|(?:taught|first|her|his|their) song|who taught)\b", re.I)

# A drawing got "The docks don't care for art", a mural "they'll take the whale, and then they'll take your bones", a poem "That's the
# debt's" (live and saved games, 2027-01-02).
ART = "is making something of their own, and that is the whole scene"
_WORK = r"(?:drawing|sketch|sketches|mural|poem|haiku|doodle)"  # a picture or a painting may be proof, or stolen
_MAKES = re.compile(rf"^\W*I\s+(?:(?:go|walk|step|sit)\b[^.?!]{{0,40}}?\b(?:and|to)\s+)?(?:(?:just|quietly|slowly|then|carefully|keep)\s+)*(?:(?:draw|sketch|paint|doodle|knit|crochet|juggle)(?:ing)?\b(?!\s+(?:my|a|the|his|her|their)\s+(?:\w+\s+)?(?:gun|pistol|knife|blade|sword|weapon|katana|attention|map|plan|crowd|breath|card|bath|curtain|line|blood))|"
                    rf"(?:read|write|recite|finish|sign|hang up|show|give|hand)\b[^.?!\"“:]*\b(?:(?:my|a|the|new|own)\s+(?:\w+\s+)?{_WORK}|my\s+(?:\w+\s+)?(?:painting|portrait|picture|comic))\b|sign it\b[^.?!]*\bpaint\b)", re.I)


_LOOKS = re.compile(rf"^\W*I\s+(?:step back|look at (?:it|my|the)|admire|ask\b[^.?!]*\b(?:think|like|see)\b[^.?!]*\b(?:it|{_WORK}|painting)\b|(?:give|hand|show)\b[^.?!]*\b(?:it|them)\b|hang it\b|sign it\b)", re.I)


def made(session: Session, action: str, before: bool = True) -> bool:
    """They draw, paint, write a poem, show somebody what they made, or stand there looking at it."""
    said = action.lstrip("> ")
    if session.in_combat or _PLOT.search(said):
        return False
    return bool(_MAKES.match(said)) or before and bool(_LOOKS.match(said)) and any(made(session, line, False) for line in _lately(session, action))


def _lately(session: Session, action: str) -> list[str]:
    """The players' last moves before this one."""
    return [said for line in session.log if line.split(": ")[0] in session.characters and (said := line.partition(": ")[2]) != action][-4:]


_GIG = re.compile(r"\bask\w*\b[^.?!]*\bif I (?:can|could|may|might) (?:play|sing|perform)\b(?! (?:a game|cards|shogi|chess|with\b))", re.I)
ASKS = "asks to play here tonight"


def tune(session: Session, action: str, before: bool = True) -> bool:
    """They make music, or are still in the middle of it."""
    said, speech = unwrap(action)
    if session.in_combat or speech or _PLOT.search(said):
        return False
    if _PLAYS.match(said) or _GIG.search(said):
        return True
    return before and bool(_ENCORE.match(said)) and any(tune(session, line, False) for line in _lately(session, action))


def quiet(session: Session, action: str) -> bool:
    """They eat, drink, listen to the rain or make music, and ask for nothing else."""
    said, speech = unwrap(action)
    return tune(session, action) or made(session, action) or not session.in_combat and not speech and bool(_QUIET.match(said)) and not _MORE.search(said)


def word(prompt: str) -> tuple[str, str]:
    """What to ask somebody who only had business to say, and the line if that fails too."""
    if ASKS in prompt:
        return "They ask if they may play their music here tonight. Say yes in your own way, and where to sit or what to play first. Nothing else.", "Go on, then. Play something."
    if ART in prompt:
        return "They made something themselves and you can see or hear it. Say one short thing about it, in your own way: what you see in it, whom it looks like, or where it should hang. Nothing else.", "Did you make that? Leave it here a while. I want to look at it."
    if TUNE in prompt:
        return "They play music for whoever is here. Say one short thing about the song you just heard, in your own way: what it made you think of, or what they could play next. Nothing else.", "Play another one."
    return "They only eat and rest. Say one short warm or funny thing about the food, the rain or your day, nothing else.", "Eat while it's hot."


def now(session: Session, player_id: str) -> bool:
    last = next((line for line in reversed(session.log) if line.startswith(f"{player_id}: ")), "")
    return quiet(session, last.partition(": ")[2])


def note(session: Session, player_id: str, action: str) -> str:
    if not quiet(session, action):
        return ""
    if _GIG.search(unwrap(action)[0]) and tune(session, action):
        return (f"\n\nEngine: {session.characters[player_id].name} {ASKS}. Whoever runs this place answers right away and plainly: yes, and where to sit or what to play first. Nobody asks for a price, a debt, a story or a favour, "
                f"and nobody warns or hints. {session.characters[player_id].name} {TUNE}.")
    if made(session, action):
        return (f"\n\nEngine: {session.characters[player_id].name} {ART}: what it looks or sounds like, one true small thing it caught, and how somebody near looks at it. If somebody speaks, it is about the work itself, plainly: what they see in it, "
                "whom it looks like, whether they may keep it. A bad one gets a friendly laugh. Nobody warns, hints, calls it a secret or a message, or speaks of a case, a job, a debt or somebody to find.")
    if tune(session, action):
        return (f"\n\nEngine: {session.characters[player_id].name} {TUNE}: how the song sounds in this place, and one or two ordinary people who stop, each with one small true thing they do (a foot tapping, a can set down, a child pulled "
                "closer, a coin). If somebody speaks, it is about the song, plainly: what it reminds them of, or what they want to hear. A bad song gets a friendly laugh. Nobody warns, hints, watches from the dark, or speaks of a case, a job, a debt or somebody to find.")
    return (f"\n\nEngine: {session.characters[player_id].name} {MARK}. That is the whole scene: the food, the warmth, the rain, one small thing going on in the room. Whoever serves them says one short thing about the food, "
            "the weather, a guest or their own day, warm or funny, in their own way, and answers a question about the food plainly. Nobody warns, hints, asks for news, or speaks of a case, a job, a debt or somebody to find.")


def only_dinner(text: str, here: list[str] = ()) -> str:
    """Without the sentences that are business, and what hangs on them. Whoever is `here` may be named."""
    names = re.compile("|".join(rf"\b{re.escape(n.split()[0])}\b" for n in here) or r"(?!)")
    kept, cut = [], False
    for s in re.split(r"(?<=[.!?…])\s+", text):
        cut = bool(_BUSINESS.search(names.sub("", s))) or cut and bool(re.match(r"(?:And|But|She|He|They|It|Like|Just|You)\b", s))
        if not cut:
            kept.append(s)
    return re.sub(r"^(?:But|And)\s+(\w)", lambda m: m[1].upper(), " ".join(kept))


def calm(prompt: str) -> bool:
    """One of these scenes is on."""
    return any(mark in prompt for mark in (MARK, TUNE, ART))
