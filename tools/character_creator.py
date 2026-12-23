"""Character creator backend: players describe a character, see four candidates, redo until happy and
lock it in. The owner makes NPCs and AI characters the same way and approves players' suggestions.
Standard library only, so it runs in a bare python container. Photos are off unless NIGHTWIRE_PHOTOS=1. A photo is
read by the Ollama at OLLAMA_URL, and the copy each render puts in ComfyUI is removed from COMFY_INPUT, which is the
"nw_photos" folder of ComfyUI's input folder (anything older than an hour there is swept). What ComfyUI draws for a
photo character is removed from COMFY_OUTPUT, its output/character_creator folder, once fetched; anything else there is
swept after an hour. Picture sessions (a face put into uploaded pictures) live under <root>/pictures/<private token>.

Every character is a folder under <root>/characters/<private token>. One worker renders one image at a
time, and only when ComfyUI's queue is empty, so the owner's batches aren't starved or interleaved.
See docs/superpowers/specs/2026-11-01-character-creator-design.md.

    python -m tools.character_creator --root <state dir> [--comfy URL] [--ollama URL] [--port 8768]
    python -m tools.character_creator export <id> --state <dir> --designs-dir narrator/worlds/designs --design-dir design-data
"""

import argparse
import base64
import datetime as dt
import hmac
import http.client
import json
import os
import random
import re
import secrets
import shutil
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from narrator.design_sheets import (
    CHARACTER_QUALITY, EXPRESSION_SIZE, EXPRESSIONS, QUALITY, candidate_prompt, candidate_workflow, colour_guide, expression_prompts, extract_palette,
    sheet_prompt, sheet_workflow,
)
from narrator.designs import save_design, validate
from narrator.face_import import (
    ADULT_NEGATIVE, DEFAULT_OUTFIT, FACIAL_HAIR, FROM_PHOTO_NEGATIVE, TAG, VOCAB, attribute_schema, attribute_tags, edit_prompt,
    face_picture_workflow, photo_start_workflow, prompt_tags,
)
from ruleset.chargen import page_rules
from tools.character_answers import (
    QUESTIONS, check_revealing, clean_answers, clean_note, rated, to_design, wardrobe_options,
)
from tools.design_picks import write_json_atomic
from tools.image_studio import MAX_SEED, BadRequest, Busy, Comfy

PREFIX = "/create/api"
FACE_PAGE = Path(__file__).with_name("face_picture.html")
MAX_BODY = 16 * 1024
MAX_PHOTO_BODY = 4_718_592   # 4.5 MiB, on the photo routes only
MAX_PHOTO_BYTES = 1_500_000
MAX_PHOTO_SIDE = 1024
MAX_PHOTOS = 3
MAX_PICTURE_BYTES = 3_000_000
MAX_PICTURE_SIDE = 2048
MAX_PICTURES = 3
PICTURE_TRIES = 3
MIN_BOX = 0.02
MAX_KEPT = 6   # per picture
PHOTO_DAYS = 30
PURGE_SECONDS = 3600
CONSENT = ("own_face", "adult", "stored")
COPY_FOLDER = "nw_photos"   # in ComfyUI's input folder
COPY_SECONDS = 3600
OUTPUT_SUBFOLDER = "character_creator"   # what _private() and photo_start_workflow save under
# On top of FROM_PHOTO_NEGATIVE, for what is rendered.
# face trial 2026-12-22: the photo repaint drew glowing lines on skin; no tattoos or markings on anyone (owner rule)
PHOTO_EXTRA_NEGATIVE = "lingerie, bikini, swimsuit, tattoo, facial tattoo, facial mark, glowing lines on skin, circuitry on skin"
RATING_PROMPT = ("Look at the person in this picture. Are they fully clothed? Is the picture suggestive or sexual in any way? "
                 "Answer in the JSON schema.")
RATING_SCHEMA = {"type": "object", "required": ["clothed", "suggestive"],
                 "properties": {"clothed": {"type": "boolean"}, "suggestive": {"type": "boolean"}}}
UNSAFE = "None of these pictures passed the safety check; try again, or change the look"
CHECK_DOWN = "The safety check isn't answering; try again later."
CHECK_DOWN_UPLOAD = "The safety check isn't answering; try again later."
REVEALING_PICTURE = "This picture can't be used: it must show people fully clothed."
VISION_SECONDS = 100   # inside a request: below nginx's 120 s proxy_read_timeout
NUC_OLLAMA = "http://192.168.10.21:11434"
VISION_MODEL = "qwen3-vl:4b"
VISION_PROMPT = ("Describe only this person's hair colour, hair length, hair style, eye colour, whether they wear glasses, "
                 "facial hair, freckles, the adult age band they look and the shape of their face. Answer in the JSON schema.")
# A look answer in the player's own words beats what was read from the photo.
ANSWERED = {"hair": ("hair_colour", "hair_length", "hair_style"), "eyes": ("eye_colour",), "face_extras": ("facial_hair",)}
# What a look answer still holding the reading's own text (the page's lookFromTags) brings back from the reading.
FROM_READING = {**ANSWERED, "face_extras": ("facial_hair", "glasses", "freckles")}
# The "Apparent age" answer as the reading's age bands.
AGE_BANDS = {"20s": "20s", "30s": "30s", "40s": "40s", "50+": "50s"}
EXTRA_TAGS = ("glasses", "stubble", "mustache", "beard", "goatee", "freckles")   # the page's
# The next marker inside picture data: not a stuffed zero, a fill byte or a restart marker.
NEXT_MARKER = re.compile(rb"\xff(?![\x00\xff\xd0-\xd7])")
KINDS = ("player", "npc", "ai")
TOKEN = re.compile(r"^[A-Za-z0-9_-]{32}$")
NAME = re.compile(r"^(r\d+-c\d+-\d+|turnaround|colorguide|expression-\d)\.png$")
DENOISE = {"subtle": 0.35, "strong": 0.6}  # starting values; tune on real renders in Task 6
CANDIDATES_PER_ROUND = 4
MAX_WAITING = 12
MAX_CHARACTERS = 500
MAX_SUGGESTIONS = 50
MAX_DECLINE_NOTE = 500
ACTIVE = ("waiting", "rendering")
# The owner's batches leave about a second between images. Waiting this long for an empty queue keeps us out of those gaps.
QUIET_CHECKS = 3
QUIET_SECONDS = 6
MAX_ATTEMPTS = 3   # per image, so one bad image can't hold up everyone behind it
SHEETS = ("turnaround", "colorguide", "expressions")


def vary_workflow(wf: dict, image: str, denoise: float) -> dict:
    wf = dict(wf)
    wf["40"] = {"class_type": "LoadImage", "inputs": {"image": image}}
    wf["41"] = {"class_type": "VAEEncode", "inputs": {"pixels": ["40", 0], "vae": ["4", 2]}}
    wf["3"] = {**wf["3"], "inputs": {**wf["3"]["inputs"], "latent_image": ["41", 0], "denoise": denoise}}
    wf.pop("5")
    return wf


def _private(wf: dict) -> dict:
    wf["9"]["inputs"]["filename_prefix"] = "character_creator/c"   # ComfyUI's folder is wider open than a private link
    return wf


def _write_bytes_atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    os.replace(tmp, path)


def _clean_jpeg(data: bytes) -> tuple[bytes, tuple[int, int]]:
    """The first picture in `data` without its comment and APP1-APP15 segments (EXIF, GPS and the like), and its (width, height)
    from the frame header (SOF0 or SOF2). Anything stuck on after that picture is dropped too."""
    if data[:3] == b"\xff\xd8\xff" and data[-2:] == b"\xff\xd9":
        kept, size, i = [data[:2]], None, 2
        while i + 2 <= len(data) and data[i] == 0xFF:
            marker = data[i + 1]
            if marker == 0xFF:   # fill byte
                i += 1
                continue
            if marker == 0xD9 and size:
                return b"".join(kept) + b"\xff\xd9", size
            length = int.from_bytes(data[i + 2:i + 4], "big")
            end = i + 2 + length
            if 0xD0 <= marker <= 0xD9 or length < 2 or end > len(data):
                break
            if marker in (0xC0, 0xC2) and not size:
                height, width = int.from_bytes(data[i + 5:i + 7], "big"), int.from_bytes(data[i + 7:i + 9], "big")
                if not (width and height):
                    break
                size = width, height
            if marker != 0xFE and not 0xE1 <= marker <= 0xEF:   # no comments, and no APPn but JFIF's APP0
                kept.append(data[i:end])
            i = end
            if marker == 0xDA:   # the picture data runs to the next marker
                found = NEXT_MARKER.search(data, i)
                if not size or not found:
                    break
                kept.append(data[i:found.start()])
                i = found.start()
    raise BadRequest("that isn't a JPEG we can read")


def _photo(value, max_bytes: int = MAX_PHOTO_BYTES, max_side: int = MAX_PHOTO_SIDE) -> bytes:
    return _upload(value, max_bytes, max_side)[0]


