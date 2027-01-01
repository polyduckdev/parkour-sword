"""Hoodie guy, part 1: anatomy (head, neck, hands), eyes, hair, beard.  Clothes: outfit_hoodie.py, export: build_hoodie.py

The anatomical base is the MakeHuman base mesh + morph targets (CC0 1.0, see docs/CREDITS.md). make_base() reads those
data files once (MH_DIR), fits the body to rig_spec and poses the fingers; the result is kept in
textures_hoodie/base_mesh.npz, so the normal build needs no download. Everything else is made by these scripts."""
import os, sys, math, json
import bpy  # first: provides mathutils
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
TEX_DIR = os.path.join(HERE, "textures_hoodie")
BASE = os.path.join(TEX_DIR, "base_mesh.npz")
MH_DIR = os.environ.get("MH_DIR", "/tmp/mh_dl/mh/makehuman/data")

# face and body shape: (target file, weight)
SHAPE = [
    ("macrodetails/caucasian-male-young", 1.0),
    ("macrodetails/universal-male-young-averagemuscle-averageweight", 0.55),
    ("macrodetails/universal-male-young-maxmuscle-averageweight", 0.45),
]
_LR = lambda n, w: [(n % "l", w), (n % "r", w)]
FACE = [
    ("neck/neck-scale-horiz-decr", 0.55), ("neck/neck-scale-depth-decr", 0.25),
    ("chin/chin-width-incr", 0.25), ("chin/chin-jaw-drop-decr", 0.15), ("chin/chin-bones-incr", 0.25),
    ("head/head-oval", 0.25), ("head/head-scale-horiz-incr", 0.15),
    ("nose/nose-scale-depth-decr", 0.30), ("nose/nose-hump-decr", 0.35), ("nose/nose-width3-decr", 0.45), ("nose/nose-point-width-decr", 0.35), ("nose/nose-volume-decr", 0.2), ("nose/nose-point-up", 0.12),
    ("nose/nose-width1-incr", 0.15), ("mouth/mouth-lowerlip-volume-decr", 0.15),
    ("mouth/mouth-lowerlip-height-decr", 0.25), ("mouth/mouth-upperlip-height-decr", 0.20), ("mouth/mouth-scale-depth-decr", 0.2), ("mouth/mouth-scale-horiz-decr", 0.10), ("mouth/mouth-angles-up", 0.18),
] + _LR("eyes/%s-eye-height2-incr", 0.38) + _LR("eyes/%s-eye-height1-incr", 0.2) + _LR("eyes/%s-eye-scale-incr", 0.15) + _LR("cheek/%s-cheek-bones-incr", 0.25) + _LR("cheek/%s-cheek-volume-decr", 0.15) + _LR("ears/%s-ear-wing-decr", 0.75) + _LR("ears/%s-ear-shape-round", 0.30) + _LR("ears/%s-ear-scale-depth-decr", 0.25)


def ss(a, b, x):
    t = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def unit(v):
    v = np.asarray(v, float)
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


def rot_between(a, b):
    a, b = unit(a), unit(b)
    v = np.cross(a, b); c = float(a @ b); s2 = float(v @ v)
    if s2 < 1e-16:
        return np.eye(3)
    K = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + K + K @ K * ((1 - c) / s2)


def rot_axis(axis, ang):
    x, y, z = unit(axis); c, s = math.cos(ang), math.sin(ang); t = 1 - c
    return np.array([[t*x*x+c, t*x*y-s*z, t*x*z+s*y], [t*x*y+s*z, t*y*y+c, t*y*z-s*x], [t*x*z-s*y, t*y*z+s*x, t*z*z+c]])


def mat_quat(R):
    q = np.array([R[0,0]+R[1,1]+R[2,2], R[2,1]-R[1,2], R[0,2]-R[2,0], R[1,0]-R[0,1]])
    K = np.array([[R[0,0]-R[1,1]-R[2,2], 0, 0, 0], [R[0,1]+R[1,0], R[1,1]-R[0,0]-R[2,2], 0, 0],
                  [R[0,2]+R[2,0], R[1,2]+R[2,1], R[2,2]-R[0,0]-R[1,1], 0], [R[2,1]-R[1,2], R[0,2]-R[2,0], R[1,0]-R[0,1], R[0,0]+R[1,1]+R[2,2]]]) / 3
    w, v = np.linalg.eigh(K)
    q = v[[3, 0, 1, 2], np.argmax(w)]
    return q if q[0] >= 0 else -q


def quat_rot(q, v):
    w = q[..., :1]; u = q[..., 1:]
    t = 2 * np.cross(u, v)
    return v + w * t + np.cross(u, t)


# ------------------------------------------------------------------------------------------------ MakeHuman data
def _target(name):
    i, d = [], []
    for l in open(os.path.join(MH_DIR, "targets", name + ".target")):
        if l[0] == '#' or not l.strip():
            continue
        a = l.split(); i.append(int(a[0])); d.append([float(x) for x in a[1:4]])
    return np.array(i, int), np.array(d, float).reshape(-1, 3)


def _read_obj():
    V, T, F, FT, G = [], [], [], [], []
    g = ""
    for l in open(os.path.join(MH_DIR, "3dobjs", "base.obj")):
        if l.startswith("v "): V.append([float(x) for x in l.split()[1:4]])
        elif l.startswith("vt "): T.append([float(x) for x in l.split()[1:3]])
        elif l.startswith("g "): g = l.split()[1]
        elif l.startswith("f "):
            p = [x.split("/") for x in l.split()[1:]]
            F.append([int(x[0]) - 1 for x in p]); FT.append([int(x[1]) - 1 for x in p]); G.append(g)
    return np.array(V), np.array(T), F, FT, G


class Poser:
    """Forward kinematics + dual quaternion skinning on the MakeHuman skeleton (Z up, metres)."""
    def __init__(self, V, sk, weights):
        self.V = V; self.b = sk["bones"]
        J = lambda n: V[sk["joints"][n]].mean(0)
        self.h = {k: J(b["head"]) for k, b in self.b.items()}
        self.t = {k: J(b["tail"]) for k, b in self.b.items()}
        self.R = {}; self.H = {}                # world rotation / head after posing
        self.names = list(self.b)
        self.W = np.zeros((len(V), len(self.names)))
        for j, n in enumerate(self.names):
            for i, w in weights.get(n, []):
                if i < len(V): self.W[i, j] = w
        self.free = {}                          # bones without their own pose follow the parent

    def set(self, n, R, H):
        self.R[n] = R; self.H[n] = np.asarray(H, float)

    def resolve(self, n):
        if n in self.R:
            return
        p = self.b[n]["parent"]
        if p is None:
            self.R[n] = np.eye(3); self.H[n] = self.h[n]; return
        self.resolve(p)
        self.R[n] = self.R[p]
        self.H[n] = self.H[p] + self.R[p] @ (self.h[n] - self.h[p])

    def tail(self, n):
        self.resolve(n)
        return self.H[n] + self.R[n] @ (self.t[n] - self.h[n])

    def skin(self, sel=None):
        for n in self.names: self.resolve(n)
        Q = np.array([mat_quat(self.R[n]) for n in self.names])
        ref = Q[0]
        T = np.array([self.H[n] - self.R[n] @ self.h[n] for n in self.names])
        V = self.V; W = self.W / np.maximum(self.W.sum(1, keepdims=True), 1e-9)
        # dual quaternion blend (sign-aligned to the strongest bone of every vertex)
        best = W.argmax(1); Qb = Q[best]
        sgn = np.sign(Qb @ Q.T); sgn[sgn == 0] = 1
        ww = W * sgn
        qr = ww @ Q
        D = 0.5 * np.stack([-(T * Q[:, 1:]).sum(1), *(Q[:, :1] * T + np.cross(T, Q[:, 1:])).T], 1)
        qd = ww @ D
        l = np.linalg.norm(qr, axis=1, keepdims=True); qr = qr / l; qd = qd / l
        t = 2 * (qr[:, :1] * qd[:, 1:] - qd[:, :1] * qr[:, 1:] + np.cross(qr[:, 1:], qd[:, 1:]))
        return quat_rot(qr, V) + t


WRIST = 0.690          # the anatomical wrist sits slightly inside the cuff so the knuckles land on the rig's hand bone
HAND_SCALE = 0.93
FINGERS = {"2": -0.0285, "3": -0.0095, "4": 0.0095, "5": 0.0275}


