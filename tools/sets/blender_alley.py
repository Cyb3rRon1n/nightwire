"""The test alley set (card test--stablegen-alley-3d, owner kept 2026-12-19): a 3 m lane between 7 m walls with six
landmarks that carry real shape (raised letters, fan, door frame) and their own words, eight painting cameras, and
three check angles nobody paints from (written to <OUT>.views.json).
blender -b --factory-startup --python blender_alley.py -- OUT.blend"""
import json
import sys
from math import radians

import bpy
from mathutils import Vector

out = sys.argv[sys.argv.index("--") + 1]
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene


def box(name, size, at, rot_z=0.0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=at, rotation=(0, 0, radians(rot_z)))
    o = bpy.context.active_object
    o.name = name
    o.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    return o


def pipe(name, a, b, r=0.07):
    a, b = Vector(a), Vector(b)
    d = b - a
    bpy.ops.mesh.primitive_cylinder_add(radius=r, depth=d.length, location=(a + b) / 2, vertices=16)
    o = bpy.context.active_object
    o.name = name
    o.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    return o


# the lane
box("ground", (3.0, 18.0, 0.1), (0, 7, -0.05))
box("wall_left", (0.3, 18.0, 7.0), (-1.65, 7, 3.5))
box("wall_right", (0.3, 18.0, 7.0), (1.65, 7, 3.5))
box("wall_far", (3.6, 0.3, 7.0), (0, 16.15, 3.5))
# the six landmarks
box("sign_tall_left", (0.9, 0.15, 2.6), (-1.05, 4.0, 3.6))      # vertical sign sticking out of the left wall
box("sign_wide_right", (0.1, 2.0, 0.6), (1.45, 8.0, 2.65))      # flat sign over the door
box("sign_small_left", (0.6, 0.12, 0.6), (-1.2, 10.5, 2.8))     # small square sign, far left
box("ac_unit_right", (0.5, 0.85, 0.65), (1.25, 3.0, 2.2))       # air conditioner on the right wall
pipe("pipe_vertical_left", (-1.42, 6.5, 0), (-1.42, 6.5, 7))
pipe("pipe_run_right", (1.42, -2, 4.5), (1.42, 12, 4.5))
box("door_right", (0.08, 1.0, 2.1), (1.47, 8.0, 1.05))
# detail the guides can see (round 2): letters and frames on the signs, a fan on the AC unit, door frame and handle
import random
rng = random.Random(3)
def letters(prefix, x_face, y0, y1, z0, z1, depth=0.04, axis="x", n_rows=1):
    """Raised kanji-like blocks on a sign face: a few strokes per character, in rows down or across the sign."""
    k = 0
    if axis == "x":   # sign sticks out of the wall: characters stacked vertically on both large faces (y = const)
        for face_y in (y0, y1):
            zc = z1 - 0.3
            while zc > z0 + 0.2:
                for _ in range(3):
                    w, h = rng.uniform(0.08, 0.5), rng.uniform(0.04, 0.08)
                    if rng.random() < 0.5: w, h = h, rng.uniform(0.12, 0.3)
                    box(f"{prefix}_glyph{k}", (w, depth, h), (x_face + rng.uniform(-0.15, 0.15), face_y, zc + rng.uniform(-0.1, 0.1))); k += 1
                zc -= 0.42
    else:             # flat on the wall: characters in a row along y
        yc = y0 + 0.3
        while yc < y1 - 0.2:
            for _ in range(3):
                w, h = rng.uniform(0.04, 0.08), rng.uniform(0.12, 0.35)
                if rng.random() < 0.5: w, h = rng.uniform(0.12, 0.3), rng.uniform(0.04, 0.08)
                box(f"{prefix}_glyph{k}", (depth, w, h), (x_face, yc + rng.uniform(-0.1, 0.1), (z0 + z1) / 2 + rng.uniform(-0.12, 0.12))); k += 1
            yc += 0.42
