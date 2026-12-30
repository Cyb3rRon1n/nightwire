from typing import Literal

from engine.session import Session
from narrator.tts_backend import VoiceOption


def assign_voice(
    session: Session,
    speaker: str,
    gender: Literal["male", "female"] | None,
    voices: list[VoiceOption],
    sure: bool = False,
) -> str:
    """`sure`: the gender is known, not the storyteller's guess, so a voice given by mistake is replaced."""
    key = speaker.strip().casefold()

    if key in session.speaker_voices:
        had = next((v for v in voices if v.id == session.speaker_voices[key]), None)
        if not (sure and had and had.gender and had.gender != gender):
            return session.speaker_voices[key]

    candidates = [v for v in voices if v.gender == gender] if gender else []
    if not candidates:
        candidates = voices

    taken = [v for k, v in session.speaker_voices.items() if k != key]
    chosen = min(candidates, key=lambda v: taken.count(v.id) + 99 * (v.id == session.speaker_voices.get("narrator")))  # never the narrator's own

    session.speaker_voices[key] = chosen.id
    return chosen.id
