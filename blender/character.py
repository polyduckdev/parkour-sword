"""Player character mesh ("PlayerMesh") for the parkour / sword game.

    import rig_spec, character
    arm = rig_spec.build_armature()
    mesh_obj = character.build(arm)

Dark-fantasy wandering swordsman: close-fitting coif + face mask + steel skull cap, quilted gambeson,
breast/back plate, asymmetric pauldrons, splinted bracers, gloves, belts with pouches, tassets,
knee cops, greaves over boots and a sword scabbard at rig_spec.SHEATH_MOUTH (skinned to Sheath.L).

NO loose cloth here (scarf / sash / tabard tails are added by the outfit pass on the cloth bones).
Every part is a closed shell (safe with backface culling). Running the file renders test poses and
writes player_mesh.blend + out_char/player_static.glb.
"""
import bpy, math, os, sys
from mathutils import Vector, Matrix, Quaternion

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import rig_spec
import bakekit
from meshkit import (X, Y, Z, PI, V, rad, ss, lerp, linspace, interp, Part, join, mean, sgnpow, ell, loft,
                     sec_circle, sec_rect, sweep, grid_normals, grid_shell, surf_normal, plate, ellipsoid,
                     basis, rivet, rrect, rbox, buckle, tube)

sin, cos = math.sin, math.cos

# name, kind (procedural material type in bakekit), base colour, base roughness
MATS = [
    ("Cloth_Dark",    "cloth",   (0.040, 0.046, 0.060), None),   # gambeson, mask
    ("Cloth_Grey",    "cloth",   (0.115, 0.105, 0.095), None),   # trousers, coif
    ("Leather_Dark",  "leather", (0.050, 0.034, 0.026), None),   # belts, gloves, boots
    ("Leather_Brown", "leather", (0.200, 0.110, 0.055), None),   # straps, pouches, tassets, scabbard
    ("Steel",         "steel",   (0.300, 0.310, 0.340), 0.30),
    ("Brass",         "brass",   (0.560, 0.390, 0.150), 0.28),
    ("Accent_Red",    "cloth",   (0.420, 0.030, 0.035), None),
    ("Skin",          "skin",    (0.480, 0.300, 0.215), None),
    ("Eye_White",     "skin",    (0.620, 0.580, 0.540), 0.25),
    ("Eye_Iris",      "skin",    (0.030, 0.022, 0.016), 0.15),
]
MAT_INDEX = {m[0]: i for i, m in enumerate(MATS)}
# texture sets baked from the procedural materials (final mesh has exactly these 3 materials: Player_<set>)
TEX_SETS = [("Cloth", ["Cloth_Dark", "Cloth_Grey", "Accent_Red", "Skin", "Eye_White", "Eye_Iris"]),
            ("Leather", ["Leather_Dark", "Leather_Brown"]),
            ("Metal", ["Steel", "Brass"])]
TEX_SIZE = 2048
TEX_DIR = os.path.join(_HERE, "textures")

# ------------------------------------------------------------------------------------------------ weights

def _side(x):
    return ".L" if x >= 0 else ".R"


def w_torso(p):
    z = p.z; ax = abs(p.x); s = _side(p.x)
    t = ss(1.08, 1.16, z); u = ss(1.17, 1.27, z); n = ss(1.47, 1.52, z); h = ss(1.54, 1.59, z)
    w = {"Hips": 1 - t, "Spine": t * (1 - u), "Chest": u * (1 - n), "Neck": n * (1 - h), "Head": h}
    k = 0.65 * ss(0.09, 0.16, ax) * ss(1.35, 1.41, z) * (1 - n)
    if k > 0:
        c = w["Chest"]; w["Chest"] = c * (1 - k); w["Shoulder" + s] = c * k
    k = 0.35 * ss(0.97, 0.89, z) * ss(0.02, 0.07, ax)
    if k > 0:
        c = w["Hips"]; w["Hips"] = c * (1 - k); w["UpperLeg" + s] = c * k
    return w


def w_hem(p):
    w = w_torso(p)
    s = _side(p.x)
    k = 0.45 * ss(1.0, 0.93, p.z) * ss(0.02, 0.07, abs(p.x))
    return {"Hips": 1 - k, "UpperLeg" + s: k} if p.z < 1.05 else w


def w_hem_back(p):
    s = _side(p.x)
    k = 0.22 * ss(1.0, 0.93, p.z) * ss(0.02, 0.07, abs(p.x))
    return {"Hips": 1 - k, "UpperLeg" + s: k}


def w_arm(p):
    ax = abs(p.x); s = _side(p.x)
    a = ss(0.135, 0.205, ax); e = ss(0.415, 0.485, ax); h = ss(0.695, 0.730, ax)
    c = ss(0.07, 0.14, ax)
    return {"Chest": (1 - a) * (1 - c), "Shoulder" + s: (1 - a) * c, "UpperArm" + s: a * (1 - e),
            "LowerArm" + s: e * (1 - h), "Hand" + s: h}


def w_leg(p):
    z = p.z; s = _side(p.x)
    hp = ss(1.00, 0.90, z)
    k = ss(0.565, 0.475, z)
    f = ss(0.135, 0.075, z)
    t = ss(-0.115, -0.165, p.y) if z < 0.13 else 0.0
    return {"Hips": 1 - hp, "UpperLeg" + s: hp * (1 - k), "LowerLeg" + s: k * (1 - f),
            "Foot" + s: k * f * (1 - t), "Toes" + s: k * f * t}


def R(name):
    return {name: 1.0}


def _swap(w):
    if callable(w):
        return w
    out = {}
    for k, v in w.items():
        if k.endswith(".L"):
            k = k[:-2] + ".R"
        elif k.endswith(".R"):
            k = k[:-2] + ".L"
        out[k] = v
    return out


class Builder:
    def __init__(self):
        self.v = []; self.f = []; self.fm = []; self.w = []; self.stats = {}

    def add(self, part, mat, w, mirror=False, tag=None):
        if part is None:
            return
        self._add(part, mat, w, tag)
        if mirror:
            self._add(part.mirror_x(), mat, _swap(w), tag)

    def _add(self, part, mat, w, tag):
        off = len(self.v)
        for p in part.v:
            self.v.append(p)
            self.w.append(w(p) if callable(w) else w)
        for fc in part.f:
            self.f.append(tuple(i + off for i in fc))
            if callable(mat):
                c = mean([part.v[i] for i in fc])
                self.fm.append(MAT_INDEX[mat(c)])
            else:
                self.fm.append(MAT_INDEX[mat])
        if tag:
            self.stats[tag] = self.stats.get(tag, 0) + part.tris()


# ------------------------------------------------------------------------------------------------ body surfaces
TP = 2.5  # torso superellipse power
TORSO = [  # z, centre y, rx, ry
    (0.855, 0.000, 0.050, 0.045), (0.875, 0.002, 0.118, 0.088), (0.91, 0.004, 0.150, 0.105),
    (0.95, 0.006, 0.154, 0.109), (1.00, 0.005, 0.152, 0.106), (1.05, 0.003, 0.146, 0.100),
    (1.10, 0.000, 0.139, 0.095), (1.16, -0.001, 0.138, 0.097), (1.23, -0.004, 0.143, 0.106),
    (1.31, -0.007, 0.150, 0.114), (1.38, -0.005, 0.154, 0.112), (1.43, -0.001, 0.149, 0.100),
    (1.458, 0.001, 0.124, 0.085), (1.48, 0.003, 0.074, 0.066), (1.50, 0.004, 0.052, 0.052),
    (1.57, 0.004, 0.046, 0.048)]


def torso_pn(z, a, off=0.0):
    """Point/normal on the torso surface. a = angle from the FRONT (-Y) towards the character's left (+X)."""
    cy, rx, ry = interp(TORSO, z)
    e = 2.0 / TP
    x = rx * sgnpow(sin(a), e); y = -ry * sgnpow(cos(a), e)
    n = Vector((sgnpow(x / rx, TP - 1) / rx, sgnpow(y / ry, TP - 1) / ry, 0.0))
    n.normalize()
    return Vector((x, cy + y, z)) + n * off, n


def torso_top_z(x, y):
    """Height of the shoulder / trapezius surface above (x, y)."""
    lo, hi = 1.40, 1.56
    for _ in range(22):
        mid = (lo + hi) / 2
        cy, rx, ry = interp(TORSO, mid)
        if (abs(x) / rx) ** TP + (abs(y - cy) / ry) ** TP < 1:
            lo = mid
        else:
            hi = mid
    return lo


def hem_pn(z, a, off=0.0):
    """Gambeson skirt surface (encloses pelvis + thigh tops)."""
    t = (1.02 - z) / 0.09
    rx = lerp(0.156, 0.171, t); ry = lerp(0.109, 0.117, t); cy = 0.005
    e = 2.0 / TP
    x = rx * sgnpow(sin(a), e); y = -ry * sgnpow(cos(a), e)
    n = Vector((sgnpow(x / rx, TP - 1) / rx, sgnpow(y / ry, TP - 1) / ry, 0.0)); n.normalize()
    return Vector((x, cy + y, z)) + n * off, n


ARM = [  # x, ry (front-back), rz (vertical); axis y=0, z=1.44 (left arm)
    (0.105, 0.022, 0.022), (0.12, 0.043, 0.043), (0.145, 0.056, 0.056), (0.17, 0.060, 0.059),
    (0.20, 0.057, 0.055), (0.24, 0.052, 0.050), (0.30, 0.049, 0.047), (0.36, 0.046, 0.044),
    (0.41, 0.043, 0.042), (0.45, 0.042, 0.041), (0.49, 0.043, 0.042), (0.54, 0.044, 0.043),
    (0.60, 0.040, 0.038), (0.66, 0.035, 0.030), (0.715, 0.031, 0.024)]
ARM_Z = 1.44


def arm_pn(x, a, off=0.0):
    """Left arm surface. a = angle from TOP (+Z) towards the FRONT (-Y)."""
    ry, rz = interp(ARM, x)
    n = Vector((0, -sin(a) / ry, cos(a) / rz)); n.normalize()
    return Vector((x, -ry * sin(a), ARM_Z + rz * cos(a))) + n * off, n


LEG = [  # z, cx, cy, rx, ry  (left leg)
    (1.015, 0.096, 0.000, 0.030, 0.030), (1.00, 0.096, 0.001, 0.058, 0.064), (0.98, 0.096, 0.002, 0.072, 0.084),
    (0.95, 0.095, 0.004, 0.080, 0.096), (0.90, 0.095, 0.004, 0.082, 0.098), (0.84, 0.095, 0.003, 0.081, 0.095),
    (0.76, 0.096, 0.002, 0.077, 0.088), (0.68, 0.098, 0.000, 0.071, 0.080), (0.60, 0.100, -0.002, 0.064, 0.071),
    (0.56, 0.100, -0.004, 0.060, 0.066), (0.52, 0.100, -0.005, 0.057, 0.063), (0.48, 0.100, -0.003, 0.055, 0.060),
    (0.44, 0.100, 0.003, 0.057, 0.063), (0.38, 0.100, 0.008, 0.058, 0.066), (0.30, 0.100, 0.007, 0.052, 0.058),
    (0.22, 0.100, 0.004, 0.044, 0.049), (0.15, 0.100, 0.002, 0.038, 0.043), (0.09, 0.100, 0.002, 0.037, 0.043)]
