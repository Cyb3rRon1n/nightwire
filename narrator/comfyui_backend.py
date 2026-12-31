import base64
import asyncio
import io
import os
import subprocess
import time
import uuid
from urllib.parse import urlparse
from collections.abc import Awaitable, Callable

import httpx

from narrator import together
from narrator.design_sheets import UPSCALER, _TILED
from narrator.face import flatten
from narrator.image_prompt import NEGATIVE

# The GPU box is a laptop (RTX 2080 Max-Q): back-to-back renders held it at 87 C, throttled, with the fans at full noise
# (2026-11-12). Before each batch job, wait for it to cool when it runs hot. NIGHTWIRE_GPU_COOL=0 turns this off.
GPU_HOT_C, GPU_COOL_C, GPU_COOL_MAX_S = 80, 68, 600


def gpu_temp(host: str) -> int | None:
    """GPU temperature over ssh (the box's key login); None when it can't be read."""
    try:
        r = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5", host,
                            "nvidia-smi --query-gpu=temperature.gpu --format=csv,noheader"], capture_output=True, text=True, timeout=15)
        return int(r.stdout.split()[0]) if r.returncode == 0 else None
    except Exception:  # noqa: BLE001 - cooling is best effort; never block a render on it
        return None

_NEGATIVE_PROMPT = "blurry, deformed, extra limbs, bad anatomy, watermark, text, low quality"
_STEPS = 20
_CFG = 7.0
_SAMPLER = "euler"
_SCHEDULER = "normal"
_PORTRAIT_SIZE = (512, 768)
_SCENE_SIZE = (512, 512)
_NOOBAI_CHECKPOINT = "NoobAI-XL-Vpred-v1.0.safetensors"
_SD15_CHECKPOINT = "v1-5-pruned-emaonly-fp16.safetensors"
_NOOBAI_PORTRAIT_SIZE = (832, 1216)
_NOOBAI_SCENE_SIZE = (1216, 832)
_NOOBAI_STEPS = 28
_NOOBAI_RESCALE = 0.6


_BLANK = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")
PHOTO_STRENGTH = 0.86  # a player's photo, flattened first (narrator/face.py); lower keeps photo shading (2026-12-28)
SKETCH_STRENGTH = 0.35  # a sketch already looks like the player; at 0.6 the face drifts and frowns (invented faces, 2026-12-29)
COMPOSE_FINISH = 0.3  # at 0.45 the captain grew darker and his headset changed (2026-12-30)
HOUSE_LORA, HOUSE_STRENGTH = "nw_house.safetensors", 0.6  # trained on the owner's "same artist" picks; used if installed
SKETCH_HOUSE = 1.0  # a light repaint needs the whole house style, or the sketch's own hard lines stay (owner, 2026-12-30)
MOMENT_STRENGTH = 0.8  # the player in a real place: 0.85 loses the place, 0.72 the footing (2026-12-28)
START_STRENGTH = 0.85  # how far a new image may move from its starting art (owner test 2026-11-07)


POSE_GUIDE = "noob_openpose_pre.safetensors"  # already used by the character sheets


def _fitted(png: bytes, size: tuple[int, int]) -> bytes:
    from PIL import Image, ImageOps  # only here: the picture tools must import without it
    out = io.BytesIO()
    ImageOps.fit(Image.open(io.BytesIO(png)).convert("RGB"), size).save(out, "PNG")
    return out.getvalue()


