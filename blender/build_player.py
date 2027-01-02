"""Final player: body (character.py) + cloth outfit (outfit.py) + animations (animations.py) -> assets/models/player.glb
Usage: python3 build_player.py [--proxy]      --proxy: simple body, to test rig, animation and cloth quickly."""
import sys, os
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import bpy, rig_spec
from mathutils import Vector
OUT = os.environ.get("PLAYER_OUT") or os.path.join(HERE, "..", "assets", "models", "player.glb")   # PLAYER_OUT: test export elsewhere

def proxy(arm):
    import bmesh
    me = bpy.data.meshes.new("PlayerMesh"); ob = bpy.data.objects.new("PlayerMesh", me)
    bpy.context.scene.collection.objects.link(ob)
    verts, faces, groups = [], [], {}
    R = dict(Hips=.13, Spine=.13, Chest=.14, Neck=.06, Head=.1, UpperArm=.05, LowerArm=.045, Hand=.04, UpperLeg=.085, LowerLeg=.06, Foot=.045, Shoulder=.05)
    def add(vs, fs, w):
        o = len(verts); verts.extend(vs); faces.extend([[i + o for i in f] for f in fs])
        for i, ww in enumerate(w):
            for g, v in ww: groups.setdefault(g, []).append((i + o, v))
    for n, (p, h, t, _) in rig_spec.bone_table().items():
        k = n.split(".")[0]
        if k not in R or len(n.split(".")) > 2: continue
        bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, segments=10, radius1=R[k], radius2=R[k] * .9, depth=1)
        h, t = Vector(h), Vector(t); d = t - h; q = Vector((0, 0, 1)).rotation_difference(d)
        vs = [q @ Vector((v.co.x, v.co.y, v.co.z * d.length)) + (h + t) / 2 for v in bm.verts]
        add(vs, [[v.index for v in f.verts] for f in bm.faces], [[(n, 1.0)]] * len(vs)); bm.free()
    for c, d in rig_spec.CLOTH_CHAINS.items():
        r, k = d["rows"], d["cols"]
        vs = [rig_spec.cloth_point(c, i, j) for i in range(1, r + 1) for j in range(1, k + 1)]
        fs = []
        for i in range(r - 1):
            for j in range(k - 1):
                a = i * k + j; f = [a, a + 1, a + k + 1, a + k]; fs += [f, f[::-1]]
        add(vs, fs, [[(f"{c}.{i}.{j}", 1.0)] for i in range(1, r + 1) for j in range(1, k + 1)])
    me.from_pydata([tuple(v) for v in verts], [], faces)
    for g, l in groups.items():
        vg = ob.vertex_groups.new(name=g)
        for i, v in l: vg.add([i], v, 'REPLACE')
    m = bpy.data.materials.new("Proxy"); me.materials.append(m)
    ob.parent = arm; ob.modifiers.new("Armature", 'ARMATURE').object = arm

def build_body(character, arm):
    import inspect
    if "--notex" in sys.argv and "textured" in inspect.signature(character.build).parameters:
        return character.build(arm, textured=False)
    return character.build(arm)

def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    arm = rig_spec.build_armature()
    if "--proxy" in sys.argv: proxy(arm)
    else:
        import character, outfit
        build_body(character, arm); outfit.build(arm)
    import animations
    for k, v in list(vars(animations).items()):   # older animation scripts do not know the phone socket yet
        if isinstance(v, list) and "Phone.L" in v: v.remove("Phone.L")
    animations.NO_KEY.add("Phone.L")
    animations.build_all(arm)
    kw = dict(animations.export_settings()); kw["filepath"] = OUT
    bpy.ops.object.select_all(action='DESELECT')
    bpy.ops.export_scene.gltf(**kw)
    if hasattr(animations, "postprocess_glb"): animations.postprocess_glb(OUT)
    print("player.glb", os.path.getsize(OUT) / 1e6, "MB", "bones", len(arm.data.bones), "clips", len(arm.animation_data.nla_tracks))
    if "--proxy" not in sys.argv and not os.environ.get("PLAYER_OUT"): bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "player.blend"), compress=True)
main()
