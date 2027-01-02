"""Player animations for the parkour + sword game (Blender 5.x, headless bpy).

    import animations
    animations.build_all(arm)           # arm = rig_spec.build_armature(); creates all actions + one NLA track per clip
    bpy.ops.export_scene.gltf(filepath=..., **animations.export_settings())
    animations.CLIPS                    # name -> dict(duration=seconds, loop=bool, frames=int, ...)

All clips: 30 fps, frame 0 start, no root motion (Root is never keyed; Sheath.L and the cloth chains are never keyed).
Every other bone is keyed on EVERY frame (poses are solved per frame by a small FK/IK solver in this file and baked).

Authoring coordinates ("LFU"): (left, forward, up) in metres relative to the armature origin, i.e. Blender (x, -y, z).
Angles in degrees: pitch + = nose down / lean forward, yaw + = turn to the character's left, roll + = top leans left.
"""
import bpy, math, os, sys
import numpy as np
from mathutils import Vector, Quaternion, Matrix

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import rig_spec

FPS = 30

# --------------------------------------------------------------------------------------------------------------------
# Clip table.  (name, frames, loop, sword_in_hand, extra-info)
# --------------------------------------------------------------------------------------------------------------------
_DEFS = []
CLIPS = {}
_FUNCS = {}


def _clip(name, frames, loop, sword=False, **info):
    """Decorator registering a clip. The function returns either fn(frame)->pose or a KeyClip."""
    def deco(fn):
        _DEFS.append(name)
        d = dict(duration=round(frames / FPS, 4), loop=loop, frames=frames, sword=sword)
        d.update(info)
        CLIPS[name] = d
        _FUNCS[name] = fn
        return fn
    return deco


# --------------------------------------------------------------------------------------------------------------------
# Math helpers
# --------------------------------------------------------------------------------------------------------------------
def rx(d): return Quaternion((1, 0, 0), math.radians(d))
def ry(d): return Quaternion((0, 1, 0), math.radians(d))
def rz(d): return Quaternion((0, 0, 1), math.radians(d))


def eul(v):
    """(pitch, yaw, roll) degrees -> quaternion in armature axes."""
    return rz(v[1]) @ rx(v[0]) @ ry(v[2])


def V(p): return Vector((p[0], -p[1], p[2]))          # LFU -> Blender
def Vi(v): return (v[0], -v[1], v[2])                 # Blender -> LFU
def clamp(x, a, b): return a if x < a else b if x > b else x
def smooth(x): x = clamp(x, 0.0, 1.0); return x * x * (3 - 2 * x)


def qcols(x, y, z):
    return Matrix((x, y, z)).transposed().to_quaternion()


class Xf:
    """Rigid transform p -> q@p + t."""
    __slots__ = ("q", "t")

    def __init__(self, q, t): self.q = q; self.t = t
    def ap(self, p): return self.q @ p + self.t
    def inv_ap(self, p): return self.q.inverted() @ (p - self.t)
    def child(self, D, h): return Xf(self.q @ D, self.q @ (h - D @ h) + self.t)


class Dual(tuple):
    """Limb target given in both spaces: (world_value, local_value, local_weight)."""
    pass


class Track:
    """Cubic Hermite (Catmull-Rom tangents, per-key tangent scale) through (t, value[, tan]) keys; optional period."""

    def __init__(self, keys, period=None, ends=(0.0, 0.0)):
        keys = sorted(keys, key=lambda k: k[0])
        self.t = np.array([k[0] for k in keys], float)
        self.v = np.array([np.atleast_1d(np.array(k[1], float)) for k in keys])
        tan = np.array([k[2] if len(k) > 2 else 1.0 for k in keys], float)
        self.period = period
        n = len(keys)
        m = np.zeros_like(self.v)
        if n > 1:
            for i in range(n):
                if period:
                    ip, ix = (i - 1) % n, (i + 1) % n
                    tp = self.t[ip] - (period if i == 0 else 0)
                    tn = self.t[ix] + (period if i == n - 1 else 0)
                    m[i] = (self.v[ix] - self.v[ip]) / (tn - tp)
                elif i == 0:
                    m[i] = ends[0] * (self.v[1] - self.v[0]) / (self.t[1] - self.t[0])
                elif i == n - 1:
                    m[i] = ends[1] * (self.v[-1] - self.v[-2]) / (self.t[-1] - self.t[-2])
                else:
                    m[i] = (self.v[i + 1] - self.v[i - 1]) / (self.t[i + 1] - self.t[i - 1])
            m *= tan[:, None]
        self.m = m

    def __call__(self, t):
        n = len(self.t)
        if n == 1:
            return self.v[0]
        if self.period:
            P = self.period
            t = (t - self.t[0]) % P + self.t[0]
            i0 = int(np.searchsorted(self.t, t, side='right') - 1)
            i1 = (i0 + 1) % n
            t0 = self.t[i0]; t1 = self.t[i1] + (P if i1 == 0 else 0)
        else:
            if t <= self.t[0]: return self.v[0]
            if t >= self.t[-1]: return self.v[-1]
            i0 = int(np.searchsorted(self.t, t, side='right') - 1); i1 = i0 + 1
            t0 = self.t[i0]; t1 = self.t[i1]
        dt = t1 - t0; u = (t - t0) / dt; u2 = u * u; u3 = u2 * u
        return ((2 * u3 - 3 * u2 + 1) * self.v[i0] + (u3 - 2 * u2 + u) * dt * self.m[i0]
                + (-2 * u3 + 3 * u2) * self.v[i1] + (u3 - u2) * dt * self.m[i1])


def pcurve(ph, pts):
    """Periodic curve over phase 0..1 through (phase, value[, tan]) points."""
    key = id(pts)
    tr = pcurve._c.get(key)
    if tr is None:
        tr = pcurve._c[key] = Track(pts, period=1.0)
    v = tr(ph % 1.0)
    return float(v[0]) if len(v) == 1 else v
pcurve._c = {}

# --------------------------------------------------------------------------------------------------------------------
# Rig constants (from rig_spec)
# --------------------------------------------------------------------------------------------------------------------
_TBL = rig_spec.bone_table()
HEAD = {n: Vector(v[1]) for n, v in _TBL.items()}
NO_KEY = {"Root", "Sheath.L", "Phone.L"} | set(rig_spec.cloth_bone_names() if hasattr(rig_spec, "cloth_bone_names") else [])
KEYED = [n for n in _TBL if n not in NO_KEY]
L_UL = (HEAD["LowerLeg.L"] - HEAD["UpperLeg.L"]).length      # 0.44
L_LL = (HEAD["Foot.L"] - HEAD["LowerLeg.L"]).length          # 0.43
L_UA = (HEAD["LowerArm.L"] - HEAD["UpperArm.L"]).length      # 0.28
L_LA = (HEAD["Hand.L"] - HEAD["LowerArm.L"]).length          # 0.26
ANK_H = HEAD["Foot.L"].z                                     # 0.09
GRIP_OFF = HEAD["Weapon.R"] - HEAD["Hand.R"]                 # wrist -> grip centre (rest, Blender axes)
PHONE_OFF = HEAD.get("Phone.L", Vector((0.775, 0, 1.415))) - HEAD["Hand.L"]
BALL = Vector((0, -0.14, -0.07))                             # ankle -> toe bone head
SOLE_BALL = Vector((0, -0.15, -ANK_H))
SOLE_HEEL = Vector((0, 0.05, -ANK_H))
BLADE_LEN = 0.95
if hasattr(rig_spec, "SHEATH_DIR"):
    _sd = Vector(rig_spec.SHEATH_DIR).normalized()
else:
    _sd = Vector((0.05, 0.42, -0.9)).normalized()
SHEATH_HEAD = HEAD.get("Sheath.L", Vector((0.18, -0.02, 1.06)))

# Default / neutral pose parameters. Everything is a tuple so it can be interpolated.
BASE = dict(
    g_rot=(0, 0, 0), g_piv=(0, 0, 1.0), g_pos=(0, 0, 0), floor=(0,),
    hips=(0, 0, 0), hips_rot=(0, 0, 0), spine=(0, 0, 0), chest=(0, 0, 0), neck=(0, 0, 0), head=(0, 0, 0),
    lsh=(0, 0), rsh=(0, 0), sword=(0,),
    lhand=(0.27, 0.04, 0.95), lhand_sp=(1,), lelbow=(0.5, -1, -0.3), lhand_rot=(0, 0, 0),
    rhand=(-0.27, 0.04, 0.95), rhand_sp=(1,), relbow=(-0.5, -1, -0.3), rhand_rot=(0, 0, 0),
    rblade=(-0.1, 0.87, -0.48), redge=(0, 0, 1), redge_w=(0,),
    rflip=(0,),      # degrees the sword is spun in the right fist (tip passes in front of the fingers); 180 = reverse grip, blade = -rblade
    lpalm=(0, -1, 0), lthumb=(0, 0, 1), labs=(0,),
    lhab=(0,), lfing=(0, 1, 0), lhn=(0, 0, -1), rhab=(0,), rfing=(0, 1, 0), rhn=(0, 0, -1),
    lfoot=(0.10, 0, 0), lfoot_sp=(0,), lfoot_rot=(0, 0, 0), lknee=(0.12, 1, 0.15), ltoe=(0,),
    rfoot=(-0.10, 0, 0), rfoot_sp=(0,), rfoot_rot=(0, 0, 0), rknee=(-0.12, 1, 0.15), rtoe=(0,),
)
# spatial params: name -> (parent bone, space-weight param, kind)
SPATIAL = dict(
    lfoot=("Hips", "lfoot_sp", "p"), rfoot=("Hips", "rfoot_sp", "p"),
    lknee=("Hips", "lfoot_sp", "d"), rknee=("Hips", "rfoot_sp", "d"),
    lhand=("Chest", "lhand_sp", "p"), rhand=("Chest", "rhand_sp", "p"),
    lelbow=("Chest", "lhand_sp", "d"), relbow=("Chest", "rhand_sp", "d"),
    rblade=("Chest", "rhand_sp", "d"), redge=("Chest", "rhand_sp", "d"),
    lpalm=("Chest", "lhand_sp", "d"), lthumb=("Chest", "lhand_sp", "d"),
)
BODY = ("g_rot", "g_piv", "g_pos", "hips", "hips_rot", "spine", "chest")


def P(base=None, **kw):
    """Pose = copy of base (default BASE) with overrides; scalars become 1-tuples."""
    d = dict(BASE if base is None else base)
    for k, v in kw.items():
        if k not in BASE:
            raise KeyError(k)
        d[k] = (v,) if isinstance(v, (int, float)) else (v if isinstance(v, Dual) else tuple(v))
    return d


def mirror(p):
    """Left/right mirrored pose (only meaningful for sword=0 poses)."""
    out = dict(p)
    def mx(v):
        if isinstance(v, Dual): return Dual((mx(v[0]), mx(v[1]), v[2]))
        return (-v[0],) + tuple(v[1:])
    def me(v): return (v[0], -v[1], -v[2])
    for k in ("g_rot", "hips_rot", "spine", "chest", "neck", "head"):
        out[k] = me(p[k])
    for k in ("g_piv", "g_pos", "hips"):
        out[k] = mx(p[k])
    for a, b in (("l", "r"), ("r", "l")):
        for nm in ("hand", "elbow", "foot", "knee"):
            out[a + nm] = mx(p[b + nm])
        out[a + "foot_rot"] = me(p[b + "foot_rot"])
        for nm in ("hand_sp", "hand_rot", "foot_sp", "toe", "sh", "hab"):
            out[a + nm] = p[b + nm]
        for nm in ("fing", "hn"):
            out[a + nm] = mx(p[b + nm])
    return out


# --------------------------------------------------------------------------------------------------------------------
# Solver: pose dict -> per-bone delta rotations (relative to parent, expressed in armature rest axes)
# --------------------------------------------------------------------------------------------------------------------
def _body(Pp):
    gq = eul(Pp["g_rot"]); c = V(Pp["g_piv"])
    G = Xf(gq, c - gq @ c + V(Pp["g_pos"]))
    hq = eul(Pp["hips_rot"]); hh = HEAD["Hips"]
    q = gq @ hq
    A = {"Hips": Xf(q, G.ap(hh + V(Pp["hips"])) - q @ hh)}
    D = {"Hips": q}
    for b, par in (("Spine", "Hips"), ("Chest", "Spine")):
        d = eul(Pp[b.lower()]); D[b] = d; A[b] = A[par].child(d, HEAD[b])
    return G, gq, A, D


def _two_bone(S, W, pole, L1, L2, soft=0.03):
    d = W - S
    dist = d.length
    tot = L1 + L2
    ratio = dist / tot
    maxr = tot * 0.9995
    da = maxr * (1 - soft)
    if dist > da:
        dc = da + (maxr - da) * (1 - math.exp(-(dist - da) / (maxr - da)))
    else:
        dc = max(dist, abs(L1 - L2) + 0.03)
    dirn = d / dist if dist > 1e-6 else Vector((0, 0, -1))
    Wc = S + dirn * dc
    perp = pole - dirn * pole.dot(dirn)
    if perp.length < 1e-4:
        perp = dirn.orthogonal()
    perp.normalize()
    a = (L1 * L1 - L2 * L2 + dc * dc) / (2 * dc)
    h = math.sqrt(max(L1 * L1 - a * a, 0.0))
    E = S + dirn * a + perp * h
    s = perp.cross(dirn)
    d1 = (E - S).normalized(); d2 = (Wc - E).normalized()
    return E, Wc, d1, d2, s, ratio


def _sword_hand(Rl, f, b, edge, ew):
    bias = Rl @ Vector((0, 1, 0))
    fb = f + 0.12 * bias
    if ew > 0:
        fb = fb * (1 - ew) + edge * ew
    hh = fb - b * fb.dot(b)
    if hh.length < 1e-5:
        hh = bias - b * bias.dot(b)
    hh.normalize()
    phi = math.degrees(f.angle(b))
    total = 90.0 - phi
    dg = clamp(0.55 * total, -12.0, 50.0)
    r = math.radians(dg)
    h = math.sin(r) * b + math.cos(r) * hh
    n = h.cross(b).normalized()
    Rh = qcols(-h, n.cross(-h), n)
    return Rh, dg, math.degrees(f.angle(h))


def _seg_dist(p1, q1, p2, q2):
    """Min distance between segments p1q1 and p2q2."""
    d1 = q1 - p1; d2 = q2 - p2; r = p1 - p2
    a = d1.dot(d1); e = d2.dot(d2); f = d2.dot(r)
    if a <= 1e-9 and e <= 1e-9: return r.length
    if a <= 1e-9:
        s = 0.0; t = clamp(f / e, 0, 1)
    else:
        c = d1.dot(r)
        if e <= 1e-9:
            t = 0.0; s = clamp(-c / a, 0, 1)
        else:
            b = d1.dot(d2); den = a * e - b * b
            s = clamp((b * f - c * e) / den, 0, 1) if den > 1e-9 else 0.0
            t = (b * s + f) / e
            if t < 0: t = 0.0; s = clamp(-c / a, 0, 1)
            elif t > 1: t = 1.0; s = clamp((b - c) / a, 0, 1)
    return ((p1 + d1 * s) - (p2 + d2 * t)).length


def solve(Pp, st=None):
    """Returns dict(D={bone: quat}, loc=Vector hips offset, pts={...}, diag={...})."""
    if st is None:
        st = {}
    G, gq, A, D = _body(Pp)
    for b, par in (("Neck", "Chest"), ("Head", "Neck")):
        d = eul(Pp[b.lower()]); D[b] = d; A[b] = A[par].child(d, HEAD[b])
    pts = {}; diag = {}

    def spw(nm):
        v = Pp[nm]
        if isinstance(v, Dual): return v[2]
        return clamp(Pp[SPATIAL[nm][1]][0], 0.0, 1.0)

    def rp(nm, floor0=False):
        v = Pp[nm]; par = SPATIAL[nm][0]
        if isinstance(v, Dual):
            w_, l_, s = v
        else:
            w_ = l_ = v; s = spw(nm)
        if floor0 and w_[2] < 0 and not Pp.get("nofloor"):
            w_ = (w_[0], w_[1], 0.0)
        if s <= 0: return G.ap(V(w_))
        if s >= 1: return A[par].ap(V(l_))
        return G.ap(V(w_)).lerp(A[par].ap(V(l_)), s)

    def rd(nm):
        v = Pp[nm]; par = SPATIAL[nm][0]
        if isinstance(v, Dual):
            w_, l_, s = v
        else:
            w_ = l_ = v; s = spw(nm)
        a = gq @ V(w_); b = A[par].q @ V(l_)
        r = a if s <= 0 else b if s >= 1 else a.lerp(b, s)
        if r.length < 1e-6: r = b if b.length > 1e-6 else Vector((0, -1, 0))
        return r.normalized()

    # ---- legs
    for sd in ("l", "r"):
        B = ".L" if sd == "l" else ".R"
        w = spw(sd + "foot")
        sole = rp(sd + "foot", floor0=True)
        fq = gq.slerp(A["Hips"].q, w)
        er = Pp[sd + "foot_rot"]
        Rf = fq @ eul(er)
        ank = sole + fq @ Vector((0, 0, ANK_H))
        if w < 1:
            off = SOLE_BALL if er[0] > 0 else SOLE_HEEL
            ank = ank + (fq @ (rz(er[1]) @ off) - Rf @ off) * (1 - w)
        H = A["Hips"].ap(HEAD["UpperLeg" + B])
        E, Wc, d1, d2, s, ratio = _two_bone(H, ank, rd(sd + "knee"), L_UL, L_LL)
        Ru = qcols(s, (-d1).cross(s), -d1); Rl = qcols(s, (-d2).cross(s), -d2)
        D["UpperLeg" + B] = A["Hips"].q.inverted() @ Ru
        D["LowerLeg" + B] = Ru.inverted() @ Rl
        D["Foot" + B] = Rl.inverted() @ Rf
        ball = Wc + Rf @ BALL
        fw = Rf @ Vector((0, -1, 0))
        pg = math.degrees(math.asin(clamp(-fw.z, -1, 1)))
        surf = Pp.get("surf_" + sd, -9.0 if Pp.get("nofloor") else 0.0)
        beta = pg - math.degrees(math.asin(clamp((ball.z - surf - 0.02) / 0.08, -1, 1)))
        beta = max(clamp(beta, 0, 70), clamp(0.35 * (pg - 10), 0, 22)) + Pp[sd + "toe"][0]     # relaxed toes keep some bend
        D["Toes" + B] = rx(-beta)
        Rt = Rf @ rx(-beta)
        pts[sd + "hip"] = H; pts[sd + "knee"] = E; pts[sd + "ank"] = Wc
        pts[sd + "heel"] = Wc + Rf @ SOLE_HEEL; pts[sd + "ball"] = Wc + Rf @ Vector((0, -0.14, -ANK_H))
        pts[sd + "tip"] = ball + Rt @ Vector((0, -0.09, -0.02))
        diag[sd + "leg"] = ratio
        diag[sd + "kneebend"] = math.degrees(d1.angle(d2))

    # ---- arms
    sword = Pp["sword"][0] >= 0.5
    for sd, sg in (("l", 1), ("r", -1)):
        B = ".L" if sd == "l" else ".R"
        tgt = rp(sd + "hand")
        pole = rd(sd + "elbow")
        S0 = A["Chest"].ap(HEAD["UpperArm" + B])
        v = A["Chest"].q.inverted() @ (tgt - S0)
        el = math.degrees(math.atan2(v.z, math.hypot(v.x, v.y)))
        az = math.degrees(math.atan2(-v.y, sg * v.x))
        if az < -120: az = -120 - (az + 120) * 2      # arm behind the back: fade instead of flipping
        up = clamp(0.35 * (el + 15), 0, 28) + Pp[sd + "sh"][0]
        fwd = clamp(0.18 * az, -10, 14) * max(math.cos(math.radians(el)), 0) + Pp[sd + "sh"][1]
        Dsh = ry(-sg * up) @ rz(-sg * fwd)
        D["Shoulder" + B] = Dsh
        Ash = A["Chest"].child(Dsh, HEAD["Shoulder" + B])
        S = Ash.ap(HEAD["UpperArm" + B])
        if sd == "r" and sword:
            b = rd("rblade"); edge = rd("redge"); ew = clamp(Pp["redge_w"][0], 0, 1)
            W = tgt
            for _ in range(6):
                E, Wc, d1, d2, s, ratio = _two_bone(S, W, pole, L_UA, L_LA)
                Rl = qcols(-d2, s.cross(-d2), s)
                Rh, dg, wr = _sword_hand(Rl, d2, b, edge, ew)
                W = tgt - Rh @ GRIP_OFF
            Ru = qcols(-d1, s.cross(-d1), s)
            fl_ = Pp["rflip"][0]
            D["Weapon.R"] = rz(-dg - fl_)
            if fl_: b = Rh @ rz(-dg - fl_) @ Vector((0, -1, 0))
            grip = Wc + Rh @ GRIP_OFF
            pts["grip"] = grip; pts["blade"] = b; pts["tip_s"] = grip + b * BLADE_LEN
            diag["wrist"] = wr; diag["tilt"] = dg
        else:
            la = clamp(Pp["labs"][0], 0, 1) if sd == "l" else 0.0
            Rabs = None
            if la > 0:      # absolute hand orientation: `lhand` is then the Phone.L socket position
                n_ = rd("lpalm"); t_ = rd("lthumb"); t_ = (t_ - n_ * t_.dot(n_)).normalized()
                Rabs = qcols(t_.cross(n_), -t_, -n_)
                tgt = tgt - (Rabs @ PHONE_OFF) * la
            E, Wc, d1, d2, s, ratio = _two_bone(S, tgt, pole, L_UA, L_LA)
            hr = Pp[sd + "hand_rot"]

            def hand_base():
                q = Rl @ rx(hr[0]) @ ry(sg * hr[1]) @ rz(sg * hr[2])
                h = clamp(Pp[sd + "hab"][0], 0, 1)
                if h > 0:
                    fx = V(Pp[sd + "fing"]).normalized(); nz = V(Pp[sd + "hn"]); nz = -(nz - fx * nz.dot(fx)).normalized()
                    ax = fx * sg
                    q = q.slerp(qcols(ax, nz.cross(ax), nz), h)
                return q
            if sd == "l":
                Ru = qcols(d1, (-s).cross(d1), -s); Rl = qcols(d2, (-s).cross(d2), -s)
                if Rabs is not None:
                    Rh = hand_base().slerp(Rabs, la)
                    pts["phone"] = Wc + Rh @ PHONE_OFF; diag["phone_q"] = Rh.copy(); diag["head_xf"] = A["Head"]
            else:
                Ru = qcols(-d1, s.cross(-d1), s); Rl = qcols(-d2, s.cross(-d2), s)
            if Rabs is None:
                Rh = hand_base()
            if sd == "r":
                D["Weapon.R"] = Quaternion()
        Drel = Rl.inverted() @ Rh
        tw = 2 * math.atan2(Drel.x, Drel.w)
        # representative centred on the anatomical neutral (-90 deg): range (-270, 90]
        while tw > 0.5 * math.pi: tw -= 2 * math.pi
        while tw <= -1.5 * math.pi: tw += 2 * math.pi
        Rl2 = Rl @ rx(math.degrees(0.5 * tw))
        D["UpperArm" + B] = Ash.q.inverted() @ Ru
        D["LowerArm" + B] = Ru.inverted() @ Rl2
        D["Hand" + B] = Rl2.inverted() @ Rh
        pts[sd + "sho"] = S; pts[sd + "elb"] = E; pts[sd + "wri"] = Wc
        pts[sd + "hnd"] = Wc + Rh @ Vector((sg * 0.07, 0, 0))
        diag[sd + "arm"] = ratio; diag[sd + "twist"] = math.degrees(tw)

    pts["hips"] = A["Hips"].ap(HEAD["Hips"]); pts["spine"] = A["Spine"].ap(HEAD["Spine"])
    pts["chest"] = A["Chest"].ap(Vector((0, 0, 1.36))); pts["neck"] = A["Chest"].ap(Vector((0, 0, 1.46)))
    pts["head"] = A["Head"].ap(Vector((0, -0.01, 1.70)))
    pts["sheath_a"] = A["Hips"].ap(SHEATH_HEAD - _sd * 0.13); pts["sheath_b"] = A["Hips"].ap(SHEATH_HEAD + _sd * 0.12)
    loc = A["Hips"].ap(HEAD["Hips"]) - HEAD["Hips"]
    diag["hq"] = A["Head"].q.copy()

    # ---- optional "rest on the floor": translate the whole figure so its lowest point touches z=0
    fl = Pp["floor"][0]
    sph = [("head", 0.11), ("chest", 0.14), ("hips", 0.13), ("lsho", 0.06), ("rsho", 0.06), ("lelb", 0.045),
           ("relb", 0.045), ("lhnd", 0.04), ("rhnd", 0.04), ("lknee", 0.06), ("rknee", 0.06), ("lheel", 0.0),
           ("rheel", 0.0), ("lball", 0.0), ("rball", 0.0), ("ltip", 0.0), ("rtip", 0.0), ("lwri", 0.035), ("rwri", 0.035)]
    minz = min(pts[n].z - r for n, r in sph)
    if fl > 0:
        dz = -minz * clamp(fl, 0, 1)
        loc = loc + Vector((0, 0, dz))
        for k in pts:
            if k != "blade":
                pts[k] = pts[k] + Vector((0, 0, dz))
        minz += dz
    diag["minz"] = minz
    return dict(D=D, loc=loc, pts=pts, diag=diag)


# --------------------------------------------------------------------------------------------------------------------
# Keyframe clip: sparse pose keys -> per-frame poses (splines; limb targets tracked in both world and parent space)
# --------------------------------------------------------------------------------------------------------------------
class KeyClip:
    def __init__(self, n, loop=False, ends=(0.0, 0.0)):
        self.n = n; self.loop = loop; self.ends = ends; self.keys = []; self.post = None

    def key(self, f, pose=None, tan=1.0, **kw):
        """Key the given params at frame f. `pose` may be a full pose dict; kw are sparse overrides."""
        d = {}
        if pose is not None:
            d.update(pose)
        for k, v in kw.items():
            if k not in BASE:
                raise KeyError(k)
            d[k] = (v,) if isinstance(v, (int, float)) else tuple(v)
        self.keys.append((float(f), d, tan))
        return self

    def build(self):
        per = self.n if self.loop else None
        names = set()
        for _, p, _ in self.keys:
            names.update(p.keys())
        tr = {}
        for nm in names:
            if nm in SPATIAL:
                continue
            tr[nm] = Track(_dedup([(f, p[nm], tan) for f, p, tan in self.keys if nm in p]), period=per, ends=self.ends)
        cache = {}

        def body_at(f):
            if f not in cache:
                cache[f] = _body({nm: (tuple(tr[nm](f)) if nm in tr else BASE[nm]) for nm in BODY})
            return cache[f]
        wt, lt = {}, {}
        for nm, (par, spn, kind) in SPATIAL.items():
            lw, ll = [], []
            for f, p, tan in self.keys:
                if nm not in p:
                    continue
                s = float(tr[spn](f)[0]) if spn in tr else BASE[spn][0]
                G, gq, A, _ = body_at(f)
                v = V(p[nm])
                if kind == "p":
                    if s >= 0.5: l = v; w = G.inv_ap(A[par].ap(v))
                    else: w = v; l = A[par].inv_ap(G.ap(v))
                else:
                    if s >= 0.5: l = v; w = gq.inverted() @ (A[par].q @ v)
                    else: w = v; l = A[par].q.inverted() @ (gq @ v)
                lw.append((f, Vi(w), tan)); ll.append((f, Vi(l), tan))
            if lw:
                wt[nm] = Track(_dedup(lw), period=per, ends=self.ends); lt[nm] = Track(_dedup(ll), period=per, ends=self.ends)

        def sample(f):
            Pp = dict(BASE)
            for nm, t in tr.items():
                Pp[nm] = tuple(float(x) for x in t(f))
            for nm in wt:
                s = clamp(Pp[SPATIAL[nm][1]][0], 0.0, 1.0)
                Pp[nm] = Dual((tuple(wt[nm](f)), tuple(lt[nm](f)), s))
            if self.post:
                Pp = self.post(f, Pp) or Pp
            return Pp
        return sample


def _dedup(lst):
    """Keys at the same frame: the later one wins."""
    d = {}
    for k in lst:
        d[k[0]] = k
    return list(d.values())


_SAMPLES = {}


def sample_clip(name):
    """Solved frames 0..N of a clip (cached)."""
    if name in _SAMPLES:
        return _SAMPLES[name]
    info = CLIPS[name]; n = info["frames"]
    fn = _FUNCS[name]()
    if isinstance(fn, KeyClip):
        fn = fn.build()
    st = {}; out = []
    for f in range(n + 1):
        ff = 0 if (info["loop"] and f == n) else f
        out.append(solve(fn(ff), st))
    if info["loop"]:
        out[n] = dict(out[0], D=dict(out[0]["D"]))
    _SAMPLES[name] = out
    return out


def pose_of(name, frame):
    """Pose dict of a clip at a frame (plain values resolved to world/local according to their weights)."""
    info = CLIPS[name]
    fn = _FUNCS[name]()
    if isinstance(fn, KeyClip):
        fn = fn.build()
    p = fn(frame % info["frames"] if info["loop"] else frame)
    out = dict(p)
    for nm in SPATIAL:
        v = p[nm]
        if isinstance(v, Dual):
            out[nm] = v[1] if v[2] >= 0.5 else v[0]
            out[SPATIAL[nm][1]] = (1.0,) if v[2] >= 0.5 else (0.0,)
    return out


# --------------------------------------------------------------------------------------------------------------------
# Authoring helpers
# --------------------------------------------------------------------------------------------------------------------
def arm_fk(sg, swing, out, bend, inw=10.0):
    """Wrist position (chest space, LFU) for an arm hanging from the shoulder: upper arm swung forward `swing` deg and
    abducted `out` deg, elbow bent `bend` deg (forearm goes forward/up), forearm angled `inw` deg toward the midline."""
    sw = math.radians(swing); o = math.radians(out); fb = math.radians(swing + bend); oi = math.radians(out - inw * min(bend / 60.0, 1.5))
    S = Vector((0.17 * sg, 0, 1.44))
    du = Vector((sg * math.sin(o), math.sin(sw) * math.cos(o), -math.cos(sw) * math.cos(o)))
    df = Vector((sg * math.sin(oi), math.sin(fb) * math.cos(oi), -math.cos(fb) * math.cos(oi)))
    w = S + du * L_UA + df * L_LA
    return (w.x, w.y, w.z)


def arm_pole(sg, swing, out, bend, inw=10.0):
    """Elbow pole that matches arm_fk exactly (elbow minus the shoulder-wrist midpoint)."""
    sw = math.radians(swing); o = math.radians(out)
    e = Vector((sg * math.sin(o), math.sin(sw) * math.cos(o), -math.cos(sw) * math.cos(o))) * L_UA
    w = Vector(arm_fk(sg, swing, out, bend, inw)) - Vector((0.17 * sg, 0, 1.44))
    v = (e - w * 0.5).normalized()
    return (v.x, v.y, v.z)


def plant(Pp, nm, pt, w):
    """Pull a limb target (lhand/rhand = wrist, lfoot/rfoot = sole) to a point given in armature space (LFU), weight w."""
    if w <= 0: return
    par = SPATIAL[nm][0]
    G, gq, A, _ = _body(Pp)
    v = Pp[nm]
    wv, lv, s = v if isinstance(v, Dual) else (v, v, clamp(Pp[SPATIAL[nm][1]][0], 0.0, 1.0))
    cur = G.ap(V(wv)).lerp(A[par].ap(V(lv)), s).lerp(V(pt), clamp(w, 0, 1))
    Pp[nm] = Dual((Vi(G.inv_ap(cur)), Vi(A[par].inv_ap(cur)), s)); Pp["nofloor"] = 1


def window(f, a, b, c, d):
    """0 before a, smooth rise to 1 at b, 1 until c, smooth fall to 0 at d."""
    return smooth((f - a) / (b - a)) * (1 - smooth((f - c) / (d - c)))


def vault_root(info, f):
    """Root offset (forward from the obstacle's near edge, up) the game applies at frame f: the quadratic Bezier of player.gd
    (ground -> ctrl above the top -> 0.12 m above the top, 0.45 m past the far edge)."""
    o = info["obstacle"]; t = clamp(f / info["frames"], 0, 1); d = o["depth"]
    x0 = -(0.55 + 0.11 * o["speed"])
    return (2 * t * (1 - t) * d * 0.5 + (1 - t) ** 2 * x0 + t * t * (d + 0.45),
            2 * t * (1 - t) * (o["top"] + o["ctrl"]) + t * t * (o["top"] + 0.12))


def obstacle_at(info, f):
    """(near edge fwd, far edge fwd, top height) of the reference obstacle in root space at frame f, or None."""
    if "obstacle" not in info: return None
    x, y = vault_root(info, f); o = info["obstacle"]
    return (-x, o["depth"] - x, o["top"] - y)


def obstacle_clearance(name):
    """Per frame: smallest gap between legs/hips and the reference obstacle top (None where nothing is above it)."""
    info = CLIPS[name]; out = []
    segs = [("hips", "hips", 0.12)]
    for s in "lr":
        segs += [(s + "hip", s + "knee", 0.07), (s + "knee", s + "ank", 0.05), (s + "heel", s + "ball", 0.0), (s + "ball", s + "tip", 0.0)]
    for f, sol in enumerate(sample_clip(name)):
        a, b, t = obstacle_at(info, f); best = None
        for n1, n2, r in segs:
            for i in range(9):
                q = sol["pts"][n1].lerp(sol["pts"][n2], i / 8.0)
                if a <= -q.y <= b:
                    g = q.z - r - t
                    if best is None or g < best[0]: best = (round(g, 3), n1)
        out.append(best)
    return out


def _legs(ph, c):
    """Cyclic leg targets. ph=0: LEFT heel strike in front; ph=0.5: RIGHT heel strike."""
    out = {}
    st = c["stance"]
    for sd, sg, off in (("l", 1, 0.0), ("r", -1, 0.5)):
        p = (ph + off) % 1.0
        ff, fb = c["f_front"], c["f_back"]
        if p < st:
            f = ff + (fb - ff) * (p / st); lift = 0.0
        else:
            v = (p - st) / (1 - st)
            vel = (fb - ff) / st * (1 - st)
            m0 = vel * c.get("k_off", 0.6); m1 = vel * c.get("k_land", 0.8)
            v2 = v * v; v3 = v2 * v
            f = (2 * v3 - 3 * v2 + 1) * fb + (v3 - 2 * v2 + v) * m0 + (-2 * v3 + 3 * v2) * ff + (v3 - v2) * m1
            lift = c["lift"] * math.sin(math.pi * v ** c.get("lift_pow", 1.0)) ** 2
        out[sd + "foot"] = (sg * c["width"], f, lift)
        out[sd + "foot_rot"] = (pcurve(p, c["pitch"]), sg * c.get("toe_out", 6.0), 0.0)
        out[sd + "knee"] = (sg * c.get("knee_out", 0.10), 1.0, 0.15)
    return out


# ====================================================================================================================
# PRIORITY A - movement (sword sheathed, both hands free)
# ====================================================================================================================
IDLE = P(hips=(0.0, 0.0, -0.022), hips_rot=(1.5, 0, 0), spine=(1.5, 0, 0), chest=(1.0, 0, 0), neck=(-2, 0, 0), head=(-1, 0, 0),
         lfoot=(0.125, 0.02, 0), lfoot_rot=(0, 11, 0), rfoot=(-0.125, -0.02, 0), rfoot_rot=(0, -11, 0),
         lhand=(0.285, 0.05, 0.955), rhand=(-0.285, 0.05, 0.955), lhand_rot=(0, 8, 0), rhand_rot=(0, 8, 0))


def _plateau(x, k=2.0):
    """Sine that rests at its extremes (weight stays on one leg for a while)."""
    return math.tanh(k * math.sin(x)) / math.tanh(k)


def _bump(f, a, b, c, d, n):
    """Periodic window (see window) for a loop of n frames."""
    return window(f % n, a, b, c, d)


@_clip("idle", 150, True, note="5 s: weight on the left leg (f20-f58), then on the right (f95-f133), 2 breaths, small looks to the left and right; frame 0 is the even stance")
def _idle():
    N = 150.0

    def fn(f):
        w = 2 * math.pi * f / N
        s = _plateau(w - 0.10) + math.tanh(2.0 * math.sin(0.10)) / math.tanh(2.0) * 0.5 * (1 + math.cos(w))      # + = weight on the left leg, exactly 0 at frame 0
        lag = _plateau(w - 0.42); u = 0.5 * (1 + math.cos(w)); lag = lag + (_plateau(0.42)) * u                    # upper body and arms follow later
        br = math.sin(2 * w - 0.5) + math.sin(0.5) * u; br2 = math.sin(2 * w - 1.0) + math.sin(1.0) * u             # breathing, shoulders a little after the ribs
        d = 0.35 * math.sin(3 * w) + 0.25 * math.sin(5 * w)                                                         # tiny balance corrections
        look = 15 * _bump(f, 24, 36, 54, 70, N) - 19 * _bump(f, 88, 102, 118, 134, N)
        nod = 3.0 * _bump(f, 60, 72, 80, 92, N)
        p = dict(IDLE)
        p["hips"] = (0.034 * s + 0.003 * d, 0.004 * math.sin(w) + 0.003 * d, -0.022 - 0.007 * abs(s) * abs(s) + 0.0018 * br)
        p["hips_rot"] = (1.5 + 0.3 * d, -2.6 * s + 0.10 * look, -3.4 * s)                                            # free hip drops and comes forward
        p["spine"] = (1.5 - 0.7 * br, 1.2 * lag + 0.08 * look, 2.2 * lag + 0.3 * d)
        p["chest"] = (1.0 - 1.5 * br, 1.5 * lag + 0.10 * look, 2.0 * lag)
        p["neck"] = (-2 + 0.8 * br + 0.4 * nod, 0.27 * look, -0.5 * lag)
        p["head"] = (-1 + 0.8 * br + 0.6 * nod + 0.5 * d, 0.45 * look, -0.6 * lag - 0.05 * look)
        sh = 2.2 * br2; p["lsh"] = (sh - 0.8 * lag, 0.8 * br); p["rsh"] = (sh + 0.8 * lag, 0.8 * br)
        for sd, sg in (("l", 1), ("r", -1)):                                                                          # loose arms: hang from the shoulders, elbows give a little
            p[sd + "hand"] = (sg * 0.285 - 0.014 * lag + sg * 0.004 * br2, 0.05 + 0.012 * sg * lag + 0.006 * math.sin(2 * w - 1.4) + 0.006 * math.sin(1.4) * u, 0.955 + 0.008 * br2 + 0.006 * max(sg * lag, 0))
            p[sd + "hand_rot"] = (0, 8 + 2.5 * sg * lag, 1.5 * br2)
        p["lknee"] = (0.12 - 0.03 * s, 1, 0.15); p["rknee"] = (-0.12 - 0.03 * s, 1, 0.15)
        return p
    return fn


IDLE0 = _idle()(0)          # exact first frame of the idle loop (one-shots start/end here)


def _gait(ph, c):
    w = 2 * math.pi * ph
    p = P(**_legs(ph, c))
    p["hips"] = (c["sway"] * math.sin(w + c.get("sway_ph", 0.35)), c.get("surge", 0.0) * math.cos(2 * w - 1.2),
                 c["hip_z"] - c["bob"] * math.cos(2 * (w - 2 * math.pi * c["bob_ph"])))
    yaw = -c["pel_yaw"] * math.cos(w - 0.15)
    rol = -c["pel_roll"] * math.sin(w + 0.2)                 # pelvis drops on the swing side
    lean = c["lean"]
    nod = c.get("pel_nod", 0) * math.sin(2 * w + 0.5)
    p["hips_rot"] = (lean * 0.45 + nod, yaw, rol)
    cy = c["chest_yaw"] * math.cos(w - 0.35)                 # chest counter-rotates (lags the pelvis a little)
    cr = c.get("sh_roll", 0.45) * c["pel_roll"] * math.sin(w - 0.05)     # shoulder line tilts against the pelvis
    cn = c.get("chest_nod", 0) * math.sin(2 * w - 0.3)
    p["spine"] = (lean * 0.30 - nod * 0.5, (cy - yaw) * 0.45, (cr - rol) * 0.5)
    p["chest"] = (lean * 0.25 + cn, (cy - yaw) * 0.55, (cr - rol) * 0.5)
    # head stays level and looks ahead; a small delayed nod is left so it does not look gyro-locked
    hs = c.get("head_still", 0.9)
    p["neck"] = (-lean * 0.45 - (nod * 0.5 + cn) * hs * 0.5, -cy * 0.5 * hs, -cr * 0.5 * hs)
    p["head"] = (-lean * 0.40 - (nod * 0.5 + cn) * hs * 0.5 + c.get("head_nod", 0) * math.sin(2 * w - 1.0), -cy * 0.5 * hs, -cr * 0.5 * hs)
    # arms: right arm forward at ph=0 (left foot forward)
    for sd, sg in (("l", 1), ("r", -1)):
        lag = c.get("arm_lag", 0.25)
        cw = -sg * math.cos(w - lag)                         # +1 = this arm fully forward
        k = (cw + 1) * 0.5
        kb = (1 - sg * math.cos(w - lag - c.get("elb_lag", 0.45))) * 0.5        # forearm follows the upper arm
        swing = c["arm_back"] + (c["arm_fwd"] - c["arm_back"]) * k
        bend = c["elb_back"] + (c["elb_fwd"] - c["elb_back"]) * smooth(kb) - c.get("elb_open", 0.0) * math.sin(math.pi * k) ** 2
        out = c.get("arm_out", 9.0) + c.get("arm_out_back", 0.0) * (1 - k)
        inw = c.get("arm_in", 10.0)
        if sd == "l":                                        # keep clear of the sword hilt on the left hip
            z = math.sin(math.pi * k) ** 2
            out += c.get("hilt_out", 0.0) * (1 - k * k); inw -= c.get("hilt_in", 0.0) * (0.4 + 0.6 * z) * (1 - 0.5 * k)
        p[sd + "hand"] = arm_fk(sg, swing, out, bend, inw)
        p[sd + "elbow"] = arm_pole(sg, swing, out, max(bend, 8.0), inw)
        drag = math.sin(w - lag - 0.5) * sg                  # wrist trails the forearm
        p[sd + "hand_rot"] = (c.get("prone", 12.0), c.get("wrist", 8.0) + c.get("wrist_drag", 0.0) * (1 - k), -c.get("wrist_drag", 0.0) * drag)
        p[sd + "sh"] = (c.get("sh_up", 0.0) * math.cos(2 * w - 0.6), c.get("sh_fwd", 3.0) * cw)
    return p


_WALK = dict(stance=0.56, f_front=0.28, f_back=-0.51, lift=0.042, width=0.085, toe_out=7, k_off=0.5, k_land=0.8,
             pitch=[(0.0, -19), (0.09, 0, 0), (0.28, 0, 0), (0.45, 22), (0.56, 56), (0.66, 52), (0.77, 14), (0.85, -4), (0.94, -18)],
             sway=0.028, hip_z=-0.046, bob=0.018, bob_ph=0.045, pel_yaw=8.0, pel_roll=4.6, pel_nod=1.2, lean=2.5, chest_yaw=8.0, sh_roll=0.55,
             arm_fwd=26, arm_back=-23, elb_fwd=32, elb_back=10, elb_lag=0.7, arm_out=10, arm_out_back=3, arm_lag=0.32, hilt_out=9, hilt_in=14,
             head_nod=0.8, chest_nod=0.9, sh_fwd=4.0, sh_up=1.0, wrist=9, wrist_drag=9, prone=15)


@_clip("walk", 30, True, speed=round((0.28 + 0.51) / (0.56 * 1.0), 2))
def _walk():
    return lambda f: _gait(f / 30.0, _WALK)


_RUN = dict(stance=0.30, f_front=0.27, f_back=-0.57, lift=0.30, lift_pow=0.80, width=0.06, toe_out=4, k_off=0.55, k_land=0.45,
            pitch=[(0.0, -4), (0.05, 0, 0), (0.14, 3, 0), (0.23, 32), (0.30, 66), (0.43, 66), (0.66, 26), (0.86, -2), (0.95, -7)],
            sway=0.014, hip_z=-0.056, bob=0.037, bob_ph=0.125, pel_yaw=12.0, pel_roll=5.0, pel_nod=1.5, lean=9.0, chest_yaw=14.0, surge=0.012, sh_roll=0.5,
            arm_fwd=36, arm_back=-50, elb_fwd=108, elb_back=82, elb_open=8, elb_lag=0.5, arm_out=13, arm_out_back=7, arm_in=18, arm_lag=0.2,
            hilt_out=9, hilt_in=20, head_nod=0.9, chest_nod=1.4, sh_fwd=7.0, sh_up=1.5, knee_out=0.06, wrist=10, wrist_drag=9, prone=14)


@_clip("run", 20, True, speed=round((0.27 + 0.57) / (0.30 * 20 / 30.0), 2))
def _run():
    return lambda f: _gait(f / 20.0, _RUN)


_SPRINT = dict(stance=0.26, f_front=0.28, f_back=-0.61, lift=0.42, lift_pow=0.75, width=0.05, toe_out=2, k_off=0.5, k_land=0.40,
               pitch=[(0.0, 4), (0.05, 6, 0), (0.13, 11), (0.20, 36), (0.26, 70), (0.40, 74), (0.64, 32), (0.87, 4), (0.96, 1)],
               sway=0.012, hip_z=-0.078, bob=0.034, bob_ph=0.11, pel_yaw=15.0, pel_roll=5.5, pel_nod=1.5, lean=16.0, chest_yaw=18.0, surge=0.014, sh_roll=0.5,
               arm_fwd=54, arm_back=-66, elb_fwd=112, elb_back=82, elb_open=12, elb_lag=0.45, arm_out=12, arm_out_back=7, arm_in=18, arm_lag=0.15,
               hilt_out=9, hilt_in=20, head_nod=1.0, chest_nod=1.6, sh_fwd=10.0, sh_up=2.0, knee_out=0.04, wrist=6, wrist_drag=10, prone=10)


@_clip("sprint", 15, True, speed=round((0.28 + 0.61) / (0.26 * 15 / 30.0), 2))
def _sprint():
    return lambda f: _gait(f / 15.0, _SPRINT)


def ank(l, f, u, rot=(0, 0, 0)):
    """World-space foot param that puts the ANKLE at (l, f, u) for the given foot_rot (undoes the heel/ball pivot)."""
    off = SOLE_BALL if rot[0] > 0 else SOLE_HEEL
    a = V((l, f, u)) - Vector((0, 0, ANK_H)) - (rz(rot[1]) @ off - eul(rot) @ off)
    return Vi(a)


def alive(p, ph, amp=1.0, sway=0.0):
    """Small breathing / balance overlay for near-static loops (ph 0..1, exactly periodic)."""
    w = 2 * math.pi * ph; br = math.sin(w); q = dict(p)

    def add(k, d):
        q[k] = tuple(a + b for a, b in zip(q[k], d))
    add("spine", (-0.5 * amp * br, 0, 0.4 * sway * math.sin(w + 1))); add("chest", (-1.0 * amp * br, 0, 0))
    add("neck", (0.6 * amp * br, 0, 0)); add("head", (0.5 * amp * br, 0.8 * sway * math.sin(w - 1), 0))
    add("lsh", (1.3 * amp * math.sin(w - 0.4), 0)); add("rsh", (1.3 * amp * math.sin(w - 0.4), 0))
    add("hips", (0.006 * sway * math.sin(w + 0.5), 0, -0.004 * amp * math.cos(w)))
    return q


def air(p):
    """Mark legs as hips-space (airborne)."""
    q = dict(p); q["lfoot_sp"] = (1,); q["rfoot_sp"] = (1,); return q


RUN0 = _gait(0.0, _RUN)          # left foot contact in front, right arm forward
RUN5 = _gait(0.5, _RUN)          # right foot contact in front, left arm forward
WALK0 = _gait(0.0, _WALK)

# ---- skid ----------------------------------------------------------------------------------------------------------
SKID = P(hips=(0.0, -0.13, -0.175), hips_rot=(-13, 20, 0), spine=(-5, -6, 0), chest=(1, -7, 0), neck=(6, -3, 0), head=(8, -4, 0),
         lfoot=(0.12, 0.37, 0), lfoot_rot=(-13, 24, 0), rfoot=(-0.17, 0.02, 0), rfoot_rot=(0, 2, 0),
         lknee=(0.28, 1, 0.1), rknee=(-0.30, 1, 0.1),
         lhand=(0.50, 0.36, 1.24), rhand=(-0.60, -0.02, 1.30), lelbow=(0.5, -0.4, -1), relbow=(-0.3, -0.7, -1),
         lhand_rot=(-10, -22, 0), rhand_rot=(-10, -18, 0))


@_clip("skid", 15, True, note="hard brake: lead (left) heel dug in, body braced back over the rear leg")
def _skid():
    def fn(f):
        w = 2 * math.pi * f / 15.0
        p = dict(SKID); S = SKID
        ch = math.sin(3 * w); s2 = math.sin(w + 0.7)            # ch = fast chatter of the sliding feet, s2 = slow balance
        def add(k, *d): p[k] = tuple(a + b for a, b in zip(S[k], d))
        add("hips", 0.008 * s2, 0.008 * math.sin(w), 0.006 * ch + 0.004 * s2)
        add("hips_rot", 1.2 * ch, 2.0 * s2, 1.2 * s2)
        add("spine", -0.5 * ch, -0.8 * s2, -0.8 * s2); add("chest", -0.9 * math.sin(3 * w - 0.8), -0.8 * s2, 0)
        add("head", 0.5 * math.sin(3 * w - 1.4), 0, 0)
        add("lfoot", 0, 0.006 * ch, 0); add("rfoot", 0, 0.006 * math.sin(3 * w + 1.5), 0)
        add("lhand", 0.02 * s2, 0.015 * math.sin(w), 0.03 * math.sin(w - 0.6) + 0.008 * math.sin(3 * w - 1))
        add("rhand", 0.02 * s2, 0.015 * math.sin(w + 1), 0.03 * math.sin(w + 1.6) + 0.008 * math.sin(3 * w - 1.6))
        return p
    return fn


# ---- crouch (jump preload) / jump / fall / landings ----------------------------------------------------------------
CROUCH = P(IDLE, hips=(0.0, -0.13, -0.36), hips_rot=(30, 0, 0), spine=(12, 0, 0), chest=(8, 0, 0), neck=(-20, 0, 0), head=(-20, 0, 0),
           lknee=(0.22, 1, 0.15), rknee=(-0.22, 1, 0.15),
           lhand=arm_fk(1, -38, 16, 14), rhand=arm_fk(-1, -38, 16, 14), lelbow=(0.5, -1, 0.3), relbow=(-0.5, -1, 0.3))
RISE = air(P(hips=(0, 0, 0.02), hips_rot=(-2, 0, 0), spine=(-4, 0, 0), chest=(-5, 0, 0), neck=(4, 0, 0), head=(2, 0, 0),
             lfoot=(0.11, 0.17, 0.30), lfoot_rot=(28, 4, 0), rfoot=(-0.11, -0.12, 0.13), rfoot_rot=(42, -4, 0),
             lknee=(0.1, 1, 0.5), rknee=(-0.1, 1, 0.2),
             lhand=(0.27, 0.26, 1.82), rhand=(-0.31, 0.20, 1.74), lelbow=(1, -0.2, -0.3), relbow=(-1, -0.2, -0.3),
             lhand_rot=(0, 10, 0), rhand_rot=(0, 10, 0)))
FALL = air(P(hips=(0, 0, 0), hips_rot=(6, 0, 0), spine=(4, 0, 0), chest=(2, 0, 0), neck=(-5, 0, 0), head=(-3, 0, 0),
             lfoot=(0.15, 0.09, 0.05), lfoot_rot=(24, 8, 0), rfoot=(-0.15, -0.07, 0.09), rfoot_rot=(30, -8, 0),
             lknee=(0.15, 1, 0.2), rknee=(-0.15, 1, 0.2),
             lhand=(0.56, 0.14, 1.50), rhand=(-0.56, 0.10, 1.46), lelbow=(0.5, -0.5, -1), relbow=(-0.5, -0.5, -1),
             lhand_rot=(0, -10, 0), rhand_rot=(0, -10, 0)))


@_clip("crouch", 15, False, note="jump preload; deepest at 0.35 s then held (scrub by charge)")
def _crouch():
    k = KeyClip(15)
    k.key(0, IDLE)
    k.key(5, hips=(0.0, -0.05, -0.16), hips_rot=(13, 0, 0), lhand=arm_fk(1, -10, 12, 25), rhand=arm_fk(-1, -10, 12, 25))
    k.key(10.5, CROUCH, tan=0.0)
    k.key(15, P(CROUCH, hips=(0.0, -0.13, -0.365)))
    return k


@_clip("jump", 11, False, ground=False, note="starts in crouch end pose; last frame (rising pose) is held")
def _jump():
    k = KeyClip(11, ends=(1.0, 0.0))
    k.key(0, P(CROUCH, hips=(0.0, -0.13, -0.365)))
    k.key(1.5, lhand=arm_fk(1, -6, 15, 30), rhand=arm_fk(-1, -6, 15, 30), lelbow=(0.6, -1, 0.0), relbow=(-0.6, -1, 0.0))       # arms swing past the hips, elbows give
    # full extension on the toes, arms driving forward-up
    k.key(3, P(hips=(0, 0.02, 0.03), hips_rot=(6, 0, 0), spine=(0, 0, 0), chest=(-3, 0, 0), neck=(-2, 0, 0), head=(-4, 0, 0),
               lfoot=(0.125, 0.02, 0), lfoot_rot=(58, 11, 0), rfoot=(-0.125, -0.02, 0), rfoot_rot=(58, -11, 0),
               lhand=(0.26, 0.42, 1.38), rhand=(-0.26, 0.42, 1.38), lelbow=(0.8, -0.5, -0.6), relbow=(-0.8, -0.5, -0.6)))
    k.key(6, air(P(RISE, hips=(0, 0, 0.04), lfoot=(0.11, 0.06, 0.06), lfoot_rot=(55, 6, 0), rfoot=(-0.11, -0.08, 0.02), rfoot_rot=(60, -6, 0),
                   lhand=(0.27, 0.30, 1.86), rhand=(-0.30, 0.26, 1.80))))
    k.key(11, RISE)
    return k


@_clip("fall", 24, True, ground=False)
def _fall():
    def fn(f):
        w = 2 * math.pi * f / 24.0
        p = dict(FALL)
        a = math.sin(w); b = math.sin(2 * w + 0.8); c = math.cos(w)
        p["lhand"] = (0.56 + 0.02 * c, 0.14 + 0.03 * a, 1.50 + 0.05 * a + 0.015 * b)
        p["rhand"] = (-0.56 - 0.02 * c, 0.10 - 0.03 * a, 1.46 - 0.05 * a + 0.015 * b)
        p["lfoot"] = (0.15, 0.09 + 0.035 * math.sin(w + 0.6), 0.05 + 0.02 * b)
        p["rfoot"] = (-0.15, -0.07 - 0.035 * math.sin(w + 0.6), 0.09 - 0.02 * b)
        p["spine"] = (4 + 1.2 * b, 1.5 * a, 0); p["chest"] = (2 + 0.8 * b, 1.5 * a, 0)
        p["hips_rot"] = (6 + 1.0 * math.sin(2 * w), -2.0 * a, 0)
        p["head"] = (-3 - 0.8 * b, -1.5 * a, 0)
        return p
    return fn


LAND_LOW = P(IDLE, hips=(0.0, -0.06, -0.26), hips_rot=(24, 0, 0), spine=(10, 0, 0), chest=(6, 0, 0), neck=(-13, 0, 0), head=(-15, 0, 0),
             lknee=(0.2, 1, 0.15), rknee=(-0.2, 1, 0.15),
             lhand=(0.40, 0.24, 1.06), rhand=(-0.40, 0.24, 1.06), lelbow=(0.7, -0.7, -0.2), relbow=(-0.7, -0.7, -0.2))


@_clip("land", 9, False, note="deepest crouch at 0.08 s; trunk, arms and head follow later, slight rebound, ends in idle")
def _land():
    k = KeyClip(9, ends=(1.0, 0.0))
    k.key(0, P(FALL, hips=(0, 0, -0.045), hips_rot=(8, 0, 0), lfoot_sp=0, rfoot_sp=0,
               lfoot=IDLE["lfoot"], rfoot=IDLE["rfoot"], lfoot_rot=IDLE["lfoot_rot"], rfoot_rot=IDLE["rfoot_rot"]))
    k.key(1.2, lhand=(0.56, 0.16, 1.44), rhand=(-0.56, 0.12, 1.41), neck=(-6, 0, 0), head=(-6, 0, 0))                     # arms and head are still falling behind
    k.key(2.5, hips=(0.0, -0.06, -0.26), hips_rot=(23, 0, 0), lknee=(0.2, 1, 0.15), rknee=(-0.2, 1, 0.15), lhand=(0.50, 0.24, 1.24), rhand=(-0.50, 0.21, 1.22), lelbow=(0.7, -0.6, -0.5), relbow=(-0.7, -0.6, -0.5), tan=0.0)
    k.key(3.3, spine=(14, 0, 0), chest=(10, 0, 0), neck=(-10, 0, 0), head=(-7, 0, 0))                                      # trunk keeps folding, chin dips
    k.key(4.0, lhand=(0.36, 0.20, 1.01), rhand=(-0.37, 0.19, 1.00), lelbow=(0.7, -0.8, -0.1), relbow=(-0.7, -0.8, -0.1), lsh=(-3, 2), rsh=(-3, 2))
    k.key(5.5, hips=(0.0, -0.03, -0.14), hips_rot=(12, 0, 0), spine=(7, 0, 0), chest=(5, 0, 0), neck=(-9, 0, 0), head=(-9, 0, 0), lhand=(0.33, 0.12, 0.96), rhand=(-0.34, 0.12, 0.96), lsh=(0, 0), rsh=(0, 0))
    k.key(7.4, hips=(0.0, 0.004, -0.026), hips_rot=(2, 0, 0), spine=(0.5, 0, 0), chest=(-0.5, 0, 0), neck=(-2, 0, 0), head=(0, 0, 0), lhand=(0.30, 0.03, 0.95), rhand=(-0.30, 0.03, 0.95))
    k.key(9, IDLE)
    return k


STICK = P(hips=(0.0, -0.13, -0.30), hips_rot=(22, 0, 0), spine=(9, 0, 0), chest=(5, 0, 0), neck=(-14, 0, 0), head=(-14, 0, 0),
          lfoot=(0.11, 0.04, 0), lfoot_rot=(0, 9, 0), rfoot=(-0.11, 0.04, 0), rfoot_rot=(0, -9, 0),
          lknee=(0.2, 1, 0.15), rknee=(-0.2, 1, 0.15),
          lhand=(0.24, 0.40, 1.12), rhand=(-0.24, 0.40, 1.12), lelbow=(0.7, -0.6, -0.5), relbow=(-0.7, -0.6, -0.5),
          lhand_rot=(0, -12, 0), rhand_rot=(0, -12, 0))


@_clip("land_precision", 14, False, note="sticks the landing: balls of the feet first, deep absorb at f4.5, arms follow late and balance; ends in a low stance (held)")
def _land_precision():
    k = KeyClip(14, ends=(1.0, 0.0))
    k.key(0, P(FALL, hips=(0, -0.02, -0.04), hips_rot=(10, 0, 0), lfoot_sp=0, rfoot_sp=0,
               lfoot=(0.11, 0.04, 0), rfoot=(-0.11, 0.04, 0), lfoot_rot=(22, 9, 0), rfoot_rot=(22, -9, 0),
               lhand=(0.40, 0.30, 1.42), rhand=(-0.40, 0.30, 1.42)))
    k.key(2, lfoot_rot=(0, 9, 0), rfoot_rot=(0, -9, 0), lhand=(0.42, 0.36, 1.42), rhand=(-0.42, 0.35, 1.40), neck=(-8, 0, 0), head=(-8, 0, 0))
    k.key(4.5, P(STICK, hips=(0.0, -0.17, -0.45), hips_rot=(33, 0, 0), spine=(12, 0, 0), chest=(8, 0, 0), neck=(-20, 0, 0), head=(-18, 0, 0),
                 lhand=(0.36, 0.46, 1.30), rhand=(-0.36, 0.45, 1.28)), tan=0.0)
    k.key(5.6, spine=(16, 0, 0), chest=(12, 0, 0), neck=(-22, 0, 0), head=(-20, 0, 0), lhand=(0.32, 0.36, 1.13), rhand=(-0.32, 0.36, 1.12))
    k.key(7.2, hips=(0.006, -0.135, -0.37), hips_rot=(25, 1, 1), spine=(10, 0, -1), chest=(6, 0, -1), neck=(-16, 0, 0), head=(-15, 0, 0), lhand=(0.39, 0.32, 1.11), rhand=(-0.35, 0.32, 1.09), lelbow=(0.7, -0.7, -0.3), relbow=(-0.7, -0.7, -0.3))
    k.key(9.6, hips=(-0.005, -0.122, -0.285), hips_rot=(20, 0, -1), spine=(7, 0, 1), chest=(4, 0, 1), neck=(-13, 0, 0), head=(-13, 0, 0), lhand=(0.34, 0.37, 1.13), rhand=(-0.38, 0.36, 1.15))
    k.key(14, STICK)
    return k


@_clip("stumble", 18, False, note="left hand touches the ground around 0.2 s; ends in run pose (frame 0 of run)")
def _stumble():
    k = KeyClip(18, ends=(1.0, 1.0))
    k.key(0, P(FALL, hips=(0, 0.04, -0.08), hips_rot=(24, -6, 0), spine=(8, 0, 0), chest=(6, 0, 0), neck=(-8, 0, 0), head=(-8, 0, 0),
               lfoot_sp=0, rfoot_sp=0, lfoot=(0.12, 0.02, 0), lfoot_rot=(0, 8, 0), rfoot=(-0.13, -0.16, 0), rfoot_rot=(20, -8, 0),
               lhand=(0.50, 0.30, 1.30), rhand=(-0.58, -0.05, 1.55)))
    k.key(3, hips=(0.03, 0.16, -0.27), hips_rot=(44, 6, 5), spine=(14, 4, 0), chest=(10, 4, 0), neck=(-16, 0, 0), head=(-18, 0, 0),
          lfoot=(0.12, -0.12, 0), lfoot_rot=(20, 8, 0), rfoot=(-0.14, 0.18, 0.12), rfoot_rot=(10, -6, 0),
          lhand=(0.34, 0.50, 0.80), lhand_sp=0, lhand_rot=(0, -40, 0), rhand=(-0.62, -0.20, 1.50), lelbow=(0.8, -0.6, 0.3))
    k.key(6, hips=(0.07, 0.24, -0.50), hips_rot=(64, 12, 12), spine=(18, 6, 0), chest=(14, 6, 0), neck=(-24, -4, 0), head=(-26, -4, 0),
          lfoot=(0.12, -0.40, 0), lfoot_rot=(48, 8, 0), rfoot=(-0.14, 0.40, 0), rfoot_rot=(0, -6, 0),
          lhand=(0.30, 0.64, 0.065), lhand_sp=0, lhand_rot=(0, -70, 0), rhand=(-0.50, -0.42, 1.30), lelbow=(0.8, -0.6, 0.3), tan=0.5)
    k.key(8, hips=(0.06, 0.23, -0.46), hips_rot=(62, 10, 10), lhand=(0.30, 0.57, 0.065), lhand_sp=0, lhand_rot=(0, -70, 0))
    k.key(3, lhab=0, lfing=(0.2, 1, -0.2), lhn=(0, 0, -1)); k.key(5.5, lhab=1, lfing=(0.3, 1, 0)); k.key(8, lhab=1, lfing=(0.3, 1, 0)); k.key(11, lhab=0, lfing=(0.2, 1, -0.3))
    k.key(10, hips=(0.03, 0.16, -0.26), hips_rot=(40, 4, 3), spine=(12, 2, 0), chest=(9, 2, 0), neck=(-14, 0, 0), head=(-16, 0, 0),
          lfoot=(0.11, -0.25, 0.22), lfoot_rot=(40, 6, 0), rfoot=(-0.12, 0.10, 0), rfoot_rot=(0, -6, 0),
          lhand=(0.40, 0.25, 0.55), lhand_sp=0, lhand_rot=(0, -20, 0), rhand=(-0.45, 0.20, 1.15))
    k.key(14, hips=(0.01, 0.04, -0.13), hips_rot=(18, -3, 0), spine=(7, 0, 0), chest=(5, 0, 0), neck=(-6, 0, 0), head=(-7, 0, 0),
          lfoot=(0.08, 0.30, 0.10), lfoot_rot=(-8, 5, 0), rfoot=(-0.09, -0.32, 0), rfoot_rot=(35, -5, 0),
          lhand=(0.30, -0.12, 1.05), lhand_sp=1, lhand_rot=(0, 6, 0), rhand=(-0.28, 0.28, 1.15), lelbow=(0.5, -1, -0.3))
    k.key(18, RUN0)
    return k


# ---- bail / get up -------------------------------------------------------------------------------------------------
PRONE = P(g_rot=(86, 0, 0), g_piv=(0, 0, 0.9), floor=1,
          hips=(0, 0, 0.035), hips_rot=(-2, 0, 4), spine=(-4, 0, 3), chest=(-6, 0, 2), neck=(-12, 25, 0), head=(-14, 40, 8),
          lfoot=(0.22, 0.03, 0.0), lfoot_rot=(66, 30, 0), rfoot=(-0.16, 0.02, 0.0), rfoot_rot=(64, -18, 0),
          lknee=(1, 0.25, 0), rknee=(-1, 0.25, 0),
          lhand=(0.40, 0.09, 1.72), lhand_sp=1, rhand=(-0.44, 0.09, 1.38), rhand_sp=1,
          lelbow=(1, 0.15, -0.5), relbow=(-1, 0.15, -0.8), lhand_rot=(0, 0, 0), rhand_rot=(0, 0, 0))


@_clip("bail", 24, False, note="ends sprawled chest-down (held); body is centred on the root")
def _bail():
    k = KeyClip(24, ends=(1.0, 0.0))
    k.key(0, P(FALL, floor=1, g_piv=(0, 0, 0.9), hips=(0, 0.03, -0.06), hips_rot=(22, 5, 0), spine=(8, 0, 0), chest=(5, 0, 0),
               lfoot_sp=0, rfoot_sp=0, lfoot=(0.13, 0.05, 0), lfoot_rot=(0, 8, 0), rfoot=(-0.14, -0.18, 0), rfoot_rot=(25, -8, 0),
               lhand=(0.45, 0.35, 1.40), rhand=(-0.50, 0.30, 1.45)))
    k.key(5, g_rot=(38, 0, 0), hips=(0, 0.05, -0.28), hips_rot=(12, 8, 3), spine=(6, 0, 0), chest=(2, 0, 0), neck=(-14, 0, 0), head=(-14, 6, 0),
          lfoot=(0.15, -0.08, 0), lfoot_rot=(40, 10, 0), rfoot=(-0.15, -0.22, 0.0), rfoot_rot=(50, -8, 0),
          lhand=(0.30, 0.48, 1.45), rhand=(-0.32, 0.50, 1.40), lelbow=(1, -0.3, -0.4), relbow=(-1, -0.3, -0.4))
    k.key(10, g_rot=(74, 0, 0), hips=(0, 0.0, -0.10), hips_rot=(4, 4, 4), spine=(0, 0, 2), chest=(-4, 0, 2), neck=(-18, 10, 0), head=(-18, 20, 0),
          lfoot=(0.18, -0.06, 0.0), lfoot_rot=(60, 12, 0), rfoot=(-0.15, -0.10, 0.0), rfoot_rot=(60, -10, 0),
          lhand=(0.36, 0.36, 1.50), rhand=(-0.40, 0.38, 1.36), lelbow=(1, 0.0, -0.5), relbow=(-1, 0.0, -0.6))
    k.key(13, P(PRONE, g_rot=(90, 0, 0), chest=(-2, 0, 2), neck=(-6, 18, 0), head=(-8, 30, 4)), tan=0.6)
    k.key(16, P(PRONE, g_rot=(83, 0, 0), chest=(-8, 0, 2), lhand=(0.40, 0.10, 1.76)))
    k.key(20, PRONE, tan=0.0)
    k.key(24, PRONE)
    return k


@_clip("get_up", 27, False, note="starts in bail end pose, ends in idle")
def _get_up():
    k = KeyClip(27)
    k.key(0, PRONE)
    # hands under the shoulders
    k.key(5, P(PRONE, g_rot=(84, 0, 0), hips_rot=(0, 0, 0), spine=(-2, 0, 0), chest=(-4, 0, 0), neck=(-16, 8, 0), head=(-14, 10, 0),
               lfoot=(0.14, -0.05, 0.02), lfoot_rot=(30, 6, 0), rfoot=(-0.14, -0.05, 0.02), rfoot_rot=(30, -6, 0),
               lhand=(0.30, 0.13, 1.40), rhand=(-0.30, 0.13, 1.40), lelbow=(1, -0.6, 0.2), relbow=(-1, -0.6, 0.2),
               lhand_rot=(0, -60, 0), rhand_rot=(0, -60, 0)))
    # push-up top
    k.key(10, P(PRONE, g_rot=(68, 0, 0), hips=(0, 0, -0.04), hips_rot=(6, 0, 0), spine=(2, 0, 0), chest=(0, 0, 0), neck=(-20, 0, 0), head=(-18, 0, 0),
                lfoot=(0.13, -0.02, 0.0), lfoot_rot=(-10, 6, 0), rfoot=(-0.13, -0.02, 0.0), rfoot_rot=(-10, -6, 0),
                lhand=(0.24, 0.50, 1.36), rhand=(-0.24, 0.50, 1.36), lelbow=(1, -0.5, 0.2), relbow=(-1, -0.5, 0.2),
                lhand_rot=(0, -75, 0), rhand_rot=(0, -75, 0)))
    # feet hop in under the hips -> deep squat, hands still near the ground
    k.key(16, P(IDLE, floor=1, g_rot=(8, 0, 0), g_piv=(0, 0, 0.9), hips=(0.0, -0.12, -0.44), hips_rot=(38, 0, 0), spine=(14, 0, 0), chest=(10, 0, 0),
                neck=(-24, 0, 0), head=(-24, 0, 0), lknee=(0.3, 1, 0.15), rknee=(-0.3, 1, 0.15),
                lhand=(0.27, 0.42, 1.00), rhand=(-0.27, 0.42, 1.00), lhand_rot=(0, -30, 0), rhand_rot=(0, -30, 0)))
    k.key(21, P(IDLE, floor=1, g_piv=(0, 0, 0.9), hips=(0.0, -0.05, -0.18), hips_rot=(16, 0, 0), spine=(6, 0, 0), chest=(4, 0, 0),
                neck=(-9, 0, 0), head=(-9, 0, 0), lhand=(0.32, 0.16, 1.0), rhand=(-0.32, 0.16, 1.0)))
    k.key(27, P(IDLE, floor=1, g_piv=(0, 0, 0.9)))
    return k


# ---- roll / slide ---------------------------------------------------------------------------------------------------
_RP = (0, 0.15, 0.93)            # centre of the tucked ball
TUCK_G = air(P(floor=1, g_piv=_RP, hips_rot=(0, 0, 0), spine=(34, 0, 0), chest=(30, 0, 0), neck=(27, 10, 0), head=(20, 14, 8),
               lfoot=(0.095, 0.12, 0.60), lfoot_rot=(28, 4, 0), rfoot=(-0.095, 0.10, 0.61), rfoot_rot=(28, -4, 0),
               lknee=(0.16, 1, 0.8), rknee=(-0.16, 1, 0.8),
               lhand=(0.20, 0.41, 0.86), lhand_sp=0, rhand=(-0.19, 0.42, 0.88), rhand_sp=0, lelbow=(1, -0.4, 0.1), relbow=(-1, -0.4, 0.1),
               lhand_rot=(0, 25, 0), rhand_rot=(0, 25, 0)))


@_clip("roll", 18, False, note="baked forward roll (360 deg about the side axis): hands f4, right forearm / shoulder f5-f8, diagonally over the back, left hip f11, feet f13 (left one in front)")
def _roll():
    k = KeyClip(18)
    base = P(IDLE0, floor=1, g_piv=_RP)
    k.key(0, base)
    k.key(2.2, P(base, g_rot=(14, 4, 9), hips=(0, 0.06, -0.40), hips_rot=(46, 6, 0), spine=(24, 4, 0), chest=(18, 6, 0),
                 neck=(14, 8, 0), head=(14, 12, 6), lknee=(0.28, 1, 0.2), rknee=(-0.28, 1, 0.2), lfoot_rot=(14, 8, 0), rfoot_rot=(18, -8, 0),
                 lhand=(0.24, 0.58, 0.50), lhand_sp=0, rhand=(-0.10, 0.60, 0.48), rhand_sp=0, lelbow=(1, -0.4, 0.1), relbow=(-1, -0.2, 0.1),
                 lhand_rot=(0, -20, 0), rhand_rot=(0, -10, 0)))
    T = P(TUCK_G, spine=(36, 0, 0), chest=(34, 0, 0), neck=(36, 18, 17), head=(30, 28, 18), rhand=(0.02, 0.46, 0.99), lhand=(0.20, 0.42, 0.88))
    k.key(4.2, P(T, g_rot=(84, 6, 40), lfoot=(0.095, 0.06, 0.46), rfoot=(-0.095, 0.04, 0.48), lhand=(0.22, 0.52, 0.98), rhand=(-0.06, 0.52, 1.04)))
    k.key(5.4, P(T, g_rot=(114, 3, 57), lfoot=(0.095, 0.09, 0.52), rfoot=(-0.095, 0.07, 0.56), lhand=(0.24, 0.58, 1.20), rhand=(-0.02, 0.56, 1.18)))
    k.key(6.8, P(T, g_rot=(150, 0, 54)))
    k.key(9, P(T, g_rot=(206, 0, 30), neck=(32, 10, 8), head=(24, 14, 8), rhand=(-0.14, 0.42, 0.90)))
    k.key(11.6, P(TUCK_G, g_rot=(280, 0, 8), neck=(24, 4, 2), head=(16, 4, 2), lfoot=(0.095, 0.15, 0.58), rfoot=(-0.095, 0.08, 0.61)))
    k.key(13.2, P(TUCK_G, g_rot=(326, 0, 2), lfoot=(0.11, 0.21, 0.45), rfoot=(-0.11, 0.05, 0.47), lfoot_rot=(4, 6, 0), rfoot_rot=(12, -6, 0),
                  neck=(8, 0, 0), head=(0, 0, 0), lhand=(0.28, 0.46, 0.94), rhand=(-0.24, 0.44, 0.90)))
    k.key(14.8, P(base, g_rot=(354, 0, 0), hips=(0, -0.02, -0.42), hips_rot=(38, -6, 0), spine=(17, 2, 0), chest=(12, 3, 0),
                  neck=(-16, 0, 0), head=(-18, 0, 0), lknee=(0.28, 1, 0.2), rknee=(-0.28, 1, 0.2), lfoot=(0.125, 0.12, 0), rfoot=(-0.125, -0.10, 0), rfoot_rot=(28, -11, 0),
                  lhand=(0.34, 0.34, 0.76), lhand_sp=0, rhand=(-0.30, 0.46, 0.74), rhand_sp=0, lelbow=(0.9, -0.6, 0), relbow=(-0.9, -0.6, 0)))
    k.key(16.4, lfoot=(0.125, 0.07, 0.006), rfoot=(-0.125, -0.05, 0.03), rfoot_rot=(18, -11, 0), hips=(0, 0.02, -0.20), hips_rot=(20, -3, 0), spine=(10, 1, 0), chest=(7, 1, 0), neck=(-10, 0, 0), head=(-12, 0, 0))
    k.key(18, P(base, g_rot=(360, 0, 0)))
    return k


SLIDE = P(hips=(0.0, -0.10, -0.63), hips_rot=(-26, 6, -5), spine=(-5, -2, 2), chest=(-4, -2, 2), neck=(14, -2, 0), head=(16, -2, 0),
          lfoot=ank(0.11, 0.70, 0.13, (-24, 6, 0)), lfoot_rot=(-24, 6, 0), lknee=(0.15, 0.3, 1),
          rfoot=(-0.20, 0.26, 0), rfoot_rot=(0, -22, 0), rknee=(-0.6, 0.5, 1),
          lhand=(0.42, -0.36, 0.24), lhand_sp=0, lhand_rot=(0, -45, 0), lelbow=(0.6, -1, 0.5),
          rhand=(-0.40, 0.10, 0.84), rhand_sp=0, relbow=(-1, -0.5, -0.6), rhand_rot=(0, -10, 0))


@_clip("slide", 24, True, note="hips head ~0.35 m above the ground")
def _slide():
    def fn(f):
        w = 2 * math.pi * f / 24.0
        p = dict(SLIDE)
        a = math.sin(2 * w); b = math.sin(w + 0.9)
        p["hips"] = (0.0, -0.10, -0.63 + 0.006 * a)
        p["hips_rot"] = (-26 + 0.8 * b, 6, -5 + 0.6 * a)
        p["chest"] = (-4 + 0.8 * math.sin(w - 0.4), -2, 2)
        p["head"] = (16 + 0.7 * math.sin(w - 1.0), -2, 0)
        p["rhand"] = (-0.40 + 0.008 * b, 0.10, 0.84 + 0.015 * math.sin(w - 0.8))
        p["lfoot"] = ank(0.11, 0.70, 0.13 + 0.006 * math.sin(2 * w - 0.5), (-24, 6, 0))
        return p
    return fn


# ---- air poses (Hips rotation zero; the game rotates the body) ---------------------------------------------------
AIR_TUCK = air(P(hips=(0, 0, 0), spine=(33, 0, 0), chest=(29, 0, 0), neck=(20, 0, 0), head=(14, 0, 0),
                 lfoot=(0.09, 0.13, 0.59), lfoot_rot=(40, 3, 0), rfoot=(-0.09, 0.13, 0.59), rfoot_rot=(40, -3, 0),
                 lknee=(0.12, 1, 0.8), rknee=(-0.12, 1, 0.8),
                 lhand=(0.19, 0.40, 0.85), lhand_sp=0, rhand=(-0.19, 0.40, 0.85), rhand_sp=0,
                 lelbow=(1, -0.5, -0.1), relbow=(-1, -0.5, -0.1), lhand_rot=(0, 25, 0), rhand_rot=(0, 25, 0)))


@_clip("air_tuck", 30, True, ground=False)
def _air_tuck():
    return lambda f: alive(AIR_TUCK, f / 30.0, 0.5)


AIR_LAYOUT = air(P(hips=(0, 0, 0), hips_rot=(0, 0, 0), spine=(-5, 0, 0), chest=(-7, 0, 0), neck=(-3, 0, 0), head=(-2, 0, 0),
                   lfoot=(0.065, -0.07, 0.008), lfoot_rot=(62, 2, 0), rfoot=(-0.065, -0.07, 0.008), rfoot_rot=(62, -2, 0),
                   lknee=(0.05, 1, 0), rknee=(-0.05, 1, 0),
                   lhand=(0.68, -0.04, 1.50), rhand=(-0.68, -0.04, 1.50), lelbow=(0, -1, -0.6), relbow=(0, -1, -0.6),
                   lhand_rot=(0, -4, 0), rhand_rot=(0, -4, 0)))


@_clip("air_layout", 30, True, ground=False)
def _air_layout():
    def fn(f):
        w = 2 * math.pi * f / 30.0
        p = alive(AIR_LAYOUT, f / 30.0, 0.4)
        p["lhand"] = (0.68, -0.04, 1.50 + 0.012 * math.sin(w)); p["rhand"] = (-0.68, -0.04, 1.50 + 0.012 * math.sin(w + 0.6))
        return p
    return fn


AIR_KICK = air(P(hips=(0, 0, 0), hips_rot=(0, 0, 0), spine=(5, 0, 0), chest=(5, 0, 0), neck=(2, 0, 0), head=(2, 0, 0),
                 lfoot=(0.06, 0.472, 0.142), lfoot_rot=(-32, 2, 0), rfoot=(-0.06, 0.472, 0.142), rfoot_rot=(-32, -2, 0),
                 lknee=(0.05, 0.3, 1), rknee=(-0.05, 0.3, 1),
                 lhand=(0.42, -0.30, 1.14), rhand=(-0.42, -0.30, 1.14), lelbow=(0.6, -1, 0.4), relbow=(-0.6, -1, 0.4)))


@_clip("air_kick", 18, True, ground=False, note="loop pose: both legs straight out in front (pike ~30 deg)")
def _air_kick():
    return lambda f: alive(AIR_KICK, f / 18.0, 0.5)


DIVE_KICK = air(P(hips=(0, 0, 0), hips_rot=(-16, 22, 6), spine=(6, -8, -2), chest=(8, -10, -2), neck=(4, -3, 0), head=(6, -3, 0),
                  rfoot=(-0.06, 0.62, 0.27), rfoot_rot=(-54, -4, 0), rknee=(-0.05, 0.3, 1),
                  lfoot=(0.13, 0.05, 0.62), lfoot_rot=(44, 6, 0), lknee=(0.30, 1, 0.75),
                  lhand=(0.20, 0.34, 1.34), rhand=(-0.47, -0.34, 1.20), lelbow=(0.8, -0.3, -0.9), relbow=(-0.5, -1, 0.2)))


@_clip("dive_kick", 18, True, ground=False, note="loop pose: right leg extended forward-down heel first, left leg tucked")
def _dive_kick():
    return lambda f: alive(DIVE_KICK, f / 18.0, 0.5)


# ---- wall moves -----------------------------------------------------------------------------------------------------
_WALLRUN = dict(_RUN, stance=0.34, f_front=0.25, f_back=-0.50, lift=0.22, hip_z=-0.10, bob=0.020, lean=7.0, pel_yaw=7.0,
                chest_yaw=5.0, sway=0.0, pel_roll=1.5)
WALL_TILT = 22.0


def _wallrun_left(ph):
    """Wall on the character's LEFT: body leans right (away), feet strike the wall in line, left hand trails on the wall."""
    w = 2 * math.pi * ph
    p = _gait(ph, _WALLRUN)
    for sd, x in (("l", 0.135), ("r", 0.115)):
        _, f, z = p[sd + "foot"]; r = p[sd + "foot_rot"]
        p[sd + "foot"] = (x, f, z); p[sd + "foot_rot"] = (r[0], r[1] + 6, -24)
        p[sd + "knee"] = (0.02, 1, 0.15)
    p["g_rot"] = (0, 0, -WALL_TILT); p["g_piv"] = (0, 0, 1.0)
    s = p["spine"]; c = p["chest"]; n = p["neck"]; h = p["head"]
    p["spine"] = (s[0], s[1], s[2] + 4); p["chest"] = (c[0], c[1], c[2] + 4)
    p["neck"] = (n[0], n[1] + 4, n[2] + 5); p["head"] = (h[0], h[1] + 4, h[2] + 7)
    # left hand trails along the wall (slightly behind, palm to the wall); right arm out for balance
    p["lhand"] = (0.50 + 0.01 * math.sin(2 * w), -0.12 + 0.05 * math.sin(w + 0.5), 1.16 + 0.03 * math.sin(2 * w + 1.0))
    p["lelbow"] = (0.2, -1, -0.8); p["lhand_rot"] = (-50, -25, 0)
    p["rhand"] = (-0.60, 0.10 + 0.06 * math.sin(w + 0.3), 1.22 + 0.04 * math.sin(2 * w + 0.4))
    p["relbow"] = (-0.3, -0.6, -1); p["rhand_rot"] = (0, -8, 0)
    return p


@_clip("wallrun_left", 15, True, note="wall on the LEFT; body leans 22 deg away; see wall_offset", wall_offset=0.55)
def _wr_l():
    return lambda f: _wallrun_left(f / 15.0)


@_clip("wallrun_right", 15, True, note="mirror of wallrun_left (wall on the RIGHT)", wall_offset=0.55)
def _wr_r():
    return lambda f: mirror(_wallrun_left(((f / 15.0) + 0.5) % 1.0))


@_clip("wall_step", 12, False, ground=False, note="right foot plants on a wall 0.45 m in front, 0.9 m up; last pose (arms overhead) is held")
def _wall_step():
    k = KeyClip(12, ends=(1.0, 0.0))
    r1 = (-52, -3, 0)
    k.key(0, P(hips=(0, 0.03, -0.03), hips_rot=(5, -4, 0), spine=(2, 2, 0), chest=(0, 2, 0), neck=(-6, 0, 0), head=(-10, 0, 0),
               lfoot=(0.09, -0.20, 0), lfoot_rot=(42, 5, 0),
               rfoot=ank(-0.09, 0.20, 0.55, (-25, -3, 0)), rfoot_rot=(-25, -3, 0), rknee=(-0.1, 1, 0.8),
               lhand=arm_fk(1, 40, 10, 75), rhand=arm_fk(-1, 5, 10, 70)))
    k.key(4, hips=(0, 0.05, 0.02), hips_rot=(-3, 0, 0), spine=(-2, 0, 0), chest=(-4, 0, 0), neck=(-8, 0, 0), head=(-12, 0, 0),
          lfoot=(0.10, -0.10, 0.06), lfoot_rot=(45, 4, 0),
          rfoot=ank(-0.09, 0.295, 0.84, r1), rfoot_rot=r1, rknee=(-0.25, 1, 0.8),
          lhand=(0.22, 0.30, 1.78), rhand=(-0.24, 0.32, 1.62), lelbow=(1, -0.3, -0.3), relbow=(-1, -0.3, -0.3), tan=0.7)
    k.key(8, hips=(0, 0.06, 0.03), hips_rot=(-4, 0, 0), spine=(-3, 0, 0), chest=(-5, 0, 0), neck=(-10, 0, 0), head=(-14, 0, 0),
          lfoot=(0.11, 0.02, 0.16), lfoot_rot=(40, 4, 0), lknee=(0.1, 1, 0.5),
          rfoot=ank(-0.09, 0.30, 0.44, (-30, -3, 0)), rfoot_rot=(-30, -3, 0), rknee=(-0.2, 1, 0.5),
          lhand=(0.19, 0.24, 1.96), rhand=(-0.20, 0.25, 1.93))
    k.key(12, hips=(0, 0.06, 0.03), hips_rot=(-3, 0, 0), spine=(-4, 0, 0), chest=(-6, 0, 0), neck=(-12, 0, 0), head=(-16, 0, 0),
          lfoot=(0.11, 0.10, 0.24), lfoot_rot=(34, 4, 0), lknee=(0.1, 1, 0.5),
          rfoot=ank(-0.09, 0.34, 0.20, (28, -3, 0)), rfoot_rot=(28, -3, 0), rknee=(-0.1, 1, 0.3),
          lhand=(0.17, 0.19, 1.99), rhand=(-0.17, 0.19, 1.99), lelbow=(1, -0.3, -0.3), relbow=(-1, -0.3, -0.3),
          lhand_rot=(0, 20, 0), rhand_rot=(0, 20, 0))
    return k


@_clip("wall_jump", 11, False, ground=False, note="tic-tac: LEFT foot kicks off a wall at the left/front; ends in mirrored rising pose")
def _wall_jump():
    k = KeyClip(11, ends=(1.0, 0.0))
    rr = (-15, 35, -40)
    k.key(0, P(hips=(-0.04, 0.0, -0.13), hips_rot=(10, -12, -12), spine=(6, 4, 4), chest=(4, 4, 3), neck=(-6, 6, 3), head=(-6, 8, 3),
               lfoot=ank(0.40, 0.24, 0.56, rr), lfoot_rot=rr, lknee=(0.5, 1, 0.6),
               rfoot=(-0.13, -0.08, 0.12), rfoot_sp=1, rfoot_rot=(32, -6, 0),
               lhand=arm_fk(1, 30, 18, 70), rhand=arm_fk(-1, -35, 14, 50)))
    k.key(3.5, hips=(-0.03, 0.0, 0.0), hips_rot=(2, -8, -17), spine=(0, 3, 6), chest=(-2, 3, 5), neck=(0, 4, 4), head=(0, 6, 3),
          lfoot=ank(0.60, 0.13, 0.30, (30, 30, -30)), lfoot_rot=(30, 30, -30), lknee=(0.3, 1, 0.3),
          rfoot=(-0.12, 0.10, 0.22), rfoot_sp=1, rfoot_rot=(30, -5, 0), rknee=(-0.1, 1, 0.5),
          lhand=(0.32, 0.30, 1.50), rhand=(-0.34, 0.25, 1.40), lelbow=(1, -0.3, -0.5), relbow=(-1, -0.3, -0.5))
    RM = mirror(RISE)
    k.key(7, P(RM, hips_rot=(-1, -3, -7), lfoot=(0.13, -0.10, 0.06), lfoot_rot=(50, 6, 0)))
    k.key(11, RM)
    return k


@_clip("wall_jump_right", 11, False, ground=False, note="mirror of wall_jump: RIGHT foot kicks off a wall at the right/front; ends in rising pose")
def _wall_jump_right():
    fn = _wall_jump().build()
    return lambda f: mirror(fn(f))


# ---- ledge hang / mantle -------------------------------------------------------------------------------------------
_HF = (-55, 12, 0)
HANG = P(hips=(0, -0.13, 0.025), hips_rot=(14, 0, 0), spine=(2, 0, 0), chest=(-5, 0, 0), neck=(-12, 0, 0), head=(-14, 0, 0),
         lhand=(0.175, 0.275, 1.925), lhand_sp=0, rhand=(-0.175, 0.275, 1.925), rhand_sp=0,
         lelbow=(1, -0.25, 0), relbow=(-1, -0.25, 0), lhand_rot=(0, 55, 0), rhand_rot=(0, 55, 0),
         lfoot=ank(0.14, 0.146, 0.39, _HF), lfoot_rot=_HF, lknee=(0.9, 1, 0.3),
         rfoot=ank(-0.14, 0.146, 0.19, (-55, -12, 0)), rfoot_rot=(-55, -12, 0), rknee=(-0.9, 1, 0.3))


@_clip("ledge_hang", 90, True, ground=False, note="3 s; hands 0.35 m apart at 1.95 m above root level, 0.30 m in front; wall plane 0.30 m in front")
def _ledge_hang():
    def fn(f):
        w = 2 * math.pi * f / 90.0; s = math.sin(w); s2 = math.sin(2 * w); c1 = 1 - math.cos(w)
        p = alive(HANG, (2 * f / 90.0) % 1.0, 0.9)
        p["hips"] = (0.016 * s + 0.004, -0.13 - 0.010 * s2, 0.019 + 0.005 * c1)                       # slow pendulum under the hands
        p["hips_rot"] = (14 + 1.2 * s2, 2.0 * s, 3.0 * s); q = p["spine"]; p["spine"] = (q[0], q[1] - 1.0 * s, q[2] - 1.6 * s)
        q = p["head"]; p["head"] = (q[0], q[1] + 9 * _bump(f, 14, 24, 36, 48, 90.0) - 7 * _bump(f, 54, 64, 74, 86, 90.0), q[2])
        st = _bump(f, 46, 51, 51, 57, 90.0); d = 0.03 * (smooth((f - 46) / 11.0) - smooth((f - 76) / 11.0)); st2 = _bump(f, 76, 81, 81, 87, 90.0)     # the right foot looks for a better hold
        p["rfoot"] = ank(-0.14, 0.146 - 0.05 * max(st, st2), 0.19 + d + 0.02 * max(st, st2), (-55, -12, 0))
        return p
    return fn


@_clip("bar_swing", 30, False, ground=False, note="NOT played: the game seeks it by swing phase. 0 = back end (arched), 15 = bottom, 30 = front end (piked). Hands 0.44 m apart, 1.97 m up, on the body axis")
def _bar_swing():
    def pose(hip, sp, lf, rot, kn, hd):
        return air(P(hips=(0, 0, 0), hips_rot=(hip, 0, 0), spine=(sp, 0, 0), chest=(sp * 0.7, 0, 0), neck=(hd, 0, 0), head=(hd, 0, 0),
                     lfoot=(0.085, lf[0], lf[1]), lfoot_rot=(rot, 3, 0), rfoot=(-0.085, lf[0] - 0.05, lf[1] + 0.02), rfoot_rot=(rot + 5, -3, 0),
                     lknee=(0.08, 1, kn), rknee=(-0.08, 1, kn),
                     lhand=(0.22, 0.0, 1.93), lhand_sp=0, rhand=(-0.22, 0.0, 1.93), rhand_sp=0,
                     lelbow=(1, -0.3, 0), relbow=(-1, -0.3, 0), lhand_rot=(0, 55, 0), rhand_rot=(0, 55, 0)))
    K = [pose(10, -9, (-0.40, 0.16), 55, 0.1, -4),      # back: hips forward, legs trail
         pose(4, -4, (-0.10, 0.05), 45, 0.1, -2),       # bottom: long hollow body
         pose(-14, 9, (0.46, 0.26), 20, 0.4, 7)]        # front: legs whip up
    def fn(f):
        x = f / 15.0
        a, b = (K[0], K[1]) if x <= 1 else (K[1], K[2])
        t = smooth(x if x <= 1 else x - 1)
        return {k: (tuple(u + (v - u) * t for u, v in zip(a[k], b[k])) if isinstance(a[k], tuple) else a[k]) for k in a}
    return fn


def mantle_root(k):
    """(forward, up) root offset of player.gd's climb at clip fraction k (rise 1.95 m, hang 0.36 m from the wall face)."""
    e = k * k * (3 - 2 * k)
    return (-0.10 * e * (1 - e) + 0.78 * e * e, 2 * e * (1 - e) * 2.05 + e * e * 1.97)


def _ledge_z(f):
    return 1.95 - mantle_root(f / 21.0)[1]


@_clip("mantle", 21, False, ground=False, note="starts in ledge_hang, ends in idle; assumes the game moves the root along root_curve (t, up, forward)",
       root_curve=[(round(f / 30.0, 3), round(mantle_root(f / 21.0)[1], 3), round(mantle_root(f / 21.0)[0], 3)) for f in range(0, 22, 3)])
def _mantle():
    k = KeyClip(21)
    H0 = _FUNCS["ledge_hang"]()(0)
    k.key(0, H0)
    k.key(1.8, P(HANG, hips=(0, -0.13, 0.02), hips_rot=(12, 0, 0),
               lhand=(0.175, 0.275, _ledge_z(1.8) - 0.025), rhand=(-0.175, 0.275, _ledge_z(1.8) - 0.025), lelbow=(1, -0.5, -0.2), relbow=(-1, -0.5, -0.2),
               lfoot=ank(0.14, 0.146, 0.31, _HF), rfoot=ank(-0.14, 0.146, 0.12, (-55, -12, 0))))
    k.key(4.3, P(HANG, hips=(0, -0.12, 0.0), hips_rot=(10, 0, 0), chest=(-2, 0, 0), neck=(-8, 0, 0), head=(-8, 0, 0),
               lhand=(0.19, 0.28, _ledge_z(4.3) - 0.02), rhand=(-0.19, 0.28, _ledge_z(4.3) - 0.02), lelbow=(1, -0.8, -0.5), relbow=(-1, -0.8, -0.5),
               lhand_rot=(0, 30, 0), rhand_rot=(0, 30, 0),
               lfoot=ank(0.13, 0.15, 0.13, (-40, 10, 0)), lfoot_rot=(-40, 10, 0), lknee=(0.5, 1, 0.3),
               rfoot=ank(-0.12, 0.06, 0.12, (30, -6, 0)), rfoot_rot=(30, -6, 0), rknee=(-0.3, 1, 0.3)))
    # chest over the ledge, palms on top
    k.key(6.6, P(hips=(0, -0.17, -0.03), hips_rot=(24, 0, 0), spine=(6, 0, 0), chest=(2, 0, 0), neck=(-14, 0, 0), head=(-14, 0, 0),
               lhand=(0.22, 0.33, _ledge_z(6.6) + 0.035), lhand_sp=0, rhand=(-0.22, 0.33, _ledge_z(6.6) + 0.035), rhand_sp=0,
               lelbow=(0.8, -1, 0.5), relbow=(-0.8, -1, 0.5), lhand_rot=(0, -60, 0), rhand_rot=(0, -60, 0),
               lfoot=ank(0.12, 0.08, 0.16, (30, 8, 0)), lfoot_rot=(30, 8, 0), lknee=(0.3, 1, 0.3),
               rfoot=ank(-0.12, -0.02, 0.12, (35, -6, 0)), rfoot_rot=(35, -6, 0), rknee=(-0.2, 1, 0.2)))
    # press: arms straight, left knee coming up
    k.key(8.0, P(hips=(0.0, -0.10, 0.0), hips_rot=(22, 0, -3), spine=(6, 0, 2), chest=(2, 0, 0), neck=(-12, 0, 0), head=(-12, 0, 0),
                lhand=(0.23, 0.31, _ledge_z(8.0) + 0.035), lhand_sp=0, rhand=(-0.22, 0.31, _ledge_z(8.0) + 0.035), rhand_sp=0,
                lelbow=(0.8, -1, 0.3), relbow=(-0.8, -1, 0.3), lhand_rot=(0, -70, 0), rhand_rot=(0, -70, 0),
                lfoot=ank(0.19, 0.18, 0.72, (10, 14, 0)), lfoot_rot=(10, 14, 0), lknee=(0.8, 1, 0.8),
                rfoot=ank(-0.12, 0.0, 0.13, (35, -6, 0)), rfoot_rot=(35, -6, 0), rknee=(-0.2, 1, 0.2)))
    # left foot on top of the ledge, hands leave
    k.key(9.4, P(hips=(0.03, 0.06, -0.05), hips_rot=(32, 4, -4), spine=(8, 0, 2), chest=(4, 0, 0), neck=(-16, 0, 0), head=(-16, 0, 0),
                lhand=(0.32, 0.30, 0.98), rhand=(-0.30, 0.32, 0.98), lelbow=(0.8, -1, 0.0), relbow=(-0.8, -1, 0.0),
                lfoot=(0.17, 0.33, _ledge_z(9.4)), lfoot_rot=(0, 14, 0), lknee=(0.5, 1, 0.5),
                rfoot=ank(-0.12, 0.02, 0.22, (40, -6, 0)), rfoot_rot=(40, -6, 0), rknee=(-0.2, 1, 0.2)))
    k.key(11.0, P(hips=(0.03, 0.10, -0.10), hips_rot=(26, 3, -3), spine=(8, 0, 1), chest=(4, 0, 0), neck=(-13, 0, 0), head=(-13, 0, 0),
                lhand=(0.34, 0.22, 1.02), rhand=(-0.33, 0.24, 1.02), lelbow=(0.7, -1, -0.2), relbow=(-0.7, -1, -0.2),
                lfoot=(0.15, 0.24, _ledge_z(11.0)), lfoot_rot=(0, 13, 0), lknee=(0.3, 1, 0.3),
                rfoot=(-0.12, 0.04, 0.50), rfoot_rot=(35, -8, 0), rknee=(-0.2, 1, 0.4)))
    k.key(13.0, P(IDLE, hips=(0.02, 0.05, -0.09), hips_rot=(16, 1, -1), spine=(6, 0, 0), chest=(3, 0, 0), neck=(-8, 0, 0), head=(-8, 0, 0),
                lhand=(0.32, 0.14, 1.0), rhand=(-0.32, 0.16, 1.0),
                lfoot=(0.135, 0.12, _ledge_z(13.0)), lfoot_rot=(0, 12, 0),
                rfoot=(-0.125, 0.03, 0.30), rfoot_rot=(20, -10, 0)))
    k.key(15, P(IDLE, hips=(0.01, 0.02, -0.06), hips_rot=(9, 0, 0), lhand=(0.30, 0.08, 0.97), rhand=(-0.30, 0.10, 0.97),
                lfoot=(0.13, -0.06, _ledge_z(15)), lfoot_rot=(18, 11, 0), rfoot=(-0.125, 0.15, 0.06), rfoot_rot=(-6, -11, 0)))
    k.key(17, lfoot=(0.13, -0.10, 0.05), lfoot_rot=(28, 11, 0), rfoot=(-0.125, 0.07, 0.0), rfoot_rot=(0, -11, 0))
    k.key(19, lfoot=(0.126, 0.02, 0.035), lfoot_rot=(4, 11, 0), rfoot=(-0.125, 0.0, 0.0))
    k.key(21, IDLE0)
    return k


# ---- vaults ---------------------------------------------------------------------------------------------------------
# Authored against the root path of player.gd for a 1.0 m high, 0.5 m deep obstacle (vault_root / obstacle_at): the root reaches
# the obstacle top at ~48 % of the clip and stays 0.05-0.15 m above it afterwards. Hands stay fixed on the obstacle while planted.
_VTOP = 1.0
_PALM = 0.035                    # wrist height above the surface for a flat palm


def _plant_hand(Pp, info, sd, x, side, w, f, yaw=0.0):
    """Hold a palm flat on the obstacle top at `x` m behind the near edge."""
    rx_, ry_ = vault_root(info, f)
    plant(Pp, sd + "hand", (side, x - 0.04 - rx_, _VTOP + _PALM - ry_), w)
    Pp[sd + "hab"] = (w,); Pp[sd + "fing"] = (yaw, 1, -0.05); Pp[sd + "hn"] = (0, 0, -1)


@_clip("vault", 15, False, ground=False, obstacle=dict(top=1.0, depth=0.5, speed=5.5, ctrl=0.55), plant=(0.33, 0.53),
       note="speed vault: left hand on top, legs pass on the right; run(0.5) -> run(0); obstacle top = root height at mid-clip")
def _vault():
    k = KeyClip(15, ends=(1.0, 1.0))
    gp = (0, 0, 1.0)
    k.key(0, P(RUN5, g_piv=gp))
    k.key(2.5, g_rot=(4, 0, 9), g_pos=(0, 0.0, -0.10), hips=(0.01, 0, -0.02), hips_rot=(14, 4, 6), spine=(7, 0, -3), chest=(5, 0, -2),
          neck=(-9, 0, -2), head=(-9, 0, -3), lhand=(0.32, 0.46, 1.10), lelbow=(0.9, -0.5, -0.2), rhand=(-0.40, -0.12, 1.20), relbow=(-0.5, -0.8, -0.8),
          lfoot=(0.03, 0.14, 0.42), lfoot_sp=1, lfoot_rot=(25, 0, 0), lknee=(0.0, 1, 0.5),
          rfoot=(-0.10, -0.42, 0.03), rfoot_sp=1, rfoot_rot=(58, -4, 0))
    k.key(5, g_rot=(8, 0, 36), g_pos=(-0.04, 0.0, -0.40), hips=(0, 0, 0), hips_rot=(10, 2, 16), spine=(8, 0, -7), chest=(6, -4, -5),
          neck=(-10, 2, -7), head=(-8, 4, -9), lhand=(0.37, 0.40, 0.90), lelbow=(0.9, -0.7, 0.2), rhand=(-0.52, 0.05, 1.42), relbow=(-0.4, -0.7, -0.8),
          lfoot=(-0.01, 0.24, 0.56), lfoot_sp=1, lfoot_rot=(18, 0, 0), lknee=(0.0, 1, 0.6),
          rfoot=(-0.14, -0.20, 0.36), rfoot_sp=1, rfoot_rot=(44, -4, 0), rknee=(-0.15, 1, 0.4))
    k.key(7.2, g_rot=(6, -4, 54), g_pos=(-0.06, 0.0, -0.63), hips_rot=(6, 0, 24), spine=(7, 2, -11), chest=(5, -2, -8), neck=(-8, 4, -10), head=(-6, 6, -12),
          lhand=(0.37, 0.10, 0.90), rhand=(-0.55, 0.10, 1.48),
          lfoot=(-0.02, 0.38, 0.54), lfoot_sp=1, lfoot_rot=(8, 0, 0), lknee=(0.0, 1, 0.7),
          rfoot=(-0.17, 0.20, 0.50), rfoot_sp=1, rfoot_rot=(22, -4, 0), rknee=(-0.2, 1, 0.5))
    k.key(9.2, g_rot=(2, -4, 46), g_pos=(-0.05, 0.02, -0.58), hips_rot=(0, 0, 20), spine=(7, 4, -9), chest=(5, 2, -7), neck=(-6, 2, -8), head=(-5, 3, -9),
          lhand=(0.38, -0.15, 0.95), rhand=(-0.52, 0.16, 1.42),
          lfoot=(0.0, 0.58, 0.44), lfoot_sp=1, lfoot_rot=(-4, 1, 0), lknee=(0.02, 1, 0.7),
          rfoot=(-0.15, 0.30, 0.48), rfoot_sp=1, rfoot_rot=(18, -4, 0), rknee=(-0.18, 1, 0.5))
    k.key(11.3, g_rot=(0, -2, 24), g_pos=(-0.02, 0.01, -0.30), hips_rot=(0, -2, 11), spine=(6, 3, -5), chest=(5, 3, -4), neck=(-5, 0, -4), head=(-5, 0, -4),
          lhand=(0.38, -0.24, 1.02), lelbow=(0.7, -1, 0.0), rhand=(-0.44, 0.20, 1.30),
          lfoot=(0.05, 0.60, 0.28), lfoot_sp=1, lfoot_rot=(-8, 3, 0), lknee=(0.05, 1, 0.5),
          rfoot=(-0.11, 0.08, 0.42), rfoot_sp=1, rfoot_rot=(38, -4, 0), rknee=(-0.12, 1, 0.4))
    k.key(13.3, g_rot=(0, 0, 7), g_pos=(0, 0, -0.06), hips=(0.0, 0.0, -0.05), hips_rot=(4, -8, 3), spine=(4, 5, -1), chest=(4, 5, -1), neck=(-5, -2, 0), head=(-5, -3, 0),
          lhand=(0.32, -0.22, 1.10), rhand=(-0.32, 0.24, 1.20), lhand_rot=(10, 10, 0),
          lfoot=(0.06, 0.42, 0.10), lfoot_sp=1, lfoot_rot=(-8, 4, 0),
          rfoot=(-0.08, -0.24, 0.32), rfoot_sp=1, rfoot_rot=(58, -4, 0))
    k.key(15, P(RUN0, g_piv=gp))
    info = CLIPS["vault"]

    def post(f, Pp):
        _plant_hand(Pp, info, "l", 0.17, 0.37, window(f, 3.0, 5.0, 8.0, 10.4), f, yaw=0.35)
    k.post = post
    return k


@_clip("vault_kong", 17, False, ground=False, obstacle=dict(top=1.0, depth=0.5, speed=7.0, ctrl=0.75), plant=(0.29, 0.41),
       note="both hands plant on top, knees tuck through between the arms; run(0.5) -> run(0); obstacle top below the root from ~40 %")
def _vault_kong():
    k = KeyClip(17, ends=(1.0, 1.0))
    k.key(0, RUN5)
    arms = dict(lelbow=(1, -0.3, 0.4), relbow=(-1, -0.3, 0.4))
    k.key(2.6, hips=(0, 0.04, -0.10), hips_rot=(42, 0, 0), spine=(10, 0, 0), chest=(6, 0, 0), neck=(-20, 0, 0), head=(-20, 0, 0),
          lhand=(0.20, 0.56, 1.34), rhand=(-0.20, 0.54, 1.30), lhand_rot=(0, -10, 0), rhand_rot=(0, -10, 0),
          lfoot=(0.10, -0.30, 0.18), lfoot_sp=1, lfoot_rot=(55, 4, 0), rfoot=(-0.09, -0.16, 0.05), rfoot_sp=1, rfoot_rot=(62, -4, 0), **arms)
    k.key(5, hips=(0, 0.06, -0.34), hips_rot=(76, 0, 0), spine=(7, 0, 0), chest=(4, 0, 0), neck=(-28, 0, 0), head=(-28, 0, 0),
          lhand=(0.20, 0.40, 1.80), rhand=(-0.20, 0.40, 1.80),
          lfoot=(0.09, -0.10, 0.18), lfoot_sp=1, lfoot_rot=(58, 4, 0), lknee=(0.1, 1, 0.3),
          rfoot=(-0.09, -0.04, 0.16), rfoot_sp=1, rfoot_rot=(58, -4, 0), rknee=(-0.1, 1, 0.3), **arms)
    k.key(7, hips=(0, 0.0, -0.50), hips_rot=(66, 0, 0), spine=(16, 0, 0), chest=(12, 0, 0), neck=(-28, 0, 0), head=(-28, 0, 0),
          lhand=(0.20, 0.40, 1.40), rhand=(-0.20, 0.40, 1.40),
          lfoot=(0.07, 0.16, 0.48), lfoot_sp=1, lfoot_rot=(35, 2, 0), lknee=(0.04, 1, 0.7),
          rfoot=(-0.07, 0.17, 0.49), rfoot_sp=1, rfoot_rot=(35, -2, 0), rknee=(-0.04, 1, 0.7), **arms)
    k.key(8.8, hips=(0, -0.02, -0.50), hips_rot=(30, 0, 0), spine=(22, 0, 0), chest=(17, 0, 0), neck=(-24, 0, 0), head=(-22, 0, 0),
          lhand=(0.21, 0.10, 1.00), rhand=(-0.21, 0.10, 1.00),
          lfoot=(0.065, 0.25, 0.62), lfoot_sp=1, lfoot_rot=(12, 2, 0), lknee=(0.02, 1, 0.8),
          rfoot=(-0.065, 0.25, 0.62), rfoot_sp=1, rfoot_rot=(12, -2, 0), rknee=(-0.02, 1, 0.8), **arms)
    k.key(10.6, hips=(0, 0.02, -0.38), hips_rot=(4, 0, 0), spine=(16, 0, 0), chest=(11, 0, 0), neck=(-12, 0, 0), head=(-12, 0, 0),
          lhand=(0.26, -0.20, 1.02), rhand=(-0.26, -0.20, 1.02), lelbow=(0.8, -1, 0.3), relbow=(-0.8, -1, 0.3),
          lfoot=(0.07, 0.56, 0.52), lfoot_sp=1, lfoot_rot=(-8, 2, 0), lknee=(0.04, 1, 0.8),
          rfoot=(-0.07, 0.48, 0.56), rfoot_sp=1, rfoot_rot=(-4, -2, 0), rknee=(-0.04, 1, 0.8))
    k.key(12.8, hips=(0, 0.01, -0.17), hips_rot=(2, -3, 0), spine=(8, 1, 0), chest=(6, 1, 0), neck=(-7, 0, 0), head=(-7, 0, 0),
          lhand=(0.38, -0.24, 1.14), rhand=(-0.38, -0.02, 1.16), lhand_rot=(10, 8, 0), rhand_rot=(10, 8, 0), lelbow=(0.7, -1, -0.2), relbow=(-0.7, -1, -0.2),
          lfoot=(0.065, 0.58, 0.26), lfoot_sp=1, lfoot_rot=(-10, 3, 0), lknee=(0.05, 1, 0.5),
          rfoot=(-0.07, 0.22, 0.44), rfoot_sp=1, rfoot_rot=(20, -3, 0), rknee=(-0.06, 1, 0.5))
    k.key(15, hips=(0, 0.0, -0.08), hips_rot=(4, -9, 0), spine=(4, 5, 0), chest=(4, 6, 0), neck=(-5, -2, 0), head=(-5, -3, 0),
          lhand=(0.33, -0.22, 1.10), rhand=(-0.30, 0.24, 1.20),
          lfoot=(0.06, 0.42, 0.09), lfoot_sp=1, lfoot_rot=(-8, 4, 0),
          rfoot=(-0.065, -0.16, 0.32), rfoot_sp=1, rfoot_rot=(52, -4, 0))
    k.key(17, RUN0)
    info = CLIPS["vault_kong"]

    def post(f, Pp):
        w = window(f, 2.4, 5.0, 7.0, 9.3)
        _plant_hand(Pp, info, "l", 0.17, 0.20, w, f, yaw=-0.1); _plant_hand(Pp, info, "r", 0.17, -0.20, w, f, yaw=0.1)
    k.post = post
    return k


WALK5 = _gait(0.5, _WALK)


# ---- phone (menu) ---------------------------------------------------------------------------------------------------
# Phone.L socket: bone +Z = screen normal (= palm normal), +Y = phone "up" (= thumb direction).
_PH_LOOK = dict(neck=(14, 3, 0), head=(24, 4, 0))     # looking down at the phone


def _phone_eye():
    A = _body(P(**_PH_LOOK))[2]; X = A["Chest"]
    for b in ("Neck", "Head"): X = X.child(eul(_PH_LOOK[b.lower()]), HEAD[b])
    return Vector(Vi(X.ap(Vector((0, -0.10, 1.68)))))


_EYE = _phone_eye()                       # eye position in chest space (LFU) with the head down
_PH_POS = (0.030, 0.335, 1.365)           # phone socket position (chest space, LFU): upper-chest height, ~0.37 m in front


def _ph(dl, df, du): return (_PH_POS[0] + dl, _PH_POS[1] + df, _PH_POS[2] + du)


def _phone_dirs(tilt=0.0, roll=0.0):
    p = Vector(_PH_POS)
    n = (_EYE - p).normalized()             # screen faces the eyes
    up = Vector((0, 0, 1)); t = (up - n * up.dot(n)).normalized()
    side = n.cross(t)
    if tilt:
        q = Quaternion(side, math.radians(tilt)); n = q @ n; t = q @ t
    if roll:
        q = Quaternion(n, math.radians(roll)); t = q @ t
    return tuple(n), tuple(t)


_pn, _pt = _phone_dirs()
PHONE = P(IDLE, **_PH_LOOK, spine=(2.5, 0, 0), chest=(2.5, 0, 0),
          lhand=_PH_POS, labs=1, lpalm=_pn, lthumb=_pt, lelbow=(0.45, -0.7, -1), lsh=(0, 4))
# pocket opening of the character mesh: about (0.18, 0.03, 0.95), right below the sword hilt -> the hand enters from outside/front
POCKET = dict(lhand=(0.262, 0.090, 1.000), lelbow=(1, -0.35, 0.1), lhand_rot=(0, 0, 0), labs=0, lhab=1, lfing=(-0.50, -0.30, -0.80), lhn=(-0.85, -0.1, 0.5))


def _phone_hold(ph):
    w = 2 * math.pi * ph
    p = alive(PHONE, (2 * ph) % 1.0, 0.45, 0.0)
    p["hips"] = (0.006 * math.sin(w), 0.002 * math.sin(w + 1), -0.022 - 0.002 * math.cos(2 * w))
    p["head"] = (24 + 0.5 * math.sin(2 * w - 0.5), 4 + 0.5 * math.sin(w), 0)
    p["lhand"] = (_PH_POS[0], _PH_POS[1], _PH_POS[2] + 0.002 * math.sin(2 * w - 1.0))
    return p


@_clip("phone_hold", 90, True, phone=True, note="looking down at the flip phone in the left hand")
def _phone_hold_c():
    return lambda f: _phone_hold(f / 90.0)


@_clip("phone_out", 27, False, phone=True, note="left hand takes the phone from the left front pocket; wrist flick at 75% (open lid); ends = phone_hold[0]",
       events=dict(grab=0.27, flick=0.675))
def _phone_out():
    k = KeyClip(27)
    k.key(0, IDLE0)
    k.key(4, lhand=(0.315, 0.13, 1.045), lelbow=(0.9, -0.6, 0.0), lhand_rot=(-5, 10, 0), labs=0, lhab=0.5, lfing=(-0.35, 0.0, -0.95), lhn=(-0.9, -0.1, 0.3),
          head=(6, 10, 0), neck=(4, 6, 0))
    k.key(7.5, P(IDLE, neck=(6, 8, 0), head=(9, 12, 0), lsh=(2, 0), **POCKET), tan=0.3)
    k.key(9.5, P(IDLE, neck=(6, 8, 0), head=(9, 12, 0), lsh=(3, 0), **dict(POCKET, lhand=(0.250, 0.078, 0.975))), tan=0.3)
    k.key(12.5, lhand=(0.30, 0.22, 1.13), lelbow=(0.9, -0.7, -0.3), lhand_rot=(-15, 5, 0), labs=0, lhab=0, lfing=(-0.4, 0.3, -0.8), lhn=(-0.9, -0.1, 0.3),
          neck=(9, 5, 0), head=(15, 7, 0))
    n1, t1 = _phone_dirs(tilt=-32, roll=14)
    k.key(17.5, P(PHONE, lhand=_ph(0.045, -0.015, -0.06), lpalm=n1, lthumb=t1, neck=(12, 3, 0), head=(20, 4, 0)))
    n2, t2 = _phone_dirs(tilt=14, roll=-4)
    k.key(20.25, P(PHONE, lhand=_ph(0, 0.006, 0.015), lpalm=n2, lthumb=t2))            # flick peak (75%)
    k.key(23, P(PHONE, lhand=_ph(0, -0.001, -0.003)))
    k.key(27, _phone_hold(0.0))
    return k


@_clip("phone_away", 27, False, phone=True, note="starts = phone_hold[0]; wrist snap at 20% (close lid), in the pocket by 70%, ends in idle",
       events=dict(snap=0.18, pocket=0.63))
def _phone_away():
    k = KeyClip(27)
    k.key(0, _phone_hold(0.0))
    n1, t1 = _phone_dirs(tilt=12, roll=0)
    k.key(3, P(PHONE, lhand=_ph(0, 0.005, 0.010), lpalm=n1, lthumb=t1))
    n2, t2 = _phone_dirs(tilt=-34, roll=10)
    k.key(5.4, P(PHONE, lhand=_ph(0.015, -0.005, -0.045), lpalm=n2, lthumb=t2, neck=(11, 4, 0), head=(18, 6, 0)))   # snap shut (20%)
    k.key(11, lhand=(0.30, 0.24, 1.15), lelbow=(0.9, -0.7, -0.3), lhand_rot=(-15, 5, 0), labs=0, lhab=0, lfing=(-0.4, 0.3, -0.8), lhn=(-0.9, -0.1, 0.3), neck=(6, 7, 0), head=(9, 10, 0),
          spine=(1.5, 0, 0), chest=(1.0, 0, 0), lsh=(1, 0))
    k.key(16, P(IDLE, neck=(6, 8, 0), head=(9, 12, 0), lsh=(3, 0), **dict(POCKET, lhand=(0.265, 0.105, 1.015))))
    k.key(19, P(IDLE, neck=(5, 7, 0), head=(7, 10, 0), lsh=(3, 0), **dict(POCKET, lhand=(0.250, 0.078, 0.975))), tan=0.3)
    k.key(23, lhand=(0.325, 0.09, 1.02), lelbow=(0.8, -0.8, -0.1), lhand_rot=(-5, 10, 0), labs=0, lhab=0.3, lfing=(-0.2, 0, -1), lhn=(-0.9, -0.1, 0.3), neck=(0, 2, 0), head=(1, 3, 0), lsh=(1, 0))
    k.key(27, IDLE0)
    return k


# ====================================================================================================================
# PRIORITY B - combat (sword in the right hand; arm/torso motion also used as upper-body overlays)
# ====================================================================================================================
COMBAT_IDLE = P(sword=1, hips=(0, 0, -0.07), hips_rot=(3, -16, 0), spine=(2, 6, 0), chest=(2, 6, 0), neck=(-3, 2, 0), head=(-2, 3, 0),
                lfoot=(0.15, 0.16, 0), lfoot_rot=(0, 8, 0), rfoot=(-0.17, -0.18, 0), rfoot_rot=(0, -38, 0),
                lknee=(0.15, 1, 0.15), rknee=(-0.45, 1, 0.15),
                rhand=(-0.24, 0.24, 1.02), rblade=(0.14, 0.78, 0.60), relbow=(-0.6, -1, -0.4),
                lhand=(0.24, 0.24, 1.16), lelbow=(0.6, -0.6, -1), lhand_rot=(0, -10, 0))


def _combat_idle(ph):
    """Springy guard, 4 s: weight drifts between the legs, two calm breaths, the point of the sword circles slowly and dips once. ph = 0 is the chain pose CI0."""
    w = 2 * math.pi * ph; s, s2, s3 = math.sin(w), math.sin(2 * w), math.sin(3 * w); c1 = 1 - math.cos(w); c2 = 1 - math.cos(2 * w)
    p = alive(COMBAT_IDLE, (2 * ph) % 1.0, 1.3, 0.0)
    p["hips"] = (0.016 * s + 0.003 * s3, 0.014 * s2 + 0.004, -0.074 - 0.007 * c1 + 0.006 * math.sin(4 * w) * 0.6)
    p["hips_rot"] = (3 + 0.6 * s2, -16 + 2.2 * s, -1.4 * s)
    a, b = p["spine"], p["chest"]
    p["spine"] = (a[0] + 0.4 * c1, a[1] - 0.8 * s, 1.0 * s); p["chest"] = (b[0] + 0.5 * c1, b[1] - 1.0 * math.sin(w - 0.4) - 1.0 * math.sin(0.4) * math.cos(w), 0.9 * s)
    h = p["head"]; p["head"] = (h[0] - 0.5 * c1, h[1] + 1.8 * s2, -0.6 * s)
    p["rblade"] = (0.133 + 0.035 * s - 0.018 * s2, 0.78, 0.583 + 0.030 * s2 - 0.035 * c1)
    p["rhand"] = (-0.24 + 0.006 * s, 0.24 + 0.010 * s2, 1.017 + 0.008 * s2 - 0.004 * c1)
    p["lhand"] = (0.24 - 0.006 * s2, 0.24 + 0.012 * s, 1.152 + 0.010 * s2 + 0.004 * c2)
    return p


@_clip("combat_idle", 120, True, sword=True)
def _combat_idle_c():
    return lambda f: _combat_idle(f / 120.0)


CI0 = _combat_idle(0.0)
# attack_1 starts from a neutral arms-at-the-sides pose (can fire mid-run as an upper-body overlay)
A1_START = P(COMBAT_IDLE, hips=(0, 0, -0.05), hips_rot=(3, -8, 0), spine=(2, 3, 0), chest=(2, 3, 0), neck=(-3, 1, 0), head=(-2, 1, 0),
             rhand=(-0.30, 0.10, 1.02), rblade=(-0.08, 0.92, -0.36), relbow=(-0.5, -1, -0.3),
             lhand=(0.28, 0.12, 1.05), lelbow=(0.5, -1, -0.3), lhand_rot=(0, 6, 0))
A1_END = P(A1_START, hips=(0.02, 0.05, -0.07), hips_rot=(4, 10, 0), spine=(3, 10, 0), chest=(3, 11, 0), neck=(-2, -8, 0), head=(-2, -12, 0),
           rhand=(0.24, 0.28, 1.04), rhand_sp=0, rblade=(0.76, 0.28, -0.58), relbow=(-0.6, -0.6, -1),
           lhand=(0.34, -0.14, 1.05), rfoot_rot=(16, -30, 0))
A2_END = P(A1_START, hips=(-0.02, 0.0, -0.06), hips_rot=(1, -10, 0), spine=(-1, -10, 0), chest=(-2, -10, 0), neck=(0, 8, 0), head=(0, 12, 0),
           rhand=(-0.53, 0.06, 1.40), rhand_sp=0, rblade=(-0.74, -0.20, 0.64), relbow=(-0.5, -1, -0.6),
           lhand=(0.24, 0.26, 1.16))


@_clip("attack_1", 14, False, sword=True, strike=(0.30, 0.55), views=("side", "front", "top"),
       note="horizontal slash right->left; starts neutral, ends in follow-through with the sword on the left")
def _attack_1():
    k = KeyClip(14)
    k.key(0, A1_START)
    k.key(3, hips=(-0.02, -0.03, -0.06), hips_rot=(0, -14, 0), spine=(0, -10, 0), chest=(-2, -10, 0), neck=(0, 10, 0), head=(0, 14, 0),
          rhand=(-0.52, -0.05, 1.30), rhand_sp=0, rblade=(-0.50, -0.68, 0.52), relbow=(-0.5, -1, -0.6), lhand=(0.22, 0.32, 1.22), tan=0.6)
    k.key(4.2, rhand=(-0.56, 0.14, 1.31), rhand_sp=0, rblade=(-0.97, -0.18, 0.14), hips_rot=(2, -9, 0), spine=(2, -7, 0), chest=(2, -6, 0))
    k.key(6, rhand=(-0.14, 0.44, 1.27), rhand_sp=0, rblade=(-0.28, 0.95, 0.03), relbow=(-1, -0.4, -0.5),
          hips=(0.01, 0.05, -0.07), hips_rot=(5, 2, 0), spine=(3, 2, 0), chest=(3, 3, 0), neck=(-2, 0, 0), head=(-2, 0, 0), lhand=(0.32, 0.0, 1.12))
    k.key(7.7, rhand=(0.20, 0.38, 1.22), rhand_sp=0, rblade=(0.78, 0.60, -0.12),
          hips=(0.02, 0.07, -0.08), hips_rot=(6, 9, 0), spine=(4, 9, 0), chest=(4, 10, 0), neck=(-2, -8, 0), head=(-2, -12, 0),
          lhand=(0.36, -0.16, 1.08), rfoot_rot=(16, -30, 0))
    k.key(10, rhand=(0.26, 0.30, 1.08), rhand_sp=0, rblade=(0.80, 0.30, -0.50), relbow=(-0.6, -0.6, -1),
          hips_rot=(5, 12, 0), spine=(4, 12, 0), chest=(3, 13, 0), tan=0.6)
    k.key(14, A1_END)
    return k


@_clip("attack_2", 14, False, sword=True, strike=(0.25, 0.50), views=("side", "front", "top"),
       note="backhand slash left->right; starts in attack_1 end pose, ends with the sword out right/up")
def _attack_2():
    k = KeyClip(14)
    k.key(0, A1_END)
    k.key(2.5, rhand=(0.30, 0.20, 1.14), rhand_sp=0, rblade=(0.90, -0.05, -0.42), hips_rot=(3, 13, 0), spine=(2, 13, 0), chest=(2, 14, 0), tan=0.6)
    k.key(3.5, rhand=(0.27, 0.36, 1.22), rhand_sp=0, rblade=(0.95, 0.28, -0.12))
    k.key(5.2, rhand=(-0.08, 0.50, 1.30), rhand_sp=0, rblade=(0.06, 0.99, 0.08), relbow=(-0.3, -0.5, -1),
          hips=(0.0, 0.04, -0.07), hips_rot=(3, 0, 0), spine=(2, -2, 0), chest=(2, -3, 0), neck=(0, 0, 0), head=(0, 2, 0), lhand=(0.30, 0.10, 1.15))
    k.key(7, rhand=(-0.46, 0.30, 1.36), rhand_sp=0, rblade=(-0.86, 0.44, 0.26), relbow=(-0.4, -1, -0.6),
          hips_rot=(2, -8, 0), spine=(0, -9, 0), chest=(-1, -10, 0), neck=(0, 8, 0), head=(0, 12, 0), lhand=(0.26, 0.26, 1.18), rfoot_rot=(0, -38, 0))
    k.key(10, rhand=(-0.56, 0.08, 1.43), rhand_sp=0, rblade=(-0.80, -0.12, 0.58), hips_rot=(1, -12, 0), spine=(-1, -12, 0), chest=(-2, -12, 0), tan=0.6)
    k.key(14, A2_END)
    return k


@_clip("attack_3", 18, False, sword=True, strike=(0.35, 0.55), views=("side", "front", "top"),
       note="overhead -> heavy downward diagonal with a lunge; starts in attack_2 end pose, recovers to combat_idle[0]")
def _attack_3():
    k = KeyClip(18)
    k.key(0, A2_END)
    k.key(4, rhand=(-0.24, -0.04, 1.86), rhand_sp=0, rblade=(-0.18, -0.62, 0.76), relbow=(-1, -0.5, 0.2),
          hips=(-0.02, -0.04, -0.04), hips_rot=(-4, -10, 0), spine=(-3, -6, 0), chest=(-4, -6, 0), neck=(4, 8, 0), head=(4, 10, 0),
          lhand=(0.20, 0.34, 1.28), lfoot=(0.15, 0.24, 0.07), lfoot_rot=(-5, 8, 0), tan=0.7)
    k.key(6.3, rhand=(-0.20, 0.20, 1.86), rhand_sp=0, rblade=(-0.10, 0.10, 0.99),
          lfoot=(0.15, 0.44, 0.03), hips=(0, 0.06, -0.08), hips_rot=(4, -4, 0), spine=(2, -2, 0), chest=(2, -2, 0))
    k.key(8, rhand=(-0.04, 0.60, 1.42), rhand_sp=0, rblade=(0.10, 0.82, 0.56), relbow=(-0.8, -0.3, -0.8),
          lfoot=(0.15, 0.50, 0), lfoot_rot=(0, 8, 0), hips=(0.02, 0.17, -0.17), hips_rot=(14, 6, 0), spine=(8, 6, 0), chest=(6, 7, 0),
          neck=(-8, -6, 0), head=(-10, -8, 0), lhand=(0.34, -0.10, 1.10))
    k.key(9.9, rhand=(0.10, 0.64, 0.86), rhand_sp=0, rblade=(0.26, 0.86, -0.44),
          hips=(0.03, 0.21, -0.22), hips_rot=(20, 10, 0), spine=(9, 8, 0), chest=(7, 9, 0), neck=(-12, -8, 0), head=(-14, -10, 0),
          rfoot_rot=(30, -25, 0), lhand=(0.38, -0.22, 1.05))
    k.key(12.5, rhand=(0.14, 0.60, 0.78), rhand_sp=0, rblade=(0.30, 0.80, -0.52), hips=(0.03, 0.21, -0.23), lfoot=(0.15, 0.50, 0), tan=0.4)
    k.key(15.5, lfoot=(0.15, 0.32, 0.05), rfoot_rot=(8, -34, 0))
    k.key(18, CI0)
    return k


FALL_S = P(FALL, sword=1, rhand=(-0.50, 0.12, 1.40), rblade=(-0.45, 0.25, 0.86), relbow=(-0.5, -0.5, -1))


@_clip("air_attack", 15, False, sword=True, ground=False, strike=(0.30, 0.55),
       note="airborne overhead chop; starts/ends in the fall pose (sword in hand)")
def _air_attack():
    k = KeyClip(15)
    f0 = dict(_fall()(0)); f0.update(sword=(1,), rhand=FALL_S["rhand"], rblade=FALL_S["rblade"], relbow=FALL_S["relbow"])
    k.key(0, f0)
    k.key(3.5, rhand=(-0.16, -0.02, 1.90), rblade=(-0.10, -0.55, 0.83), relbow=(-1, -0.4, 0.2),
          hips_rot=(-6, 0, 0), spine=(-6, -4, 0), chest=(-6, -4, 0), neck=(6, 0, 0), head=(4, 0, 0),
          lfoot=(0.14, 0.14, 0.32), lfoot_rot=(30, 5, 0), rfoot=(-0.14, 0.0, 0.24), rfoot_rot=(35, -5, 0), lhand=(0.30, 0.32, 1.40), tan=0.7)
    k.key(4.5, rhand=(-0.14, 0.18, 1.90), rblade=(-0.06, 0.10, 0.99))
    k.key(6.4, rhand=(-0.06, 0.58, 1.56), rhand_sp=0, rblade=(0.03, 0.88, 0.47), relbow=(-0.8, -0.3, -0.8),
          hips_rot=(4, 0, 0), spine=(7, 2, 0), chest=(7, 3, 0), lfoot=(0.15, 0.10, 0.42), rfoot=(-0.15, 0.0, 0.36), lhand=(0.38, -0.08, 1.20))
    k.key(8.25, rhand=(-0.03, 0.62, 1.13), rhand_sp=0, rblade=(0.05, 0.99, -0.12), relbow=(-0.8, -0.4, -0.5),
          hips_rot=(10, 0, 0), spine=(12, 4, 0), chest=(10, 5, 0), neck=(-9, -2, 0), head=(-10, -3, 0), lhand=(0.42, -0.24, 1.18),
          lfoot=(0.15, 0.02, 0.40), rfoot=(-0.15, -0.08, 0.34))
    k.key(10.5, rhand=(-0.04, 0.60, 1.02), rhand_sp=0, rblade=(0.06, 0.95, -0.28), tan=0.5)
    k.key(15, f0)
    return k


@_clip("hit", 12, False, sword=True, note="flinch from a frontal hit; combat_idle[0] -> combat_idle[0]")
def _hit():
    k = KeyClip(12)
    k.key(0, CI0)
    k.key(2, hips=(0.01, -0.07, -0.09), hips_rot=(-6, -20, 2), spine=(-9, 4, 2), chest=(-10, 2, 2), neck=(10, 2, 0), head=(14, 3, -4),
          lhand=(0.34, 0.18, 1.22), rhand=(-0.34, 0.18, 1.00), rblade=(-0.05, 0.70, 0.71), tan=0.8)
    k.key(4.5, hips=(0.01, -0.09, -0.10), hips_rot=(-5, -19, 2), spine=(-7, 5, 2), chest=(-7, 3, 1), neck=(-8, 0, 0), head=(-12, 2, 3))
    k.key(8, hips=(0, -0.03, -0.08), hips_rot=(3, -16, 0), spine=(1, 6, 0), chest=(1, 6, 0), neck=(-2, 2, 0), head=(0, 3, 0),
          lhand=(0.26, 0.23, 1.17), rhand=(-0.25, 0.23, 1.02), rblade=(0.12, 0.78, 0.61))
    k.key(12, CI0)
    return k


BLOCK = P(COMBAT_IDLE, hips=(0, -0.02, -0.11), hips_rot=(4, -14, 0), head=(0, 3, 0),
          rhand=(-0.16, 0.36, 1.10), rblade=(0.52, 0.22, 0.82), relbow=(-0.7, -0.7, -0.8),
          lhand=(0.12, 0.22, 1.24), lelbow=(0.8, -0.5, -0.8), lhand_rot=(0, -20, 0))


def _block(ph):
    w = 2 * math.pi * ph
    p = alive(BLOCK, ph, 0.9, 0.0)
    p["rblade"] = (0.52 + 0.01 * math.sin(w - 0.8), 0.22, 0.82)
    p["hips"] = (0.004 * math.sin(w), -0.02, -0.11 - 0.004 * math.cos(w))
    return p


@_clip("block", 30, True, sword=True, note="guard: blade diagonal across the front (tip up-left), left hand braced near the chest")
def _block_c():
    return lambda f: _block(f / 30.0)


@_clip("parry", 11, False, sword=True, note="block[0] -> sharp outward flick right/up (peak ~0.1 s) -> block[0]")
def _parry():
    k = KeyClip(11)
    B0 = _block(0.0)
    k.key(0, B0)
    k.key(3, rhand=(-0.38, 0.42, 1.25), rblade=(-0.32, 0.30, 0.90), relbow=(-0.7, -0.7, -0.8), hips_rot=(4, -18, 0), spine=(2, 3, 0), chest=(1, 2, 0),
          lhand=(0.14, 0.20, 1.20), tan=0.0)
    k.key(4.5, rhand=(-0.37, 0.41, 1.24), rblade=(-0.28, 0.30, 0.91))
    k.key(11, B0)
    return k


# ====================================================================================================================
# PRIORITY C
# ====================================================================================================================
@_clip("heavy_attack", 27, False, sword=True, strike=(0.45, 0.60), views=("side", "front", "top"),
       note="wind-up (0-40%) then lunging thrust; combat_idle[0] -> combat_idle[0]")
def _heavy_attack():
    k = KeyClip(27)
    k.key(0, CI0)
    k.key(0, redge=(0.75, 0, -0.5), redge_w=0); k.key(4, redge=(0.75, 0, -0.5), redge_w=0.5); k.key(21, redge=(0.75, 0, -0.5), redge_w=0.5); k.key(27, redge=(0.75, 0, -0.5), redge_w=0)
    k.key(6, rhand=(-0.36, -0.12, 1.15), rhand_sp=0, rblade=(0.04, 0.99, 0.12), relbow=(-0.7, -1, 0.25),
          hips=(-0.03, -0.10, -0.12), hips_rot=(2, -30, 0), spine=(0, -12, 0), chest=(0, -12, 0), neck=(0, 20, 0), head=(0, 26, 0),
          lhand=(0.33, 0.42, 1.36))
    k.key(10.8, rhand=(-0.37, -0.15, 1.15), rhand_sp=0, rblade=(0.03, 0.99, 0.10), relbow=(-0.7, -1, 0.25), hips=(-0.03, -0.12, -0.13), tan=0.3)
    k.key(12.4, rhand=(-0.30, 0.14, 1.18), rhand_sp=0, rblade=(0.03, 1, 0.05), relbow=(-1, -0.6, 0.15), lhand=(0.50, 0.16, 1.16), lelbow=(0.6, -0.9, -0.5), lfoot=(0.15, 0.34, 0.05), lfoot_rot=(-5, 8, 0))
    k.key(14.5, rhand=(-0.14, 0.74, 1.21), rhand_sp=0, relbow=(-1, -0.3, 0.1), lelbow=(0.6, -1, 0.1), lfoot=(0.15, 0.55, 0), lfoot_rot=(0, 8, 0),
          hips=(0.02, 0.22, -0.20), hips_rot=(14, 14, 0), spine=(8, 10, 0), chest=(6, 12, 0), neck=(-10, -14, 0), head=(-10, -18, 0),
          lhand=(0.36, -0.25, 1.10))
    k.key(16.2, rhand=(-0.05, 1.02, 1.20), rhand_sp=0, rblade=(0.04, 1, -0.02), relbow=(-1, -0.2, 0.1),
          hips=(0.03, 0.30, -0.24), hips_rot=(18, 20, 0), spine=(8, 12, 0), chest=(6, 14, 0), rfoot_rot=(35, -30, 0))
    k.key(19, rhand=(-0.05, 1.02, 1.19), rhand_sp=0, relbow=(-1, -0.3, 0.05), rblade=(0.04, 1, -0.03), lfoot=(0.15, 0.55, 0), tan=0.3)
    k.key(23.5, lfoot=(0.15, 0.34, 0.05), rfoot_rot=(8, -36, 0))
    k.key(27, CI0)
    return k


SPR0 = _gait(0.0, _SPRINT)


@_clip("sprint_attack", 18, False, sword=True, ground=False, strike=(0.30, 0.55), views=("side", "front", "top"),
       note="leaping horizontal slash right->left out of a sprint; sprint(0) -> run(0.5) legs, sword in hand")
def _sprint_attack():
    k = KeyClip(18, ends=(0.6, 0.6))
    k.key(0, P(SPR0, sword=1, rhand=(-0.42, -0.20, 1.12), rblade=(-0.25, -0.85, -0.30), relbow=(-0.5, -1, -0.2), chest=(4, 2, 0), spine=(5, 2, 0)))
    # push off the left foot, right knee drives, blade wound up behind the right shoulder
    k.key(3.4, hips=(0, 0.04, 0.0), hips_rot=(8, -16, 0), spine=(3, -10, 0), chest=(1, -12, 0), neck=(-4, 16, 0), head=(-4, 20, 0),
          rhand=(-0.50, -0.10, 1.38), rhand_sp=0, rblade=(-0.62, -0.66, 0.42), relbow=(-0.5, -1, -0.5), lhand=(0.22, 0.38, 1.30), lelbow=(0.7, -0.6, -0.6),
          lfoot=(0.06, -0.42, 0.05), lfoot_rot=(66, 2, 0), lfoot_sp=0,
          rfoot=(-0.08, 0.22, 0.50), rfoot_sp=1, rfoot_rot=(18, -2, 0), rknee=(-0.06, 1, 0.6), tan=0.8)
    k.key(5.2, rhand=(-0.56, 0.16, 1.38), rhand_sp=0, rblade=(-0.97, -0.10, 0.18), hips_rot=(8, -9, 0), spine=(5, -6, 0), chest=(4, -7, 0))
    k.key(7.4, rhand=(-0.14, 0.52, 1.30), rhand_sp=0, rblade=(-0.24, 0.96, 0.04), relbow=(-1, -0.4, -0.5),
          hips=(0, 0.04, 0.06), hips_rot=(12, 6, 0), spine=(7, 5, 0), chest=(6, 6, 0), neck=(-9, -6, 0), head=(-9, -8, 0), lhand=(0.36, 0.0, 1.20),
          lfoot=(0.08, -0.34, 0.30), lfoot_sp=1, lfoot_rot=(66, 3, 0), rfoot=(-0.08, 0.38, 0.40), rfoot_sp=1, rfoot_rot=(4, -2, 0))
    k.key(9.6, rhand=(0.20, 0.44, 1.22), rhand_sp=0, rblade=(0.80, 0.58, -0.10),
          hips=(0, 0.04, 0.02), hips_rot=(12, 14, 0), spine=(7, 11, 0), chest=(6, 13, 0), neck=(-9, -14, 0), head=(-8, -18, 0), lhand=(0.42, -0.22, 1.16),
          lfoot=(0.08, -0.30, 0.32), lfoot_sp=1, lfoot_rot=(62, 3, 0), rfoot=(-0.08, 0.46, 0.24), rfoot_sp=1, rfoot_rot=(-4, -2, 0))
    k.key(12.5, rhand=(0.22, 0.38, 1.12), rhand_sp=0, rblade=(0.84, 0.38, -0.36), relbow=(-0.6, -0.6, -1),
          hips=(0, 0.02, -0.06), hips_rot=(10, 14, 0), spine=(6, 11, 0), chest=(5, 12, 0), lhand=(0.42, -0.20, 1.14),
          rfoot=(-0.07, 0.40, 0.08), rfoot_sp=0, rfoot_rot=(-6, -3, 0), lfoot=(0.07, -0.44, 0.34), lfoot_sp=0, lfoot_rot=(62, 3, 0))
    k.key(18, P(RUN5, sword=1, hips_rot=(4, 10, 0), spine=(3, 4, 0), chest=(3, 4, 0), neck=(-4, -7, 0), head=(-4, -9, 0),
                rhand=(0.20, 0.32, 1.06), rhand_sp=0, rblade=(0.72, 0.42, -0.55), relbow=(-0.6, -0.6, -1),
                lhand=(0.38, 0.02, 1.14), lelbow=(0.7, -0.8, -0.5)))
    return k


@_clip("dodge_back", 14, False, sword=True, note="backstep hop; combat_idle[0] -> combat_idle[0]")
def _dodge_back():
    k = KeyClip(14)
    k.key(0, CI0)
    k.key(2, hips=(0, 0.03, -0.14), hips_rot=(8, -16, 0))
    k.key(5.5, hips=(0, -0.06, 0.03), hips_rot=(-8, -16, 0), spine=(-5, 6, 0), chest=(-4, 6, 0), neck=(4, 2, 0), head=(5, 3, 0),
          lfoot=(0.15, 0.10, 0.14), lfoot_rot=(25, 8, 0), rfoot=(-0.17, -0.24, 0.10), rfoot_rot=(20, -38, 0),
          lhand=(0.34, 0.30, 1.25), rhand=(-0.30, 0.30, 1.08))
    k.key(9, hips=(0, -0.03, -0.16), hips_rot=(12, -16, 0), spine=(5, 6, 0), chest=(4, 6, 0), neck=(-6, 2, 0), head=(-6, 3, 0),
          lfoot=(0.15, 0.16, 0), lfoot_rot=(0, 8, 0), rfoot=(-0.17, -0.18, 0), rfoot_rot=(0, -38, 0), tan=0.5)
    k.key(14, CI0)
    return k


# ====================================================================================================================
# DROP ATTACKS (falling onto an enemy).  <name> = falling loop, <name>_hit = impact; frame 0 of the hit = frame 0 of the loop
# ====================================================================================================================
GRIP_L = Vector((-GRIP_OFF.x, GRIP_OFF.y, GRIP_OFF.z))         # wrist -> centre of the LEFT fist


def two_hands(Pp, w=1.0, back=0.088):
    """Left fist on the sword handle, `back` m behind the right fist (pommel side). Both thumbs point to the pommel in the
    reverse grip. w fades the left hand between its keyed pose (0) and the handle (1)."""
    if w <= 0: return Pp
    Q = dict(Pp); T = None; lh0 = Pp["lhand"]
    for _ in range(4):
        s = solve(Q); p = s["pts"]; b = p["blade"]; up = b if Pp["rflip"][0] < 90 else -b
        c = p["grip"] - b * back
        f = p["lwri"] - p["lelb"] if T is not None else c - p["lsho"]
        f = (f - up * f.dot(up)).normalized()
        n = f.cross(up)                                         # palm direction
        R = qcols(f, -up, -n)
        T = c - R @ GRIP_L
        Q["lhand"] = lh0
        plant(Q, "lhand", Vi(T), w)
        if "nofloor" not in Pp: del Q["nofloor"]                # the feet keep their floor contact
        Q["lfing"] = Vi(f); Q["lhn"] = Vi(n); Q["lhab"] = (w,)
    return Q


DROP_STAB = air(P(sword=1, rflip=180, hips=(0, -0.04, 0.02), hips_rot=(10, 0, 0), spine=(9, 0, 0), chest=(5, 0, 0), neck=(10, 0, 0), head=(16, 0, 0),
                  rhand=(-0.005, 0.47, 1.70), rhand_sp=0, rblade=(0, -0.05, 1), relbow=(-1, -0.15, -0.35),
                  lhand=(0.03, 0.45, 1.78), lhand_sp=0, lelbow=(1, -0.15, -0.35),
                  lfoot=(0.18, 0.02, 0.50), lfoot_rot=(36, 8, 0), lknee=(0.50, 1, 0.3),
                  rfoot=(-0.18, -0.15, 0.43), rfoot_rot=(46, -8, 0), rknee=(-0.55, 1, 0.2)))


def _drop_stab_pose(f):
    w = 2 * math.pi * f / 20.0; a = math.sin(w); c = math.cos(w); b = math.sin(2 * w + 0.7)
    p = alive(DROP_STAB, f / 20.0, 0.5)
    p["rhand"] = (-0.005 + 0.005 * c, 0.47 + 0.008 * a, 1.70 + 0.014 * a)
    p["rblade"] = (0.012 * math.sin(w - 0.8), -0.05 + 0.015 * math.sin(w - 1.2), 1)
    p["lfoot"] = (0.18, 0.02 + 0.018 * math.sin(w + 0.6), 0.50 + 0.014 * b)
    p["rfoot"] = (-0.18, -0.15 - 0.018 * math.sin(w + 0.6), 0.43 - 0.014 * b)
    p["hips_rot"] = (10 + 0.9 * math.sin(w - 0.5), 1.2 * a, 0); p["spine"] = (9 - 0.8 * a, -0.6 * a, 0)
    return p


@_clip("drop_stab", 20, True, sword=True, ground=False, note="falling, reverse grip with both hands, blade straight down between the knees")
def _drop_stab():
    return lambda f: two_hands(_drop_stab_pose(f))


@_clip("drop_stab_hit", 26, False, sword=True, impact=(0.115, 0.35), views=("side", "front", "top"),
       note="impact f3; kneels on the target f5-f9, twists, pulls out, flips the sword back to the normal grip; ends in combat_idle[0]")
def _drop_stab_hit():
    k = KeyClip(26, ends=(1.0, 0.0))
    k.key(0, _drop_stab_pose(0))
    k.key(1.4, rhand=(-0.005, 0.54, 1.56), rhand_sp=0, hips_rot=(12, 0, 0))
    KN = dict(lfoot=(0.17, 0.26, 0), lfoot_sp=0, lfoot_rot=(0, 10, 0), lknee=(0.30, 1, 0.3),
              rfoot=(-0.16, -0.36, 0), rfoot_sp=0, rfoot_rot=(58, -8, 0), rknee=(-0.25, 1, -0.3))
    k.key(3, hips=(0, -0.05, -0.28), hips_rot=(11, 0, 0), spine=(9, 0, 0), chest=(7, 0, 0), neck=(10, 0, 0), head=(12, 0, 0),
          rhand=(-0.005, 0.55, 1.17), rhand_sp=0, rblade=(0, -0.26, 1), relbow=(-1, -0.4, -0.25), lhand=(0.03, 0.50, 1.25), lhand_sp=0, lelbow=(1, -0.4, -0.25), **KN)
    k.key(5, hips=(0, -0.05, -0.43), hips_rot=(11, 0, 0), spine=(13, 0, 0), chest=(10, 0, 0), neck=(10, 0, 0), head=(12, 0, 0),
          rhand=(-0.005, 0.55, 1.04), rhand_sp=0, rblade=(0, -0.30, 1), **dict(KN, rfoot_rot=(66, -8, 0)), tan=0.0)
    k.key(9, hips=(0, -0.05, -0.425), hips_rot=(10, 0, 0), spine=(12, 0, 0), chest=(9, 0, 0), neck=(11, 0, 0), head=(13, 0, 0),
          rhand=(-0.005, 0.55, 1.045), rhand_sp=0, rblade=(0, -0.29, 1), relbow=(-1, -0.4, -0.25), tan=0.0)
    # twist: the torso wrings, the pommel leads to the right
    k.key(11.5, hips=(-0.01, -0.06, -0.40), hips_rot=(10, -10, 0), spine=(9, -9, 0), chest=(6, -9, 0), neck=(9, 8, 0), head=(11, 10, 0),
          rhand=(-0.07, 0.54, 1.11), rhand_sp=0, rblade=(-0.18, -0.26, 1), **dict(KN, rfoot_rot=(64, -8, 0)))
    # rip it out up and to the right, legs start to push
    k.key(15, hips=(-0.01, -0.06, -0.24), hips_rot=(12, -18, 0), spine=(3, -6, 0), chest=(0, -6, 0), neck=(0, 9, 0), head=(4, 11, 0),
          rhand=(-0.24, 0.48, 1.40), rhand_sp=0, rblade=(-0.22, -0.34, 1), relbow=(-1, -0.4, -0.5), lhand=(0.10, 0.40, 1.42), lhand_sp=0, lelbow=(0.8, -0.5, -0.5),
          lfoot=(0.165, 0.22, 0), rfoot=(-0.165, -0.33, 0.02), rfoot_rot=(46, -18, 0), rflip=180)
    k.key(17.5, rflip=150, rhand=(-0.28, 0.44, 1.34), rhand_sp=0, rblade=(-0.15, 0.10, 1))
    # the sword swings forward around the fist into the normal grip
    k.key(20, hips=(0, -0.02, -0.12), hips_rot=(5, -18, 0), spine=(1, 5, 0), chest=(0, 5, 0), neck=(-2, 3, 0), head=(0, 5, 0),
          rflip=50, rhand=(-0.28, 0.34, 1.20), rhand_sp=0, rblade=(0.02, 0.45, 0.88), lhand=(0.22, 0.30, 1.24), lhand_sp=0,
          lfoot=(0.155, 0.17, 0), rfoot=(-0.17, -0.22, 0.045), rfoot_rot=(20, -34, 0))
    k.key(22, rflip=0, rhand=(-0.26, 0.27, 1.06), rhand_sp=0, rblade=(0.12, 0.74, 0.62))
    k.key(26, CI0)
    k.key(26, rflip=0)
    k.post = lambda f, p: two_hands(p, 1 - smooth((f - 14.0) / 3.5))
    return k


DROP_STOMP = air(P(hips=(0, -0.03, -0.07), hips_rot=(4, 0, 0), spine=(7, 0, 0), chest=(4, 0, 0), neck=(4, 0, 0), head=(10, 0, 0),
                   lfoot=(0.085, 0.13, 0.11), lfoot_rot=(-6, 4, 0), rfoot=(-0.085, 0.13, 0.11), rfoot_rot=(-6, -4, 0),
                   lknee=(0.10, 1, 0.3), rknee=(-0.10, 1, 0.3),
                   lhand=(0.52, 0.06, 1.74), rhand=(-0.52, 0.02, 1.70), lelbow=(0.5, -0.6, -1), relbow=(-0.5, -0.6, -1),
                   lhand_rot=(0, 8, 0), rhand_rot=(0, 8, 0)))


def _drop_stomp_pose(f):
    w = 2 * math.pi * f / 20.0; a = math.sin(w); c = math.cos(w); b = math.sin(2 * w + 0.8)
    p = alive(DROP_STOMP, f / 20.0, 0.5)
    p["lhand"] = (0.52 + 0.015 * c, 0.06 + 0.025 * a, 1.74 + 0.035 * a + 0.01 * b)
    p["rhand"] = (-0.52 - 0.015 * c, 0.02 - 0.025 * a, 1.70 - 0.035 * a + 0.01 * b)
    p["lfoot"] = (0.085, 0.13 + 0.008 * a, 0.11 + 0.010 * b); p["rfoot"] = (-0.085, 0.13 - 0.008 * a, 0.11 - 0.010 * b)
    p["hips_rot"] = (4 + 0.8 * b, -1.5 * a, 0); p["chest"] = (4, 1.5 * a, 0)
    return p


@_clip("drop_stomp", 20, True, ground=False, note="falling with both feet together, soles first, arms up and out")
def _drop_stomp():
    return _drop_stomp_pose


@_clip("drop_stomp_hit", 14, False, ground=False, impact=(0.0, 0.3), note="soles on the target (root height) f1-f6, deepest f3, push-off f5-f7; ends in the last pose of jump")
def _drop_stomp_hit():
    k = KeyClip(14, ends=(1.0, 0.0))
    k.key(0, _drop_stomp_pose(0))
    S = dict(lfoot_sp=0, rfoot_sp=0)
    k.key(1, lfoot=(0.09, 0.08, 0), rfoot=(-0.09, 0.08, 0), lfoot_rot=(0, 5, 0), rfoot_rot=(0, -5, 0), hips=(0, -0.05, -0.17), **S)
    k.key(2, lhand=(0.58, 0.0, 1.42), rhand=(-0.58, -0.03, 1.40), lelbow=(0.3, -0.8, -0.3), relbow=(-0.3, -0.8, -0.3),
          lhand_rot=(0, 14, 0), rhand_rot=(0, 14, 0))
    k.key(3, hips=(0, -0.13, -0.42), hips_rot=(30, 0, 0), spine=(14, 0, 0), chest=(9, 0, 0), neck=(-12, 0, 0), head=(-10, 0, 0),
          lfoot=(0.09, 0.06, 0), rfoot=(-0.09, 0.06, 0), lknee=(0.2, 1, 0.15), rknee=(-0.2, 1, 0.15), tan=0.3, **S)
    # the arms arrive late at the bottom, then lead the spring
    k.key(4.3, lhand=arm_fk(1, -22, 30, 25), rhand=arm_fk(-1, -22, 30, 25), lelbow=arm_pole(1, -22, 30, 25), relbow=arm_pole(-1, -22, 30, 25),
          lhand_rot=(0, 0, 0), rhand_rot=(0, 0, 0), tan=0.5)
    k.key(6.3, hips=(0, 0.0, 0.035), hips_rot=(4, 0, 0), spine=(-1, 0, 0), chest=(-4, 0, 0), neck=(0, 0, 0), head=(-2, 0, 0),
          lfoot=(0.09, 0.05, 0.0), rfoot=(-0.09, 0.05, 0.0), lfoot_rot=(54, 5, 0), rfoot_rot=(54, -5, 0), lknee=(0.1, 1, 0.15), rknee=(-0.1, 1, 0.15), **S)
    k.key(6.7, lhand=(0.34, 0.40, 1.40), rhand=(-0.34, 0.40, 1.40), lelbow=(0.8, -0.5, -0.6), relbow=(-0.8, -0.5, -0.6))
    k.key(8.5, hips=(0, 0.01, 0.06), hips_rot=(-3, 0, 0), spine=(-6, 0, 0), chest=(-7, 0, 0), neck=(3, 0, 0), head=(0, 0, 0),
          lfoot=(0.09, -0.05, 0.01), rfoot=(-0.09, -0.08, 0.01), lfoot_rot=(64, 5, 0), rfoot_rot=(66, -5, 0), lfoot_sp=1, rfoot_sp=1)
    k.key(9.3, lhand=(0.28, 0.30, 1.89), rhand=(-0.31, 0.26, 1.85), lelbow=(1, -0.2, -0.3), relbow=(-1, -0.2, -0.3))
    k.key(14, RISE)
    return k


DROP_AXE = air(P(hips=(0, 0.02, 0.0), hips_rot=(-16, 8, 0), spine=(3, -4, 0), chest=(5, -5, 0), neck=(8, -1, 0), head=(12, -1, 0),
                 rfoot=(-0.07, 0.73, 1.22), rfoot_rot=(-112, -3, 0), rknee=(-0.25, -0.3, 1),
                 lfoot=(0.11, -0.22, 0.13), lfoot_rot=(34, 6, 0), lknee=(0.2, 1, 0.2),
                 lhand=(0.50, 0.24, 1.52), rhand=(-0.56, -0.22, 1.30), lelbow=(0.5, -0.5, -1), relbow=(-0.5, -0.8, -0.8)))


def _drop_axe_pose(f):
    w = 2 * math.pi * f / 20.0; a = math.sin(w); c = math.cos(w); b = math.sin(2 * w + 0.8)
    p = alive(DROP_AXE, f / 20.0, 0.5)
    p["lhand"] = (0.50 + 0.015 * c, 0.24 + 0.02 * a, 1.52 + 0.03 * a); p["rhand"] = (-0.56 - 0.015 * c, -0.22 - 0.02 * a, 1.30 - 0.03 * a)
    p["rfoot_rot"] = (-112 + 2 * b, -3, 0); p["rfoot"] = (-0.07, 0.73, 1.22 + 0.014 * a)
    p["lfoot"] = (0.11, -0.22 + 0.02 * math.sin(w + 0.6), 0.13 + 0.012 * b)
    p["hips_rot"] = (-16 + 0.8 * b, 8 - 1.2 * a, 0)
    return p


@_clip("drop_axe", 20, True, ground=False, note="falling with the right leg raised high in front (heel leading), left leg trailing")
def _drop_axe():
    return _drop_axe_pose


@_clip("drop_axe_hit", 22, False, impact=(0.05, 0.19), note="right heel whips down (through hip height f2, floor f4), low wide crouch f6-f8, ends in idle")
def _drop_axe_hit():
    k = KeyClip(22, ends=(1.0, 0.0))
    k.key(0, _drop_axe_pose(0))
    k.key(2, hips=(0, 0.02, -0.06), hips_rot=(0, 4, 0), spine=(10, -4, 0), chest=(8, -4, 0), neck=(0, 0, 0), head=(4, 0, 0),
          rfoot=ank(-0.09, 0.83, 0.74, (-84, -4, 0)), rfoot_sp=0, rfoot_rot=(-84, -4, 0), rknee=(-0.25, 0.3, 1),
          lfoot=(0.16, -0.24, 0.08), lfoot_sp=0, lfoot_rot=(40, 16, 0), lknee=(0.4, 1, 0.2),
          lhand=(0.52, 0.14, 1.60), rhand=(-0.54, -0.10, 1.46))
    k.key(3, rfoot=ank(-0.11, 0.73, 0.35, (-50, -6, 0)), rfoot_sp=0, rfoot_rot=(-50, -6, 0), hips=(0, 0.05, -0.14))
    k.key(4, hips=(0, 0.08, -0.24), hips_rot=(17, 0, 0), spine=(15, -4, 0), chest=(11, -4, 0), neck=(-10, 2, 0), head=(-9, 2, 0),
          rfoot=(-0.14, 0.54, 0), rfoot_sp=0, rfoot_rot=(-18, -10, 0), rknee=(-0.25, 1, 0.3),
          lfoot=(0.20, -0.27, 0), lfoot_sp=0, lfoot_rot=(32, 30, 0), lknee=(0.5, 1, 0.1),
          lhand=(0.52, 0.04, 1.38), rhand=(-0.52, 0.10, 1.38), tan=0.6)
    k.key(5, rfoot_rot=(0, -12, 0), rfoot=(-0.145, 0.54, 0), rfoot_sp=0)
    k.key(6.5, hips=(0, 0.13, -0.43), hips_rot=(29, 0, 0), spine=(16, -3, 0), chest=(12, -3, 0), neck=(-17, 2, 0), head=(-18, 2, 0),
          rfoot=(-0.145, 0.54, 0), rfoot_rot=(0, -12, 0), lfoot=(0.20, -0.27, 0), lfoot_rot=(40, 30, 0),
          lhand=(0.50, -0.10, 1.08), rhand=(-0.44, 0.26, 1.10), lelbow=(0.6, -0.8, -0.5), relbow=(-0.7, -0.7, -0.4), tan=0.0)
    k.key(9, hips=(0, 0.12, -0.41), hips_rot=(27, 0, 0), rfoot=(-0.145, 0.54, 0), rfoot_rot=(0, -12, 0), lfoot=(0.20, -0.27, 0), lfoot_rot=(39, 30, 0), tan=0.6)
    # the front foot pushes back, then the rear foot steps in
    k.key(13, hips=(0.03, 0.01, -0.20), hips_rot=(15, 1, 0), spine=(8, -1, 0), chest=(5, -1, 0), neck=(-10, 0, 0), head=(-9, 0, 0),
          rfoot=(-0.13, 0.26, 0.05), rfoot_rot=(-5, -11, 0), lfoot=(0.20, -0.27, 0), lfoot_rot=(26, 20, 0),
          lhand=(0.38, 0.02, 1.02), rhand=(-0.36, 0.14, 1.03))
    k.key(16.5, rfoot=IDLE["rfoot"], rfoot_rot=IDLE["rfoot_rot"], hips=(-0.015, -0.005, -0.09), hips_rot=(7, 0, 0), lfoot=(0.14, -0.14, 0.05), lfoot_rot=(20, 12, 0))
    k.key(19.5, lfoot=IDLE["lfoot"], lfoot_rot=IDLE["lfoot_rot"])
    k.key(22, IDLE)
    return k


# ====================================================================================================================
# COMBO CHAIN (default attack), air swings, twist slashes, draw from / return to the floating sword behind the back
# ====================================================================================================================
# All hand keys are in chest space (rhand_sp = 1) unless noted, so the sweep is hips + spine + chest + arm + wrist and still
# reads when only Spine and above is played over the run cycle.
def _dirv(yaw, out=0.0):
    """Unit vector (l, f) of a heading: yaw + = left."""
    a = math.radians(yaw); return math.sin(a), math.cos(a)


def _plane(u, v=(0, 1, 0)):
    """Sweep plane: angle -> blade direction cos*u + sin*v (u, v need not be unit)."""
    u = Vector(u).normalized(); v = Vector(v); v = (v - u * v.dot(u)).normalized()
    return lambda a: tuple(u * math.cos(math.radians(a)) + v * math.sin(math.radians(a)))


def _arc(k, pl, rows, **kw):
    """Blade direction on a sweep plane: rows (frame, angle[, tangent]) keyed on every frame, so the tip runs on a clean arc."""
    tr = Track(rows); a, b = rows[0][0], rows[-1][0]
    for f in sorted({a, b} | {x for x in range(int(math.ceil(a)), int(b) + 1)}):
        k.key(f, rblade=pl(float(tr(f)[0])), **kw)


def _feet(k, sd, rows):
    """Foot track by the BALL of the foot: rows (frame, left, fwd, yaw, pitch, lift[, tan]); the ball stays where it is while the
    foot pivots. Tangents default to 0 (planted)."""
    tr = Track([(r[0], r[1:6], r[6] if len(r) > 6 else 0.0) for r in rows])
    for f in range(int(rows[0][0]), int(rows[-1][0]) + 1):
        x, y, yaw, pit, up = (float(c) for c in tr(f)); d = _dirv(yaw)
        k.key(f, **{sd + "foot": (x - 0.15 * d[0], y - 0.15 * d[1], max(up, 0.0)), sd + "foot_rot": (pit, yaw, 0), sd + "foot_sp": 0})


def _ball(foot, rot):
    d = _dirv(rot[1]); return foot[0] + 0.15 * d[0], foot[1] + 0.15 * d[1]


_BL = _ball(CI0["lfoot"], CI0["lfoot_rot"]); _BR = _ball(CI0["rfoot"], CI0["rfoot_rot"])

C1_END = P(CI0, hips=(0.02, 0.05, -0.10), hips_rot=(6, 14, 0), spine=(5, 13, 2), chest=(4, 15, 2), neck=(-5, -12, 0), head=(-5, -18, 0),
           rhand=(0.12, 0.38, 1.12), rblade=(0.72, 0.38, -0.58), relbow=(-1, 0.2, 0.35),
           lhand=(0.38, -0.10, 1.10), lelbow=(0.6, -1, -0.3), rfoot_rot=(20, -28, 0))
C2_END = P(CI0, hips=(-0.03, -0.02, -0.11), hips_rot=(5, -24, 0), spine=(4, -13, -2), chest=(3, -15, -2), neck=(-3, 14, 0), head=(-3, 20, 0),
           rhand=(-0.50, 0.04, 1.10), rblade=(-0.72, -0.36, -0.50), relbow=(-0.2, -0.8, -0.8),
           lhand=(0.22, 0.34, 1.20), lelbow=(0.7, -0.7, -0.7))
C3_END = P(CI0, hips=(0.02, 0.04, -0.05), hips_rot=(0, 16, 0), spine=(-3, 11, 2), chest=(-4, 13, 2), neck=(2, -12, 0), head=(1, -18, 0),
           rhand=(0.13, 0.34, 1.62), rblade=(0.66, -0.10, 0.74), relbow=(-0.6, 0.2, -1),
           lhand=(0.40, -0.06, 1.12), lelbow=(0.6, -1, -0.3), rfoot_rot=(20, -28, 0))
C4_END = P(CI0, hips=(0.02, 0.02, -0.16), hips_rot=(9, 18, 0), spine=(6, 13, 2), chest=(4, 15, 2), neck=(-7, -13, 0), head=(-6, -20, 0),
           rhand=(0.15, 0.37, 1.20), rblade=(0.95, 0.10, -0.25), relbow=(-1, 0.1, -0.2),
           lhand=(0.40, -0.10, 1.08), lelbow=(0.6, -1, -0.3), rfoot_rot=(20, -28, 0))
C5_END = P(CI0, hips=(-0.03, -0.03, -0.20), hips_rot=(10, -24, 0), spine=(7, -13, -2), chest=(5, -15, -2), neck=(-8, 14, 0), head=(-8, 20, 0),
           rhand=(-0.50, 0.08, 1.08), rblade=(-0.85, -0.35, -0.30), relbow=(-0.2, -0.8, -0.8),
           lhand=(0.22, 0.34, 1.16), lelbow=(0.7, -0.7, -0.7))


def _planted(p):
    """Feet turned on the balls of the combat_idle stance (so the whole chain shares two fixed contact points)."""
    q = dict(p)
    for s, b in (("l", _BL), ("r", _BR)):
        d = _dirv(p[s + "foot_rot"][1]); q[s + "foot"] = (b[0] - 0.15 * d[0], b[1] - 0.15 * d[1], 0)
    return q


C1_END, C2_END, C3_END, C4_END, C5_END = map(_planted, (C1_END, C2_END, C3_END, C4_END, C5_END))


def _stance(k, p, f):
    """Ball-track row for both feet of a pose at frame f."""
    return tuple((f,) + _ball(p[s + "foot"], p[s + "foot_rot"]) + (p[s + "foot_rot"][1], p[s + "foot_rot"][0], p[s + "foot"][2]) for s in "lr")


def _chain(n, a, b):
    """KeyClip from pose a to pose b with planted feet (ball tracks) at both ends; returns (clip, left rows, right rows)."""
    k = KeyClip(n); k.key(0, a); k.key(n, b)
    l0, r0 = _stance(k, a, 0); l1, r1 = _stance(k, b, n)
    return k, [l0, l1], [r0, r1]


@_clip("combo_1", 14, False, sword=True, strike=(0.28, 0.54), sweep="top right -> bottom left", views=("back", "side", "top"),
       note="fast diagonal cut; combo_idle[0] -> low left")
def _combo_1():
    k, L, R = _chain(14, CI0, C1_END)
    k.key(3, hips=(-0.03, -0.04, -0.06), hips_rot=(-1, -28, 0), spine=(-3, -11, -3), chest=(-5, -15, -4), neck=(3, 17, 0), head=(2, 24, 0),
          lhand=(0.20, 0.38, 1.34), lelbow=(0.8, -0.5, -0.7))
    k.key(4, hips=(-0.01, 0.01, -0.07), hips_rot=(2, -17, 0), spine=(0, -7, -2), chest=(-3, -11, -2))
    k.key(5, hips=(0.01, 0.06, -0.10), hips_rot=(6, -2, 0), spine=(5, 3, 0), chest=(3, 1, 0), neck=(-3, 4, 0), head=(-4, 4, 0), lhand=(0.32, 0.18, 1.24))
    k.key(6.5, hips=(0.03, 0.09, -0.13), hips_rot=(9, 12, 0), spine=(9, 12, 3), chest=(8, 14, 3), neck=(-8, -11, 0), head=(-8, -16, 0))
    k.key(8.5, hips=(0.03, 0.09, -0.14), hips_rot=(10, 18, 0), spine=(8, 16, 3), chest=(7, 20, 3), neck=(-9, -15, 0), head=(-8, -23, 0),
          lhand=(0.40, -0.18, 1.12), lelbow=(0.6, -1, -0.3))
    for f, p in ((1.5, (-0.34, 0.20, 1.36)), (3, (-0.42, 0.06, 1.66)), (4, (-0.40, 0.24, 1.68)), (5, (-0.20, 0.50, 1.48)), (6, (0.03, 0.52, 1.24)),
                 (7, (0.10, 0.42, 1.14)), (8.5, (0.12, 0.38, 1.10))):
        k.key(f, rhand=p)
    for f, e in ((3, (-0.4, 0.1, -1)), (5, (-0.4, 0, -1)), (6, (-0.6, 0.0, -1)), (7, (-1, 0.1, -0.3)), (8, (-1, 0.3, 0.0)), (10, (-1, 0.2, 0.35))): k.key(f, relbow=e)
    k.key(0, redge=(0, 1, 0), redge_w=0); k.key(14, redge=(0, 1, 0), redge_w=0)          # forearm rolls over in steps
    for f, e, w in ((4, (0, 1, 0), 0), (5, (1.2, -0.8, -0.2), 0.4), (6, (-0.3, -0.1, -0.8), 0.38), (7, (-1.3, 1.1, -0.3), 0.5), (8, (0.5, 0.9, -2.1), 0.5), (10, (0, 1, 0), 0)): k.key(f, redge=e, redge_w=w)
    k.key(1.5, rblade=(-0.15, 0.25, 0.95))
    _arc(k, _plane((-0.55, 0, 0.83)), [(3, -42), (4, -8), (5, 50), (6, 104), (7, 144), (8, 164), (9, 171)])
    R[1:1] = [(3,) + _BR + (-38, 0, 0), (7,) + _BR + (-26, 26, 0)]
    _feet(k, "l", L); _feet(k, "r", R)
    return k


@_clip("combo_2", 14, False, sword=True, strike=(0.28, 0.54), sweep="left -> right, horizontal, chest height", views=("back", "side", "top"),
       note="wide backhand swing, hips and shoulders lead")
def _combo_2():
    k, L, R = _chain(14, C1_END, C2_END); H = _plane((1, 0, 0))
    k.key(1.5, relbow=(-1, 0.25, 0.3))
    k.key(3, hips=(0.03, 0.00, -0.12), hips_rot=(4, 26, 0), spine=(3, 17, 2), chest=(2, 20, 2), neck=(-4, -17, 0), head=(-3, -26, 0),
          lhand=(0.40, -0.16, 1.14), lelbow=(0.6, -1, -0.3))
    k.key(4, hips_rot=(5, 15, 0), spine=(4, 14, 1), chest=(3, 18, 1), hips=(0.02, 0.03, -0.12))
    k.key(5, hips_rot=(5, -2, 0), spine=(4, 4, 0), chest=(3, 6, 0), hips=(0, 0.05, -0.12), neck=(-4, -3, 0), head=(-4, -4, 0), lhand=(0.40, 0.00, 1.16))
    k.key(6.5, hips_rot=(5, -20, 0), spine=(3, -12, -2), chest=(2, -13, -2), hips=(-0.02, 0.03, -0.12), neck=(-3, 13, 0), head=(-3, 18, 0), lhand=(0.30, 0.24, 1.20))
    k.key(8.5, hips_rot=(4, -29, 0), spine=(2, -17, -3), chest=(1, -20, -3), hips=(-0.03, 0.01, -0.11), neck=(-2, 18, 0), head=(-2, 27, 0),
          lhand=(0.20, 0.36, 1.24), lelbow=(0.7, -0.7, -0.7))
    for f, p in ((3, (0.20, 0.30, 1.30)), (4, (0.17, 0.42, 1.33)), (5, (-0.04, 0.58, 1.36)), (6, (-0.34, 0.52, 1.37)), (7, (-0.56, 0.28, 1.37)), (8.5, (-0.62, 0.06, 1.34))):
        k.key(f, rhand=p)
    for f, e in ((3, (-1, 0.2, -0.1)), (5, (-1, -0.1, -0.2)), (7, (-0.2, -0.8, -0.8))): k.key(f, relbow=e)
    k.key(0, redge=(0, 1, 0), redge_w=0); k.key(14, redge=(0, 1, 0), redge_w=0)          # forearm rolls over in steps
    for f, e, w in ((4, (0, 1, 0), 0), (5, (-1.3, -0.7, -0.3), 1), (6, (0.3, 0.7, -0.9), 0.8), (7, (0, 1, 0), 0)): k.key(f, redge=e, redge_w=w)
    k.key(6, relbow=(-0.9, 0.0, -0.4))
    _arc(k, H, [(3, -28), (4, -8), (5, 46), (6, 112), (7, 162), (8, 188), (9, 196)])
    L[1:1] = [(3,) + _BL + (14, 0, 0), (6,) + _BL + (2, 0, 0)]
    R[1:1] = [(3,) + _BR + (-26, 24, 0), (6.5,) + _BR + (-38, 0, 0)]
    _feet(k, "l", L); _feet(k, "r", R)
    return k


@_clip("combo_3", 14, False, sword=True, strike=(0.28, 0.54), sweep="low right -> high left", views=("back", "side", "top"),
       note="rising cut, the body unwinds upwards")
def _combo_3():
    k, L, R = _chain(14, C2_END, C3_END)
    k.key(3, hips=(-0.04, -0.03, -0.20), hips_rot=(13, -30, 0), spine=(9, -14, -4), chest=(7, -17, -4), neck=(-12, 18, 0), head=(-12, 26, 0),
          lhand=(0.20, 0.38, 1.22))
    k.key(4, hips=(-0.02, 0.01, -0.19), hips_rot=(11, -18, 0), spine=(7, -10, -2), chest=(5, -13, -3))
    k.key(5, hips=(0.0, 0.06, -0.13), hips_rot=(6, -2, 0), spine=(2, -1, 0), chest=(0, -1, 0), neck=(-4, 2, 0), head=(-5, 4, 0), lhand=(0.34, 0.20, 1.20))
    k.key(6.5, hips=(0.02, 0.08, -0.05), hips_rot=(-1, 14, 0), spine=(-6, 10, 3), chest=(-8, 12, 4), neck=(5, -10, 0), head=(3, -14, 0))
    k.key(8.5, hips=(0.03, 0.07, -0.01), hips_rot=(-4, 22, 0), spine=(-8, 14, 4), chest=(-10, 18, 5), neck=(8, -15, 0), head=(5, -22, 0),
          lhand=(0.42, -0.16, 1.10), lelbow=(0.6, -1, -0.3))
    for f, p in ((3, (-0.44, -0.04, 1.06)), (4, (-0.40, 0.16, 1.02)), (5, (-0.22, 0.48, 1.12)), (6, (0.02, 0.58, 1.38)), (7, (0.14, 0.46, 1.62)), (8.5, (0.17, 0.34, 1.72))):
        k.key(f, rhand=p)
    for f, e in ((3, (0.0, -0.7, -1)), (5, (-0.4, -0.2, -1)), (7, (-0.8, 0.0, -1))): k.key(f, relbow=e)
    _arc(k, _plane((-0.66, 0, -0.75)), [(3, -58), (4, -22), (5, 40), (6, 108), (7, 156), (8, 180), (9, 188)])
    L[1:1] = [(3,) + _BL + (8, 0, 0), (8,) + _BL + (12, 14, 0)]
    R[1:1] = [(3,) + _BR + (-38, 0, 0), (7.5,) + _BR + (-22, 42, 0)]
    _feet(k, "l", L); _feet(k, "r", R)
    return k


@_clip("combo_4", 19, False, sword=True, strike=(0.26, 0.66), sweep="360 deg, counter-clockwise from above (right -> front -> left)", views=("back", "side", "top"),
       note="spinning swing: the hips turn +360 deg (to his left), steps: right foot round the left one, left foot, right foot")
def _combo_4():
    E = dict(C4_END); k = KeyClip(19); k.key(0, C3_END)
    yaw = Track([(0, 16), (1.5, 20), (3, 58), (5, 142), (7, 232), (9, 312), (11, 364), (13, 384), (19, 378)])
    k.key(19, {n: v for n, v in E.items() if n not in ("hips_rot", "lknee", "rknee")})
    pit = Track([(0, 0), (3, 5), (6, 6), (10, 9), (19, 9)])
    for f in range(20):
        y = float(yaw(f)[0]); k.key(f, hips_rot=(float(pit(f)[0]), y, 0))
        if 0 < f < 19:                                                # knees point with the pelvis
            g = y - 18 * smooth((f - 9) / 8.0) - 16 * (1 - smooth(f / 4.0)); d = _dirv(g); l = (d[1], -d[0])
            k.key(f, lknee=tuple(d[i] + 0.20 * l[i] for i in (0, 1)) + (0.15,), rknee=tuple(d[i] - 0.38 * l[i] for i in (0, 1)) + (0.15,))
    k.key(19, lknee=E["lknee"], rknee=E["rknee"])
    k.key(3, hips=(0.07, 0.11, -0.10), spine=(0, -10, -2), chest=(-2, -12, -3), neck=(0, 10, 0), head=(0, 24, 0), lhand=(0.14, 0.26, 1.28), lelbow=(0.9, -0.5, -0.6))
    k.key(5, hips=(0.09, 0.09, -0.13), spine=(3, -16, -3), chest=(1, -19, -4), neck=(-2, 18, 0), head=(-2, 34, 0))
    k.key(7.5, hips=(0.07, 0.02, -0.13), spine=(4, -11, -2), chest=(3, -13, -2), neck=(-3, 14, 0), head=(-3, 30, 0), lhand=(0.12, 0.25, 1.26))
    k.key(10, hips=(0.03, 0.04, -0.15), spine=(6, 7, 1), chest=(5, 8, 1), neck=(-6, -2, 0), head=(-5, -4, 0), lhand=(0.34, 0.10, 1.20), lelbow=(0.7, -0.9, -0.4))
    k.key(12.5, hips=(0.03, 0.06, -0.18), spine=(7, 16, 3), chest=(6, 21, 3), neck=(-8, -15, 0), head=(-7, -24, 0), lhand=(0.44, -0.18, 1.12), lelbow=(0.6, -1, -0.3))
    for f, p in ((1.5, (0.00, 0.32, 1.80)), (3, (-0.34, 0.16, 1.72)), (4.5, (-0.58, 0.06, 1.47)), (6, (-0.66, 0.12, 1.38)), (8, (-0.60, 0.26, 1.35)), (9.5, (-0.38, 0.50, 1.33)),
                 (11, (-0.04, 0.58, 1.30)), (12.3, (0.17, 0.44, 1.26)), (14, (0.22, 0.35, 1.22))):
        k.key(f, rhand=p)
    for f, e in ((3, (-0.7, 0.3, -0.8)), (6, (0.0, -0.2, -1)), (9, (-0.2, 0, -1)), (10.5, (-0.5, 0, -1)), (12, (-1, 0.0, -0.5)), (14, (-1, 0.1, -0.2))): k.key(f, relbow=e)
    k.key(1.5, rblade=(0.25, -0.45, 0.86)); k.key(3, rblade=(-0.62, -0.50, 0.60))
    _arc(k, _plane((1, 0, 0.04), (0, 1, 0.2)), [(4.5, 200), (6, 190), (8, 172), (9, 152), (10, 118), (11, 72), (12, 30), (13, 4), (14, -8), (15, -8)])
    _feet(k, "l", [(0,) + _BL + (8, 0, 0), (2,) + _BL + (24, 14, 0), (6, _BL[0], _BL[1], 128, 22, 0), (8, 0.02, 0.18, 232, 20, 0.07, 1.0), (10.5, _BL[0] + 0.01, _BL[1] + 0.02, 360, 0, 0),
                   (19,) + _BL + (368, 0, 0)])
    _feet(k, "r", [(0,) + _BR + (-28, 20, 0), (1.5,) + _BR + (-10, 38, 0.02), (3.5, -0.02, 0.52, 80, 15, 0.10, 1.0), (6, 0.28, -0.14, 186, 8, 0), (10, 0.28, -0.14, 292, 24, 0),
                   (11.6, 0.00, -0.22, 318, 22, 0.05, 1.0), (13.5,) + _BR + (332, 20, 0), (19,) + _BR + (332, 20, 0)])
    return k


@_clip("combo_5", 14, False, sword=True, strike=(0.28, 0.54), sweep="left -> right, knee / thigh height", views=("back", "side", "top"),
       note="quick low swing out of a deep stance")
def _combo_5():
    k, L, R = _chain(14, C4_END, C5_END)
    k.key(2.8, hips=(0.03, -0.06, -0.30), hips_rot=(20, 24, 0), spine=(13, 16, 2), chest=(10, 18, 2), neck=(-20, -15, 0), head=(-18, -24, 0),
          lhand=(0.42, -0.14, 1.16), lelbow=(0.6, -1, -0.1))
    k.key(4, hips=(0.02, -0.06, -0.33), hips_rot=(24, 13, 0), spine=(15, 11, 1), chest=(12, 15, 1))
    k.key(5, hips=(0, -0.05, -0.34), hips_rot=(25, -2, 0), spine=(15, 2, 0), chest=(12, 4, 0), neck=(-24, -2, 0), head=(-22, -3, 0), lhand=(0.42, 0.02, 1.18))
    k.key(6.5, hips=(-0.03, -0.05, -0.33), hips_rot=(23, -18, 0), spine=(13, -11, -2), chest=(10, -12, -2), neck=(-20, 12, 0), head=(-20, 17, 0))
    k.key(8.5, hips=(-0.04, -0.05, -0.29), hips_rot=(18, -28, 0), spine=(10, -16, -3), chest=(7, -19, -3), neck=(-14, 17, 0), head=(-15, 26, 0),
          lhand=(0.20, 0.38, 1.22), lelbow=(0.7, -0.7, -0.7))
    for f, p in ((2.8, (0.24, 0.40, 0.80)), (4, (0.18, 0.56, 0.70)), (5, (-0.06, 0.70, 0.66)), (6, (-0.36, 0.62, 0.66)), (7, (-0.58, 0.36, 0.68)), (8.5, (-0.64, 0.12, 0.74))):
        k.key(f, rhand=p, rhand_sp=0)
    for f, e in ((3, (-1, 0.3, 0.2)), (5, (-1, -0.1, 0.0)), (7, (-0.3, -0.8, -0.6))): k.key(f, relbow=e)
    _arc(k, _plane((1, 0, -0.10), (0, 1, -0.16)), [(2.8, -26), (4, -4), (5, 50), (6, 116), (7, 166), (8, 190), (9, 196)])
    k.key(0, rhand_sp=1); k.key(14, rhand_sp=1)
    L[1:1] = [(2.5, _BL[0] + 0.02, _BL[1] + 0.02, 14, 0, 0), (10, _BL[0] + 0.02, _BL[1] + 0.02, 10, 0, 0)]
    R[1:1] = [(3,) + _BR + (-30, 26, 0), (6.5,) + _BR + (-42, 6, 0), (10,) + _BR + (-40, 0, 0)]
    _feet(k, "l", L); _feet(k, "r", R)
    return k


@_clip("combo_6", 22, False, sword=True, strike=(0.28, 0.45), sweep="overhead -> straight down", views=("back", "side", "top"),
       note="two-handed overhead chop with a lunge (left foot), ends in combat_idle[0]; left hand on the grip f4.5-f14")
def _combo_6():
    k, L, R = _chain(22, C5_END, CI0)
    k.key(2, hips=(-0.03, -0.05, -0.14), hips_rot=(4, -22, 0), spine=(-1, -9, -2), chest=(-3, -10, -2))
    k.key(4.8, hips=(-0.01, -0.05, 0.0), hips_rot=(-6, -12, 0), spine=(-10, -3, 0), chest=(-12, -3, 0), neck=(8, 7, 0), head=(8, 10, 0),
          lhand=(0.06, 0.10, 1.84), lelbow=(1, 0.3, -0.2))
    k.key(6.2, hips=(0.0, 0.06, -0.03), hips_rot=(0, -8, 0), spine=(-5, -1, 0), chest=(-8, -1, 0), neck=(4, 4, 0), head=(4, 6, 0))
    k.key(7.6, hips=(0.01, 0.17, -0.14), hips_rot=(11, -2, 0), spine=(11, 1, 0), chest=(9, 1, 0), neck=(-10, 0, 0), head=(-10, 1, 0))
    k.key(9.2, hips=(0.01, 0.23, -0.24), hips_rot=(16, 2, 0), spine=(17, 2, 0), chest=(14, 2, 0), neck=(-17, -2, 0), head=(-17, -2, 0))
    k.key(11, hips=(0.01, 0.24, -0.26), hips_rot=(17, 2, 0), spine=(18, 2, 0), chest=(15, 2, 0), neck=(-18, -2, 0), head=(-18, -2, 0), tan=0.3)
    k.key(13.5, hips=(0.01, 0.22, -0.24), hips_rot=(18, 0, 0), spine=(15, 2, 0), chest=(12, 2, 0), neck=(-17, -1, 0), head=(-17, -1, 0))
    k.key(18, hips=(0.0, 0.08, -0.12), hips_rot=(7, -12, 0), spine=(4, 5, 0), chest=(4, 5, 0), neck=(-5, 1, 0), head=(-4, 2, 0))
    for f, p in ((1.7, (-0.50, 0.00, 1.36)), (3.3, (-0.34, 0.02, 1.72)), (4.8, (-0.08, 0.07, 1.92)), (6, (-0.05, 0.22, 1.96)), (7, (-0.04, 0.46, 1.81)), (8, (-0.03, 0.585, 1.56)),
                 (9, (-0.02, 0.58, 1.32)), (10, (-0.02, 0.52, 1.22)), (13.5, (-0.03, 0.50, 1.20)), (18, (-0.18, 0.32, 1.08))):
        k.key(f, rhand=p)
    for f, e in ((2, (-0.6, -1, 0.0)), (4.8, (-1, 0.3, -0.2)), (8, (-1, -0.1, -0.5)), (13.5, (-1, -0.4, -0.6))): k.key(f, relbow=e)
    for f, e in ((8, (1, -0.1, -0.5)), (13.5, (1, -0.4, -0.6))): k.key(f, lelbow=e, lhand=(0.03, 0.45, 1.20))
    k.key(17.5, lhand=(0.20, 0.30, 1.16), lelbow=(0.7, -0.6, -0.9))
    k.key(1.7, rblade=(-0.62, -0.72, 0.18)); k.key(3.3, rblade=(-0.34, -0.84, 0.42))
    _arc(k, _plane((0.02, -1, 0), (0, 0, 1)), [(4.8, 18), (6, 40), (7, 72), (8, 112), (9, 140), (10, 153), (11, 156), (13.5, 156)])
    k.key(18, rblade=(0.10, 0.90, 0.30))
    fx, fy = _BL[0] - 0.02, _BL[1] + 0.34
    L[1:1] = [(3.5,) + _BL + (8, 6, 0), (6, 0.16, _BL[1] + 0.20, 6, -8, 0.10, 1.0), (8, fx, fy, 5, 0, 0), (14, fx, fy, 5, 0, 0), (16.5, _BL[0], _BL[1] + 0.13, 7, 10, 0.045, 1.0), (19,) + _BL + (8, 0, 0)]
    R[1:1] = [(3,) + _BR + (-34, 6, 0), (8.5,) + _BR + (-20, 48, 0), (14,) + _BR + (-20, 46, 0), (18.5,) + _BR + (-38, 4, 0)]
    _feet(k, "l", L); _feet(k, "r", R)
    k.post = lambda f, p: two_hands(p, smooth((f - 2.2) / 2.6) * (1 - smooth((f - 13.5) / 3.5)))
    return k


FALL_S0 = dict(_fall()(0)); FALL_S0.update(sword=(1,), rhand=FALL_S["rhand"], rblade=FALL_S["rblade"], relbow=FALL_S["relbow"])
CA1_END = P(FALL_S0, hips_rot=(6, 6, 0), spine=(5, 9, 0), chest=(3, 11, 0), neck=(-5, -8, 0), head=(-3, -10, 0),
            rhand=(0.13, 0.38, 1.24), rblade=(0.93, 0.20, -0.20), relbow=(-1, 0.1, -0.2), lhand=(0.50, -0.06, 1.32))


@_clip("combo_air_1", 13, False, sword=True, ground=False, strike=(0.28, 0.58), sweep="right -> left, horizontal", views=("back", "side", "top"),
       note="wide horizontal air swing; fall pose -> fall pose with the sword on the left")
def _combo_air_1():
    k = KeyClip(13); k.key(0, FALL_S0); k.key(13, CA1_END)
    k.key(3, hips_rot=(2, -24, 0), spine=(-1, -13, -2), chest=(-3, -17, -3), neck=(1, 17, 0), head=(0, 24, 0), lhand=(0.26, 0.38, 1.42), lelbow=(0.8, -0.5, -0.6),
          lfoot=(0.15, 0.22, 0.26), lfoot_rot=(20, 6, 0), rfoot=(-0.15, -0.20, 0.22), rfoot_rot=(44, -8, 0))
    k.key(4.2, hips_rot=(4, -14, 0), spine=(1, -9, -1), chest=(-1, -13, -2))
    k.key(5.4, hips_rot=(7, 2, 0), spine=(4, 2, 0), chest=(3, 1, 0), neck=(-4, 0, 0), head=(-4, 0, 0), lhand=(0.42, 0.16, 1.36))
    k.key(7, hips_rot=(9, 18, 0), spine=(7, 14, 2), chest=(5, 17, 3), neck=(-7, -14, 0), head=(-6, -20, 0), lhand=(0.50, -0.16, 1.32), lelbow=(0.5, -0.9, -0.5),
          lfoot=(0.16, 0.00, 0.30), lfoot_rot=(40, 8, 0), rfoot=(-0.15, 0.16, 0.24), rfoot_rot=(22, -8, 0))
    k.key(9, hips_rot=(9, 22, 0), spine=(7, 16, 2), chest=(5, 21, 3), neck=(-7, -17, 0), head=(-6, -25, 0), lhand=(0.50, -0.22, 1.30))
    for f, p in ((1.5, (-0.50, 0.02, 1.46)), (3, (-0.54, -0.06, 1.42)), (4, (-0.54, 0.16, 1.41)), (5, (-0.34, 0.48, 1.38)), (6, (-0.02, 0.58, 1.34)), (7, (0.18, 0.44, 1.28)), (8.5, (0.24, 0.34, 1.22))):
        k.key(f, rhand=p)
    for f, e in ((3, (-0.1, -0.3, -1)), (5, (-0.3, 0, -1)), (6, (-0.6, 0, -1)), (7, (-1, 0, -0.5)), (8.5, (-1, 0.1, -0.2))): k.key(f, relbow=e)
    k.key(0, redge=(0, 1, 0), redge_w=0); k.key(13, redge=(0, 1, 0), redge_w=0)          # forearm rolls over in steps
    for f, e, w in ((5, (0, 1, 0), 0), (6, (0.6, -0.6, -0.7), 1), (7, (-0.1, 1.4, -1.3), 0.5), (8, (0, 1, 0), 0)): k.key(f, redge=e, redge_w=w)
    k.key(7, relbow=(-0.9, -0.1, -0.4))
    _arc(k, _plane((-1, 0, 0.10)), [(3, -48), (4, -14), (5, 42), (6, 106), (7, 156), (8, 182), (9, 190)])
    return k


@_clip("combo_air_2", 13, False, sword=True, ground=False, strike=(0.28, 0.58), sweep="left -> right, horizontal", views=("back", "side", "top"),
       note="returning backhand air swing; combo_air_1 end pose -> fall pose (sword in hand)")
def _combo_air_2():
    k = KeyClip(13); k.key(0, CA1_END); k.key(13, FALL_S0)
    k.key(3, hips_rot=(5, 24, 0), spine=(4, 17, 2), chest=(3, 20, 2), neck=(-4, -16, 0), head=(-4, -25, 0), lhand=(0.46, -0.20, 1.34),
          lfoot=(0.16, -0.14, 0.30), lfoot_rot=(46, 8, 0), rfoot=(-0.15, 0.20, 0.28), rfoot_rot=(16, -8, 0))
    k.key(4, hips_rot=(5, 14, 0), spine=(4, 13, 1), chest=(3, 17, 1))
    k.key(5.2, hips_rot=(5, -3, 0), spine=(4, 2, 0), chest=(3, 4, 0), neck=(-4, -2, 0), head=(-4, -2, 0), lhand=(0.48, 0.06, 1.36))
    k.key(7, hips_rot=(5, -22, 0), spine=(2, -14, -2), chest=(1, -16, -2), neck=(-2, 14, 0), head=(-2, 20, 0), lhand=(0.38, 0.26, 1.40),
          lfoot=(0.15, 0.20, 0.24), lfoot_rot=(18, 8, 0), rfoot=(-0.15, -0.16, 0.26), rfoot_rot=(44, -8, 0))
    k.key(9, hips_rot=(4, -26, 0), spine=(1, -16, -2), chest=(0, -19, -2), neck=(-1, 17, 0), head=(0, 24, 0), lhand=(0.38, 0.30, 1.42))
    for f, p in ((3, (0.20, 0.30, 1.32)), (4, (0.17, 0.43, 1.35)), (5, (-0.04, 0.58, 1.38)), (6, (-0.34, 0.52, 1.39)), (7, (-0.56, 0.28, 1.39)), (8.5, (-0.62, 0.06, 1.39))):
        k.key(f, rhand=p)
    for f, e in ((3, (-1, 0.2, -0.1)), (5, (-1, -0.1, -0.2)), (7, (-0.2, -0.8, -0.8))): k.key(f, relbow=e)
    k.key(0, redge=(0, 1, 0), redge_w=0); k.key(13, redge=(0, 1, 0), redge_w=0)          # forearm rolls over in steps
    for f, e, w in ((4, (0, 1, 0), 0), (5, (-0.7, -0.8, -0.8), 0.5), (6, (1.3, 0.0, -1.0), 0.8), (7, (0, 1, 0), 0)): k.key(f, redge=e, redge_w=w)
    _arc(k, _plane((1, 0, 0.0)), [(3, -28), (4, -8), (5, 46), (6, 112), (7, 160), (8, 184), (9, 190)])
    return k


TWIST_A = air(P(sword=1, hips=(0, 0, 0), hips_rot=(5, 10, 0), spine=(3, -5, 0), chest=(2, -6, -2), neck=(-4, 4, 0), head=(-3, 6, 0),
                rhand=(-0.74, 0.03, 1.43), rblade=(-1, 0.02, 0.0), relbow=(0.0, -0.3, -1), redge=(0, 1, 0), redge_w=0.9,
                lhand=(0.03, 0.22, 1.27), lelbow=(0.9, -0.3, -0.8), lhand_rot=(0, 10, 0),
                lfoot=(0.07, -0.13, 0.13), lfoot_rot=(48, 2, 0), rfoot=(-0.06, -0.20, 0.17), rfoot_rot=(54, -2, 0),
                lknee=(0.05, 1, 0.1), rknee=(-0.05, 1, 0.1)))


@_clip("twist_slash", 20, True, sword=True, ground=False, views=("back", "side", "top"),
       note="pose for the air twist (the game spins the body): sword arm and blade straight out to the right, flat horizontal, works both ways")
def _twist_slash():
    def fn(f):
        w = 2 * math.pi * f / 20.0; p = alive(TWIST_A, f / 20.0, 0.6)
        p["rhand"] = (-0.74, 0.03 + 0.012 * math.sin(w), 1.43 + 0.010 * math.sin(w + 0.8))
        p["rblade"] = (-1, 0.02 + 0.03 * math.sin(w - 0.7), 0.03 * math.sin(w))
        p["lfoot"] = (0.07, -0.13 + 0.014 * math.sin(w), 0.13 + 0.008 * math.sin(w + 1)); p["rfoot"] = (-0.06, -0.20 + 0.014 * math.sin(w - 0.6), 0.17 + 0.008 * math.sin(w + 0.4))
        return p
    return fn


TWIST_G = P(sword=1, hips=(-0.05, 0.02, -0.20), hips_rot=(10, 10, 0), spine=(6, -5, 0), chest=(4, -6, -2), neck=(-9, 4, 0), head=(-8, 6, 0),
            rhand=(-0.74, 0.05, 1.42), rblade=(-1, 0.02, 0.06), relbow=(0.0, -0.3, -1), redge=(0, 1, 0), redge_w=0.9,
            lhand=(0.03, 0.22, 1.27), lelbow=(0.9, -0.3, -0.8), lhand_rot=(0, 10, 0),
            lfoot=(0.0, -0.15, 0), lfoot_rot=(28, 0, 0), lknee=(0.15, 1, 0.1),
            rfoot=(-0.10, -0.22, 0.24), rfoot_rot=(40, -12, 0), rknee=(-0.55, 1, 0.1))


@_clip("twist_slash_ground", 20, True, sword=True, views=("back", "side", "top"),
       note="ground version: ball of the LEFT foot exactly on the root axis, right leg bent, low; sword straight out to the right")
def _twist_slash_ground():
    def fn(f):
        w = 2 * math.pi * f / 20.0; p = alive(TWIST_G, f / 20.0, 0.6)
        p["rhand"] = (-0.74, 0.05 + 0.012 * math.sin(w), 1.42 + 0.010 * math.sin(w + 0.8))
        p["rblade"] = (-1, 0.02 + 0.03 * math.sin(w - 0.7), 0.06 + 0.03 * math.sin(w))
        p["rfoot"] = (-0.10, -0.22 + 0.016 * math.sin(w), 0.24 + 0.012 * math.sin(w + 1))
        p["hips"] = (-0.05 + 0.004 * math.sin(w + 0.5), 0.02, -0.20 - 0.006 * math.cos(w))
        return p
    return fn


# ---- floating sword behind the back: grip centre / blade direction in armature space (LFU)
BACK_GRIP = (-0.10, -0.24, 1.62)
BACK_BLADE = (0, 0, -1)
BACK_EDGE = (-1, 0, 0)            # flat of the blade against the back
DRAW_F, RETURN_F = 5, 9           # hand-over frames: draw_back takes the sword at DRAW_F, return_back lets go at RETURN_F


def _back_pose(**kw):
    """Hand on the floating sword."""
    return dict(dict(hips=(0, 0.0, -0.06), hips_rot=(1, -8, 0), spine=(-2, -4, 3), chest=(-4, -6, 5), neck=(6, 6, 0), head=(6, 8, 0),
                     rhand=BACK_GRIP, rhand_sp=(0,), rblade=BACK_BLADE, relbow=(-0.7, 0.4, 1), redge=BACK_EDGE, redge_w=(0.0,),
                     lhand=(0.28, 0.24, 1.20), lelbow=(0.6, -0.6, -1)), **kw)


@_clip("draw_back", 12, False, sword=True, grab=DRAW_F / 12.0, views=("back", "side", "top"),
       note="takes the floating sword from behind the right shoulder (grip closes at frame 5), rips it up and over into combat_idle[0]")
def _draw_back():
    k = KeyClip(12)
    s = P(CI0, hips=(0, 0, -0.04), hips_rot=(2, -6, 0), spine=(2, 2, 0), chest=(1, 2, 0), neck=(-2, 1, 0), head=(-1, 1, 0),
          rhand=(-0.30, 0.16, 1.05), rblade=(-0.2, 0.6, 0.75), lhand=(0.28, 0.14, 1.05), redge=BACK_EDGE, redge_w=0)
    k.key(0, s)
    k.key(1, rhand=(-0.40, 0.24, 1.30), rhand_sp=0, relbow=(-1, -0.3, -0.2), redge_w=0)
    k.key(2.2, rhand=(-0.40, 0.14, 1.66), rhand_sp=0, rblade=(0.2, -0.45, 0.85), relbow=(-1, 0.3, 0.3), redge_w=0)
    k.key(3.4, rhand=(-0.24, -0.06, 1.90), rhand_sp=0, rblade=(0.1, -0.9, -0.3), relbow=(-0.8, 0.45, 0.8), redge_w=0)
    k.key(DRAW_F, _back_pose(), tan=0.0)
    k.key(6.2, rhand=(-0.22, -0.16, 1.92), rhand_sp=0, rblade=(-0.10, -0.30, -0.95), relbow=(-0.8, 0.5, 0.6), redge_w=0)
    k.key(7.2, rhand=(-0.30, 0.06, 2.00), rhand_sp=0, rblade=(-0.18, -0.90, -0.10), redge_w=0, hips_rot=(3, -12, 0), spine=(2, 0, 0), chest=(1, 0, 0), neck=(-1, 4, 0), head=(-1, 5, 0))
    k.key(8.2, rhand=(-0.30, 0.34, 1.78), rhand_sp=0, rblade=(-0.14, -0.28, 0.95), relbow=(-0.9, -0.2, -0.3), redge_w=0)
    k.key(9.3, rhand=(-0.27, 0.46, 1.34), rhand_sp=0, rblade=(0.02, 0.80, 0.60), relbow=(-0.7, -0.7, -0.5), hips=(0, 0.03, -0.10), hips_rot=(6, -18, 0), spine=(6, 6, 0), chest=(5, 6, 0))
    k.key(10.3, rhand=(-0.25, 0.34, 1.04), rhand_sp=0, rblade=(0.11, 0.90, 0.42))
    k.key(12, CI0); k.key(12, redge_w=0)
    return k


@_clip("return_back", 14, False, sword=True, release=RETURN_F / 14.0, views=("back", "side", "top"),
       note="swings the sword over the right shoulder, blade down behind the back, lets go at frame 9; starts in combat_idle[0]")
def _return_back():
    k = KeyClip(14)
    k.key(0, CI0); k.key(0, redge=BACK_EDGE, redge_w=0)
    k.key(2.2, rhand=(-0.36, 0.38, 1.40), rhand_sp=0, rblade=(-0.05, 0.50, 0.86), relbow=(-0.8, -0.5, -0.5), redge_w=0)
    k.key(4, rhand=(-0.34, 0.28, 1.84), rhand_sp=0, rblade=(-0.14, -0.28, 0.95), relbow=(-0.9, 0.1, -0.2), redge_w=0, hips_rot=(2, -12, 0), spine=(-1, 0, 2), chest=(-2, 0, 3))
    k.key(5.5, rhand=(-0.30, 0.02, 2.00), rhand_sp=0, rblade=(-0.18, -0.95, 0.05), relbow=(-0.8, 0.5, 0.4), redge_w=0)
    k.key(7, rhand=(-0.20, -0.17, 1.90), rhand_sp=0, rblade=(-0.08, -0.34, -0.94), relbow=(-0.8, 0.5, 0.7), redge_w=0)
    k.key(RETURN_F, _back_pose(), tan=0.0)
    k.key(10.6, rhand=(-0.24, -0.06, 1.88), rhand_sp=0, rblade=(0.1, -0.9, -0.3), relbow=(-0.7, 0.5, 0.8), redge_w=0)
    k.key(11.8, rhand=(-0.42, 0.14, 1.64), rhand_sp=0, rblade=(0.15, -0.45, 0.85), relbow=(-1, 0.3, 0.3), redge_w=0)
    k.key(13, rhand=(-0.38, 0.20, 1.30), rhand_sp=0, rblade=(0.0, 0.3, 0.95), relbow=(-1, -0.4, -0.2), redge_w=0)
    k.key(14, P(CI0, hips=(0, 0, -0.04), hips_rot=(2, -6, 0), spine=(2, 2, 0), chest=(1, 2, 0), neck=(-2, 1, 0), head=(-1, 1, 0),
                rhand=(-0.30, 0.16, 1.05), rblade=(-0.2, 0.6, 0.75), lhand=(0.28, 0.14, 1.05), redge=BACK_EDGE, redge_w=0))
    return k


NEW_COMBO = ["combo_1", "combo_2", "combo_3", "combo_4", "combo_5", "combo_6"]


# ====================================================================================================================
# KICKS (right leg; all three start and end in the same loose fighting stance, so they chain in any order) + SLIDE OVER A BOX
# ====================================================================================================================
KF = P(hips=(0.0, 0.0, -0.07), hips_rot=(3, -16, 0), spine=(3, 5, 0), chest=(3, 5, 0), neck=(-4, 3, 0), head=(-3, 4, 0),
       lfoot=CI0["lfoot"], lfoot_rot=CI0["lfoot_rot"], rfoot=CI0["rfoot"], rfoot_rot=CI0["rfoot_rot"], lknee=CI0["lknee"], rknee=CI0["rknee"],
       lhand=(0.20, 0.30, 1.28), lelbow=(0.6, -0.5, -1), lhand_rot=(-30, 0, 0), sword=1, rhand=(-0.40, 0.12, 1.02), rblade=(-0.42, 0.62, -0.34), relbow=(-0.6, -1, -0.3))


def _kick_feet(k, L, R):
    """L = ball track of the supporting foot; R = (frame, ankle (l,f,u), foot_rot[, tan]) of the kicking foot, keyed through the ankle."""
    _feet(k, "l", L)
    tr = Track([(r[0], tuple(r[1]) + tuple(r[2]), r[3] if len(r) > 3 else 1.0) for r in R])
    for f in range(k.n + 1):
        v = [float(c) for c in tr(f)]; k.key(f, rfoot=ank(*v[:3], tuple(v[3:])), rfoot_rot=v[3:], rfoot_sp=0)


def _sword_arm(k, rows):
    """Right hand in all kicks: low and out to the side, a drawn blade points away from head and legs (chest space)."""
    for f, h, b in rows: k.key(f, rhand=h, rblade=b, relbow=(-0.6, -1, -0.3))


_AR = (CI0["rfoot"][0], CI0["rfoot"][1], ANK_H)          # right ankle in the stance


def _recoil(k, f0, f1, mid):
    """Re-key the right leg of a spinning kick between f0 and f1 in PELVIS space, so the folding leg turns with the body instead of chasing it.
    mid = (frame, ankle, foot_rot, knee pole) in the rest frame of the pelvis."""
    smp = k.build(); rows = []

    def loc(f):
        p = smp(f); G, gq, A, _ = _body(p); H = A["Hips"]; w = p["rfoot"][0] if isinstance(p["rfoot"], Dual) else p["rfoot"]; r = p["rfoot_rot"]
        off = SOLE_BALL if r[0] > 0 else SOLE_HEEL
        an = V(w) + Vector((0, 0, ANK_H)) + rz(r[1]) @ off - eul(r) @ off; kn = p["rknee"][0] if isinstance(p["rknee"], Dual) else p["rknee"]
        return Vi(H.inv_ap(an)), H.q.inverted() @ eul(r), Vector(Vi(H.q.inverted() @ V(kn))).normalized()
    for f in (f0 - 1.0, f0, f1, f1 + 1.0): rows.append((f,) + loc(f))
    rows += [(f, a, eul(r), Vector(n).normalized()) for f, a, r, n in mid]; rows.sort(key=lambda r: r[0])
    qs = [r[2].copy() for r in rows]
    for i in range(1, len(qs)):
        if qs[i].dot(qs[i - 1]) < 0: qs[i].negate()
    ta = Track([(r[0], r[1]) for r in rows]); tq = Track([(r[0], tuple(q)) for r, q in zip(rows, qs)]); tn = Track([(r[0], tuple(r[3])) for r in rows])
    for f in range(int(math.ceil(f0)), int(f1) + 1):
        e = Quaternion([float(c) for c in tq(f)]).normalized().to_euler("YXZ"); a = [float(c) for c in ta(f)]
        k.key(f, rfoot=(a[0], a[1], a[2] - ANK_H), rfoot_sp=1, rfoot_rot=tuple(math.degrees(c) for c in (e.x, e.z, e.y)), rknee=tuple(float(c) for c in tn(f)))


@_clip("kick_front", 14, False, impact=(0.33, 0.60), views=("side", "back", "top"),
       note="right-leg push kick, chest height, heel first; fighting stance -> fighting stance")
def _kick_front():
    k = KeyClip(14); k.key(0, KF); k.key(14, KF)
    k.key(1.3, hips=(0.03, -0.01, -0.13), hips_rot=(7, -12, 0), spine=(7, 2, 0), chest=(6, 0, 0))
    # chamber: knee to the chest, guard up
    k.key(3.2, hips=(0.09, 0.02, -0.07), hips_rot=(-3, 8, 5), spine=(9, -3, -3), chest=(8, -6, -3), neck=(-4, 0, 0), head=(-4, 0, 0),
          lhand=(0.16, 0.32, 1.45), rknee=(-0.15, 1, 0.9))
    # hip thrust, heel snaps out, torso counterweights backwards
    k.key(5, hips=(0.10, 0.13, -0.045), hips_rot=(-25, 30, 9), spine=(-4, -12, -4), chest=(1, -13, -3), neck=(12, -2, 0), head=(12, -3, 0),
          lhand=(0.14, 0.30, 1.44), rknee=(-0.1, 0.1, 1))
    k.key(6, hips=(0.10, 0.155, -0.045), hips_rot=(-27, 33, 10), spine=(-5, -13, -4), chest=(0, -14, -3), tan=0.4)
    k.key(7.6, hips=(0.10, 0.145, -0.05), hips_rot=(-26, 32, 10), spine=(-4, -13, -4), chest=(1, -13, -3), neck=(12, -2, 0), head=(12, -3, 0), rknee=(-0.1, 0.1, 1))
    k.key(9.6, hips=(0.07, 0.06, -0.08), hips_rot=(-4, 10, 5), spine=(7, -4, -2), chest=(6, -5, -2), neck=(-3, 1, 0), head=(-3, 0, 0),
          lhand=(0.18, 0.32, 1.38), rknee=(-0.15, 1, 0.8))
    k.key(12, hips=(0.01, 0.02, -0.12), hips_rot=(6, -12, 1), spine=(5, 4, 0), chest=(4, 4, 0))
    _sword_arm(k, [(3.2, (-0.46, 0.02, 1.04), (-0.60, 0.30, -0.55)), (5, (-0.52, -0.14, 1.08), (-0.66, -0.50, -0.42)), (7.6, (-0.53, -0.16, 1.07), (-0.66, -0.52, -0.40)), (10, (-0.46, 0.00, 1.03), (-0.58, 0.25, -0.55))])
    _kick_feet(k, [(0,) + _BL + (8, 0, 0), (2,) + _BL + (14, 0, 0), (5,) + _BL + (62, 8, 0), (8,) + _BL + (62, 6, 0), (11.5,) + _BL + (8, 0, 0), (14,) + _BL + (8, 0, 0)],
               [(0, _AR, CI0["rfoot_rot"], 0), (0.8, (-0.16, -0.17, 0.13), (26, -32, 0)), (3.2, (-0.06, 0.34, 0.86), (-12, -4, 0)), (4.1, (-0.05, 0.62, 1.05), (-55, 0, 0)),
                (5, (-0.03, 1.00, 1.24), (-78, 2, 0)), (6, (-0.03, 1.015, 1.245), (-80, 2, 0), 0.2), (7.6, (-0.03, 1.01, 1.24), (-78, 2, 0), 0.3), (9.6, (-0.08, 0.42, 0.78), (-20, -6, 0)),
                (11.4, (-0.14, 0.02, 0.28), (14, -26, 0)), (13, _AR, CI0["rfoot_rot"], 0), (14, _AR, CI0["rfoot_rot"], 0)])
    return k


@_clip("kick_round", 16, False, impact=(0.36, 0.56), views=("side", "back", "top"),
       note="right roundhouse: hip rolls over, shin whips from the right to the left at rib height, supporting foot pivots")
def _kick_round():
    k = KeyClip(16); k.key(0, KF); k.key(16, KF)
    k.key(1.5, hips=(0.03, 0.0, -0.13), hips_rot=(6, -24, 0), spine=(5, -4, 0), chest=(4, -6, 0), neck=(-4, 8, 0), head=(-4, 12, 0))
    k.key(4, hips=(0.10, 0.06, -0.05), hips_rot=(2, 34, 24), spine=(4, 6, -6), chest=(4, 8, -6), neck=(-4, -18, -2), head=(-4, -22, -4),
          lhand=(0.16, 0.30, 1.44), rknee=(-0.2, 1, 0.4))
    k.key(6.3, hips=(0.11, 0.12, -0.03), hips_rot=(-2, 72, 42), spine=(0, 10, -12), chest=(2, 14, -12), neck=(-2, -36, -6), head=(-2, -46, -8),
          lhand=(0.16, 0.26, 1.46), rknee=(1, 0.5, 0.35))
    k.key(8, hips=(0.10, 0.12, -0.04), hips_rot=(0, 88, 38), spine=(4, 14, -10), chest=(4, 18, -10), neck=(-4, -44, -6), head=(-4, -56, -6), rknee=(1, 0.2, 0.3))
    k.key(10.5, hips=(0.07, 0.07, -0.07), hips_rot=(4, 46, 16), spine=(6, 2, -4), chest=(5, 2, -4), neck=(-4, -18, -2), head=(-4, -24, -2), rknee=(0.2, 1, 0.5),
          lhand=(0.18, 0.31, 1.38))
    k.key(13.5, hips=(0.01, 0.01, -0.12), hips_rot=(6, -8, 1), spine=(4, 4, 0), chest=(4, 4, 0), neck=(-4, 2, 0), head=(-3, 2, 0), rknee=CI0["rknee"])
    _sword_arm(k, [(1.5, (-0.44, 0.02, 1.03), (-0.55, 0.20, -0.55)), (4, (-0.48, -0.22, 1.12), (-0.55, -0.78, -0.10)), (6.3, (-0.50, -0.24, 1.12), (-0.55, -0.80, 0.0)), (8, (-0.50, -0.24, 1.10), (-0.60, -0.75, -0.05)), (10.8, (-0.48, -0.10, 1.05), (-0.68, -0.30, -0.35))])
    _kick_feet(k, [(0,) + _BL + (8, 0, 0), (1.5,) + _BL + (14, 4, 0), (6.3,) + _BL + (112, 14, 0), (8,) + _BL + (118, 12, 0), (13,) + _BL + (8, 0, 0), (16,) + _BL + (8, 0, 0)],
               [(0, _AR, CI0["rfoot_rot"], 0), (1.3, (-0.20, -0.20, 0.14), (28, -34, 0)), (4, (-0.56, -0.02, 0.84), (20, 24, 52)), (5.3, (-0.56, 0.58, 1.08), (22, 20, 80)),
                (6.3, (-0.16, 1.03, 1.21), (14, 6, 88)), (7.2, (0.24, 1.01, 1.21), (10, 28, 86)), (8.2, (0.44, 0.76, 1.11), (12, 54, 78)), (10.5, (0.08, 0.42, 0.66), (18, 30, 34)),
                (13, (-0.17, -0.12, 0.16), (16, -28, 4)), (14.6, _AR, CI0["rfoot_rot"], 0), (16, _AR, CI0["rfoot_rot"], 0)])
    return k


@_clip("kick_spin", 17, False, impact=(0.42, 0.62), views=("side", "back", "top"),
       note="spinning back kick: short step, the hips turn -360 deg (to his right), right heel straight back into the target at stomach / chest height")
def _kick_spin():
    k = KeyClip(17); k.key(0, KF)
    yaw = Track([(0, -16), (1.5, -6), (3, -58), (5, -134), (7.3, -178), (9, -188), (10.7, -228), (12.4, -296), (14.2, -350), (17, -376)])
    k.key(17, {n: v for n, v in KF.items() if n not in ("hips_rot", "lknee")})
    k.key(17, rknee=KF["rknee"])
    hp = Track([(0, 3), (3, 6), (5, 14), (7.3, 46), (9, 46), (11, 18), (14, 6), (17, 3)])
    for f in range(18):
        y = float(yaw(f)[0]); k.key(f, hips_rot=(float(hp(f)[0]), y, 0)); d = _dirv(y + 16); k.key(f, lknee=(d[0] + 0.15 * d[1], d[1] - 0.15 * d[0], 0.15))
    k.key(1.5, hips=(0.0, 0.0, -0.14), spine=(5, 12, 0), chest=(5, 14, 0), neck=(-4, -6, 0), head=(-4, -8, 0), lhand=(0.20, 0.28, 1.36))
    k.key(3.5, hips=(0.03, 0.06, -0.12), spine=(6, -10, 0), chest=(6, -14, 0), neck=(-4, -18, 0), head=(-4, -34, 0), lhand=(0.16, 0.28, 1.40))
    k.key(5.5, hips=(0.04, 0.10, -0.09), spine=(10, -12, 0), chest=(8, -14, 0), neck=(-8, -24, 0), head=(-6, -40, 0), rknee=(-0.15, -1, 0.35))
    k.key(7.3, hips=(0.03, 0.15, -0.07), spine=(8, -10, 0), chest=(2, -14, 0), neck=(-16, -28, 0), head=(-12, -44, 0), rknee=(0, -0.7, -1),
          lhand=(0.20, 0.32, 1.38))
    k.key(9, hips=(0.03, 0.15, -0.07), spine=(8, -10, 0), chest=(2, -14, 0), neck=(-16, -28, 0), head=(-12, -44, 0), rknee=(0, -0.7, -1))
    k.key(11, hips=(0.03, 0.09, -0.10), spine=(8, -8, 0), chest=(6, -10, 0), neck=(-6, -20, 0), head=(-5, -34, 0), rknee=(-0.6, -0.9, 0.3))
    k.key(13.8, hips=(0.0, 0.01, -0.13), spine=(5, 0, 0), chest=(5, 0, 0), neck=(-4, 2, 0), head=(-4, 3, 0), rknee=(-0.5, 1, 0.3))
    k.key(12.3, rknee=(-1, 0.0, 0.3))
    S = (0.05, 0.17)
    _sword_arm(k, [(1.5, (-0.34, 0.22, 1.06), (-0.50, 0.66, -0.20)), (3.5, (-0.46, 0.16, 1.10), (-0.84, 0.36, -0.10)), (7.3, (-0.50, 0.16, 1.14), (-0.92, 0.22, 0.10)), (9, (-0.50, 0.16, 1.14), (-0.92, 0.22, 0.10)), (11.5, (-0.48, 0.14, 1.08), (-0.84, 0.36, -0.10)), (14, (-0.42, 0.13, 1.03), (-0.55, 0.60, -0.28))])
    _kick_feet(k, [(0,) + _BL + (8, 0, 0), (1.2, 0.11, 0.24, 0, 12, 0.05, 1.0), (2.6,) + S + (-34, 14, 0), (7.3,) + S + (-162, 16, 0), (9,) + S + (-172, 14, 0), (12.4,) + S + (-312, 20, 0),
                   (13.8, 0.12, 0.25, -345, 10, 0.04, 1.0), (15.3,) + _BL + (-352, 0, 0), (17,) + _BL + (-352, 0, 0)],
               [(0, _AR, CI0["rfoot_rot"], 0), (2.2, (-0.19, -0.16, 0.15), (34, -50, 0)), (4, (-0.14, 0.02, 0.42), (40, -110, 0)), (5.8, (0.02, 0.28, 0.78), (62, -168, 0)),
                (7.3, (0.03, 0.96, 1.14), (82, -180, 0)), (8.1, (0.03, 0.98, 1.15), (84, -181, 0), 0.2), (9, (0.03, 0.95, 1.13), (82, -182, 0), 0.4), (10.3, (0.00, 0.44, 0.72), (56, -206, 0)),
                (11.6, (-0.14, 0.28, 0.54), (44, -262, 0)), (13, (-0.24, 0.02, 0.30), (30, -336, 0)), (15, _AR, (0, -398, 0), 0), (17, _AR, (0, -398, 0), 0)])
    _recoil(k, 8.6, 15.0, [(11.2, (-0.10, -0.16, 0.62), (52, -3, 0), (-0.25, 1, 0.1)), (13.0, (-0.12, -0.06, 0.40), (34, -8, 0), (-0.25, 1, 0.3))])
    return k


# ---- hip slide over the top of a box: z = 0 is the surface
BOX_SLIDE = P(hips=(0.0, -0.06, -0.815), hips_rot=(-24, -14, 13), spine=(-4, -5, -5), chest=(-2, -6, -5), neck=(12, 8, -2), head=(12, 10, -2),
              lfoot=ank(-0.06, 0.28, 0.088, (2, -20, 84)), lfoot_rot=(2, -20, 84), lknee=(1, 0.7, 0.05),
              rfoot=ank(-0.17, 0.72, 0.115, (-18, -10, 0)), rfoot_rot=(-18, -10, 0), rknee=(-0.25, 0.3, 1),
              lhand=(0.33, -0.36, 0.055), lhand_sp=0, lhab=1, lfing=(0.55, -0.83, 0), lhn=(0, 0, -1), lelbow=(0.5, -1, 0.5),
              rhand=(-0.47, -0.06, 0.78), rhand_sp=0, relbow=(-0.5, -0.8, -0.8), rhand_rot=(0, -12, 0))


@_clip("box_slide", 30, True, views=("side", "back", "top"),
       note="hip slide on top of a crate, z = 0 is the surface; sitting on the left hip, left hand trailing, right leg ahead")
def _box_slide():
    def fn(f):
        w = 2 * math.pi * f / 30.0; a = math.sin(w); b = math.sin(2 * w + 0.6); p = dict(BOX_SLIDE); B = BOX_SLIDE
        def add(k, *d): p[k] = tuple(x + y for x, y in zip(B[k], d))
        add("spine", 1.0 * a, 0.8 * b, 0.8 * a); add("chest", 1.2 * math.sin(w - 0.5), 0.8 * a, 0.6 * math.sin(w - 0.6)); add("head", -1.0 * math.sin(w - 0.8), 0.6 * b, 0)
        add("rhand", 0.015 * math.sin(w - 0.4), 0.02 * a, 0.035 * math.sin(w - 0.9)); add("lhand", 0.006 * b, 0.010 * math.sin(w + 1), 0)
        p["rfoot"] = ank(-0.17 + 0.006 * a, 0.72, 0.115 + 0.006 * math.sin(2 * w), (-18, -10, 0))
        return p
    return fn


@_clip("box_slide_up", 12, False, views=("side", "back", "top"),
       note="box_slide[0] -> crouch over the feet -> idle[0]; root stays on the surface")
def _box_slide_up():
    k = KeyClip(12); k.key(0, _box_slide()(0)); k.key(12, IDLE0)
    k.key(3, hips=(0.0, -0.05, -0.70), hips_rot=(4, -12, 7), spine=(12, -3, -3), chest=(8, -4, -3), neck=(-4, 6, 0), head=(-4, 7, 0),
          rhand=(-0.40, 0.18, 0.78), rhand_sp=0, lhand=(0.34, -0.14, 0.34), lhand_sp=0, lelbow=(0.5, -1, 0.3), lhab=0.5, lknee=(0.9, 0.9, 0.3), rknee=(-0.3, 0.8, 0.8))
    k.key(5.5, hips=(0.0, -0.03, -0.46), hips_rot=(26, -8, 2), spine=(16, 0, 0), chest=(10, 0, 0), neck=(-16, 3, 0), head=(-16, 3, 0),
          rhand=(-0.34, 0.34, 0.72), rhand_sp=0, lhand=(0.32, 0.10, 0.52), lhand_sp=0, lelbow=(0.6, -1, 0.0), lhab=0, lknee=(0.35, 1, 0.25), rknee=(-0.25, 1, 0.3))
    k.key(8.5, hips=(0.0, 0.0, -0.18), hips_rot=(16, -3, 0), spine=(9, 0, 0), chest=(6, 0, 0), neck=(-10, 0, 0), head=(-10, 0, 0),
          rhand=(-0.31, 0.18, 0.86), rhand_sp=0, lhand=(0.31, 0.16, 0.84), lhand_sp=0, lelbow=(0.5, -1, -0.3), lknee=(0.14, 1, 0.15), rknee=(-0.14, 1, 0.15))
    k.key(1.3, lhand=(0.34, -0.30, 0.10), lhand_sp=0, lhab=1)
    L = Track([(0, (-0.06, 0.28, 0.088, 2, -20, 84), 0), (2.2, (0.05, 0.15, 0.165, 14, -4, 44)), (4.5, (0.125, 0.02, ANK_H, 0, 11, 0), 0), (12, (0.125, 0.02, ANK_H, 0, 11, 0), 0)])
    R = Track([(0, (-0.17, 0.72, 0.115, -18, -10, 0), 0.5), (2.7, (-0.15, 0.36, 0.17, 4, -11, 0)), (5.2, (-0.125, -0.02, ANK_H, 0, -11, 0), 0), (12, (-0.125, -0.02, ANK_H, 0, -11, 0), 0)])
    for f in range(13):
        for s, t in (("l", L), ("r", R)):
            v = [float(c) for c in t(f)]; k.key(f, **{s + "foot": ank(*v[:3], tuple(v[3:])), s + "foot_rot": v[3:], s + "foot_sp": 0})
    return k


@_clip("box_slide_run", 12, False, views=("side", "back", "top"), exit_phase=0.5, speed=4.4,
       note="box_slide[0] -> run(0.5) while moving: weight rolls onto the left foot (on the surface f3-f8), left hand pushes off until f3, right leg steps through")
def _box_slide_run():
    k = KeyClip(12, ends=(0.0, 1.0)); k.key(0, _box_slide()(0)); E = _gait(0.5, _RUN); G = _gait(0.37, _RUN)
    NL = lambda p: {n: v for n, v in p.items() if not n[1:].startswith("foot")}
    k.key(12, NL(E)); k.key(9.4, {n: G[n] for n in ("hips", "hips_rot", "spine", "chest", "neck", "head", "lhand", "rhand", "lhand_rot", "rhand_rot", "lsh", "rsh")})
    k.key(9.4, lhand_sp=1, rhand_sp=1, lhab=0, lelbow=G["lelbow"], relbow=G["relbow"], lknee=G["lknee"], rknee=G["rknee"])
    k.key(3, hips=(0.02, -0.02, -0.67), hips_rot=(12, -10, 8), spine=(13, -3, -3), chest=(9, -4, -3), neck=(-9, 6, 0), head=(-8, 7, 0),
          lhand=(0.35, -0.24, 0.40), lhand_sp=0, lelbow=(0.5, -1, 0.3), lhab=0.6, rhand=(-0.38, 0.24, 0.80), rhand_sp=0, lknee=(0.8, 1, 0.3), rknee=(-0.3, 0.8, 0.8))
    k.key(1.3, lhand=(0.34, -0.32, 0.075), lhand_sp=0, lhab=1)
    k.key(5.4, hips=(0.02, 0.02, -0.40), hips_rot=(28, -4, 2), spine=(14, 0, 0), chest=(9, 0, 0), neck=(-17, 2, 0), head=(-16, 2, 0),
          lhand=(0.36, -0.22, 0.66), lhand_sp=0, lelbow=(0.6, -1, 0.1), lhab=0, rhand=(-0.28, 0.34, 0.86), rhand_sp=0, lknee=(0.25, 1, 0.25), rknee=(-0.15, 1, 0.5))
    k.key(7.4, hips=(0.01, 0.02, -0.18), hips_rot=(17, -1, -2), spine=(8, 1, 0), chest=(6, 1, 0), neck=(-12, 0, 0), head=(-11, 0, 0), lknee=(0.12, 1, 0.2), rknee=(-0.10, 1, 0.4))

    def foot(g, s):                                              # ankle (l, f, u) + foot_rot of a planted / swinging run foot
        r = g[s + "foot_rot"]; off = SOLE_BALL if r[0] > 0 else SOLE_HEEL
        return Vi(V(g[s + "foot"]) + Vector((0, 0, ANK_H)) + rz(r[1]) @ off - eul(r) @ off) + tuple(r)
    gr = [(f, foot(_gait(0.5 - (12 - f) / 20.0, _RUN), s)) for s in "lr" for f in (8, 9, 10, 11, 12)]
    L = Track([(0, (-0.06, 0.28, 0.088, 2, -20, 84), 0), (1.8, (0.02, 0.22, 0.15, 10, -6, 46)), (3.2, (0.07, 0.16, ANK_H, 0, 4, 0), 0.5)] + [(5, (0.065, -0.10, ANK_H + 0.004, 6, 4, 0)), (6.5, (0.06, -0.30, ANK_H + 0.035, 26, 4, 0))] + gr[:5])
    R = Track([(0, (-0.17, 0.72, 0.115, -18, -10, 0), 0), (2.5, (-0.14, 0.50, 0.22, -4, -8, 0)), (4.5, (-0.10, 0.20, 0.34, 20, -5, 0)), (6.2, (-0.07, 0.10, 0.34, 22, -4, 0))] + gr[5:])
    for f in range(13):
        for s, t in (("l", L), ("r", R)):
            v = [float(c) for c in t(f)]; k.key(f, **{s + "foot": ank(*v[:3], tuple(v[3:])), s + "foot_rot": v[3:], s + "foot_sp": 0})
    k.key(12, lfoot=E["lfoot"], lfoot_rot=E["lfoot_rot"], rfoot=E["rfoot"], rfoot_rot=E["rfoot_rot"])
    return k


# ====================================================================================================================
# LOW OBSTACLES: running step over a 0.5 m object, catch-step onto an edge. Both lead with the RIGHT foot, left foot pushes off
# ====================================================================================================================
def _gait_keys(k, rows):
    """Key body + arms of the run cycle at (frame, run phase); the legs are keyed by the caller."""
    for f, ph in rows:
        g = _gait(ph, _RUN); k.key(f, {n: v for n, v in g.items() if not (n[1:].startswith(("foot", "knee", "toe")))})


@_clip("vault_step", 12, False, ground=False, obstacle=dict(top=0.5, depth=0.5, speed=3.5, ctrl=0.146), plant=(0.35, 0.60), views=("side", "back"),
       note="running step over / onto a 0.5 m object: left foot pushes off f0-f2, right foot on top f4.2-f7.2 (sole 0.12 -> 0 m above the root), left leg swings through; run(0.18) -> run(0.0)")
def _vault_step():
    k = KeyClip(12, ends=(1.0, 1.0)); a, b = _gait(0.18, _RUN), _gait(0.0, _RUN)
    _gait_keys(k, [(0, 0.18), (2, 0.31), (4.4, 0.50), (7.2, 0.73), (9.5, 0.88), (12, 1.0)])
    k.key(0, a); k.key(12, b)
    k.key(2, hips=(0.0, 0.0, 0.0)); k.key(2, hips_rot=(5, 8, 2), spine=(6, -4, 0), chest=(5, -5, 0))
    k.key(5.4, hips=(-0.01, 0.0, -0.13), hips_rot=(15, 4, -2), spine=(8, -2, 0), chest=(6, -3, 0), neck=(-10, 0, 0), head=(-9, 0, 0))
    k.key(7.6, hips=(-0.01, 0.02, -0.03), hips_rot=(10, -8, -2))
    k.key(10, hips=(0.0, 0.0, -0.03), hips_rot=(4, -11, 0))
    # trail (left) leg: push-off, high heel, knee through, reach down
    k.key(2, lfoot=(0.06, -0.44, 0.02), lfoot_sp=0, lfoot_rot=(64, 4, 0), lknee=(0.10, 1, 0.15))
    k.key(4.2, lfoot=(0.07, -0.48, 0.40), lfoot_sp=0, lfoot_rot=(74, 4, 0)); k.key(6, lfoot=(0.08, -0.12, 0.58), lfoot_sp=0, lfoot_rot=(52, 4, 0), lknee=(0.12, 1, 0.3))
    k.key(7.8, lfoot=(0.08, 0.26, 0.48), lfoot_sp=0, lfoot_rot=(18, 4, 0), lknee=(0.10, 1, 0.5)); k.key(10, lfoot=(0.07, 0.40, 0.16), lfoot_sp=0, lfoot_rot=(-4, 4, 0), lknee=(0.10, 1, 0.3))
    # lead (right) leg: knee up, sole flat on the edge, rolls off over the toes
    k.key(2, rfoot=(-0.07, 0.12, 0.44), rfoot_sp=0, rfoot_rot=(14, -4, 0), rknee=(-0.10, 1, 0.5))
    k.key(4.2, rfoot=(-0.07, 0.24, 0.13), rfoot_sp=0, rfoot_rot=(-2, -4, 0), rknee=(-0.10, 1, 0.3)); k.key(5.7, rfoot=(-0.07, 0.01, 0.045), rfoot_sp=0, rfoot_rot=(4, -4, 0))
    k.key(7.2, rfoot=(-0.07, -0.24, 0.0), rfoot_sp=0, rfoot_rot=(38, -4, 0), rknee=(-0.10, 1, 0.15)); k.key(9, rfoot=(-0.06, -0.50, 0.16), rfoot_sp=0, rfoot_rot=(70, -4, 0))

    def post(f, Pp):
        Pp["nofloor"] = 1; Pp["surf_r"] = float(np.interp(f, [4.2, 5.7, 7.2], [0.13, 0.045, 0.0])) if 3.8 < f < 8 else -9.0
        Pp["surf_l"] = 0.0 if f < 2.5 else -9.0
    k.post = post
    return k


STEP_UP_H = 0.5                 # reference height of the edge above the root at frame 0 of step_up


def step_up_root(f):
    """Root height step_up is authored for: 0 at frame 0, the edge (STEP_UP_H) from frame 7 on."""
    return STEP_UP_H * smooth(f / 7.0)


@_clip("step_up", 9, False, ground=False, plant=(0.0, 0.9), views=("side", "back"),
       note="catch-step: right foot already on an edge 0.3-0.7 m (authored 0.5) above the root, strong push, left knee drives; ends in run(0.72)")
def _step_up():
    k = KeyClip(9, ends=(0.0, 1.0)); E = _gait(0.72, _RUN); EB = {n: v for n, v in E.items() if not n.startswith("rfoot")}
    k.key(0, hips=(0.0, 0.0, -0.06), hips_rot=(20, 6, -3), spine=(13, -2, 0), chest=(9, -3, 0), neck=(-16, 0, 0), head=(-14, 0, 0),
          lhand=(0.40, 0.20, 1.18), rhand=(-0.40, 0.02, 1.10), lelbow=(0.6, -0.8, -0.6), relbow=(-0.6, -1, -0.3), lhand_rot=(0, 5, 0), rhand_rot=(0, 5, 0),
          lfoot=(0.09, -0.22, 0.05), lfoot_sp=0, lfoot_rot=(44, 4, 0), lknee=(0.10, 1, 0.1), rknee=(-0.18, 1, 0.5))
    k.key(2, hips=(-0.01, 0.05, -0.14), hips_rot=(25, 4, -3), spine=(15, 0, 0), chest=(11, 0, 0), neck=(-19, 0, 0), head=(-17, 0, 0),
          lhand=(0.36, -0.14, 1.06), rhand=(-0.36, -0.10, 1.04), relbow=(-0.6, -1, -0.1), lelbow=(0.6, -1, -0.1), lfoot=(0.09, -0.32, 0.09), lfoot_sp=0, lfoot_rot=(56, 4, 0))
    k.key(5, hips=(-0.02, 0.03, -0.05), hips_rot=(9, -4, -1), spine=(5, 5, 0), chest=(3, 7, 0), neck=(-6, -5, 0), head=(-5, -6, 0),
          lhand=(0.33, -0.20, 1.06), rhand=(-0.24, 0.30, 1.28), relbow=(-0.5, -0.8, -0.7), lfoot=(0.08, 0.00, 0.34), lfoot_sp=0, lfoot_rot=(40, 4, 0), lknee=(0.10, 1, 0.3), rknee=(-0.12, 1, 0.2))
    k.key(7, hips=(-0.01, 0.03, 0.0), hips_rot=(5, -9, 0), lfoot=(0.07, 0.24, 0.42), lfoot_sp=0, lfoot_rot=(14, 4, 0), lknee=(0.08, 1, 0.5))
    k.key(9, EB)
    fw = Track([(0, 0.24, 0), (3, 0.16), (5, 0.02), (7, -0.16), (9, E["rfoot"][1])]); pt = Track([(0, -4, 0), (3, 2), (5, 10), (7, 26), (9, E["rfoot_rot"][0])])
    for f in range(10):
        t = smooth((f - 7) / 2.0)
        k.key(f, rfoot=(-0.07 * (1 - t) + E["rfoot"][0] * t, float(fw(f)[0]), (STEP_UP_H - step_up_root(f)) + E["rfoot"][2] * t), rfoot_sp=0, rfoot_rot=(float(pt(f)[0]), -4 * (1 - t) + E["rfoot_rot"][1] * t, 0))

    def post(f, Pp):
        Pp["nofloor"] = 1; Pp["surf_r"] = STEP_UP_H - step_up_root(f) if f < 8 else -9.0; Pp["surf_l"] = -9.0
    k.post = post
    return k


# ====================================================================================================================
# WALL RUN UP (loop) + 360 SPIN VAULT
# ====================================================================================================================
WALL_UP_X = 0.42                # wall plane in front of the root
WALL_UP_TRAVEL = 0.55           # way of a planted foot down the wall per contact
_WU_ST = 0.42                   # contact part of the cycle


def _wu_leg(p):
    """(ankle forward, ankle up, pitch, toe bend) of one foot; p = 0: toes meet the wall."""
    return (float(_WU_F(p % 1.0)[0]), float(_WU_U(p % 1.0)[0]), float(_WU_P(p % 1.0)[0]), float(_WU_T(p % 1.0)[0]))


_WU_F = Track([(0, 0.271, 0), (0.2, 0.271, 0), (0.42, 0.263, 0.3), (0.53, 0.13), (0.68, -0.04), (0.82, 0.03), (0.92, 0.19)], period=1.0)
_WU_U = Track([(0, 0.80, 0.55), (0.14, 0.80 - 0.55 * 0.14 / 0.42), (0.28, 0.80 - 0.55 * 0.28 / 0.42), (0.42, 0.25), (0.52, 0.20), (0.68, 0.40), (0.84, 0.72), (0.94, 0.84)], period=1.0)
_WU_P = Track([(0, -66, 0), (0.25, -65, 0), (0.42, -52), (0.55, 0), (0.70, 28), (0.85, -12), (0.95, -56)], period=1.0)
_WU_T = Track([(0, 24, 0), (0.25, 25, 0), (0.42, 46, 0), (0.62, 0, 0), (0.9, 5)], period=1.0)


@_clip("wall_run_up", 16, True, ground=False, wall_ahead=WALL_UP_X, speed=round(WALL_UP_TRAVEL / (_WU_ST * 16 / 30.0), 2), views=("side", "back"),
       note="running straight up a wall 0.42 m in front; left foot meets the wall at 0 %, right foot at 50 %")
def _wall_run_up():
    def fn(f):
        ph = f / 16.0; w = 2 * math.pi * ph; c = math.cos(w - 0.35); s = math.sin(w); s2 = math.sin(2 * w - 0.9)
        p = P(hips=(0.02 * s, -0.10 + 0.012 * s2, 0.0 + 0.030 * s2), hips_rot=(7 + 1.5 * s2, -11 * math.cos(w - 0.15), -5 * math.sin(w + 0.2)),
              spine=(1, 9 * c, 2.5 * s), chest=(-6 - 1.5 * s2, 11 * c, 2.5 * s), neck=(-15, -4 * c, 0), head=(-20, -5 * c, 0))
        for sd, sg, off in (("l", 1, 0.0), ("r", -1, 0.5)):
            a, u, pit, toe = _wu_leg(ph + off); rot = (pit, sg * 3, 0)
            p[sd + "foot"] = ank(sg * 0.085, a, u, rot); p[sd + "foot_rot"] = rot; p[sd + "foot_sp"] = (0,); p[sd + "toe"] = (toe,); p[sd + "knee"] = (sg * 0.16, 1, 0.35)
            k = 0.5 * (1 - sg * math.cos(w - 0.25))               # 1 = arm up (opposite knee is up); a pull down while the knee drives
            e = smooth(k); p[sd + "hand"] = (sg * (0.30 - 0.07 * e), 0.16 + 0.10 * math.sin(math.pi * e) + 0.10 * e, 1.14 + 0.78 * e)
            p[sd + "elbow"] = (sg * (0.6 + 0.3 * e), -0.9 + 0.7 * e, -0.5); p[sd + "hand_rot"] = (-10 * (1 - e), 10 - 30 * e, 0); p[sd + "sh"] = (6 * e, 0)
        p["nofloor"] = 1; p["surf_l"] = p["surf_r"] = -9.0
        return p
    return fn


@_clip("vault_spin", 16, False, ground=False, obstacle=dict(top=1.0, depth=0.5, speed=5.0, ctrl=0.55), plant=(0.25, 0.45), views=("side", "back", "top"),
       note="360 spin vault: both hands on top (left side of his way), the body turns once to his left round the hands, legs together; run(0.5) -> run(0)")
def _vault_spin():
    k = KeyClip(16, ends=(1.0, 1.0)); k.key(0, RUN5); E = dict(RUN0); k.key(16, {n: v for n, v in E.items() if n != "hips_rot"})
    hr = Track([(0, RUN5["hips_rot"]), (2.4, (32, 14, 0)), (4.2, (60, 46, 0)), (6.0, (72, 96, 0)), (7.5, (62, 146, 0)), (9.5, (34, 222, 4)), (11.5, (14, 296, 4)),
                (13.5, (5, 340, 1)), (16, (E["hips_rot"][0], 360 + E["hips_rot"][1], E["hips_rot"][2]))])
    for f in range(17): k.key(f, hips_rot=tuple(float(x) for x in hr(f)))
    k.key(2.4, hips=(-0.03, 0.10, -0.10), spine=(6, 2, 0), chest=(4, 2, 0), neck=(-16, 0, 0), head=(-14, 0, 0),
          lhand=(0.24, 0.44, 1.16), rhand=(-0.14, 0.50, 1.16), lelbow=(0.9, -0.4, -0.2), relbow=(-0.9, -0.4, -0.2),
          lfoot=(0.07, 0.10, 0.36), lfoot_sp=1, lfoot_rot=(30, 2, 0), rfoot=(-0.07, -0.40, 0.10), rfoot_sp=1, rfoot_rot=(60, -2, 0))
    k.key(4.2, hips=(-0.09, 0.19, -0.33), spine=(2, 0, 0), chest=(0, 0, 0), neck=(-16, -6, 0), head=(-16, -8, 0),
          lhand=(0.20, 0.50, 1.40), rhand=(-0.20, 0.50, 1.40), lfoot=(0.055, -0.24, 0.20), lfoot_sp=1, lfoot_rot=(56, 2, 0), rfoot=(-0.055, -0.34, 0.20), rfoot_sp=1, rfoot_rot=(62, -2, 0))
    k.key(6, hips=(-0.15, 0.20, -0.50), spine=(-4, 0, 0), chest=(-4, 0, 0), neck=(-12, -18, 0), head=(-12, -24, 0),
          lhand=(0.20, 0.50, 1.42), rhand=(-0.20, 0.52, 1.42), lfoot=(0.05, -0.30, 0.16), lfoot_sp=1, lfoot_rot=(62, 1, 0), rfoot=(-0.05, -0.30, 0.16), rfoot_sp=1, rfoot_rot=(62, -1, 0),
          lknee=(0.05, 1, 0.1), rknee=(-0.05, 1, 0.1))
    k.key(7.8, hips=(-0.12, 0.15, -0.52), spine=(-2, 4, 0), chest=(0, 6, 0), neck=(-6, 12, 0), head=(-6, 20, 0),
          lhand=(0.22, 0.34, 1.34), rhand=(-0.18, 0.46, 1.36), lfoot=(0.05, -0.20, 0.24), lfoot_sp=1, lfoot_rot=(56, 1, 0), rfoot=(-0.05, -0.20, 0.24), rfoot_sp=1, rfoot_rot=(56, -1, 0))
    k.key(9.8, hips=(-0.06, 0.06, -0.32), spine=(8, 8, 0), chest=(8, 9, 0), neck=(-4, 20, 0), head=(-4, 34, 0), lhand=(0.14, 0.30, 1.28), rhand=(-0.10, 0.32, 1.30), lelbow=(0.9, -0.4, -0.7), relbow=(-0.9, -0.4, -0.7),
          lfoot=(0.06, 0.10, 0.40), lfoot_sp=1, lfoot_rot=(28, 2, 0), rfoot=(-0.06, 0.04, 0.42), rfoot_sp=1, rfoot_rot=(36, -2, 0), lknee=(0.08, 1, 0.5), rknee=(-0.08, 1, 0.5))
    k.key(12, hips=(-0.02, 0.01, -0.13), spine=(6, 6, 0), chest=(6, 7, 0), neck=(-5, 10, 0), head=(-5, 18, 0), lhand=(0.28, 0.16, 1.24), rhand=(-0.28, 0.24, 1.26),
          lfoot=(0.07, 0.28, 0.24), lfoot_sp=1, lfoot_rot=(4, 3, 0), rfoot=(-0.07, -0.02, 0.34), rfoot_sp=1, rfoot_rot=(40, -3, 0), lknee=(0.08, 1, 0.3), rknee=(-0.08, 1, 0.3))
    k.key(14, hips=(0, 0, -0.05), lfoot=(0.06, 0.34, 0.09), lfoot_sp=1, lfoot_rot=(-5, 4, 0), rfoot=(-0.07, -0.28, 0.32), rfoot_sp=1, rfoot_rot=(60, -4, 0))
    info = CLIPS["vault_spin"]

    def post(f, Pp):
        _plant_hand(Pp, info, "l", 0.12, 0.40, window(f, 1.4, 4.0, 5.8, 7.4), f, yaw=1.2)
        _plant_hand(Pp, info, "r", 0.38, 0.25, window(f, 1.4, 4.0, 6.9, 8.6), f, yaw=1.0)
    k.post = post
    return k


# ====================================================================================================================
# SWORD WHILE RUNNING: carry (in phase with `run`), attack chain on running legs, slide and wall-run cuts
# ====================================================================================================================
def _run_sword(ph):
    """Run cycle at phase ph, sword trailing low beside / behind the right hip."""
    w = 2 * math.pi * ph; p = _gait(ph, _RUN); c = math.cos(w - 0.45); s2 = math.sin(2 * w - 0.9)
    p["sword"] = (1,); p["rhand_sp"] = (1,); p["relbow"] = (-0.45, -1, 0.05)
    p["rhand"] = (-0.41, -0.17 + 0.055 * c, 1.055 + 0.012 * s2); p["rblade"] = (-0.40 - 0.05 * c, -0.84, -0.40 + 0.05 * s2)
    return p


@_clip("run_sword", 20, True, sword=True, speed=CLIPS["run"]["speed"], views=("back", "side", "top"),
       note="same phase, legs and torso as `run`; sword arm low and back, blade trailing behind and outward, left arm pumps")
def _run_sword_c():
    return lambda f: _run_sword(f / 20.0)


_RS_LOWER = ("lfoot", "rfoot", "lfoot_rot", "rfoot_rot", "lknee", "rknee", "hips", "lhand", "lelbow", "lhand_rot", "lsh")


def _run_attack(n, ph0, ph1, first, last, yaw=(), drop=(), ends=(0.4, 0.4), legs=None):
    """KeyClip on running legs: pelvis path, legs and the pumping left arm come from the run cycle on every frame (phase ph0 -> ph1);
    yaw / drop = extra pelvis yaw (deg) / height (m) tracks. Torso and sword arm are keyed by the caller."""
    k = KeyClip(n, ends=ends); k.key(0, first); k.key(n, last)
    ty = Track(list(yaw) or [(0, 0)]); td = Track(list(drop) or [(0, 0)])
    for f in range(n + 1):
        g = _gait(ph0 + (ph1 - ph0) * f / n, _RUN); y = float(ty(f)[0]); h = g["hips_rot"]
        d = {m: g[m] for m in _RS_LOWER}; d["lfoot_sp"] = d["rfoot_sp"] = 0
        d["hips"] = (g["hips"][0], g["hips"][1], g["hips"][2] + float(td(f)[0])); d["hips_rot"] = (h[0], h[1] + y, h[2])
        for s in "lr":                                           # a turned pelvis takes the knees and feet along
            l, fw, u = g[s + "knee"]; yy = math.radians(y); d[s + "knee"] = (l * math.cos(yy) + fw * math.sin(yy), fw * math.cos(yy) - l * math.sin(yy), u)
            d[s + "foot_rot"] = (g[s + "foot_rot"][0], g[s + "foot_rot"][1] + y * (1.0 if n == 18 else 0.35), 0)
        if legs: d.update(legs(f, g) or {})
        k.key(f, d)
    return k


R1_PH, R2_PH, R3_PH = 0.75, 0.35, 0.95       # run phase of frame 0 of run_combo_1 / 2 / 3 (run_combo_3 ends at 0.75 again)


def _r1_end():
    p = _run_sword(R2_PH)
    p.update(spine=(1, 13, 2), chest=(-1, 16, 3), neck=(-2, -13, 0), head=(-2, -18, 0), rhand=(0.13, 0.36, 1.52), rblade=(0.88, 0.05, 0.47), relbow=(-0.8, 0.1, -0.7))
    return p


@_clip("run_combo_1", 12, False, sword=True, strike=(0.25, 0.60), sweep="low right -> high left (rising forehand)", phase=(0.75, 0.35), views=("back", "side", "top"),
       note="from the trailing carry, left foot lands at f5 and drives the cut; starts = run_sword(0.75)")
def _run_combo_1():
    k = _run_attack(12, 0.75, 1.35, _run_sword(R1_PH), _r1_end(), yaw=[(0, 0), (2.4, -9), (5, 3), (7, 14), (9, 12), (12, 0)], drop=[(0, 0), (2.5, -0.05), (5, -0.03), (7.5, 0.02), (12, 0)])
    k.key(2.4, spine=(7, -14, -3), chest=(5, -18, -3), neck=(-7, 14, 0), head=(-6, 20, 0))
    k.key(4, spine=(6, -7, -2), chest=(4, -9, -2), neck=(-6, 7, 0), head=(-5, 9, 0))
    k.key(5.5, spine=(2, 6, 1), chest=(0, 8, 1), neck=(-3, -4, 0), head=(-3, -6, 0))
    k.key(7.5, spine=(-3, 16, 4), chest=(-6, 21, 4), neck=(2, -16, 0), head=(1, -22, 0))
    for f, p in ((2, (-0.48, -0.14, 1.06)), (3, (-0.48, 0.06, 1.06)), (4, (-0.34, 0.36, 1.13)), (5, (-0.08, 0.57, 1.30)), (6, (0.08, 0.52, 1.50)), (7, (0.14, 0.41, 1.62)), (8.5, (0.16, 0.34, 1.67))): k.key(f, rhand=p)
    for f, e in ((2.5, (-0.3, -0.8, -0.7)), (4.5, (-0.4, -0.2, -1)), (7, (-0.8, 0.0, -1))): k.key(f, relbow=e)
    _arc(k, _plane((-0.80, 0, -0.55)), [(2, -56), (3, -28), (4, 28), (5, 88), (6, 138), (7, 166), (8, 180), (9, 185)])
    return k


@_clip("run_combo_2", 12, False, sword=True, strike=(0.25, 0.60), sweep="left -> right, flat, chest height (backhand)", phase=(0.35, 0.95), views=("back", "side", "top"),
       note="on the right foot (lands at f3), arm long; blade runs out behind him into the trailing carry; ends = run_sword(0.95)")
def _run_combo_2():
    def arm(f, g):                                               # left arm stays back until the blade has passed
        w = window(f, 0, 2, 5, 9); m = lambda a, b: tuple(x + (y - x) * w for x, y in zip(a, b))
        return dict(lhand=m(g["lhand"], (0.40, -0.16, 1.14)), lelbow=m(g["lelbow"], (0.6, -1, -0.2)))
    k = _run_attack(12, 0.35, 0.95, _r1_end(), _run_sword(R3_PH), yaw=[(0, 0), (2.5, 10), (4.5, 0), (6.5, -16), (8.5, -15), (12, 0)], drop=[(0, 0), (4, -0.03), (8, 0), (12, 0)], legs=arm)
    k.key(2.5, spine=(4, 16, 2), chest=(3, 20, 2), neck=(-5, -16, 0), head=(-5, -24, 0))
    k.key(4, spine=(5, 8, 1), chest=(4, 11, 1), neck=(-6, -8, 0), head=(-5, -12, 0))
    k.key(5.5, spine=(4, -5, -1), chest=(3, -6, -1), neck=(-5, 6, 0), head=(-5, 8, 0))
    k.key(7.5, spine=(3, -14, -3), chest=(2, -18, -3), neck=(-4, 15, 0), head=(-4, 21, 0))
    for f, p in ((2.5, (0.20, 0.33, 1.38)), (3.4, (0.15, 0.46, 1.38)), (4.3, (-0.06, 0.60, 1.38)), (5.3, (-0.36, 0.54, 1.38)), (6.3, (-0.58, 0.28, 1.36)), (7.8, (-0.63, 0.02, 1.28)), (10, (-0.52, -0.13, 1.13))): k.key(f, rhand=p)
    for f, e in ((2.5, (-1, 0.2, -0.1)), (4.3, (-1, -0.1, -0.2)), (6.3, (-0.2, -0.8, -0.8)), (9, (-0.3, -1, -0.5))): k.key(f, relbow=e)
    _arc(k, _plane((1, 0, 0.0), (0, 1, 0.10)), [(2, -24), (3, -4), (4, 50), (5, 112), (6, 160), (7, 188), (8, 203), (9, 214)])
    return k


def _leg_local(k, sd, f0, f1, mid):
    """Re-key one leg between f0 and f1 in PELVIS space (airborne part of a spin). mid = (frame, ankle, foot_rot, knee pole)."""
    smp = k.build(); rows = []

    def loc(f):
        p = smp(f); H = _body(p)[2]["Hips"]; w = p[sd + "foot"][0] if isinstance(p[sd + "foot"], Dual) else p[sd + "foot"]; r = p[sd + "foot_rot"]
        off = SOLE_BALL if r[0] > 0 else SOLE_HEEL; kn = p[sd + "knee"][0] if isinstance(p[sd + "knee"], Dual) else p[sd + "knee"]
        return Vi(H.inv_ap(V(w) + Vector((0, 0, ANK_H)) + rz(r[1]) @ off - eul(r) @ off)), H.q.inverted() @ eul(r), Vector(Vi(H.q.inverted() @ V(kn))).normalized()
    for f in (f0 - 1, f0, f1, f1 + 1): rows.append((f,) + loc(f))
    rows += [(f, a, eul(r), Vector(n).normalized()) for f, a, r, n in mid]; rows.sort(key=lambda r: r[0]); qs = [r[2].copy() for r in rows]
    for i in range(1, len(qs)):
        if qs[i].dot(qs[i - 1]) < 0: qs[i].negate()
    ta = Track([(r[0], r[1]) for r in rows]); tq = Track([(r[0], tuple(q)) for r, q in zip(rows, qs)]); tn = Track([(r[0], tuple(r[3])) for r in rows])
    out = []
    for f in range(f0 + 1, f1):
        e = Quaternion([float(c) for c in tq(f)]).normalized().to_euler("YXZ"); a = [float(c) for c in ta(f)]
        out.append((f, {sd + "foot": (a[0], a[1], a[2] - ANK_H), sd + "foot_sp": 1, sd + "foot_rot": tuple(math.degrees(c) for c in (e.x, e.z, e.y)), sd + "knee": tuple(float(c) for c in tn(f))}))
    return out


@_clip("run_combo_3", 18, False, sword=True, strike=(0.25, 0.62), sweep="360 deg to his left (counter-clockwise from above), wide horizontal forehand", phase=(0.95, 0.75), views=("back", "side", "top"),
       note="finisher: left foot pushes into a low spinning leap (pelvis +360 deg), right foot lands at f12 and he runs on; ends = run_sword(0.75)")
def _run_combo_3():
    Y = [(0, 0), (2.2, -6), (4, 42), (6, 132), (8, 232), (10, 312), (12, 352), (14, 364), (18, 360)]
    ty = Track(Y)

    def legs(f, g):
        if f <= 4:                                               # left foot planted, turning on the ball
            y = float(ty(f)[0]) * 0.8; r = g["lfoot_rot"]; d0 = _dirv(r[1]); b = (g["lfoot"][0] + 0.15 * d0[0], g["lfoot"][1] + 0.15 * d0[1]); d = _dirv(r[1] + y)
            return dict(lfoot=(b[0] - 0.15 * d[0], b[1] - 0.15 * d[1], g["lfoot"][2]), lfoot_rot=(r[0] if f <= 1 else max(r[0], 2.0 * f), r[1] + y, 0))
    last = _run_sword(R1_PH)
    k = _run_attack(18, 0.95, 1.75, _run_sword(R3_PH), {n: v for n, v in last.items() if n not in _RS_LOWER and n != "hips_rot"}, yaw=Y,
                    drop=[(0, 0), (2.5, -0.07), (5.5, 0.03), (8, 0.06), (11.5, -0.04), (13, -0.07), (18, 0)], legs=legs)
    air_ = _leg_local(k, "l", 4, 13, [(6.5, (0.10, -0.20, 0.40), (44, 2, 0), (0.15, 1, 0.1)), (9.5, (0.10, -0.22, 0.44), (50, 2, 0), (0.15, 1, 0.1))]) \
        + _leg_local(k, "r", 2, 12, [(5, (-0.12, 0.16, 0.48), (22, -4, 0), (-0.25, 1, 0.5)), (8, (-0.10, 0.24, 0.42), (10, -4, 0), (-0.2, 1, 0.5)), (10.3, (-0.09, 0.28, 0.20), (-4, -4, 0), (-0.12, 1, 0.2))])
    for f, d in air_: k.key(f, **d)
    k.key(2.4, spine=(6, -15, -3), chest=(4, -19, -4), neck=(-6, 15, 0), head=(-5, 24, 0))
    k.key(5, spine=(5, -12, -2), chest=(4, -15, -3), neck=(-5, 18, 0), head=(-5, 32, 0))
    k.key(8, spine=(5, -2, 0), chest=(4, -2, 0), neck=(-5, 12, 0), head=(-5, 24, 0))
    k.key(10.5, spine=(6, 11, 2), chest=(5, 14, 2), neck=(-7, -6, 0), head=(-6, -8, 0))
    k.key(12.5, spine=(5, 14, 2), chest=(4, 18, 2), neck=(-6, -14, 0), head=(-5, -20, 0))
    k.key(15.5, spine=(4, 2, 0), chest=(3, 2, 0), neck=(-5, -1, 0), head=(-4, -1, 0))
    for f, p in ((2.4, (-0.58, -0.10, 1.22)), (4.5, (-0.68, 0.06, 1.35)), (7, (-0.66, 0.18, 1.36)), (9, (-0.42, 0.48, 1.34)), (10.5, (-0.08, 0.58, 1.31)), (12, (0.14, 0.44, 1.26)), (13.4, (0.10, 0.38, 1.16)),
                 (15, (-0.20, 0.30, 1.06)), (16.5, (-0.38, 0.02, 1.04))): k.key(f, rhand=p)
    for f, e in ((2.4, (-0.2, -0.8, -0.8)), (6, (0.0, -0.2, -1)), (9, (-0.2, 0, -1)), (10.5, (-0.5, 0, -1)), (12, (-1, 0.0, -0.5)), (15, (-0.8, -0.6, -0.4))): k.key(f, relbow=e)
    _arc(k, _plane((1, 0, 0.0), (0, 1, 0.16)), [(2, 232), (3, 216), (5, 198), (7, 180), (8, 164), (9, 138), (10, 104), (11, 66), (12, 36), (13, 20)])
    k.key(0, redge=(0, 1, 0), redge_w=0); k.key(12, redge=(0, 1, 0), redge_w=0); k.key(17, redge=(0, 1, 0), redge_w=0)      # forearm rolls back in steps
    k.key(13, redge=(1.2, -0.5, 0), redge_w=0.4); k.key(14, redge=(0, 1, 0), redge_w=0); k.key(15, redge=(0, 1, 0), redge_w=0, relbow=(-0.7, 0.3, 0.4)); k.key(16, redge=(1.5, 1.1, 0.3), redge_w=0.4, relbow=(-0.8, 0.1, 0.4))
    k.key(14.4, rblade=(0.52, 0.62, -0.58)); k.key(15.6, rblade=(-0.22, 0.60, -0.76)); k.key(16.8, rblade=(-0.62, -0.28, -0.70))
    return k


# ---- slide: one-handed sweep at shin height over the leading leg
def _slide_sword(f=0):
    p = _slide()(f); p.update(sword=(1,), rhand=(-0.50, -0.02, 0.66), rhand_sp=(0,), rblade=(-0.62, 0.72, 0.22), relbow=(-0.6, -0.8, -0.6)); return p


@_clip("slide_slash", 12, False, sword=True, strike=(0.25, 0.58), sweep="right -> left, shin height", base="slide", views=("back", "side", "top"),
       note="out of slide[0] (legs and left hand stay in the slide), back to slide[0] with the sword in hand")
def _slide_slash():
    S = _slide_sword(); k = KeyClip(12); k.key(0, S); k.key(12, S)
    k.key(2.5, hips_rot=(-24, -4, -6), spine=(-2, -12, 0), chest=(0, -16, 0), neck=(12, 10, 0), head=(14, 16, 0), rhand=(-0.68, -0.12, 0.60), rhand_sp=0, relbow=(-0.3, -0.9, -0.5))
    k.key(4, hips_rot=(-18, 4, -5), spine=(6, -6, 1), chest=(6, -8, 1), neck=(6, 6, 0), head=(8, 9, 0), rhand=(-0.58, 0.18, 0.57), rhand_sp=0, relbow=(-0.3, -0.4, -0.9))
    k.key(5, rhand=(-0.30, 0.36, 0.60), rhand_sp=0, relbow=(-0.5, -0.1, -0.9))
    k.key(6, hips_rot=(-15, 14, -4), spine=(10, 6, 3), chest=(9, 8, 3), neck=(0, -4, 0), head=(4, -8, 0), rhand=(0.00, 0.38, 0.61), rhand_sp=0, relbow=(-0.8, 0, -0.6))
    k.key(7.2, hips_rot=(-16, 18, -4), spine=(8, 13, 3), chest=(7, 17, 3), neck=(2, -11, 0), head=(4, -20, 0), rhand=(0.22, 0.24, 0.62), rhand_sp=0, relbow=(-1, 0.1, -0.2))
    k.key(8.6, rhand=(0.24, 0.16, 0.68), rhand_sp=0, relbow=(-1, 0.1, 0.0))
    k.key(10.3, hips_rot=(-23, 9, -5), spine=(-1, 4, 2), chest=(0, 5, 2), neck=(10, -3, 0), head=(12, -5, 0), rhand=(-0.16, 0.20, 0.78), rhand_sp=0, rblade=(0.10, 0.84, 0.50), relbow=(-0.8, -0.5, -0.6))
    tr = Track([(2.5, -24), (3, -14), (4, 26), (5, 78), (6, 128), (7, 160), (8, 172), (9, 168)])
    for f in (2.5, 3, 4, 5, 6, 7, 8, 9):                         # root space: the blade skims the floor and lifts over the leading foot
        a = math.radians(float(tr(f)[0])); k.key(f, rblade=(-math.cos(a), math.sin(a), -0.20 - 0.12 * max(math.sin(a), 0)), rhand_sp=0)
    k.key(0, rhand_sp=0); k.key(12, rhand_sp=0)
    return k


# ---- wall run: outward cut away from the wall
def _wallrun_slash_keys(wall_left):
    cyc = (lambda ph: _wallrun_left(ph % 1.0)) if wall_left else (lambda ph: mirror(_wallrun_left((ph + 0.5) % 1.0)))

    def carry(f):
        p = dict(cyc(f / 15.0)); p.update(sword=(1,), rhand_sp=(1,))
        q = dict(rhand=(-0.56, 0.02, 1.20), rblade=(-0.62, -0.60, 0.25), relbow=(-0.3, -0.8, -0.8)) if wall_left else dict(rhand=(-0.34, 0.20, 1.18), rblade=(-0.10, 0.62, 0.78), relbow=(-0.5, -1, -0.5))
        p.update(q); return p
    k = KeyClip(12); torso = ("spine", "chest", "neck", "head", "rhand", "rblade", "relbow", "rhand_rot")
    for f in range(13):
        p = carry(f); k.key(f, p if f in (0, 12) else {n: v for n, v in p.items() if n not in torso})
    sp = carry(3); s, c, n, h = (sp[x] for x in ("spine", "chest", "neck", "head"))

    def T(f, pit, y, r):                                         # torso = wall-run posture + twist; the head keeps looking ahead
        k.key(f, spine=(s[0] + pit, y * 0.45, s[2] + r), chest=(c[0] + pit, y * 0.55, c[2] + r), neck=(n[0] - pit, n[1] - y * 0.35, n[2] - r), head=(h[0] - pit, h[1] - y * 0.50, h[2] - r))
    return k, T


@_clip("wallrun_slash", 12, False, sword=True, strike=(0.25, 0.58), sweep="from above -> right, outwards and down (wall on the LEFT)", phase=(0.0, 0.8), base="wallrun_left", views=("back", "side", "top"),
       note="for wallrun_left: backhand cut away from the wall, legs = wallrun_left f0-f12, left hand stays on the wall")
def _wallrun_slash():
    k, T = _wallrun_slash_keys(True)
    T(2.6, -3, 22, 0); T(4, 0, 12, -1); T(5.5, 3, -10, -3); T(7.5, 3, -30, -4); T(9.5, 1, -18, -2)
    for f, p in ((1.3, (-0.42, 0.26, 1.50)), (2.6, (-0.05, 0.34, 1.66)), (3.6, (-0.12, 0.44, 1.70)), (4.5, (-0.34, 0.48, 1.62)), (5.5, (-0.58, 0.34, 1.48)), (6.5, (-0.66, 0.14, 1.34)), (8, (-0.64, 0.02, 1.22))): k.key(f, rhand=p)
    for f, e in ((2.6, (-1, 0.3, -0.3)), (4.5, (-0.8, -0.2, -0.6)), (6.5, (-0.3, -0.7, -0.8))): k.key(f, relbow=e)
    k.key(1.3, rblade=(-0.35, 0.10, 0.93))
    _arc(k, _plane((0.35, 0.05, 0.94), (-0.80, 0.60, 0.05)), [(2.6, -18), (3.6, 2), (4.5, 44), (5.5, 98), (6.5, 138), (7.5, 158), (8.5, 164)])
    return k


@_clip("wallrun_slash_right", 12, False, sword=True, strike=(0.25, 0.58), sweep="from above -> left, outwards and down (wall on the RIGHT)", phase=(0.0, 0.8), base="wallrun_right", views=("back", "side", "top"),
       note="for wallrun_right: forehand cut across the body away from the wall, legs = wallrun_right f0-f12")
def _wallrun_slash_right():
    k, T = _wallrun_slash_keys(False)
    T(2.6, -4, -24, 0); T(4, 0, -12, 1); T(5.5, 4, 10, 3); T(7.5, 5, 30, 4); T(9.5, 2, 16, 2)
    for f, p in ((1.3, (-0.34, 0.14, 1.46)), (2.6, (-0.30, 0.06, 1.72)), (3.6, (-0.28, 0.26, 1.76)), (4.5, (-0.14, 0.50, 1.62)), (5.5, (0.06, 0.54, 1.40)), (6.5, (0.16, 0.42, 1.22)), (8, (0.17, 0.35, 1.14)), (10, (-0.10, 0.34, 1.12))): k.key(f, rhand=p)
    for f, e in ((2.6, (-0.5, 0.2, -1)), (4.5, (-0.5, 0.1, -1)), (6, (-0.8, 0.0, -0.6)), (7.5, (-1, 0.1, 0.0)), (10, (-0.8, -0.5, -0.5))): k.key(f, relbow=e)
    k.key(1.3, rblade=(-0.12, 0.10, 0.99))
    _arc(k, _plane((-0.22, -0.10, 0.97), (0.55, 0.82, 0.05)), [(2.6, -26), (3.6, -2), (4.5, 42), (5.5, 92), (6.5, 124), (7.5, 138), (8.5, 140)])
    k.key(0, redge=(0, 1, 0), redge_w=0); k.key(12, redge=(0, 1, 0), redge_w=0); k.key(4, redge=(0, 1, 0), redge_w=0); k.key(7, redge=(0, 1, 0), redge_w=0)
    k.key(5, redge=(1.0, 0.8, -1.9), redge_w=0.9, relbow=(-0.5, -0.7, -0.4)); k.key(6, redge=(1.0, -1.0, -1.2), redge_w=0.4, relbow=(-0.5, -0.1, -0.1))
    k.key(10, rblade=(0.35, 0.80, 0.10))
    return k


# ====================================================================================================================
# TRICK ATTACKS: every trick has its own cut. Flips: the game turns the whole body round the centre of mass, the pose is in the body frame
# ====================================================================================================================
def _arm_over(base, k, names=("sword", "rhand", "rhand_sp", "rblade", "relbow", "redge", "redge_w")):
    """frame -> pose of `base` with the right arm (and other `names`) of KeyClip k."""
    s = k.build()

    def fn(f):
        p = dict(base(f)); q = s(f)
        for n in names: p[n] = q[n]
        return p
    return fn


def _twisted(p, pit, y, r=0.0):
    """Torso twist on top of a base pose: y deg to the left shared by spine / chest, the head keeps its direction."""
    q = dict(p); add = lambda n, d: q.__setitem__(n, tuple(a + b for a, b in zip(p[n], d)))
    add("spine", (pit * 0.5, y * 0.45, r * 0.5)); add("chest", (pit * 0.5, y * 0.55, r * 0.5)); add("neck", (-pit * 0.4, -y * 0.35, -r * 0.4)); add("head", (-pit * 0.5, -y * 0.45, -r * 0.4))
    return q


TUCK_S = P(AIR_TUCK, sword=1, rhand=(-0.36, 0.26, 1.16), rhand_sp=1, rblade=(-0.50, 0.84, 0.10), relbow=(-0.8, -0.8, -0.2), lhand=(0.20, 0.44, 1.06), lhand_sp=1, lhand_rot=(0, 10, 0))


@_clip("flip_front_slash", 16, False, sword=True, ground=False, strike=(0.27, 0.56), sweep="two hands, from behind over the head down to in front of the feet", base="air_tuck", views=("side", "back"),
       note="front flip: opens out of the tuck, both hands cleave with the rotation, then tucks again; left hand on the grip f3-f10")
def _flip_front_slash():
    k = KeyClip(16); k.key(0, TUCK_S); k.key(16, TUCK_S)
    k.key(3.6, spine=(-6, 0, 0), chest=(-10, 0, 0), neck=(4, 0, 0), head=(2, 0, 0), lhand=(0.05, 0.05, 1.86), lelbow=(1, 0.3, -0.2), lfoot=(0.10, 0.02, 0.44), lfoot_rot=(44, 4, 0), rfoot=(-0.10, -0.10, 0.40), rfoot_rot=(50, -4, 0))
    k.key(5.4, spine=(4, 0, 0), chest=(0, 0, 0), neck=(-2, 0, 0), head=(-2, 0, 0), lfoot=(0.09, -0.05, 0.16), lfoot_rot=(40, 3, 0), rfoot=(-0.09, -0.12, 0.14), rfoot_rot=(46, -3, 0), lknee=(0.1, 1, 0.3), rknee=(-0.1, 1, 0.3))
    k.key(7.6, spine=(25, 0, 0), chest=(21, 0, 0), neck=(2, 0, 0), head=(0, 0, 0), lfoot=(0.07, 0.08, 0.04), lfoot_rot=(26, 2, 0), rfoot=(-0.07, 0.04, 0.04), rfoot_rot=(30, -2, 0), lhand=(0.03, 0.55, 1.30), lelbow=(1, -0.3, -0.4))
    k.key(9.6, spine=(32, 0, 0), chest=(27, 0, 0), neck=(6, 0, 0), head=(4, 0, 0), lfoot=(0.07, 0.10, 0.08), lfoot_rot=(28, 2, 0), rfoot=(-0.07, 0.06, 0.09), rfoot_rot=(32, -2, 0))
    k.key(12.5, lfoot=(0.09, 0.10, 0.42), lfoot_rot=(38, 3, 0), rfoot=(-0.09, 0.08, 0.42), rfoot_rot=(38, -3, 0), lhand=(0.16, 0.48, 1.14), lelbow=(1, -0.5, -0.2))
    for f, p in ((1.8, (-0.26, 0.22, 1.66)), (3.6, (-0.05, 0.00, 1.90)), (4.8, (-0.04, 0.20, 1.97)), (5.8, (-0.03, 0.46, 1.84)), (6.8, (-0.02, 0.60, 1.60)), (7.8, (-0.02, 0.59, 1.38)), (9, (-0.03, 0.56, 1.27)), (10.2, (-0.10, 0.54, 1.25)), (11.6, (-0.30, 0.46, 1.20)), (13.4, (-0.37, 0.34, 1.17))): k.key(f, rhand=p)
    for f, e in ((2.5, (-1, 0.3, -0.2)), (5, (-1, 0.3, -0.2)), (7.5, (-1, -0.1, -0.5)), (11, (-1, -0.4, -0.3))): k.key(f, relbow=e)
    k.key(1.8, rblade=(-0.30, 0.10, 0.95))
    _arc(k, _plane((0.0, -1, 0), (0, 0, 1)), [(3.6, 10), (4.8, 42), (5.8, 88), (6.8, 136), (7.8, 166), (9, 180), (10, 180)])
    k.key(11.6, rblade=(-0.42, 0.90, -0.05)); k.key(13.4, rblade=(-0.50, 0.85, 0.05))
    k.post = lambda f, p: two_hands(p, smooth((f - 1.6) / 1.6) * (1 - smooth((f - 9.8) / 2.0)))
    return k


@_clip("flip_back_slash", 16, False, sword=True, ground=False, strike=(0.25, 0.56), sweep="one hand, from low in front up over the head (rising)", base="air_tuck", views=("side", "back"),
       note="back flip: body snaps from the tuck into an arch, free arm spread, then tucks again")
def _flip_back_slash():
    k = KeyClip(16); k.key(0, TUCK_S); k.key(16, TUCK_S)
    k.key(2.6, spine=(28, 6, 0), chest=(24, 8, 0), neck=(14, -6, 0), head=(10, -6, 0), lfoot=(0.09, 0.06, 0.50), rfoot=(-0.09, 0.00, 0.46), lhand=(0.42, 0.36, 1.20))
    k.key(4.6, spine=(10, 0, 0), chest=(6, 0, 0), neck=(2, 0, 0), head=(0, 0, 0), lfoot=(0.10, -0.06, 0.24), lfoot_rot=(48, 4, 0), rfoot=(-0.10, -0.16, 0.20), rfoot_rot=(54, -4, 0), lknee=(0.1, 1, 0.3), rknee=(-0.1, 1, 0.3), lhand=(0.62, 0.20, 1.40), lelbow=(0.3, -0.6, -1))
    k.key(7, spine=(-12, -5, 0), chest=(-15, -6, 0), neck=(-8, 4, 0), head=(-10, 5, 0), lfoot=(0.11, -0.26, 0.10), lfoot_rot=(62, 5, 0), rfoot=(-0.10, -0.38, 0.14), rfoot_rot=(66, -5, 0), lhand=(0.68, -0.06, 1.50), lelbow=(0.1, -0.8, -0.8))
    k.key(9.2, spine=(-15, -6, 0), chest=(-19, -7, 0), neck=(-10, 5, 0), head=(-12, 6, 0), lfoot=(0.11, -0.28, 0.14), rfoot=(-0.10, -0.38, 0.20), lhand=(0.68, -0.10, 1.52))
    k.key(12.8, spine=(20, 0, 0), chest=(18, 0, 0), neck=(8, 0, 0), head=(6, 0, 0), lfoot=(0.09, 0.05, 0.48), lfoot_rot=(44, 3, 0), rfoot=(-0.09, 0.03, 0.46), rfoot_rot=(44, -3, 0), lhand=(0.36, 0.40, 1.16), lelbow=(0.9, -0.5, -0.3))
    for f, p in ((2.6, (-0.38, 0.30, 0.98)), (3.6, (-0.34, 0.44, 1.02)), (4.6, (-0.26, 0.57, 1.26)), (5.6, (-0.22, 0.60, 1.58)), (6.6, (-0.22, 0.38, 1.84)), (8, (-0.24, 0.12, 1.95)), (9.5, (-0.28, 0.08, 1.92)), (11.5, (-0.36, 0.24, 1.56))): k.key(f, rhand=p)
    for f, e in ((2.6, (-0.8, -0.8, 0.0)), (4.6, (-0.8, -0.2, -0.6)), (6.6, (-1, 0.1, -0.3)), (9, (-1, 0.2, -0.1)), (12, (-0.9, -0.3, -0.3))): k.key(f, relbow=e)
    _arc(k, _plane((-0.25, 0.0, -0.97), (-0.06, 1, 0)), [(2.6, -16), (3.6, 22), (4.6, 76), (5.6, 130), (6.6, 168), (7.6, 190), (9, 200)])
    k.key(11.6, rblade=(-0.45, 0.20, 0.87))
    # forearm rolls over in steps
    k.key(0, redge=(0, 1, 0), redge_w=0)
    k.key(16, redge=(0, 1, 0), redge_w=0)
    k.key(3, redge=(0, 1, 0), redge_w=0)
    k.key(7, redge=(0, 1, 0), redge_w=0)
    k.key(4, redge=(1.9, -0.5, 0.2), redge_w=0.6, relbow=(-0.3, 0.2, -0.1))
    k.key(5, redge=(0.3, 1.3, -0.1), redge_w=0.6, relbow=(-0.8, -0.5, -0.2))
    k.key(6, relbow=(-0.7, -0.3, -0.1))
    return k


@_clip("flip_side_slash", 16, False, sword=True, ground=False, strike=(0.25, 0.60), sweep="arm + blade straight out in the plane of the side flip (body frame: up-right -> right-down)", base="air_tuck", views=("back", "side"),
       note="side flip, both directions: cartwheel blade, legs straddle, left arm tight on the chest")
def _flip_side_slash():
    k = KeyClip(16); k.key(0, TUCK_S); k.key(16, TUCK_S)
    k.key(3.2, spine=(4, -4, -5), chest=(2, -5, -6), neck=(0, 3, 4), head=(0, 4, 4), lhand=(0.04, 0.24, 1.30), lelbow=(0.9, -0.3, -0.8), lfoot=(0.20, 0.04, 0.34), lfoot_rot=(34, 8, -8), rfoot=(-0.20, 0.00, 0.34), rfoot_rot=(34, -8, 8), lknee=(0.6, 1, 0.3), rknee=(-0.6, 1, 0.3))
    k.key(5.5, spine=(0, -3, 0), chest=(-2, -4, 0), neck=(0, 3, 0), head=(0, 4, 0), lfoot=(0.42, 0.00, 0.16), lfoot_rot=(40, 10, -24), rfoot=(-0.34, -0.06, 0.14), rfoot_rot=(44, -10, 20), lknee=(0.4, 1, 0.1), rknee=(-0.4, 1, 0.1))
    k.key(9.5, spine=(0, -3, 7), chest=(-2, -4, 8), neck=(0, 3, -5), head=(0, 4, -6), lhand=(0.03, 0.24, 1.29), lfoot=(0.44, -0.02, 0.18), lfoot_rot=(42, 10, -25), rfoot=(-0.30, -0.10, 0.14), rfoot_rot=(46, -10, 17))
    k.key(12.8, spine=(20, 0, 0), chest=(18, 0, 0), neck=(10, 0, 0), head=(8, 0, 0), lhand=(0.16, 0.42, 1.10), lfoot=(0.12, 0.10, 0.48), lfoot_rot=(38, 4, 0), rfoot=(-0.12, 0.08, 0.46), rfoot_rot=(38, -4, 0), lknee=(0.3, 1, 0.7), rknee=(-0.3, 1, 0.7))
    for f, p in ((1.6, (-0.40, 0.22, 1.50)), (3.2, (-0.40, 0.08, 1.88)), (4.5, (-0.56, 0.05, 1.80)), (5.8, (-0.70, 0.04, 1.63)), (7.2, (-0.74, 0.04, 1.46)), (9, (-0.72, 0.05, 1.32)), (11, (-0.58, 0.16, 1.22))): k.key(f, rhand=p)
    for f, e in ((2.5, (-0.5, -0.6, -0.8)), (5, (0.0, -0.5, -1)), (8, (0.0, -0.6, -1)), (11, (-0.5, -0.9, -0.5))): k.key(f, relbow=e)
    k.key(1.6, rblade=(-0.48, 0.62, 0.62))
    _arc(k, _plane((0, 0, 1), (-1, 0, 0)), [(3.2, 8), (4.5, 40), (5.8, 74), (7.2, 98), (8.5, 110), (9.5, 113)])
    k.key(0, redge=(0, 1, 0), redge_w=0); k.key(3.2, redge=(0, 1, 0), redge_w=0.5); k.key(9.5, redge=(0, 1, 0), redge_w=0.5); k.key(12, redge=(0, 1, 0), redge_w=0); k.key(16, redge=(0, 1, 0), redge_w=0)
    return k


@_clip("dive_slash", 14, False, sword=True, ground=False, strike=(0.27, 0.56), sweep="from behind the right shoulder diagonally down to the left", base="fall", views=("back", "side", "top"),
       note="reaching lunge cut in a plain jump, legs split; fall pose -> fall pose (combo_air_1 can follow)")
def _dive_slash():
    k = KeyClip(14); k.key(0, FALL_S0); k.key(14, FALL_S0)
    k.key(3, hips_rot=(2, -26, 0), spine=(-6, -14, -3), chest=(-8, -18, -4), neck=(6, 18, 0), head=(4, 26, 0), lhand=(0.24, 0.46, 1.46), lelbow=(0.8, -0.3, -0.7),
          lfoot=(0.12, 0.18, 0.34), lfoot_rot=(20, 6, 0), lknee=(0.15, 1, 0.5), rfoot=(-0.12, -0.24, 0.24), rfoot_rot=(54, -6, 0))
    k.key(5.2, hips_rot=(18, -4, 0), spine=(8, 1, 0), chest=(6, -1, 0), neck=(-10, 2, 0), head=(-10, 2, 0), lhand=(0.46, 0.12, 1.34),
          lfoot=(0.12, 0.44, 0.30), lfoot_rot=(4, 5, 0), rfoot=(-0.12, -0.50, 0.26), rfoot_rot=(72, -6, 0), rknee=(-0.12, 1, -0.2))
    k.key(7.2, hips_rot=(26, 14, 2), spine=(13, 13, 3), chest=(11, 16, 3), neck=(-18, -13, 0), head=(-16, -18, 0), lhand=(0.52, -0.26, 1.30), lelbow=(0.4, -1, -0.3),
          lfoot=(0.12, 0.50, 0.30), lfoot_rot=(0, 5, 0), rfoot=(-0.12, -0.56, 0.30), rfoot_rot=(76, -6, 0))
    k.key(9.4, hips_rot=(22, 14, 2), spine=(11, 13, 2), chest=(9, 17, 2), neck=(-15, -13, 0), head=(-13, -19, 0), lfoot=(0.13, 0.38, 0.28), rfoot=(-0.13, -0.44, 0.28))
    for f, p in ((1.5, (-0.50, 0.00, 1.60)), (3, (-0.44, -0.04, 1.70)), (4, (-0.40, 0.24, 1.72)), (5, (-0.20, 0.56, 1.52)), (6, (0.03, 0.58, 1.26)), (7, (0.12, 0.44, 1.10)), (8.5, (0.13, 0.38, 1.06)), (9.8, (0.04, 0.46, 1.14)), (11.4, (-0.24, 0.36, 1.24))): k.key(f, rhand=p)
    for f, e in ((3, (-0.4, 0.1, -1)), (5, (-0.4, 0, -1)), (6, (-0.6, 0, -1)), (7, (-1, 0.1, -0.3)), (8.5, (-1, 0.2, 0.2)), (11, (-0.8, -0.3, -0.6))): k.key(f, relbow=e)
    k.key(0, redge=(0, 1, 0), redge_w=0); k.key(14, redge=(0, 1, 0), redge_w=0)
    for f, e, w in ((4, (0, 1, 0), 0), (5, (1.2, -0.8, -0.2), 0.4), (6, (-0.3, -0.1, -0.8), 0.38), (7, (-1.3, 1.1, -0.3), 0.5), (8, (0.5, 0.9, -2.1), 0.5), (10, (0, 1, 0), 0)): k.key(f, redge=e, redge_w=w)
    k.key(1.5, rblade=(-0.50, -0.30, 0.80))
    _arc(k, _plane((-0.55, 0, 0.83)), [(3, -50), (4, -12), (5, 46), (6, 102), (7, 142), (8, 162), (9, 168)])
    k.key(10, rblade=(0.72, 0.62, -0.10)); k.key(11.6, rblade=(0.05, 0.90, 0.42))
    return k


@_clip("vault_slash", 12, False, sword=True, ground=False, strike=(0.25, 0.60), sweep="low in front -> high, outwards to the right", base="vault", views=("side", "front", "back"), plant=(0.33, 0.53), obstacle=dict(CLIPS["vault"]["obstacle"]),
       note="legs, body and the planted left hand are those of `vault` at the same fraction of the clip; starts / ends with the run_sword arm")
def _vault_slash():
    v = _vault().build(); k = KeyClip(12); arm = ("rhand", "rblade", "relbow")
    for f, ph in ((0, 0.5), (12, 0.0)): r = _run_sword(ph); k.key(f, {n: r[n] for n in arm}, sword=1, rhand_sp=1, redge=(0, 1, 0), redge_w=0)
    for f, p in ((2.6, (-0.44, 0.16, 1.04)), (3.6, (-0.38, 0.42, 1.10)), (4.6, (-0.44, 0.52, 1.32)), (5.6, (-0.58, 0.36, 1.52)), (6.6, (-0.62, 0.14, 1.66)), (8, (-0.62, 0.04, 1.66)), (10, (-0.52, -0.06, 1.34))): k.key(f, rhand=p)
    for f, e in ((2.6, (-0.4, -1, -0.3)), (4.6, (-0.4, -0.4, -1)), (6.6, (-0.4, -0.5, -0.9)), (10, (-0.4, -1, -0.5))): k.key(f, relbow=e)
    _arc(k, _plane((-0.50, -0.10, -0.80), (-0.45, 0.90, 0.05)), [(2.6, -18), (3.6, 26), (4.6, 82), (5.6, 132), (6.6, 166), (7.6, 182), (8.6, 186)])
    k.key(10.3, rblade=(-0.75, -0.50, 0.15))
    tw = Track([(0, 0), (2.6, 14), (5.5, -8), (7, -18), (9.5, -8), (12, 0)])
    return _arm_over(lambda f: _twisted(v(f * 15 / 12.0), 0, float(tw(f)[0])), k)


@_clip("box_slide_slash", 12, False, sword=True, strike=(0.25, 0.58), sweep="left -> right, flat, 0.55-0.65 m above the surface", base="box_slide", views=("side", "back", "top"),
       note="sitting slide on the crate (legs and left hand of box_slide[0]), flat backhand cut; box_slide[0] with the sword in hand at both ends")
def _box_slide_slash():
    B = _box_slide()(0); k = KeyClip(12)
    for f in (0, 12): k.key(f, sword=1, rhand=B["rhand"], rhand_sp=0, rblade=(-0.18, 0.40, 0.90), relbow=(-0.5, -0.5, -1), redge=(0, 1, 0), redge_w=0)
    for f, p in ((1.4, (-0.22, 0.12, 0.84)), (2.8, (0.10, 0.02, 0.76)), (3.8, (0.06, 0.16, 0.70)), (4.8, (-0.15, 0.18, 0.68)), (5.8, (-0.40, 0.07, 0.68)), (6.8, (-0.56, -0.13, 0.68)), (8.2, (-0.57, -0.26, 0.70))): k.key(f, rhand=p, rhand_sp=0)
    for f, e in ((2.8, (-1, 0.2, 0.2)), (4.8, (-1, -0.1, 0.0)), (6.5, (-0.3, -0.8, -0.7))): k.key(f, relbow=e)
    k.key(1.4, rblade=(0.35, 0.50, 0.79))
    _arc(k, _plane((1, 0, 0.02), (0, 1, -0.12)), [(2.8, -22), (3.8, 0), (4.8, 56), (5.8, 118), (6.8, 164), (7.8, 184), (8.8, 188)])
    # forearm rolls over in steps
    for f, r in ((0, (-0.2, -0.3, -1)), (1.4, (-0.6, 0.0, -0.3)), (2.8, (-1, -0.2, 0.3)), (4, (-0.4, -0.8, 0.5)), (5, (-0.3, -0.7, 0.2)), (6, (-0.9, -0.4, -0.9)), (7, (-0.9, -0.5, -0.2)), (12, (-0.2, -0.3, -1))): k.key(f, relbow=r)
    for f, e, w in ((3, (0, 1, 0), 0), (4, (2.3, -0.4, -0.7), 0.4), (5, (0, -2.0, -0.4), 0.4), (6, (-0.9, 0.8, 0.7), 0.6), (7, (2.4, 1.2, 1.4), 0), (8, (0, 1, 0), 0)): k.key(f, redge=e, redge_w=w)
    tw = Track([(0, 0), (2.8, 30), (4.2, 16), (6.5, -24), (8.5, -28), (12, 0)])
    return _arm_over(lambda f: _twisted(B, 0, float(tw(f)[0])), k)


@_clip("walljump_slash", 14, False, sword=True, ground=False, strike=(0.25, 0.56), sweep="left -> right, wide backhand out of the turn", base="wall_jump (from f4) / rising", views=("back", "side", "top"),
       note="right after the kick-off: the body uncoils to the right away from the wall (pelvis +38 -> -34 deg), ends in the fall pose with the sword in hand")
def _walljump_slash():
    S = P(mirror(RISE), sword=1, rhand=(-0.44, 0.16, 1.36), rblade=(-0.35, 0.35, 0.87), relbow=(-0.5, -0.5, -1))
    k = KeyClip(14); k.key(0, S); k.key(14, FALL_S0)
    k.key(2.8, hips_rot=(6, 38, 4), spine=(5, 16, 2), chest=(3, 20, 2), neck=(-5, -20, 0), head=(-5, -32, 0), lhand=(0.46, -0.16, 1.34), lelbow=(0.5, -0.9, -0.4),
          lfoot=(0.14, -0.24, 0.24), lfoot_rot=(58, 8, 0), rfoot=(-0.13, 0.20, 0.46), rfoot_rot=(16, -6, 0), rknee=(-0.25, 1, 0.6))
    k.key(5, hips_rot=(6, 8, 0), spine=(4, 2, 0), chest=(3, 3, 0), neck=(-5, -4, 0), head=(-5, -6, 0), lhand=(0.54, 0.02, 1.38))
    k.key(7.2, hips_rot=(5, -28, -5), spine=(2, -14, -2), chest=(1, -17, -2), neck=(-3, 16, 0), head=(-3, 24, 0), lhand=(0.46, 0.26, 1.44), lelbow=(0.6, -0.6, -0.8),
          lfoot=(0.16, 0.10, 0.34), lfoot_rot=(30, 8, 0), rfoot=(-0.14, -0.26, 0.24), rfoot_rot=(58, -8, 0), rknee=(-0.15, 1, 0.2))
    k.key(9.2, hips_rot=(5, -34, -4), spine=(1, -16, -2), chest=(0, -20, -2), neck=(-2, 18, 0), head=(-2, 28, 0), lfoot=(0.16, 0.16, 0.24), rfoot=(-0.15, -0.22, 0.20))
    for f, p in ((2.8, (0.18, 0.31, 1.36)), (3.8, (0.15, 0.44, 1.37)), (4.8, (-0.05, 0.59, 1.38)), (5.8, (-0.35, 0.53, 1.39)), (6.8, (-0.58, 0.28, 1.39)), (8.3, (-0.64, 0.05, 1.38)), (11, (-0.58, 0.05, 1.40))): k.key(f, rhand=p)
    for f, e in ((2.8, (-1, 0.2, -0.1)), (4.8, (-1, -0.1, -0.2)), (6.8, (-0.2, -0.8, -0.8)), (10, (-0.3, -0.7, -0.9))): k.key(f, relbow=e)
    k.key(1.3, rblade=(0.35, 0.50, 0.80), rhand=(-0.16, 0.34, 1.46))
    _arc(k, _plane((1, 0, 0.03), (0, 1, 0.08)), [(2.8, -28), (3.8, -6), (4.8, 50), (5.8, 114), (6.8, 162), (7.8, 186), (8.8, 194)])
    k.key(11.5, rblade=(-0.70, -0.10, 0.60))
    return k


@_clip("bar_slash", 12, False, sword=True, ground=False, strike=(0.25, 0.58), sweep="from low behind forwards and up (right side)", base="bar_swing(30), front end", views=("side", "back"),
       note="hangs from the LEFT hand only (0.22 m left, 1.93 m up as in bar_swing), legs piked as at the front end; blade stays in front of the bar")
def _bar_slash():
    B = dict(_bar_swing()(30)); S = P(B, sword=1, rhand=(-0.44, -0.10, 1.10), rhand_sp=1, rblade=(-0.35, -0.55, -0.75), relbow=(-0.5, -1, -0.2), spine=(9, -6, -4), chest=(6, -7, -5))
    k = KeyClip(12); k.key(0, S); k.key(12, S)
    k.key(2.6, spine=(6, -11, -6), chest=(4, -14, -7), hips_rot=(-10, -6, -3), neck=(7, 8, 3), head=(7, 12, 3))
    k.key(5, spine=(4, 4, -5), chest=(2, 5, -6), hips_rot=(-16, 4, -3), neck=(4, -3, 3), head=(2, -3, 3), lfoot=(0.085, 0.50, 0.30), rfoot=(-0.085, 0.44, 0.28))
    k.key(7.5, spine=(0, 13, -4), chest=(-3, 17, -5), hips_rot=(-20, 9, -2), neck=(0, -10, 3), head=(-4, -14, 3), lfoot=(0.085, 0.50, 0.36), rfoot=(-0.085, 0.46, 0.36))
    k.key(9.8, spine=(6, 4, -4), chest=(3, 5, -5), hips_rot=(-16, 2, -2))
    for f, p in ((2.6, (-0.46, -0.20, 1.08)), (3.6, (-0.46, 0.06, 1.04)), (4.6, (-0.38, 0.42, 1.16)), (5.6, (-0.28, 0.58, 1.44)), (6.6, (-0.24, 0.50, 1.68)), (8, (-0.24, 0.44, 1.74)), (10, (-0.38, 0.30, 1.28))): k.key(f, rhand=p)
    for f, e in ((2.6, (-0.4, -1, -0.1)), (4.6, (-0.5, -0.5, -1)), (6.6, (-0.9, -0.1, -0.7)), (10, (-0.7, -0.8, -0.5))): k.key(f, relbow=e)
    _arc(k, _plane((-0.28, 0.0, -0.96), (-0.05, 1, 0)), [(2.6, -52), (3.6, -20), (4.6, 40), (5.6, 96), (6.6, 136), (7.6, 152), (8.4, 152)])
    k.key(10.2, rblade=(-0.35, 0.72, -0.55))
    # forearm rolls over in steps
    k.key(0, redge=(0, 1, 0), redge_w=0)
    k.key(12, redge=(0, 1, 0), redge_w=0)
    k.key(3, redge=(0, 1, 0), redge_w=0)
    k.key(7, redge=(0, 1, 0), redge_w=0)
    k.key(4, redge=(0.8, 2.0, 0.3), redge_w=0.9)
    k.key(5, redge=(0.4, 0.6, 0.1), redge_w=0.4, relbow=(-0.4, -0.8, -0.5))
    k.key(6, redge=(1.3, -2.2, 1.3), redge_w=0, relbow=(-0.6, -0.4, -0.5))
    return k


@_clip("roll_slash", 14, False, sword=True, strike=(0.27, 0.56), sweep="low right -> forwards and up to the left (rising)", base="roll at f15 (low crouch)", views=("side", "back", "top"),
       note="out of the roll's low crouch: left foot steps out, the legs push the rising cut; ends in combat_idle[0]")
def _roll_slash():
    R = dict(hips=(0, -0.05, -0.42), hips_rot=(34, 0, 0), spine=(16, 0, 0), chest=(11, 0, 0), neck=(-14, 0, 0), head=(-16, 0, 0), lknee=(0.28, 1, 0.2), rknee=(-0.28, 1, 0.2))
    S = P(IDLE0, sword=1, **R, lhand=(0.32, 0.40, 0.72), lhand_sp=0, lelbow=(0.9, -0.6, 0), rhand=(-0.38, 0.28, 0.66), rhand_sp=0, rblade=(-0.45, 0.85, 0.10), relbow=(-0.9, -0.6, 0))
    k = KeyClip(14); k.key(0, S); k.key(14, CI0)
    k.key(2.8, hips=(-0.03, -0.01, -0.47), hips_rot=(28, -28, 0), spine=(14, -12, -2), chest=(10, -15, -2), neck=(-16, 15, 0), head=(-16, 22, 0), lhand=(0.28, 0.48, 0.90), lhand_sp=0, lelbow=(0.8, -0.5, -0.3), lknee=(0.3, 1, 0.3), rknee=(-0.5, 1, 0.1))
    k.key(4.6, hips=(0, 0.08, -0.33), hips_rot=(20, -8, 0), spine=(8, -4, 0), chest=(5, -5, 0), neck=(-12, 5, 0), head=(-12, 8, 0), lhand=(0.42, 0.20, 1.02), lhand_sp=0)
    k.key(6.6, hips=(0.03, 0.15, -0.14), hips_rot=(5, 12, 0), spine=(-3, 11, 2), chest=(-6, 14, 3), neck=(0, -11, 0), head=(-1, -15, 0), lhand=(0.50, -0.06, 1.16), lhand_sp=0, lelbow=(0.6, -1, -0.3), lknee=CI0["lknee"], rknee=CI0["rknee"])
    k.key(8.6, hips=(0.03, 0.13, -0.07), hips_rot=(0, 18, 0), spine=(-6, 14, 3), chest=(-9, 18, 4), neck=(4, -14, 0), head=(2, -20, 0), lhand=(0.50, -0.10, 1.18), lhand_sp=0)
    for f, p in ((1.5, (-0.48, 0.10, 0.66)), (2.8, (-0.54, -0.06, 0.64)), (3.8, (-0.50, 0.24, 0.62))): k.key(f, rhand=p, rhand_sp=0)
    for f, p in ((4.8, (-0.24, 0.62, 0.86)), (5.8, (0.06, 0.74, 1.24)), (6.8, (0.22, 0.60, 1.56)), (8.4, (0.26, 0.44, 1.68)), (11, (0.02, 0.36, 1.34))): k.key(f, rhand=p, rhand_sp=0)
    for f, e in ((2.8, (-0.4, -1, 0.0)), (4.8, (-0.5, -0.3, -1)), (6.8, (-0.8, 0.0, -1)), (11, (-0.8, -0.5, -0.7))): k.key(f, relbow=e)
    _arc(k, _plane((-0.88, 0, -0.30), (0, 1, 0.34)), [(2.8, -48), (3.8, -14), (4.8, 46), (5.8, 102), (6.8, 142), (7.8, 160), (8.8, 164)])
    k.key(11.3, rblade=(0.40, 0.52, 0.75)); k.key(14, rhand_sp=1, lhand_sp=1); k.key(11.5, rhand_sp=0, lhand_sp=0)
    l0, r0 = _stance(k, IDLE0, 0); l1, r1 = _stance(k, CI0, 14)
    _feet(k, "l", [l0, (2.6, 0.15, 0.30, 9, -6, 0.05, 1.0), (4.2, 0.17, 0.44, 8, 0, 0), (9.5, 0.17, 0.44, 8, 0, 0), (11.3, 0.17, 0.38, 8, 8, 0.03, 1.0), (13,) + l1[1:], l1])
    _feet(k, "r", [r0, (2.6, -0.15, 0.10, -14, 26, 0), (5, -0.15, 0.10, -14, 46, 0), (7, -0.15, 0.10, -16, 50, 0), (9.6, -0.20, 0.02, -28, 24, 0.03, 1.0), (11.5,) + r1[1:], r1])
    return k


@_clip("fakie_slash", 12, False, sword=True, strike=(0.20, 0.64), sweep="X in front: top right -> bottom left, then top left -> bottom right", phase=(0.5, 0.9), base="run_sword played backwards", views=("side", "back", "top"),
       note="running backwards: legs = run cycle in reverse, phase 0.5 -> 0.9 (-0.1); upright guard, blade between him and the pursuer in front")
def _fakie_slash():
    k = _run_attack(12, 0.5, -0.1, _run_sword(0.5), _run_sword(0.9), yaw=[(0, 0), (2.2, -8), (4.2, 8), (5.4, 9), (7.6, -8), (12, 0)], drop=[(0, 0), (4, -0.05), (8, -0.04), (12, 0)])
    k.key(2.2, spine=(-3, -11, -2), chest=(-4, -14, -2), neck=(3, 11, 0), head=(3, 16, 0))
    k.key(4.2, spine=(1, 9, 2), chest=(0, 11, 2), neck=(-1, -9, 0), head=(-1, -13, 0)); k.key(5.4, spine=(-2, 9, 1), chest=(-3, 11, 1), neck=(2, -9, 0), head=(2, -13, 0))
    k.key(7.6, spine=(1, -10, -2), chest=(0, -13, -2), neck=(-1, 10, 0), head=(-1, 15, 0))
    for f, p in ((1.2, (-0.46, 0.06, 1.34)), (2.2, (-0.38, 0.22, 1.58)), (3.2, (-0.14, 0.52, 1.42)), (4.2, (0.10, 0.44, 1.18)), (5.3, (0.12, 0.40, 1.40)), (6.2, (-0.08, 0.54, 1.46)), (7.2, (-0.38, 0.46, 1.22)), (8.4, (-0.50, 0.24, 1.08)), (10, (-0.46, 0.00, 1.06))): k.key(f, rhand=p)
    for f, e in ((2.2, (-0.6, -0.1, -1)), (4.2, (-0.9, 0.0, -0.5)), (5.3, (-1, 0.1, -0.2)), (7.2, (-0.5, -0.5, -0.8)), (10, (-0.4, -1, -0.2))): k.key(f, relbow=e)
    k.key(1.2, rblade=(-0.55, 0.05, 0.80)); k.key(2.2, rblade=(-0.50, 0.25, 0.83)); k.key(3.2, rblade=(-0.02, 0.97, 0.20)); k.key(4.2, rblade=(0.66, 0.50, -0.56)); k.key(4.8, rblade=(0.88, 0.40, 0.10))
    k.key(5.4, rblade=(0.58, 0.40, 0.72)); k.key(6.3, rblade=(0.0, 0.97, 0.22)); k.key(7.2, rblade=(-0.62, 0.60, -0.45)); k.key(8.4, rblade=(-0.72, 0.08, -0.64)); k.key(10, rblade=(-0.56, -0.60, -0.48))
    # forearm rolls over in steps
    k.key(0, redge=(0, 1, 0), redge_w=0)
    k.key(12, redge=(0, 1, 0), redge_w=0)
    k.key(2, redge=(0, 1, 0), redge_w=0)
    k.key(6, redge=(0, 1, 0), redge_w=0)
    k.key(3, relbow=(-0.9, 0, -0.7))
    k.key(4, redge=(1.3, 0.6, 0), redge_w=0.4, relbow=(-0.1, 0.2, -0.5))
    k.key(5, redge=(0.7, -0.7, -0.8), redge_w=0.4)
    return k


CORK = air(P(sword=1, hips=(0, 0, 0), hips_rot=(-5, 8, 14), spine=(-7, -6, 8), chest=(-8, -8, 9), neck=(-3, 6, -6), head=(-4, 10, -7),
             rhand=(-0.70, 0.02, 1.56), rblade=(-0.95, 0.0, 0.24), relbow=(0.0, -0.4, -1), redge=(0, 1, 0), redge_w=0.9, lhand=(-0.02, 0.22, 1.32), lelbow=(0.9, -0.2, -0.8), lhand_rot=(0, 10, 0),
             lfoot=(0.14, -0.12, 0.04), lfoot_rot=(58, 4, -8), rfoot=(-0.02, -0.30, 0.10), rfoot_rot=(66, -2, -4), lknee=(0.08, 1, 0.05), rknee=(-0.05, 1, 0.05)))


@_clip("cork_slash", 16, True, sword=True, ground=False, base="air_layout", views=("back", "side", "top"),
       note="flip + twist: body stretched out diagonally, arm and blade one line from the left foot to the tip, left arm tight")
def _cork_slash():
    def fn(f):
        w = 2 * math.pi * f / 16.0; p = alive(CORK, f / 16.0, 0.6)
        p["rhand"] = (-0.70, 0.02 + 0.012 * math.sin(w), 1.56 + 0.012 * math.sin(w + 0.8)); p["rblade"] = (-0.95, 0.03 * math.sin(w - 0.7), 0.24 + 0.03 * math.sin(w))
        p["lfoot"] = (0.14, -0.12 + 0.015 * math.sin(w), 0.04 + 0.008 * math.sin(w + 1)); p["rfoot"] = (-0.02, -0.30 + 0.015 * math.sin(w - 0.6), 0.10 + 0.01 * math.sin(w + 0.4))
        return p
    return fn


# ====================================================================================================================
# SHIMMY along a ledge (base ledge_hang: same hand height and distance to the wall)
# ====================================================================================================================
SHIMMY_STEP = 0.30              # way of one hand step; two steps of each hand per loop
SHIMMY_CYCLE = 2 * SHIMMY_STEP  # root travel per loop (m), constant speed


def _shimmy_hand(t, t0):
    """(sideways offset in root space, 0..1 move phase) of a hand that steps at frame t0..t0+5 of every 12 frames while the root glides along."""
    T = (t - t0) % 12.0; v = SHIMMY_STEP / 12.0; u = clamp(T / 5.0, 0, 1)
    return SHIMMY_STEP * smooth(u) - v * T - (SHIMMY_STEP * (1 - 2.5 / 12.0) - v * 6.0), (u if T < 5 else 0.0)


def _shimmy_left(f):
    w = 2 * math.pi * f / 24.0; p = dict(HANG); sw = math.sin(w - 0.6); s2 = math.sin(2 * w - 0.9)
    for s, sg, t0 in (("l", 1, 0.0), ("r", -1, 6.0)):
        o, u = _shimmy_hand(f, t0); h = math.sin(math.pi * u) if u else 0.0
        p[s + "hand"] = (sg * 0.175 + o, 0.275 - 0.030 * h, 1.925 + 0.045 * h); p[s + "sh"] = (4 * h, 0)
    lo, ro = _shimmy_hand(f, 0.0)[0], _shimmy_hand(f, 6.0)[0]
    p["hips"] = (0.45 * (lo + ro) - 0.015 * sw, -0.135 - 0.010 * s2, 0.040 + 0.012 * s2)
    p["hips_rot"] = (13 + 1.5 * s2, 5 * math.sin(w - 1.2), 4.0 + 8.5 * sw)                 # the legs trail and swing like a pendulum
    p["spine"] = (2, -2 * math.sin(w - 1.2), -1.5 - 3.5 * sw); p["chest"] = (-5, -2 * math.sin(w - 1.2), -1.5 - 3.5 * sw)
    p["neck"] = (-9, 14, -0.5 - 0.8 * sw); p["head"] = (-9, 20, -0.5 - 0.7 * sw)           # looks where he goes
    for s, sg, u0 in (("l", 1, 0.39), ("r", -1, 0.19)):
        ph = 0.0 if s == "l" else 0.9; leg = math.sin(w - 1.1 - ph); rot = (-50 - 5 * leg, sg * 9 - 6, 9 * leg)
        p[s + "foot"] = ank(sg * 0.115 - 0.055 - 0.135 * leg, 0.118 - 0.045 * (0.5 - 0.5 * math.cos(w - 1.1 - ph)), u0 + 0.045 * leg * leg, rot); p[s + "foot_rot"] = rot; p[s + "foot_sp"] = (0,)
        p[s + "knee"] = (sg * 0.7 - 0.12 * leg, 1, 0.3)
    p["nofloor"] = 1; p["surf_l"] = p["surf_r"] = -9.0
    return p


@_clip("shimmy_left", 24, True, ground=False, travel=SHIMMY_CYCLE, speed=round(SHIMMY_CYCLE / (24 / 30.0), 3), views=("back", "side"),
       note="0.60 m to his left per loop at constant speed; left hand steps f0-f5 and f12-f17, right hand f6-f11 and f18-f23")
def _shimmy_l():
    return _shimmy_left


@_clip("shimmy_right", 24, True, ground=False, travel=-SHIMMY_CYCLE, speed=round(SHIMMY_CYCLE / (24 / 30.0), 3), views=("back", "side"),
       note="mirror of shimmy_left: 0.60 m to his right per loop, right hand leads")
def _shimmy_r():
    def fn(f):
        p = _shimmy_left(f); q = mirror(p); q["nofloor"] = 1; q["surf_l"] = q["surf_r"] = -9.0
        return q
    return fn


# ====================================================================================================================
# Blender side: apply to an armature, NLA tracks, export settings
# ====================================================================================================================
def build_all(arm, clips=None):
    """Create one action per clip on `arm` + one NLA track per clip (named like the clip). Leaves the pose reset."""
    sc = bpy.context.scene
    sc.render.fps = FPS; sc.render.fps_base = 1.0
    rest = {b.name: b.matrix_local.to_quaternion() for b in arm.data.bones}
    ad = arm.animation_data_create()
    names = list(clips) if clips else list(_DEFS)
    acts = []
    for name in names:
        frames = sample_clip(name)
        old = bpy.data.actions.get(name)
        if old:
            bpy.data.actions.remove(old)
        act = bpy.data.actions.new(name)
        act.use_fake_user = True
        ad.action = act
        prev = {}
        for f, sol in enumerate(frames):
            for bn in KEYED:
                pb = arm.pose.bones[bn]
                q = rest[bn].inverted() @ sol["D"][bn] @ rest[bn]
                if bn in prev and prev[bn].dot(q) < 0:
                    q.negate()
                prev[bn] = q.copy()
                pb.rotation_quaternion = q
                pb.keyframe_insert("rotation_quaternion", frame=f)
            hp = arm.pose.bones["Hips"]
            hp.location = rest["Hips"].inverted() @ sol["loc"]
            hp.keyframe_insert("location", frame=f)
        acts.append((name, act))
    ad.action = None
    for tr in list(ad.nla_tracks):
        if tr.name in names:
            ad.nla_tracks.remove(tr)
    for name, act in acts:
        tr = ad.nla_tracks.new()
        tr.name = name
        s = tr.strips.new(name, 0, act)
        s.name = name
        s.action_frame_start = 0; s.action_frame_end = CLIPS[name]["frames"]
        s.frame_start = 0; s.frame_end = CLIPS[name]["frames"]
        s.extrapolation = 'NOTHING'; s.blend_type = 'REPLACE'
        s.use_auto_blend = False; s.blend_in = 0; s.blend_out = 0
    reset_pose(arm)
    return [a for _, a in acts]


def reset_pose(arm):
    for pb in arm.pose.bones:
        pb.rotation_quaternion = Quaternion(); pb.location = Vector((0, 0, 0)); pb.scale = Vector((1, 1, 1))


def export_settings():
    """kwargs for bpy.ops.export_scene.gltf (add filepath=...). Scene fps must be 30 (build_all sets it).
    With these settings the exporter bakes EVERY bone (also Root / sockets / cloth bones, as constant rest tracks);
    call postprocess_glb(path) afterwards to strip those tracks so physics bones stay un-animated."""
    return dict(
        export_format='GLB', export_yup=True, export_apply=False,
        export_skins=True, export_def_bones=False, export_rest_position_armature=True,
        export_animations=True, export_animation_mode='NLA_TRACKS', export_nla_strips=True,
        export_force_sampling=True, export_frame_step=1, export_frame_range=False,
        export_sampling_interpolation_fallback='LINEAR',
        export_optimize_animation_size=False, export_optimize_animation_keep_anim_armature=True,
        export_optimize_animation_keep_anim_object=False,
        export_anim_single_armature=True, export_reset_pose_bones=True, export_bake_animation=False,
        export_negative_frame='SLIDE', export_anim_slide_to_zero=False, export_current_frame=False,
        export_morph=False, export_cameras=False, export_lights=False,
    )


# ====================================================================================================================
# Test harness (proxy character, contact sheets, diagnostics, export + re-import check)
# ====================================================================================================================
def _mat(name, col):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    if b:
        b.inputs["Base Color"].default_value = (*col, 1)
        b.inputs["Roughness"].default_value = 0.8
    m.diffuse_color = (*col, 1)
    return m


def postprocess_glb(path, out_path=None):
    """Remove animation channels the game must not get: every channel of non-keyed bones (Root, Sheath.L, Phone.L, cloth
    bones, the armature object), all scale channels and all translation channels except Hips. Unused data is dropped
    from the binary buffer. Returns (channels_before, channels_after)."""
    import json, struct
    with open(path, "rb") as fh:
        magic, ver, total = struct.unpack("<4sII", fh.read(12))
        ln, _ = struct.unpack("<II", fh.read(8)); js = json.loads(fh.read(ln))
        ln2, _ = struct.unpack("<II", fh.read(8)); bin_ = fh.read(ln2)
    keyed = set(KEYED); before = after = 0
    for an in js.get("animations", []):
        ch2 = []
        for ch in an["channels"]:
            before += 1
            nm = js["nodes"][ch["target"]["node"]].get("name"); pth = ch["target"]["path"]
            if nm in keyed and (pth == "rotation" or (pth == "translation" and nm == "Hips")):
                ch2.append(ch)
        used = sorted({c["sampler"] for c in ch2}); remap = {s: i for i, s in enumerate(used)}
        an["samplers"] = [an["samplers"][s] for s in used]
        for c in ch2:
            c["sampler"] = remap[c["sampler"]]
        an["channels"] = ch2; after += len(ch2)
    # ---- compact accessors / bufferViews / buffer
    acc_used = set()
    for me in js.get("meshes", []):
        for pr in me["primitives"]:
            acc_used.update(pr.get("attributes", {}).values())
            if "indices" in pr: acc_used.add(pr["indices"])
            for tg in pr.get("targets", []): acc_used.update(tg.values())
    for sk in js.get("skins", []):
        if "inverseBindMatrices" in sk: acc_used.add(sk["inverseBindMatrices"])
    for an in js.get("animations", []):
        for s in an["samplers"]: acc_used.update((s["input"], s["output"]))
    amap = {a: i for i, a in enumerate(sorted(acc_used))}
    js["accessors"] = [js["accessors"][a] for a in sorted(acc_used)]
    for me in js.get("meshes", []):
        for pr in me["primitives"]:
            pr["attributes"] = {k: amap[v] for k, v in pr["attributes"].items()}
            if "indices" in pr: pr["indices"] = amap[pr["indices"]]
            if "targets" in pr: pr["targets"] = [{k: amap[v] for k, v in tg.items()} for tg in pr["targets"]]
    for sk in js.get("skins", []):
        if "inverseBindMatrices" in sk: sk["inverseBindMatrices"] = amap[sk["inverseBindMatrices"]]
    for an in js.get("animations", []):
        for s in an["samplers"]:
            s["input"] = amap[s["input"]]; s["output"] = amap[s["output"]]
    bv_used = {a["bufferView"] for a in js["accessors"] if "bufferView" in a}
    bv_used.update(im["bufferView"] for im in js.get("images", []) if "bufferView" in im)
    order = sorted(bv_used); bmap = {b: i for i, b in enumerate(order)}
    newbin = bytearray(); views = []
    for b in order:
        v = dict(js["bufferViews"][b]); o = v.get("byteOffset", 0)
        while len(newbin) % 4: newbin.append(0)
        data = bin_[o:o + v["byteLength"]]
        v["byteOffset"] = len(newbin); v["buffer"] = 0; newbin += data; views.append(v)
    while len(newbin) % 4: newbin.append(0)
    js["bufferViews"] = views
    for a in js["accessors"]:
        if "bufferView" in a: a["bufferView"] = bmap[a["bufferView"]]
    for im in js.get("images", []):
        if "bufferView" in im: im["bufferView"] = bmap[im["bufferView"]]
    js["buffers"] = [dict(byteLength=len(newbin))]
    jb = json.dumps(js, separators=(",", ":")).encode("utf-8")
    jb += b" " * ((4 - len(jb) % 4) % 4)
    with open(out_path or path, "wb") as fh:
        fh.write(struct.pack("<4sII", b"glTF", 2, 12 + 8 + len(jb) + 8 + len(newbin)))
        fh.write(struct.pack("<I4s", len(jb), b"JSON")); fh.write(jb)
        fh.write(struct.pack("<I4s", len(newbin), b"BIN\x00")); fh.write(bytes(newbin))
    return before, after


def build_proxy(arm):
    """Rigid box proxy skinned to the rig (one mesh) + proxy swords parented to Weapon.R / Sheath.L.
    Colours: LEFT limbs blue, RIGHT limbs red, torso grey, head skin with dark nose (front), sword yellow."""
    import bmesh
    mats = [_mat("P_torso", (0.45, 0.45, 0.48)), _mat("P_left", (0.15, 0.35, 0.9)), _mat("P_right", (0.9, 0.2, 0.15)),
            _mat("P_skin", (0.9, 0.7, 0.55)), _mat("P_dark", (0.08, 0.08, 0.08)), _mat("P_sword", (0.95, 0.85, 0.1))]
    bm = bmesh.new()
    groups = []          # (bone, [vert indices])

    def box(bone, lo, hi, mat):
        i0 = len(bm.verts)
        vs = [bm.verts.new((x, y, z)) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
        for a, b, c, d in ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)):
            f = bm.faces.new((vs[a], vs[b], vs[c], vs[d])); f.material_index = mat
        groups.append((bone, list(range(i0, i0 + 8))))

    box("Hips", (-0.15, -0.09, 0.88), (0.15, 0.10, 1.09), 0)
    box("Spine", (-0.13, -0.085, 1.10), (0.13, 0.09, 1.265), 0)
    box("Chest", (-0.17, -0.10, 1.275), (0.17, 0.10, 1.49), 0)
    box("Neck", (-0.045, -0.045, 1.49), (0.045, 0.05, 1.59), 3)
    box("Head", (-0.085, -0.10, 1.595), (0.085, 0.10, 1.80), 3)
    box("Head", (-0.02, -0.135, 1.66), (0.02, -0.10, 1.71), 4)           # nose = front
    for sg, B, m in ((1, ".L", 1), (-1, ".R", 2)):
        def X(a, b): return (min(sg * a, sg * b), max(sg * a, sg * b))
        x = X(0.04, 0.17); box("Shoulder" + B, (x[0], -0.05, 1.41), (x[1], 0.05, 1.49), m)
        x = X(0.175, 0.445); box("UpperArm" + B, (x[0], -0.045, 1.395), (x[1], 0.045, 1.485), m)
        x = X(0.40, 0.45); box("UpperArm" + B, (x[0], 0.045, 1.42), (x[1], 0.07, 1.46), 4)          # elbow nub (back)
        x = X(0.455, 0.705); box("LowerArm" + B, (x[0], -0.036, 1.405), (x[1], 0.036, 1.475), m)
        x = X(0.715, 0.82); box("Hand" + B, (x[0], -0.045, 1.425), (x[1], 0.045, 1.455), 3)         # flat palm (down)
        x = X(0.035, 0.165); box("UpperLeg" + B, (x[0], -0.07, 0.53), (x[1], 0.075, 0.95), m)
        x = X(0.05, 0.15); box("LowerLeg" + B, (x[0], -0.055, 0.10), (x[1], 0.06, 0.51), m)
        x = X(0.07, 0.13); box("LowerLeg" + B, (x[0], -0.08, 0.47), (x[1], -0.055, 0.55), 4)        # kneecap (front)
        x = X(0.055, 0.145); box("Foot" + B, (x[0], -0.14, 0.0), (x[1], 0.06, 0.085), 4)
        x = X(0.055, 0.145); box("Toes" + B, (x[0], -0.23, 0.0), (x[1], -0.145, 0.045), m)
    me = bpy.data.meshes.new("ProxyBody")
    bm.to_mesh(me); bm.free()
    for m in mats:
        me.materials.append(m)
    ob = bpy.data.objects.new("ProxyBody", me)
    bpy.context.scene.collection.objects.link(ob)
    for bone, idx in groups:
        vg = ob.vertex_groups.get(bone) or ob.vertex_groups.new(name=bone)
        vg.add(idx, 1.0, 'REPLACE')
    ob.parent = arm
    md = ob.modifiers.new("Armature", 'ARMATURE'); md.object = arm

    def sword(name, bone):
        bm2 = bmesh.new()

        def b2(lo, hi):
            vs = [bm2.verts.new((x, y, z)) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
            for a, b, c, d in ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)):
                bm2.faces.new((vs[a], vs[b], vs[c], vs[d]))
        # bone space: +Y blade, Z = edge direction, X = flat normal
        b2((-0.006, 0.0, -0.025), (0.006, BLADE_LEN, 0.025))
        b2((-0.014, -0.10, -0.014), (0.014, 0.0, 0.014))
        b2((-0.012, -0.005, -0.08), (0.012, 0.015, 0.08))
        m2 = bpy.data.meshes.new(name); bm2.to_mesh(m2); bm2.free()
        m2.materials.append(mats[5])
        o = bpy.data.objects.new(name, m2)
        bpy.context.scene.collection.objects.link(o)
        o.parent = arm; o.parent_type = 'BONE'; o.parent_bone = bone
        bl = arm.data.bones[bone].length
        o.matrix_parent_inverse = Matrix.Translation((0, -bl, 0))      # bone-parent origin is the tail -> move to head
        return o
    s1 = sword("ProxySword", "Weapon.R")
    s2 = sword("ProxySheathed", "Sheath.L") if "Sheath.L" in arm.data.bones else None
    ph = None
    if "Phone.L" in arm.data.bones:      # flip phone: lower half 0.05 x 0.10 x 0.02 + open lid; bone +Y up, +Z screen normal
        bm3 = bmesh.new()

        def b3(lo, hi, mi):
            vs = [bm3.verts.new((x, y, z)) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
            for a, b, c, d in ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)):
                bm3.faces.new((vs[a], vs[b], vs[c], vs[d])).material_index = mi
        b3((-0.025, -0.05, -0.02), (0.025, 0.05, 0.0), 0)
        b3((-0.025, 0.05, -0.012), (0.025, 0.15, 0.0), 0)
        b3((-0.02, 0.06, 0.0), (0.02, 0.14, 0.003), 1)          # screen (bright) on the +Z side
        m3 = bpy.data.meshes.new("ProxyPhone"); bm3.to_mesh(m3); bm3.free()
        m3.materials.append(mats[4]); m3.materials.append(_mat("P_screen", (0.2, 1.0, 0.4)))
        ph = bpy.data.objects.new("ProxyPhone", m3)
        bpy.context.scene.collection.objects.link(ph)
        ph.parent = arm; ph.parent_type = 'BONE'; ph.parent_bone = "Phone.L"
        ph.matrix_parent_inverse = Matrix.Translation((0, -arm.data.bones["Phone.L"].length, 0))
    return ob, s1, s2, ph


def check_clip(name, verbose=True):
    """Numeric self-checks. Returns list of warning strings."""
    info = CLIPS[name]; fr = sample_clip(name); n = info["frames"]
    warns = []

    def rng(k):
        v = [s["diag"].get(k, 0.0) for s in fr]; return min(v), max(v)
    for k in ("lleg", "rleg", "larm", "rarm"):
        lo, hi = rng(k)
        if hi > 1.0:
            f = max(range(len(fr)), key=lambda i: fr[i]["diag"][k])
            warns.append(f"{k} over-reach {hi:.3f} @f{f}")
    lo, hi = rng("minz")
    if lo < -0.02 and info.get('ground', True):
        f = min(range(len(fr)), key=lambda i: fr[i]["diag"]["minz"])
        warns.append(f"body below ground {lo:.3f} @f{f}")
    for sd in "lr":
        lo, hi = rng(sd + "twist")
        if lo < -200 or hi > 20:          # 0 = full pronation (rest), -90 = neutral, -180 = full supination
            warns.append(f"{sd} forearm twist {lo:.0f}..{hi:.0f}")
    body = [("head", "head", 0.115), ("neck", "chest", 0.14), ("chest", "spine", 0.14), ("spine", "hips", 0.13),
            ("lhip", "rhip", 0.10), ("lhip", "lknee", 0.075), ("lknee", "lank", 0.055), ("rhip", "rknee", 0.075),
            ("rknee", "rank", 0.055), ("lsho", "lelb", 0.045), ("lelb", "lwri", 0.04), ("lwri", "lhnd", 0.04),
            ("rsho", "relb", 0.045), ("lank", "lball", 0.04), ("rank", "rball", 0.04)]
    if info["sword"]:
        lo, hi = rng("wrist")
        if hi > 58:
            f = max(range(len(fr)), key=lambda i: fr[i]["diag"]["wrist"])
            warns.append(f"wrist bend {hi:.0f} deg @f{f}")
        worst = (9, 0, "")
        for f, s in enumerate(fr):
            p = s["pts"]; a = p["grip"] + p["blade"] * 0.10; b = p["tip_s"]
            for n1, n2, r in body:
                d = _seg_dist(a, b, p[n1], p[n2]) - r
                if d < worst[0]:
                    worst = (d, f, n1 + "-" + n2)
            if b.z < 0.0 and worst[0] > -0.5:
                warns.append(f"sword tip below ground {b.z:.2f} @f{f}")
        if worst[0] < 0.0:
            warns.append(f"SWORD hits {worst[2]} by {-worst[0]:.3f} @f{worst[1]}")
        info["_sword_clear"] = round(worst[0], 3)
    else:
        worst = (9, 0, "")
        for f, s in enumerate(fr):
            p = s["pts"]
            for n1, n2, r in (("lelb", "lwri", 0.04), ("lwri", "lhnd", 0.045), ("relb", "rwri", 0.04), ("rwri", "rhnd", 0.045)):
                d = _seg_dist(p["sheath_a"], p["sheath_b"], p[n1], p[n2]) - r - 0.025
                if d < worst[0]:
                    worst = (d, f, n1 + "-" + n2)
        if worst[0] < 0.0:
            warns.append(f"arm {worst[2]} hits sheathed hilt by {-worst[0]:.3f} @f{worst[1]}")
    # limbs through torso (hands / forearms / knees vs torso capsules and head)
    worst = (9, 0, "")
    for f, s in enumerate(fr):
        p = s["pts"]
        for a1, a2, ra in (("lelb", "lwri", 0.035), ("relb", "rwri", 0.035), ("lwri", "lhnd", 0.04), ("rwri", "rhnd", 0.04),
                           ("lknee", "lank", 0.05), ("rknee", "rank", 0.05)):
            for n1, n2, r in (("head", "head", 0.10), ("neck", "chest", 0.12), ("chest", "spine", 0.12), ("spine", "hips", 0.11)):
                d = _seg_dist(p[a1], p[a2], p[n1], p[n2]) - r - ra
                if d < worst[0]:
                    worst = (d, f, a1 + "-" + a2 + " vs " + n1)
    if worst[0] < -0.03:
        warns.append(f"limb in torso: {worst[2]} by {-worst[0]:.3f} @f{worst[1]}")
    if "obstacle" in info:
        cl = [(g[0], f, g[1]) for f, g in enumerate(obstacle_clearance(name)) if g]
        info["_clear"] = min(cl)
        if min(cl)[0] < 0: warns.append("legs cut the obstacle: %.3f @f%d %s" % min(cl))
    # smoothness: per-bone angular step and jerkiness (second difference), incl. loop seam
    rest_names = KEYED
    maxstep = (0, "", 0); maxacc = (0, "", 0)
    N = len(fr)

    def ang(a, b): return math.degrees(a.rotation_difference(b).angle)
    for bn in rest_names:
        steps = [ang(fr[i]["D"][bn], fr[i + 1]["D"][bn]) for i in range(N - 1)]
        steps = [s if s <= 180 else 360 - s for s in steps]
        for i, s in enumerate(steps):
            if s > maxstep[0]: maxstep = (s, bn, i)
        seq = steps + ([steps[0]] if info["loop"] else [])
        for i in range(len(seq) - 1):
            a = abs(seq[i + 1] - seq[i])
            if a > maxacc[0]: maxacc = (a, bn, i + 1)
    info["_maxstep"] = maxstep; info["_maxacc"] = maxacc
    if info["loop"]:
        for bn in rest_names:
            if ang(fr[0]["D"][bn], fr[n]["D"][bn]) > 1e-3:
                warns.append(f"loop mismatch {bn}")
    if verbose:
        print(f"[{name}] {n}f {'loop' if info['loop'] else 'shot'}  legs {rng('lleg')[1]:.2f}/{rng('rleg')[1]:.2f} arms "
              f"{rng('larm')[1]:.2f}/{rng('rarm')[1]:.2f} minz {rng('minz')[0]:.3f}  maxstep {maxstep[0]:.0f}deg {maxstep[1]}@{maxstep[2]}"
              f"  maxacc {maxacc[0]:.0f} {maxacc[1]}@{maxacc[2]}"
              + (f"  sword_clear {info.get('_sword_clear')} wrist<= {rng('wrist')[1]:.0f}" if info["sword"] else "")
              + ("" if not warns else "\n     WARN: " + "; ".join(warns)))
    return warns


def _obstacle_ghost(info, f, off):
    a, b, t = obstacle_at(info, f)
    import bmesh
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    me = bpy.data.meshes.new("Obst"); bm.to_mesh(me); bm.free()
    me.materials.append(bpy.data.materials.get("P_obst") or _mat("P_obst", (0.75, 0.6, 0.35)))
    o = bpy.data.objects.new("Ghost", me); o.scale = (0.9, b - a, 0.08); o.location = off + Vector((0, -(a + b) / 2, t - 0.04))
    bpy.context.scene.collection.objects.link(o)
    return o


def _ghosts(arm, objs, name, frames, axis, spacing):
    """Posed static copies of the proxy at the given frames, laid out along an axis. Returns created objects."""
    sc = bpy.context.scene
    out = []
    k = len(frames)
    for i, f in enumerate(frames):
        sc.frame_set(int(f))
        dg = bpy.context.evaluated_depsgraph_get()
        off = Vector(axis) * ((i - (k - 1) / 2.0) * spacing)
        for o in objs:
            ev = o.evaluated_get(dg)
            me = bpy.data.meshes.new_from_object(ev)
            g = bpy.data.objects.new("Ghost", me)
            g.matrix_world = Matrix.Translation(off) @ ev.matrix_world
            sc.collection.objects.link(g)
            out.append(g)
        if "obstacle" in CLIPS[name]:
            out.append(_obstacle_ghost(CLIPS[name], f, off))
    return out


def render_sheet(arm, proxy, name, frames=None, views=None, outdir=None, res=(640, 400), samples=4, per=3):
    """Contact sheet: rows = views (side from the character's right, front, optional top), columns = frames."""
    import render_util
    from PIL import Image
    sc = bpy.context.scene
    info = CLIPS[name]; n = info["frames"]
    if frames is None:
        k = 6
        frames = [round(i * n / k) for i in range(k)] if info["loop"] else [round(i * n / (k - 1)) for i in range(k)]
    views = views or info.get("views") or ("side", "front")
    outdir = outdir or os.path.join(_HERE, "renders", "anim")
    os.makedirs(outdir, exist_ok=True)
    body, sw, sh, phn = proxy
    objs = [body] + ([sw] if info["sword"] else ([sh] if sh else [])) + ([phn] if (phn and info.get("phone")) else [])
    ad = arm.animation_data
    ad.use_nla = False
    ad.action = bpy.data.actions[name]
    if ad.action.slots:
        ad.action_slot = ad.action.slots[0]
    for o in (body, sw, sh, phn):
        if o: o.hide_render = True
    if "SheetGround" not in bpy.data.objects:
        import bmesh
        bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
        me = bpy.data.meshes.new("SheetGround"); bm.to_mesh(me); bm.free()
        me.materials.append(_mat("P_ground", (0.55, 0.6, 0.5)))
        g = bpy.data.objects.new("SheetGround", me); g.scale = (60, 60, 0.2); g.location = (0, 0, -0.1)
        sc.collection.objects.link(g)
    spacing = 1.75
    rows = []
    cam = render_util._camera(render_util._setup(res, samples))
    cam.data.type = 'ORTHO'; cam.data.ortho_scale = spacing * per
    tmp = os.path.join(_HERE, "out_anim", f"_tmp_{os.getpid()}.png")
    for view in views:
        tiles = []
        for c0 in range(0, len(frames), per):
            chunk = frames[c0:c0 + per]
            while len(chunk) < per:
                chunk = chunk + [chunk[-1]]
            if view == "side":
                gh = _ghosts(arm, objs, name, chunk, (0, -1, 0), spacing)
                render_util.render_from(tmp, (-12, 0, 2.15), (0, 0, 1.1), res=res, samples=samples)
            elif view == "front":
                gh = _ghosts(arm, objs, name, chunk, (1, 0, 0), spacing)
                render_util.render_from(tmp, (0, -12, 2.15), (0, 0, 1.1), res=res, samples=samples)
            elif view == "back":
                gh = _ghosts(arm, objs, name, chunk, (-1, 0, 0), spacing)
                render_util.render_from(tmp, (0, 12, 2.15), (0, 0, 1.1), res=res, samples=samples)
            else:   # top: character faces screen-down, its left is screen-right
                gh = _ghosts(arm, objs, name, chunk, (1, 0, 0), spacing)
                render_util.render_from(tmp, (0, 0.0, 12), (0, -0.001, 1.0), res=res, samples=samples)
            tiles.append(Image.open(tmp).convert("RGB").copy())
            for g in gh:
                if g.data is None: continue
                me = g.data; bpy.data.objects.remove(g, do_unlink=True); bpy.data.meshes.remove(me)
        row = Image.new("RGB", (res[0] * len(tiles), res[1]))
        for i, t in enumerate(tiles):
            row.paste(t, (i * res[0], 0))
        rows.append(row)
    sheet = Image.new("RGB", (rows[0].width, sum(r.height for r in rows)))
    y = 0
    for r in rows:
        sheet.paste(r, (0, y)); y += r.height
    path = os.path.join(outdir, f"{name}.png")
    sheet.save(path)
    ad.action = None; ad.use_nla = True
    for o in (body, sw, sh, phn):
        if o: o.hide_render = False
    reset_pose(arm)
    print("sheet", path, "frames", frames)
    return path


def phone_report():
    """Print the Phone.L socket transform relative to the head / eyes in phone_hold frame 0."""
    s = sample_clip("phone_hold")[0]
    H = s["diag"]["head_xf"]; q = s["diag"]["phone_q"]; pos = s["pts"]["phone"]
    up = q @ Vector((0, -1, 0)); nrm = q @ Vector((0, 0, -1))          # Phone.L local +Y / +Z in armature space
    eye = H.ap(Vector((0, -0.10, 1.68)))
    rel = H.q.inverted() @ (pos - H.ap(HEAD["Head"]))
    r = lambda v: tuple(round(c, 3) for c in v)
    print("phone_hold[0]  Phone.L head (armature, Blender xyz):", r(pos), " eye approx:", r(eye))
    print("   distance eye->phone %.3f m, phone is %.3f m below the eye" % ((pos - eye).length, eye.z - pos.z))
    print("   Phone.L +Z (screen normal):", r(nrm), " angle to the eye direction: %.1f deg" % math.degrees(nrm.angle(eye - pos)))
    print("   Phone.L +Y (phone up):", r(up), " (angle to world up %.1f deg)" % math.degrees(up.angle(Vector((0, 0, 1)))))
    print("   phone position in Head-bone space (x left, y back, z up; origin = Head bone head):", r(rel))
    print("   phone +Z / +Y in Head-bone space:", r(H.q.inverted() @ nrm), r(H.q.inverted() @ up))


def _glb_report(path):
    """Parse the GLB JSON: animation name -> (duration, n_channels, set of animated node names)."""
    import json, struct
    with open(path, "rb") as fh:
        fh.read(12)
        ln, _ = struct.unpack("<II", fh.read(8))
        js = json.loads(fh.read(ln))
    out = {}
    for an in js.get("animations", []):
        tmax = 0.0; nodes = set(); nk = 0
        for ch in an["channels"]:
            smp = an["samplers"][ch["sampler"]]
            acc = js["accessors"][smp["input"]]
            tmax = max(tmax, acc["max"][0]); nk = max(nk, acc["count"])
            nodes.add(js["nodes"][ch["target"]["node"]]["name"])
        out[an["name"]] = (tmax, len(an["channels"]), nodes, nk)
    return out


def main(argv):
    only = [a for a in argv if not a.startswith("--")]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    arm = rig_spec.build_armature()
    proxy = build_proxy(arm)
    names = only or list(_DEFS)
    build_all(arm, names)
    bad = 0
    for nm in names:
        bad += len(check_clip(nm))
    print("total warnings:", bad)
    if "phone_hold" in names:
        phone_report()
    if "--no-render" not in argv:
        for nm in names:
            render_sheet(arm, proxy, nm)
    if "--no-export" in argv:
        return
    out = os.path.join(_HERE, "out_anim", "anim_test.glb")
    for o in bpy.data.objects:
        o.select_set(o == arm or o in proxy)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.export_scene.gltf(filepath=out, use_selection=True, **export_settings())
    raw_kb = os.path.getsize(out) / 1024
    print("postprocess_glb: channels before/after =", postprocess_glb(out), f" size {raw_kb:.0f} kB -> {os.path.getsize(out) / 1024:.0f} kB")
    rep = _glb_report(out)
    print(f"exported {out}  ({os.path.getsize(out) / 1024:.0f} kB), {len(rep)} animations")
    skip_bad = set()
    for nm, (dur, nch, nodes, nk) in rep.items():
        miss = [b for b in KEYED if b not in nodes]
        if nch != len(KEYED) + 1:
            miss.append(f"channel count {nch} != {len(KEYED) + 1}")
        extra = [b for b in nodes if b in NO_KEY]
        if miss or extra:
            skip_bad.add(nm)
        print(f"  glb  {nm:16s} {dur:.4f}s  channels={nch} keys={nk}" + (f" MISSING {miss}" if miss else "") + (f" UNWANTED {extra}" if extra else ""))
    # ---- re-import in a fresh scene
    ref = {nm: sample_clip(nm) for nm in names}
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.render.fps = FPS
    bpy.ops.import_scene.gltf(filepath=out)
    arm2 = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
    print("re-imported armature:", arm2.name, "bones:", len(arm2.data.bones))
    ok = True
    for act in sorted(bpy.data.actions, key=lambda a: a.name):
        fr = act.frame_range
        nm = act.name.split("_" + arm2.name)[0] if act.name not in CLIPS else act.name
        print(f"  reimport  {act.name:24s} frames {fr[0]:.0f}..{fr[1]:.0f}  = {(fr[1] - fr[0]) / FPS:.4f}s", end="")
        if nm in ref:
            ad = arm2.animation_data or arm2.animation_data_create()
            ad.use_nla = False
            ad.action = act
            if act.slots:
                ad.action_slot = act.slots[0]
            err = 0.0
            for f in sorted({0, CLIPS[nm]["frames"] // 3, CLIPS[nm]["frames"] // 2, CLIPS[nm]["frames"]}):
                bpy.context.scene.frame_set(int(f + fr[0]))
                bpy.context.view_layer.update()
                pts = ref[nm][f]["pts"]
                for bn, key in (("Hand.L", "lwri"), ("Hand.R", "rwri"), ("Foot.L", "lank"), ("Foot.R", "rank"), ("LowerLeg.L", "lknee"), ("Hips", "hips")):
                    p = arm2.matrix_world @ arm2.pose.bones[bn].head
                    err = max(err, (p - pts[key]).length)
            print(f"   max joint error vs solver {err * 1000:.1f} mm" + ("  << MISMATCH" if err > 0.005 else ""))
            ok = ok and err <= 0.005 and abs((fr[1] - fr[0]) - CLIPS[nm]["frames"]) < 0.01
        else:
            print()
    print("RE-IMPORT CHECK:", "OK" if ok and not skip_bad and len(rep) == len(names) else "PROBLEMS")


if __name__ == "__main__":
    main(sys.argv[1:])