LEG.sort()


def leg_pn(z, a, off=0.0):
    """Left leg surface. a = angle from the FRONT (-Y) towards the outside (+X)."""
    cx, cy, rx, ry = interp(LEG, z)
    n = Vector((sin(a) / rx, -cos(a) / ry, 0)); n.normalize()
    return Vector((cx + rx * sin(a), cy - ry * cos(a), z)) + n * off, n


BOOT_T = 0.009  # boot leather thickness over the leg

FOOT = [  # y, half width, top height
    (0.072, 0.016, 0.060), (0.060, 0.031, 0.095), (0.035, 0.038, 0.125), (0.0, 0.041, 0.135),
    (-0.04, 0.043, 0.122), (-0.08, 0.046, 0.098), (-0.12, 0.049, 0.078), (-0.165, 0.050, 0.062),
    (-0.205, 0.046, 0.052), (-0.235, 0.034, 0.043), (-0.25, 0.016, 0.032)]


FOOT_ASC = sorted(FOOT)


def foot_pt(y, a, off=0.0):
    """Left boot foot surface. a = 0 top, +90deg outside, 180deg sole."""
    hw, top = interp(FOOT_ASC, y)
    bot = 0.012; zc = bot + (top - bot) * 0.38
    sa, ca = sin(a), cos(a)
    x = hw * sgnpow(sa, 0.8)
    z = zc + (top - zc) * sgnpow(ca, 0.9) if ca >= 0 else zc + (zc - bot) * sgnpow(ca, 0.45)
    return Vector((0.10 + x, y, z)) + Vector((sa, 0, ca)) * off


COIF = [  # z, rx, ry front, ry back   (outer surface of the coif)
    (1.47, 0.079, 0.071, 0.075), (1.492, 0.066, 0.063, 0.067), (1.53, 0.062, 0.063, 0.067),
    (1.575, 0.070, 0.080, 0.084), (1.60, 0.080, 0.092, 0.096), (1.63, 0.086, 0.100, 0.104),
    (1.66, 0.089, 0.105, 0.108), (1.69, 0.090, 0.106, 0.110), (1.72, 0.088, 0.104, 0.108),
    (1.75, 0.082, 0.096, 0.101), (1.775, 0.071, 0.083, 0.088), (1.795, 0.055, 0.064, 0.068),
    (1.81, 0.033, 0.038, 0.041), (1.818, 0.012, 0.014, 0.015)]
COIF_T = 0.008   # coif thickness
HEAD_GAP = 0.014  # coif outer surface -> skin


def coif_cy(z):
    return lerp(0.003, -0.005, ss(1.52, 1.60, z))


def coif_pn(z, a, inset=0.0):
    """a = angle from the front (-Y) towards +X."""
    rx, ryf, ryb = interp(COIF, z)
    rx = max(rx - inset, 0.002); ryf = max(ryf - inset, 0.002); ryb = max(ryb - inset, 0.002)
    ry = ryf if cos(a) >= 0 else ryb
    p = Vector((rx * sin(a), coif_cy(z) - ry * cos(a), z))
    n = Vector((sin(a) / rx, -cos(a) / ry, 0)); n.normalize()
    return p, n


def face_feature(a, z):
    """Relief of the face along the head normal (nose, brow, eye sockets, cheeks)."""
    aa = abs(a)
    if aa > 1.6:
        return 0.0
    f = 0.019 * math.exp(-(a / 0.15) ** 2) * math.exp(-((z - 1.653) / (0.022 if z < 1.653 else 0.034)) ** 2)   # nose
    f += 0.0055 * math.exp(-((z - 1.722) / 0.011) ** 2) * ss(1.15, 0.55, aa)                                   # brow ridge
    f -= 0.0075 * math.exp(-((aa - 0.40) / 0.17) ** 2) * math.exp(-((z - 1.700) / 0.013) ** 2)                 # eye sockets
    f += 0.004 * math.exp(-((aa - 0.62) / 0.25) ** 2) * math.exp(-((z - 1.672) / 0.018) ** 2)                  # cheek bones
    f -= 0.004 * math.exp(-(a / 0.5) ** 2) * math.exp(-((z - 1.60) / 0.02) ** 2)                               # under lip
    return f


def head_pn(z, a, off=0.0):
    p, n = coif_pn(z, a, HEAD_GAP)
    return p + n * (off + face_feature(a, z)), n


AXIS = lambda p: Vector((0, 0, p.z))          # outward reference for torso / head plates
LEG_AXIS = lambda p: Vector((0.10 if p.x >= 0 else -0.10, 0, p.z))
ARM_AXIS = lambda p: Vector((p.x, 0, ARM_Z))


def rivets(surf, center, pts, r=0.004, h=None):
    out = Part()
    for (s, t) in pts:
        p, n = surf_normal(surf, s, t, center)
        out.add(rivet(p, n, r, h))
    return out


def ring_path(fn, n, a0=0.0, a1=2 * PI, closed=True):
    """fn(a) -> (p, n). Returns (points, normals)."""
    k = n if closed else n - 1
    P = []; N = []
    for i in range(n):
        a = a0 + (a1 - a0) * i / k
        p, nn = fn(a)
        P.append(p); N.append(nn)
    return P, N


def band(fn, n, w, t, sink=0.002, a0=0.0, a1=2 * PI, closed=True):
    P, N = ring_path(fn, n, a0, a1, closed)
    return sweep(P, sec_rect(w, t, sink=sink), normals=N, closed=closed)


# ------------------------------------------------------------------------------------------------ torso
def build_torso(B):
    n = 72
    rows = [(z, 0.0) for z in (0.855, 0.875, 0.91, 0.95, 0.985, 1.02, 1.05)]
    pinch = [1.075, 1.14, 1.205, 1.27, 1.335, 1.40]
    for i, pz in enumerate(pinch):
        rows.append((pz, 0.2))
        if i < len(pinch) - 1:
            nz = pinch[i + 1]
            for f in (0.2, 0.5, 0.8):
                rows.append((pz + (nz - pz) * f, 1.0))
    rows += [(1.415, 0.5), (1.43, 0.15), (1.445, 0), (1.458, 0), (1.47, 0), (1.48, 0), (1.50, 0), (1.535, 0), (1.57, 0)]
    rings = []
    for z, puff in rows:
        rings.append([torso_pn(z, 2 * PI * j / n, 0.0045 * puff * (0.0 if j % 3 == 0 else 1.0))[0] for j in range(n)])
    B.add(loft(rings), lambda c: "Cloth_Grey" if c.z < 1.0 else "Cloth_Dark", w_torso, tag="torso")

    # gambeson skirt: front and back panel with side slits (scabbard / sash hang in the slits)
    for a_c, a_h, zlow, wfn in ((0.0, rad(72), 0.872, w_hem), (PI, rad(60), 0.895, w_hem_back)):
        ns_ = 37
        G = []
        for t in linspace(0, 1, 6):
            row = []
            for j in range(ns_):
                s_ = -1 + 2 * j / (ns_ - 1)
                a = a_c + s_ * a_h
                zl = zlow + 0.035 * abs(s_) ** 5
                z = lerp(1.02, zl, t)
                row.append(hem_pn(z, a, (0.003 if a_c == 0.0 else 0.003 + 0.006 * t) + 0.003 * (0.0 if j % 3 == 0 else 1.0) * (1 - 0.5 * t * t))[0])
            G.append(row)
        B.add(grid_shell(G, 0.009, AXIS), "Cloth_Dark", wfn, tag="torso")
        P = [G[-1][j] for j in range(ns_)]
        N = grid_normals(G, AXIS)[-1]
        B.add(sweep([p - nn * 0.003 + Vector((0, 0, -0.001)) for p, nn in zip(P, N)], sec_circle(0.0048, 6), normals=N), "Leather_Dark", wfn, tag="torso")
    # wide leather girdle (kidney belt) between breast plate and sword belts, buckled at the front
    ng = 48
    G = [[torso_pn(z, 2 * PI * (j + 0.5) / ng + 0.0, o)[0] for j in range(ng)] for z, o in ((1.092, 0.004), (1.097, 0.0085), (1.135, 0.0085), (1.172, 0.0085), (1.178, 0.004))]
    B.add(loft(G, cap0=False, cap1=False, wrap=False, orient=False) if False else grid_shell(G, 0.007, AXIS, loop_j=True), "Leather_Dark", w_torso, tag="girdle")
    for z in (1.101, 1.168):
        B.add(band(lambda a, z=z: torso_pn(z, a, 0.0085), ng, 0.006, 0.002, sink=0.001), "Leather_Brown", w_torso, tag="girdle")
    for z in (1.113, 1.135, 1.157):
        f = lambda a, z=z: torso_pn(z, a, 0.0088)
        B.add(band(f, 7, 0.011, 0.003, sink=0.002, a0=rad(-22), a1=rad(22), closed=False), "Leather_Brown", w_torso, tag="girdle")
        p, nn = torso_pn(z, rad(6), 0.0118)
        B.add(buckle(p, basis(nn, Z), 0.018, 0.018, 0.0020), "Brass", w_torso, tag="girdle")
    P = []; N = []
    for z in linspace(1.097, 1.173, 5):
        p, nn = torso_pn(z, 0.0, 0.0086)
        P.append(p); N.append(nn)
    B.add(sweep(P, sec_rect(0.005, 0.0022, sink=0.002), normals=N), "Leather_Brown", w_torso, tag="girdle")
    # standing collar of the gambeson (inside the coif neck, keeps the neck line closed)
    B.add(band(lambda a: torso_pn(1.47, a, 0.0), 32, 0.03, 0.006), "Cloth_Dark", R("Chest"), tag="torso")