class ComfyUIBackend:
    """Talks to a real ComfyUI instance's HTTP API - workflow-graph shape
    (CheckpointLoaderSimple -> two CLIPTextEncode -> EmptyLatentImage ->
    KSampler -> VAEDecode -> SaveImage) and the submit/fetch sequence are a
    technical reference from oracle's own working ComfyUIBackend (the same
    external tool's API, not a design decision being copied).

    Polls GET /history instead of the websocket progress stream oracle's
    version uses - nightwire's ImageBackend protocol has no progress
    callback to feed, so there's nothing to stream to; polling avoids a
    new dependency (websockets) for a capability nothing would use.

    A portrait starts from the player's first photo (noobai profile), the
    owner's photo-to-anime method; scenes still ignore reference_paths
    (scenes are painted without people).

    Profiles: "sd15" is the original graph; "noobai" (NoobAI-XL v-pred,
    optional LoRA, RescaleCFG) is the Phase 19a owner-approved anime look
    and expects Danbooru-style tag prompts (wants_tags).
    """

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:8188",
        checkpoint: str | None = None,
        timeout: float = 300.0,
        poll_interval: float = 1.0,
        client: httpx.AsyncClient | None = None,
        sleep_fn: Callable[[float], Awaitable[None]] | None = None,
        profile: str = "sd15",
        lora: str | None = None,
        lora_strength: float = 0.6,
        sampler: str | None = None,
        scheduler: str | None = None,
        cfg: float | None = None,
    ) -> None:
        if profile not in ("noobai", "sd15"):
            raise ValueError(f"Unknown ComfyUI profile {profile!r}. Valid profiles: 'noobai', 'sd15'.")
        self.profile = profile
        self.wants_tags = profile == "noobai"
        self.checkpoint = checkpoint or (_NOOBAI_CHECKPOINT if self.wants_tags else _SD15_CHECKPOINT)
        self.lora = lora or None
        self.lora_strength = lora_strength
        self.sampler = sampler or _SAMPLER
        self.scheduler = scheduler or _SCHEDULER
        self.cfg = cfg if cfg is not None else (4.5 if self.wants_tags else _CFG)
        self.timeout = timeout
        self.poll_interval = poll_interval
        self.on_submit: Callable[[str], None] | None = None
        self._client = client or httpx.AsyncClient(base_url=base_url.rstrip("/"), timeout=30.0)
        host = urlparse(base_url).hostname or ""
        self._gpu_host = None if client is not None or host in ("127.0.0.1", "localhost") or os.environ.get("NIGHTWIRE_GPU_COOL") == "0" else host
        self._gpu_temp = gpu_temp
        if sleep_fn is not None:
            self._sleep = sleep_fn
        else:
            import asyncio

            self._sleep = asyncio.sleep

    def _build_workflow(self, prompt: str, seed: int, width: int, height: int, filename_prefix: str,
                        negative: str | None = None) -> dict:
        if not self.wants_tags:
            return self._sd15_workflow(prompt, seed, width, height, filename_prefix, negative)
        wf = {"4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": self.checkpoint}}}
        model, clip = ["4", 0], ["4", 1]
        if self.lora:
            wf["20"] = {"class_type": "LoraLoader", "inputs": {"model": model, "clip": clip, "lora_name": self.lora,
                        "strength_model": self.lora_strength, "strength_clip": self.lora_strength}}
            model, clip = ["20", 0], ["20", 1]
        wf["21"] = {"class_type": "ModelSamplingDiscrete", "inputs": {"model": model, "sampling": "v_prediction", "zsnr": True}}
        wf["22"] = {"class_type": "RescaleCFG", "inputs": {"model": ["21", 0], "multiplier": _NOOBAI_RESCALE}}
        wf["10"] = {"class_type": "CLIPSetLastLayer", "inputs": {"clip": clip, "stop_at_clip_layer": -2}}
        wf["5"] = {"class_type": "EmptyLatentImage", "inputs": {"width": width, "height": height, "batch_size": 1}}
        wf["6"] = {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["10", 0]}}
        wf["7"] = {"class_type": "CLIPTextEncode", "inputs": {"text": negative or NEGATIVE, "clip": ["10", 0]}}
        wf["3"] = {"class_type": "KSampler", "inputs": {
            "seed": seed, "steps": _NOOBAI_STEPS, "cfg": self.cfg, "sampler_name": self.sampler,
            "scheduler": self.scheduler, "denoise": 1.0, "model": ["22", 0],
            "positive": ["6", 0], "negative": ["7", 0], "latent_image": ["5", 0]}}
        wf["8"] = {"class_type": "VAEDecodeTiled", "inputs": {"samples": ["3", 0], "vae": ["4", 2], "tile_size": 512,
                   "overlap": 64, "temporal_size": 64, "temporal_overlap": 8}}
        wf["9"] = {"class_type": "SaveImage", "inputs": {"filename_prefix": filename_prefix, "images": ["8", 0]}}
        return wf

    def _sd15_workflow(self, prompt: str, seed: int, width: int, height: int, filename_prefix: str,
                       negative: str | None) -> dict:
        return {
            "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": self.checkpoint}},
            "5": {"class_type": "EmptyLatentImage", "inputs": {"width": width, "height": height, "batch_size": 1}},
            "6": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["4", 1]}},
            "7": {"class_type": "CLIPTextEncode", "inputs": {"text": negative or _NEGATIVE_PROMPT, "clip": ["4", 1]}},
            "3": {
                "class_type": "KSampler",
                "inputs": {
                    "seed": seed,
                    "steps": _STEPS,
                    "cfg": self.cfg,
                    "sampler_name": self.sampler,
                    "scheduler": self.scheduler,
                    "denoise": 1.0,
                    "model": ["4", 0],
                    "positive": ["6", 0],
                    "negative": ["7", 0],
                    "latent_image": ["5", 0],
                },
            },
            "8": {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
            "9": {"class_type": "SaveImage", "inputs": {"filename_prefix": filename_prefix, "images": ["8", 0]}},
        }

    async def _generate(self, prompt: str, width: int, height: int, filename_prefix: str,
                        negative: str | None = None, start_image: bytes | None = None, keep: bool = False,
                        pose: bytes | None = None, strength: float | None = None) -> bytes:
        seed = uuid.uuid4().int & 0xFFFFFFFF
        workflow = self._build_workflow(prompt, seed, width, height, filename_prefix, negative)
        name = None
        if filename_prefix in ("nightwire_portrait", "nightwire_moment") and self.wants_tags:
            await self._add_house_style(workflow, SKETCH_HOUSE if strength == SKETCH_STRENGTH else HOUSE_STRENGTH)
        if start_image is not None and self.wants_tags:
            # Start from approved art instead of noise, so a new place keeps the approved look (owner 2026-11-07
            # test: 85% from the district art; text-only came out brighter and near-photoreal).
            name = await self.upload_image(f"nightwire_start_{seed}.jpg", start_image)
            del workflow["5"]
            workflow["70"] = {"class_type": "LoadImage", "inputs": {"image": name}}
            workflow["72"] = {"class_type": "ImageScale", "inputs": {"image": ["70", 0], "upscale_method": "lanczos",
                                                                     "width": width, "height": height, "crop": "center"}}
            workflow["71"] = {"class_type": "VAEEncodeTiled", "inputs": {"pixels": ["72", 0], "vae": ["4", 2], **_TILED}}
            workflow["3"]["inputs"].update(latent_image=["71", 0],
                                             denoise=strength or {"nightwire_portrait": PHOTO_STRENGTH, "nightwire_moment": MOMENT_STRENGTH}.get(filename_prefix, START_STRENGTH))
        await self._add_pose(workflow, pose)
        if self.wants_tags and filename_prefix in ("nightwire_scene", "nightwire_moment"):
            # Finished, not a draft (owner 2026-11-07): 2x AnimeSharp in the same job, ~1-6 s on the RTX 2080.
            workflow["30"] = {"class_type": "UpscaleModelLoader", "inputs": {"model_name": UPSCALER}}
            workflow["31"] = {"class_type": "ImageUpscaleWithModel", "inputs": {"upscale_model": ["30", 0],
                                                                               "image": workflow["9"]["inputs"]["images"]}}
            workflow["9"]["inputs"]["images"] = ["31", 0]
        try:
            return await self.run_workflow(workflow)
        finally:
            if name and filename_prefix == "nightwire_portrait":
                await self._wipe(name)
            # In play the narrator needs the card next: without this, qwen3:8b reloaded with 0.6 of 6 GB in VRAM
            # (playthrough 2026-11-07). Batch tools call run_workflow directly and keep their models loaded.
            if not keep:
                await self._free()

    async def _cool_down(self) -> None:
        """Hot (>= GPU_HOT_C): wait until GPU_COOL_C, at most GPU_COOL_MAX_S. Unreadable temperature: go on."""
        if not self._gpu_host:
            return
        t = self._gpu_temp(self._gpu_host)
        if t is None or t < GPU_HOT_C:
            return
        waited = 0
        while t is not None and t > GPU_COOL_C and waited < GPU_COOL_MAX_S:
            await self._sleep(15)
            waited += 15
            t = self._gpu_temp(self._gpu_host)
        print(f"gpu cooled to {t} C after {waited}s", flush=True)

    async def upload_image(self, name: str, png: bytes) -> str:
        """Put an image in ComfyUI's input folder; returns the name a LoadImage node should use."""
        r = await self._client.post("/upload/image", files={"image": (name, png, "image/png")}, data={"overwrite": "true"})
        r.raise_for_status()
        return r.json()["name"]

    async def run_workflow(self, workflow: dict, node: str | None = None) -> bytes:
        """Submit any ComfyUI workflow, wait for it, return the first output image's (or audio file's) bytes.
        `node`: take the output of that node only (a LoadVideo also lists its input clip as an output)."""
        await self._cool_down()
        submit = await self._client.post("/prompt", json={"prompt": workflow})
        submit.raise_for_status()
        prompt_id = submit.json()["prompt_id"]
        if self.on_submit:  # Train records its own prompt ids, so a stop cancels only those
            self.on_submit(prompt_id)

        deadline = time.monotonic() + self.timeout
        history: dict = {}
        try:
            while time.monotonic() < deadline:
                response = await self._client.get(f"/history/{prompt_id}")
                response.raise_for_status()
                history = response.json()
                if history.get(prompt_id, {}).get("outputs"):
                    break
                status = history.get(prompt_id, {}).get("status", {})
                if status.get("status_str") == "error":  # a failed job never gets outputs: say why now, don't wait out the timeout
                    err = next((m[1] for m in status.get("messages", []) if m and m[0] == "execution_error"), {})
                    raise RuntimeError(f"ComfyUI job failed in {err.get('node_type', '?')}: {err.get('exception_message', '').strip()}")
                await self._sleep(self.poll_interval)
            else:
                raise TimeoutError(f"ComfyUI didn't finish generating within {self.timeout}s")
        except asyncio.CancelledError:  # only this job: the Studio may have its own in the queue
            await self._client.post("/queue", json={"delete": [prompt_id]})
            await self._client.post("/interrupt", json={"prompt_id": prompt_id})
            for _ in range(20):  # it stops at the next step; only then can the card be given to the storyteller
                running = (await self._client.get("/queue")).json().get("queue_running", [])
                if not any(prompt_id in job for job in running):
                    break
                await self._sleep(0.25)
            await self.make_room()
            raise

        outputs = history[prompt_id]["outputs"]
        if node is not None:
            outputs = {node: outputs.get(node, {})}
        image_info = next(
            (f for node_output in outputs.values() for f in node_output.get("images", []) + node_output.get("audio", [])),
            None,
        )
        if image_info is None:
            raise RuntimeError(f"ComfyUI returned no images or audio for prompt {prompt_id}")

        view = await self._client.get(
            "/view",
            params={
                "filename": image_info["filename"],
                "subfolder": image_info.get("subfolder", ""),
                "type": image_info.get("type", "output"),
            },
        )
        view.raise_for_status()
        return view.content

    async def _add_house_style(self, workflow: dict, strength: float = HOUSE_STRENGTH) -> None:
        try:
            r = await self._client.get("/object_info/LoraLoader")
            names = r.json()["LoraLoader"]["input"]["required"]["lora_name"][0]
        except Exception:  # noqa: BLE001 - the portrait still works without it
            return
        if HOUSE_LORA not in names:
            return
        src = "20" if "20" in workflow else "4"
        workflow["21"]["inputs"]["model"], workflow["10"]["inputs"]["clip"] = ["81", 0], ["81", 1]
        workflow["81"] = {"class_type": "LoraLoader", "inputs": {"model": [src, 0], "clip": [src, 1], "lora_name": HOUSE_LORA,
                          "strength_model": strength, "strength_clip": strength}}

    async def make_room(self) -> bool:
        """An idle picture tool gives the card back. 2026-12-28: the Studio's last models filled it, the storyteller
        started with 3 of 37 layers on the card, and a new player's opening took minutes."""
        try:
            q = (await self._client.get("/queue", timeout=3)).json()
            if not q.get("queue_running") and not q.get("queue_pending"):
                await self._client.post("/free", json={"unload_models": True, "free_memory": True}, timeout=3)
                return True
        except Exception:  # noqa: BLE001 - only a speed-up
            pass
        return False

    async def _add_pose(self, wf: dict, pose: bytes | None) -> None:
        """A stick figure says where a person stands. Skipped when the picture server has no pose guide."""
        if pose is None:
            return
        info = (await self._client.get("/object_info/ControlNetLoader")).json()
        if POSE_GUIDE not in info["ControlNetLoader"]["input"]["required"]["control_net_name"][0]:
            return
        ks = wf["3"]["inputs"]
        wf["60"] = {"class_type": "ControlNetLoader", "inputs": {"control_net_name": POSE_GUIDE}}
        wf["61"] = {"class_type": "LoadImage", "inputs": {"image": await self.upload_image("nightwire_pose.png", pose)}}
        wf["62"] = {"class_type": "ControlNetApplyAdvanced", "inputs": {
            "positive": ks["positive"], "negative": ks["negative"], "control_net": ["60", 0], "image": ["61", 0],
            "strength": 0.9, "start_percent": 0.0, "end_percent": 0.8, "vae": ["4", 2]}}
        ks.update(positive=["62", 0], negative=["62", 1])

    async def add_person(self, sketch: bytes, mask: bytes, prompt: str, negative: str, model: str, strength: float,
                         pose: bytes | None = None) -> bytes:
        """Redraws only the masked part of a picture, with that character's own model (narrator/together.py)."""
        seed, prefix = uuid.uuid4().int & 0xFFFFFFFF, "nightwire_moment"
        wf = self._build_workflow(prompt, seed, *_NOOBAI_SCENE_SIZE, prefix, negative)
        await self._add_house_style(wf)
        del wf["5"]
        names = (await self._client.get("/object_info/LoraLoader")).json()["LoraLoader"]["input"]["required"]["lora_name"][0]
        if model in names:
            wf["23"] = {"class_type": "LoraLoaderModelOnly", "inputs": {"model": wf["3"]["inputs"]["model"], "lora_name": model,
                                                                        "strength_model": together.MODEL_STRENGTH}}
            wf["3"]["inputs"]["model"] = ["23", 0]
        wf["70"] = {"class_type": "LoadImage", "inputs": {"image": await self.upload_image("nightwire_start_two.png", sketch)}}
        wf["73"] = {"class_type": "LoadImageMask", "inputs": {"image": await self.upload_image("nightwire_mask_two.png", mask), "channel": "red"}}
        wf["71"] = {"class_type": "VAEEncodeTiled", "inputs": {"pixels": ["70", 0], "vae": ["4", 2], **_TILED}}
        wf["74"] = {"class_type": "SetLatentNoiseMask", "inputs": {"samples": ["71", 0], "mask": ["73", 0]}}
        wf["3"]["inputs"].update(latent_image=["74", 0], denoise=strength)
        await self._add_pose(wf, pose)
        wf["30"] = {"class_type": "UpscaleModelLoader", "inputs": {"model_name": UPSCALER}}
        wf["31"] = {"class_type": "ImageUpscaleWithModel", "inputs": {"upscale_model": ["30", 0], "image": ["8", 0]}}
        wf["9"]["inputs"]["images"] = ["31", 0]
        return await self.run_workflow(wf)

    async def generate_together(self, player_prompt: str, negative: str, art: bytes, person: list[str], design) -> tuple[bytes, bytes]:
        """The player, then the person they are with. (both, the player alone): the same
        picture twice when the second step fails."""
        if not self.wants_tags:
            raise ValueError("This game can't take pictures.")
        size = _NOOBAI_SCENE_SIZE
        alone = await self._generate(player_prompt, *size, "nightwire_moment", "(2girls, 2boys, multiple people, clone:1.4), " + negative,
                                     together.start(art, size, person), keep=True,
                                     pose=together.player_skeleton(size, person))
        try:
            sketch, mask, outline = together.add(alone, size, design)
            best = together.MAYBE, alone
            for strength in together.STRENGTHS:
                both = await self.add_person(sketch, mask, together.prompt(design), together.negative(negative, design), f"nw_{design.slug}.safetensors", strength,
                                             together.skeleton(size, design))
                score = together.presence(alone, outline, both)
                print(f"{design.name} at {strength}: {score:.3f}", flush=True)
                best = max(best, (score, both), key=lambda b: b[0])
                if score >= together.SURE:
                    break
            return best[1], alone
        except (httpx.HTTPError, RuntimeError, KeyError, OSError) as e:
            print(f"second person not drawn: {e}", flush=True)
        finally:
            await self._free()
        return alone, alone

    async def _free(self) -> None:
        try:
            await self._client.post("/free", json={"unload_models": True, "free_memory": True})
        except Exception:  # noqa: BLE001 - best effort; a failed free must not lose the image
            pass

    async def generate_moment(self, prompt: str, negative: str, start_image: bytes | None) -> bytes:
        """The player in the story (narrator/moments.py)."""
        if not self.wants_tags:
            raise ValueError("This game can't take pictures.")
        return await self._generate(prompt, *_NOOBAI_SCENE_SIZE, "nightwire_moment", negative, start_image)

    async def compose(self, pictures: list[bytes], prompt: str, finish: str, negative: str, size: tuple[int, int] = _NOOBAI_SCENE_SIZE) -> bytes:
        """A scene from pictures: the place, the player, the other person (narrator/shot.py). The edit model keeps faces and does what the
        story says; the anime model then paints lightly over it, or the shadows stay hard and black (tests 2026-12-30)."""
        if not self.wants_tags:
            raise ValueError("This game can't take pictures.")
        place, *people = pictures
        drawn = await self.edit([_fitted(place, size), *people], prompt)  # drawn onto the place itself, not onto noise
        return await self._generate(finish, *size, "nightwire_moment", negative, drawn, strength=COMPOSE_FINISH)

    async def finish_figure(self, drawn: bytes, prompt: str) -> bytes:
        """The house style over a full figure (server/portrait.py)."""
        return await self._generate(prompt, *_NOOBAI_PORTRAIT_SIZE, "nightwire_portrait",
                                    NEGATIVE.replace("flat color, simple background, ", "") + ", (thick outlines:1.3), (photorealistic, 3d:1.3), tattoo, scar", drawn,
                                    strength=SKETCH_STRENGTH)

    async def edit(self, pictures: list[bytes], prompt: str, size: tuple[int, int] | None = None, angles: float = 0.0) -> bytes:
        from narrator.design_sheets import edit_workflow  # lazy: it reads the picture tools
        seed = uuid.uuid4().int & 0xFFFFFFFF
        names: list[str] = []
        try:
            for n, png in enumerate(pictures):
                names.append(await self.upload_image(f"nightwire_start_{seed}_{n}.png", png))
            return await self.run_workflow(edit_workflow(names[0], prompt, seed, angles, tuple(names[1:]), size))
        finally:
            for name in names:
                await self._wipe(name)
            await self._free()  # two big models never share the card

    async def sketch(self, photo: bytes, prompt: str) -> bytes:
        """The player's photo redrawn as a drawing that still looks like them. Words alone ("short dark brown hair, tan") drew
        a stranger (owner's own photo, 2026-12-29); this model edits the photo itself, as the Studio does to keep a character."""
        return await self.edit([photo], prompt)

    async def _wipe(self, name: str) -> None:
        # The page promises photos aren't kept, and ComfyUI has no delete: write a blank over the player's face.
        try:
            await self.upload_image(name, _BLANK)
        except Exception as e:  # noqa: BLE001 - the portrait is fine, but say the promise was missed
            print(f"could not clear player photo {name}: {e}", flush=True)

    async def generate_portrait(self, description: str, reference_photos: list[str] | None = None,
                                negative: str | None = None, sketch: bytes | None = None, keep: bool = False,
                                strength: float | None = None) -> bytes:
        width, height = _NOOBAI_PORTRAIT_SIZE if self.wants_tags else _PORTRAIT_SIZE
        if reference_photos and not self.wants_tags:  # never quietly ignore a player's photo
            raise ValueError("This game can't draw from a photo. You can still make a portrait without one.")
        photo = flatten(base64.b64decode(reference_photos[0].partition(",")[2])) if reference_photos else None
        return await self._generate(description, width, height, "nightwire_portrait", negative, sketch or photo, keep=keep,
                                    strength=strength or (SKETCH_STRENGTH if sketch else None))

    async def generate_scene(self, prompt: str, reference_paths: list[str], negative: str | None = None,
                             start_image: bytes | None = None) -> bytes:
        width, height = _NOOBAI_SCENE_SIZE if self.wants_tags else _SCENE_SIZE
        return await self._generate(prompt, width, height, "nightwire_scene", negative, start_image)
