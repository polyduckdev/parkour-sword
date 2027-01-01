"""Build + export every modular piece and prop, save environment.blend, write height_maps.json.
python3 env_build.py [render]   (house: python3 env_house.py)"""
import bpy, sys
sys.path.insert(0, "/home/claude/game/blender")
bpy.ops.wm.read_factory_settings(use_empty=True)
from env_common import *
import env_walls, env_props, render_util
from env_walls import PIECES, BUILDERS, VIEW

setup_materials()
order = ["floor_tile"] + [n for n, _ in env_walls.WALLS] + ["block_1", "block_2", "block_3", "block_4", "wallrun_wall", "pillar", "ramp", "beam", "swing_bar", "crate", "dummy"]
for n in order:
    BUILDERS[n]()
    for o in PIECES[n]['objs']:
        o.hide_render = True
write_height_json()
# lay the pieces out side by side
slots = {"floor_tile": (0, 30, 0)}
x = -30.0
for n, _ in env_walls.WALLS:
    slots[n] = (x, 0, 0); x += 8.0
x = -30.0
for n in ("block_1", "block_2", "block_3", "block_4", "ramp", "pillar", "crate", "dummy"):
    slots[n] = (x, -10, 0); x += 6.5
slots["wallrun_wall"] = (-22, -20, 0); slots["beam"] = (-6, -20, 0)
for n in order:
    for o in PIECES[n]['objs']:
        o.location = slots[n]
        if not o.name.endswith(COL_SUFFIX):
            o.hide_render = False
bpy.ops.wm.save_as_mainfile(filepath=f"{BL}/environment.blend")
print("saved environment.blend")
if "render" in sys.argv:
    preview_backface_magenta()
    for n in order:
        for o in PIECES[n]['objs']:
            o.hide_render = True
    for n in order:
        ob = PIECES[n]['objs'][0]
        for o in PIECES[n]['objs']:
            o.location = (0, 0, 0)
        ob.hide_render = False
        tgt, dist = VIEW[n]
        views = ("front", "back", "left", "right", "top", "below", "iso") if n in ("crate", "dummy") else ("iso", "below", "front")
        render_util.render_views(f"{REN}/{n}", target=tgt, dist=dist, views=views, samples=8)
        ob.hide_render = True