# ------------------------------------------------------------------------------------------------ head
def build_head(B):
    # --- skin head (only the eye band is visible)
    n = 40
    zs = [1.50, 1.54, 1.575, 1.60, 1.62, 1.635, 1.648, 1.66, 1.672, 1.684, 1.694, 1.702, 1.710, 1.718, 1.726, 1.736, 1.75, 1.77, 1.79, 1.80]
    rings = [[head_pn(z, 2 * PI * j / n)[0] for j in range(n)] for z in zs]
    B.add(loft(rings), "Skin", w_torso, tag="head")
    for sx in (1, -1):
        p, nn = head_pn(1.701, sx * 0.40, -0.0035)
        Me = basis(nn, Z)
        B.add(ellipsoid(p, (0.0125, 0.0075, 0.0070), 12, 6, Me), "Eye_White", R("Head"), tag="head")
        q = p + nn * 0.0052
        B.add(ellipsoid(q, (0.0050, 0.0052, 0.0024), 12, 4, Me), "Eye_Iris", R("Head"), tag="head")
        for up_ in (1, -1):                       # eyelids
            P = []; N = []
            for u in linspace(-1, 1, 7):
                c_ = cos(u * PI / 2)
                P.append(p + Me @ Vector((0.0135 * u, up_ * (0.0052 if up_ > 0 else 0.0062) * c_, 0.0002 + 0.0052 * c_))); N.append(nn)
            B.add(sweep(P, sec_circle(0.0019 if up_ > 0 else 0.0015, 6), normals=N), "Skin", R("Head"), tag="head")
        # eyebrow
        P = []; N = []
        for a in linspace(0.17, 0.66, 6):
            p, nn = head_pn(1.7215 + 0.004 * sin((a - 0.17) / 0.49 * PI), sx * a, 0.0002)
            P.append(p); N.append(nn)
        B.add(sweep(P, sec_rect(0.007, 0.0022, sink=0.002), normals=N, scales=[0.6, 1, 1, 1, 0.8, 0.45]), "Leather_Dark", R("Head"), tag="head")

    # --- face mask (cloth, nose down)
    def mask(s, t):
        a = s * 1.85
        zt = 1.668 + 0.010 * math.exp(-(a / 0.2) ** 2) + 0.026 * ss(0.45, 1.0, abs(s))
        z = lerp(1.545, zt, t)
        return head_pn(z, a, 0.0045 + 0.0012 * sin(t * 9.0) ** 2)[0]
    sh, _ = plate(mask, 25, 9, 0.004, AXIS)
    B.add(sh, "Cloth_Dark", w_torso, tag="head")
    # rolled top edge of the mask
    P = []; N = []
    for s in linspace(-1, 1, 25):
        p, nn = surf_normal(mask, s, 1.0, AXIS)
        P.append(p - nn * 0.001); N.append(nn)
    B.add(sweep(P, sec_circle(0.0032, 6), normals=N), "Cloth_Dark", R("Head"), tag="head")

    # --- coif: outer surface + inner lining joined at the face opening (C-shaped rings)
    zs = [1.47, 1.50, 1.53, 1.555, 1.575, 1.60, 1.62, 1.64, 1.66, 1.68, 1.70, 1.72, 1.74, 1.758, 1.775, 1.795, 1.81, 1.818]
    OZ, OH = 1.686, 0.076          # face opening centre height / half height
    nc = 34
    def gap(z):
        u = (z - OZ) / OH
        return 0.060 * (1 - u * u) ** 0.55 if abs(u) < 1 else 0.0
    G = []; I = []; rimL = []; rimR = []
    for z in zs:
        rx = interp(COIF, z)[0]
        g = gap(z)
        a0 = math.asin(min(g / rx, 0.97)) if g > 0 else 0.004
        a0 = max(a0, 0.004)
        a0i = a0 + 0.05
        row = [coif_pn(z, lerp(a0, 2 * PI - a0, j / (nc - 1)))[0] for j in range(nc)]
        rowi = [coif_pn(z, lerp(a0i, 2 * PI - a0i, j / (nc - 1)), COIF_T)[0] for j in range(nc)]
        G.append(row); I.append(rowi)
        if g > 0:
            rimL.append((row[0], coif_pn(z, a0)[1])); rimR.append((row[-1], coif_pn(z, 2 * PI - a0)[1]))
    B.add(grid_shell(G, inner=I), "Cloth_Grey", w_torso, tag="head")
    # rolled leather hem around the face opening
    loop = rimL + rimR[::-1]
    B.add(sweep([p for p, _ in loop], sec_circle(0.0048, 6), normals=[nn for _, nn in loop], closed=True), "Leather_Dark", R("Head"), tag="head")
    # stitched seam over the crown and down the back of the coif
    P = []; N = []
    for z in [1.50, 1.54, 1.58, 1.62, 1.66, 1.70, 1.735]:
        p, nn = coif_pn(z, PI)
        P.append(p); N.append(nn)
    B.add(sweep(P, sec_rect(0.007, 0.0022, sink=0.002), normals=N), "Cloth_Grey", w_torso, tag="head")
    # lobster-tail nape guard: four overlapping steel lames hanging from the skull cap (seen by the chase camera)
    def head_plate(a0, a1, z_top, z_bot, off_top, off_bot, ns_, nt_, shape=None, ridge=0.0):
        def f(s_, t):
            a = lerp(a0, a1, (s_ + 1) / 2)
            zb = z_bot + (shape(s_) if shape else 0.0)
            z = lerp(z_top, zb, t)
            return coif_pn(z, a, -(lerp(off_top, off_bot, t) + ridge * math.exp(-(s_ / 0.10) ** 2)))[0]
        return f
    HC = lambda p: Vector((0, 0, p.z))
    for k in range(4):
        zt = 1.744 - 0.034 * k; h = rad(66 - 5 * k)
        f = head_plate(PI - h, PI + h, zt, zt - 0.045, 0.0055 + 0.0015 * k, 0.0110 + 0.0045 * k, 15, 4, lambda s_: 0.006 * s_ * s_, 0.0028)
        sh, tr = plate(f, 15, 4, 0.0035, HC, trim=0.0026)
        B.add(sh, "Steel", R("Head"), tag="head"); B.add(tr, "Steel", R("Head"), tag="head")
        B.add(rivets(f, HC, [(-0.88, 0.62), (0.88, 0.62), (-0.45, 0.62), (0.45, 0.62)], 0.0030), "Brass", R("Head"), tag="head")
    # ear guards with a raised boss
    for sx in (1, -1):
        f = head_plate(sx * 1.00, sx * 1.92, 1.744, 1.628, 0.0060, 0.0095, 9, 9, lambda s_: 0.040 * abs(s_) ** 2.2)
        sh, tr = plate(f, 9, 9, 0.0035, HC, trim=0.0028)
        B.add(sh, "Steel", R("Head"), tag="head"); B.add(tr, "Steel", R("Head"), tag="head")
        p, nn = surf_normal(f, 0.0, 0.50, HC)
        B.add(ellipsoid(p, (0.017, 0.017, 0.006), 12, 4, basis(nn, Z)), "Steel", R("Head"), tag="head")
        B.add(rivet(p + nn * 0.0055, nn, 0.005), "Brass", R("Head"), tag="head")
        B.add(rivets(f, HC, [(-0.8, 0.14), (0.8, 0.14), (0.0, 0.90)], 0.0030), "Brass", R("Head"), tag="head")
    # leather chin strap of the skull cap with buckle (left cheek)
    for sx in (1, -1):
        P = []; N = []
        for z, a in ((1.742, 1.25), (1.70, 1.32), (1.66, 1.30), (1.625, 1.12), (1.600, 0.80), (1.580, 0.42), (1.572, 0.0)):
            p, nn = coif_pn(z, sx * a, -0.0005)
            P.append(p); N.append(nn)
        B.add(sweep(P, sec_rect(0.013, 0.003, sink=0.003), normals=N), "Leather_Brown", R("Head"), tag="head")
    # coif neck hem
    B.add(band(lambda a: coif_pn(1.475, a, -0.001), 28, 0.012, 0.004), "Leather_Dark", R("Chest"), tag="head")

    # --- steel skull cap (cervelliere) over the coif
    capz = [1.742, 1.748, 1.762, 1.778, 1.795, 1.81, 1.822, 1.829]
    nr = 36
    rings = []
    for i, z in enumerate(capz):
        zq = min(z - 0.006, 1.8175)
        rings.append([coif_pn(zq, 2 * PI * j / nr, -0.007 - (0.002 if i == 1 else 0.0))[0] + Vector((0, 0, z - zq)) for j in range(nr)])
    B.add(loft(rings), "Steel", R("Head"), tag="head")
    B.add(band(lambda a: coif_pn(1.745, a, -0.0075), nr, 0.014, 0.004), "Steel", R("Head"), tag="head")
    rv = Part()
    for j in range(12):
        a = 2 * PI * (j + 0.5) / 12
        p, nn = coif_pn(1.745, a, -0.0115)
        rv.add(rivet(p, nn, 0.0036))
    B.add(rv, "Brass", R("Head"), tag="head")
    # crest ridge front -> back
    def cap_pt(z, a):
        zq = min(z - 0.006, 1.8175)
        return coif_pn(zq, a, -0.007)[0] + Vector((0, 0, z - zq))
    P = [cap_pt(z, 0.0) for z in capz[1:]] + [cap_pt(z, PI) for z in reversed(capz[1:])]
    N = []
    for i in range(len(P)):
        t = P[min(i + 1, len(P) - 1)] - P[max(i - 1, 0)]
        nn = Vector((0, -t.z, t.y)); nn.normalize()
        if nn.dot(P[i] - Vector((0, 0, 1.74))) < 0:
            nn.negate()
        N.append(nn)
    sc = [0.5] + [1.0] * (len(P) - 2) + [0.5]
    B.add(sweep(P, sec_rect(0.009, 0.006, sink=0.004), normals=N, scales=sc), "Steel", R("Head"), tag="head")


