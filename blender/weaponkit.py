"""Shared helpers for sword.py / knife.py: blade lofting, texture bake and glb export.
Weapon convention (game code depends on it): origin = centre of the grip, blade along +Z, cutting edges +-Y, flats +-X."""
import bpy, os, sys, math
from mathutils import Vector, Matrix
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import bakekit
from meshkit import interp, loft, linspace

TEX_DIR = os.path.join(_HERE, "textures")
MODEL_DIR = os.path.normpath(os.path.join(_HERE, "..", "assets", "models"))


def blade_loft(z0, table, stations):
    """table rows: (s, half width, half thickness, shoulder factor k, fuller half width, fuller depth). Blade along +Z."""
    rings = []
    for s in stations:
        w, t, k, fw, fd = interp(table, s)
        z = z0 + s
        fw = min(fw, w * k * 0.8)
        pts = [(0, w), (t, w * k), (t, fw), (t - fd, 0), (t, -fw), (t, -w * k), (0, -w), (-t, -w * k), (-t, -fw), (-(t - fd), 0), (-t, fw), (-t, w * k)]
        rings.append([Vector((x, y, z)) for x, y in pts])
    return loft(rings)


def finish(name, parts, mats, prefix, size, rebake=True, renders=None):
    """Build object -> unwrap -> bake one texture set -> textured material -> save .blend + export glb."""
    obj = bakekit.build_object(name, parts, mats)
    sets = [(name, [m[0] for m in mats])]
    os.makedirs(TEX_DIR, exist_ok=True)
    cached = bakekit.uv_unwrap(obj, [list(range(len(mats)))], cache=os.path.join(TEX_DIR, prefix + "_uv.npy"), margin=0.004)
    if rebake or not cached or not bakekit.have_textures(TEX_DIR, prefix, sets):
        bakekit.bake(obj, sets, size, TEX_DIR, prefix)
    bakekit.apply_baked(obj, sets, TEX_DIR, prefix, "Mat")
    obj.data.materials[0].name = name + "_Mat"
    me = obj.data
    tris = len(me.polygons)
    if renders:
        renders(obj)
    import render_util
    render_util.cleanup_preview()
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(_HERE, prefix + ".blend"))
    os.makedirs(MODEL_DIR, exist_ok=True)
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True); bpy.context.view_layer.objects.active = obj
    out = os.path.join(MODEL_DIR, prefix + ".glb")
    bpy.ops.export_scene.gltf(filepath=out, export_format='GLB', export_apply=True, export_yup=True, use_selection=True,
                              export_image_format='AUTO', export_tangents=True)
    co = [v.co for v in me.vertices]
    print("%s: %d tris, %d verts, bbox x[%.3f %.3f] y[%.3f %.3f] z[%.3f %.3f], glb %.1f MB" % (
        name, tris, len(co), min(c.x for c in co), max(c.x for c in co), min(c.y for c in co), max(c.y for c in co),
        min(c.z for c in co), max(c.z for c in co), os.path.getsize(out) / 1e6))
    return obj