def make_base(out=BASE, verbose=True):
    V0, VT, F, FT, G = _read_obj()
    V = V0.copy()
    for n, w in SHAPE + FACE:
        i, d = _target(n)
        if len(i): V[i] += d * w
    V = np.stack([V[:, 0], -V[:, 2], V[:, 1]], 1) * 0.1
    sk = json.load(open(os.path.join(MH_DIR, "rigs", "default.mhskel")))
    wt = json.load(open(os.path.join(MH_DIR, "rigs", "default_weights.mhw")))["weights"]
    nb = 1 + max(max(f) for f, g in zip(F, G) if g == "body")
    z0 = V[:nb, 2].min(); V -= [0, 0, z0]; V *= 1.79 / V[:nb, 2].max()
    # helpers (eyes, teeth, lashes) get the weights of the skeleton as listed in the same file
    P = Poser(V, sk, wt)
    H, T_ = P.h, P.t
    # ---- spine / head: upright, head over the rig's head bone
    dy = -H["spine04"][1] + 0.060     # chest and belly centred on the rig (and on the cloth colliders)
    P.set("root", np.eye(3), H["root"] + [0, dy, 0.98 - 0.953])
    for k, zt in (("spine05", 0.0), ("spine04", 0.0), ("spine03", 0.0), ("spine02", 0.0), ("spine01", 0.0)):
        P.resolve(k)
    neck0 = P.tail("spine01")
    head = np.array([0, -0.014, 1.643])
    Rn = rot_between(H["head"] - H["neck01"], head - neck0)
    k = np.linalg.norm(head - neck0) / np.linalg.norm(H["head"] - H["neck01"])
    for n in ("neck01", "neck02", "neck03"):
        P.set(n, Rn, neck0 + Rn @ (H[n] - H["neck01"]) * k)
    P.set("head", rot_axis((1, 0, 0), math.radians(1.0)), head)
    # ---- legs straight down
    for s, sg in (("L", 1), ("R", -1)):
        hip, kn, an = np.array([.10*sg, 0, .955]), np.array([.10*sg, -0.004, .52]), np.array([.10*sg, 0.0, .09])
        for a, c, j0, j1 in (("upperleg01", "upperleg02", hip, kn), ("lowerleg01", "lowerleg02", kn, an)):
            A = H[a + "." + s]; B = T_[c + "." + s]; R = rot_between(B - A, j1 - j0)
            kk = np.linalg.norm(j1 - j0) / np.linalg.norm(B - A)
            P.set(a + "." + s, R, j0); P.set(c + "." + s, R, j0 + R @ (H[c + "." + s] - A) * kk)
        P.set("foot." + s, np.eye(3), an)
        # ---- arms: T-pose
        sh, el, wr = np.array([.17*sg, 0, 1.44]), np.array([.45*sg, 0, 1.44]), np.array([WRIST*sg, 0, 1.44])
        P.set("clavicle." + s, rot_between(H["upperarm01." + s] - H["clavicle." + s], sh - [.02*sg, 0, 1.455]), [.02*sg, 0, 1.455])
        # hand frame: x = wrist -> middle knuckle, z = back of the hand
        xh = unit(H["finger3-1." + s] - H["wrist." + s]); yh = H["finger5-1." + s] - H["finger2-1." + s]
        zh = unit(np.cross(xh, yh)) * sg; yh = np.cross(zh, xh)
        src = np.stack([xh, yh, zh], 1); dst = np.stack([[sg, 0, 0], [0, sg, 0], [0, 0, 1]], 1)
        Rh = dst @ src.T
        for a, c, j0, j1, tw in (("upperarm01", "upperarm02", sh, el, (0, .3)), ("lowerarm01", "lowerarm02", el, wr, (.5, .9))):
            A = H[a + "." + s]; B = T_[c + "." + s]; d = j1 - j0
            R = rot_between(B - A, d); kk = np.linalg.norm(d) / np.linalg.norm(B - A)
            for n, f in ((a, tw[0]), (c, tw[1])):
                # part of the forearm twist towards the hand frame
                q = R.T @ np.eye(3)
                up = R @ (Rh.T @ np.array([0, 0, 1.])); up -= unit(d) * (up @ unit(d)); up = unit(up)
                ang = math.atan2(np.cross(up, [0, 0, 1.]) @ unit(d), up[2])
                P.set(n + "." + s, rot_axis(d, ang * f) @ R, j0 + R @ (H[n + "." + s] - A) * kk)
        P.set("wrist." + s, Rh, wr)
        pose_hand(P, s, sg, verbose)
    X = P.skin()
    X = clear_sockets(X, P.W[:, [j for j, n in enumerate(P.names) if n.startswith("finger") and n[6] != "1"]].sum(1), np.array([f if len(f) == 4 else f + [f[0]] for f, g in zip(F, G) if g == "body"]))
    # hands slightly smaller (around the wrist) and placed on the sockets
    hw = {}
    for s, sg in (("L", 1), ("R", -1)):
        hb = [j for j, n in enumerate(P.names) if n.endswith("." + s) and (n.startswith("finger") or n.startswith("metacarpal") or n.startswith("wrist"))]
        hw[s] = P.W[:, hb].sum(1) / np.maximum(P.W.sum(1), 1e-9)
    grp = {"Head": ["head", "jaw"], "Neck": ["neck02", "neck03"], "Chest": ["spine01", "spine02"]}
    face = [n for n in P.names if n.startswith(("levator", "oculi", "orbic", "oris", "risor", "special", "tempor", "tongue", "eye"))]
    ix = lambda ns: [P.names.index(n) for n in ns]
    W = P.W / np.maximum(P.W.sum(1, keepdims=True), 1e-9)
    hd = W[:, ix(["head", "jaw"] + face)].sum(1); n1, n2, n3 = (W[:, P.names.index(f"neck0{i}")] for i in (1, 2, 3))
    headw = np.stack([hd + .75 * n3 + .3 * n2, .25 * n3 + .7 * n2 + .7 * n1, 1 - hd - n1 - n2 - n3 + .3 * n1], 1)
    quads = np.array([f if len(f) == 4 else f + [f[0]] for f in F]); qt = np.array([f if len(f) == 4 else f + [f[0]] for f in FT])
    os.makedirs(os.path.dirname(out), exist_ok=True)
    np.savez_compressed(out, V=X.astype(np.float32), T=VT.astype(np.float32), F=quads, FT=qt, G=np.array(G), nb=nb,
                        hand_l=hw["L"].astype(np.float32), hand_r=hw["R"].astype(np.float32), headw=headw.astype(np.float32),
                        fing=np.array([[P.W[:, P.names.index(f"finger{f}-{k}.{s}")] for k in (1, 2, 3)] for s in "LR" for f in "12345"]).astype(np.float32),
                        Vr=V.astype(np.float32), rest=json.dumps({n: [list(map(float, P.h[n])), list(map(float, P.t[n])), list(map(float, thumb_nail_dir(P, n[-1]))) if n.startswith('finger1') else [0, 0, 0]] for n in P.names}),
                        joints=json.dumps({n: [list(map(float, P.H[n])), list(map(float, P.tail(n)))] for n in P.names}))
    return P


def clear_sockets(X, fingers, F, it=40):
    """Skin gives way where it would be inside the phone (left) or the grip channel (right). The push is spread over the
    neighbouring skin step by step, like soft tissue, so nothing folds over."""
    from scipy.sparse import coo_matrix, diags
    n = len(X); e = np.concatenate([F[:, [i, (i + 1) % 4]] for i in range(4)]); e = np.concatenate([e, e[:, ::-1]]); e = e[e[:, 0] != e[:, 1]]
    A = coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), (n, n)).tocsr(); A.data[:] = 1; A = diags(1 / np.maximum(np.asarray(A.sum(1)).ravel(), 1)) @ A
    lo, hi = np.array([0.7495, -0.052, 1.4072]), np.array([0.8005, 0.052, 1.4226]); D = np.zeros_like(X)
    def push(Y):
        P = np.zeros_like(Y)
        m = ((Y > lo) & (Y < hi)).all(1); palm = m & (fingers < .5)
        P[palm, 2] = hi[2] - Y[palm, 2]
        f = np.where(m & ~palm)[0]; d = np.stack([Y[f, 2] - lo[2], hi[0] - Y[f, 0], hi[2] - Y[f, 2]], 1); k = d.argmin(1)
        P[f[k == 0], 2] = -d[k == 0, 0]; P[f[k == 1], 0] = d[k == 1, 1]; P[f[k == 2], 2] = d[k == 2, 2]
        # thumb: beside the long edge of the (open) phone, never across it
        t = (Y[:, 0] > .7488) & (Y[:, 0] < .768) & (Y[:, 1] < -.056) & (Y[:, 1] > -.16) & (Y[:, 2] > 1.38) & (Y[:, 2] < 1.45) & (fingers < .3); P[t, 0] = np.minimum(P[t, 0], .7488 - Y[t, 0])
        dx, dz = Y[:, 0] + .765, Y[:, 2] - 1.425; r = np.hypot(dx, dz); g = (r < .0172) & (np.abs(Y[:, 1]) < .09); q = (.0172 - r[g]) / np.maximum(r[g], 1e-5); P[g, 0] = dx[g] * q; P[g, 2] = dz[g] * q
        return P
    for i in range(it):
        D = D + push(X + D)
        if i < it - 1: D = np.where(np.abs(D).sum(1, keepdims=True) + np.abs(A @ D).sum(1, keepdims=True) > 1e-7, D + .35 * (A @ D - D), D)
    print("sockets: skin moved up to %.1f mm" % (np.linalg.norm(D, axis=1).max() * 1000)); return X + D


def pose_hand(P, s, sg, verbose):
    """Fingers by optimisation: right = fist around the grip channel, left = curled around the flip phone."""
    from scipy.optimize import minimize
    P.resolve("metacarpal1." + s)
    Rw = P.R["wrist." + s]
    M = np.array([sg, 1.0, 1.0])                       # work in left-hand coordinates (x positive)
    flexax = np.array([0, 1.0, 0])                     # + = curl towards the palm (left-hand frame)
    for f, yt in FINGERS.items():
        n = [f"finger{f}-{k}.{s}" for k in (1, 2, 3)]
        mc = f"metacarpal{int(f) - 1}.{s}"
        P.resolve(mc)
        h0 = P.H[mc] + P.R[mc] @ (P.h[n[0]] - P.h[mc])
        seg = [(Rw @ ((P.t[b] if i == 2 else P.h[n[i + 1]]) - P.h[b])) * M for i, b in enumerate(n)]
        # natural curl of the rest pose is removed first: segments start straight along +X
        base = [rot_between(v, [1, 0, 0]) for v in seg]; L = [np.linalg.norm(v) for v in seg]
        h0l = h0 * M
        def chain(a):
            pts = [h0l]; Rs = []
            sp = rot_axis((0, 0, 1), a[3])
            acc = 0
            for i in range(3):
                acc += a[i]; R = sp @ rot_axis(flexax, acc); Rs.append(R)
                pts.append(pts[-1] + R @ np.array([L[i], 0, 0]))
            return pts, Rs
        rf = 0.0085 if f != "5" else 0.0075
        if s == "R":
            C = np.array([0.765, 1.425]); want = 0.0172 + rf
            def cost(a):
                pts, _ = chain(a); c = 0
                for i in range(3):
                    for u in ((.5, 1.) if i < 2 else (.5, .85)):
                        q = pts[i] * (1 - u) + pts[i + 1] * u
                        d = math.hypot(q[0] - C[0], q[2] - C[1])
                        c += ((d - want) * (3 if d < want else 1)) ** 2 * 1e4
                    c += 0.25 * (pts[i + 1][1] - yt) ** 2 * 1e4
                return c + 0.004 * sum((x - y) ** 2 for x, y in zip(a[:3], (1.25, 1.6, 0.9))) + .05 * max(0, a[2] - a[1]) ** 2
            x0 = [1.2, 1.5, 0.9, 0]
        else:
            # box of the phone: fingers pass its far edge and rest with the pads on the lid side
            lo, hi = np.array([0.750, 1.408]), np.array([0.800, 1.422])
            tip = np.array([0.786, yt * 1.12 + .004, 1.408 - rf - 0.0005])
            def cost(a):
                pts, _ = chain(a); c = ((pts[3] - tip) ** 2).sum() * 2.0e3
                for i in range(3):
                    for u in np.linspace(.1, 1, 6):
                        q = pts[i] * (1 - u) + pts[i + 1] * u
                        dx = max(lo[0] - q[0], q[0] - hi[0]); dz = max(lo[1] - q[2], q[2] - hi[1])
                        d = math.hypot(max(dx, 0), max(dz, 0)) if max(dx, dz) > 0 else max(dx, dz)
                        c += min(0, d - rf - .0006) ** 2 * 3e4
                return c + 0.006 * sum((x - y) ** 2 for x, y in zip(a[:3], (.9, 1.2, .7))) + .05 * max(0, a[2] - a[1]) ** 2
            x0 = [0.9, 1.2, 0.7, 0]
        bnd = [(-.2, 1.75), (0.1, 1.95), (0.05, 1.45), (-.3, .3)]
        r = min((minimize(cost, [a, b_, c_, 0], method="L-BFGS-B", bounds=bnd) for a in (.5, .9, 1.3) for b_ in (.9, 1.4, 1.8) for c_ in (.4, .9)), key=lambda r: r.fun)
        pts, Rs = chain(r.x)
        if verbose: print(s, f, "flex", np.degrees(r.x).round(0), "cost %.4f" % r.fun, "tip", (pts[3]).round(4), "mcp", h0l.round(4))
        MM = np.diag(M)
        for i, b in enumerate(n):
            P.set(b, MM @ Rs[i] @ base[i] @ MM @ Rw, pts[i] * M)
    # ---- thumb: directions of the three segments are chosen for each hand (left-hand coordinates)
    n = [f"finger1-{k}.{s}" for k in (1, 2, 3)]
    P.resolve("metacarpal1." + s)
    h0 = (P.H["wrist." + s] + Rw @ (P.h[n[0]] - P.h["wrist." + s])) * M
    if s == "L":
        # slides along the near long edge of the phone
        tgt = [np.array([0.7265, -0.052, 1.4290]), np.array([0.7320, -0.088, 1.4230]), np.array([0.7385, -0.115, 1.4150])]
        nail = [np.array([-.45, 0, .9])] * 3
    else:
        # closes over the index finger on the front of the fist
        tgt = [np.array([0.7400, -0.0485, 1.4060]), np.array([0.7720, -0.0500, 1.3935]), np.array([0.7980, -0.0480, 1.4090])]
        nail = [np.array([-.6, -.6, .3]), np.array([-.5, -.8, -.2]), np.array([-.2, -.85, -.5])]
    if verbose: print(s, "thumb root", h0.round(4), "lengths", [round(float(np.linalg.norm((P.t[b] - P.h[b]))), 4) for b in n])
    p = h0
    MM = np.diag(M)
    for i, b in enumerate(n):
        e = (P.t[b] if i == 2 else P.h[n[i + 1]]) - P.h[b]
        v = (Rw @ e) * M; L = np.linalg.norm(v)
        d = unit(tgt[i] - p)
        R = rot_between(v, d)
        cur = R @ ((Rw @ thumb_nail_dir(P, s)) * M); cur -= d * (cur @ d); cur = unit(cur)
        w = nail[i] - d * (nail[i] @ d); w = unit(w)
        ang = math.atan2(np.cross(cur, w) @ d, cur @ w)
        R = rot_axis(d, ang * (.55, .9, 1.)[i]) @ R
        P.set(b, MM @ R @ MM @ Rw, p * M)
        p = p + d * L
    if verbose: print(s, "thumb tip", p.round(4))