# ------------------------------------------------------------------------------------------------ arms
def build_arms(B):
    n = 24
    xs = [(0.105, 0), (0.12, 0), (0.145, 0), (0.17, 0), (0.195, 0)]
    pinch = [0.215, 0.275, 0.335, 0.395]
    for i, px in enumerate(pinch):
        xs.append((px, 0.2))
        if i < len(pinch) - 1:
            for f in (0.25, 0.5, 0.75):
                xs.append((px + (pinch[i + 1] - px) * f, 1.0))
    xs += [(0.415, 0.6), (0.428, -1.2), (0.44, 1.0), (0.452, -1.4), (0.464, 1.0), (0.476, -1.2), (0.488, 0.5), (0.50, 0), (0.54, 0), (0.60, 0), (0.66, 0), (0.715, 0)]
    rings = []
    for x, puff in xs:
        rings.append([arm_pn(x, 2 * PI * j / n, 0.0035 * puff * (0.0 if j % 3 == 0 else 1.0) if puff >= 0 else 0.0015 * puff)[0] for j in range(n)])
    B.add(loft(rings), "Cloth_Dark", w_arm, mirror=True, tag="arms")

    # ---- bracer (leather base, steel splints, straps + buckles)
    br = [(0.497, 0.002), (0.503, 0.007), (0.56, 0.007), (0.62, 0.007), (0.684, 0.007), (0.690, 0.002)]
    B.add(loft([[arm_pn(x, 2 * PI * j / n, o)[0] for j in range(n)] for x, o in br]), "Leather_Dark", R("LowerArm.L"), mirror=True, tag="bracer")
    spl = Part(); rv = Part()
    for adeg in (-112, -56, 0, 56, 112):
        a = rad(adeg)
        P = []; N = []; S = []
        for x in linspace(0.512, 0.652, 6):
            p, nn = arm_pn(x, a, 0.0068)
            P.append(p); N.append(nn); S.append((1.0, interp(ARM, x)[0] / 0.044))
        spl.add(sweep(P, sec_rect(0.019, 0.0042, sink=0.001), normals=N, scales=S))
        for x in (0.522, 0.582, 0.642):
            p, nn = arm_pn(x, a, 0.0105)
            rv.add(rivet(p, nn, 0.0032))
    B.add(spl, "Steel", R("LowerArm.L"), mirror=True, tag="bracer")
    B.add(rv, "Brass", R("LowerArm.L"), mirror=True, tag="bracer")
    st = Part(); bk = Part()
    for x in (0.538, 0.626):
        st.add(band(lambda a, x=x: arm_pn(x, a, 0.0108), n, 0.014, 0.0032, sink=0.0045))
        p, nn = arm_pn(x, rad(84), 0.0135)
        bk.add(buckle(p, basis(nn, X), 0.020, 0.022, 0.0022))
    B.add(st, "Leather_Brown", R("LowerArm.L"), mirror=True, tag="bracer")
    B.add(bk, "Brass", R("LowerArm.L"), mirror=True, tag="bracer")

    # ---- elbow cop (couter)
    ec = Vector((0.452, 0.0, ARM_Z))
    def cop(s, t):
        ps = s * rad(72); th = lerp(rad(-64), rad(64), t)
        return ec + Vector((0.055 * sin(ps) * cos(th), 0.060 * cos(ps) * cos(th), 0.053 * sin(th)))
    sh, tr = plate(cop, 9, 9, 0.004, ec, trim=0.0035)
    B.add(sh, "Steel", R("LowerArm.L"), mirror=True, tag="elbow")
    B.add(tr, "Steel", R("LowerArm.L"), mirror=True, tag="elbow")
    B.add(ellipsoid(ec + Vector((0, 0.0595, 0)), (0.016, 0.006, 0.016), 10, 4), "Steel", R("LowerArm.L"), mirror=True, tag="elbow")
    B.add(rivet(ec + Vector((0, 0.064, 0)), Y, 0.005), "Brass", R("LowerArm.L"), mirror=True, tag="elbow")

    # ---- glove cuff (flared gauntlet cuff over the bracer end)
    cf = [(0.650, 0.009), (0.653, 0.0155), (0.665, 0.0165), (0.70, 0.011), (0.722, 0.007), (0.729, 0.001)]
    B.add(loft([[arm_pn(x, 2 * PI * j / n, o)[0] for j in range(n)] for x, o in cf]), "Leather_Brown", w_arm, mirror=True, tag="glove")
    B.add(band(lambda a: arm_pn(0.6565, a, 0.0160), n, 0.008, 0.003, sink=0.002), "Leather_Dark", R("LowerArm.L"), mirror=True, tag="glove")
    # cuff stitching studs
    rv = Part()
    for k in range(8):
        p, nn = arm_pn(0.672, 2 * PI * (k + 0.5) / 8, 0.0155)
        rv.add(rivet(p, nn, 0.0028))
    B.add(rv, "Brass", R("LowerArm.L"), mirror=True, tag="glove")

    # ---- LEFT pauldron (steel, cap + 2 lames) ; RIGHT spaulder (leather, cap + 1 lame)
    def make_pauldron(side_mat, trim_mat, rv_mat, cap_r, phi0, phi1, th_max, lames, bone):
        c = Vector((0.176, 0.0, 1.438))
        def cap(s, t):
            th = s * rad(th_max); ph = lerp(rad(phi0), rad(phi1), t)
            rr = 1.0 + 0.05 * math.exp(-(s / 0.16) ** 2)          # central ridge
            rr *= 1.0 - 0.17 * ss(-5, phi0, lerp(phi0, phi1, t))   # inner rim hugs the shoulder when the arm hangs
            return c + Vector((cap_r[0] * sin(ph) * cos(th), -cap_r[1] * sin(th), cap_r[2] * cos(ph) * cos(th))) * rr
        sh, tr = plate(cap, 15, 11, 0.005, c, trim=0.0042)
        B.add(sh, side_mat, R(bone), tag="pauldron"); B.add(tr, trim_mat, R(bone), tag="pauldron")
        B.add(rivets(cap, c, [(s, t) for s in (-0.82, -0.45, 0.45, 0.82) for t in (0.09, 0.91)] + [(-0.86, 0.5), (0.86, 0.5)], 0.0042), rv_mat, R(bone), tag="pauldron")
        for k, (x0, x1, off) in enumerate(lames):
            def lame(s, t, x0=x0, x1=x1, off=off):
                a = s * rad(86)
                x = lerp(x0, x1, t)
                return arm_pn(x, a, off + 0.004 * t * t + 0.003 * math.exp(-(s / 0.16) ** 2))[0]
            sh, tr = plate(lame, 13, 5, 0.0045, ARM_AXIS, trim=0.0036)
            B.add(sh, side_mat, R(bone), tag="pauldron"); B.add(tr, trim_mat, R(bone), tag="pauldron")
            B.add(rivets(lame, ARM_AXIS, [(-0.8, 0.5), (0.8, 0.5), (-0.4, 0.5), (0.4, 0.5)], 0.0036), rv_mat, R(bone), tag="pauldron")
        # leather strap under the arm holding the last lame + buckle
        xs_ = lames[-1][1] - 0.022
        B.add(band(lambda a: arm_pn(xs_, a, 0.006), n, 0.016, 0.0035, sink=0.004), "Leather_Brown", R(bone), tag="pauldron")
        p, nn = arm_pn(xs_, rad(178), 0.009)
        B.add(buckle(p, basis(nn, X), 0.022, 0.024, 0.0024), "Brass", R(bone), tag="pauldron")

    make_pauldron("Steel", "Steel", "Brass", (0.088, 0.084, 0.080), -72, 80, 66,
                  [(0.224, 0.278, 0.020), (0.262, 0.316, 0.015), (0.300, 0.352, 0.0105)], "UpperArm.L")
    # build the right one on the left and mirror it
    Bm = Builder()
    _B = B
    def make_right():
        nonlocal B
        B = Bm
        make_pauldron("Leather_Brown", "Leather_Dark", "Steel", (0.077, 0.074, 0.073), -62, 74, 58,
                      [(0.215, 0.272, 0.011)], "UpperArm.L")
        B = _B
    make_right()
    _merge_mirrored(B, Bm, "pauldron")

    # red cloth arm band (tight wrap) on the right upper arm: small accent that never flaps
    ab = Part()
    ab.add(band(lambda a: arm_pn(0.335 + 0.006 * sin(a), a, 0.0052), n, 0.034, 0.0038, sink=0.003))
    ab.add(band(lambda a: arm_pn(0.349 - 0.008 * sin(a + 0.8), a, 0.0075), n, 0.020, 0.0034, sink=0.003))
    p, nn = arm_pn(0.342, rad(-95), 0.010)
    ab.add(ellipsoid(p, (0.011, 0.007, 0.010), 8, 5))
    B.add(ab.mirror_x(), "Accent_Red", R("UpperArm.R"), tag="arms")


def _merge_mirrored(B, Bm, tag):
    """Append everything from builder Bm mirrored in X (bone sides swapped)."""
    off = len(B.v)
    for p, w in zip(Bm.v, Bm.w):
        B.v.append(Vector((-p.x, p.y, p.z))); B.w.append(_swap(w))
    for fc, m in zip(Bm.f, Bm.fm):
        B.f.append(tuple(i + off for i in reversed(fc))); B.fm.append(m)
    B.stats[tag] = B.stats.get(tag, 0) + sum(len(f) - 2 for f in Bm.f)


# ------------------------------------------------------------------------------------------------ hands
def _finger(base, dirv, length, r, bends, up, fr=(0.45, 0.30, 0.25), n=10):
    d = Vector(dirv).normalized(); up = Vector(up)
    pts = [Vector(base)]
    p = Vector(base)
    axis = up.cross(d).normalized()
    for b, f in zip(bends, fr):
        d = Matrix.Rotation(rad(b), 3, axis) @ d
        q = p + d * (length * f)
        pts.append((p + q) / 2); pts.append(q)
        p = q
    pts.append(p + d * (r * 0.45))
    sc = [1.06, 0.98, 1.06, 0.93, 1.0, 0.86, 0.72, 0.34]
    return sweep(pts, sec_circle(r, n), up=up, scales=sc)


def build_left_hand(B):
    rings = []
    for x, hw, ht, zc in ((0.700, 0.029, 0.021, 1.440), (0.715, 0.036, 0.018, 1.440), (0.75, 0.042, 0.0155, 1.438),
                          (0.785, 0.043, 0.0135, 1.436), (0.806, 0.040, 0.011, 1.434)):
        rings.append(ell((x, 0, zc), hw, ht, 16, Y, Z, 3.0))
    hand = loft(rings)
    # Fingers curl loosely around the flip phone held at Phone.L (box x 0.750..0.800, y +-0.0475, z 1.408..1.422):
    # down past its long outer edge and underneath, always >= 3 mm clear of the box.
    base_path = [(0.800, 1.4340), (0.8125, 1.4315), (0.8210, 1.4210), (0.8190, 1.4075), (0.8105, 1.3985), (0.7975, 1.3940), (0.7840, 1.3950)]
    specs = [(-0.0305, 0.90, 0.0093, -0.0035), (-0.0105, 1.0, 0.0095, 0.0), (0.0095, 0.95, 0.0092, 0.0035), (0.0290, 0.80, 0.0083, 0.008)]
    pc = Vector((0.775, 0, 1.415))
    for y, L, r, fan in specs:
        # resample the path to the finger length
        pts = [Vector((px, 0, pz)) for px, pz in base_path]
        seg = [(pts[i + 1] - pts[i]).length for i in range(len(pts) - 1)]
        total = sum(seg) * L
        out = [pts[0]]; acc = 0.0
        for i, sl in enumerate(seg):
            if acc + sl >= total:
                out.append(pts[i] + (pts[i + 1] - pts[i]) * ((total - acc) / sl)); break
            out.append(pts[i + 1]); acc += sl
        out.append(out[-1] + (out[-1] - out[-2]).normalized() * r * 0.45)
        P = []; N = []
        for i, q in enumerate(out):
            P.append(Vector((q.x, y + fan * i / (len(out) - 1), q.z)))
            nn = Vector((q.x - pc.x, 0, q.z - pc.z)); N.append(nn.normalized())
        k = len(P)
        sc = [1.06] + [1.0 - 0.22 * (i / (k - 2)) + (0.05 if i in (2, 4) else 0.0) for i in range(1, k - 1)] + [0.34]
        hand.add(sweep(P, sec_circle(r, 10), normals=N, scales=sc))
    # thumb lies along the near edge of the phone (x < 0.745), pointing forward
    tb = Vector((0.730, -0.030, 1.4305))
    td = Vector((0.16, -0.97, -0.16)).normalized()
    hand.add(_finger(tb, td, 0.066, 0.0105, (0, 10, 10), Z, fr=(0.40, 0.33, 0.27)))
    hand.add(ellipsoid((0.735, -0.024, 1.4335), (0.022, 0.018, 0.0105), 10, 6))
    B.add(hand, "Leather_Dark", R("Hand.L"), tag="hands")
    # back-of-hand plate + knuckle studs
    B.add(rbox((0.752, 0.002, 1.4535), (0.058, 0.060, 0.006), None, r=0.012, bev=0.002), "Steel", R("Hand.L"), tag="hands")
    rv = Part()
    for y in (-0.030, -0.010, 0.010, 0.029):
        rv.add(rivet((0.799, y, 1.4438), Vector((0.25, 0, 1)), 0.0062, 0.004))
    for px, py in ((0.733, -0.02), (0.733, 0.024), (0.771, -0.02), (0.771, 0.024)):
        rv.add(rivet((px, py, 1.4565), Z, 0.003))
    B.add(rv, "Brass", R("Hand.L"), tag="hands")


