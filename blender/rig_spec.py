"""Shared player rig. DO NOT change bone names / positions - character mesh, animations and game code all depend on them.

Conventions (Blender): Z up, character faces -Y, character's LEFT side is +X, feet on Z=0, height 1.80 m, T-pose.
After glTF export this becomes Godot: Y up, character faces +Z.
"""
import bpy
from mathutils import Vector

HEIGHT = 1.80

# name: (parent, head, tail, roll_axis)   roll_axis = world direction the bone's local Z axis is aligned to
_C = {
    "Root":  (None,    (0, 0, 0),       (0, 0, 0.15),     (0, -1, 0)),
    "Hips":  ("Root",  (0, 0, 0.98),    (0, 0, 1.10),     (0, -1, 0)),
    "Spine": ("Hips",  (0, 0, 1.10),    (0, 0, 1.27),     (0, -1, 0)),
    "Chest": ("Spine", (0, 0, 1.27),    (0, 0, 1.48),     (0, -1, 0)),
    "Neck":  ("Chest", (0, 0, 1.48),    (0, 0, 1.58),     (0, -1, 0)),
    "Head":  ("Neck",  (0, 0, 1.58),    (0, 0, 1.80),     (0, -1, 0)),
}
# left side (+X); right side is mirrored automatically
_L = {
    "Shoulder": ("Chest",    (0.03, 0, 1.44),  (0.17, 0, 1.44),  (0, 0, 1)),
    "UpperArm": ("Shoulder", (0.17, 0, 1.44),  (0.45, 0, 1.44),  (0, 0, 1)),
    "LowerArm": ("UpperArm", (0.45, 0, 1.44),  (0.71, 0, 1.44),  (0, 0, 1)),
    "Hand":     ("LowerArm", (0.71, 0, 1.44),  (0.80, 0, 1.44),  (0, 0, 1)),
    "UpperLeg": ("Hips",     (0.10, 0, 0.96),  (0.10, 0, 0.52),  (0, -1, 0)),
    "LowerLeg": ("UpperLeg", (0.10, 0, 0.52),  (0.10, 0, 0.09),  (0, -1, 0)),
    "Foot":     ("LowerLeg", (0.10, 0, 0.09),  (0.10, -0.14, 0.02), (0, 0, 1)),
    "Toes":     ("Foot",     (0.10, -0.14, 0.02), (0.10, -0.22, 0.02), (0, 0, 1)),
}
# Weapon socket in the right fist. Local +Y = blade direction (forward, -Y world, in T-pose with palm down),
# local Z = leading edge direction (along the forearm, away from the elbow = -X world in rest pose).
# The sword model (blade along Blender +Z, edges along Blender +-Y, origin at grip centre) is attached to this bone in Godot.
_WEAPON = ("Hand.R", (-0.765, 0.0, 1.425), (-0.765, -0.20, 1.425), (-1, 0, 0))

# Flip phone socket in the LEFT hand (child of Hand.L). Bone head = centre of the phone's lower half, resting in the palm
# and fingers; local +Y = towards the hinge/lid (up the screen), local +Z = direction the keypad and screen face.
_PHONE = ("Hand.L", (0.775, 0.0, 1.415), (0.775, -0.10, 1.415), (0, 0, -1))

# Sheath socket on the left hip (child of Hips). The sword lives here while doing parkour (hands free) and is
# moved to Weapon.R when drawn. Same convention as Weapon.R: bone head = grip centre, local +Y = blade direction.
# Scabbard mouth is at SHEATH_MOUTH, blade runs along SHEATH_DIR (down and back), flats face +-X (against the hip).
SHEATH_MOUTH = (0.19, 0.03, 0.95)
SHEATH_DIR = (0.05, 0.42, -0.90)
def _sheath():
    d = Vector(SHEATH_DIR).normalized()
    head = Vector(SHEATH_MOUTH) - d * 0.12
    tail = head + d * 0.20
    return ("Hips", tuple(head), tuple(tail), (0, -0.9, -0.42))