def thumb_nail_dir(P, s):
    """Direction out of the thumb nail in the MakeHuman rest pose (perpendicular to the last segment)."""
    b = "finger1-3." + s
    j = P.names.index(b)
    idx = np.where(P.W[:, j] > 0.5)[0]
    ax = unit(P.t[b] - P.h[b]); c = P.h[b]
    # the nail is the flattest, farthest-out region on one side: use bend axis of the thumb joints instead
    a = unit(P.t["finger1-2." + s] - P.h["finger1-2." + s])
    bend = np.cross(a, ax); n = np.cross(ax, bend)
    return unit(n) if np.linalg.norm(n) > 1e-3 else unit(np.cross(ax, [0, 0, 1]))


# ------------------------------------------------------------------------------------------------ mesh pieces
class Piece:
    """Triangle mesh with per-corner UVs, named vertex weights and a texture set name."""
    def __init__(self, V, T, UV, W, mat, name="", attr=None):
        self.V = np.asarray(V, float); self.T = np.asarray(T, int); self.UV = np.asarray(UV, float)
        self.W = {k: np.asarray(v, float) for k, v in W.items()}; self.mat = mat; self.name = name; self.attr = attr or {}


def triangulate(V, F, *corner):
    """Quads -> triangles along the shorter diagonal; degenerate quads give one triangle."""
    F = np.asarray(F); a = np.linalg.norm(V[F[:, 0]] - V[F[:, 2]], axis=1); b = np.linalg.norm(V[F[:, 1]] - V[F[:, 3]], axis=1)
    s = (a <= b) | (F[:, 3] == F[:, 0])
    A = np.where(s[:, None], [[0, 1, 2]], [[0, 1, 3]]); B = np.where(s[:, None], [[0, 2, 3]], [[1, 2, 3]])
    R = np.arange(len(F))[:, None]
    ok = F[:, 3] != F[:, 0]
    out = []
    for X in (F, *corner):
        out.append(np.concatenate([X[R, A], X[R, B][ok]]))
    return out


def catmull(V, F, UV, attrs):
    """One Catmull-Clark step on a quad mesh; UVs and attributes are interpolated linearly."""
    n = len(V); nf = len(F)
    fp = V[F].mean(1)
    E = np.stack([F, np.roll(F, -1, 1)], -1).reshape(-1, 2); Es = np.sort(E, 1)
    ue, inv = np.unique(Es, axis=0, return_inverse=True); inv = inv.reshape(-1)
    cnt = np.bincount(inv, minlength=len(ue))
    fsum = np.zeros((len(ue), 3)); np.add.at(fsum, inv, np.repeat(fp, 4, 0))
    mid = V[ue].mean(1); inner = cnt == 2
    ep = np.where(inner[:, None], (V[ue].sum(1) + fsum) / 4, mid)
    val = np.bincount(F.reshape(-1), minlength=n).astype(float)
    Fa = np.zeros((n, 3)); np.add.at(Fa, F.reshape(-1), np.repeat(fp, 4, 0)); Fa /= np.maximum(val, 1)[:, None]
    ne = np.zeros(n); Ra = np.zeros((n, 3))
    for k in (0, 1): np.add.at(Ra, ue[:, k], mid); np.add.at(ne, ue[:, k], 1)
    Ra /= np.maximum(ne, 1)[:, None]
    vp = (Fa + 2 * Ra + (val - 3)[:, None] * V) / np.maximum(val, 1)[:, None]
    be = ue[~inner]; bn = np.zeros(n); bs = np.zeros((n, 3))
    for k in (0, 1): np.add.at(bs, be[:, k], mid[~inner]); np.add.at(bn, be[:, k], 1)
    bd = bn > 0
    vp[bd] = np.where((bn[bd] == 2)[:, None], (bs[bd] / np.maximum(bn[bd], 1)[:, None] + V[bd]) / 2, V[bd])
    vp[val == 0] = V[val == 0]
    V2 = np.concatenate([vp, ep, fp]); ei = inv.reshape(nf, 4) + n; fi = np.arange(nf) + n + len(ue)
    F2 = np.concatenate([np.stack([F[:, k], ei[:, k], fi, ei[:, k - 1]], 1) for k in range(4)])
    um = (UV + np.roll(UV, -1, 1)) / 2; uc = UV.mean(1)
    U2 = np.concatenate([np.stack([UV[:, k], um[:, k], uc, um[:, k - 1]], 1) for k in range(4)])
    at = {k: np.concatenate([a, a[ue].mean(1), a[F].mean(1)]) for k, a in attrs.items()}
    return V2, F2, U2, at


def compact(V, F, attrs):
    u, i = np.unique(F, return_inverse=True)
    return V[u], i.reshape(F.shape), {k: a[u] for k, a in attrs.items()}


def vnormals(V, T):
    n = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]]); N = np.zeros_like(V)
    for k in range(3): np.add.at(N, T[:, k], n)
    return unit(N)


def reduce(p, ratio):
    """Collapse decimation of a Piece; UVs and weights are kept (the textures come from the full mesh)."""
    bpy.ops.wm.read_factory_settings(use_empty=True); me = bpy.data.meshes.new("r"); me.from_pydata([tuple(v) for v in p.V], [], [tuple(map(int, t)) for t in p.T]); me.uv_layers.new(name="UVMap").data.foreach_set("uv", p.UV.astype(np.float32).reshape(-1)); o = bpy.data.objects.new("r", me); bpy.context.scene.collection.objects.link(o)
    k = list(p.W)
    for j, b in enumerate(k): a = me.attributes.new("w%d" % j, "FLOAT", "POINT"); a.data.foreach_set("value", p.W[b].astype(np.float32))
    N = me.attributes.new("nn", "FLOAT_VECTOR", "POINT"); N.data.foreach_set("vector", vnormals(p.V, p.T).astype(np.float32).reshape(-1))
    m = o.modifiers.new("d", "DECIMATE"); m.ratio = ratio; m.use_collapse_triangulate = True; e = o.evaluated_get(bpy.context.evaluated_depsgraph_get()).data; n = len(e.vertices); V = np.empty(n * 3, np.float32); e.vertices.foreach_get("co", V); T = np.array([tuple(q.vertices) for q in e.polygons]); U = np.empty(len(e.loops) * 2, np.float32); e.uv_layers[0].data.foreach_get("uv", U); W = {}
    for j, b in enumerate(k): x = np.empty(n, np.float32); e.attributes["w%d" % j].data.foreach_get("value", x); W[b] = x
    x = np.empty(n * 3, np.float32); e.attributes["nn"].data.foreach_get("vector", x); return Piece(V.reshape(-1, 3), T, U.reshape(-1, 3, 2), W, p.mat, p.name, {"normals": unit(x.reshape(-1, 3))})


def load_base():
    d = np.load(BASE); return {k: d[k] for k in d.files}


EYE_R = 0.0121
IRIS = 0.0060


def head_piece():
    d = load_base(); V, F, FT, T, G = d["V"].astype(float), d["F"], d["FT"], d["T"].astype(float), d["G"]
    body = G == "body"; c = V[F].mean(1); hw = d["headw"]; fhw = hw[F].mean(1)
    U = T[FT]; uc = U.mean(1)
    main = body & (uc[:, 0] > .64) & (uc[:, 1] > .149) & (c[:, 2] > 1.42) & (np.abs(c[:, 0]) < .2)
    mouth = body & (uc[:, 0] > .757) & (uc[:, 0] < .925) & (uc[:, 1] < .137) & (c[:, 1] < -.088)
    sock = body & (uc[:, 0] < .152) & (uc[:, 1] > .546) & (uc[:, 1] < .634) & (fhw[:, 0] > .5) & (c[:, 1] < -.094)
    nr = np.hypot(c[:, 0], c[:, 1] - .018); neck = body & ~main & (nr < .120) & (c[:, 2] > 1.405) & (c[:, 2] < 1.62) & ~((uc[:, 0] > .757) & (uc[:, 1] < .137)) & ~((uc[:, 0] < .152) & (uc[:, 1] > .546) & (uc[:, 1] < .634))
    k = 1.47
    nu = U.copy()
    nu[main] = (U[main] - [.641, .149]) * k + [.474, .008]
    nu[mouth] = (U[mouth] - [.758, .012]) * 1.0 + [.295, .46]
    left = sock & (uc[:, 0] < .08); right = sock & ~left
    nu[left] = (U[left] - [.012, .547]) * 1.15 + [.295, .34]; nu[right] = (U[right] - [.086, .547]) * 1.15 + [.385, .34]
    P = V[F[neck]]; a = np.arctan2(P[..., 0], -(P[..., 1] + .045))
    a0 = np.arctan2(c[neck][:, 0], -(c[neck][:, 1] + .045))[:, None]
    a = a0 + np.angle(np.exp(1j * (a - a0)))
    ze = P[..., 2] - np.maximum(np.hypot(P[..., 0], P[..., 1] - .018) - .062, 0) * ss(1.56, 1.50, P[..., 2])          # the shoulders continue the cylinder
    nu[neck] = np.stack([.010 + np.clip(ze - 1.315, 0, 1) / .305 * .276, .648 + np.clip(a, -3.3, 3.3) * .0615 / .584], -1)
    sel = main | mouth | sock | neck
    f = F[sel]; u = nu[sel]
    attrs = {"hw": hw.astype(float), "zone": np.zeros(len(V))}
    V2, F2, at = compact(V, f, attrs)
    q = np.hypot(V2[:, 0], V2[:, 1] - .018); V2[:, 2] -= .008 * ss(.078, .115, q) * (V2[:, 2] < 1.53)          # stays under the hoodie when the shoulders move
    return V2, F2, u, at