def build_right_fist(B):
    """Closed fist around the Weapon.R grip channel. Built at +X and mirrored. Channel: axis along Y through
    (0.765, *, 1.425), radius 0.017."""
    C = (0.765, 1.425)
    Rg = 0.0175
    def cz(phi, r):  # phi from top (+Z) towards outside (+X)
        return Vector((C[0] + r * sin(rad(phi)), 0, C[1] + r * cos(rad(phi))))
    fist = Part()
    specs = [(-0.0285, 0.0095, 1.0), (-0.0095, 0.0097, 1.03), (0.0095, 0.0094, 1.0), (0.0283, 0.0086, 0.93)]
    for y, r, k in specs:
        Rf = Rg + r + 0.0002
        angs = [(12, 1.10), (32, 1.27), (68, 1.03), (105, 1.21), (143, 1.0), (180, 1.14), (212, 1.0), (236 * (0.97 + 0.03 * k), 1.0), (246 * (0.97 + 0.03 * k), 1.0)]
        P = []; N = []
        for phi, m in angs:
            q = cz(phi, Rf * m); q.y = y
            P.append(q); N.append(Vector((sin(rad(phi)), 0, cos(rad(phi)))))
        fist.add(sweep(P, sec_circle(r, 10), normals=N, scales=[1.0, 1.1, 0.97, 1.06, 0.95, 1.0, 0.9, 0.74, 0.35]))
    # palm / back of hand block (extruded along Y)
    poly = [(0.698, 1.460), (0.720, 1.464), (0.750, 1.468), (0.776, 1.468), (0.792, 1.462), (0.797, 1.452),
            (0.783, 1.4438)]
    for phi in (0, -30, -60, -85):
        q = cz(phi, Rg + 0.0006)
        poly.append((q.x, q.z))
    poly += [(0.7455, 1.419), (0.737, 1.412), (0.718, 1.412), (0.698, 1.417)]
    cx = sum(p[0] for p in poly) / len(poly); czm = sum(p[1] for p in poly) / len(poly)
    rings = []
    for y, sc in ((-0.041, 0.80), (-0.037, 1.0), (0.0, 1.0), (0.036, 1.0), (0.040, 0.80)):
        ring = []
        for (px, pz) in poly:
            # never let the bevel scaling push vertices into the grip channel
            qx = cx + (px - cx) * sc; qz = czm + (pz - czm) * sc
            dx = qx - C[0]; dz = qz - C[1]; dd = math.hypot(dx, dz)
            if dd < Rg + 0.0005:
                qx = C[0] + dx / dd * (Rg + 0.0005); qz = C[1] + dz / dd * (Rg + 0.0005)
            ring.append(Vector((qx, y, qz)))
        rings.append(ring)
    fist.add(loft(rings))
    # thumb wraps the other way round, in front (-Y) of the index finger
    rt = 0.0105; Rt = Rg + rt + 0.0002; yt = -0.0490
    P = []; N = []
    for phi, m in ((-28, 1.20), (-62, 1.08), (-100, 1.14), (-140, 1.0), (-176, 1.0), (-200, 1.0), (-212, 1.0)):
        q = cz(phi, Rt * m); q.y = yt
        P.append(q); N.append(Vector((sin(rad(phi)), 0, cos(rad(phi)))))
    fist.add(sweep(P, sec_circle(rt, 10), normals=N, scales=[1.0, 1.08, 1.06, 0.95, 0.9, 0.72, 0.34]))
    fist.add(ellipsoid((0.741, -0.041, 1.441), (0.021, 0.014, 0.017), 10, 6))   # thenar pad joins thumb and palm
    for p in fist.v:                                   # keep the grip channel free
        dx = p.x - C[0]; dz = p.z - C[1]; dd = math.hypot(dx, dz)
        if 1e-6 < dd < Rg:
            p.x = C[0] + dx / dd * Rg; p.z = C[1] + dz / dd * Rg
    B.add(fist.mirror_x(), "Leather_Dark", R("Hand.R"), tag="hands")
    # back-of-hand plate + knuckle studs
    extra = rbox((0.748, 0.0, 1.4695), (0.050, 0.058, 0.006), None, r=0.011, bev=0.002)
    B.add(extra.mirror_x(), "Steel", R("Hand.R"), tag="hands")
    rv = Part()
    for y, r, k in specs:
        q = cz(32, (Rg + r) * 1.27 + r); q.y = y
        rv.add(rivet(q, Vector((sin(rad(32)), 0, cos(rad(32)))), 0.0062, 0.004))
    for px, py in ((0.730, -0.02), (0.730, 0.022), (0.766, -0.02), (0.766, 0.022)):
        rv.add(rivet((px, py, 1.4725), Z, 0.003))
    B.add(rv.mirror_x(), "Brass", R("Hand.R"), tag="hands")


# ------------------------------------------------------------------------------------------------ legs
def build_legs(B):
    n = 20
    zs = [1.015, 1.0, 0.98, 0.95, 0.92, 0.89, 0.86, 0.83, 0.80, 0.77, 0.74, 0.71, 0.68, 0.65, 0.62, 0.60, 0.58, 0.565, 0.55, 0.535, 0.52, 0.505, 0.49, 0.475, 0.46, 0.42, 0.36, 0.30]
    rings = []
    for z in zs:
        wr = 0.0035 * sin((z - 0.52) * 150.0) * math.exp(-((z - 0.52) / 0.07) ** 2) + 0.002 * sin(z * 95.0) * ss(0.95, 0.80, z) * ss(0.62, 0.70, z)
        rings.append([leg_pn(z, 2 * PI * j / n, wr)[0] for j in range(n)])
    B.add(loft(rings), "Cloth_Grey", w_leg, mirror=True, tag="legs")
    # side seam of the trousers
    P = []; N = []
    for z in linspace(0.90, 0.47, 10):
        p, nn = leg_pn(z, rad(95), 0.0)
        P.append(p); N.append(nn)
    B.add(sweep(P, sec_rect(0.006, 0.002, sink=0.002), normals=N), "Cloth_Grey", w_leg, mirror=True, tag="legs")

    # front-left trouser pocket (slanted welt opening on the hip, in the skirt's side slit, in front of the scabbard)
    def pk(t, w):
        z = lerp(0.990, 0.905, (t + 1) / 2); a = rad(lerp(58, 82, (t + 1) / 2)) + w / 0.088
        return leg_pn(z, a, 0.0)
    P = []; N = []
    for i in range(20):
        th = 2 * PI * i / 20
        p, nn = pk(cos(th), sin(th) * 0.0075)
        P.append(p + nn * 0.0012); N.append(nn)
    B.add(sweep(P, sec_circle(0.0038, 6), normals=N, closed=True), "Leather_Brown", w_leg, tag="legs")
    P = []; N = []
    for t in linspace(-0.93, 0.93, 7):
        p, nn = pk(t, 0.0)
        P.append(p); N.append(nn)
    B.add(sweep(P, sec_rect(0.013, 0.0014, sink=0.003), normals=N, scales=[(1, 0.4), 1, 1, 1, 1, 1, (1, 0.4)]), "Leather_Dark", w_leg, tag="legs")
    for t in (-1.12, 1.12):
        p, nn = pk(t, 0.0)
        B.add(rivet(p, nn, 0.0034), "Brass", w_leg, tag="legs")

    # ---- boots
    sh = [(0.446, 0.004), (0.441, BOOT_T + 0.002), (0.40, BOOT_T), (0.34, BOOT_T), (0.28, BOOT_T), (0.22, BOOT_T), (0.16, BOOT_T), (0.12, 0.008), (0.094, 0.004)]
    B.add(loft([[leg_pn(z, 2 * PI * j / n, o)[0] for j in range(n)] for z, o in sh]), "Leather_Dark", w_leg, mirror=True, tag="boots")
    cuff = [(0.452, 0.010), (0.448, 0.0175), (0.42, 0.0185), (0.392, 0.0180), (0.386, 0.0105)]
    B.add(loft([[leg_pn(z, 2 * PI * j / n, o)[0] for j in range(n)] for z, o in cuff]), "Leather_Brown", w_leg, mirror=True, tag="boots")
    # cuff stitching
    B.add(band(lambda a: leg_pn(0.440, a, 0.0178), n, 0.005, 0.002, sink=0.001), "Leather_Dark", R("LowerLeg.L"), mirror=True, tag="boots")
    # foot
    nf = 16
    B.add(loft([[foot_pt(y, 2 * PI * j / nf, -0.007 if y < -0.2 else 0.0) + Vector((0, 0.010 if y < -0.2 else 0.0, 0)) for j in range(nf)] for (y, _, _) in FOOT]), "Leather_Dark", w_leg, mirror=True, tag="boots")
    # sole with a raised arch and a distinct heel
    rings = []
    for y, arch in ((0.078, 0.004), (0.070, 0), (0.04, 0), (0.0, 0), (-0.018, 0.0), (-0.03, 0.009), (-0.065, 0.009), (-0.078, 0.0), (-0.12, 0), (-0.17, 0), (-0.21, 0), (-0.24, 0), (-0.256, 0.004)):
        hw = interp(FOOT_ASC, max(min(y, 0.072), -0.25))[0] + 0.0045
        if y > 0.072 or y < -0.25:
            hw *= 0.7
        c = 0.10
        rings.append([Vector((c + px, y, pz)) for px, pz in ((-hw, arch + 0.004), (-hw + 0.004, arch), (hw - 0.004, arch), (hw, arch + 0.004), (hw, 0.019), (hw - 0.003, 0.022), (-hw + 0.003, 0.022), (-hw, 0.019))])
    B.add(loft(rings), "Cloth_Dark", w_leg, mirror=True, tag="boots")
    # welt between sole and upper
    P = []; N = []
    for k in range(26):
        a = 2 * PI * k / 26
        y = -0.089 + 0.158 * cos(a)
        hw = interp(FOOT_ASC, y)[0] + 0.003
        p = Vector((0.10 + hw * sin(a) * (1.0 if abs(cos(a)) < 0.95 else 0.6), y, 0.0225))
        P.append(p); N.append(Vector((sin(a), cos(a) * 0.6, 0)))
    B.add(sweep(P, sec_circle(0.0032, 5), normals=N, closed=True), "Leather_Brown", w_leg, mirror=True, tag="boots")
    # toe cap
    def toe(s, t):
        p = foot_pt(lerp(-0.172, -0.2495, t), s * rad(100), 0.0035)
        if t > 0.999:                                 # close the tip of the cap
            p = Vector((0.10, -0.2555, 0.024)) + (p - Vector((0.10, p.y, 0.024))) * 0.12
        return p
    tsh, ttr = plate(toe, 11, 6, 0.004, lambda p: Vector((0.10 if p.x > 0 else -0.10, p.y + 0.02, 0.02)))
    B.add(tsh, "Steel", w_leg, mirror=True, tag="boots")
    B.add(band(lambda a: (foot_pt(-0.170, a - PI, 0.0025), Vector((sin(a - PI), 0, cos(a - PI)))), 16, 0.008, 0.0035, sink=0.003), "Leather_Brown", w_leg, mirror=True, tag="boots")
    # heel counter
    def heel(s_, t):
        a = s_ * rad(118)
        y = 0.0735 - 0.060 * (1 - cos(a)) * 0.5 - 0.004
        hw = interp(FOOT_ASC, max(y, -0.02))[0]
        return Vector((0.10 + (hw + 0.004) * sin(a) * (0.55 + 0.45 * abs(sin(a))), 0.034 + 0.046 * cos(a), lerp(0.024, 0.078 - 0.02 * abs(s_), t)))
    hsh, htr = plate(heel, 11, 4, 0.004, lambda p: Vector((0.10 if p.x > 0 else -0.10, 0.02, p.z)))
    B.add(hsh, "Leather_Brown", w_leg, mirror=True, tag="boots")
    B.add(rivets(heel, lambda p: Vector((0.10, 0.02, p.z)), [(-0.8, 0.5), (0.8, 0.5), (0.0, 0.75)], 0.003), "Brass", w_leg, mirror=True, tag="boots")
    # back lacing of the boot shaft
    for z in linspace(0.215, 0.315, 5):
        for sg in (1, -1):
            P = []; N = []
            for u in linspace(-1, 1, 4):
                p, nn = leg_pn(z + sg * u * 0.010, PI + u * 0.22, BOOT_T + 0.0005)
                P.append(p); N.append(nn)
            B.add(sweep(P, sec_circle(0.0021, 5), normals=N), "Leather_Brown", R("LowerLeg.L"), mirror=True, tag="boots")
    # instep strap + buckle
    B.add(band(lambda a: (foot_pt(-0.055, a, 0.0018), Vector((sin(a), 0, cos(a)))), 18, 0.016, 0.0032, sink=0.004), "Leather_Brown", w_leg, mirror=True, tag="boots")
    p = foot_pt(-0.055, rad(62), 0.0045)
    B.add(buckle(p, basis(Vector((sin(rad(62)), 0, cos(rad(62)))), Y), 0.022, 0.024, 0.0024), "Brass", R("Foot.L"), mirror=True, tag="boots")

    # ---- greave (steel shin plate over the boot) + calf straps
    def greave(s, t):
        a = s * rad(108)
        ztop = 0.378 - 0.016 * abs(s) ** 1.5
        z = lerp(ztop, 0.128 + 0.018 * abs(s) ** 2, t)
        off = BOOT_T + 0.0085 + 0.0055 * math.exp(-(a / 0.2) ** 2) + 0.006 * ss(0.20, 0.13, z) + 0.002 * ss(0.33, 0.38, z)
        return leg_pn(z, a, off)[0]
    gsh, gtr = plate(greave, 13, 11, 0.0045, LEG_AXIS, trim=0.0036)
    B.add(gsh, "Steel", R("LowerLeg.L"), mirror=True, tag="greave")
    B.add(gtr, "Steel", R("LowerLeg.L"), mirror=True, tag="greave")
    B.add(rivets(greave, LEG_AXIS, [(s, t) for s in (-0.86, 0.86) for t in (0.12, 0.4, 0.68, 0.93)], 0.0038), "Brass", R("LowerLeg.L"), mirror=True, tag="greave")
    st = Part(); bk = Part()
    for z in (0.345, 0.185):
        st.add(band(lambda a, z=z: leg_pn(z, a, BOOT_T + 0.0005), n, 0.017, 0.0034, sink=0.004))
        p, nn = leg_pn(z, rad(128), BOOT_T + 0.0035)
        bk.add(buckle(p, basis(nn, Z), 0.022, 0.026, 0.0024))
    B.add(st, "Leather_Brown", R("LowerLeg.L"), mirror=True, tag="greave")
    B.add(bk, "Brass", R("LowerLeg.L"), mirror=True, tag="greave")

    # ---- knee cop (poleyn) with side rondel and strap
    def w_cop(p):
        q = 0.5 * ss(0.540, 0.470, p.z); sd = _side(p.x)
        return {"UpperLeg" + sd: 1 - q, "LowerLeg" + sd: q}
    def cop(s, t):
        a = s * rad(98)
        z = lerp(0.468, 0.592, t)
        bulge = 0.025 * math.exp(-((z - 0.528) / 0.043) ** 2) * (0.35 + 0.65 * cos(a * 0.55) ** 2) + 0.004 * math.exp(-(a / 0.18) ** 2)
        return leg_pn(z, a, 0.0085 + bulge)[0]
    ksh, ktr = plate(cop, 13, 9, 0.0045, LEG_AXIS, trim=0.0036)
    B.add(ksh, "Steel", w_cop, mirror=True, tag="knee")
    B.add(ktr, "Steel", w_cop, mirror=True, tag="knee")
    for sgn in (1, -1):
        p, nn = leg_pn(0.528, sgn * rad(97), 0.013)
        B.add(ellipsoid(p, (0.024, 0.024, 0.0075), 10, 4, basis(nn, Z)), "Steel", R("UpperLeg.L"), mirror=True, tag="knee")
        B.add(rivet(p + nn * 0.0072, nn, 0.0048), "Brass", R("UpperLeg.L"), mirror=True, tag="knee")
    B.add(band(lambda a: leg_pn(0.560, a, 0.0005), n, 0.016, 0.0034, sink=0.004), "Leather_Brown", R("UpperLeg.L"), mirror=True, tag="knee")
    B.add(band(lambda a: leg_pn(0.492, a, 0.0005), n, 0.014, 0.0034, sink=0.004), "Leather_Brown", w_leg, mirror=True, tag="knee")

    # ---- tassets: three overlapping leather lames on the front-outside of each thigh, strapped to the belt
    A0, A1 = rad(8), rad(55)
    for k in range(3):
        zt = 0.925 - 0.072 * k; zb = zt - 0.092
        def lame(s, t, zt=zt, zb=zb, k=k):
            a = lerp(A0, A1, (s + 1) / 2)
            z = lerp(zt, zb - 0.010 * (1 - s * s) * (1 if k == 2 else 0), t)
            return leg_pn(z, a, 0.0125 + 0.0045 * (2 - k) * 0.55 + 0.005 * t)[0]
        sh_, _ = plate(lame, 8, 5, 0.005, LEG_AXIS)
        B.add(sh_, "Leather_Brown", R("UpperLeg.L"), mirror=True, tag="tasset")
        B.add(rivets(lame, LEG_AXIS, [(-0.72, 0.28), (0.72, 0.28), (0.0, 0.28)], 0.0038), "Steel", R("UpperLeg.L"), mirror=True, tag="tasset")
        # stitched edge strip along the bottom of each lame
        P = []; N = []
        for s in linspace(-0.96, 0.96, 8):
            p, nn = surf_normal(lame, s, 0.90, LEG_AXIS)
            P.append(p); N.append(nn)
        B.add(sweep(P, sec_rect(0.006, 0.002, sink=0.002), normals=N), "Leather_Dark", R("UpperLeg.L"), mirror=True, tag="tasset")
    w_strap = lambda p: {"Hips": 1 - ss(0.985, 0.935, p.z), "UpperLeg" + _side(p.x): ss(0.985, 0.935, p.z)}
    for adeg in (19, 43):
        p0, n0 = leg_pn(0.905, rad(adeg), 0.0195)
        ta = math.atan2(p0.x, -(p0.y - 0.005))
        path = [p0, leg_pn(0.935, rad(adeg), 0.019)[0]]
        nrm = [n0, n0]
        for z, o in ((0.962, 0.0105), (0.99, 0.0085), (1.02, 0.0065)):
            p, nn = hem_pn(z, ta, o)
            path.append(p); nrm.append(nn)
        B.add(sweep(path, sec_rect(0.017, 0.0034, sink=0.003), normals=nrm), "Leather_Dark", w_strap, mirror=True, tag="tasset")
        p, nn = hem_pn(0.978, ta, 0.0125)
        B.add(buckle(p, basis(nn, X.cross(nn)), 0.018, 0.024, 0.0022), "Brass", R("Hips"), mirror=True, tag="tasset")