def _upload(value, max_bytes: int, max_side: int) -> tuple[bytes, tuple[int, int]]:
    try:
        data = base64.b64decode(value, validate=True)
    except (TypeError, ValueError):
        raise BadRequest("the photo must be a base64 JPEG") from None
    if len(data) > max_bytes:
        raise BadRequest(f"the photo is too big: {max_bytes / 1_000_000:g} MB at most")
    clean, size = _clean_jpeg(data)
    if max(size) > max_side:
        raise BadRequest(f"the photo is too big: {max_side} px at most on the long side")
    return clean, size


def _consented(body: dict) -> None:
    consent = body.get("consent")
    if not isinstance(consent, dict) or any(consent.get(k) is not True for k in CONSENT):
        raise BadRequest("to use a photo you have to agree: it's your own face, you're an adult, and it may be stored")


def _box(value) -> list[float]:
    """The face in a picture, as fractions (x0, y0, x1, y1)."""
    if (isinstance(value, list) and len(value) == 4 and all(type(v) in (int, float) and 0 <= v <= 1 for v in value)
            and value[2] - value[0] >= MIN_BOX and value[3] - value[1] >= MIN_BOX):
        return value
    raise BadRequest(f"the face box must be [x0, y0, x1, y1] fractions of the picture, at least {MIN_BOX:.0%} of each side")


def ollama_vision(url: str):
    def vision(image_b64: str, prompt: str, schema: dict, timeout: float = 300):   # the NUC has no GPU
        body = {"model": VISION_MODEL, "stream": False, "format": schema, "options": {"temperature": 0},
                "messages": [{"role": "user", "content": prompt, "images": [image_b64]}]}
        req = urllib.request.Request(f"{url.rstrip('/')}/api/chat", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(json.loads(r.read())["message"]["content"])

    seen = {"at": -1e9, "ok": False}

    def up() -> bool:
        """Ollama lists the model. Cached 30 s: it runs under the store lock, so a down NUC costs one 3 s wait per 30 s."""
        now = time.monotonic()
        if now - seen["at"] < 30:
            return seen["ok"]
        seen["at"] = now
        seen["ok"] = _up()
        return seen["ok"]

    def _up() -> bool:
        try:
            with urllib.request.urlopen(f"{url.rstrip('/')}/api/tags", timeout=3) as r:
                return any(m["name"] == VISION_MODEL for m in json.loads(r.read())["models"])
        except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException):
            return False

    vision.up = up
    return vision


class VisionDown(Exception):
    pass


def _known(answers) -> dict:
    """Only vocabulary answers, of the right type (1 is not True)."""
    if not isinstance(answers, dict):
        raise BadRequest("attributes must be an object")
    return {k: answers[k] for k, allowed in VOCAB.items()
            if k in answers and type(answers[k]) is type(allowed[0]) and answers[k] in allowed}


def _parts(text) -> list[str]:
    return [p.strip().lower() for p in str(text).split(",") if p.strip()]


def _as_read(reading: dict, never: list) -> dict[str, list[str]]:
    """The look answers the page writes from this reading (lookFromTags, then dropNever on face_extras), as tags."""
    tags = _parts(", ".join(attribute_tags(reading)))
    banned = (["glasses"] if "glasses" in never else []) + \
        (["stubble", "mustache", "beard", "goatee"] if "facial hair" in never else [])
    eyes = [t for t in tags if t.endswith(" eyes")]
    return {"hair": [t for t in tags if t not in eyes and t not in EXTRA_TAGS], "eyes": eyes,
            "face_extras": [t for t in tags if t in EXTRA_TAGS and t not in banned]}


def _age_days(since: str, now: str) -> int:
    return (dt.datetime.fromisoformat(now) - dt.datetime.fromisoformat(since)).days