letters("sign_tall_left", -1.05, 3.92, 4.08, 2.3, 4.9)
box("sign_tall_left_frame", (1.0, 0.1, 2.75), (-1.05, 4.0, 3.6))
letters("sign_wide_right", 1.39, 7.0, 9.0, 2.35, 2.95, axis="y")
box("sign_small_left_glyph", (0.3, 0.16, 0.08), (-1.2, 10.5, 2.85)); box("sign_small_left_glyph2", (0.08, 0.16, 0.3), (-1.2, 10.5, 2.8))
bpy.ops.mesh.primitive_cylinder_add(radius=0.25, depth=0.06, location=(0.99, 3.0, 2.2), rotation=(0, radians(90), 0), vertices=32)
bpy.context.active_object.name = "ac_unit_right_fan"
for i in range(5):
    box(f"ac_unit_right_slat{i}", (0.03, 0.5, 0.02), (0.96, 3.0, 2.0 + i * 0.1))
box("door_right_frame_l", (0.15, 0.1, 2.25), (1.42, 7.45, 1.12))   # posts stand 0.08 m proud of the door face
box("door_right_frame_r", (0.15, 0.1, 2.25), (1.42, 8.55, 1.12))
box("door_right_frame_top", (0.15, 1.2, 0.15), (1.42, 8.0, 2.18))
box("door_right_step", (0.45, 1.3, 0.12), (1.3, 8.0, 0.06))
box("door_right_handle", (0.08, 0.12, 0.03), (1.4, 7.65, 1.0))
box("door_right_window", (0.03, 0.35, 0.45), (1.42, 8.0, 1.6))
for zb in (1.5, 3.5, 5.5):
    box(f"pipe_vertical_left_bracket{int(zb)}", (0.12, 0.2, 0.05), (-1.44, 6.5, zb))
# clutter
box("bin_right", (0.6, 0.6, 0.9), (1.1, 11.0, 0.45))
box("crate_left", (0.6, 0.6, 0.6), (-1.1, 7.4, 0.3))

for o in [o for o in sc.objects if o.type == "MESH"]:
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(island_margin=0.02)
    bpy.ops.object.mode_set(mode="OBJECT")


def cam(name, at, look, lens=24):
    c = bpy.data.objects.new(name, bpy.data.cameras.new(name))
    sc.collection.objects.link(c)
    c.location = at
    c.rotation_euler = (Vector(look) - Vector(at)).to_track_quat("-Z", "Y").to_euler()
    c.data.lens = lens
    return c


cam("Cam_01_mouth", (0.3, -1.5, 1.6), (0, 8, 2.5))
cam("Cam_02_right_wall", (-1.0, 2.0, 1.7), (1.5, 6.5, 2.4))
cam("Cam_03_left_wall", (1.1, 5.5, 1.7), (-1.5, 9.0, 3.0))
cam("Cam_04_reverse", (-0.4, 13.5, 1.8), (0.3, 2.0, 2.5))
cam("Cam_05_right_from_far", (-0.6, 11.0, 1.7), (1.5, 3.0, 2.4))   # round 2: the slanted walls
cam("Cam_06_left_from_mouth", (1.0, 0.0, 1.7), (-1.5, 7.0, 3.2))
cam("Cam_08_low_up", (0.2, 5.0, 0.35), (0.0, 8.0, 4.2))            # round 3: sign and box undersides
sc.camera = sc.objects["Cam_01_mouth"]
sc.render.resolution_x, sc.render.resolution_y = 1216, 832
WORDS = {"sign_tall_left": "vertical glowing red neon sign with japanese kanji",
         "sign_wide_right": "horizontal glowing cyan neon shop sign with japanese text above a door",
         "sign_small_left": "small square lit yellow sign",
         "ac_unit_right": "white air conditioner outdoor unit with round fan grille",
         "door_right": "grey steel back door with a small window and a door frame",
         "pipe": "rusty metal drain pipe", "bin": "metal trash bin", "crate": "wooden crate",
         "wall_": "old grey concrete building wall with stains", "ground": "wet cracked asphalt"}
for o in sc.objects:
    for prefix, words in WORDS.items():
        if o.type == "MESH" and o.name.startswith(prefix):
            o["prompt"] = words
VIEWS = {"View_1_low": ((0.0, 1.5, 0.6), (0, 10, 3.5)), "View_2_back_at_ac": ((-0.9, 8.5, 1.6), (1.5, 4.0, 2.5)),
         "View_3_high": ((0.6, 0.5, 4.5), (0, 9, 1.5))}
with open(out.removesuffix(".blend") + ".views.json", "w") as f:
    json.dump(VIEWS, f)
bpy.ops.object.select_all(action="DESELECT")
bpy.ops.wm.save_as_mainfile(filepath=out)
print("saved", out, len([o for o in sc.objects if o.type == "MESH"]), "meshes")