# ------------------------------------------------------------------------------------------------ cuirass
def build_cuirass(B):
    def amax(t):
        return rad(lerp(60, 39, ss(0.5, 1.0, t)))
    def front(s, t):
        a = s * amax(t)
        zb = 1.218 + 0.030 * abs(s) ** 1.5
        zt = 1.452 - 0.030 * math.exp(-(s / 0.36) ** 2)
        z = lerp(zb, zt, t)
        off = 0.0095 + 0.0075 * math.exp(-(a / 0.13) ** 2) + 0.006 * (1 - s * s) * sin(t * PI) ** 0.7 + 0.003 * ss(0.18, 0.0, t)
        return torso_pn(z, a, off)[0]
    sh, tr = plate(front, 17, 12, 0.005, AXIS, trim=0.0042)
    B.add(sh, "Steel", R("Chest"), tag="cuirass"); B.add(tr, "Steel", R("Chest"), tag="cuirass")
    rv = [(s, t) for s in (-0.88, 0.88) for t in (0.1, 0.3, 0.5)] + [(s, 0.93) for s in (-0.8, 0.8)] + [(s, 0.06) for s in (-0.5, 0.5)]
    B.add(rivets(front, AXIS, rv, 0.0042), "Brass", R("Chest"), tag="cuirass")
    # embossed chevron bars on the breast (decor)
    for zoff in (0.0, 0.035):
        for sg in (1, -1):
            P = []; N = []
            for s in linspace(0.10, 0.62, 6):
                p, nn = surf_normal(front, sg * s, 0.50 + zoff / 0.23 + 0.16 * s, AXIS)
                P.append(p); N.append(nn)
            B.add(sweep(P, sec_rect(0.008, 0.0028, sink=0.002), normals=N, scales=[0.5, 1, 1, 1, 1, 0.5]), "Steel", R("Chest"), tag="cuirass")

    def back(s, t):
        a = PI + s * amax(t) * 0.97
        zb = 1.236 + 0.018 * abs(s)
        zt = 1.454 - 0.014 * math.exp(-(s / 0.4) ** 2)
        z = lerp(zb, zt, t)
        off = 0.0062 + 0.0040 * math.exp(-((a - PI) / 0.10) ** 2) + 0.004 * (1 - s * s) * sin(t * PI) ** 0.7
        return torso_pn(z, a, off)[0]
    sh, tr = plate(back, 17, 12, 0.005, AXIS, trim=0.0042)
    B.add(sh, "Steel", R("Chest"), tag="cuirass"); B.add(tr, "Steel", R("Chest"), tag="cuirass")
    B.add(rivets(back, AXIS, [(s, t) for s in (-0.88, 0.88) for t in (0.1, 0.3, 0.5)] + [(s, 0.93) for s in (-0.8, 0.8)] + [(s, 0.06) for s in (-0.5, 0.5)], 0.0042), "Brass", R("Chest"), tag="cuirass")
    # two fluted bars across the shoulder blades
    for sg in (1, -1):
        for tt in (0.46, 0.64):
            P = []; N = []
            for s in linspace(0.14, 0.72, 6):
                p, nn = surf_normal(back, sg * s, tt + 0.10 * s, AXIS)
                P.append(p); N.append(nn)
            B.add(sweep(P, sec_rect(0.008, 0.0028, sink=0.002), normals=N, scales=[0.5, 1, 1, 1, 1, 0.5]), "Steel", R("Chest"), tag="cuirass")

    # articulated lower lames (front placard / back culet) under the main plates
    for a_c, zc, half in ((0.0, 1.208, rad(44)), (PI, 1.222, rad(50))):
        def lame(s, t, a_c=a_c, zc=zc, half=half):
            a = a_c + s * half
            z = lerp(zc - 0.030 - 0.010 * (1 - abs(s)) ** 2, zc + 0.034, t)
            return torso_pn(z, a, 0.0068 + 0.004 * t + 0.003 * math.exp(-(s / 0.12) ** 2))[0]
        sh, tr = plate(lame, 15, 5, 0.0045, AXIS, trim=0.0034)
        B.add(sh, "Steel", R("Chest"), tag="cuirass"); B.add(tr, "Steel", R("Chest"), tag="cuirass")
        B.add(rivets(lame, AXIS, [(s_, 0.45) for s_ in (-0.85, -0.45, 0.45, 0.85)], 0.0036), "Brass", R("Chest"), tag="cuirass")
    # back plate: raised spine ridge cap, central boss and hanging ring (anchor detail seen by the chase camera)
    p, nn = surf_normal(back, 0.0, 0.80, AXIS)
    B.add(ellipsoid(p + nn * 0.001, (0.020, 0.020, 0.007), 12, 4, basis(nn, Z)), "Steel", R("Chest"), tag="cuirass")
    B.add(rivet(p + nn * 0.0075, nn, 0.006), "Brass", R("Chest"), tag="cuirass")
    for sg in (1, -1):
        P = []; N = []
        for t in linspace(0.12, 0.66, 7):
            p, nn = surf_normal(back, sg * (0.30 - 0.16 * t), t, AXIS)
            P.append(p); N.append(nn)
        B.add(sweep(P, sec_rect(0.007, 0.0026, sink=0.002), normals=N, scales=[0.5, 1, 1, 1, 1, 1, 0.5]), "Steel", R("Chest"), tag="cuirass")

    # shoulder straps (front plate -> over the trapezius -> back plate) with buckles
    for sx in (1, -1):
        xs = 0.092 * sx
        P = []; N = []
        def on_plate(z, backside):
            cy, rx, ry = interp(TORSO, z)
            a = math.asin(min((abs(xs) / rx) ** (TP / 2), 0.999))
            a = (PI - a) if backside else a
            p, nn = torso_pn(z, a * sx, 0.0165)
            return p, nn
        for z in (1.385, 1.41, 1.435):
            p, nn = on_plate(z, False); P.append(p); N.append(nn)
        for y in (-0.062, -0.036, -0.008, 0.02, 0.046, 0.068):
            P.append(Vector((xs, y, torso_top_z(xs, y) + 0.0035 + 0.006 * ss(0.03, 0.068, abs(y))))); N.append(Vector((0, y * 6.0, 1)).normalized())
        for z in (1.435, 1.41, 1.385):
            p, nn = on_plate(z, True); P.append(p); N.append(nn)
        B.add(sweep(P, sec_rect(0.028, 0.0045, sink=0.006), normals=N), "Leather_Brown", R("Chest"), tag="cuirass")
        pb = P[1]; nb = N[1]
        B.add(buckle(pb + nb * 0.0045, basis(nb, X), 0.030, 0.024, 0.0026), "Brass", R("Chest"), tag="cuirass")
        # side strap under the arm + buckle
        a0, a1 = rad(57), rad(125)
        f = lambda a, sx=sx: torso_pn(1.292, a * sx, 0.0075)
        B.add(band(f, 9, 0.024, 0.004, sink=0.004, a0=a0, a1=a1, closed=False), "Leather_Brown", R("Chest"), tag="cuirass")
        p, nn = torso_pn(1.292, rad(80) * sx, 0.0115)
        B.add(buckle(p, basis(nn, Z), 0.022, 0.030, 0.0026), "Brass", R("Chest"), tag="cuirass")


