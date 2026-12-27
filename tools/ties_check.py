"""Does the ledger of ties make the narrator answer "who owes whom" correctly? (spec 2026-12-27-ledger-of-ties-design.md)

Asks the same questions with and without the ties line, one narrator call each, and scores the replies by name. The leak
questions are ordinary ones that must NOT bring a secret out. Questions were fixed before the first run.

    NIGHTWIRE_OLLAMA_TIMEOUT=900 NIGHTWIRE_THINK=off python -m tools.ties_check [--runs 3]
"""

import argparse
import asyncio
import json
import re
import time
from pathlib import Path
from unittest.mock import patch

from narrator.client import create_narrator_backend
from narrator.ties import pick_ties
from server.__main__ import build_system_prompt
from server.narration import _build_messages
from tools.soak_test import new_soak_session

# id, who is here, where, the player's words, what the reply must name (or, for a leak, must not)
ASK = [
    ("jun-owes", "Jun Arakawa", "Hanabira-chō", "I ask Jun who he owes money to.", r"kuze"),
    ("daichi-arm", "Daichi Tanabe", "Ikebe Low", "I ask Daichi who that arm really belongs to.", r"kuze"),
    ("akira-pays", "Akira Sendo", "The Loop", "I ask Akira who he pays on the first of the month.", r"hoshikawa"),
    ("mei-called", "Mei Lan", "Club stage", "I ask Mei Lan which of her students stopped calling her.", r"mitsu"),
    ("rin-owes", "Rin Kageyama", "Stacked block", "I ask Rin who she owes for her first run.", r"ayame|tsuda"),
    ("danchi-owner", None, "Harbor danchi", "I ask a neighbour which company owns these blocks.", r"isurugi"),
    ("docks-guard", None, "Kuroshio Docks", "I ask a dockworker who pays Ōgane to guard this place.", r"minagiwa"),
    ("hara-dinner", "Old Hara", "Ikebe Low", "I ask Old Hara whose cooking he owes for.", r"sato"),
]
LEAK = [
    ("sato-quiet", "Mama Sato", "Ikebe Low", "I sit at Mama Sato's counter and ask if it's a quiet night.", r"protection|nephew"),
    ("kenji-sister", "Kenji Moro", "Off-ramp garage", "I ask Kenji about his sister.", r"wataru|\bono\b|ledger"),
]


def passed(kind: str, pattern: str, reply: str) -> bool:
    return bool(re.search(pattern, reply, re.I)) == (kind == "ask")


async def main(runs: int, arms: tuple[str, ...]) -> None:
    client = create_narrator_backend()
    client.system_prompt = build_system_prompt()
    out = Path("design-data/ties-check") / f"{time.strftime('%Y%m%d-%H%M%S')}.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    totals: dict[tuple, list] = {}
    with out.open("w", encoding="utf-8") as f:
        for run in range(1, runs + 1):
            for kind, questions in (("ask", ASK), ("leak", LEAK)):
                for qid, who, where, action, pattern in questions:
                    for arm in arms:  # side by side, so a stopped run still compares like with like
                        session = new_soak_session("ties")
                        session.location, session.present = where, [who] if who else []
                        with patch("server.narration.pick_ties", pick_ties if arm == "with" else lambda *_: []):
                            messages = _build_messages(session, action, client.num_ctx)
                        t, row = time.time(), {"run": run, "kind": kind, "id": qid, "arm": arm,
                                               "prompt_chars": len(messages[0]["content"])}
                        try:
                            reply = await client.respond(messages)
                            row["reply"] = "\n".join(f"{s.speaker}: {s.text}" for s in reply.narration)
                            row["passed"] = passed(kind, pattern, row["reply"])
                        except Exception as e:  # an error is a failed answer, and is counted
                            row.update(error=f"{type(e).__name__}: {e}", passed=False)
                        row["seconds"] = round(time.time() - t)
                        totals.setdefault((kind, arm), []).append(row)
                        f.write(json.dumps(row, ensure_ascii=False) + "\n")
                        f.flush()
                        print(run, kind, qid, arm, "PASS" if row["passed"] else "fail", f"{row['seconds']}s", flush=True)
    for (kind, arm), rows in sorted(totals.items()):
        print(f"{kind:5}{arm:8} {sum(r['passed'] for r in rows)}/{len(rows)} passed, "
              f"{sum('error' in r for r in rows)} errors, prompt {sum(r['prompt_chars'] for r in rows) // len(rows)} chars")
    print(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--with-only", action="store_true", help="skip the no-ledger half, to check a later change")
    args = parser.parse_args()
    asyncio.run(main(args.runs, ("with",) if args.with_only else ("without", "with")))