def eye_piece(sx):
    d = load_base(); V = d["V"].astype(float); ids = np.unique(d["F"][d["G"] == ("helper-l-eye" if sx > 0 else "helper-r-eye")])
    P = V[ids]; c = (P.max(0) + P.min(0)) / 2
    r = (P.max(0) - P.min(0))[[0, 2]].mean() / 2
    # front cap: rings from the pupil outwards; the cornea bulges, the iris lies a little deeper behind a dark limbus
    rings = [0, .0022, .0040, .0058, .0066, .0078, .0092, .0106, .0120, .0136, r * .999]
    n = 28; vs = [(0, 0)]; q = [np.array([0, -(r + .0009), 0])]; uv = [np.array([0., 0.])]
    tot = r * math.pi / 2
    for rr in rings[1:]:
        rr = min(rr, r * .9995)
        y = -math.sqrt(max(r * r - rr * rr, 0)) - .0009 * max(0, 1 - (rr / .0066) ** 2) ** .8
        s = r * math.asin(rr / r) / tot
        for j in range(n):
            a = 2 * math.pi * j / n
            q.append(np.array([rr * math.cos(a), y, rr * math.sin(a)])); uv.append(np.array([math.cos(a), math.sin(a)]) * s)
    T = [(0, 1 + (j + 1) % n, 1 + j) for j in range(n)]
    for i in range(len(rings) - 2):
        for j in range(n):
            a, b = 1 + i * n + j, 1 + i * n + (j + 1) % n
            T += [(a, b, b + n), (a, b + n, a + n)]
    T = np.array(T); q = np.array(q); uv = np.array(uv)
    nrm = np.cross(q[T[:, 1]] - q[T[:, 0]], q[T[:, 2]] - q[T[:, 0]])
    if (nrm[:, 1]).mean() > 0: T = T[:, ::-1]
    R = rot_axis((0, 0, 1), math.radians(-1.5 * sx)) @ rot_axis((1, 0, 0), math.radians(6.5))
    cu = np.array([.400, .90 if sx > 0 else .740])
    return Piece(q @ R.T + c, T, (cu + uv * .066)[T], {"Head": np.ones(len(q))}, "Skin", "eye", {"c": c, "r": r, "uv": uv, "q": q})


def hand_piece(side, sub):
    d = load_base(); V, F, FT, T, G = d["V"].astype(float), d["F"], d["FT"], d["T"].astype(float), d["G"]
    sg = 1 if side == "L" else -1
    h = d["hand_l" if side == "L" else "hand_r"]; c = V[F].mean(1)
    sel = (G == "body") & (c[:, 0] * sg > .655) & (h[F].max(1) > .02)
    U = T[FT][sel]; uc = U.mean(1)
    strip = uc[:, 1] > .5
    if side == "L": o, k, t = (.570, .011), 3.6, (.008, .008)
    else: o, k, t = (.364, .011), 1.68, (.008, .682)
    nu = (U - o) * k + t
    nu[strip] = (U[strip] - U[strip].reshape(-1, 2).min(0)) * k + ([.72, .02] if side == "L" else [.72, .3])
    fw = d["fing"][0 if side == "L" else 1].reshape(5, 3, -1) if d["fing"].ndim == 4 else d["fing"].reshape(2, 5, 3, -1)[0 if side == "L" else 1]
    attrs = {"Vr": d["Vr"].astype(float), "fw": fw.reshape(15, -1).T.astype(float), "h": h.astype(float)}
    V2, F2, at = compact(V, F[sel], attrs)
    for _ in range(sub): V2, F2, nu, at = catmull(V2, F2, nu, at)
    return V2, F2, nu, at



# ------------------------------------------------------------------------------------------------ painting: head
import texkit_hoodie as tk
from texkit_hoodie import mix, noise, fbm


def C(*c):
    return np.array(c, np.float32) / 255.0


SKIN = C(203, 158, 133)


def beard_density(P, soft=1.0):
    """0..1: where the beard grows (moustache, chin, jaw up to the sideburns; below the jaw down to the neck line)."""
    x = np.abs(P[:, 0]) * 1000; y = P[:, 1] * 1000; z = P[:, 2] * 1000
    # cheek line seen from the side: from the sideburn to the corner of the moustache
    cheek = np.interp(y, [-125, -108, -96, -80, -65, -54, -46, -38], [1618, 1618, 1622, 1632, 1643, 1655, 1676, 1705])
    top = ss(-7, 17 * soft, cheek - z + 3.2 * noise(P, 9, 91) + 1.6 * noise(P, 3.5, 92))
    # neck line
    low = np.interp(y, [-110, -60, -20], [1549, 1556, 1578])
    bot = ss(-4, 15, z - low + 2.5 * noise(P, 8, 93))
    back = ss(-24, -33, y)
    d = top * bot * back
    # moustache: between nose and upper lip
    mz = np.interp(x, [0, 6, 14, 24, 32], [1628.5, 1630, 1630, 1623, 1615])
    mous = ss(-.5, 6.5, mz - z + .9 * noise(P, 4, 94)) * ss(35, 25, x) * (1 - .55 * np.exp(-(x / 2.4) ** 2)) * ss(-103, -108, y) * ss(1600, 1606, z)
    d = np.maximum(d, mous)
    # lips stay free, small gap below the lower lip left and right of the soul patch
    lip = lip_mask(P, grow=.5)
    d = d * (1 - lip)
    gap = np.exp(-((x - 11.5) / 5.5) ** 2 - ((z - 1591.5) / 3.6) ** 2) * (y < -95)
    return np.clip(d * (1 - .15 * gap), 0, 1)


def lip_mask(P, grow=0.0):
    x = np.abs(P[:, 0]) * 1000; z = P[:, 2] * 1000; y = P[:, 1]
    zu = np.interp(x, [0, 2.5, 5, 12, 20, 25.5], [1616.0, 1616.9, 1617.6, 1615.4, 1611.6, 1609]) + grow
    zl = np.interp(x, [0, 6, 12, 18, 23, 25.5], [1597.0, 1597.4, 1599.4, 1603.0, 1607.0, 1609]) - grow
    return ss(-.5, .7, zu - z) * ss(-.5, .7, z - zl) * ss(26.5 + grow, 24.5 + grow, x) * (y < -.095)


def hairline(P):
    """> 0 inside the scalp hair; value in mm from the hair line."""
    x = np.abs(P[:, 0]) * 1000; y = P[:, 1] * 1000; z = P[:, 2] * 1000
    front = np.interp(y, [-140, -112, -100, -86, -72, -62, -52, -44, -36, -26, -14, -4, 6, 20, 90],
                      [1752, 1747, 1739, 1733, 1728, 1716, 1700, 1684, 1668, 1695, 1700, 1690, 1640, 1600, 1586])
    front = front + 5 * np.exp(-((x - 38) / 12) ** 2) * (y < -70)
    return z - front


def ao_vertices(V, T, occ=None, rays=72, dist=.10, seed=3):
    """Cosine weighted ambient occlusion per vertex against its own mesh (and optional occluders)."""
    from mathutils.bvhtree import BVHTree
    from mathutils import Vector
    Vo = V; To = T
    if occ is not None:
        Vo = np.concatenate([V, occ[0]]); To = np.concatenate([T, occ[1] + len(V)])
    bvh = BVHTree.FromPolygons([tuple(v) for v in Vo], [tuple(map(int, t)) for t in To])
    N = vnormals(V, T); r = np.random.default_rng(seed)
    u1, u2 = (np.arange(rays) + .5) / rays, (np.arange(rays) * 0.6180339887) % 1
    L = np.stack([np.sqrt(u1) * np.cos(2 * np.pi * u2), np.sqrt(u1) * np.sin(2 * np.pi * u2), np.sqrt(1 - u1)], 1)
    out = np.ones(len(V))
    a = np.where(np.abs(N[:, [2]]) < .9, [[0, 0, 1.]], [[1., 0, 0]]); X = unit(np.cross(a, N)); Y = np.cross(N, X)
    for i in range(len(V)):
        o = Vector(V[i] + N[i] * .0007); D = L[:, :1] * X[i] + L[:, 1:2] * Y[i] + L[:, 2:] * N[i]; h = 0.
        for d in D:
            q = bvh.ray_cast(o, Vector(d), dist)
            if q[0] is not None: h += 1 - (q[3] / dist) ** .7 * .9
        out[i] = 1 - h / rays
    return out