# ------------------------------------------------------------------------------------------------ belts, pouches
def build_belts(B):
    n = 56
    # main belt
    B.add(band(lambda a: torso_pn(1.030, a, 0.0045), n, 0.046, 0.0062, sink=0.004), "Leather_Dark", R("Hips"), tag="belt")
    p, nn = torso_pn(1.030, 0.0, 0.0115)
    B.add(buckle(p, basis(nn, Z), 0.052, 0.062, 0.0045), "Brass", R("Hips"), tag="belt")
    p, nn = torso_pn(1.030, rad(-17), 0.0108)
    B.add(rbox(p, (0.012, 0.054, 0.006), basis(nn, Z), r=0.003, bev=0.002, k=2), "Leather_Dark", R("Hips"), tag="belt")
    rv = Part()
    for k in range(-9, 10):
        a = PI + k * rad(15)
        if abs(math.atan2(sin(a), cos(a))) < rad(28):
            continue
        p, nn = torso_pn(1.030, a, 0.0105)
        rv.add(rivet(p, nn, 0.0040))
    B.add(rv, "Brass", R("Hips"), tag="belt")
    # hanging belt end (lies flat on the gambeson skirt, right of the buckle)
    path = []; nrm = []
    for z, a, o in ((1.034, -13, 0.013), (1.018, -16, 0.0145), (0.99, -18, 0.0125), (0.955, -19.5, 0.0115), (0.925, -20.5, 0.0115), (0.908, -21, 0.0115)):
        p, nn = hem_pn(z, rad(a), o) if z < 1.02 else torso_pn(z, rad(a), o)
        path.append(p); nrm.append(nn)
    B.add(sweep(path, sec_rect(0.038, 0.005, sink=0.005), normals=nrm, scales=[1, 1, 1, 1, (1, 0.9), (1, 0.45)]), "Leather_Dark", w_hem, tag="belt")
    p, nn = hem_pn(0.915, rad(-20.8), 0.0155)
    B.add(rbox(p, (0.022, 0.024, 0.004), basis(nn, Z), r=0.004, bev=0.0015, k=2), "Brass", w_hem, tag="belt")

    # sword belt: slung lower on the left hip
    zf = lambda a: 1.032 - 0.040 * sin(a)
    B.add(band(lambda a: torso_pn(zf(a), a, 0.0105 if zf(a) > 1.0 else 0.0125), n, 0.030, 0.0052, sink=0.006), "Leather_Brown", R("Hips"), tag="belt")
    a = rad(-34)
    p, nn = torso_pn(zf(a), a, 0.0165)
    t = (torso_pn(zf(a + 0.05), a + 0.05, 0.0165)[0] - torso_pn(zf(a - 0.05), a - 0.05, 0.0165)[0]).normalized()
    B.add(buckle(p, basis(nn, nn.cross(t)), 0.036, 0.042, 0.0034), "Brass", R("Hips"), tag="belt")

    # pouches (front-left large, front-right small)
    def pouch(adeg, zc, w, h, d, tag="pouch"):
        a = rad(adeg)
        p, nn = hem_pn(zc, a, 0.0) if zc < 1.02 else torso_pn(zc, a, 0.0)
        pm, _ = torso_pn(1.03, a, 0.0)
        M = basis(nn, Z)
        c = p + nn * (0.010 + d / 2)
        out = Part()
        out.add(rbox(c, (w, h, d), M, r=0.014, bev=0.006))
        body = out
        flap = rbox(c + M @ Vector((0, h * 0.27, d * 0.5 + 0.001)), (w + 0.006, h * 0.52, 0.008), M, r=0.013, bev=0.003)
        flap.add(rbox(c + M @ Vector((0, h * 0.5 - 0.003, 0.0)), (w + 0.006, 0.010, d + 0.012), M, r=0.004, bev=0.003, k=2))
        strap = rbox(c + M @ Vector((0, h * 0.10, d * 0.5 + 0.0055)), (0.014, h * 0.62, 0.004), M, r=0.003, bev=0.0015, k=2)
        stud = rivet(c + M @ Vector((0, -h * 0.12, d * 0.5 + 0.0072)), nn, 0.0045)
        # belt loop: from the pouch top up and over the main belt
        top = c + M @ Vector((0, h * 0.5 - 0.004, -d * 0.5 + 0.004))
        pth = [top, Vector((top.x, top.y, 1.004)) + nn * 0.002]
        nr = [nn, nn]
        for z in (1.018, 1.045, 1.060):
            q, n2 = torso_pn(z, a, 0.0115 if z < 1.055 else 0.004)
            pth.append(q); nr.append(n2)
        loop = sweep(pth, sec_rect(w * 0.55, 0.0036, sink=0.004), normals=nr)
        B.add(body, "Leather_Brown", R("Hips"), tag=tag)
        B.add(flap, "Leather_Dark", R("Hips"), tag=tag)
        B.add(strap, "Leather_Brown", R("Hips"), tag=tag)
        B.add(loop, "Leather_Dark", R("Hips"), tag=tag)
        B.add(stud, "Brass", R("Hips"), tag=tag)
    pouch(33, 0.968, 0.070, 0.078, 0.034)
    pouch(-45, 0.972, 0.054, 0.062, 0.028)


# ------------------------------------------------------------------------------------------------ scabbard
def sheath_frame():
    """(mouth, d, e, nrm): mouth point, blade direction, edge direction (bone Z), flat normal (+X-ish)."""
    d = Vector(rig_spec.SHEATH_DIR).normalized()
    M = Vector(rig_spec.SHEATH_MOUTH)
    e = Vector((0, -0.9, -0.42))
    e = (e - d * e.dot(d)).normalized()
    nrm = d.cross(e).normalized()
    if nrm.x < 0:
        nrm.negate()
    return M, d, e, nrm


SCAB = [  # s along the blade, half width (edge direction), half thickness
    (0.0, 0.0335, 0.0108), (0.05, 0.0335, 0.0108), (0.10, 0.0315, 0.0104), (0.35, 0.0295, 0.0100),
    (0.60, 0.0265, 0.0096), (0.74, 0.0215, 0.0090), (0.81, 0.0165, 0.0082), (0.845, 0.0115, 0.0072), (0.862, 0.006, 0.005)]