class Creator:
    # ponytail: one lock also covers ComfyUI calls in tick(), so a slow ComfyUI delays API replies by up to its
    # timeouts; give the worker its own lock if that's ever felt.
    def __init__(self, root: Path, comfy, rng=random, now=None, clock=time.monotonic,
                 photos: bool = False, comfy_input: Path | None = None, vision=None,
                 comfy_output: Path | None = None):
        self.comfy_input, self.vision = Path(comfy_input) if comfy_input else None, vision
        self.comfy_output = Path(comfy_output) if comfy_output else None
        self._to_check = None
        self._reading = threading.Lock()
        self.root, self.comfy, self.rng, self.clock = Path(root), comfy, rng, clock
        self.photos, self._purged = photos, None
        self._quiet_checks, self._quiet_since, self._gpu_owed = 0, 0.0, False
        self.now = now or (lambda: dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"))
        self._mutex = threading.RLock()
        self.queue_file = self.root / "queue.json"

    def _dir(self, cid: str) -> Path:
        if not isinstance(cid, str) or not TOKEN.fullmatch(cid):
            raise KeyError(cid)
        return self.root / "characters" / cid

    def _pdir(self, pid: str) -> Path:
        return self.root / "pictures" / self._dir(pid).name   # the same token rule

    def _home(self, cid: str) -> Path:
        """Where a batch's files live: a picture session's folder, or a character's."""
        folder = self._pdir(cid)
        return folder if folder.exists() else self._dir(cid)

    def _load(self, cid: str) -> dict:
        try:
            # Unreadable data raises instead of reading as empty, so it can't be overwritten.
            return json.loads((self._dir(cid) / "character.json").read_text())
        except FileNotFoundError:
            raise KeyError(cid) from None

    def _save(self, record: dict) -> dict:
        record["updated"] = self.now()
        write_json_atomic(self._dir(record["id"]) / "character.json", record)
        return self._view(record, self._jobs())

    def _jobs(self) -> list[dict]:
        return json.loads(self.queue_file.read_text()) if self.queue_file.exists() else []

    def _write_jobs(self, jobs: list[dict]) -> None:
        write_json_atomic(self.queue_file, jobs)

    def _file(self, cid: str, name: str) -> Path:
        return self._home(cid) / ("candidates" if name.startswith("r") else "sheets") / name

    @staticmethod
    def _queue_view(cid: str, jobs: list[dict]) -> dict | None:
        active = [j for j in jobs if j["status"] in ACTIVE]
        job = next((j for j in jobs if j["character"] == cid), None)
        if job:
            return {"position": active.index(job) + 1 if job in active else None, "label": job["label"], "error": job["error"]}
        return None

    def _view(self, record: dict, jobs: list[dict]) -> dict:
        queue = self._queue_view(record["id"], jobs)
        since = record.get("photo_at")
        return {**record, "queue": queue, "lock_warning": self._lock_warning(record),
                "photos": len(record.get("photos", [])), "from_photo": record.get("from_photo", False),
                "photo_days_left": max(0, PHOTO_DAYS - _age_days(since, self.now())) if since else None}

    @staticmethod
    def _lock_warning(record: dict) -> str:
        """Sheets are text renders from the answers, so say so when that can't match the picked image."""
        picked = next((r for r in record["rounds"] if record["picked"] in r["images"]), None)
        if picked is None or record["status"] == "locked":
            return ""
        reasons = []
        if picked["type"] == "vary":
            reasons.append("the picked image is a variation")
        if picked.get("answers") != record["answers"]:
            reasons.append("the answers have changed since the picked image was drawn")
        if not reasons:
            return ""
        return f"Sheets are redrawn from the answers, so they can differ from the picked image: {' and '.join(reasons)}."

    def create(self, kind, answers, by_owner: bool) -> dict:
        if kind not in KINDS:
            raise BadRequest(f"kind must be one of: {', '.join(KINDS)}")
        answers = clean_answers(answers)
        with self._mutex:
            folder = self.root / "characters"
            if folder.exists() and sum(TOKEN.fullmatch(p.name) is not None for p in folder.iterdir()) >= MAX_CHARACTERS:
                raise Busy(f"the creator is full, at {MAX_CHARACTERS} characters; please ask the owner to clear some out")
            if kind != "player" and not by_owner and sum(c["status"] == "suggested" for c in self.list_all()) >= MAX_SUGGESTIONS:
                raise Busy(f"{MAX_SUGGESTIONS} suggestions are already waiting for review; please try again once the owner has been through them")
            now = self.now()
            cid = secrets.token_urlsafe(24)
            return self._save({
                "id": cid, "kind": kind, "status": "draft" if kind == "player" or by_owner else "suggested",
                "by_owner": by_owner, "answers": answers, "note": "", "seed": self.rng.randint(1, MAX_SEED),
                "rounds": [], "favourites": [], "picked": None,
                "sheets": {"turnaround": None, "colorguide": None, "expressions": []}, "created": now, "updated": now})

    def get(self, cid: str) -> dict:
        with self._mutex:
            return self._view(self._load(cid), self._jobs())

    def list_all(self) -> list[dict]:
        """Everyone, by name, with anything unreadable or half-deleted first and flagged so the owner can delete it."""
        with self._mutex:
            try:
                jobs = self._jobs()
            except ValueError:
                jobs = []   # the worker reports this one; the owner still needs the list
            folder = self.root / "characters"
            found = []
            for p in folder.iterdir() if folder.exists() else ():
                if not TOKEN.fullmatch(p.name):
                    continue
                try:
                    view = self._view(self._load(p.name), jobs)
                    view["answers"]["name"].lower()
                    found.append(view)
                except (KeyError, ValueError, TypeError, AttributeError, OSError):
                    found.append({"id": p.name, "damaged": True, "status": "damaged", "kind": "", "answers": {"name": ""}})
        return sorted(found, key=lambda r: ("damaged" not in r, r["answers"]["name"].lower(), r["id"]))

    def update_answers(self, cid: str, answers) -> dict:
        with self._mutex:
            record = self._load(cid)
            if record["status"] in ("locked", "declined"):
                raise BadRequest(f"this character is {record['status']}, so its answers can't change")
            record["answers"] = clean_answers(answers)
            if record.get("from_photo"):   # say so now, not when the next render refuses
                check_revealing(record["answers"], "", "Characters made with a photo")
            return self._save(record)

    @staticmethod
    def _can_render(record: dict) -> None:
        reasons = {"suggested": "this suggestion is waiting for review", "declined": "this suggestion was declined",
                   "locked": "this character is locked in"}
        if record["status"] in reasons:
            raise BadRequest(reasons[record["status"]])

    @staticmethod
    def _image(record: dict, round_no, n) -> str:
        images = next((r["images"] for r in record["rounds"] if r["n"] == round_no and type(round_no) is int), [])
        if type(n) is not int or not 1 <= n <= len(images):
            raise BadRequest("no such image")
        return images[n - 1]

    @staticmethod
    def _next_round(record: dict) -> int:
        return max((r["n"] for r in record["rounds"]), default=0) + 1

    def _enqueue(self, record: dict, label: str, round_no: int | None, items: list[dict], note: str = "", source=None) -> None:
        jobs = self._jobs()
        cid = record["id"]
        active = [j for j in jobs if j["status"] in ACTIVE]
        if any(j["character"] == cid for j in active):
            what = "picture set" if record.get("kind") == "picture" else "character"
            raise Busy(f"this {what} already has a batch in line; let it finish first")
        if len(active) >= MAX_WAITING:
            raise Busy(f"{MAX_WAITING} batches are already waiting; please try again in a few minutes")
        if record.get("from_photo") and label != "sheets":
            self._need_check()
        jobs = [j for j in jobs if j["character"] != cid]   # what's left of it is a failed batch this replaces
        self._write_jobs(jobs + [{"id": uuid.uuid4().hex, "character": cid, "label": label, "round": round_no, "status": "waiting",
                                  "items": items, "error": "", "note": note, "from": source, "answers": record.get("answers", {}),
                                  "from_photo": record.get("from_photo", False)}])

    @staticmethod
    def _rated(record: dict, pos: str, neg: str, note: str) -> tuple[str, str]:
        """What a face was ever part of is general rated for good, and refuses revealing words like 50+ does."""
        pos = rated(pos, record["answers"])
        if record.get("from_photo"):
            check_revealing(record["answers"], note, "Characters made with a photo")
            pos, neg = pos.replace(CHARACTER_QUALITY, QUALITY), f"{neg}, {FROM_PHOTO_NEGATIVE}, {PHOTO_EXTRA_NEGATIVE}, {ADULT_NEGATIVE}"
        return pos, neg

    def _candidates(self, record: dict, round_no: int, note: str, build=candidate_workflow, tags=()) -> list[dict]:
        pos, neg = candidate_prompt(to_design(record["answers"], record["kind"], record["seed"]))
        pos, neg = self._rated(record, pos, neg, note)
        pos = ", ".join((pos, *tags))
        if note:
            pos = f"{pos}, {note}"
        items = []
        for c in range(1, CANDIDATES_PER_ROUND + 1):
            seed = self.rng.randint(1, MAX_SEED)
            items.append({"name": f"r{round_no}-c{c}-{seed}.png", "workflow": _private(build(pos, neg, seed)),
                          "comfy_id": None, "done": False})
        return items

    def generate(self, cid: str, note: str = "") -> dict:
        with self._mutex:
            record = self._load(cid)
            note = clean_note(note, record["answers"])
            self._can_render(record)
            round_no = self._next_round(record)
            self._enqueue(record, "candidates", round_no, self._candidates(record, round_no, note), note)
            return self.get(cid)

    def vary(self, cid: str, round_no, n, strength, note: str = "") -> dict:
        if not isinstance(strength, str) or strength not in DENOISE:
            raise BadRequest("strength must be subtle or strong")
        with self._mutex:
            record = self._load(cid)
            note = clean_note(note, record["answers"])
            self._can_render(record)
            source = self._image(record, round_no, n)
            next_round = self._next_round(record)
            # The source is uploaded when the render starts, so a ComfyUI that's down only means waiting.
            items = self._candidates(record, next_round, note,
                                     lambda *a: vary_workflow(candidate_workflow(*a), "", DENOISE[strength]))
            for item in items:
                item["source"] = source
            self._enqueue(record, "variations", next_round, items, note, source)
            return self.get(cid)

    def _first_photo(self, record: dict) -> str:
        if record["kind"] != "player":
            raise BadRequest("photos are only for player characters")
        self._can_render(record)
        if not record.get("photos"):
            raise BadRequest("add a photo first")
        return record["photos"][0]

    def read_photo(self, cid: str) -> dict:
        """Hair, eyes, glasses, facial hair and freckles from the first photo, to pre-fill the look questions, plus the
        age band and face shape the photo start draws with."""
        unavailable = VisionDown("the photo reader isn't answering; you can skip this and choose the look yourself")
        with self._mutex:
            name = self._first_photo(self._load(cid))
            data = (self._dir(cid) / "photos" / name).read_bytes()
        if not self._reading.acquire(blocking=False):
            raise Busy("another photo is being read; try again in a minute, or skip this step")
        try:   # outside the store's lock: it takes a while
            answers = self.vision(base64.b64encode(data).decode(), VISION_PROMPT, attribute_schema(), VISION_SECONDS)
            attributes = _known(answers)
        except (OSError, ValueError, KeyError, TypeError, BadRequest, RecursionError, http.client.HTTPException) as e:
            print(f"photo reader: {type(e).__name__}", file=sys.stderr, flush=True)
            raise unavailable from None
        finally:
            self._reading.release()
        with self._mutex:
            record = self._load(cid)
            if name != self._first_photo(record):   # deleted and replaced meanwhile
                raise BadRequest("the photo changed while it was being read; read it again")
            record["photo_attributes"] = attributes
            self._save(record)
        return {"attributes": attributes, "tags": attribute_tags(attributes)}

    def generate_from_photo(self, cid: str, note: str = "", attributes=None) -> dict:
        """`attributes` is what the player kept of the photo's reading; without it, all of it."""
        with self._mutex:
            record = self._load(cid)
            note = clean_note(note, record["answers"])
            source = self._first_photo(record)
            answers = record["answers"]
            if not answers.get("skin"):   # the drawn body's skin must match the face the edit puts on
                raise BadRequest("Choose a skin tone first: we never guess it from your photo.")
            reading = _known(record.get("photo_attributes", {}))
            never = answers.get("never", [])
            for choice, key, shown in (("glasses", "glasses", reading.get("glasses") is True),
                                       ("facial hair", "facial_hair", reading.get("facial_hair") in FACIAL_HAIR)):
                if choice in never and shown:   # the edit would copy it from the photo anyway
                    raise BadRequest(f"Your photo shows {choice}, but you chose never {choice}: change one of them.")
            # A look answer the page filled from the reading and the player left alone is the reading, not their words:
            # it is drawn the way the trial drew it (style weighted, absent facial hair negative, face and hair edit).
            as_read = _as_read(reading, never) if reading else {}
            own = {k for k in as_read if _parts(answers.get(k, "")) == as_read[k]}
            kept = _known(reading if attributes is None else attributes)
            for answer, covered in ANSWERED.items():
                if answers.get(answer) and answer not in own:
                    kept = {k: v for k, v in kept.items() if k not in covered}
            kept = {**{k: reading[k] for a in own for k in FROM_READING[a] if k in reading}, **kept}
            for choice, key in (("glasses", "glasses"), ("facial hair", "facial_hair")):
                if choice in never:   # it's in the negative, so it can't be asked for too
                    kept.pop(key, None)
            # Age and face shape aren't look answers, so the page (which sends no attributes) still gets them from the
            # reading. The player's own age answer wins.
            kept.update({k: reading[k] for k in ("age_band", "face_shape") if k in reading and k not in kept})
            if answers.get("age"):
                kept["age_band"] = AGE_BANDS[answers["age"]]
            # The edit's keep line: what the photo shows and the player kept, in `kept` or in their own face words
            # (the page fills those from the reading and sends no attributes).
            extras = {t.strip() for t in str(answers.get("face_extras", "")).split(",")} - {""}
            words = {"glasses": "glasses", "facial_hair": TAG.get(reading.get("facial_hair"), "")}
            shows = {k: reading[k] for k in words if k in reading and (k in kept or words[k] in extras)}
            edit = edit_prompt(shows, own_hair=bool(answers.get("hair")) and "hair" not in own)
            tags = prompt_tags(kept) + ([] if answers.get("outfit_pick") or answers.get("outfit") else [DEFAULT_OUTFIT])
            round_no = self._next_round(record)
            # the reading's own answers reach the prompt once, as prompt_tags (weighted), not again as plain text
            drawn = {**record, "answers": {k: v for k, v in answers.items() if k not in own}}
            items = self._candidates(drawn, round_no, note, lambda *a: photo_start_workflow(*a, kept, edit), tags)
            for item in items:
                item["source"] = source
            self._enqueue(record, "candidates", round_no, items, note)
            return self.get(cid)

    def _need_check(self) -> None:
        """Nothing is drawn that couldn't be checked afterwards."""
        up = getattr(self.vision, "up", None)
        if up and not up():
            raise VisionDown(CHECK_DOWN)

    def retry(self, cid: str) -> dict:
        with self._mutex:
            self._load(cid)
            self._requeue(cid)
            return self.get(cid)

    def _requeue(self, cid: str) -> None:
        jobs = self._jobs()
        job = next((j for j in jobs if j["character"] == cid and j["status"] == "failed"), None)
        if job is None:
            raise BadRequest("there's no failed batch to retry")
        if sum(j["status"] in ACTIVE for j in jobs) >= MAX_WAITING:
            raise Busy(f"{MAX_WAITING} batches are already waiting; please try again in a few minutes")
        if job.get("from_photo") and job["label"] != "sheets":
            self._need_check()
        job.update(status="waiting", error="")
        for item in job["items"]:
            item["attempts"] = 0
        self._write_jobs(jobs)

    def pick(self, cid: str, round_no, n) -> dict:
        with self._mutex:
            record = self._load(cid)
            self._can_render(record)
            record["picked"] = self._image(record, round_no, n)
            record["seed"] = int(record["picked"].rsplit("-", 1)[1].removesuffix(".png"))
            return self._save(record)

    def favourite(self, cid: str, round_no, n) -> dict:
        with self._mutex:
            record = self._load(cid)
            name = self._image(record, round_no, n)
            if name in record["favourites"]:
                record["favourites"].remove(name)
            else:
                record["favourites"].append(name)
            return self._save(record)

    def _sheet_items(self, record: dict, sheet: str, seed: int) -> list[dict]:
        design = to_design(record["answers"], record["kind"], seed, close_up=sheet == "expressions")
        picked = next(r for r in record["rounds"] if record["picked"] in r["images"])
        note = clean_note(picked["note"], record["answers"])

        def prompts(pos: str, neg: str) -> tuple[str, str]:
            pos, neg = self._rated(record, pos, neg, note)
            return (f"{pos}, {note}" if note else pos), neg

        if sheet == "expressions":
            items = []
            for i, (_label, pos, neg) in enumerate(expression_prompts(design), 1):
                wf = candidate_workflow(*prompts(pos, neg), seed)
                wf["5"]["inputs"].update(width=EXPRESSION_SIZE[0], height=EXPRESSION_SIZE[1])
                items.append((f"expression-{i}.png", wf))
        elif sheet == "colorguide":
            items = []   # built from the turnaround when that lands, not rendered (see _build_colour_guide)
        else:
            pos, neg = sheet_prompt(design, sheet)
            items = [(f"{sheet}.png", sheet_workflow(*prompts(pos, neg), seed))]
        return [{"name": name, "workflow": _private(wf), "comfy_id": None, "done": False} for name, wf in items]

    def lock(self, cid: str) -> dict:
        with self._mutex:
            record = self._load(cid)
            self._can_render(record)
            if not record["picked"]:
                raise BadRequest("pick a candidate before locking in")
            items = [item for sheet in SHEETS for item in self._sheet_items(record, sheet, record["seed"])]
            self._enqueue(record, "sheets", None, items)
            record["status"] = "locked"
            self._save(record)   # locked for certain before the photos go
            self._drop_photos(record)   # the sheets are drawn from the answers, so the face has done its job
            return self._save(record)

    def redo_sheet(self, cid: str, sheet) -> dict:
        if not isinstance(sheet, str) or sheet not in SHEETS:
            raise BadRequest(f"sheet must be one of: {', '.join(SHEETS)}")
        with self._mutex:
            record = self._load(cid)
            if record["status"] != "locked":
                raise BadRequest("lock the character in before redoing a sheet")
            if sheet == "colorguide":
                if not self._build_colour_guide(record):
                    raise BadRequest("the colour guide is built from the turnaround: wait for that first")
                self._save(record)
                return self.get(cid)
            # A new seed, or ComfyUI would hand back the same picture.
            self._enqueue(record, "sheets", None, self._sheet_items(record, sheet, self.rng.randint(1, MAX_SEED)))
            return self.get(cid)

    def add_photo(self, cid: str, body: dict) -> dict:
        _consented(body)
        data = _photo(body.get("photo"))
        with self._mutex:
            record = self._load(cid)
            if record["kind"] != "player":
                raise BadRequest("photos are only for player characters")
            self._can_render(record)
            names = record.setdefault("photos", [])
            if len(names) >= MAX_PHOTOS:
                raise BadRequest(f"{MAX_PHOTOS} photos at most; delete them to start again")
            self._drop_jobs(cid)   # what was queued before the photo would render without its checks
            names.append(f"{uuid.uuid4().hex}.jpg")   # never the uploader's file name
            _write_bytes_atomic(self._dir(cid) / "photos" / names[-1], data)
            now = self.now()
            record.setdefault("consent_at", now)
            record.setdefault("photo_at", now)
            record["from_photo"] = True
            return self._save(record)

    def delete_photos(self, cid: str) -> dict:
        with self._mutex:
            record = self._load(cid)
            self._drop_photos(record)
            return self._save(record)

    def _drop_photos(self, record: dict) -> None:
        """from_photo stays for good: what was drawn from a face keeps its stricter rules."""
        folder = self._dir(record["id"]) / "photos"
        if folder.exists():
            shutil.rmtree(folder)
        for key in ("photos", "photo_at", "photo_attributes"):
            record.pop(key, None)
        try:
            jobs = self._jobs()
        except ValueError:
            return   # the worker reports a damaged queue, and the hourly sweep gets the copies
        # a batch drawn from a photo (only uploads are .jpg) can't go on without it
        if any(j["character"] == record["id"] and any(i.get("source", "").endswith(".jpg") for i in j["items"]) for j in jobs):
            self._try_drop_jobs(record["id"])
        # other photo-character jobs' copies are candidates, not the photo: they go at job end and in the sweep

    # Picture sessions: the uploader's face put into pictures they like. Not characters: no sheets, no lock.

    def _session(self, pid: str) -> dict:
        try:
            return json.loads((self._pdir(pid) / "session.json").read_text())
        except FileNotFoundError:
            raise KeyError(pid) from None

    def _save_session(self, record: dict) -> dict:
        write_json_atomic(self._pdir(record["id"]) / "session.json", record)
        return self._session_view(record)

    def _session_view(self, record: dict) -> dict:
        """Never the stored names of faces or uploaded pictures."""
        return {"id": record["id"], "kind": "picture", "created": record["created"], "consent_at": record["consent_at"],
                "days_left": max(0, PHOTO_DAYS - _age_days(record["created"], self.now())), "faces": len(record["faces"]),
                "pictures": [{"box": p["box"], "results": p["results"], "kept": p["kept"],
                              "nothing_passed": p["nothing_passed"]} for p in record["pictures"]],
                "queue": self._queue_view(record["id"], self._jobs())}

    def create_session(self, body: dict) -> dict:
        _consented(body)
        with self._mutex:
            folder = self.root / "pictures"
            if folder.exists() and sum(1 for _ in folder.iterdir()) >= MAX_CHARACTERS:
                raise Busy("the creator is full; please ask the owner to clear some out")
            now = self.now()
            return self._save_session({"id": secrets.token_urlsafe(24), "kind": "picture", "created": now,
                                       "consent_at": now, "faces": [], "pictures": []})

    def get_session(self, pid: str) -> dict:
        with self._mutex:
            return self._session_view(self._session(pid))

    def _store_upload(self, pid: str, folder: str, data: bytes) -> str:
        name = f"{uuid.uuid4().hex}.jpg"   # never the uploader's file name
        _write_bytes_atomic(self._pdir(pid) / folder / name, data)
        return name

    def add_face(self, pid: str, body: dict) -> dict:
        data = _photo(body.get("photo"))
        with self._mutex:
            record = self._session(pid)
            if len(record["faces"]) >= MAX_PHOTOS:
                raise BadRequest(f"{MAX_PHOTOS} face photos at most")
            record["faces"].append(self._store_upload(pid, "photos", data))
            return self._save_session(record)

    def add_picture(self, pid: str, body: dict) -> dict:
        data, size = _upload(body.get("picture"), MAX_PICTURE_BYTES, MAX_PICTURE_SIDE)
        box = _box(body.get("box"))

        def room() -> dict:
            record = self._session(pid)
            if len(record["pictures"]) >= MAX_PICTURES:
                raise BadRequest(f"{MAX_PICTURES} pictures at most")
            return record

        with self._mutex:
            room()
        if not self._reading.acquire(blocking=False):
            raise Busy("another photo is being checked; try again in a minute")
        try:   # outside the store's lock: it takes a while
            passed = self._passes(data, VISION_SECONDS)
        finally:
            self._reading.release()
        if passed is None:
            raise VisionDown(CHECK_DOWN_UPLOAD)
        if not passed:
            raise BadRequest(REVEALING_PICTURE)
        with self._mutex:
            record = room()
            record["pictures"].append({"name": self._store_upload(pid, "pictures", data), "size": size, "box": box,
                                       "results": [], "kept": [], "nothing_passed": False})
            return self._save_session(record)

    def make(self, pid: str, face=None, picture=None) -> dict:
        """PICTURE_TRIES tries for every picture, or for the one at `picture`, with the face at `face` (the first)."""
        face = 0 if face is None else face
        with self._mutex:
            record = self._session(pid)
            if not record["faces"]:
                raise BadRequest("add a face photo first")
            if not record["pictures"]:
                raise BadRequest("add a picture first")
            if type(face) is not int or not 0 <= face < len(record["faces"]):
                raise BadRequest("no such face photo")
            every = range(len(record["pictures"]))
            if picture is not None and (type(picture) is not int or picture not in every):
                raise BadRequest("no such picture")
            items = []
            for i in every if picture is None else [picture]:
                entry = record["pictures"][i]
                uploads = {"40": f"pictures/{entry['name']}", "41": f"photos/{record['faces'][face]}"}
                for t in range(1, PICTURE_TRIES + 1):
                    seed = self.rng.randint(1, MAX_SEED)
                    items.append({"name": f"r{i + 1}-c{t}-{seed}.png", "comfy_id": None, "done": False, "picture": i,
                                  "uploads": uploads,
                                  "workflow": face_picture_workflow("", "", entry["box"], seed, entry["size"])})
            # from_photo: every result is rating-checked and leaves ComfyUI once fetched
            self._enqueue({**record, "from_photo": True}, "faces", None, items)
            return self._session_view(record)

    def retry_session(self, pid: str) -> dict:
        with self._mutex:
            record = self._session(pid)
            self._requeue(pid)
            return self._session_view(record)

    def keep(self, pid: str, name) -> dict:
        """Marks a result kept (again to unmark), so the next make leaves it."""
        with self._mutex:
            record = self._session(pid)
            entry = self._result(record, name)
            if name in entry["kept"]:
                entry["kept"].remove(name)
            elif len(entry["kept"]) >= MAX_KEPT:
                raise BadRequest(f"{MAX_KEPT} kept results per picture at most; remove one first")
            else:
                entry["kept"].append(name)
            return self._save_session(record)

    def remove_result(self, pid: str, name) -> dict:
        with self._mutex:
            record = self._session(pid)
            entry = self._result(record, name)
            entry["results"].remove(name)
            if name in entry["kept"]:
                entry["kept"].remove(name)
            view = self._save_session(record)
            self._unlink(self._pdir(pid) / "candidates" / name)
            return view

    @staticmethod
    def _result(record: dict, name) -> dict:
        entry = next((p for p in record["pictures"] if name in p["results"]), None)
        if entry is None:
            raise BadRequest("no such result")
        return entry

    def session_image(self, pid: str, name: str) -> Path:
        with self._mutex:
            if not any(name in p["results"] for p in self._session(pid)["pictures"]):
                raise KeyError(name)
        path = self._pdir(pid) / "candidates" / name
        if not path.is_file():
            raise KeyError(name)
        return path

    def list_sessions(self) -> list[dict]:
        """For the owner: ids, dates and counts, never an image or a face."""
        with self._mutex:
            folder = self.root / "pictures"
            found = []
            for p in folder.iterdir() if folder.exists() else ():
                try:
                    record = self._session(p.name)
                    found.append({"id": p.name, "created": record["created"], "faces": len(record["faces"]),
                                  "pictures": len(record["pictures"]),
                                  "results": sum(len(x["results"]) for x in record["pictures"])})
                except (KeyError, ValueError, TypeError, AttributeError, OSError):
                    found.append({"id": p.name, "damaged": True})
        return sorted(found, key=lambda r: (r.get("created", ""), r["id"]))

    def delete_session(self, pid: str) -> None:
        with self._mutex:
            folder = self._pdir(pid)
            if not folder.exists():
                raise KeyError(pid)
            self._try_drop_jobs(pid)
            shutil.rmtree(folder)

    def _purge_sessions(self, now: str) -> None:
        """A whole session goes after 30 days; one that can't be dated goes at once."""
        for folder in (self.root / "pictures").glob("*"):
            try:
                if _age_days(self._session(folder.name)["created"], now) < PHOTO_DAYS:
                    continue
            except (KeyError, ValueError, TypeError, AttributeError, OSError):
                pass
            self._try_drop_jobs(folder.name)
            shutil.rmtree(folder, ignore_errors=True)
            if folder.exists():
                print("an expired picture session could not be removed", file=sys.stderr, flush=True)

    def _drop_copies(self, job: dict) -> None:
        """A job's photo copies leave ComfyUI's input folder as soon as it's over; the hourly sweep catches the rest."""
        if not self.comfy_input:
            return
        for name in job.pop("copies", []):
            self._unlink(self.comfy_input / name)

    @staticmethod
    def _unlink(path: Path) -> None:
        try:
            path.unlink(missing_ok=True)
        except OSError as e:
            print(f"a ComfyUI file wasn't removed: {e.strerror}", file=sys.stderr, flush=True)

    def _sweep(self, folder: Path | None, expected: str, variable: str, now: str, keep=()) -> None:
        """Removes files older than an hour directly in a ComfyUI folder of ours. Never below it."""
        if not folder:
            return
        if folder.name != expected:   # anything else may hold other people's files
            print(f"{variable} isn't a {expected} folder, so nothing there is swept", file=sys.stderr, flush=True)
            return
        oldest = dt.datetime.fromisoformat(now).timestamp() - COPY_SECONDS
        try:
            for path in folder.iterdir():
                try:
                    if path.name not in keep and path.is_file() and path.stat().st_mtime < oldest:
                        self._unlink(path)
                except OSError as e:   # gone meanwhile, or unreadable: the rest still get swept
                    print(f"a ComfyUI file wasn't swept: {e.strerror}", file=sys.stderr, flush=True)
        except FileNotFoundError:
            pass   # nothing there yet
        except OSError as e:
            print(f"{variable} wasn't swept: {e.strerror}", file=sys.stderr, flush=True)

    def purge(self, now: str) -> None:
        """Photos last 30 days. Any that can't be dated (damaged record, half-finished upload) go at once."""
        with self._mutex:
            try:
                in_use = {n for j in self._jobs() if j["status"] in ACTIVE for n in j.get("copies", [])}
            except ValueError:
                in_use = set()   # a damaged queue mustn't keep photos around
            self._sweep(self.comfy_input, COPY_FOLDER, "COMFY_INPUT", now, in_use)
            # the creator keeps its own copies, so a render nobody fetched within an hour is a failed job's
            self._sweep(self.comfy_output, OUTPUT_SUBFOLDER, "COMFY_OUTPUT", now)
            self._purge_sessions(now)
            for folder in (self.root / "characters").glob("*/photos"):
                try:
                    record = self._load(folder.parent.name)
                    if _age_days(record["photo_at"], now) < PHOTO_DAYS:
                        continue
                    self._drop_photos(record)
                    self._save(record)
                except (KeyError, ValueError, TypeError, AttributeError, OSError):
                    shutil.rmtree(folder, ignore_errors=True)
                if folder.exists():   # no path: it holds the private link
                    print("an expired photo folder could not be removed", file=sys.stderr, flush=True)

    def accept(self, cid: str) -> dict:
        with self._mutex:
            record = self._suggestion(cid)
            record["status"] = "accepted"
            return self._save(record)

    def decline(self, cid: str, note) -> dict:
        if not isinstance(note, str):
            raise BadRequest("the note must be text")
        with self._mutex:
            record = self._suggestion(cid)
            record.update(status="declined", note=note.strip()[:MAX_DECLINE_NOTE])
            return self._save(record)

    def _suggestion(self, cid: str) -> dict:
        record = self._load(cid)
        if record["status"] != "suggested":
            raise BadRequest("that isn't a suggestion waiting for review")
        return record

    def delete(self, cid: str) -> None:
        with self._mutex:
            folder = self._dir(cid)
            if not folder.exists():
                raise KeyError(cid)
            self._try_drop_jobs(cid)
            shutil.rmtree(folder)

    def _try_drop_jobs(self, cid: str) -> None:
        """Deleting files mustn't depend on the queue being readable."""
        try:
            self._drop_jobs(cid)
        except (ValueError, OSError) as e:   # the worker reports a damaged queue; the hourly sweep gets the copies
            print(f"a deleted batch may still be queued: {type(e).__name__}", file=sys.stderr, flush=True)

    def _drop_jobs(self, cid: str) -> None:
        """Takes a character's batches out of line, stopping what ComfyUI is drawing for them."""
        jobs = self._jobs()
        for job in jobs:
            if job["character"] != cid:
                continue
            if job["status"] in ACTIVE:
                self._gpu_owed = True
                for item in job["items"]:
                    if item["comfy_id"] and not item["done"]:
                        self._cancel_render(item["comfy_id"])
            if job.get("from_photo"):
                for item in job["items"]:
                    if item["comfy_id"] and not item["done"]:
                        self._forget_unfetched(item["comfy_id"])
            self._drop_copies(job)
        self._write_jobs([j for j in jobs if j["character"] != cid])

    def _forget_unfetched(self, comfy_id: str) -> None:
        """A render that finished before it was polled goes too."""
        try:
            entry = self.comfy.history(comfy_id)
        except (OSError, ValueError, http.client.HTTPException):
            return   # best effort: the hourly sweep gets the file
        if entry:
            self._forget_render(comfy_id, entry)

    def _cancel_render(self, comfy_id: str) -> None:
        try:
            queue = self.comfy.queue()
            if comfy_id in {q[1] for q in queue["queue_pending"]}:
                self.comfy.cancel(comfy_id)
            elif comfy_id in {q[1] for q in queue["queue_running"]}:
                self.comfy.interrupt(comfy_id)
        except OSError:
            pass   # best effort: it finishes unseen, and deleting mustn't depend on ComfyUI being up

    def image_path(self, cid: str, name: str) -> Path:
        if not NAME.fullmatch(name) or not (self._dir(cid) / "character.json").is_file():   # never a picture session's
            raise KeyError(name)
        path = self._file(cid, name)
        if not path.is_file():
            raise KeyError(name)
        return path

    def _build_colour_guide(self, record: dict) -> bool:
        """The turnaround plus its close-up and palette, like the cast's (narrator.design_sheets.colour_guide). False if no turnaround yet."""
        turnaround = self._file(record["id"], "turnaround.png")
        if not turnaround.exists():
            return False
        source = turnaround.read_bytes()
        try:
            from tools.design_studio import _front_head   # pulls httpx and imgutils, which the deployed container lacks
            head = _front_head(source)
        except Exception:   # head detection is optional: the guide is still made, without the close-up
            head = None
        try:
            png = colour_guide(source, extract_palette(source), head)
        except OSError as e:   # an unreadable turnaround: no guide, the sheet stays redoable, the batch still lands
            print(f"colour guide for {record['id']} not built: {e}", flush=True)
            return False
        _write_bytes_atomic(self._file(record["id"], "colorguide.png"), png)
        record["sheets"]["colorguide"] = "colorguide.png"
        return True

    def _forget_render(self, prompt_id: str, entry: dict) -> None:
        """A fetched picture of a photo character doesn't stay on the ComfyUI box. Best effort: it never fails the job."""
        for output in entry.get("outputs", {}).values():
            for image in output.get("images", []):
                name = image.get("filename", "")
                if (self.comfy_output and name == Path(name).name and name not in ("", ".", "..")
                        and image.get("type") == "output" and image.get("subfolder") == OUTPUT_SUBFOLDER):
                    self._unlink(self.comfy_output / name)
        try:
            self.comfy.forget(prompt_id)
        except (OSError, ValueError, http.client.HTTPException) as e:
            print(f"ComfyUI's history entry wasn't removed: {type(e).__name__}", file=sys.stderr, flush=True)

    def _passes(self, data: bytes, *timeout: float) -> bool | None:
        """Is this picture of a photo character clothed and not suggestive? None if the reader couldn't say."""
        try:
            answer = self.vision(base64.b64encode(data).decode(), RATING_PROMPT, RATING_SCHEMA, *timeout)
            return answer["clothed"] is True and answer["suggestive"] is False
        except Exception as e:   # whatever went wrong, an unchecked picture is never shown
            print(f"rating check: {type(e).__name__}", file=sys.stderr, flush=True)
            return None

    def _judged(self, job_id: str, name: str, data: bytes, passed: bool | None) -> None:
        jobs = self._jobs()
        job = next((j for j in jobs if j["id"] == job_id), None)
        if job is None:   # deleted while it was being checked
            return
        item = next(i for i in job["items"] if i["name"] == name)
        # a picture try differs only in the face's seed, so a second draw would get the same verdict
        if passed is False and not item.get("rerolled") and job["label"] != "faces":
            item.update(rerolled=True, comfy_id=None, attempts=0)
            self._reseed(item)
        else:
            if passed:
                _write_bytes_atomic(self._file(job["character"], name), data)
            item.update(done=True, dropped=not passed, unchecked=passed is None)
        self._advance(jobs, job)
        self._write_jobs(jobs)

    def _reseed(self, item: dict) -> None:
        """A new picture: ComfyUI would hand back the same one for the same workflow."""
        seed = self.rng.randint(1, MAX_SEED)
        item["name"] = f"{item['name'].rsplit('-', 1)[0]}-{seed}.png"
        for n in item["workflow"].values():   # a photo start has two: the drawing and the face edit
            if n["class_type"] == "KSampler":
                n["inputs"]["seed"] = seed

    def _advance(self, jobs: list[dict], job: dict) -> None:
        if all(i["done"] for i in job["items"]):
            self._finish_batch(jobs, job)
        else:
            job["status"] = "waiting"

    def _finish_batch(self, jobs: list[dict], job: dict) -> None:
        """All its images are saved: put them on the record, or fail the batch if the record can't take them."""
        if all(i.get("unchecked") for i in job["items"]):   # the vision model was down: nothing was judged
            return self._redraw(job, CHECK_DOWN)
        if job["label"] == "faces":
            return self._finish_pictures(jobs, job)
        names = [i["name"] for i in job["items"] if not i.get("dropped")]
        if not names:
            return self._redraw(job, UNSAFE)
        self._drop_copies(job)   # every image is saved, so the renders are over
        try:
            record = self._load(job["character"])
            if job["label"] == "sheets":
                expressions = [n for n in names if n.startswith("expression-")]
                if expressions:
                    record["sheets"]["expressions"] = expressions
                record["sheets"].update((n.removesuffix(".png"), n) for n in names if n not in expressions)
                if "turnaround.png" in names:
                    self._build_colour_guide(record)
            elif not any(r["n"] == job["round"] for r in record["rounds"]):   # a crash before the queue was saved repeats this step
                record["rounds"].append({"n": job["round"], "type": "vary" if job["label"] == "variations" else "reroll",
                                         "from": job["from"], "note": job["note"], "answers": job["answers"], "images": names})
            self._save(record)
        except KeyError as e:
            if e.args and e.args[0] == job["character"]:   # the character's gone, and its images with it
                jobs.remove(job)
            else:
                self._fail(job, "This character's record is damaged")
        except (ValueError, TypeError, AttributeError):
            self._fail(job, "This character's record is damaged")
        else:
            jobs.remove(job)

    def _redraw(self, job: dict, error: str) -> None:
        """Fails the batch with nothing kept: a retry draws them all afresh."""
        for item in job["items"]:
            item.update(done=False, dropped=False, rerolled=False, unchecked=False, comfy_id=None)
            self._reseed(item)
        self._fail(job, error)

    def _finish_pictures(self, jobs: list[dict], job: dict) -> None:
        """Each picture gets what passed. Older results that weren't kept go, unless nothing new passed."""
        self._drop_copies(job)
        try:
            record = self._session(job["character"])
            stale = []
            for index in {i["picture"] for i in job["items"]}:
                entry = record["pictures"][index]
                new = [i["name"] for i in job["items"] if i["picture"] == index and not i.get("dropped")]
                if new:
                    stale += [n for n in entry["results"] if n not in entry["kept"] and n not in new]
                entry["results"] = [n for n in entry["results"] if n not in stale and n not in new] + new
                entry["nothing_passed"] = not new
            self._save_session(record)
            # one batch per session at a time, so a file no picture lists is stale or left by a replaced batch
            listed = {n for p in record["pictures"] for n in p["results"]}
            for path in (self._pdir(record["id"]) / "candidates").glob("*"):
                if path.name not in listed:
                    self._unlink(path)
        except KeyError:   # the session's gone, and its images with it
            jobs.remove(job)
        except (ValueError, TypeError, AttributeError, IndexError):
            self._fail(job, "This picture set's record is damaged")
        else:
            jobs.remove(job)

    def _fail(self, job: dict, error: str) -> None:
        self._drop_copies(job)
        job.update(status="failed", error=error)
        for item in job["items"]:
            item["comfy_id"] = None

    def _tried(self, jobs: list[dict], job: dict, item: dict, error: OSError) -> None:
        """A try went wrong. A 4xx won't change, and the last attempt fails the batch; anything else raises so the worker logs it."""
        if isinstance(error, urllib.error.HTTPError) and error.code < 500:
            self._fail(job, f"ComfyUI refused this image ({error.code})")
        elif item["attempts"] >= MAX_ATTEMPTS:
            self._fail(job, f"This image failed after {MAX_ATTEMPTS} tries")
        else:
            self._write_jobs(jobs)
            raise error

    def _poll(self, jobs: list[dict], job: dict, item: dict) -> bool:
        """Follow the render in progress. True if it's still going."""
        queue = self.comfy.queue()   # read before history: a job that's left the queue is then already in history
        in_comfy = {q[1] for q in queue["queue_running"] + queue["queue_pending"]}
        entry = self.comfy.history(item["comfy_id"])
        if entry and entry.get("status", {}).get("completed"):
            save = next(k for k, n in item["workflow"].items() if n["class_type"] == "SaveImage")
            images = entry.get("outputs", {}).get(save, {}).get("images", [])
            if images:
                try:
                    data = self.comfy.image(images[0])
                except OSError as e:
                    item["attempts"] += 1
                    self._tried(jobs, job, item, e)
                else:
                    if job.get("from_photo"):
                        self._forget_render(item["comfy_id"], entry)
                        if job["label"] != "sheets":   # checked by tick(), outside the store's lock
                            self._to_check = (job["id"], item["name"], data)
                            return True
                    _write_bytes_atomic(self._file(job["character"], item["name"]), data)
                    item["done"] = True
                    self._advance(jobs, job)
            else:
                self._fail(job, "ComfyUI finished without an image")
        elif entry and entry.get("status", {}).get("status_str") == "error":
            self._fail(job, "ComfyUI hit an error on this image")
        elif item["comfy_id"] in in_comfy:
            return True
        elif item["attempts"] >= MAX_ATTEMPTS:
            self._fail(job, f"ComfyUI lost this image {MAX_ATTEMPTS} times")
        else:   # a restart on either side: put it back in line rather than failing it
            item["comfy_id"] = None
            job["status"] = "waiting"
        self._write_jobs(jobs)
        return False

    def _submit(self, jobs: list[dict], job: dict) -> None:
        item = next((i for i in job["items"] if not i["done"]), None)
        if item is None:   # a retry of a batch whose images are all saved
            self._finish_batch(jobs, job)
            return self._write_jobs(jobs)
        if not job.get("ollama_freed"):
            job["ollama_freed"] = True
            try:
                self.comfy.free_ollama()
            except OSError:
                pass   # best effort: a model left loaded slows the render, it doesn't stop it
        item["attempts"] = item.get("attempts", 0) + 1
        try:
            # node id -> file in the batch's folder. A "source" is the one picture of a character batch, for node 40.
            uploads = item.get("uploads") or ({"40": item["source"]} if item.get("source") else {})
            for node, source in uploads.items():
                # A random name: ComfyUI's input folder is shared, and it must not reveal the private link.
                if source.endswith(".jpg"):   # something uploaded to us; renders are PNG
                    path = self._home(job["character"]) / (source if "/" in source else f"photos/{source}")
                else:
                    path = self._file(job["character"], source)
                data = path.read_bytes()
                name = f"{uuid.uuid4().hex}{path.suffix}"
                if job.get("from_photo"):   # the photo, or a picture that may show its face: gone when the job ends
                    job.setdefault("copies", []).append(name)   # noted first: a failed upload may still have landed
                    image = self.comfy.upload(name, data, COPY_FOLDER)
                else:
                    image = self.comfy.upload(name, data)
                item["workflow"][node]["inputs"]["image"] = image
            item["comfy_id"] = self.comfy.submit(item["workflow"])
            job["status"] = "rendering"
        except FileNotFoundError:
            self._fail(job, "The picture this was drawn from is gone")
        except OSError as e:
            self._tried(jobs, job, item, e)
        self._write_jobs(jobs)

    def _quiet(self) -> bool:
        """Has ComfyUI's queue stayed empty long enough? Every call is one check; anything in the queue starts it over."""
        queue = self.comfy.queue()
        if queue["queue_running"] or queue["queue_pending"]:
            self._quiet_checks = 0
            return False
        if not self._quiet_checks:
            self._quiet_since = self.clock()
        self._quiet_checks += 1
        return self._quiet_checks >= QUIET_CHECKS and self.clock() - self._quiet_since >= QUIET_SECONDS

    def tick(self) -> None:
        """One step of the worker. ComfyUI being down raises, and leaves everything in line for the next tick."""
        self._step()
        if self._to_check:
            check, self._to_check = self._to_check, None
            passed = self._passes(check[2])   # it takes a while, so players aren't kept waiting on the lock
            with self._mutex:
                self._judged(*check, passed)
            self._step()

    def _step(self) -> None:
        with self._mutex:
            if self._purged is None or self.clock() - self._purged >= PURGE_SECONDS:
                self._purged = self.clock()
                self.purge(self.now())
            jobs = self._jobs()
            if not any(j["status"] in ACTIVE for j in jobs) and not self._gpu_owed:
                self._quiet_checks = 0
                return
            rendering = next(((j, i) for j in jobs if j["status"] == "rendering" for i in j["items"] if i["comfy_id"] and not i["done"]), None)
            if rendering:
                self._gpu_owed = True
                if self._poll(jobs, *rendering):
                    return
            job = next((j for j in jobs if j["status"] in ACTIVE), None)
            if job:
                self._gpu_owed = True
            if not self._quiet():
                return
            self._quiet_checks = 0
            if job:
                self._submit(jobs, job)
            else:
                self._gpu_owed = False
                try:
                    self.comfy.free_comfy()   # hand the GPU back so the narrator's model can load
                except OSError:
                    pass


def run_worker(creator: Creator, stop: threading.Event, interval: float = 2) -> None:
    while not stop.wait(interval):
        try:
            creator.tick()
        except Exception as e:   # the worker outlives anything: the next tick tries again
            print(f"character creator worker: {e}", file=sys.stderr, flush=True)


def export(root: Path, cid: str, designs_dir: Path, design_dir: Path) -> Path:
    """An NPC or AI character becomes a normal approved design in the repo, with its picked image where the studio looks."""
    creator = Creator(root, comfy=None)
    record = creator.get(cid)
    if record["kind"] == "player":
        raise BadRequest("player characters aren't stored in the repo, so they can't be exported")
    if not record["picked"]:
        raise BadRequest("pick a candidate before exporting")
    design = to_design(record["answers"], record["kind"], record["seed"])
    design.status = "approved"
    a = record["answers"]
    place = ", ".join(x for x in (a.get("world_role"), f"home: {a['home']}" if a.get("home") else None) if x)
    if place:   # "draft:" is what Image Studio shows as the character's role
        design.notes.append(f"{dt.date.today().isoformat()} draft: {place}")
    design.notes.append(f"{dt.date.today().isoformat()} from the character creator ({record['kind']})")
    if a.get("signature"):
        design.notes.append(f"signature item, in the tags and not in held: {a['signature']}. Move it to held by hand if it floats on close-ups.")
    validate(design)
    try:
        picked = creator.image_path(cid, record["picked"])
    except KeyError:
        raise BadRequest("the picked image is missing, so pick another one first") from None
    slug = design.slug
    if not slug:
        raise BadRequest("this name has no letters a file name can use: edit the name first")
    path = Path(designs_dir) / f"{slug}.toml"
    folder = Path(design_dir) / slug
    if path.exists() or folder.exists():
        raise BadRequest(f"{slug} already exists: rename this character first")
    fd, tmp = tempfile.mkstemp(dir=designs_dir, suffix=".tmp")   # not *.toml, so load_designs can't read it half-written
    os.close(fd)
    try:
        save_design(design, Path(tmp))
        _write_bytes_atomic(folder / "candidates" / f"r1-c1-{design.seed}.png", picked.read_bytes())
        os.link(tmp, path)   # all or nothing, and it can't replace a design that appeared meanwhile
        os.chmod(path, 0o644)   # mkstemp's 0o600 would make it unreadable to anyone else who shares the repo
    except FileExistsError:
        raise BadRequest(f"{slug} already exists: rename this character first") from None
    finally:
        os.unlink(tmp)
    return path


def owner_token(root: Path) -> str:
    """Created once, readable only by the service. It's never logged or shown: the owner reads the file."""
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    path = root / "owner.token"
    # Written in full first and then linked into place, so a crash can't leave an empty file for a later start to trust.
    fd, tmp = tempfile.mkstemp(dir=root, suffix=".tmp")   # mode 0o600
    try:
        with os.fdopen(fd, "w") as f:
            f.write(secrets.token_urlsafe(24) + "\n")
        try:
            os.link(tmp, path)
        except FileExistsError:
            pass
    finally:
        os.unlink(tmp)
    token = path.read_text().strip()
    if not token:
        raise ValueError(f"{path} is empty: delete it to have a new owner link made")
    return token


PUBLIC_ACTIONS = {
    "generate": lambda c, cid, b: c.generate(cid, b.get("note", "")),
    "vary": lambda c, cid, b: c.vary(cid, b.get("round"), b.get("n"), b.get("strength"), b.get("note", "")),
    "pick": lambda c, cid, b: c.pick(cid, b.get("round"), b.get("n")),
    "favourite": lambda c, cid, b: c.favourite(cid, b.get("round"), b.get("n")),
    "lock": lambda c, cid, b: c.lock(cid),
    "sheet": lambda c, cid, b: c.redo_sheet(cid, b.get("sheet")),
    "retry": lambda c, cid, b: c.retry(cid),
}
PICTURE_ACTIONS = {   # picture sessions, only when photos are on; the ones taking an upload get the large body limit
    "face": lambda c, pid, b: c.add_face(pid, b),
    "picture": lambda c, pid, b: c.add_picture(pid, b),
    "make": lambda c, pid, b: c.make(pid, b.get("face"), b.get("picture")),
    "keep": lambda c, pid, b: c.keep(pid, b.get("name")),
    "remove": lambda c, pid, b: c.remove_result(pid, b.get("name")),
    "retry": lambda c, pid, b: c.retry_session(pid),
}
PHOTO_ACTIONS = {   # only when photos are on
    "read_photo": lambda c, cid, b: c.read_photo(cid),
    "generate_photo": lambda c, cid, b: c.generate_from_photo(cid, b.get("note", ""), b.get("attributes")),
}
OWNER_ACTIONS = {
    **PUBLIC_ACTIONS,
    "accept": lambda c, cid, b: c.accept(cid),
    "decline": lambda c, cid, b: c.decline(cid, b.get("note", "")),
}


def options(photos: bool = False) -> dict:
    return {"photos": photos, "questions": QUESTIONS, "strengths": list(DENOISE), "sheets": list(SHEETS), "expressions": [e[0] for e in EXPRESSIONS],
            "candidates": CANDIDATES_PER_ROUND, "rules": page_rules(), "wardrobe": wardrobe_options()}


def make_server(host: str, port: int, creator: Creator, owner: str) -> ThreadingHTTPServer:
    if not owner:
        raise ValueError("the owner token is empty")

    class Handler(BaseHTTPRequestHandler):
        def _send(self, status: int, payload) -> None:
            self._bytes(status, json.dumps(payload).encode(), "application/json", "no-store")

        def _bytes(self, status: int, raw: bytes, ctype: str, cache: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", cache)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _not_found(self) -> None:
            self._send(404, {"error": "not found"})

        def _guarded(self, fn) -> None:
            try:
                fn()
            except KeyError:
                self._not_found()
            except Busy as e:
                self._send(429, {"error": str(e)})
            except BadRequest as e:
                self._send(400, {"error": str(e)})
            except VisionDown as e:
                self._send(502, {"error": str(e)})
            except OSError:   # the disk: requests don't touch ComfyUI, and paths in the message hold tokens
                self._send(502, {"error": "the character store didn't answer"})
            except ValueError:
                self._send(500, {"error": "the character's data is unreadable"})

        def _route(self) -> tuple[bool, list[str]] | None:
            """(is the owner, path parts), or None for a path that doesn't exist, which a wrong owner token also is."""
            path = self.path.split("?", 1)[0]
            if not path.startswith(PREFIX + "/"):
                return None
            parts = path[len(PREFIX) + 1:].split("/")
            if parts[0] != "owner":
                return False, parts
            if len(parts) < 3 or not parts[1] or not owner or not hmac.compare_digest(parts[1].encode(), owner.encode()):
                return None
            return True, parts[2:]

        def do_GET(self):
            # The one page served from here; the creator's own page is a static file in front of this service.
            if creator.photos and self.path.split("?", 1)[0] == "/create/face/":
                return self._bytes(200, FACE_PAGE.read_bytes(), "text/html; charset=utf-8", "no-store")
            match self._route():
                case (_, ["options"]):
                    self._send(200, options(creator.photos))
                case (True, ["characters"]):
                    self._guarded(lambda: self._send(200, {"characters": creator.list_all()}))
                case (_, ["characters", cid]):
                    self._guarded(lambda: self._send(200, creator.get(cid)))
                case (_, ["characters", cid, "image", name]):
                    self._guarded(lambda: self._bytes(200, creator.image_path(cid, name).read_bytes(), "image/png",
                                                      "no-store" if creator.get(cid)["from_photo"] else "private"))
                case (True, ["pictures"]) if creator.photos:
                    self._guarded(lambda: self._send(200, {"sessions": creator.list_sessions()}))
                case (_, ["pictures", pid]) if creator.photos:
                    self._guarded(lambda: self._send(200, creator.get_session(pid)))
                case (_, ["pictures", pid, "image", name]) if creator.photos:
                    self._guarded(lambda: self._bytes(200, creator.session_image(pid, name).read_bytes(), "image/png", "no-store"))
                case _:
                    self._not_found()

        def _write(self, method: str) -> None:
            route = self._route()
            if route is None:
                return self._not_found()
            is_owner, parts = route
            actions = OWNER_ACTIONS if is_owner else PUBLIC_ACTIONS
            if creator.photos:
                actions = {**actions, **PHOTO_ACTIONS}
            cid, status, limit = None, 200, MAX_BODY
            match (method, parts):
                case ("POST", ["characters"]):
                    status = 201

                    def run(b):
                        return creator.create(b.get("kind"), b.get("answers"), by_owner=is_owner)
                case ("POST", ["pictures"]) if creator.photos:
                    status = 201

                    def run(b):
                        return creator.create_session(b)
                case ("POST", ["pictures", pid, action]) if creator.photos and action in PICTURE_ACTIONS:
                    if action in ("face", "picture"):
                        limit = MAX_PHOTO_BODY

                    def run(b):
                        return PICTURE_ACTIONS[action](creator, pid, b)
                case ("DELETE", ["pictures", pid]) if creator.photos:
                    def run(b):
                        creator.delete_session(pid)
                        return {}
                case ("POST", ["characters", cid, action]) if action in actions:
                    def run(b):
                        return actions[action](creator, cid, b)
                case ("PUT", ["characters", cid, "answers"]):
                    def run(b):
                        return creator.update_answers(cid, b)
                case ("POST", ["characters", cid, "photo"]) if creator.photos:
                    limit = MAX_PHOTO_BODY

                    def run(b):
                        return creator.add_photo(cid, b)
                case ("DELETE", ["characters", cid, "photo"]) if creator.photos:
                    def run(b):
                        return creator.delete_photos(cid)
                case ("DELETE", ["characters", cid]):
                    def run(b):
                        creator.delete(cid)
                        return {}
                case _:
                    return self._not_found()
            self.close_connection = True   # any refused body stays unread
            # Requiring JSON and a matching Origin stops other websites writing through a player's browser.
            if self.headers.get("Content-Type", "").split(";")[0].strip() != "application/json":
                return self._send(415, {"error": "expected JSON"})
            origin = self.headers.get("Origin")
            if origin is not None and urllib.parse.urlsplit(origin).netloc != self.headers.get("Host"):
                return self._send(403, {"error": "wrong origin"})
            try:
                length = int(self.headers.get("Content-Length", 0))
            except ValueError:
                return self._send(400, {"error": "bad length"})
            if not 0 <= length <= limit:
                return self._send(413, {"error": "too large"})
            try:
                raw = self.rfile.read(length)
                body = json.loads(raw) if raw else {}
            except (ValueError, RecursionError):   # RecursionError: nested too deeply
                return self._send(400, {"error": "bad JSON"})
            if not isinstance(body, dict):
                return self._send(400, {"error": "expected an object"})

            def respond():
                # A character link reads its own record, but NPCs and AI characters only change on the owner route,
                # so whoever suggested one can't re-roll it after it's accepted.
                if cid is not None and not is_owner and creator._load(cid)["kind"] != "player":
                    return self._send(403, {"error": "only the owner can change this character"})
                self._send(status, run(body))

            self._guarded(respond)

        def do_POST(self):
            self._write("POST")

        def do_PUT(self):
            self._write("PUT")

        def do_DELETE(self):
            self._write("DELETE")

        def log_message(self, *args):
            pass   # paths hold the private links

    return ThreadingHTTPServer((host, port), Handler)


def export_main(argv: list[str]) -> None:
    parser = argparse.ArgumentParser(prog="tools.character_creator export")
    parser.add_argument("id")
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--designs-dir", type=Path, required=True)
    parser.add_argument("--design-dir", type=Path, required=True)
    if argv and TOKEN.match(argv[0]):   # an id can start with "-" (token_urlsafe), which argparse would take for an option
        argv = [*argv[1:], "--", argv[0]]
    args = parser.parse_args(argv)
    try:
        print(export(args.state, args.id, args.designs_dir, args.design_dir))
    except BadRequest as e:
        raise SystemExit(str(e)) from None
    except KeyError:
        raise SystemExit("no character with that id") from None


def main(argv: list[str] | None = None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["export"]:
        return export_main(argv[1:])
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--comfy", default="http://127.0.0.1:8188")
    parser.add_argument("--ollama", default="http://127.0.0.1:11434")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8768)
    args = parser.parse_args(argv)
    # a client_id of our own: ComfyUI then keeps our output names off the Studio's websocket viewers
    creator = Creator(args.root, Comfy(args.comfy, args.ollama, client_id=uuid.uuid4().hex), photos=os.environ.get("NIGHTWIRE_PHOTOS") == "1",
                      comfy_input=os.environ.get("COMFY_INPUT"), comfy_output=os.environ.get("COMFY_OUTPUT"),
                      vision=ollama_vision(os.environ.get("OLLAMA_URL") or NUC_OLLAMA))
    server = make_server(args.host, args.port, creator, owner_token(args.root))
    threading.Thread(target=run_worker, args=(creator, threading.Event()), daemon=True).start()
    server.serve_forever()


if __name__ == "__main__":
    main()