def paint_head(V, F, U, at, eyes, size=4096, outdir=TEX_DIR, name="Skin", ao=None):
    T, TU = triangulate(V, F, U)
    N = vnormals(V, T)
    nv = len(V); allV = [V]; allT = [T]; allU = [TU]
    for e in eyes:
        allT.append(e.T + sum(len(v) for v in allV)); allV.append(e.V); allU.append(e.UV)
    VV, TT, UU = np.concatenate(allV), np.concatenate(allT), np.concatenate(allU)
    R_ = tk.Raster(UU, TT, size); AOv = np.concatenate([ao if ao is not None else ao_vertices(V, T)] + [np.ones(len(e.V)) for e in eyes]); NN = np.concatenate([N] + [vnormals(e.V, e.T) for e in eyes]); print("   head texels", len(R_.tid), "median mm/texel", np.median(R_.metric(VV)[:, 0]).round(3))
    def texels(R):
        P = R.interp(VV); n = len(P)
        eye = R.tid >= len(T)
        Nn = R.interp(NN); Nn /= np.linalg.norm(Nn, axis=1, keepdims=True)
        AO = R.interp(AOv)
        x, y, z = (P * 1000).T; ax = np.abs(x)
        G = lambda cx, cy, cz, r: np.exp(-(((ax - cx) ** 2 + (y - cy) ** 2 + (z - cz) ** 2) / r ** 2))
        nose = G(0, -139, 1638, 15); wing = G(15, -120, 1637, 9); cheek = G(42, -98, 1648, 20); ear = ss(-36, -28, y) * ss(78, 82, ax) * ss(1630, 1636, z) * ss(4, -2, y)
        fore = ss(1705, 1718, z) * ss(-85, -100, y); under = G(32, -105, 1670, 12); lid = G(32, -108, 1686, 13)
        b_big, b_med, b_sml = fbm(P, 30, 3, seed=1), fbm(P, 7, 3, seed=2), fbm(P, 1.6, 3, seed=3)
        lip = lip_mask(P); beard = beard_density(P); hl_ = hairline(P) + 3.0 * noise(P, 7, 4) + 1.5 * noise(P, 2, 8); scalp = ss(-1, 15, hl_)
        # ---- micro relief (mm): skin plates, pores, fine hair follicles
        pts, _ = tk.scatter(V, T, 1.15, 11); d, _ = tk.cells(P, pts)
        crease = np.exp(-((d[:, 1] - d[:, 0]) / .17) ** 2)
        pts, _ = tk.scatter(V, T, .42, 12); d2, _ = tk.cells(P, pts, 1)
        pore_w = np.clip(.35 + .9 * nose + .8 * wing + .75 * cheek + .35 * fore, 0, 1.2) * (1 - lip)
        pore = np.exp(-(d2 / .24) ** 2) * pore_w
        h = -.030 * crease * (1 - .8 * lip) - .075 * pore + .045 * b_med + .012 * b_sml + .05 * b_big
        # lips: vertical folds; fine horizontal lines on the lids and the forehead
        fold = noise(np.stack([P[:, 0], P[:, 1] * .15, P[:, 2] * .16], 1), 1.5, 21) + .5 * noise(np.stack([P[:, 0], P[:, 1] * .2, P[:, 2] * .25], 1), .8, 22)
        h += lip * (.060 * fold + .10 * np.exp(-((lip - .5) / .3) ** 2))
        lines = noise(np.stack([P[:, 0] * .12, P[:, 1] * .2, P[:, 2]], 1), 2.2, 23)
        h += .035 * lines * np.clip(under * 1.2 + lid, 0, 1)
        warp = z + 2.2 * noise(P * [1, 1, .3], 40, 31) + .0025 * x ** 2
        for zz, a in ((1713, .6), (1722, .8), (1731, .6)): h -= .07 * a * np.exp(-((warp - zz) / .7) ** 2) * ss(48, 30, ax) * (y < -95)
        # ---- colour
        c = np.tile(SKIN, (n, 1))
        c = c * (1 + (.010 * b_big + .011 * b_med + .012 * b_sml)[:, None] * np.array([.7, 1., 1.15], np.float32))
        red = np.clip(.60 * nose + .55 * wing + .42 * cheek + .75 * ear + .12 * np.maximum(b_med, 0), 0, 1)
        c = mix(c, C(192, 118, 100), red * .58)
        c = mix(c, C(206, 167, 136), fore * .35)
        c = mix(c, C(168, 120, 108), np.clip(under * .55 + lid * .32, 0, 1) * .75)
        c = mix(c, C(178, 126, 104), ss(1560, 1540, z) * .25)
        c = c * (1 - (.085 * pore + .030 * crease)[:, None] * np.array([.75, 1., 1.1], np.float32))
        fr, _ = tk.scatter(V, T, .012, 13); df, fi = tk.cells(P, fr, 1); rr = np.random.default_rng(5).random(len(fr))[fi]
        c = mix(c, C(150, 100, 76), ss(.95, .35, df / (.35 + .55 * rr)) * .33 * (.35 + .65 * np.clip(cheek + nose + fore, 0, 1)) * (rr > .4))
        for mx, my, mz, r in ((-47, -92, 1664, .9), (38, -96, 1633, .7), (24, -118, 1712, .6), (-30, -40, 1540, 1.1)):
            dm = np.sqrt((x - mx) ** 2 + (z - mz) ** 2 + (.5 * (y - my)) ** 2) + .15 * b_sml; c = mix(c, C(86, 52, 40), ss(r, r * .5, dm) * .85); h += .12 * ss(r, 0, dm)
        lc = mix(np.tile(C(176, 116, 102), (n, 1)), C(154, 94, 84), ss(1611, 1606, z) * .35)
        lc = lc * (1 + .05 * fold + .03 * b_sml)[:, None]
        c = mix(c, lc, np.clip(lip + .12 * b_sml * lip * (1 - lip) * 4, 0, 1) * .78)
        inner = np.exp(-((z - 1608.9 - .004 * ax ** 1.5 * 0) / .75) ** 2) * ss(27, 24, ax) * (y < -95) * ss(-.25, .35, lip - .3)
        c = mix(c, C(70, 30, 28), np.clip(inner, 0, 1) * .75)
        inside = (R.uv[R.tid].mean(1)[:, 0] < .47) & (R.uv[R.tid].mean(1)[:, 0] > .29) & (R.uv[R.tid].mean(1)[:, 1] > .455) & ~eye & (R.uv[R.tid].mean(1)[:, 1] < .60)
        c[inside] = mix(c[inside], C(92, 38, 36), ss(0, 2.5, np.abs(z[inside] - 1609) * 0 + (y[inside] + 127) * .5) * .9)
        # inner lid edge: moist, pinkish; lash line darker
        rimz = np.zeros(n)
        for e in eyes:
            rr = np.linalg.norm(P - e.attr["c"], axis=1) * 1000 - e.attr["r"] * 1000
            rimz = np.maximum(rimz, ss(2.2, .2, rr) * (np.abs(P[:, 0] - e.attr["c"][0]) < .022))
        rimz *= ~eye
        c = mix(c, C(150, 84, 76), rimz * .55)
        # stubble and dark roots under the beard; darker scalp under the hair
        fo, _ = tk.scatter(V, T, .95, 14, weight=np.clip(beard_density(V) + .25 * (beard_density(V, 2.5)), 0, 1)); dh, _ = tk.cells(P, fo, 1)
        dot = ss(.20, .07, dh)
        edge = 1 - ss(.45, .9, beard); bw = beard * ss(-.35, .55, beard - .12 + edge * (.22 * noise(P, 3, 41) + .15 * noise(P, 1.2, 42)))
        strk = noise(P * [1, 1, .16], 1.15, 43); c = mix(c, C(33, 26, 24) * (1 + .22 * np.clip(strk, -1.5, 1.5))[:, None], np.clip(bw * (.66 + .16 * strk), 0, 1) ** 1.25); h += .05 * strk * bw; # single short hairs, thinning out towards the edges
        sq = np.array([1, 1, .085]); wf = np.clip(beard_density(V) + .0, 0, 1); ws = ss(-5, 9, hairline(V)) * (hairline(V) < 40)
        for k_, (w_, dn, col_) in enumerate(((wf, 1.5, C(30, 23, 21)), (wf, .9, C(58, 43, 35)), (ws, 1.3, C(30, 23, 21)))):
            fo, _ = tk.scatter(V, T, dn, 60 + k_, weight=w_); dh, _ = tk.cells((P * sq).astype(np.float32), fo * sq, 1); c = mix(c, col_, ss(.125, .055, dh[:, 0] if dh.ndim > 1 else dh) * .85)
        c = mix(c, C(30, 23, 21), scalp * .90)
        brow = brow_mask(P, V, T); c = mix(c, C(40, 29, 25), brow * .55)
        # ---- roughness
        oil = np.clip(.9 * nose + .5 * fore + .3 * cheek + .3 * lid, 0, 1)
        ro = .56 - .17 * oil + .035 * b_med + .03 * b_sml + .10 * pore + .05 * crease
        ro = mix(ro, .40 + .06 * fold, lip); ro = mix(ro, .68, np.clip(beard * .8 + scalp, 0, 1)); ro = mix(ro, .25, rimz)
        occ = AO * (1 - .18 * crease * .6 - .30 * pore) * (1 - .55 * np.clip(inner, 0, 1)) * (1 - .25 * rimz)
        # warm light transport in the creases: occlusion on skin is reddish, never grey
        c = c * (1 - (1 - np.clip(AO, 0, 1))[:, None] * np.array([.18, .34, .38], np.float32))
        # ---- eyes
        off = nv
        for e in eyes:
            m = (R.tid >= 0) & eye; q = np.linalg.norm(P - e.attr["c"], axis=1) < e.attr["r"] * 1.2; m &= q
            uvp = R.interp(np.concatenate([np.zeros((nv, 2))] + [x_.attr["uv"] for x_ in eyes]))[m]
            s = np.linalg.norm(uvp, axis=1); an = np.arctan2(uvp[:, 1], uvp[:, 0]); rm = s * e.attr["r"] * math.pi / 2 * 1000
            ring = np.stack([np.cos(an) * .012, np.sin(an) * .012, rm * .00035], 1)
            fib = noise(ring, .9, 51) * .6 + noise(ring, .45, 52) * .4
            sc = np.tile(C(216, 202, 192), (len(s), 1)); pe = P[m]
            vein = np.exp(-(np.abs(noise(pe, 3.2, 53)) / .10) ** 2) * ss(7.5, 13, rm) + .5 * np.exp(-(np.abs(noise(pe, 1.6, 54)) / .10) ** 2) * ss(8, 14, rm)
            sc = mix(sc, C(196, 120, 110), np.clip(vein * .38 + ss(10, 17, rm) * .30, 0, 1))
            ir = mix(np.tile(C(66, 42, 28), (len(s), 1)), C(122, 82, 50), np.clip(.5 + .38 * fib, 0, 1) * ss(1.6, 3.6, rm) * ss(6.2, 4.4, rm))
            ir = mix(ir, C(140, 98, 58), np.exp(-((rm - 2.7 - .35 * fib) / .55) ** 2) * .45)
            ir = mix(ir, C(24, 17, 14), ss(4.7, 6.1, rm) * .80); ir = mix(ir, C(6, 5, 5), ss(2.35, 2.1, rm + .08 * fib))
            ec = mix(sc, ir, ss(6.55, 5.60, rm + .03 * fib))
            # shade from the upper lid and the lashes
            up = pe[:, 2] - e.attr["c"][2]; ec = ec * (1 - .50 * ss(-.0005, .0050, up) - .16 * ss(-.0025, -.0060, up) - .18 * ss(9, 15, rm))[:, None]
            c[m] = ec; h[m] = 0; ro[m] = mix(np.full(len(s), .16), .05, ss(7, 6, rm)); occ[m] = 1 - .35 * ss(.001, .0055, up)
        return c, ro, np.clip(occ, 0, 1), h
    c, ro, occ, h = tk.in_slices(R_, texels); tk.save_set(outdir, name, R_, VV, c, ro, occ, h); return R_


BROW = [(11.5, 1695.5), (20, 1698.2), (30, 1700.6), (40, 1701.6), (49, 1699.2), (56, 1694.5)]


def brow_mask(P, V, T):
    x = np.abs(P[:, 0]) * 1000; z = P[:, 2] * 1000
    zc = np.interp(x, [b[0] for b in BROW], [b[1] for b in BROW]); w = np.interp(x, [9, 14, 30, 44, 56], [1.6, 5.0, 4.7, 3.3, .8])
    return ss(1.15, .45, np.abs(z - zc) / w) * ss(8.5, 13, x) * ss(57, 50, x) * (P[:, 1] < -.07)


# ------------------------------------------------------------------------------------------------ painting: hands
def finger_frames():
    """Rest pose frames of all finger bones: {(finger, side): (heads[3], axes[3], lengths[3], dorsal[3])}"""
    r = json.loads(str(np.load(BASE)["rest"])); out = {}
    for s in "LR":
        for f in "12345":
            b = [r[f"finger{f}-{k}.{s}"] for k in (1, 2, 3)]
            h = np.array([x[0] for x in b]); t = np.array([b[1][0], b[2][0], b[2][1]])
            a = unit(t - h); L = np.linalg.norm(t - h, axis=1)
            nd = np.array(b[2][2]) if f == "1" else -(a[2] - a[0] * (a[2] @ a[0]))
            d = np.array([unit(nd - x * (nd @ x)) for x in a])
            out[f, s] = (h, a, L, d)
    return out


NAIL = {"1": (.0160, .0070), "2": (.0122, .0055), "3": (.0127, .0057), "4": (.0122, .0054), "5": (.0102, .0044)}


