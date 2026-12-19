"""Paint a set with StableGen (Blender add-on, GPL-3.0, drives the gpu-box ComfyUI), then save it.

Runs inside a windowed Blender, because StableGen's Generate is a modal operator:
    xvfb-run -a -s "-screen 0 1920x1080x24" blender --online-mode SET.blend --python blender_paint.py -- OUTDIR SEED
`--online-mode` allows the add-on's network use for this run only. Writes OUTDIR/painted.blend.

Every scene camera is a painting camera. Each mesh may carry its own words in the custom property "prompt"; StableGen
adds them to every view that sees the mesh.
"""
import importlib
import os
import sys
import time
import traceback

import bpy

OUT, SEED = sys.argv[sys.argv.index("--") + 1], int(sys.argv[sys.argv.index("--") + 2])
PKG = "bl_ext.user_default.stablegen"
SERVER = os.environ.get("NIGHTWIRE_COMFYUI", "192.168.10.41:8188")
CHECKPOINT = "NoobAI-XL-Vpred-v1.0.safetensors"
PROMPT = ("anime screenshot, anime coloring, cel shading, thick outlines, detailed background, scenery, no humans, "
          "narrow back alley in a Japanese city at night, old concrete walls, wet asphalt, dim lighting, "
          "muted colors, subtle neon glow")
NEG = ("worst quality, low quality, lowres, blurry, depth of field, bloom, people, person, 1girl, 1boy, "
       "oversaturated, vivid colors, english text, latin letters, watermark, signature")
state = {"step": "connect", "t0": time.time(), "seen_running": False}
os.makedirs(OUT, exist_ok=True)


def log(*a):
    print("[paint]", *a, flush=True)


def vpred_fix():
    """StableGen's SDXL graph (CLIP -1, no CFG rescale, no v-pred node) turns NoobAI v-pred into pure noise (tested
    2026-12-19). Every graph it sends gets our NoobAI setup: ModelSamplingDiscrete v_prediction + zsnr, RescaleCFG 0.6
    (clip_skip 2 is a StableGen setting, set below)."""
    base = importlib.import_module(PKG + ".workflows")._WorkflowBase
    send = base._queue_prompt

    def patched(self, prompt, *a, **k):
        for cid, node in list(prompt.items()):
            if node.get("class_type") == "CheckpointLoaderSimple" and "vpred" in str(node["inputs"].get("ckpt_name", "")).lower():
                msd, rescale = f"{cid}9901", f"{cid}9902"
                for other in prompt.values():
                    for key, v in other.get("inputs", {}).items():
                        if v == [cid, 0]:
                            other["inputs"][key] = [rescale, 0]
                prompt[msd] = {"class_type": "ModelSamplingDiscrete",
                               "inputs": {"model": [cid, 0], "sampling": "v_prediction", "zsnr": True}}
                prompt[rescale] = {"class_type": "RescaleCFG", "inputs": {"model": [msd, 0], "multiplier": 0.6}}
        return send(self, prompt, *a, **k)

    base._queue_prompt = patched


def ctx():
    win = bpy.context.window_manager.windows[0]
    area = next((a for a in win.screen.areas if a.type == "VIEW_3D"), win.screen.areas[0])
    area.type = "VIEW_3D"
    return dict(window=win, area=area, region=next(r for r in area.regions if r.type == "WINDOW"), screen=win.screen)


def setup(sc):
    preset = importlib.import_module(PKG + ".ui.presets").PRESETS["DEFAULT"]
    for k, v in preset.items():  # the stock DEFAULT preset, minus its depth model and speed LoRA (not on the box)
        if k in ("description", "controlnet_units", "lora_units") or not hasattr(sc, k):
            continue
        try:
            setattr(sc, k, v)
        except Exception as e:
            log("preset skip", k, e)
    sc.model_name = CHECKPOINT
    sc.lora_units.clear()
    sc.controlnet_units.clear()
    for kind, model, union, strength, end in (("depth", "noob_sdxl_controlnet_depth.safetensors", False, 0.6, 0.8),
                                              ("canny", "xinsir-union-sdxl-promax.safetensors", True, 0.4, 0.6)):
        u = sc.controlnet_units.add()
        u.unit_type, u.is_union, u.use_union_type = kind, union, True
        u.model_name, u.strength, u.start_percent, u.end_percent = model, strength, 0.0, end
    sc.steps, sc.cfg, sc.sampler, sc.scheduler, sc.clip_skip = 28, 5.0, "euler", "normal", 2
    sc.comfyui_prompt, sc.comfyui_negative_prompt = PROMPT, NEG
    sc.seed, sc.control_after_generate = SEED, "fixed"
    sc.texture_objects = "all"
    sc.view_blend_use_color_match = True
    sc.fallback_color = (0.005, 0.006, 0.012)  # unseen faces: near-black night shadow (a square-on wall camera and
                                               # a 75-degree slant limit both made it worse, round 3 2026-12-19)
    for o in sc.objects:
        if o.type == "MESH" and o.get("prompt"):
            o.sg_object_prompt = o["prompt"]
    sc.use_object_prompts = True
    log("cameras", len([o for o in sc.objects if o.type == "CAMERA"]))


def tick():
    try:
        sc = bpy.context.scene
        prefs = bpy.context.preferences.addons[PKG].preferences
        s = state["step"]
        if s == "connect":
            prefs.server_address, prefs.output_dir = SERVER, OUT
            with bpy.context.temp_override(**ctx()):
                bpy.ops.stablegen.check_server_status()
            state["step"] = "wait_online"
        elif s == "wait_online":
            if prefs.server_online:
                setup(sc)
                with bpy.context.temp_override(**ctx()):
                    log("generate", bpy.ops.object.test_stable())
                state["step"], state["t0"] = "painting", time.time()
            elif time.time() - state["t0"] > 90:
                log("ERROR server never came online"); bpy.ops.wm.quit_blender(); return None
        elif s == "painting":
            st = sc.generation_status
            state["seen_running"] |= st == "running"
            if st == "error":
                log("ERROR", sc.sg_last_gen_error_message); bpy.ops.wm.quit_blender(); return None
            if state["seen_running"] and st == "idle":
                log("painted in", round(time.time() - state["t0"]), "s")
                bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "painted.blend"))
                bpy.ops.wm.quit_blender(); return None
            if time.time() - state["t0"] > 2400:
                log("ERROR timeout, status", st); bpy.ops.wm.quit_blender(); return None
        return 2.0
    except Exception:
        log("ERROR", traceback.format_exc()); bpy.ops.wm.quit_blender(); return None


bpy.ops.preferences.addon_enable(module=PKG)
vpred_fix()
bpy.app.timers.register(tick, first_interval=3.0)