# Cloth GRIDS (scarf tails, silk sash, back tabard tails). These bones are NEVER animated: in the game each bone is one
# particle of a real cloth solver (scripts/player/cloth_sim.gd), so cloth skinned to them bends, folds and twists.
# Bone names are "<Piece>.<row>.<col>", row 1 = pinned top edge, col 1..3 across the width. All are children of `parent`.
# start = centre of the top edge, dir = hanging direction, across = width direction, normal = outward (away from body).
# The OUTFIT author may tune start/dir/across/width/seg/rows here to fit the outfit; nobody else should change them.
CLOTH_CHAINS = {
    "ScarfA": dict(parent="Chest", start=(0.046, 0.131, 1.487), dir=(0.04, 0.13, -1.0),  across=(1, -0.50, 0),  width=0.075, width_end=0.17, seg=0.085, rows=10, cols=3),
    "ScarfB": dict(parent="Chest", start=(-0.046, 0.133, 1.483), dir=(-0.05, 0.16, -1.0), across=(1, 0.50, 0),  width=0.070, width_end=0.15, seg=0.085, rows=8,  cols=3),
    "SashA":  dict(parent="Hips",  start=(-0.187, 0.030, 1.035), dir=(-0.12, 0.03, -1.0), across=(0.10, 1, 0),  width=0.050, width_end=0.13, seg=0.085, rows=7,  cols=3),
    "SashB":  dict(parent="Hips",  start=(-0.180, 0.078, 1.035), dir=(-0.10, 0.12, -1.0), across=(0.45, 0.9, 0), width=0.045, width_end=0.12, seg=0.085, rows=6,  cols=3),
    "TailL":  dict(parent="Hips",  start=(0.073, 0.140, 0.99), dir=(0.02, 0.11, -1.0),  across=(1, -0.30, 0),   width=0.115, width_end=0.145, seg=0.085, rows=7,  cols=3),
    "TailR":  dict(parent="Hips",  start=(-0.073, 0.140, 0.99), dir=(-0.02, 0.11, -1.0), across=(1, 0.30, 0),   width=0.115, width_end=0.145, seg=0.085, rows=7,  cols=3),
}

# Other characters bring their own cloth pieces: call use_cloth_set("hoodie") before build_armature() / before importing
# animations.py. The default (knight) set above stays as it is.
CLOTH_SETS = {
    "knight": CLOTH_CHAINS,
    "hoodie": {
        # the two drawstrings on the chest and a bandana in the right back pocket, below the hem of the hoodie
        "CordL":   dict(parent="Chest", start=(0.034, -0.142, 1.437), dir=(0.03, -0.01, -1.0), across=(1, 0, 0), width=0.010, width_end=0.010, seg=0.034, rows=7, cols=2),
        "CordR":   dict(parent="Chest", start=(-0.034, -0.142, 1.437), dir=(-0.03, -0.01, -1.0), across=(1, 0, 0), width=0.010, width_end=0.010, seg=0.031, rows=7, cols=2),
        "Bandana": dict(parent="Hips", start=(-0.108, 0.112, 0.890), dir=(-0.03, 0.04, -1.0), across=(1, 0.45, 0), width=0.050, width_end=0.145, seg=0.036, rows=6, cols=3),
    },
}


def use_cloth_set(name):
    global CLOTH_CHAINS
    CLOTH_CHAINS = CLOTH_SETS[name]


def cloth_point(piece, row, col):
    """Rest position of a cloth particle; row 1..rows and col 1..cols may be fractional (use it to build the mesh)."""
    d = CLOTH_CHAINS[piece]
    dv = Vector(d["dir"]).normalized()
    ac = Vector(d["across"]).normalized()
    ac = (ac - dv * ac.dot(dv)).normalized()
    t = (row - 1) / (d["rows"] - 1)
    w = d["width"] + (d["width_end"] - d["width"]) * t
    u = (col - 1) / (d["cols"] - 1) - 0.5
    return Vector(d["start"]) + dv * d["seg"] * (row - 1) + ac * w * u

def cloth_bone_names():
    return [f"{c}.{r}.{k}" for c, d in CLOTH_CHAINS.items() for r in range(1, d["rows"] + 1) for k in range(1, d["cols"] + 1)]

def _cloth_bones():
    out = {}
    for c, d in CLOTH_CHAINS.items():
        dv = Vector(d["dir"]).normalized()
        for r in range(1, d["rows"] + 1):
            for k in range(1, d["cols"] + 1):
                p = cloth_point(c, r, k)
                out[f"{c}.{r}.{k}"] = (d["parent"], tuple(p), tuple(p + dv * 0.04), (0, 1, 0.1))
    return out

def bone_table():
    """Returns {name: (parent, head, tail, roll_axis)} for every bone."""
    t = dict(_C)
    for side, sx in ((".L", 1), (".R", -1)):
        for n, (p, h, tl, r) in _L.items():
            par = p + side if p in _L else p
            t[n + side] = (par, (h[0] * sx, h[1], h[2]), (tl[0] * sx, tl[1], tl[2]), r)
    t["Weapon.R"] = _WEAPON
    t["Sheath.L"] = _sheath()
    t["Phone.L"] = _PHONE
    t.update(_cloth_bones())
    return t

def build_armature(name="PlayerRig"):
    """Creates the armature object at the origin (rest pose = T-pose) and returns it."""
    arm = bpy.data.armatures.new(name)
    obj = bpy.data.objects.new(name, arm)
    bpy.context.scene.collection.objects.link(obj)
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    tbl = bone_table()
    for n, (p, h, tl, r) in tbl.items():
        b = arm.edit_bones.new(n)
        b.head = Vector(h); b.tail = Vector(tl)
        b.align_roll(Vector(r))
    for n, (p, h, tl, r) in tbl.items():
        if p:
            arm.edit_bones[n].parent = arm.edit_bones[p]
            arm.edit_bones[n].use_connect = False
    bpy.ops.object.mode_set(mode='OBJECT')
    for pb in obj.pose.bones:
        pb.rotation_mode = 'QUATERNION'
    return obj
