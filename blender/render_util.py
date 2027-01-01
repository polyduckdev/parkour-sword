"""Shared preview-render helper (Cycles CPU, low samples). Usage:
    import render_util
    render_util.render_views("/home/claude/game/blender/renders/house", target=(0,0,1.5), dist=14)
Renders PNGs you can open with the Read tool to inspect the model.
"""
import bpy, math
from mathutils import Vector

def _setup(res=(720, 540), samples=10):
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    sc.cycles.device = 'CPU'
    sc.cycles.samples = samples
    sc.cycles.use_denoising = False
    sc.cycles.max_bounces = 2
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = 'PNG'
    sc.render.threads_mode = 'FIXED'
    sc.render.threads = 2
    if sc.world is None:
        sc.world = bpy.data.worlds.new("PreviewWorld")
    sc.world.use_nodes = True
    bg = sc.world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs[0].default_value = (0.75, 0.8, 0.9, 1)
        bg.inputs[1].default_value = 1.0
    return sc

def _camera(sc):
    cam = bpy.data.objects.get("PreviewCam")
    if cam is None:
        cam = bpy.data.objects.new("PreviewCam", bpy.data.cameras.new("PreviewCam"))
        sc.collection.objects.link(cam)
    sun = bpy.data.objects.get("PreviewSun")
    if sun is None:
        sun = bpy.data.objects.new("PreviewSun", bpy.data.lights.new("PreviewSun", 'SUN'))
        sun.data.energy = 3.0
        sun.rotation_euler = (math.radians(50), 0, math.radians(30))
        sc.collection.objects.link(sun)
    sc.camera = cam
    return cam

def render_from(path, cam_pos, target=(0, 0, 1), lens=35, res=(720, 540), samples=10, frame=None):
    """Render one PNG from cam_pos looking at target."""
    sc = _setup(res, samples)
    cam = _camera(sc)
    cam.data.lens = lens
    cam.location = Vector(cam_pos)
    d = Vector(target) - Vector(cam_pos)
    cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    if frame is not None:
        sc.frame_set(frame)
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    return path

def render_views(prefix, target=(0, 0, 1), dist=5.0, views=("front", "back", "left", "right", "top", "below", "iso"), **kw):
    """Standard inspection views. 'front' looks at the -Y side (character front). 'below' looks up from under the model."""
    t = Vector(target)
    offs = {
        "front": Vector((0, -dist, 0.15 * dist)),
        "back": Vector((0, dist, 0.15 * dist)),
        "left": Vector((dist, 0, 0.15 * dist)),
        "right": Vector((-dist, 0, 0.15 * dist)),
        "top": Vector((0.001, -0.01, dist)),
        "below": Vector((0.3 * dist, -0.3 * dist, -dist)),
        "iso": Vector((0.65 * dist, -0.65 * dist, 0.5 * dist)),
    }
    out = []
    for v in views:
        out.append(render_from(f"{prefix}_{v}.png", t + offs[v], t, **kw))
    return out

def cleanup_preview():
    """Remove preview camera/sun before exporting."""
    for n in ("PreviewCam", "PreviewSun"):
        o = bpy.data.objects.get(n)
        if o:
            bpy.data.objects.remove(o, do_unlink=True)