def paint_hands(L, Rr, size=4096, outdir=TEX_DIR, name="Hands", ao=(None, None)):
    """L, Rr = (V, F, U, attrs) from hand_piece."""
    fr = finger_frames(); data = []
    for (V, F, U, at), s, a_ in ((L, "L", ao[0]), (Rr, "R", ao[1])):
        T, TU = triangulate(V, F, U); n = len(V); Vr = at["Vr"]; fw = at["fw"].reshape(n, 5, 3)
        j = json.loads(str(np.load(BASE)["rest"])); wr = np.array(j["wrist." + s][0])
        mc = np.array([j[f"finger{f}-1.{s}"][0] for f in "2345"])
        xh = unit(mc[1] - wr); zh = unit(np.cross(xh, mc[3] - mc[0])) * (1 if s == "L" else -1); yh = np.cross(zh, xh) * (1 if s == "L" else -1)
        H = np.stack([(Vr - wr) @ xh, (Vr - wr) @ yh, (Vr - wr) @ zh], 1)
        NR = vnormals(Vr, T)
        tot = fw.sum(2); best = tot.argmax(1); on = ss(.25, .75, tot.max(1))
        loc = np.zeros((n, 3)); dors = NR @ zh; Lp = np.zeros((n, 3)); tipc = np.zeros((n, 2))
        for i, f in enumerate("12345"):
            h, a, Le, d = fr[f, s]; m = best == i; w = fw[m, i] / np.maximum(fw[m, i].sum(1, keepdims=True), 1e-6)
            off = np.array([0, Le[0], Le[0] + Le[1]])
            ax = sum(w[:, k] * (off[k] + (Vr[m] - h[k]) @ a[k]) for k in range(3))
            la = sum(w[:, k] * ((Vr[m] - h[k]) @ np.cross(d[k], a[k])) for k in range(3))
            dd = sum(w[:, k] * ((Vr[m] - h[k]) @ d[k]) for k in range(3))
            loc[m] = np.stack([ax, la, dd], 1); Lp[m] = [Le[0], Le[0] + Le[1], Le.sum()]
            nd = sum(w[:, k] * (NR[m] @ d[k]) for k in range(3)); dors[m] = dors[m] * (1 - on[m]) + nd * on[m]
        data.append(dict(V=V, T=T, TU=TU, H=H, loc=loc, Lp=Lp, dors=dors, best=best, on=on, mc=np.stack([(mc - wr) @ xh, (mc - wr) @ yh], 1), ao=a_ if a_ is not None else ao_vertices(V, T, rays=64, dist=.05), side=s))
    nl = len(L[0]); cat = lambda k: np.concatenate([d[k] for d in data])
    V = cat("V"); T = np.concatenate([data[0]["T"], data[1]["T"] + nl]); UV = cat("TU")
    R = tk.Raster(UV, T, size); P = R.interp(V); n = len(P); right = R.tid >= len(data[0]["T"])
    print("   hand texels", n, "median mm/texel L/R", np.median(R.metric(V)[~right, 0]).round(3), np.median(R.metric(V)[right, 0]).round(3))
    Hh = R.interp(cat("H")) * 1000; on = R.interp(cat("on")); dors = R.interp(cat("dors")); AO = R.interp(cat("ao"))
    # finger coordinates per triangle owner (no blending between different fingers)
    bf = cat("best"); own = bf[T]; of = own[:, 0].copy(); m = own[:, 1] == own[:, 2]; of[m] = own[m, 1]; fi = of[R.tid]
    loc = R.interp(cat("loc")) * 1000; Lp = R.interp(cat("Lp")) * 1000
    same = (own == of[:, None]).all(1)[R.tid]; on = on * np.where(same, 1, .0)
    t, l, d = loc.T; dorsal = ss(-.15, .45, dors); palmar = 1 - dorsal; thumb = fi == 0
    b_big, b_med, b_sml = fbm(P, 22, 3, seed=61), fbm(P, 6, 3, seed=62), fbm(P, 1.3, 3, seed=63)
    # ---- skin plates: elongated across the fingers
    pts, _ = tk.scatter(V, T, 1.25, 64); dc, _ = tk.cells(P, pts); crease = np.exp(-((dc[:, 1] - dc[:, 0]) / .16) ** 2)
    pts, _ = tk.scatter(V, T, .16, 65); dc2, _ = tk.cells(P, pts); crease2 = np.exp(-((dc2[:, 1] - dc2[:, 0]) / .28) ** 2)
    h = -.038 * crease * (.4 + .6 * dorsal) - .045 * crease2 * dorsal + .05 * b_med + .012 * b_sml + .05 * b_big
    fold = np.zeros(n)                                   # 0..1 depth of the joint folds
    wv = .55 * noise(P, 7, 66) + .25 * noise(P, 2.2, 67)
    w1, w2 = Lp[:, 0], Lp[:, 1]
    def line(pos, sig, amp, curve=0.0): return amp * np.exp(-((t - pos - curve * l * l + wv) / sig) ** 2)
    jd = np.zeros(n)
    for c0, sc in ((w1, 1.0), (w2, .62)):
        sel = on * np.where(thumb & (sc == 1.0), .75, 1.0)
        for k in (-4.6, -2.9, -1.4, 0, 1.5, 3.1, 4.9):
            fold = np.maximum(fold, sel * dorsal * line(c0 + k * sc * (1.15 if not sc < 1 else 1.25), .36, math.exp(-(k / 4.2) ** 2), .018 * np.sign(k)) * ss(7.5 * (.8 + .2 * sc), 4.5, np.abs(l)))
        for k, a in ((-.7, .9), (1.3, .45)):
            fold = np.maximum(fold, sel * palmar * line(c0 + k, .42, a))
        jd = np.maximum(jd, sel * dorsal * np.exp(-((t - c0) / 5.5) ** 2))
    fold = np.maximum(fold, on * palmar * (~thumb) * line(w1 * .45, .5, .9))
    jm = np.zeros(n)                                     # big knuckles at the back of the hand
    for s_ in (0, 1):
        msk = right == bool(s_)
        for q in data[s_]["mc"] * 1000:
            g = np.exp(-((Hh[:, 0] - q[0] + 2) ** 2 + (Hh[:, 1] - q[1]) ** 2) / 7.5 ** 2) * dorsal * msk; jm = np.maximum(jm, g)
            # extensor tendons run from the wrist to the knuckles
            u = np.clip(Hh[:, 0] / q[0], 0, 1); yy = q[1] * (.25 + .75 * u)
            h += .42 * np.exp(-((Hh[:, 1] - yy) / 1.7) ** 2) * ss(12, 30, Hh[:, 0]) * ss(q[0] - 1, q[0] - 10, Hh[:, 0]) * ss(.5, .9, dors) * (1 - on) * msk
        # palm lines
        X, Y = Hh[:, 0] + 1.3 * noise(P, 26, 75) + .25 * noise(P, 5, 76), Hh[:, 1]
        for fn, a in ((lambda Y: 62 + .012 * (Y + 20) ** 2 * .9, .8), (lambda Y: 44 - .55 * Y, .8), (lambda Y: 50 - .032 * (Y - 2) ** 2 * (Y > -40), .9)):
            fold = np.maximum(fold, msk * (1 - on) * palmar * a * .7 * np.exp(-((X - fn(Y)) / .75) ** 2) * ss(16, 28, X) * ss(88, 78, X))
    h -= .26 * fold + .05 * crease2 * np.clip(jd + jm, 0, 1)
    vein = np.exp(-(noise(P * [1, .55, 1], 24, 71) / .13) ** 2) * dorsal * (1 - on) * ss(18, 30, Hh[:, 0]) * ss(78, 62, Hh[:, 0]) * ss(.6, .9, dors)
    h += .22 * ndimage_soft(vein)
    # ---- finger prints on the pads (ridges about 0.5 mm apart, loops around the centre of the pad)
    L3 = Lp[:, 2] - w2; s3 = (t - w2)
    pad = on * ss(.05, -.5, dors) * ss(-2, 3, s3)
    rr = np.sqrt((l * 1.15) ** 2 + ((s3 - L3 * .52) * .8) ** 2) + .9 * noise(P, 9, 72)
    h += .022 * np.sin(2 * np.pi * rr / .52) * pad
    # ---- nails
    nL = np.array([NAIL[f][0] for f in "12345"])[fi] * 1000; nW = np.array([NAIL[f][1] for f in "12345"])[fi] * 1000
    u = (s3 - (L3 - nL - .6)) / nL; v = l / nW                       # u: 0 cuticle .. 1 free edge
    e = np.where(u < .5, (np.abs((u - .5) / .5) ** 2.6 + np.abs(v) ** 2.6) ** (1 / 2.6), (np.abs((u - .5) / .56) ** 4 + np.abs(v) ** 4) ** .25)
    sd = (1 - e) * nW                                              # signed distance to the rim, mm
    nail = ss(-.06, .10, sd) * on * (dors > .05); rim = np.exp(-((sd + .18) / .28) ** 2) * on * (dors > .0)
    h = h * (1 - nail) + nail * (.05 + .010 * np.sin(l * 9 + noise(P, 3, 73)) - .0035 * l * l)
    h -= .30 * rim * (u < .93); h += .16 * np.exp(-((sd + .95) / .55) ** 2) * on * (dors > .05) * (u < .75)
    # ---- colour
    c = np.tile(C(205, 158, 132), (n, 1))
    c = mix(c, C(214, 158, 138), palmar * .55)
    c = c * (1 + (.010 * b_big + .012 * b_med + .014 * b_sml)[:, None] * np.array([.6, 1., 1.2], np.float32))
    c = mix(c, C(190, 116, 98), np.clip(.50 * jd + .42 * jm + .35 * on * ss(4, 16, s3) + .10 * np.maximum(b_big, 0), 0, 1) * .75)
    c = mix(c, C(168, 92, 78), np.clip(fold, 0, 1) * .42); c = c * (1 - .05 * crease - .05 * crease2 * dorsal)[:, None]
    c = mix(c, C(160, 142, 138), np.clip(vein, 0, 1) * .20)
    fl = ss(.3, 1.2, noise(P, 2.6, 74)) * dorsal; c = mix(c, C(178, 128, 104), fl * .18)
    nc = mix(np.tile(C(208, 156, 139), (n, 1)), C(222, 182, 166), ss(.10, .0, e - .98) * 0 + np.exp(-((u - .04) ** 2 / .10 ** 2 + (v / .55) ** 2)) * .8)
    nc = mix(nc, C(224, 206, 184), ss(.925, .955, u + .035 * np.cos(v * 2)) * .7); nc = nc * (1 + .02 * np.sin(l * 9))[:, None]
    c = mix(c, nc, nail); c = mix(c, C(150, 84, 72), np.clip(rim * (1 - nail), 0, 1) * .55); c = mix(c, C(222, 176, 156), np.exp(-((sd + .55) / .3) ** 2) * on * (dors > .05) * (u < .5) * .35)
    ro = .55 + .05 * b_med + .03 * b_sml + .06 * crease - .05 * palmar - .06 * np.clip(jd + jm, 0, 1) + .08 * fold
    ro = mix(ro, .36 + .04 * b_med, nail)
    occ = AO * (1 - .35 * np.clip(fold, 0, 1)) * (1 - .10 * crease) * (1 - .35 * rim * (1 - nail))
    c = c * (1 - (1 - np.clip(AO, 0, 1))[:, None] * np.array([.18, .36, .42], np.float32))
    tk.save_set(outdir, name, R, V, c, np.clip(ro, .05, 1), np.clip(occ, 0, 1), h)
    return R


