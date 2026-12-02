"""The contradiction judge for game practice (spec 2026-12-01-train-practice-runs, "Judging"), run after a session:

1. On the CPU, an NLI model (MoritzLaurer/DeBERTa-v3-large-mnli-fever-anli-ling-wanli, MIT) scores pairs of narration
   lines that name the same person, place or thing; a pair with contradiction >= FLAG_AT is flagged.
2. Only flagged pairs go to a judge from another family than the qwen narrator (gemma4:12b, Apache-2.0), which must
   say yes and quote both lines; GamePractice then keeps only quotes really in the transcript.
A judge finding is a flag for the owner, never a fact (self-preference and invented quotes; research 2026-12-01).
"""
import json
import re

NLI_MODEL = "MoritzLaurer/DeBERTa-v3-large-mnli-fever-anli-ling-wanli"
JUDGE_MODEL = "gemma4:12b"
FLAG_AT = 0.8
MAX_PAIRS, MAX_ASKED = 300, 10
_NOT_NAMES = {"The", "You", "Your", "She", "He", "It", "His", "Her", "They", "A", "An", "I", "In", "On", "At", "But",
              "And", "Then", "When", "This", "That", "There", "Not", "No", "Yes", "Kaito"}


def narration(log: list[str]) -> list[str]:
    return [x for x in log if x.strip() and not x.startswith("[") and not re.match(r"^\w+: ", x)]


def names(line: str) -> set[str]:
    return {w for w in re.findall(r"\b[A-Z][a-zA-Zō'-]{2,}\b", line) if w not in _NOT_NAMES}


def candidate_pairs(lines: list[str]) -> list[tuple[str, str]]:
    """(earlier, later) narration lines that share a name: the only lines that can contradict each other about it."""
    out = []
    for i, later in enumerate(lines):
        for earlier in lines[:i]:
            if names(earlier) & names(later):
                out.append((earlier, later))
    return out[-MAX_PAIRS:]


def judge_messages(earlier: str, later: str) -> list[dict]:
    return [{"role": "system", "content": "You check a role-playing game's story for contradictions. Answer in JSON: "
                                          '{"contradiction": true|false, "earlier": "<exact words from line A>", '
                                          '"later": "<exact words from line B>", "why": "<one short sentence>"}. '
                                          "A contradiction is a fact that can't be true together with an earlier fact "
                                          "(a place, a person's past, what someone owns or said). Time passing, moods, "
                                          "lies told by characters and new details are not contradictions."},
            {"role": "user", "content": f"Line A (earlier): {earlier}\nLine B (later): {later}"}]


async def contradictions(transcript: str, *, nli, ask) -> list[dict]:
    """`nli(pairs) -> [contradiction probability]` (blocking, CPU); `ask(messages) -> JSON text` (the judge model)."""
    import asyncio
    pairs = candidate_pairs(narration(transcript.splitlines()))
    if not pairs:
        return []
    scores = await asyncio.to_thread(nli, pairs)
    flagged = sorted((s, p) for s, p in zip(scores, pairs) if s >= FLAG_AT)[::-1][:MAX_ASKED]
    found = []
    for score, (earlier, later) in flagged:
        try:
            verdict = json.loads(await ask(judge_messages(earlier, later)))
        except (ValueError, TypeError):
            continue
        if verdict.get("contradiction") is True:
            found.append({"earlier": str(verdict.get("earlier", "")), "later": str(verdict.get("later", "")),
                          "why": str(verdict.get("why", ""))[:200], "nli": round(score, 2)})
    return found


def load_nli():
    """The CPU NLI scorer (downloads once into HF_HOME)."""
    from transformers import pipeline
    clf = pipeline("text-classification", model=NLI_MODEL, top_k=None, device=-1)

    def score(pairs: list[tuple[str, str]]) -> list[float]:
        out = clf([{"text": a, "text_pair": b} for a, b in pairs], truncation=True, batch_size=8)
        return [next((x["score"] for x in o if x["label"].lower().startswith("contradiction")), 0.0) for o in out]
    return score
