"""Render a painted set from its check angles (and every painting camera) with Cycles + OSL on the CPU: StableGen's
projection material is OSL, so Eevee renders it black. The sky is left transparent for anime.night_sky.
blender -b painted.blend --python blender_render.py -- OUTDIR VIEWS.json"""
import json
import os
import sys

import bpy
from mathutils import Vector

out, views = sys.argv[sys.argv.index("--") + 1], sys.argv[sys.argv.index("--") + 2]
sc = bpy.context.scene
for name, (at, look) in json.load(open(views)).items():
    c = bpy.data.objects.new(name, bpy.data.cameras.new(name))
    sc.collection.objects.link(c)
    c.location = at
    c.rotation_euler = (Vector(look) - Vector(at)).to_track_quat("-Z", "Y").to_euler()
    c.data.lens = 24
if sc.world is None:  # flat white light: the painted colours show as painted
    sc.world = bpy.data.worlds.new("flat")
sc.world.use_nodes = True
bg = sc.world.node_tree.nodes["Background"]
bg.inputs[0].default_value, bg.inputs[1].default_value = (1, 1, 1, 1), 1.0
sc.render.engine = "CYCLES"
sc.cycles.device, sc.cycles.shading_system, sc.cycles.samples, sc.cycles.use_denoising = "CPU", True, 16, False
sc.render.film_transparent = True
sc.render.image_settings.color_mode = "RGBA"
sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = 1216, 832, 100
sc.view_settings.view_transform = "Standard"
for c in sorted([o for o in sc.objects if o.type == "CAMERA"], key=lambda o: o.name):
    sc.camera = c
    sc.render.filepath = os.path.join(out, f"{c.name}.png")
    bpy.ops.render.render(write_still=True)
    print("[render]", c.name, flush=True)