def ndimage_soft(x):
    return x


# ------------------------------------------------------------------------------------------------ hair
ATLAS = {"hair": (8, .40, 1.0), "beard": (12, .19, .385), "brow": (12, .085, .18), "lash": (1, .005, .07)}


def paint_hair(size=2048, outdir=TEX_DIR, name="Hair"):
    """Strand atlas: colour + alpha, normal and roughness. Strands are drawn one by one, back to front."""
    rng = np.random.default_rng(21)
    col = np.tile(np.array([20, 16, 15], np.float32) / 255, (size, size, 1)); al = np.zeros((size, size), np.float32); hg = np.zeros((size, size), np.float32); ro = np.full((size, size), .6, np.float32)
    def strand(x0, x1, y0, y1, cx, wob, w0, taper, shade, tone, rootfade):
        """x in px as function of t (0 root .. 1 tip), y0 root row, y1 tip row."""
        ys = np.arange(int(y0), int(y1)); t = np.clip((ys - y0) / max(y1 - y0, 1), 0, 1)
        x = x0 + (x1 - x0) * t ** cx + wob[0] * np.sin(t * wob[1] + wob[2]) * t
        w = w0 * np.clip((1 - t ** taper), .0, 1) * np.clip(.25 + t * 5, 0, 1); k = int(w0 + 2)
        for o in range(-k, k + 1):
            xi = np.floor(x).astype(int) + o; d = np.abs(xi + .5 - x) / np.maximum(w, 1e-3)
            a = np.clip((1 - d) * np.maximum(w, .3) + .5, 0, 1) * (w > .18); m = (a > 0) & (xi >= 0) & (xi < size)
            yy, xx, aa = ys[m], xi[m], a[m]; prof = np.sqrt(np.clip(1 - d[m] ** 2, 0, 1)); sh = (shade * (.62 + .38 * np.clip(t[m] * 2.2, 0, 1)) * (.72 + .28 * prof))[:, None]
            c = tone[None] * sh
            col[yy, xx] = col[yy, xx] * (1 - aa[:, None]) + c * aa[:, None]; al[yy, xx] = np.maximum(al[yy, xx], aa)
            hg[yy, xx] = hg[yy, xx] * (1 - aa) + (prof * w0 * .55 + shade * 2.0) * aa; ro[yy, xx] = ro[yy, xx] * (1 - aa) + (.40 + .16 * (1 - shade)) * aa
    black, brown = np.array([36, 29, 26]) / 255, np.array([88, 66, 52]) / 255
    for kind, (nc, v0, v1) in ATLAS.items():
        y0, y1 = (1 - v1) * size, (1 - v0) * size; W = size / nc; H = y1 - y0
        for k in range(nc):
            c = (k + .5) * W
            if kind == "hair":
                n, w0, spread = (150, 2.5, .40) if k < 5 else (64, 2.3, .42)
                for i in range(n):
                    u = rng.uniform(-1, 1); u = np.sign(u) * abs(u) ** .9; e = rng.uniform(.55, 1.0) * (1 - .30 * abs(u) ** 2)
                    strand(c + u * W * spread, c + (u * (.55 if k % 2 else .85) + rng.normal(0, .10)) * W * spread, y0 + H * (.02 + .30 * rng.random() ** 1.6 + .10 * abs(u) ** 3), y0 + H * e, rng.uniform(1, 1.6), (rng.uniform(0, 9), rng.uniform(2, 6), rng.uniform(0, 6)), w0 * rng.uniform(.7, 1.2), 5,
                           .55 + .6 * i / n * rng.uniform(.6, 1), black + (brown - black) * rng.uniform(0, 1) ** 2, 1)
            elif kind == "beard":
                n = 46 if k < 5 else 24 if k < 9 else 9
                for i in range(n):
                    u = rng.uniform(-1, 1); e = rng.uniform(.45, 1.0) * (1 - .25 * u * u)
                    strand(c + u * W * .36, c + (u * .8 + rng.normal(0, .22)) * W * .44, y0 + H * .42 * rng.random() ** 1.3, y0 + H * e, rng.uniform(1, 2), (rng.uniform(0, 7), rng.uniform(1, 4), rng.uniform(0, 6)), rng.uniform(2.0, 3.1), 3,
                           .5 + .6 * i / n, black + (brown - black) * rng.uniform(0, .8) ** 2, 1)
            elif kind == "brow":
                for i in range(15):
                    u = rng.uniform(-1, 1); strand(c + u * W * .33, c + (u * .7 + rng.normal(0, .2)) * W * .4, y0 + H * .5 * rng.random(), y0 + H * rng.uniform(.62, 1), 1.5, (4, 2, rng.uniform(0, 6)), rng.uniform(2.2, 3.0), 2.2, .6 + .3 * rng.random(), (black + brown) / 2, 1)
            else:
                n = 84
                for i in range(n):
                    u = (i + .5) / n; x0 = (u + rng.normal(0, .002)) * size; cl = np.round(u * 30) / 30 * size
                    strand(x0, x0 + (cl - x0) * .5 + (u - .45) * 60 + rng.normal(0, 5), y0 + 1, y0 + H * rng.uniform(.62, 1) * (.55 + .45 * np.sin(np.pi * (u * .8 + .18))), 1.6, (0, 1, 0), rng.uniform(3.2, 4.4), 2.0, .30, black, 1)
    from scipy import ndimage as ni
    # colour bleeds under the transparent texels so mipmaps get no halo
    d, i = ni.distance_transform_edt(al < .5, return_indices=True); col = np.where((al < .5)[..., None], col[i[0], i[1]], col)
    gx = np.gradient(hg, axis=1); gy = np.gradient(hg, axis=0); nr = np.stack([-gx * .55, gy * .25, np.ones_like(gx)], -1); nr /= np.linalg.norm(nr, axis=-1, keepdims=True); nr[al < .1] = [0, 0, 1]
    tk.save(os.path.join(outdir, name + "_color.png"), np.dstack([col, al])); tk.save(os.path.join(outdir, name + "_normal.jpg"), nr * .5 + .5, 95)
    tk.save(os.path.join(outdir, name + "_orm.jpg"), np.dstack([np.ones_like(ro), ro, np.zeros_like(ro)]), 92)


def _poisson(P, w, r, rng):
    """Greedy thinning of random surface points to a minimum distance (r = per point, metres)."""
    from scipy.spatial import cKDTree
    o = rng.permutation(len(P)); P = P[o]; r = r[o]; t = cKDTree(P); keep = np.ones(len(P), bool)
    for i in range(len(P)):
        if keep[i]:
            for j in t.query_ball_point(P[i], r[i]):
                if j > i: keep[j] = False
    return o[keep]


class Cards:
    def __init__(self, V, T, hw):
        from mathutils.bvhtree import BVHTree
        self.sV, self.sT, self.hw = V, T, hw; self.N = vnormals(V, T)
        self.bvh = BVHTree.FromPolygons([tuple(v) for v in V], [tuple(map(int, t)) for t in T])
        self.V, self.T, self.UV, self.Nm, self.W = [], [], [], [], []

    def roots(self, dens_mm2, seed, weight, r):
        """Random points on the skin with their interpolated normal and weights; weight, r are functions of position."""
        rng = np.random.default_rng(seed); p, t = tk.scatter(self.sV, self.sT, dens_mm2, seed)
        k = rng.random(len(p)) < np.clip(weight(p), 0, 1); p, t = p[k], t[k]
        # only the outside: ears and mouth cavity are excluded by the weight function
        q = _poisson(p, None, r(p), rng); p, t = p[q], t[q]
        vi = self.sT[t]; d = np.linalg.norm(self.sV[vi] - p[:, None], axis=2); w = 1 / np.maximum(d, 1e-5); w /= w.sum(1, keepdims=True)
        return p, unit((self.N[vi] * w[..., None]).sum(1)), (self.hw[vi] * w[..., None]).sum(1)

    def grow(self, p, n, d, length, segs, droop, floor, curl=None):
        """Path of a strand that starts along d and is kept `floor(s)` above the skin."""
        from mathutils import Vector
        pts = [p - n * .0006]; d = unit(d); st = length / segs; nn = n
        nrm = [n]
        for i in range(segs):
            d = unit(d + droop / segs + (curl / segs if curl is not None else 0))
            q = pts[-1] + d * st
            loc, no, _, dist = self.bvh.find_nearest(Vector(q), .06)
            if loc is not None:
                no = np.array(no); h = (q - np.array(loc)) @ no; f = floor((i + 1) / segs)
                if h < f: q = q + no * (f - h); d = unit(q - pts[-1]); q = pts[-1] + d * st
                nn = no
            pts.append(q); nrm.append(nn)
        return np.array(pts), np.array(nrm)

    def ribbon(self, pts, nrm, width, kind, col, hw, roll=0.0, taper=.85, flat=.65, vr=(0, 1)):
        nc, v0, v1 = ATLAS[kind]; m = len(pts); o = sum(len(v) for v in self.V)
        t = unit(np.gradient(pts, axis=0)); sd = unit(np.cross(t, nrm)); cn = unit(np.cross(sd, t))
        if roll: sd = unit(sd * math.cos(roll) + cn * math.sin(roll)); cn = unit(np.cross(sd, t))
        s = np.linspace(0, 1, m); w = width * .5 * (1 - (1 - taper) * s)
        A, B = pts - sd * w[:, None], pts + sd * w[:, None]
        self.V.append(np.stack([A, B], 1).reshape(-1, 3))
        nx = unit(cn * (1 - flat) + nrm * flat)
        self.Nm.append(np.stack([unit(nx - sd * .35), unit(nx + sd * .35)], 1).reshape(-1, 3))
        u0, u1 = (col + .05) / nc, (col + .95) / nc; v = v1 - (v1 - v0) * (vr[0] + (vr[1] - vr[0]) * s)
        uv = np.stack([np.stack([np.full(m, u0), v], 1), np.stack([np.full(m, u1), v], 1)], 1).reshape(-1, 2)
        T = []
        for i in range(m - 1): a = 2 * i; T += [(a, a + 1, a + 3), (a, a + 3, a + 2)]
        T = np.array(T); self.T.append(T + o); self.UV.append(uv[T]); self.W.append(np.repeat(hw[None], 2 * m, 0))

    def piece(self, name):
        W = np.concatenate(self.W); W /= W.sum(1, keepdims=True)
        p = Piece(np.concatenate(self.V), np.concatenate(self.T), np.concatenate(self.UV), {"Head": W[:, 0], "Neck": W[:, 1], "Chest": W[:, 2]}, "Hair", name)
        p.attr["normals"] = np.concatenate(self.Nm); return p


CROWN = np.array([0.012, 0.040, 1.782])


