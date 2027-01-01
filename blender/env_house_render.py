"""Preview renders of the house (run from env_house.py after export/save)."""
import bpy, sys, math
sys.path.insert(0, "/home/claude/game/blender")
from env_common import *
import render_util


def render_all(ob, cols, args):
    preview_backface_magenta()
    R_ = REN
    want = [a for a in args if a not in ("norender",)]

    def go(tag):
        return not want or tag in want
    if go("views"):
        render_util.render_views(f"{R_}/house", target=(0, 0, 2.6), dist=15, samples=10)
    if go("close"):
        render_util.render_from(f"{R_}/house_c_door.png", (1.6, -8.2, 1.7), (0, -3.5, 1.4), lens=28)
        render_util.render_from(f"{R_}/house_c_porch_below.png", (2.4, -6.2, 0.5), (0, -4.0, 2.4), lens=24)
        render_util.render_from(f"{R_}/house_c_eave_below.png", (5.8, 5.2, 0.8), (3.0, 3.4, 3.2), lens=28)
        render_util.render_from(f"{R_}/house_c_roof.png", (5.5, -7.5, 8.5), (2.5, -1.0, 5.0), lens=35)
        render_util.render_from(f"{R_}/house_c_chimney.png", (2.2, -2.6, 7.6), (3.75, 0, 6.0), lens=35)
        render_util.render_from(f"{R_}/house_c_window.png", (4.2, -6.0, 1.9), (2.75, -3.5, 1.5), lens=40)
        render_util.render_from(f"{R_}/house_c_back.png", (4.5, 7.5, 2.0), (1.5, 3.5, 1.0), lens=28)
        render_util.render_from(f"{R_}/house_c_gable.png", (-9.0, -2.0, 3.0), (-4.5, 0, 3.0), lens=28)
        render_util.render_from(f"{R_}/house_c_wall.png", (-2.4, -5.2, 1.0), (-3.6, -3.5, 0.8), lens=40)
    if go("interior"):
        for i, (p, e) in enumerate((((0, 0, 2.2), 260), ((-2.5, -1.5, 3.4), 120), ((2.0, 1.5, 1.2), 160))):
            l = bpy.data.objects.new(f"PreviewPoint{i}", bpy.data.lights.new(f"PreviewPoint{i}", 'POINT'))
            l.data.energy = e * 3
            l.data.shadow_soft_size = 0.3
            l.location = p
            bpy.context.scene.collection.objects.link(l)
        render_util.render_from(f"{R_}/house_i_1.png", (-3.7, -2.7, 1.65), (3.5, 1.2, 1.5), lens=16)
        render_util.render_from(f"{R_}/house_i_2.png", (3.0, 2.6, 1.65), (-3.5, -2.0, 1.3), lens=16)
        render_util.render_from(f"{R_}/house_i_up.png", (-0.5, -1.0, 0.6), (0.8, 0.5, 5.0), lens=16)
        render_util.render_from(f"{R_}/house_i_door.png", (0.8, 0.3, 1.6), (-0.4, -3.4, 1.1), lens=18)
        render_util.render_from(f"{R_}/house_i_fire.png", (1.2, -1.2, 1.5), (3.8, 0, 1.0), lens=22)
    if go("col"):
        m = bpy.data.materials.new("col_preview")
        m.use_nodes = True
        b = m.node_tree.nodes["Principled BSDF"]
        b.inputs["Base Color"].default_value = (1, 0.1, 0.1, 1)
        b.inputs["Alpha"].default_value = 0.45
        for c in cols:
            c.data.materials.append(m)
            c.hide_render = False
        render_util.render_from(f"{R_}/house_col_iso.png", (10, -11, 9), (0, 0, 2.5), lens=30)
        render_util.render_from(f"{R_}/house_col_door.png", (2.5, -9, 2.2), (0, -3.5, 1.4), lens=28)
        for c in cols:
            c.hide_render = True
            c.data.materials.clear()