def build_scabbard(B):
    M, d, e, nrm = sheath_frame()
    ns = 16
    sec = lambda s, grow=0.0, pw=2.3: ell(M + d * s, interp(SCAB, s)[0] + grow, interp(SCAB, s)[1] + grow, ns, e, nrm, pw)
    # leather body (starts inside the locket)
    B.add(loft([sec(s) for s in (0.03, 0.06, 0.10, 0.20, 0.35, 0.50, 0.62, 0.74, 0.79)]), "Leather_Brown", R("Sheath.L"), tag="scabbard")
    # raised seam down the outer flat + tooled bands
    P = [M + d * s + nrm * (interp(SCAB, s)[1] - 0.0005) for s in linspace(0.075, 0.70, 8)]
    B.add(sweep(P, sec_rect(0.005, 0.0022, sink=0.002), normals=[nrm] * len(P)), "Leather_Dark", R("Sheath.L"), tag="scabbard")
    for s0 in (0.33, 0.47, 0.58):
        B.add(loft([sec(s, g) for s, g in ((s0 - 0.007, -0.001), (s0 - 0.005, 0.0018), (s0 + 0.005, 0.0018), (s0 + 0.007, -0.001))]), "Leather_Dark", R("Sheath.L"), tag="scabbard")
    # brass locket with the (open) mouth: slot 0.054 x 0.0124 recessed 0.07 deep -> fits a 0.05 x 0.008 blade
    slot = lambda s: ell(M + d * s, 0.0272, 0.0062, ns, e, nrm, 3.6)
    rings = [slot(0.070), slot(0.0), sec(0.0, 0.0010), sec(0.004, 0.0032), sec(0.056, 0.0032), sec(0.064, 0.0022), sec(0.078, 0.0022), sec(0.082, 0.0)]
    B.add(loft(rings), "Brass", R("Sheath.L"), tag="scabbard")
    B.add(loft([sec(s, g) for s, g in ((0.020, 0.002), (0.022, 0.0048), (0.030, 0.0048), (0.032, 0.002))]), "Brass", R("Sheath.L"), tag="scabbard")
    # middle band
    B.add(loft([sec(s, g) for s, g in ((0.196, -0.001), (0.199, 0.003), (0.207, 0.0045), (0.215, 0.003), (0.218, -0.001))]), "Brass", R("Sheath.L"), tag="scabbard")
    # chape with finial
    B.add(loft([sec(s, g) for s, g in ((0.735, -0.001), (0.739, 0.0028), (0.75, 0.0030), (0.80, 0.0028), (0.84, 0.0026), (0.858, 0.0022), (0.866, 0.0005))]), "Brass", R("Sheath.L"), tag="scabbard")
    B.add(ellipsoid(M + d * 0.874, (0.0075, 0.0075, 0.009), 8, 5, basis(d, e)), "Brass", R("Sheath.L"), tag="scabbard")
    rv = Part()
    for s in (0.045, 0.207, 0.765, 0.82):
        for sg in (1, -1):
            rv.add(rivet(M + d * s + nrm * sg * (interp(SCAB, s)[1] + 0.0028), nrm * sg, 0.0036))
    B.add(rv, "Steel", R("Sheath.L"), tag="scabbard")

    # suspension: carrier rings on the front and back edge, straps up to the sword belt
    zf = lambda a: 1.032 - 0.040 * sin(a)
    def hanger(s, edge_sign, belt_deg):
        ring_c = M + d * s + e * edge_sign * (interp(SCAB, s)[0] + 0.0085)
        # D-ring
        pth = [ring_c + (e * edge_sign * cos(t) + d * sin(t)) * 0.009 for t in linspace(0, 2 * PI, 13)[:-1]]
        B.add(sweep(pth, sec_circle(0.0026, 6), normals=[nrm] * len(pth), closed=True), "Brass", R("Sheath.L"), tag="scabbard")
        a = rad(belt_deg)
        top, ntop = torso_pn(zf(a), a, 0.014)
        start = ring_c + e * edge_sign * 0.004
        mid = (start + top) / 2
        # keep the strap outside the hip: push the middle outwards to the skirt surface
        ha = math.atan2(mid.x, -(mid.y - 0.005))
        hs, hn = hem_pn(max(min(mid.z, 1.02), 0.93), ha, 0.009)
        if (Vector((mid.x, mid.y, 0)) - Vector((0, 0.005, 0))).length < (Vector((hs.x, hs.y, 0)) - Vector((0, 0.005, 0))).length:
            mid = Vector((hs.x, hs.y, mid.z))
        def w_strap(p, a=start.copy(), ab=top - start):      # scabbard end follows Sheath.L, belt end stays on Hips
            q = ss(0.08, 0.92, (p - a).dot(ab) / ab.length_squared)
            return {"Sheath.L": 1 - q, "Hips": q}
        pts = [start - (top - start).normalized() * 0.012, start, (start + mid) / 2, mid, (mid + top) / 2, top, top + Vector((0, 0, 0.018))]
        nr = [nrm, nrm, (nrm + hn).normalized(), hn, (hn + ntop).normalized(), ntop, ntop]
        B.add(sweep(pts, sec_rect(0.016, 0.0034, sink=0.0015), normals=nr), "Leather_Dark", w_strap, tag="scabbard")
        B.add(rivet(top + ntop * 0.003, ntop, 0.0042), "Brass", R("Hips"), tag="scabbard")
    hanger(0.026, 1, 88)
    hanger(0.207, -1, 112)


# ------------------------------------------------------------------------------------------------ build
def make_materials():
    return [bakekit.proc_material(name, kind, col, rough) for name, kind, col, rough in MATS]


def build_geometry():
    B = Builder()
    build_torso(B)
    build_head(B)
    build_arms(B)
    build_left_hand(B)
    build_right_fist(B)
    build_legs(B)
    build_cuirass(B)
    build_belts(B)
    build_scabbard(B)
    return B


FORBIDDEN = ("Weapon.R", "Phone.L", "Root")      # Sheath.L carries the scabbard (swung procedurally in the game)


def build(arm, name="PlayerMesh", verbose=False, textured=True, rebake=False):
    """Create the skinned character mesh for armature object `arm` and return the mesh object.
    textured=True: UV-unwrap and use the baked texture sets in textures/ (they are baked on first use or when the
    geometry changed; baking takes a few minutes). textured=False keeps the 8 procedural materials (fast preview)."""
    B = build_geometry()
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(p) for p in B.v], [], B.f)
    me.update()
    for m in make_materials():
        me.materials.append(m)
    me.polygons.foreach_set("material_index", B.fm)
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    bakekit.finish_mesh(obj)          # triangulate (vertex order unchanged), smooth, sharp edges

    bones = {b.name for b in arm.data.bones}
    cloth = set(rig_spec.cloth_bone_names()) if hasattr(rig_spec, "cloth_bone_names") else set()
    groups = {}
    used = set()
    for i, w in enumerate(B.w):
        items = [(k, v) for k, v in w.items() if v > 1e-4]
        items.sort(key=lambda kv: -kv[1])
        items = items[:4]
        tot = sum(v for _, v in items)
        assert tot > 0, "unweighted vertex %d" % i
        for k, v in items:
            assert k in bones and k not in FORBIDDEN and k not in cloth, "bad bone %s" % k
            if k not in groups:
                groups[k] = obj.vertex_groups.new(name=k)
            groups[k].add([i], v / tot, 'REPLACE')
    if textured:
        os.makedirs(TEX_DIR, exist_ok=True)
        slots = [[MAT_INDEX[n] for n in names] for _, names in TEX_SETS]
        cached = bakekit.uv_unwrap(obj, slots, cache=os.path.join(TEX_DIR, "char_uv.npy"))
        if rebake or not cached or not bakekit.have_textures(TEX_DIR, "char", TEX_SETS):
            print("character: baking %dpx texture sets (this takes a few minutes)..." % TEX_SIZE)
            bakekit.bake(obj, TEX_SETS, TEX_SIZE, TEX_DIR, "char")
        bakekit.apply_baked(obj, TEX_SETS, TEX_DIR, "char", "Player")
    obj.parent = arm
    mod = obj.modifiers.new("Armature", 'ARMATURE')
    mod.object = arm
    if verbose:
        tris = sum(len(p.vertices) - 2 for p in me.polygons)
        print("PlayerMesh: %d verts, %d tris" % (len(me.vertices), tris))
        for k, v in sorted(B.stats.items(), key=lambda kv: -kv[1]):
            print("   %-10s %6d tris" % (k, v))
        print("materials:", [m.name for m in me.materials])
    return obj


# ------------------------------------------------------------------------------------------------ test poses / main
def set_pose(arm, pose):
    """pose = {bone: [(world_axis, degrees), ...]} ; rotations are given in the bone's REST-oriented armature frame."""
    for pb in arm.pose.bones:
        pb.rotation_mode = 'QUATERNION'
        pb.rotation_quaternion = Quaternion((1, 0, 0, 0))
        pb.location = (0, 0, 0)
    for name, rots in pose.items():
        pb = arm.pose.bones[name]
        Rr = pb.bone.matrix_local.to_3x3()
        q = Quaternion((1, 0, 0, 0))
        for axis, deg in rots:
            q = Quaternion(Vector(axis), rad(deg)) @ q
        pb.rotation_quaternion = (Rr.inverted() @ q.to_matrix() @ Rr).to_quaternion()
    bpy.context.view_layer.update()


POSES = {
    "tpose": {},
    "armsdown": {"UpperArm.L": [(Y, 78)], "UpperArm.R": [(Y, -78)], "LowerArm.L": [(Z, -12)], "LowerArm.R": [(Z, 12)]},
    "overhead": {"UpperArm.L": [(Y, -80)], "UpperArm.R": [(Y, 80)], "Shoulder.L": [(Y, -20)], "Shoulder.R": [(Y, 20)],
                 "LowerArm.L": [(Z, -25)], "LowerArm.R": [(Z, 25)]},
    "crouch": {"Hips": [], "UpperLeg.L": [(X, -100)], "UpperLeg.R": [(X, -100)], "LowerLeg.L": [(X, 120)], "LowerLeg.R": [(X, 120)],
               "Foot.L": [(X, -20)], "Foot.R": [(X, -20)], "Spine": [(X, 20)], "Chest": [(X, 15)],
               "UpperArm.L": [(Y, 60), (Z, -30)], "UpperArm.R": [(Y, -60), (Z, 30)], "LowerArm.L": [(Z, -70)], "LowerArm.R": [(Z, 70)]},
    "run": {"UpperLeg.L": [(X, -65)], "LowerLeg.L": [(X, 75)], "UpperLeg.R": [(X, 30)], "LowerLeg.R": [(X, 40)], "Foot.R": [(X, 35)], "Toes.R": [(X, -30)],
            "Spine": [(X, 8), (Z, 20)], "Chest": [(Z, 20)], "Head": [(Z, -30)],
            "UpperArm.L": [(Y, 75), (X, -45)], "LowerArm.L": [(Z, -90)], "UpperArm.R": [(Y, -75), (X, 40)], "LowerArm.R": [(Z, 95)]},
    "swing": {"UpperLeg.L": [(X, -90)], "LowerLeg.L": [(X, 60)], "UpperArm.L": [(Y, 78)], "UpperArm.R": [(Y, -78)], "Sheath.L": [(X, 45)]},
    "guard": {"UpperArm.R": [(Y, -35), (Z, 75)], "LowerArm.R": [(Z, 110)], "Hand.R": [(Z, 15)],
              "UpperArm.L": [(Y, 70), (Z, -20)], "LowerArm.L": [(Z, -40)], "Spine": [(Z, -25)], "Chest": [(Z, -15)], "Head": [(Z, 35)]},
}


def _main():
    import render_util
    bpy.ops.wm.read_factory_settings(use_empty=True)
    arm = rig_spec.build_armature()
    obj = build(arm, verbose=True, textured="--notex" not in sys.argv, rebake="--rebake" in sys.argv)
    rdir = os.path.join(_HERE, "renders", "char")
    os.makedirs(rdir, exist_ok=True)
    os.makedirs(os.path.join(_HERE, "out_char"), exist_ok=True)
    sc = bpy.context.scene
    sc.view_settings.exposure = 1.3
    which = [a for a in sys.argv[sys.argv.index("--") + 1:] if not a.startswith("--")] if "--" in sys.argv else None
    which = which or None
    if which != ["none"]:
        for pname, pose in POSES.items():
            if which and pname not in which:
                continue
            set_pose(arm, pose)
            views = ("front", "back", "left", "right", "top", "below", "iso") if pname == "tpose" else ("front", "back", "left", "below")
            render_util.render_views(os.path.join(rdir, pname), target=(0, 0, 0.93), dist=2.75, views=views, samples=12)
    set_pose(arm, {})
    sc.view_settings.exposure = 0.0
    render_util.cleanup_preview()
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(_HERE, "player_mesh.blend"))
    bpy.ops.object.select_all(action='DESELECT')
    arm.select_set(True); obj.select_set(True)
    bpy.ops.export_scene.gltf(filepath=os.path.join(_HERE, "out_char", "player_static.glb"), export_format='GLB',
                              export_apply=False, export_yup=True, use_selection=True,
                              export_image_format='AUTO', export_tangents=True)
    tris = sum(len(p.vertices) - 2 for p in obj.data.polygons)
    print("TRIANGLES:", tris)
    print("MATERIALS:", [m.name for m in obj.data.materials])


if __name__ == "__main__":
    _main()
