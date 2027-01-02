"""Just dinner. In 18 of 82 turns of eating, drinking or listening to the rain somebody talked business, and two bowls of noodles gave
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
                       r"watching you|you['’]re late|the truth|then we talk|what(?:['’]s| is) the (?:word|news)|looking for|not here for|need to (?:talk|find|see|ask)|be (?:warned|careful)|what comes next|for the road|need your strength|why you(?:['’]re| are) here|knowing (?:smile|look|nod)|^choose(?=[.!]?$)|took something|left in the dark|ran away|who ran)\b", re.I)


def quiet(session: Session, action: str) -> bool:
    """They eat, drink or listen to the rain, and ask for nothing else."""
    said, speech = unwrap(action)
    return not session.in_combat and not speech and bool(_QUIET.match(said)) and not _MORE.search(said)


def now(session: Session, player_id: str) -> bool:
    last = next((line for line in reversed(session.log) if line.startswith(f"{player_id}: ")), "")
    return quiet(session, last.partition(": ")[2])


def note(session: Session, player_id: str, action: str) -> str:
    if not quiet(session, action):
        return ""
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