def hair_cards(V, T, hw):
    K = Cards(V, T, hw); rng = np.random.default_rng(4)
    notear = lambda p: ~((p[:, 1] > -.045) & (p[:, 1] < .010) & (p[:, 2] > 1.628) & (p[:, 2] < 1.698) & (np.abs(p[:, 0]) > .0755))
    hl = lambda p: hairline(p)
    top = lambda p: ss(1.728, 1.757, p[:, 2] - .25 * np.clip(p[:, 1], 0, .1))          # 1 = long hair on top, 0 = short sides
    def flow(p, n):
        """Direction on the skin: away from the crown, the fringe swept up and to his left."""
        a = p - CROWN; a = a - n * (a @ n); a = unit(a) if np.linalg.norm(a) > .004 else np.array([.3, -1, 0])
        tp = float(top(p[None])[0]); back = float(ss(.0, .05, p[1]))
        sweep = np.array([.62, -.55, .10]); sweep = unit(sweep - n * (sweep @ n))
        side = np.array([0, .55, -1.0]); side = unit(side - n * (side @ n))             # sides combed back and down
        down = np.array([0, .1, -1.0]); down = unit(down - n * (down @ n))
        d = a * (.35 + .65 * back) * tp + sweep * .75 * tp * (1 - back) + (side * (1 - back) + down * back) * (1 - tp) * 1.2
        return unit(d)
    # ---- sides and back: short layered cards, flat on the head, shorter towards the edge
    p, n, w = K.roots(.05, 1, lambda p: (hl(p) > .5) * notear(p) * (top(p) < .9), lambda p: np.interp(hl(p), [0, 20, 60], [.0042, .0062, .0075]))
    for P_, N_, W_ in zip(p, n, w):
        e = float(hl(P_[None])[0]); tp = float(top(P_[None])[0])
        L = np.interp(e, [0, 10, 30, 70], [.008, .012, .018, .026]) * rng.uniform(.85, 1.15) * (1 + .5 * tp)
        d = flow(P_, N_) + rng.normal(0, .16, 3); d = d - N_ * (d @ N_)
        lift = np.interp(e, [0, 15, 60], [.14, .24, .34]) * rng.uniform(.7, 1.3)
        pts, nr = K.grow(P_, N_, unit(d) + N_ * lift, L, 3, np.array([0, 0, -.25]) - N_ * .25, lambda s, a=rng.uniform(.0006, .0016), b=np.interp(e, [0, 40], [.0006, .0032]) * rng.uniform(.6, 1.2): a + b * s)
        K.ribbon(pts, nr, rng.uniform(.0095, .0125), "hair", rng.integers(0, 5) if e > 16 else rng.integers(5, 8), W_, rng.normal(0, .18), .8, .7, (rng.uniform(.0, .22), 1.0))
    # ---- top, lower layer: dense, moderate lift, closes the gaps
    p, n, w = K.roots(.05, 2, lambda p: (hl(p) > 1) * notear(p) * (top(p) > .25), lambda p: np.full(len(p), .0078))
    for P_, N_, W_ in zip(p, n, w):
        tp = float(top(P_[None])[0]); fr = float(ss(-.075, -.11, P_[1]))
        d = flow(P_, N_) + rng.normal(0, .20, 3); L = np.interp(tp, [0, 1], [.024, .040]) * rng.uniform(.85, 1.2)
        pts, nr = K.grow(P_, N_, unit(d) + N_ * (.45 + .55 * fr) * rng.uniform(.7, 1.3), L, 4, -N_ * .9 + [0, 0, -.25], lambda s, h=.003 + .005 * tp: h * min(1, s * 2.5))
        K.ribbon(pts, nr, rng.uniform(.012, .016), "hair", rng.integers(0, 5), W_, rng.normal(0, .22), .8, .6)
    # ---- top, upper layer: longer locks with volume, fringe stands up and falls to his left
    p, n, w = K.roots(.05, 3, lambda p: (hl(p) > 2.0) * notear(p) * (top(p) > .45), lambda p: np.full(len(p), .0092))
    for P_, N_, W_ in zip(p, n, w):
        fr = float(ss(-.060, -.108, P_[1])); bk = float(ss(.0, .05, P_[1]))
        d = flow(P_, N_) + rng.normal(0, .26, 3)
        L = (.046 + .012 * fr - .012 * bk) * rng.uniform(.8, 1.2)
        side = np.array([.55, .35, .0]) * fr
        pts, nr = K.grow(P_, N_, unit(d) + N_ * (.75 + 1.05 * fr) * rng.uniform(.75, 1.25) + side, L, 6, -N_ * (1.35 - .25 * fr) + np.array([.55 * fr, .25 * fr, -.35]) + rng.normal(0, .25, 3),
                         lambda s, h=rng.uniform(.006, .0115): h * min(1, s * 2.2))
        K.ribbon(pts, nr, rng.uniform(.010, .016), "hair", rng.integers(0, 8), W_, rng.normal(0, .35), .7, .5)
    nh = sum(len(t) for t in K.T)
    # ---- beard
    bd = lambda p: beard_density(p)
    lipz = lambda p: lip_mask(p, 1.2)
    p, n, w = K.roots(.5, 5, lambda p: np.clip((bd(p) - .04) * 1.9, 0, 1) ** .7 * (p[:, 1] < .0) * notear(p) * (lipz(p) < .3), lambda p: np.where((p[:, 2] > 1.606) & (p[:, 1] < -.095), .0021, np.where(bd(p) > .75, .0034, .0027)))
    for P_, N_, W_ in zip(p, n, w):
        b = float(bd(P_[None])[0]); x, y, z = P_ * 1000; ax = abs(x); sg = np.sign(x) if ax > 1 else rng.choice([-1, 1])
        mous = z > 1606 and ax < 34 and y < -95
        chin = float(ss(1603, 1585, z) * ss(-85, -108, y))
        if mous: d = np.array([sg * (.55 + 1.0 * ss(3, 20, ax)), -.15, -1.0]); L = .0085 if z > 1622 else .0055
        else:
            d = np.array([sg * .10 * (1 - chin) - x * .004 * chin, .30 * (1 - chin) - .15 * chin, -1.0]); L = np.interp(z, [1550, 1565, 1600, 1640, 1680], [.008, .012, .0115, .009, .006]) + .005 * chin
        if N_[2] < -.5: d = d + np.array([0, -.55, 0])          # underside of the jaw grows forward / down
        L *= (.50 + .50 * b) * rng.uniform(.8, 1.15); d = d - N_ * (d @ N_); d = unit(d + rng.normal(0, .18, 3))
        lift = (.34 if not mous else .30) * rng.uniform(.6, 1.4) + .2 * chin
        pts, nr = K.grow(P_, N_, d + N_ * lift, L, 2, -N_ * .35 + np.array([0, 0, -.2]), lambda s: .0006 + .0016 * s)
        wd = rng.uniform(.0052, .0072) if not mous else rng.uniform(.0036, .0050); q = b * rng.uniform(.75, 1.2)
        K.ribbon(pts, nr, wd, "beard", rng.integers(0, 5) if q > .86 and not mous else rng.integers(5, 9) if q > .50 else rng.integers(9, 12), W_, rng.normal(0, .30), .9, .7)
    nb = sum(len(t) for t in K.T) - nh
    # ---- eyebrows
    bw = lambda p: brow_mask(p, None, None)
    p, n, w = K.roots(1.2, 6, lambda p: bw(p) > .35, lambda p: np.full(len(p), .0021))
    for P_, N_, W_ in zip(p, n, w):
        x = abs(P_[0]) * 1000; sg = np.sign(P_[0]); k = ss(12, 24, x); o = ss(40, 52, x); zc = np.interp(x, [b[0] for b in BROW], [b[1] for b in BROW]); up = (zc - P_[2] * 1000) / 4
        d = np.array([sg * (.25 + .9 * k), 0, .9 * (1 - k) + .35 * up + .12 - .5 * o]); d = d - N_ * (d @ N_)
        pts, nr = K.grow(P_, N_, unit(d + rng.normal(0, .12, 3)) + N_ * .16, rng.uniform(.0065, .0085) * (1 - .25 * o), 2, -N_ * .3, lambda s: .0004 + .0005 * s)
        K.ribbon(pts, nr, .0042, "brow", rng.integers(0, 12), W_, 0, .9, .85)
    # ---- lashes: strips of the base mesh
    d = load_base(); V0 = d["V"].astype(float); G = d["G"]
    nc, v0, v1 = ATLAS["lash"]
    for s in "lr":
        ids = np.unique(d["F"][G == f"helper-{s}-eye"]); c = (V0[ids].max(0) + V0[ids].min(0)) / 2; sx = 1 if s == "l" else -1
        for part in (1, 2):
            v = V0[np.unique(d["F"][G == f"helper-{s}-eyelashes-{part}"])] - c; r = np.linalg.norm(v, axis=1); upr = part == 2
            # root line on the lid: the innermost vertices along the strip, smoothed
            xs = np.linspace(v[:, 0].min(), v[:, 0].max(), 13); k = np.clip(np.digitize(v[:, 0], xs) - 1, 0, 11)
            b_ = np.array([v[k == j][np.argmin(r[k == j])] for j in range(12) if (k == j).any()])
            X = np.linspace(b_[:, 0].min(), b_[:, 0].max(), 17); Y_, Z_ = np.polyval(np.polyfit(b_[:, 0], b_[:, 1], 4), X), np.polyval(np.polyfit(b_[:, 0], b_[:, 2], 4), X)
            B = np.stack([X, Y_, Z_], 1) + c; B -= unit(B - c) * .0006
            u = np.linspace(0, 1, 17); u = u if sx > 0 else 1 - u
            o_ = unit((B - c) * [1, 1, .3]); L = (.0082 if upr else .0040) * (.55 + .45 * np.sin(np.pi * (u * .8 + .15)))[:, None]
            out_ = np.stack([sx * (u - .35) * .9, 0 * u, 0 * u], 1)
            M_ = B + unit(o_ + out_ * .5 + [0, 0, -.10 if upr else -.35]) * L * .5; E_ = M_ + unit(o_ * .8 + out_ * .7 + [0, 0, .75 if upr else -.55]) * L * .5
            n = len(X); vv = np.concatenate([B, M_, E_]); uv = np.concatenate([np.stack([.01 + .98 * u, np.full(n, v1 - (v1 - v0) * q)], 1) for q in (.02, .5, .98)])
            TT = np.array([t for r_ in (0, n) for j in range(n - 1) for t in ((r_ + j, r_ + j + 1, r_ + j + 1 + n), (r_ + j, r_ + j + 1 + n, r_ + j + n))]); o = sum(len(x) for x in K.V)
            K.V.append(vv); K.T.append(TT + o); K.UV.append(uv[TT]); K.Nm.append(np.tile(unit([0, -1, .6 if upr else .2]), (len(vv), 1))); K.W.append(np.tile([1., 0, 0], (len(vv), 1)))
    print("   cards: hair %d, beard %d, rest %d tris" % (nh, nb, sum(len(t) for t in K.T) - nh - nb))
    return K.piece("hair")


if __name__ == "__main__" and "--base" in sys.argv:
    make_base()
