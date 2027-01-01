"""Hoodie guy, part 2: clothes.  Patterns are grown from the body, get real folds from Blender's cloth solver
(cached in textures_hoodie/garments.npz; delete it or run `python3 outfit_hoodie.py --sim` to redo it), then get seams, ribs,
pocket, hood, drawstrings, shoes and hand-painted numpy textures."""
import os, sys, math, json
import bpy  # first: provides mathutils
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import character_hoodie as ch
import texkit_hoodie as tk
from character_hoodie import Piece, catmull, compact, triangulate, vnormals, unit, load_base, C, TEX_DIR
from texkit_hoodie import ss, mix, noise, fbm

CACHE = os.path.join(TEX_DIR, "garments.npz")
HEM_Z, HEM_TOP = 0.898, 0.958
CUFF_X, CUFF_IN = 0.694, 0.632
ANKLE_Z, ANKLE_TOP = 0.088, 0.135


def rig_weights():
    """Body vertex weights on the game rig, from the (CC0) MakeHuman weights."""
    wt = json.load(open(os.path.join(ch.MH_DIR, "rigs", "default_weights.mhw")))["weights"]
    n = len(load_base()["V"]); W = {}
    def add(b, k, f):
        a = W.setdefault(b, np.zeros(n))
        for i, w in wt.get(k, []):
            if i < n: a[i] += w * f
    for k in wt:
        s = k[-2:] if k[-2:] in (".L", ".R") else ""; b = k[:-2] if s else k
        if b.startswith(("finger", "metacarpal", "wrist")): add("Hand" + s, k, 1)
        elif b.startswith("lowerarm"): add("LowerArm" + s, k, 1)
        elif b.startswith("upperarm"): add("UpperArm" + s, k, 1)
        elif b in ("clavicle", "shoulder01"): add("Shoulder" + s, k, 1)
        elif b.startswith("upperleg"): add("UpperLeg" + s, k, 1)
        elif b.startswith("lowerleg"): add("LowerLeg" + s, k, 1)
        elif b == "foot": add("Foot" + s, k, 1)
        elif b.startswith("toe"): add("Toes" + s, k, 1)
        elif b in ("root", "pelvis", "spine05"): add("Hips", k, 1)
        elif b == "spine04": add("Hips", k, .5); add("Spine", k, .5)
        elif b == "spine03": add("Spine", k, 1)
        elif b == "spine02": add("Spine", k, .35); add("Chest", k, .65)
        elif b in ("spine01", "breast"): add("Chest", k, 1)
        elif b == "neck01": add("Chest", k, .3); add("Neck", k, .7)
        elif b in ("neck02", "neck03"): add("Neck", k, .6); add("Head", k, .4)
        else: add("Head", k, 1)
    t = sum(W.values()); return {k: v / np.maximum(t, 1e-9) for k, v in W.items()}


def adjacency(n, F):
    from scipy.sparse import coo_matrix, diags
    e = np.concatenate([F[:, [i, (i + 1) % F.shape[1]]] for i in range(F.shape[1])]); e = np.concatenate([e, e[:, ::-1]])
    e = e[e[:, 0] != e[:, 1]]
    A = coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), (n, n)).tocsr(); A.data[:] = 1
    return diags(1 / np.maximum(np.asarray(A.sum(1)).ravel(), 1)) @ A


def relax(X, A, it, lam=.5, keep=None):
    for _ in range(it):
        Y = X + lam * (A @ X - X)
        X = Y if keep is None else np.where(keep[:, None], X, Y)
    return X


def boundary_loops(F):
    E = np.stack([F, np.roll(F, -1, 1)], -1).reshape(-1, 2); u, c = np.unique(np.sort(E, 1), axis=0, return_counts=True); be = u[c == 1]
    nb = {}
    for a, b in be: nb.setdefault(a, []).append(b); nb.setdefault(b, []).append(a)
    seen = set(); out = []
    for s in nb:
        if s in seen: continue
        loop = [s]; seen.add(s); cur = s
        while True:
            nx = [x for x in nb[cur] if x not in seen]
            if not nx: break
            cur = nx[0]; seen.add(cur); loop.append(cur)
        out.append(np.array(loop))
    return out


# ------------------------------------------------------------------------------------------------ patterns
def body_faces():
    d = load_base(); V, F, G = d["V"].astype(float), d["F"], d["G"]; b = G == "body"
    return V, F[b], V[F[b]].mean(1), d["headw"]


def hoodie_pattern():
    V, F, c, hw = body_faces(); fh = hw[F].mean(1)
    sel = (c[:, 2] > HEM_Z + .004) & (np.abs(c[:, 0]) < CUFF_X - .004) & ~((np.abs(c[:, 0]) < .088) & (c[:, 2] > 1.488)) & (fh[:, 0] + fh[:, 1] < .9) & ((c[:, 2] < 1.55))
    X, f, at = compact(V, F[sel], {"id": np.arange(len(V)).astype(float)})
    return X, f, at["id"].astype(int)


def cloth_sim(name, X, F, pin, body, frames=45, grow=.06, bend=1.5, tension=12, gravity=.5, selfcol=False, thick=.004, goal=None, mass=.35, log=True):
    """Settles the garment over the body. pin: 0..1 per vertex."""
    import bpy
    bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene; sc.gravity = (0, 0, -9.81 * gravity)
    def mk(nm, V, Fc):
        me = bpy.data.meshes.new(nm); me.from_pydata([tuple(v) for v in V], [], [tuple(dict.fromkeys(map(int, f))) for f in Fc]); o = bpy.data.objects.new(nm, me); sc.collection.objects.link(o); return o
    for V_, F_ in body:
        o = mk("body", V_, F_); m = o.modifiers.new("c", "COLLISION"); o.collision.thickness_outer = thick; o.collision.thickness_inner = .03; o.collision.cloth_friction = 12; o.collision.use_normal = True if hasattr(o.collision, "use_normal") else None
    o = mk(name, X, F); g = o.vertex_groups.new(name="pin")
    for i in np.where(pin > 0)[0]: g.add([int(i)], float(pin[i]), "REPLACE")
    m = o.modifiers.new("cloth", "CLOTH"); s = m.settings; s.quality = 7; s.mass = mass; s.tension_stiffness = tension; s.compression_stiffness = tension; s.shear_stiffness = 6; s.bending_stiffness = bend; s.air_damping = 2
    s.tension_damping = s.compression_damping = s.shear_damping = 12; s.bending_damping = 1
    s.vertex_group_mass = "pin"; s.pin_stiffness = 1; s.shrink_min = -grow
    m.collision_settings.use_collision = True; m.collision_settings.collision_quality = 3; m.collision_settings.distance_min = thick; m.collision_settings.use_self_collision = selfcol; m.collision_settings.self_distance_min = .004
    m.point_cache.frame_end = frames
    for fr in range(1, frames + 1): sc.frame_set(fr)
    ev = o.evaluated_get(bpy.context.evaluated_depsgraph_get()); R = np.empty(len(X) * 3, np.float32); ev.data.vertices.foreach_get("co", R)
    return R.reshape(-1, 3).astype(float)


def push_out(X, N, bV, bT, d, it=1):
    """Keep at least d metres between the garment and the body surface."""
    from mathutils.bvhtree import BVHTree
    from mathutils import Vector
    b = BVHTree.FromPolygons([tuple(v) for v in bV], [tuple(map(int, t)) for t in bT]); X = X.copy(); d = np.broadcast_to(d, len(X))
    for i in range(len(X)):
        for _ in range(it):
            l, n, _k, q = b.find_nearest(Vector(X[i]))
            h = (X[i] - np.array(l)) @ np.array(n)
            if h < d[i]: X[i] += np.array(n) * (d[i] - h)
    return X


def inside_hem(X, gap=.0085):
    """The top of the trousers stays inside the ribbed hem of the hoodie."""
    a = np.arctan2(X[:, 0], -(X[:, 1] - .004)); p = 2.35; r = 1 / (np.abs(np.sin(a) / (.212 - gap)) ** p + np.abs(np.cos(a) / (.146 - gap)) ** p) ** (1 / p)
    q = np.hypot(X[:, 0], X[:, 1] - .004); w = ss(.775, .838, X[:, 2]); k = np.minimum(1, r / np.maximum(q, 1e-6)); k = 1 + (k - 1) * w
    return np.stack([X[:, 0] * k, .004 + (X[:, 1] - .004) * k, X[:, 2]], 1)


def simulate(which=("hoodie",)):
    res = dict(np.load(CACHE)) if os.path.exists(CACHE) else {}
    V, F, c, hw = body_faces(); W = rig_weights()
    col = F[(np.abs(c[:, 0]) < .74) & (c[:, 2] < 1.62)]; cT, = triangulate(V, col)
    if "hoodie" in which:
        X, f, ids = hoodie_pattern(); loops = boundary_loops(f); print("hoodie", len(X), len(f), "boundaries", [(len(l), X[l].mean(0).round(2).tolist()) for l in loops])
        A = adjacency(len(X), f); bd = np.zeros(len(X), bool); bd[np.concatenate(loops)] = 1
        for l in loops:
            m = X[l].mean(0)
            if m[2] < 1.0: X[l, 2] = HEM_Z
            elif abs(m[0]) > .5: X[l, 0] = np.sign(m[0]) * CUFF_X
        N = vnormals(X, triangulate(X, f)[0]); N = unit(relax(N, A, 6))
        ax = np.abs(X[:, 0]); z = X[:, 2]
        arm = ss(.20, .30, ax)
        e = .024 * (1 - arm) + arm * np.interp(ax, [.25, .40, .50, .60, CUFF_IN - .004, CUFF_IN + .006, CUFF_X], [.021, .019, .020, .022, .018, .0055, .0055])
        e = np.where(arm < .5, e * ss(HEM_Z - .05, 1.02, z) + .010 * (1 - ss(HEM_Z, 1.02, z)), e)
        neck = np.zeros(len(X)); nl = [l for l in loops if X[l].mean(0)[2] > 1.4][0]; dn = np.linalg.norm(X[:, None] - X[nl][None], axis=2).min(1); e = e * (.35 + .65 * ss(0, .05, dn))
        Y = relax(X, A, 10, .5, bd); Y = np.where((arm > .2)[:, None], X * .5 + Y * .5, Y)
        Y = Y + N * e[:, None]
        # torso: rounder, straighter cut than the body (no waist, no chest relief)
        t = (1 - ss(.17, .22, ax)) * ss(1.44, 1.36, z); a = np.arctan2(Y[:, 0], -(Y[:, 1] - .004))
        rx = np.interp(z, [HEM_Z, HEM_TOP, 1.00, 1.10, 1.25, 1.36], [.190, .191, .201, .196, .193, .200]); ry = np.interp(z, [HEM_Z, HEM_TOP, 1.0, 1.1, 1.25, 1.36], [.134, .135, .143, .138, .135, .136])
        p = 2.35; r = 1 / (np.abs(np.sin(a) / rx) ** p + np.abs(np.cos(a) / ry) ** p) ** (1 / p); E = np.stack([r * np.sin(a), .004 - r * np.cos(a), Y[:, 2]], 1)
        Y = Y * (1 - t[:, None]) + E * t[:, None]
        cuff = np.abs(Y[:, 0]) > CUFF_IN + .004
        an = np.arctan2(Y[:, 1], Y[:, 2] - 1.441); rr = np.where(np.abs(Y[:, 0]) > .6, .0365 + 0 * an, 0); Y[cuff, 1] = np.sin(an[cuff]) * .0355; Y[cuff, 2] = 1.441 + np.cos(an[cuff]) * .0295
        Y = push_out(Y, N, V, cT, .006)
        for l in loops:
            m = Y[l].mean(0)
            if m[2] < 1.0: Y[l, 2] = HEM_Z
            elif abs(m[0]) > .5: Y[l, 0] = np.sign(m[0]) * CUFF_X
        P0, f0 = Y, f; at = {"arm": arm, "id": ids.astype(float)}
        U0 = np.zeros((len(f), 4, 2)); X1, F1, _, at1 = catmull(Y, f, U0, at); X2, F2, _, at2 = catmull(X1, F1, _, at1)
        ax2, z2 = np.abs(X2[:, 0]), X2[:, 2]
        pin = np.maximum(1 - ss(HEM_TOP - .006, HEM_TOP + .002, z2) * 1.0, ss(CUFF_IN - .002, CUFF_IN + .006, ax2)) ; pin = np.where(pin > .98, 1, 0.)
        l2 = [l for l in boundary_loops(F2) if X2[l].mean(0)[2] > 1.4][0]; pin[np.linalg.norm(X2[:, None] - X2[l2][None, ::2], axis=2).min(1) < .012] = 1
        S = cloth_sim("hoodie", X2, F2, pin, [(V, col)], frames=34, grow=.042, bend=7, tension=16, gravity=.45)
        print("   max move", np.abs(S - X2).max().round(3), np.isfinite(S).all())
        res.update(h_rest0=Y, h_F0=f0, h_rest=X2, h_F=F2, h_sim=S, h_id=ids, h_n1=len(X1), h_F1=F1)
        np.savez_compressed(CACHE, **res)
    np.savez_compressed(CACHE, **res)



# ------------------------------------------------------------------------------------------------ geometry helpers
class G:
    """Garment part: quads + per-corner garment coordinates in mm (u across, v along the fabric) + panel id."""
    def __init__(self, V, F, GC, panel, W, kind):
        self.V = np.asarray(V, float); self.F = np.asarray(F, int); self.GC = np.asarray(GC, float); self.panel = np.asarray(panel); self.W = W; self.kind = kind; self.UV = None


def grid_faces(nr, nc, loop=False):
    m = nc if loop else nc - 1
    return np.array([(i * nc + j, i * nc + (j + 1) % nc, (i + 1) * nc + (j + 1) % nc, (i + 1) * nc + j) for i in range(nr - 1) for j in range(m)])


def grid_gc(P, loop=False, vertical=True):
    """Garment coordinates (mm) of a grid P[nr][nc] from mean arc lengths."""
    nr, nc = P.shape[:2]; Q = np.concatenate([P, P[:, :1]], 1) if loop else P
    du = np.linalg.norm(np.diff(Q, axis=1), axis=2).mean(0); dv = np.linalg.norm(np.diff(P, axis=0), axis=2).mean(1)
    u = np.concatenate([[0], np.cumsum(du)]) * 1000; v = -np.concatenate([[0], np.cumsum(dv)]) * 1000
    m = nc if loop else nc - 1
    return np.array([[(u[j], v[i]), (u[j + 1], v[i]), (u[j + 1], v[i + 1]), (u[j], v[i + 1])] for i in range(nr - 1) for j in range(m)])


def orient(V, F, GC, ref):
    """Flip the winding so that normals point away from ref(points)."""
    c = V[F].mean(1); n = np.cross(V[F[:, 2]] - V[F[:, 0]], V[F[:, 3]] - V[F[:, 1]])
    if ((n * (c - ref(c))).sum(1)).sum() < 0: return F[:, ::-1], GC[:, ::-1]
    return F, GC


def nearest_weights(P, V, W, k=6):
    from scipy.spatial import cKDTree
    d, i = cKDTree(V).query(P, k=k); w = 1 / (d + .002) ** 2; w /= w.sum(1, keepdims=True)
    return {b: (a[i] * w).sum(1) for b, a in W.items()}


def normalise(W, n=4):
    """Four strongest weights per vertex, sum 1."""
    k = list(W); A = np.stack([W[b] for b in k], 1); A[A < .004] = 0
    if A.shape[1] > n:
        t = np.sort(A, 1)[:, -n][:, None]; A = np.where(A >= t, A, 0)
    A /= np.maximum(A.sum(1, keepdims=True), 1e-9); return {b: A[:, j] for j, b in enumerate(k) if A[:, j].max() > 0}


def garment_weights(X, ids, X1_attr, F, kind):
    return X1_attr


def unwrap(Vrest, F, panel, axis):
    """Blender unwrap per panel; every island is then turned so that the garment axis runs along +v and scaled to mm."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    me = bpy.data.meshes.new("u"); me.from_pydata([tuple(v) for v in Vrest], [], [tuple(map(int, f)) for f in F]); o = bpy.data.objects.new("u", me); bpy.context.scene.collection.objects.link(o)
    E = {}
    for fi, f in enumerate(F):
        for a, b in zip(f, np.roll(f, -1)): E.setdefault((min(a, b), max(a, b)), []).append(fi)
    for e in me.edges:
        fs = E[tuple(sorted(e.vertices))]; e.use_seam = bool(len(fs) < 2 or panel[fs[0]] != panel[fs[1]])
    me.uv_layers.new(name="UVMap"); bpy.context.view_layer.objects.active = o; o.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.unwrap(method="ANGLE_BASED", margin=.001); bpy.ops.object.mode_set(mode="OBJECT")
    uv = np.empty(len(me.loops) * 2, np.float32); me.uv_layers[0].data.foreach_get("uv", uv); uv = uv.reshape(-1, 4, 2).astype(float)
    return straighten(Vrest, F, uv, panel, axis)


def islands(uv, panel):
    """Connected UV islands (faces of one panel that share UV corners) -> id per face."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    k = np.round(np.concatenate([uv, np.repeat(panel[:, None, None], 4, 1) * 1000.0], 2) * 1e4).astype(np.int64).reshape(-1, 3); _, i = np.unique(k, axis=0, return_inverse=True); i = i.reshape(-1); n = len(uv); f = np.repeat(np.arange(n), 4)
    return connected_components(coo_matrix((np.ones(len(i)), (f, i + n)), (n + i.max() + 1, n + i.max() + 1)), False)[1][:n]


def straighten(V, F, uv, panel, axis):
    out = uv.copy(); isl = islands(uv, panel)
    for q in np.unique(isl):
        m = isl == q; p = panel[m][0]; U = uv[m]; P = V[F[m]]; ax = np.asarray(axis(p), float)
        e1, e2 = P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]; d1, d2 = U[:, 1] - U[:, 0], U[:, 2] - U[:, 0]; det = d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]; det = np.where(np.abs(det) < 1e-12, 1e-12, det)
        gu = (e1 * d2[:, 1:] - e2 * d1[:, 1:]) / det[:, None]; gv = (e2 * d1[:, :1] - e1 * d2[:, :1]) / det[:, None]
        k = np.sqrt(np.median(np.linalg.norm(np.cross(gu, gv), axis=1)))
        # direction of the garment axis in UV space
        a = np.stack([(unit(gu) @ ax), (unit(gv) @ ax)], 1).mean(0); t = math.atan2(a[0], a[1]); c, s_ = math.cos(t), math.sin(t)
        Q = (U @ np.array([[c, s_], [-s_, c]])) * k * 1000; out[m] = Q - Q.reshape(-1, 2).min(0)
    return out


def pack(parts, size_mm, gap=5.0, turn=()):
    """Skyline packing of all panels [(part, panel id)] into a square; sets part.UV. size_mm None = find the smallest."""
    isl = []
    for g in parts:
        g.UV = np.zeros_like(g.GC)
        ii = islands(g.GC, g.panel) if g.kind == "hoodie" else g.panel
        for p in np.unique(ii):
            m = ii == p; U = g.GC[m].reshape(-1, 2); lo, hi = U.min(0), U.max(0); w, h = hi - lo; isl.append([g, m, lo, w, h, (g.kind, int(p)) in turn])
    from numpy.lib.stride_tricks import sliding_window_view as sw
    keys = [lambda k: -max(isl[k][3:5]), lambda k: -isl[k][4], lambda k: -isl[k][3] * isl[k][4], lambda k: -min(isl[k][3:5])]
    def attempt(S, key, rots):
        sky = np.zeros(int(S) + 1); res = []
        for k in sorted(range(len(isl)), key=key):
            w, h = isl[k][3:5]; best = None
            for rot in (rots if max(w, h) < .55 * S or w < 90 else (0,)):
                W_, H_ = (h, w) if rot else (w, h); wi = int(math.ceil(W_ + gap))
                if wi > int(S): continue
                top = sw(sky[:int(S)], wi).max(1); x = int(top.argmin()); y = top[x]
                if y + H_ + gap <= S and (best is None or y + H_ < best[0]): best = (y + H_, x, y, rot, wi, H_)
            if best is None: return None
            _, x, y, rot, wi, H_ = best; sky[x:x + wi] = y + H_ + gap; res.append((k, x, y, rot))
        return res
    S = size_mm or 200.0; r = None
    while r is None:
        for key in keys:
            for rots in ((0, 1), (1, 0), (0,)):
                r = r or attempt(S, key, rots)
        if r is None: S *= 1.01
    for k, x, y, rot in r:
        g, m, lo, w, h, _ = isl[k]; U = g.GC[m] - lo
        if rot: U = np.stack([h - U[..., 1], U[..., 0]], -1)
        g.UV[m] = (U + [x + gap / 2, y + gap / 2]) / S
    return S


def simulate_hood():
    """The hood settles on the finished hoodie: sags, buckles over the shoulders and gets creases of its own."""
    d = dict(np.load(CACHE)); d.pop("d_sim", None); h = hoodie_part(d, rig_weights()); P, F, row, th, m = hood_part(h, h.V, h.W, None, True)
    X1, F1, _, at = catmull(P, F, np.zeros((len(F), 4, 2)), {"row": row / (m - 1.), "th": np.minimum(th, 360 - th)}); hT, = triangulate(h.V, h.F); V, Fb, c, hw = body_faces()
    up = Fb[(c[:, 2] > 1.38) & (c[:, 2] < 1.60) & (np.abs(c[:, 0]) < .25)]; hq = h.F[(h.V[h.F].mean(1)[:, 2] > 1.15) & (np.abs(h.V[h.F].mean(1)[:, 0]) < .32)]
    pin = np.where((at["row"] < .05) | (at["row"] > .97), 1, 0.); pin = np.maximum(pin, ss(30, 12, at["th"]) * .9)
    S = cloth_sim("hood", X1, F1, pin, [(h.V, hq), (V, up)], frames=20, grow=.030, bend=22, tension=25, gravity=.35, selfcol=True, thick=.0035); S = relax(S, adjacency(len(S), F1), 2, .5, pin > .5); print("hood moved", np.abs(S - X1).max().round(3), np.isfinite(S).all())
    d = dict(np.load(CACHE)); d["d_sim"] = S; np.savez_compressed(CACHE, **d)


def patch(sV, sT, O, D, off, smooth=2):
    """Project a grid of rays onto a surface. O, D: [nr][nc][3]; off: metres along the smoothed normal."""
    from mathutils.bvhtree import BVHTree
    from mathutils import Vector
    b = BVHTree.FromPolygons([tuple(v) for v in sV], [tuple(map(int, t)) for t in sT]); nr, nc = O.shape[:2]; P = np.zeros((nr, nc, 3)); N = np.zeros((nr, nc, 3))
    for i in range(nr):
        for j in range(nc):
            h = b.ray_cast(Vector(O[i, j]), Vector(D[i, j]))
            if h[0] is None: h = b.find_nearest(Vector(O[i, j] + D[i, j] * .9))
            P[i, j] = h[0]; n = np.array(h[1]); N[i, j] = n if n @ D[i, j] < 0 else -n
    for _ in range(smooth + 3):
        Q = np.pad(N, ((1, 1), (1, 1), (0, 0)), mode="edge"); N = unit(Q[1:-1, 1:-1] * 2 + Q[:-2, 1:-1] + Q[2:, 1:-1] + Q[1:-1, :-2] + Q[1:-1, 2:])
    S = P.copy()
    for _ in range(smooth):
        Q = np.pad(S, ((1, 1), (1, 1), (0, 0)), mode="edge"); S = (S * 2 + Q[:-2, 1:-1] + Q[2:, 1:-1] + Q[1:-1, :-2] + Q[1:-1, 2:]) / 6
    h = ((S - P) * N).sum(2, keepdims=True); S = P + N * np.maximum(h, 0)
    return S + N * np.asarray(off)[..., None], N, P


# ------------------------------------------------------------------------------------------------ hoodie
P_FRONT, P_BACK, P_SLL, P_SLR, P_HEM, P_CUFL, P_CUFR = range(7)


def level1(d, k):
    """Low poly mesh (level 1) = the first vertices of the simulated level 2 mesh, plus matching level 2 UV helper."""
    return d[k + "_sim"][:int(d[k + "_n1"])], d[k + "_F1"]


def upsample_uv(F1, GC, UV, nv):
    _, F2, G2, _ = catmull(np.zeros((nv, 3)), F1, GC, {}); _, _, U2, _ = catmull(np.zeros((nv, 3)), F1, UV, {})
    return F2, G2, U2


def body_attr(ids, F0, n0, names_W):
    W = {k: v[ids] for k, v in names_W.items()}; _, _, _, a = catmull(np.zeros((n0, 3)), F0, np.zeros((len(F0), 4, 2)), W); return a


def calm(S, rest, F, free, it):
    return relax(S, adjacency(len(S), F), it, .5, ~free)


def hoodie_part(d, RW):
    d = dict(d); r_ = d["h_rest"]; S = calm(d["h_sim"], r_, d["h_F"], (r_[:, 2] > HEM_TOP) & (np.abs(r_[:, 0]) < CUFF_IN), 3); q = np.hypot(S[:, 0], S[:, 1] - .02); w = ss(.135, .115, q) * (S[:, 2] > 1.44); S[:, 2] = np.where(w > 0, S[:, 2] * (1 - w) + np.minimum(S[:, 2], 1.478) * w, S[:, 2]); d["h_sim"] = S
    X, F = level1(d, "h"); R = d["h_rest"][:len(X)]; c = R[F].mean(1)
    ax = np.abs(c[:, 0]); z = c[:, 2]
    arm_edge = .205 - .10 * ss(1.40, 1.31, z) * 0                 # set-in sleeve
    sleeve = (ax > arm_edge) & (z > 1.27)
    y0 = np.interp(z, [.9, 1.3, 1.5], [.004, .010, .020])
    pan = np.where(sleeve, np.where(c[:, 0] > 0, P_SLL, P_SLR), np.where(c[:, 1] < y0, P_FRONT, P_BACK))
    pan = np.where(~sleeve & (z < HEM_TOP - .002), P_HEM, pan); pan = np.where(ax > CUFF_IN + .004, np.where(c[:, 0] > 0, P_CUFL, P_CUFR), pan)
    # closed tubes need a cut: sleeves and cuffs along the underside, the hem at his left side
    ang = np.arctan2(c[:, 1], c[:, 2] - 1.44)
    sub = pan * 10
    for p in (P_SLL, P_SLR, P_CUFL, P_CUFR): m = pan == p; sub[m] += (np.abs(ang[m]) > 2.0) * (ang[m] > 0)   # marks both sides of the cut
    m = pan == P_HEM; sub[m] += ((c[m, 0] > .1) & (c[m, 1] > .012))
    GC = unwrap_cut(R, F, pan, sub, lambda p: {P_SLL: (-1, 0, 0), P_SLR: (1, 0, 0), P_CUFL: (-1, 0, 0), P_CUFR: (1, 0, 0)}.get(int(p), (0, 0, 1)))
    A = adjacency(len(X), F); W = body_attr(d["h_id"], d["h_F0"], int(d["h_F0"].max()) + 1, RW)
    W = cloth_weights(W, R, A, 10)
    # the cuff belongs to the forearm, the wrist turns inside it
    for s in (".L", ".R"):
        W["LowerArm" + s] = W["LowerArm" + s] + W["Hand" + s]; W["Hand" + s] = W["Hand" + s] * 0
    g = G(X, F, GC, pan, normalise(W), "hoodie"); g.hi = d["h_sim"]; g.rest = R
    return g


def cloth_weights(W, R, A, it):
    """Wider, softer joints than bare skin, and one common rule for everything around the hips."""
    k = list(W); M = np.stack([W[b] for b in k], 1)
    for _ in range(it): M = M + .5 * (A @ M - M)
    M /= M.sum(1, keepdims=True); W = {b: M[:, j] for j, b in enumerate(k)}
    return hip_rule(W, R)


def hip_rule(W, R):
    z = R[:, 2]; x = R[:, 0]; t = ss(1.08, .99, z)                # below 1.0 m only hips and thighs count
    k = ss(1.02, .77, z) * ss(-.035, .035, np.abs(x) - .012); k = k * (1 - .25 * ss(.0, .09, R[:, 1]) * ss(.80, .88, z))
    lw = np.interp(z, [.74, .82, .90], [.02, .045, .06]); L = ss(-1, 1, x / lw); tgt = {"Hips": 1 - k, "UpperLeg.L": k * L, "UpperLeg.R": k * (1 - L)}
    low = ss(.82, .74, z)                                        # further down the skin weights take over again
    n = len(z); out = {}
    for b in set(W) | set(tgt): out[b] = W.get(b, np.zeros(n)) * (1 - t * (1 - low)) + tgt.get(b, np.zeros(n)) * t * (1 - low)
    return out


def unwrap_cut(R, F, pan, sub, axis):
    """Like unwrap, but tubes are cut where `sub` changes underneath: the cut runs along one edge line only."""
    # only edges between sub 0/1 on the + side (the line opposite the panel's angle origin) become seams
    bpy.ops.wm.read_factory_settings(use_empty=True)
    me = bpy.data.meshes.new("u"); me.from_pydata([tuple(v) for v in R], [], [tuple(map(int, f)) for f in F]); o = bpy.data.objects.new("u", me); bpy.context.scene.collection.objects.link(o)
    E = {}
    for fi, f in enumerate(F):
        for a, b in zip(f, np.roll(f, -1)): E.setdefault((min(a, b), max(a, b)), []).append(fi)
    c = R[F].mean(1)
    for e in me.edges:
        fs = E[tuple(sorted(e.vertices))]; q = len(fs) < 2 or pan[fs[0]] != pan[fs[1]]
        if not q and sub[fs[0]] != sub[fs[1]]:
            m = (c[fs[0]] + c[fs[1]]) / 2
            q = (m[2] < 1.44 and abs(m[1]) < .02) if pan[fs[0]] in (P_SLL, P_SLR, P_CUFL, P_CUFR) else m[0] > .15
        e.use_seam = bool(q)
    me.uv_layers.new(name="UVMap"); bpy.context.view_layer.objects.active = o; o.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.unwrap(method="ANGLE_BASED", margin=.001); bpy.ops.object.mode_set(mode="OBJECT")
    uv = np.empty(len(me.loops) * 2, np.float32); me.uv_layers[0].data.foreach_get("uv", uv); uv = uv.reshape(-1, 4, 2).astype(float)
    return straighten(R, F, uv, pan, axis)


# ------------------------------------------------------------------------------------------------ hood, pocket, cords
def bspline(P, n):
    """Smooth open curve through control points (Catmull-Rom), n samples by arc length."""
    P = np.asarray(P, float); Q = np.concatenate([[2 * P[0] - P[1]], P, [2 * P[-1] - P[-2]]]); out = []
    for i in range(1, len(Q) - 2):
        for t in np.linspace(0, 1, 12, endpoint=False):
            a, b, c_, d = Q[i - 1:i + 3]; out.append(.5 * ((2 * b) + (c_ - a) * t + (2 * a - 5 * b + 4 * c_ - d) * t ** 2 + (3 * b - a - 3 * c_ + d) * t ** 3))
    out.append(P[-1]); out = np.array(out); s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(out, axis=0), axis=1))]); q = np.linspace(0, s[-1], n)
    return np.stack([np.interp(q, s, out[:, k]) for k in range(out.shape[1])], 1)


# profile of the hood lying down, in (distance from the neck axis, height) at four directions; the same 9 points everywhere:
# seam, outer underside, bottom, outer wall, outer shoulder of the roll, rim, inner lip, inner wall, end of the lining
HOOD = {
    0:   [(.084, 1.452), (.104, 1.444), (.122, 1.446), (.132, 1.462), (.128, 1.482), (.112, 1.495), (.097, 1.490), (.087, 1.470), (.080, 1.446)],
    35:  [(.088, 1.466), (.111, 1.457), (.132, 1.460), (.143, 1.482), (.137, 1.508), (.118, 1.523), (.100, 1.515), (.089, 1.490), (.082, 1.462)],
    85:  [(.088, 1.492), (.118, 1.481), (.144, 1.478), (.159, 1.500), (.152, 1.530), (.128, 1.546), (.108, 1.537), (.098, 1.510), (.092, 1.484)],
    130: [(.098, 1.498), (.130, 1.468), (.160, 1.424), (.190, 1.424), (.200, 1.475), (.172, 1.532), (.142, 1.534), (.128, 1.500), (.118, 1.470)],
    180: [(.096, 1.498), (.130, 1.440), (.150, 1.350), (.184, 1.318), (.215, 1.368), (.210, 1.462), (.174, 1.508), (.150, 1.486), (.138, 1.430)],
}


def hood_part(h, RW_V, RW, d=None, raw=False):
    n, m = 72, 30; A_ = np.array([0, 35, 85, 130, 180.]); K = np.array([HOOD[int(a)] for a in A_])
    from scipy.interpolate import CubicSpline
    full = np.concatenate([A_, 360 - A_[-2:0:-1], [360.]]); KK = np.concatenate([K, K[-2:0:-1], K[:1]]); cs = CubicSpline(full, KK, bc_type="periodic")
    cen = np.array([0, .018]); th = np.arange(n) * 360 / n; P = np.zeros((m, n, 3)); rng = np.random.default_rng(3)
    for j, a in enumerate(th):
        k = cs(a); back = ss(95, 165, 180 - abs(180 - a)); t = math.radians(a)
        prof = bspline(k, m); s_ = np.linspace(0, 1, m)
        # creases: the roll buckles over the shoulders and sags into soft pleats on the back
        w = .0045 * math.sin(5 * t + 1.0) + .0035 * math.sin(9 * t + 2.2) + .0030 * math.sin(3 * t + .4)
        env = np.exp(-((s_ - .42) / .22) ** 2); prof = prof + np.stack([w * env, -.9 * w * env * (1 - .5 * back) + .006 * env * math.sin(2 * t + .7)], 1)
        sg = 1.0
        r = prof[:, 0]; P[:, j] = np.stack([cen[0] + r * math.sin(t), cen[1] - r * math.cos(t) * (1.0 if math.cos(t) < 0 else .98), prof[:, 1]], 1)
    # V at the throat: the two hood edges meet and overlap slightly, the front drops a little
    a_ = np.minimum(th, 360 - th); dip = np.exp(-(a_ / 16) ** 2); s_ = np.linspace(0, 1, m)[:, None]
    P[..., 2] -= .012 * dip[None] * ss(.25, .65, s_)[...]; P[..., 1] += .006 * dip[None] * ss(.25, .65, s_)
    P = P.reshape(-1, 3); F = grid_faces(m, n, True); Pg = P.reshape(m, n, 3)
    # stay outside hoodie and body
    hT, = triangulate(h.V, h.F); N = vnormals(h.V, hT)
    idx = np.repeat(np.arange(m), n); q = (idx > 1) & (idx < m * .62); P[q] = push_out(P[q], None, h.V, hT, .0035, 2)
    A = adjacency(len(P), F); keep = (idx == 0) | (idx == m - 1); P = relax(P, A, 2, .45, keep); P[q] = push_out(P[q], None, h.V, hT, .0035, 1)
    Pg = P.reshape(m, n, 3); GC = grid_gc(Pg, True); F, GC = orient(P, F, GC, lambda c: centre_line(c))
    if raw: return P, F, idx, np.tile(th, m), m
    rest = P; hi = None
    if d is not None and "d_sim" in d:
        U_ = np.zeros((len(F), 4, 2)); _, F1, _, at = catmull(rest, F, U_, {"t": np.minimum(np.tile(th, m), 360 - np.tile(th, m)), "r": idx / (m - 1.)}); hi = d["d_sim"]; A1 = adjacency(len(hi), F1); soft = .35 + .65 * ss(150, 90, at["t"])
        for _ in range(7): hi = hi + (.5 * soft * (at["r"] > .02))[:, None] * (A1 @ hi - hi)
        P = hi[:len(P)].copy()
    # three panels: left half, right half (centre seam at the back), and the lining
    fi = np.repeat(np.arange(m - 1), n); fj = np.tile(np.arange(n), m - 1); lin = fi >= int(m * .70); pan = np.where(lin, 20, np.where(fj < n // 2, 21, 22))
    W = nearest_weights(P, RW_V, RW, 8); W = {k: v for k, v in W.items()}
    nk = .30 * ss(.40, .75, idx / (m - 1)) * ss(.16, .11, np.hypot(rest[:, 0], rest[:, 1] - .018)); c = np.ones(len(P)) * (1 - nk)
    sh = .25 * ss(.09, .15, np.abs(rest[:, 0])); out = {"Chest": c * (1 - sh), "Neck": nk, "Shoulder.L": c * sh * (P[:, 0] > 0), "Shoulder.R": c * sh * (P[:, 0] <= 0)}
    g = G(P, F, GC, pan, normalise(out), "hood"); g.nr, g.nc = m, n; g.row = fi / (m - 1); g.hi = hi; return g


def centre_line(c):
    """Reference for outside: centre of the roll of the hood at that angle."""
    a = np.arctan2(c[:, 0], -(c[:, 1] - .018)); d = np.degrees(np.abs(a)); r = np.interp(d, [0, 35, 85, 130, 180], [.099, .106, .118, .150, .168]); z = np.interp(d, [0, 35, 85, 130, 180], [1.465, 1.487, 1.507, 1.478, 1.430])
    return np.stack([r * np.sin(a), .018 - r * np.cos(a), z], 1)


def pocket_part(h):
    """Kangaroo pocket: sewn on at the top, bottom and centre sides, slanted openings left and right."""
    nr, nc = 18, 30; t = np.linspace(0, 1, nr); u = np.linspace(-1, 1, nc); z = HEM_TOP + .006 + .186 * t
    w = np.interp(t, [0, .30, .40, .65, 1], [.130, .131, .126, .104, .086]); O = np.zeros((nr, nc, 3)); O[..., 0] = w[:, None] * u[None]; O[..., 1] = -1; O[..., 2] = z[:, None]
    D = np.zeros_like(O); D[..., 1] = 1
    op = ss(.30, .42, t)[:, None] * ss(.99, .97, t)[:, None]; e = ss(.80, 1.0, np.abs(u))[None]
    off = .0038 + .0055 * (np.sin(np.pi * np.clip(t, 0, 1)) ** .7)[:, None] * (1 - np.abs(u) ** 4)[None] + .0050 * op * e
    off = off * (ss(0, .06, t) * ss(1, .95, t))[:, None] + .0022 * (1 - (ss(0, .06, t) * ss(1, .95, t))[:, None])
    hT, = triangulate(h.V, h.F); S, N, base = patch(h.V, hT, O, D, off, 3)
    # the cloth folds back at its rim, so the edge has thickness and nothing is open
    rim = lambda P_, q: P_ + q
    top = np.concatenate([(S[:1] - N[:1] * .004), S, (S[-1:] - N[-1:] * .004)]); nt = np.concatenate([N[:1], N, N[-1:]])
    inl = np.concatenate([np.zeros(1), op[:, 0], np.zeros(1)])[:, None]
    L0 = top[:, :1] - nt[:, :1] * (.0035 + .0015 * inl[..., None]) + np.array([.010, 0, 0]) * inl[..., None]; R0 = top[:, -1:] - nt[:, -1:] * (.0035 + .0015 * inl[..., None]) - np.array([.010, 0, 0]) * inl[..., None]
    P = np.concatenate([L0, top, R0], 1); nr, nc = P.shape[:2]
    F = grid_faces(nr, nc); GC = grid_gc(P); GC[..., 1] *= -1; GC = GC; V = P.reshape(-1, 3); F, GC = orient(V, F, GC, lambda c: c * [1, 0, 1])
    g = G(V, F, GC, np.full(len(F), 30), normalise(nearest_weights(V, h.V, h.W)), "pocket"); g.nr, g.nc = nr, nc; return g


def tube(path, r, n, normal_ref=(0, -1, 0), closed_ends=True, prof=None):
    path = np.asarray(path, float); t = unit(np.gradient(path, axis=0)); b = unit(np.cross(t, normal_ref)); nn = np.cross(b, t); a = np.arange(n) * 2 * np.pi / n
    rr = np.broadcast_to(np.asarray(r, float), len(path)); P = path[:, None] + (np.cos(a)[None, :, None] * b[:, None] + np.sin(a)[None, :, None] * nn[:, None]) * rr[:, None, None]
    if closed_ends: P = np.concatenate([np.repeat(path[:1, None], n, 1), P, np.repeat(path[-1:, None], n, 1)])
    return P


def cord_part(rs, piece, side, hood):
    """Round braided drawstring from the eyelet in the hood, skinned to the particles of the cloth solver; metal tip."""
    d = rs.CLOTH_CHAINS[piece]; rows = d["rows"]; cp = lambda r, c: np.array(rs.cloth_point(piece, r, c)); mid = lambda r: cp(r, 1.5)
    n = 8; R = .0029; fr = np.linspace(1, rows, 30); pts = np.array([mid(r) for r in fr])
    from mathutils.bvhtree import BVHTree
    from mathutils import Vector
    Vc = np.concatenate([g.V for g in hood]); Tc = np.concatenate([triangulate(g.V, g.F)[0] + o for g, o in zip(hood, [0, len(hood[0].V)])]); b = BVHTree.FromPolygons([tuple(v) for v in Vc], [tuple(map(int, t)) for t in Tc])
    hit = lambda x, z: b.ray_cast(Vector((x, -1, z)), Vector((0, 1, 0)))[0][1]
    x0 = pts[0][0] * .95; ez = 1.474; eye = np.array([x0, hit(x0, ez), ez]); zs = np.linspace(ez - .004, pts[0][2], 7)[:-1]; lead = np.array([[x0 + (pts[0][0] - x0) * k, 0, z] for k, z in zip(np.linspace(0, 1, 6), zs)]); pts = np.concatenate([lead, pts]); fr = np.concatenate([np.ones(6), fr])
    sy = np.array([hit(p[0], p[2]) for p in pts])
    for _ in range(12): sy[1:-1] = np.minimum(sy[1:-1], (sy[:-2] + sy[2:]) / 2)
    pts[:, 1] = sy - .0034; pts = np.concatenate([[eye + [0, .006, .001]], [eye + [0, -.0022, -.0005]], pts]); fr = np.concatenate([[1, 1], fr])
    L = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]); tip = ss(L[-1] - .023, L[-1] - .022, L); r = R * (1 + .18 * tip)
    P = tube(pts, r, n); fr = np.concatenate([[1], fr, [rows]]); nr = len(P); V = P.reshape(-1, 3); F = grid_faces(nr, n, True); GC = grid_gc(P, True)
    F, GC = orient(V, F, GC, lambda c: pts[np.argmin(np.linalg.norm(c[:, None] - pts[None], axis=2), 1)])
    W = {}; fv = np.repeat(fr, n); lo = np.clip(np.floor(fv).astype(int), 1, rows - 1); f = fv - lo
    for c_ in (1, 2):
        for r_ in range(1, rows + 1): W[f"{piece}.{r_}.{c_}"] = .5 * ((lo == r_) * (1 - f) + (lo + 1 == r_) * f)
    fix = np.repeat(np.concatenate([[1] * 7, [.8, .5, .2], np.zeros(nr - 10)]), n); W = {k: v * (1 - fix) for k, v in W.items()}; W["Chest"] = fix
    fi = np.repeat(np.arange(nr - 1), n); metal = np.repeat(np.concatenate([[0], tip, [1]]) > .5, n).reshape(nr, n)[:-1].reshape(-1)
    # the ring of the cap is part of the tip
    g = G(V, F, GC, np.where(metal, 41 if side > 0 else 43, 40 if side > 0 else 42), normalise(W), "cord"); g.eye = eye; return g


def eyelet_part(eye, side):
    n, m = 16, 6; a = np.arange(n) * 2 * np.pi / n; b = np.arange(m) * 2 * np.pi / m; nrm = unit(np.array([side * .25, -1, .15])); ux = unit(np.cross([0, 0, 1], nrm)); uy = np.cross(nrm, ux)
    P = np.array([[eye + (ux * math.cos(x) + uy * math.sin(x)) * (.0052 + .0016 * math.cos(y)) + nrm * (.0014 * math.sin(y) + .0012) for y in b] for x in a]).transpose(1, 0, 2)
    V = P.reshape(-1, 3); F = np.array([(i * n + j, i * n + (j + 1) % n, ((i + 1) % m) * n + (j + 1) % n, ((i + 1) % m) * n + j) for i in range(m) for j in range(n)])
    GC = np.array([[(j * 2., i * 1.6), (j * 2. + 2, i * 1.6), (j * 2. + 2, i * 1.6 + 1.6), (j * 2., i * 1.6 + 1.6)] for i in range(m) for j in range(n)]); F, GC = orient(V, F, GC, lambda c: eye + unit((c - eye) - ((c - eye) @ nrm)[:, None] * nrm) * .0052 + nrm * .0012)
    return G(V, F, GC, np.full(len(F), 44 if side > 0 else 45), {"Chest": np.ones(len(V))}, "eyelet")


# ------------------------------------------------------------------------------------------------ trousers, bandana
T_FL, T_FR, T_BL, T_BR, T_RL, T_RR = range(50, 56)


def bandana_part(rs):
    d = rs.CLOTH_CHAINS["Bandana"]; R, K = d["rows"], d["cols"]; nr, nc = 18, 15; P = np.zeros((nr, nc, 3)); W = {}
    for i in range(nr):
        for j in range(nc):
            r = 1 + (R - 1) * i / (nr - 1); c = 1 + (K - 1) * j / (nc - 1); p = np.array(rs.cloth_point("Bandana", r, c)); u = j / (nc - 1) - .5; v = i / (nr - 1)
            p = p + np.array([.0, 1, 0]) * ((.0095 * math.cos(u * 15 + .6 + .5 * v) + .0045 * math.cos(u * 27 + 1.9 - .9 * v)) * (.45 + .75 * v) + .006 * math.sin(v * 5) * u) + np.array([0, 0, -1]) * v * (.052 * max(0, 1 - abs(u + .12) / .62) - .020)
            P[i, j] = p
            a, b = min(int(r), R - 1), min(int(c), K - 1); fr, fc = r - a, c - b
            for ra, wa in ((a, 1 - fr), (a + 1, fr)):
                for cb, wb in ((b, 1 - fc), (b + 1, fc)): W.setdefault(f"Bandana.{ra}.{cb}", np.zeros(nr * nc))[i * nc + j] += wa * wb
    # tucked part inside the pocket
    V = P.reshape(-1, 3); F = grid_faces(nr, nc); GC = grid_gc(P); out = []
    F, GC = orient(V, F, GC, lambda c: c * [1, 0, 1])
    g1 = G(V, F, GC, np.full(len(F), 70), normalise(W), "bandana"); N = vnormals(V, triangulate(V, F)[0])
    g2 = G(V - N * .0012, F[:, ::-1], GC[:, ::-1] * [-1, 1], np.full(len(F), 71), normalise(W), "bandana"); return [g1, g2]


# ------------------------------------------------------------------------------------------------ sneakers (left, mirrored)
SH_Y0, SH_Y1 = .082, -.218          # heel, toe


def sole_outline(a, grow=0.0):
    """Outline of the foot seen from above, a = 0 toe, 90 outside, 180 heel, 270 inside (degrees)."""
    t = math.radians(a); k = (1 - math.cos(t)) / 2; y = SH_Y1 + (SH_Y0 - SH_Y1) * k; u = (y - SH_Y1) / (SH_Y0 - SH_Y1)
    out = np.interp(u, [0, .12, .30, .50, .70, .88, 1], [.046, .0475, .0480, .0440, .0375, .0365, .0360]); inn = np.interp(u, [0, .12, .30, .50, .70, .88, 1], [.047, .0480, .0465, .0345, .0315, .0345, .0350])
    s = math.sin(t); w = (out if s >= 0 else inn) * abs(s) ** (.62 if u < .5 else .70) / (1 if abs(u - .5) > .5 else 1); cx = .1035 - .006 * ss(.35, 0, u) + .002 * u
    n = unit(np.array([math.sin(t), -math.cos(t), 0]) + 1e-9); return np.array([cx + (w if s >= 0 else -w), y, 0]) + n * grow


def resample_outline(n, grow):
    a = np.linspace(0, 360, 721); P = np.array([sole_outline(x, grow) for x in a]); 
    for _ in range(12): P[:-1] = (np.roll(P[:-1], 1, 0) + 2 * P[:-1] + np.roll(P[:-1], -1, 0)) / 4
    P[-1] = P[0]; s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]); q = np.linspace(0, s[-1], n, endpoint=False)
    return np.stack([np.interp(q, s, P[:, k]) for k in range(3)], 1)


def shoe_parts():
    n = 44; parts = []
    O = resample_outline(n, 0); toe = ss(-.120, -.215, O[:, 1]); heel = ss(.0, .07, O[:, 1])
    dirn = unit(O - O.mean(0) * [1, 0, 0] - np.stack([0 * O[:, 0], np.clip(O[:, 1], -.165, .045), 0 * O[:, 0]], 1))
    ztop = .0285 + .010 * heel + .004 * toe; zbot = .0005 + .009 * toe ** 1.5 + .003 * ss(.06, .082, O[:, 1])
    # ---- midsole: side wall with a soft bulge
    rows = []
    for v, g in ((0, .000), (.02, .003), (.10, .0052), (.30, .0066), (.55, .0058), (.80, .0060), (.96, .0052), (1, .0032), (1.0, -.004)):
        q = O + dirn * (g + .004 * toe * 0)[:, None] if np.ndim(g) else O + dirn * g; q = q.copy(); q[:, 2] = zbot + (ztop - zbot) * v; rows.append(q)
    P = np.array(rows); V = P.reshape(-1, 3); F = grid_faces(len(P), n, True); GC = grid_gc(P, True); ax = lambda c: np.stack([0 * c[:, 0] + .1035, np.clip(c[:, 1], -.16, .04), c[:, 2]], 1)
    F, GC = orient(V, F, GC, ax); g = G(V, F, GC, np.full(len(F), 80), None, "midsole"); g.nr, g.nc = len(P), n; parts.append(g)
    # ---- outsole: bottom, rings towards the middle line
    cen = np.stack([.1035 + 0 * O[:, 0], np.clip(O[:, 1], -.17, .045), 0 * O[:, 0]], 1)
    R_ = []
    for k in (0, .25, .5, .75, 1.0):
        q = (O * (1 - k) + cen * k); q[:, 2] = zbot * (1 - k) + k * np.interp(cen[:, 1], [-.20, -.14, -.05, 0, .07], [.006, .0008, .0035, .0035, .0008]); R_.append(q)
    P = np.array(R_); V = P.reshape(-1, 3); F = grid_faces(len(P), n, True); GC = V[F][..., :2] * 1000; F2 = F
    m = np.cross(V[F[:, 2]] - V[F[:, 0]], V[F[:, 3]] - V[F[:, 1]])[:, 2].sum() > 0
    if m: F2 = F[:, ::-1]; GC = GC[:, ::-1]
    parts.append(G(V, F2, GC, np.full(len(F), 81), None, "outsole"))
    # ---- upper: from the sole up to the ankle opening / the eyestay
    a = np.arange(n) / n; A = np.arctan2(O[:, 0] - .1035, -(O[:, 1] - .012)); op = np.array([.103, .010]); m_ = 15; U = np.zeros((m_, n, 3))
    for j in range(n):
        y = O[j, 1]; fr = float(ss(-.02, -.10, y)); ph = math.atan2(O[j, 0] - op[0], -(O[j, 1] - op[1]) * 1.0)
        # opening: an oval around the ankle; its front runs down the instep (throat covered by tongue and laces)
        t = 2 * math.pi * 0 + ph; C_ = np.array([op[0] + .0435 * math.sin(t), op[1] - .0600 * math.cos(t), 0]); hb = (1 - math.cos(t)) / 2
        C_[2] = .099 + .012 * ss(.75, 1.0, hb) - .006 * math.sin(t) ** 2 - .010 * ss(.25, .0, hb); P0 = O[j] - dirn[j] * .0015; P0 = np.array([P0[0], P0[1], ztop[j] - .004])
        up = np.array([0, 0, 1.]); hgt = .020 + .012 * (1 - fr) + .026 * toe[j]
        P1 = P0 + up * hgt + dirn[j] * .004 * (1 + toe[j]); ou = np.array([math.sin(t), -math.cos(t), 0])
        P2 = C_ + ou * (.010 + .050 * ss(.35, .0, hb) ** 1) - up * (.034 - .012 * ss(.35, 0, hb)); P3 = C_
        for i, v in enumerate(np.linspace(0, 1, m_)): U[i, j] = (1 - v) ** 3 * P0 + 3 * (1 - v) ** 2 * v * P1 + 3 * (1 - v) * v * v * P2 + v ** 3 * P3
    # padded collar: rolls over to the inside
    last = U[-1]; ou = unit((last - np.append(op, .1)) * [1, 1, 0]); col = [last + [0, 0, .0035] - ou * .002, last + [0, 0, .003] - ou * .0055, last - [0, 0, .010] - ou * .0075, last - [0, 0, .035] - ou * .006]
    U = np.concatenate([U, np.array(col)]); U[:m_] = U[:m_]
    V = U.reshape(-1, 3); F = grid_faces(len(U), n, True); A_ = adjacency(len(V), F); keep = np.zeros(len(V), bool); keep[:n] = 1; keep[-3 * n:] = 1; V = relax(V, A_, 3, .4, keep); U = V.reshape(len(U), n, 3)
    GC = grid_gc(U, True); F, GC = orient(V, F, GC, lambda c: np.stack([0 * c[:, 0] + .1035, np.clip(c[:, 1], -.15, .04), .045 + 0 * c[:, 0]], 1)); g = G(V, F, GC, np.full(len(F), 82), None, "upper"); g.nr, g.nc = len(U), n; g.U = U; parts.append(g)
    # ---- instep surface helper for tongue and laces
    T, = triangulate(V, F)
    def over(x, y, lift):
        from mathutils.bvhtree import BVHTree
        from mathutils import Vector
        h = bv.ray_cast(Vector((x, y, .30)), Vector((0, 0, -1))); z = h[0][2] if h[0] is not None else .09; nz = np.array(h[1]) if h[0] is not None else np.array([0, 0, 1.])
        return np.array([x, y, z]) + nz * lift
    from mathutils.bvhtree import BVHTree
    bv = BVHTree.FromPolygons([tuple(v) for v in V], [tuple(map(int, t)) for t in T])
    # eyestay: reinforced panel left and right of the tongue, laces run across
    ys = np.linspace(-.050, -.118, 6); W_ = lambda y: np.interp(y, [-.118, -.05], [.0130, .0185])
    tong = np.array([[over(.1035 + (u * (W_(y) + .002) if y < -.045 else u * .022), max(y, -.049), .0030 - .002 * abs(u) ** 3) if y < -.046 else np.array([.1035 + u * .0225, -.049 + (y + .046) * .55, over(.1035, -.049, .003)[2] + (y + .046) * 1.05 - .004 * u * u]) for u in np.linspace(-1, 1, 7)] for y in np.linspace(-.118, -.022, 12)])
    tb = tong + np.array([0, .005, -.005]); Vt = np.concatenate([tong.reshape(-1, 3), tb.reshape(-1, 3)]); nr, nc = tong.shape[:2]; f = grid_faces(nr, nc); k = nr * nc
    edge = [(j, j + 1) for j in range(nc - 1)][::-1] * 0; bl = [(i * nc, (i + 1) * nc) for i in range(nr - 1)]; br = [((i + 1) * nc + nc - 1, i * nc + nc - 1) for i in range(nr - 1)]; tp = [((nr - 1) * nc + j, (nr - 1) * nc + j + 1) for j in range(nc - 1)]
    side = np.array([(a_, a_ + k, b_ + k, b_) for a_, b_ in bl + br + tp]); gc = grid_gc(tong)
    F = np.concatenate([f, f[:, ::-1] + k, side]); GC = np.concatenate([gc, gc[:, ::-1], np.tile(gc[:1], (len(side), 1, 1)) * .4]); nrm = np.cross(Vt[f[:, 2]] - Vt[f[:, 0]], Vt[f[:, 3]] - Vt[f[:, 1]])
    if nrm[:, 2].sum() < 0: F = F[:, ::-1]; GC = GC[:, ::-1]
    sgn = np.cross(Vt[side[:, 2]] - Vt[side[:, 0]], Vt[side[:, 3]] - Vt[side[:, 1]]); parts.append(G(Vt, F, GC, np.full(len(F), 83), None, "tongue"))
    # laces: five crossings plus a bow
    def lace(path, r=.0027, flat=.62, nn=(0, 0, 1)):
        path = np.asarray(path); t = unit(np.gradient(path, axis=0)); b = unit(np.cross(t, nn)); up = np.cross(b, t); a_ = np.arange(6) * np.pi / 3
        P = path[:, None] + (np.cos(a_)[None, :, None] * b[:, None] * r * 1.25 + np.sin(a_)[None, :, None] * up[:, None] * r * flat); P = np.concatenate([np.repeat(path[:1, None], 6, 1), P, np.repeat(path[-1:, None], 6, 1)])
        v = P.reshape(-1, 3); f_ = grid_faces(len(P), 6, True); gc_ = grid_gc(P, True); f_, gc_ = orient(v, f_, gc_, lambda c: path[np.argmin(np.linalg.norm(c[:, None] - path[None], axis=2), 1)]); return v, f_, gc_
    def add(items, panel, kind):
        o = 0; Vs, Fs, Gs = [], [], []
        for v, f_, gc_ in items: Vs.append(v); Fs.append(f_ + o); Gs.append(gc_ + [0, 0]); o += len(v)
        parts.append(G(np.concatenate(Vs), np.concatenate(Fs), np.concatenate(Gs), np.full(sum(map(len, Fs)), panel), None, kind))
    it = []
    for i, y in enumerate(ys):
        w = W_(y) + .0075
        it.append(lace([over(.1035 + u * w, y - (.004 if i % 2 else -.001) * u, (.0062 if abs(u) < .9 else -.001) - .002 * abs(u)) for u in np.linspace(-1, 1, 7)]))
        if i: it.append(lace([over(.1035 + u * w * .98, y + (ys[i - 1] - y) * (u + 1) / 2, (.0050 if abs(u) < .9 else -.001)) for u in np.linspace(-1, 1, 6)], .0023))
    kn = over(.1035, -.050, .010)
    for sx in (1, -1):
        loop = [kn + np.array([sx * (.030 * math.sin(t) * 1.0), -.016 * (1 - math.cos(t)) * .5 - .004 * t, -.0045 * (1 - math.cos(t)) - .0035 * math.sin(t)]) for t in np.linspace(.1, 2 * math.pi - .5, 12)]; it.append(lace(loop, .0023))
        it.append(lace([kn + np.array([sx * (.004 + .020 * t), -.006 - .022 * t, -.001 - .010 * t - .008 * t * t]) for t in np.linspace(0, 1, 7)], .0023))
    it.append(lace([kn + [-.006, 0, .001], kn + [-.002, 0, .0035], kn + [.002, 0, .0035], kn + [.006, 0, .001]], .0045, .8)); add(it, 84, "lace")
    # eyelets
    ev = []
    for y in ys:
        for sx in (1, -1):
            w = W_(y) + .0075; c_ = over(.1035 + sx * w, y, .0008); n_ = unit(over(.1035 + sx * w, y, 1.0) - over(.1035 + sx * w, y, 0)); ux = unit(np.cross([0, 1, 0], n_)); uy = np.cross(n_, ux); k1, k2 = 8, 4
            Pp = np.array([[c_ + (ux * math.cos(x) + uy * math.sin(x)) * (.0030 + .0010 * math.cos(q)) + n_ * .0009 * math.sin(q) for x in np.arange(k1) * 2 * np.pi / k1] for q in np.arange(k2) * 2 * np.pi / k2]); v = Pp.reshape(-1, 3)
            f_ = np.array([(i * k1 + j, i * k1 + (j + 1) % k1, ((i + 1) % k2) * k1 + (j + 1) % k1, ((i + 1) % k2) * k1 + j) for i in range(k2) for j in range(k1)]); gc_ = np.array([[(j, i), (j + 1, i), (j + 1, i + 1), (j, i + 1)] for i in range(k2) for j in range(k1)]) * 1.6
            f_, gc_ = orient(v, f_, gc_, lambda c: c_ + unit((c - c_) - ((c - c_) @ n_)[:, None] * n_) * .0030); ev.append((v, f_, gc_))
    add(ev, 85, "eyelets")
    # sock / rib tube from inside the shoe up into the trouser cuff
    P = np.array([[[.1045 + .0345 * math.sin(x), .006 - .0425 * math.cos(x) * (1.0 if math.cos(x) > 0 else .95), z] for x in np.arange(20) * 2 * np.pi / 20] for z in (.060, .085, .105, .125)]); v = P.reshape(-1, 3); f_ = grid_faces(4, 20, True); gc_ = grid_gc(P, True); f_, gc_ = orient(v, f_, gc_, lambda c: np.stack([0 * c[:, 0] + .103, 0 * c[:, 0] + .004, c[:, 2]], 1))
    parts.append(G(v, f_, gc_, np.full(len(f_), 86), None, "sock"))
    for g in parts:
        z, y = g.V[:, 2], g.V[:, 1]; f_ = ss(.140, .085, z) if g.kind == "sock" else np.ones(len(z)); t_ = ss(-.110, -.165, y); g.W = {"LowerLeg.L": 1 - f_, "Foot.L": f_ * (1 - t_), "Toes.L": f_ * t_}
    return parts


def turn_in(g, which, up, depth=.035, off=.0035):
    """Folded-in inner side of a hem or cuff, so nobody can look through the cloth from below."""
    out = []; N = vnormals(g.V, triangulate(g.V, g.F)[0])
    for l in boundary_loops(g.F):
        m = g.V[l].mean(0)
        if not which(m): continue
        u = np.asarray(up(m), float); n = unit(N[l] - (N[l] @ u)[:, None] * u); k = len(l); P = np.stack([g.V[l], g.V[l] - n * off - u * .0008, g.V[l] - n * (off + .0015) + u * depth]); V = P.reshape(-1, 3); F = grid_faces(3, k, True); GC = grid_gc(P, True)
        F, GC = orient(V, F, GC, lambda c: m + ((c - m) @ u)[:, None] * u); F, GC = F[:, ::-1], GC[:, ::-1]; W = {b: np.tile(w[l], 3) for b, w in g.W.items()}
        fc = g.V[g.F].mean(1); p = g.panel[np.argmin(np.linalg.norm(fc - g.V[l[0]], axis=1))]; out.append(G(V, F, GC, np.full(len(F), p), W, g.kind))
    return out


def mirror(g):
    W = {k[:-2] + ".R" if k.endswith(".L") else k: v for k, v in g.W.items()}; m = G(g.V * [-1, 1, 1], g.F[:, ::-1], g.GC[:, ::-1], g.panel, W, g.kind); m.UV = g.UV[:, ::-1] if g.UV is not None else None; return m


def build_parts(rs):
    """All garment parts on the cached simulation."""
    d = dict(np.load(CACHE)); RW = rig_weights() if os.path.exists(os.path.join(ch.MH_DIR, "rigs")) else dict(np.load(os.path.join(TEX_DIR, "rig_weights.npz")))
    if not os.path.exists(os.path.join(TEX_DIR, "rig_weights.npz")): np.savez_compressed(os.path.join(TEX_DIR, "rig_weights.npz"), **{k: v.astype(np.float32) for k, v in RW.items()})
    h = hoodie_part(d, RW); hood = hood_part(h, h.V, h.W, d); pk = pocket_part(h); cl, cr = cord_part(rs, "CordL", 1, (h, hood)), cord_part(rs, "CordR", -1, (h, hood))
    top = [h, hood, pk, cl, cr, eyelet_part(cl.eye, 1), eyelet_part(cr.eye, -1)] + turn_in(h, lambda m: m[2] < 1.0 or abs(m[0]) > .5, lambda m: (0, 0, 1) if m[2] < 1 else (-np.sign(m[0]), 0, 0))
    import cargo_hoodie
    return top, cargo_hoodie.cargo_parts(rs, RW), shoe_parts()


# ------------------------------------------------------------------------------------------------ painting
def borders(g, p):
    """Border chains of a panel in garment coordinates: list of (points, closed)."""
    U = np.round(g.GC[g.panel == p], 2); A = U.reshape(-1, 2); B = np.roll(U, -1, 1).reshape(-1, 2); key = lambda q: (round(float(q[0]), 1), round(float(q[1]), 1)); E = {}
    for a, b in zip(A, B):
        ka, kb = key(a), key(b)
        if ka != kb: E[(ka, kb)] = E.get((ka, kb), 0) + 1
    nx = {}
    for (a, b), n in E.items():
        if (b, a) not in E: nx.setdefault(a, []).append(b)
    out = []
    while nx:
        a = next(iter(nx)); ch_ = [a]
        while ch_[-1] in nx:
            l = nx[ch_[-1]]; b = l.pop(); 
            if not l: del nx[ch_[-1]]
            ch_.append(b)
            if b == a: break
        out.append(np.array(ch_))
    return out


def seam_field(g, p, UVq):
    """Distance (mm) to the panel border and arc length along it for garment coordinates UVq."""
    from scipy.spatial import cKDTree
    pts, arc = [], []; o = 0
    for c in borders(g, p):
        s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(c, axis=0), axis=1))]); n = max(int(s[-1] / .6), 2); q = np.linspace(0, s[-1], n); pts.append(np.stack([np.interp(q, s, c[:, 0]), np.interp(q, s, c[:, 1])], 1)); arc.append(q + o); o += s[-1] + 50
    d, i = cKDTree(np.concatenate(pts)).query(UVq, distance_upper_bound=40, workers=2); a = np.append(np.concatenate(arc), 0)[i]; return np.minimum(d, 40).astype(np.float32), a.astype(np.float32)


def curve_seams(t, k, R, fields):
    """Seams as smooth curves on the rest pose: fields = [(signed distance mm, arc mm, valid mask)]; nearest one wins."""
    m = t.own == k; d = np.full(m.sum(), 40, np.float32); a = np.zeros(m.sum(), np.float32)
    for f, s_, ok in fields(R):
        f = np.where(ok, np.abs(f), 40); q = f < d; d[q] = f[q]; a[q] = s_[q]
    t.d[m] = d; t.a[m] = a


def perim(R, rx, ry, cy):
    """Arc length (mm) around an oval cross section."""
    a = np.linspace(-np.pi, np.pi, 721); p = 2.35; r = 1 / (np.abs(np.sin(a) / rx) ** p + np.abs(np.cos(a) / ry) ** p) ** (1 / p); q = np.stack([r * np.sin(a), -r * np.cos(a)], 1); s_ = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))]) * 1000
    return np.interp(np.arctan2(R[:, 0], -(R[:, 1] - cy)), a, s_)


def hoodie_seams(R):
    x, y, z = R.T; ax = np.abs(x); arm = np.arctan2(y, z - 1.44); arc = arm * 75; ah = .205 + .010 * np.cos(arm)
    yield (ax - ah) * 1000, arc, np.hypot(y, z - 1.44) < .121                                                          # armhole
    yield (y - np.interp(z, [.9, 1.3], [.004, .010])) * 1000, z * 1000, (z < 1.345) & (ax < .24) & (ax > .1)      # side seam
    yield np.where(z < 1.44, y * 1000, 99), ax * 1000, (ax > .205) & (z < 1.44)                          # underside of the sleeve
    yield (ax - CUFF_IN - .002) * 1000, arm * 36, ax > .5
    yield (z - HEM_TOP + .002) * 1000, perim(R, .19, .134, .004), z < 1.1
    yield (y - (.030 - .10 * np.clip(ax - .09, 0, 1))) * 1000, ax * 1000, (z > 1.45) & (ax < .205) & (ax > .08)     # shoulder


def stitch(d, a, at, pitch=3.0, w=.42):
    """Row of stitches `at` mm from the seam: (height 0..1, thread mask)."""
    f = (a / pitch) % 1.0; x = (f - .5) / .41; y = (d - at) / w; m = np.clip(1 - x ** 4, 0, 1) * np.clip(1 - y * y, 0, 1); return np.sqrt(m), ss(.10, .45, m)


def knit(u, v, w=2.0, c=1.55):
    """Right side of a jersey: columns of V shaped stitches."""
    x = np.abs(((u / w) % 1.0) - .5) * 2; y = (v / c + .55 * x) % 1.0; return np.sqrt(np.clip(1 - (2 * y - 1) ** 2, 0, 1)) * np.sqrt(np.clip(1 - (2 * x - 1) ** 2 * .9, 0, 1))


def ribs(u, period=4.2):
    return np.clip(.5 + .62 * np.cos(2 * np.pi * u / period), 0, 1) ** .7


def twill(u, v, p=1.9):
    a = ((u + v) / p) % 1.0; b = ((u - v * 1.0) / (p * .5)) % 1.0; return np.sqrt(np.clip(1 - (2 * a - 1) ** 2, 0, 1)) * (.82 + .18 * np.sin(2 * np.pi * b))


class Set:
    """All parts of one texture set in one raster, with everything the painters need per texel."""
    def __init__(self, parts, size, S, occ):
        self.parts = parts; self.S = S; Vs, Ts, UVs, GCs, own, pan = [], [], [], [], [], []; o = 0
        for k, g in enumerate(parts):
            T, TU, TG = triangulate(g.V, g.F, g.UV, g.GC); g.T, g.TU = T, TU; fs = np.arange(len(g.F)); Fp, = triangulate(g.V, g.F); pid = np.repeat(g.panel[:, None], 4, 1); _, P4 = triangulate(g.V, g.F, pid)
            Vs.append(g.V); Ts.append(T + o); UVs.append(TU); GCs.append(TG); own.append(np.full(len(T), k)); pan.append(P4[:, 0]); o += len(g.V)
        self.V = np.concatenate(Vs); self.T = np.concatenate(Ts); self.UV = np.concatenate(UVs); self.pan = np.concatenate(pan); own = np.concatenate(own)
        R = self.R = tk.Raster(self.UV, self.T, size); self.P = R.interp(self.V); self.gc = R.corner(np.concatenate(GCs)); self.own = own[R.tid]; self.panel = self.pan[R.tid]
        print("   texels", len(self.P), "%.2f mm/texel" % (S / size))
        N = []
        ao = []
        for g in parts:
            N.append(vnormals(g.V, g.T)); ao.append(g.ao if getattr(g, "ao", None) is not None else ch.ao_vertices(g.V, g.T, occ=occ, rays=48, dist=.11))
        self.N = np.concatenate(N); self.ao = R.interp(np.concatenate(ao)); n = len(self.P); self.h = np.zeros(n, np.float32); self.c = np.zeros((n, 3), np.float32); self.ro = np.full(n, .85, np.float32); self.metal = np.zeros(n, np.float32); self.occ = np.clip(self.ao, 0, 1); self.cav = np.zeros(n, np.float32)
        self.d = np.full(n, 40, np.float32); self.a = np.zeros(n, np.float32)
        for k, g in enumerate(parts):
            for p in np.unique(g.panel):
                m = (self.own == k) & (self.panel == p)
                if m.any(): self.d[m], self.a[m] = seam_field(g, p, self.gc[m])
        self.R0 = R.interp(np.concatenate([getattr(g, "rest", g.V) for g in parts]))
        for k, g in enumerate(parts):
            if g.kind == "hoodie": curve_seams(self, k, self.R0[self.own == k], hoodie_seams)
        self.nx = np.zeros((n, 2), np.float32); self.high()

    def high(self):
        """Folds of the dense simulation that the game mesh cannot hold: tangent space offset + cavity."""
        R = self.R
        for k, g in enumerate(self.parts):
            hi = getattr(g, "hi", None)
            if hi is None: continue
            F2, _, U2 = upsample_uv(g.F, g.GC, g.UV, len(g.V)); T2, TU2 = triangulate(hi, F2, U2); R2 = tk.Raster(TU2, T2, R.size); A = adjacency(len(hi), F2); Nh = vnormals(hi, T2)
            sm = relax(hi, A, 14, .5); cv = ((sm - hi) * Nh).sum(1) * 1000; sm2 = relax(hi, A, 3, .5); cv2 = ((sm2 - hi) * Nh).sum(1) * 1000
            nh = R2.image(R2.interp(Nh), 4)[R.mask]; c1 = R2.image(R2.interp(cv), 4)[R.mask]; c2 = R2.image(R2.interp(cv2), 4)[R.mask]
            # tangent frame of the game mesh, averaged per (vertex, panel)
            T = g.T; U = g.TU; P = g.V[T]; e1, e2 = P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]; d1, d2 = U[:, 1] - U[:, 0], U[:, 2] - U[:, 0]; det = d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]; det = np.where(np.abs(det) < 1e-12, 1e-12, det)[:, None]
            tu = unit((e1 * d2[:, 1:] - e2 * d1[:, 1:]) / det); off = sum(len(q.T) for q in self.parts[:k]); pid = self.pan[off:off + len(T)]; key = T + pid[:, None].astype(np.int64) * 10 ** 7; u, inv = np.unique(key, return_inverse=True); inv = inv.reshape(-1, 3)
            tv = np.zeros((len(u), 3)); [np.add.at(tv, inv[:, j], tu) for j in range(3)]; tc = unit(tv)[inv]; nc = vnormals(g.V, T)[T]
            m = self.own == k; full = np.zeros((len(self.T), 3, 3)); full[off:off + len(T)] = tc; tt = R.corner(full)[m]; full[off:off + len(T)] = nc; nn = R.corner(full)[m]; nn /= np.maximum(np.linalg.norm(nn, axis=1, keepdims=True), 1e-6)
            tt = tt - nn * (tt * nn).sum(1, keepdims=True); tt /= np.maximum(np.linalg.norm(tt, axis=1, keepdims=True), 1e-6); bb = np.cross(nn, tt); q = nh[m]; z = np.clip((q * nn).sum(1), .35, 1)
            self.nx[m] = np.stack([(q * tt).sum(1) / z, (q * bb).sum(1) / z], 1); self.cav[m] = np.clip(c1[m] * .16 + c2[m] * .5, -1, 1)

    def finish(self, outdir, name):
        R = self.R; occ = np.clip(self.occ * (1 - .32 * np.clip(self.cav, 0, 1)), 0, 1); n = R.normal(self.h, self.V) * 2 - 1; b = R.image(self.nx)
        nx, ny = n[..., 0] / n[..., 2] + b[..., 0], n[..., 1] / n[..., 2] + b[..., 1]; q = np.stack([nx, ny, np.ones_like(nx)], -1); q /= np.linalg.norm(q, axis=-1, keepdims=True)
        tk.save_set(outdir, name, R, self.V, np.clip(self.c, 0, 1), np.clip(self.ro, .04, 1), occ, self.h, self.metal, normal=q * .5 + .5)

    def part(self, a, b):
        """Views on the texels a..b: painting in slices keeps the memory small."""
        import copy
        t = copy.copy(self)
        for k in ("P", "gc", "own", "panel", "ao", "h", "c", "ro", "metal", "occ", "cav", "d", "a", "R0", "nx"): setattr(t, k, getattr(self, k)[a:b])
        return t

    def kind(self, *k):
        return np.isin(self.own, [i for i, g in enumerate(self.parts) if g.kind in k])


WHITE = C(230, 227, 220)


def cloth_base(t, m, seed=100):
    """Shared fibre look: knit relief, melange threads, pilling. Returns helpers for the texels m."""
    P = t.P[m]; u, v = t.gc[m].T; wob = .35 * noise(P, 9, seed); return P, u + wob, v + .5 * wob


def paint_hoodie(parts, S, size, occ, outdir=TEX_DIR):
    t = Set(parts, size, S, occ); n = len(t.P); P = t.P; u, v = t.gc.T
    big, med, sml, fib = fbm(P, 60, 3, seed=101), fbm(P, 9, 3, seed=102), noise(P, 1.3, 103), noise(P, .7, 104)
    wu, wv = u + .30 * noise(P, 10, 105), v + .22 * noise(P, 12, 106); panel = t.panel
    k = knit(wu, wv); R0 = t.R0; ax0 = np.abs(R0[:, 0]); hk = t.kind("hoodie"); cuf = hk & (ax0 > CUFF_IN + .002); hem = hk & (R0[:, 2] < HEM_TOP - .002) & (ax0 < .4); rib = cuf | hem; ru = np.where(cuf, np.arctan2(R0[:, 1], R0[:, 2] - 1.441) * 33.5, perim(R0, .19, .134, .004)); cloth = t.kind("hoodie", "hood", "pocket"); lining = panel == 20
    h = .17 * k + .05 * med + .030 * sml; rb = ribs(ru, 2 * np.pi * 33.5 / 48); h = np.where(rib, .62 * rb + .07 * knit(ru, wv, 2.19, 1.5), h)
    # fleece inside of the hood: short brushed loops instead of stitches
    fl = noise(P, 1.9, 107) + .6 * noise(P, 1.1, 108); h = np.where(lining, .14 * fl, h)
    d, a = t.d, t.a; col = np.tile(WHITE, (n, 1)) * (1 + .009 * big + .010 * med + .020 * (k - .55) * (~rib) + .022 * fib)[:, None]
    col = np.where(rib[:, None], col * (.86 + .15 * rb)[:, None], col); col = np.where(lining[:, None], mix(col, C(212, 207, 197), np.full(n, .6)) * (1 + .05 * fl)[:, None], col)
    grey = ss(1.9, 2.6, noise(P * [1, 1, 1], 1.5, 109)); col = mix(col, C(184, 181, 174), grey * .22)                      # single darker fibres
    pil = ss(2.2, 3.0, noise(P, 3.0, 110)); h += .22 * pil * (~rib); ro = .90 + .03 * med - .04 * k
    # ---- seams: folded edge, needle pull, two rows of stitches
    sew = cloth & ~lining; puff = np.exp(-((d - 1.9) / 1.3) ** 2) * .30 - np.exp(-(d / .55) ** 2) * .75; pull = .5 + .5 * np.cos(2 * np.pi * a / 3.0); h += np.where(sew, puff - .10 * np.exp(-((d - 3.2) / .9) ** 2) - .10 * np.exp(-((d - 7.4) / .9) ** 2) + .05 * pull * np.exp(-((d - 5) / 4) ** 2), 0)
    s1, m1 = stitch(d, a, 3.2); s2, m2 = stitch(d, a + 1.4, 7.4); only1 = rib
    st = np.maximum(s1, np.where(only1, 0, s2)) * sew; sm = np.maximum(m1, np.where(only1, 0, m2)) * sew; h = h * (1 - sm * .7) + st * .34
    col = mix(col, C(238, 235, 228), sm * .85); ro = mix(ro, .62, sm); gap = np.exp(-(d / .45) ** 2) * sew; col = col * (1 - .42 * gap - .06 * np.exp(-((d - 3.2) / 1.2) ** 2) * sew * (1 - sm))[:, None]
    t.occ *= 1 - .45 * gap - .10 * (1 - k) * (~rib) * cloth - .30 * (1 - rb) * rib
    # ---- hood: channel of the drawstring along the edge, one row of stitches
    hd = t.kind("hood"); g = next(x for x in parts if x.kind == "hood"); row = np.zeros(n, np.float32); off = sum(len(q.T) for q in parts[:parts.index(g)]); rr = np.repeat(g.row[:, None], 4, 1); _, r3 = triangulate(g.V, g.F, rr); rc = np.zeros(len(t.T)); rc[off:off + len(r3)] = r3[:, 0]; row = rc[t.R.tid]
    vv = v[hd]; zero = v[hd & (panel != 20)].min() if (hd & (panel != 20)).any() else 0; dc = np.full(n, 99.); dc[hd] = np.abs(vv - zero) - 24; s3, m3 = stitch(dc + 5, u, 5.0); m3 = m3 * hd * (~lining); h = h + .30 * s3 * hd * (~lining) - .12 * np.exp(-(dc / 1.0) ** 2) * hd * (~lining) + .25 * np.exp(-((dc + 12) / 6) ** 2) * hd * (~lining); col = mix(col, C(238, 235, 228), m3 * .8)
    # ---- pocket: openings with a rib facing
    pk = t.kind("pocket"); pg = next(x for x in parts if x.kind == "pocket")
    # woven label at the lower right of the pocket
    uu, vvv = u[pk], v[pk]; cx, cy = uu.max() - 34, vvv.min() + 26; lx, ly = np.abs(u - cx), np.abs(v - cy); lab = pk & (lx < 10) & (ly < 6.5); col = np.where(lab[:, None], C(38, 38, 42) * (1 + .15 * twill(u, v, 1.0))[:, None], col); logo = lab & (((np.abs(ly - 2.2) < .55) & (lx < 6.5)) | ((np.abs(lx - 2.5) < .6) & (ly < 2.2))); col = np.where(logo[:, None], C(210, 206, 196), col); h = np.where(lab, .55 + .06 * twill(u, v, 1.0), h); ro = np.where(lab, .55, ro)
    # ---- light wear: cuffs, hem and pocket openings are a little greyer
    z = P[:, 2]; x = np.abs(P[:, 0]); wear = np.clip(ss(.62, .69, x) * .8 + ss(.96, .90, z) * .55 + pk * ss(.07, .125, x) * ss(1.02, 1.06, z) * .9 + ss(.55, .45, x) * ss(.40, .46, x) * ss(0, .05, P[:, 1]) * .45, 0, 1) * np.clip(.55 + .45 * fbm(P, 22, 3, seed=111), 0, 1)
    col = mix(col, col * C(226, 219, 207)[None], wear * .42 * cloth)
    shade = np.clip(1 - t.occ, 0, 1); col = col * (1 - shade[:, None] * np.array([.10, .115, .135], np.float32) * cloth[:, None]); cavd = np.clip(t.cav, 0, 1) * cloth; col = col * (1 - cavd[:, None] * np.array([.055, .062, .072], np.float32))
    # ---- drawstrings: round braid; metal tips and eyelets
    cd = t.kind("cord"); ey = t.kind("eyelet"); circ = 2 * np.pi * 2.9; s_ = u / circ * 2 * np.pi; br = np.maximum(np.sin(4 * s_ + v * 1.75), np.sin(4 * s_ - v * 1.75)); tip = np.isin(panel, [41, 43])
    h = np.where(cd, .30 * br, h); col = np.where(cd[:, None], C(214, 210, 201) * (.84 + .16 * br)[:, None] * (1 + .04 * fib)[:, None], col); ro = np.where(cd, .78, ro); t.occ = np.where(cd, (.80 + .2 * np.clip(br, 0, 1)) * t.ao, t.occ)
    met = tip | ey; scr = noise(P * [1, 1, .15], 1.6, 112); col = np.where(met[:, None], C(168, 166, 162) * (1 + .05 * scr)[:, None], col); ro = np.where(met, np.clip(.30 + .07 * scr + .05 * med, .15, .6), ro); ring = np.exp(-(((v - v[tip].max()) + 3.0) / .6) ** 2) if tip.any() else 0; h = np.where(met, .015 * scr - .35 * ring * tip, h); t.metal = np.where(met, 1.0, 0).astype(np.float32); t.occ = np.where(met, t.ao, t.occ)
    t.h, t.c, t.ro = h.astype(np.float32), col.astype(np.float32), ro.astype(np.float32); t.finish(outdir, "Hoodie"); return t


def paint_bandana(t, col, h, ro, fib, med):
    """Cotton print; changes col, h and ro in place."""
    bn = t.kind("bandana"); n = len(t.P); u, v = t.gc.T; panel = t.panel; c_, h_, r_ = col, h, ro
    if not bn.any(): return
    # ---- bandana: cotton print
    pu = np.where(panel == 71, -u, u); q = np.stack([pu, v], 1); c0 = C(112, 36, 33); w_ = C(222, 214, 198)
    cell = 31.; gx, gy = pu / cell, v / cell + .5 * (np.floor(pu / cell) % 2); fx, fy = (gx % 1 - .5) * cell, (gy % 1 - .5) * cell; an = np.arctan2(fy, fx); r = np.hypot(fx, fy)
    drop = np.hypot(fx * 1.25, fy + 2.5 * np.cos(fx * .35)); pr = (np.abs(drop - 7.5) < .75) | ((np.abs(drop - 4.6) < .6) & (np.sin(an * 7) > -.2)) | (drop < 1.7) | ((np.abs(r - 11.6) < .7) & (np.sin(an * 10) > .25)); hx, hy = fx + np.sign(-fx) * cell / 2, fy + np.sign(-fy) * cell / 2; pr |= np.hypot(hx, hy) < 1.4
    bd = t.d; pr = np.where(bd < 9, (np.abs(bd - 7.5) < .7) | ((np.abs(bd - 4.5) < 1.0) & (np.sin(t.a * 1.3) > .2)), pr); wv_ = .5 + .5 * np.sin(2 * np.pi * u / 1.3) * np.sin(2 * np.pi * v / 1.3)
    col = np.where(bn[:, None], mix(np.tile(c0, (n, 1)), w_, pr * .88) * (.92 + .10 * wv_)[:, None] * (1 + .04 * fib)[:, None], col); h = np.where(bn, .06 * wv_ + .03 * med, h); ro = np.where(bn, .82, ro); hs, hm = stitch(bd, t.a, 2.4, 2.6, .4); h += np.where(bn, .14 * hs, 0); col = np.where((bn & (hm > .5))[:, None], C(150, 70, 62), col)
    c_[bn], h_[bn], r_[bn] = col[bn], h[bn], ro[bn]


def paint_shoes(parts, S, size, occ, outdir=TEX_DIR):
    t = Set(parts, size, S, occ); P = t.P; n = len(P); u, v = t.gc.T; x, y, z = P.T; panel = t.panel; d, a = t.d, t.a
    big, med, sml, gr = fbm(P, 40, 3, seed=141), fbm(P, 7, 3, seed=142), noise(P, 1.6, 143), noise(P, .9, 144); h = .03 * med; col = np.tile(C(228, 226, 221), (n, 1)); ro = np.full(n, .5)
    up = panel == 82; Yc = y * 1000; X = (x - .1035) * 1000
    # zones of the upper: toe box in mesh, white leather overlays, black heel counter, suede mudguard
    zt = np.interp(Yc, [-218, -190, -150, -100, -50, 0, 50, 82], [30, 41, 44, 40, 36, 38, 52, 58]) + 2.0 * np.sin(Yc * .055); mud = z * 1000 - zt                         # < 0: mudguard
    eye_ = 30 - np.abs(X) + .0; stay = ss(-135, -128, Yc) * 0
    ey0 = np.interp(Yc, [-135, -128, -60, -40], [0, 25, 31, 36]); dstay = np.abs(X) - ey0; stay_m = (Yc > -131) & (Yc < -36) & (dstay < 0) & (z > .05)
    hc = (Yc - 30) * .9 + (z * 1000 - 60) * -.25; heel_m = hc > 0; sw = np.abs((z * 1000 - 38) - (Yc + 95) * .62) ; stripe = (Yc > -78) & (Yc < -18)
    # mesh: small hexagonal holes
    hx, hy = u / 2.6, v / 2.25; row_ = np.floor(hy); fx = (hx + .5 * (row_ % 2)) % 1 - .5; fy = hy % 1 - .5; hole = ss(.36, .22, np.hypot(fx, fy * .9)); mesh_m = up & (mud > 0) & ~stay_m & ~heel_m
    lea = .05 * sml + .05 * gr + .06 * np.abs(med) ; h = np.where(up, lea, h); h = np.where(mesh_m, -.42 * hole + .05 * gr, h); col = np.where(mesh_m[:, None], mix(np.tile(C(214, 212, 207), (n, 1)), C(92, 91, 92), hole * .80), col); ro = np.where(mesh_m, .80, ro); t.occ = np.where(mesh_m, t.occ * (1 - .5 * hole), t.occ)
    ms = up & (mud <= 0); col = np.where(ms[:, None], C(224, 221, 214) * (1 + .03 * med + .02 * gr)[:, None], col); ro = np.where(ms, .46 + .06 * med + .05 * sml, ro); col = np.where((up & heel_m & (mud > 0))[:, None], C(36, 37, 41) * (1 + .12 * sml)[:, None], col); ro = np.where(up & heel_m & (mud > 0), .62 + .06 * sml, ro); ss_ = up & stay_m; col = np.where(ss_[:, None], C(36, 37, 41) * (1 + .10 * sml)[:, None], col); ro = np.where(ss_, .55 + .06 * sml, ro)
    # side stripe
    qe = Yc - (-58 + .95 * np.clip(z * 1000 - 34, 0, 60) + 9 * np.sin((z * 1000 - 34) * .07)); bar = up & (mud > -.5) & (qe > 0) & ~stay_m & ~heel_m
    gx, gy = Yc / 5.2, z * 1000 / 5.2; ox, oy = (gx + .5 * (np.floor(gy) % 2)) % 1 - .5, gy % 1 - .5; pun = ss(1.15, .75, np.hypot(ox, oy) * 5.2 * (1 + .035 * np.clip(qe - 8, 0, 60))) * ss(5, 7, qe) * ss(5, 7, mud) * bar; rimq = np.exp(-(qe / .6) ** 2) * up * (mud > 0) * ~stay_m * ~heel_m
    col = np.where(bar[:, None], C(104, 105, 82) * (1 + .05 * med + .05 * gr)[:, None], col); col = mix(col, C(34, 34, 30), np.clip(pun * .9 + rimq * .5, 0, 1)); ro = np.where(bar, .74 + .05 * gr, ro); h = np.where(bar, .32 + .05 * gr - .5 * pun, h); sq_, mq_ = stitch(np.where(bar, qe, 9), z * 1100, 2.2, 2.6, .42); h += .24 * sq_; col = mix(col, C(168, 164, 142), mq_ * .8)
    # overlay thickness, edges and stitching for every zone boundary
    def boundary(dist, side=1):
        nonlocal h, col
        e = dist * side; h += np.where(up, .55 * ss(.5, -.5, dist) * (side > 0) + .55 * ss(-.5, .5, dist) * (side < 0), 0); s_, m_ = stitch(-e, u + v * .4, 2.4, 2.6, .42); h += np.where(up, .26 * s_ - .12 * np.exp(-((-e - 2.4) / .7) ** 2), 0); return m_ * up, np.exp(-(dist / .5) ** 2) * up
    m1, g1 = boundary(mud); m2, g2 = boundary(np.where((Yc > -140) & (Yc < -30) & (z > .045), dstay, 9)); m3, g3 = boundary(-hc * 1.1 + 0, 1); m2 = m2 * (mud > 0); m3 = m3 * (mud > 0)
    col = mix(col, C(188, 185, 178), m1 * .8); col = mix(col, C(150, 150, 152), np.clip(m2 + m3, 0, 1) * .8); gg = np.clip(g1 + g2 * (mud > 0) + g3 * (mud > 0), 0, 1); col *= (1 - .45 * gg)[:, None]; t.occ *= 1 - .4 * gg
    cr = up & (Yc < -100) & (Yc > -165); crease = np.exp(-(noise(P * [.25, 1, .6], 9, 145) / .16) ** 2); h += np.where(cr, -.16 * crease * ss(-165, -150, Yc) * ss(-100, -115, Yc), 0)
    row_u = panel == 82; coll = row_u & (z > .088) & (Yc > -45); pad = coll & ~stay_m; kn = knit(u, v, 2.0, 1.6); inner = row_u & (v < v[row_u].min() + 46); h = np.where(inner, .10 * kn, h); col = np.where(inner[:, None], C(44, 45, 50) * (.85 + .2 * kn)[:, None], col); ro = np.where(inner, .88, ro)
    # tongue, laces, eyelets, sock
    tg = panel == 83; h = np.where(tg, .12 * kn, h); col = np.where(tg[:, None], C(44, 45, 50) * (.82 + .25 * kn)[:, None], col); ro = np.where(tg, .86, ro)
    lc = panel == 84; br = np.maximum(np.sin(u * 2.0 + v * 1.9), np.sin(u * 2.0 - v * 1.9)); h = np.where(lc, .16 * br, h); col = np.where(lc[:, None], C(232, 230, 225) * (.84 + .14 * br)[:, None], col); ro = np.where(lc, .80, ro); el = panel == 85; col = np.where(el[:, None], C(60, 60, 64), col); ro = np.where(el, .34, ro); t.metal = np.where(el, 1, 0).astype(np.float32); h = np.where(el, 0, h); sk = panel == 86; rb = ribs(u, 3.6); h = np.where(sk, .4 * rb, h); col = np.where(sk[:, None], C(38, 39, 43) * (.72 + .34 * rb)[:, None], col); ro = np.where(sk, .88, ro)
    # midsole: foam with a fine pebble, a groove and a dark line; outsole: rubber lugs
    md = panel == 80; zz = z * 1000; peb = noise(P, 1.2, 146); gro = np.exp(-((zz - 11.5 - ss(-150, -215, Yc) * 6) / .8) ** 2); rid = (np.abs(zz - 20) < 4.5) & (Yc > 5); h = np.where(md, .07 * peb - .7 * gro + np.where(rid, .30 * np.sin(Yc * 1.6), 0), h); col = np.where(md[:, None], C(226, 223, 216) * (1 + .025 * med)[:, None], col); col = np.where(md[:, None], mix(col, C(40, 40, 44), ss(5.2, 4.4, zz - ss(-150, -215, Yc) * 8.5)), col); ro = np.where(md, .58 + .05 * med + .06 * peb * .5, ro); col *= (1 - .35 * gro * md)[:, None]; t.occ *= 1 - .35 * gro * md
    ou = panel == 81; lug = np.minimum(np.abs((Yc + np.abs(X) * .45) % 9 - 4.5), 2.6) / 2.6; h = np.where(ou, 1.3 * ss(.25, .6, lug), h); col = np.where(ou[:, None], C(42, 42, 45) * (.78 + .24 * lug)[:, None], col); ro = np.where(ou, .72, ro); t.occ = np.where(ou, t.occ * (.55 + .45 * ss(.2, .6, lug)), t.occ)
    dirt = np.clip(ss(22, 2, zz) * .8 + .5 * ss(-170, -215, Yc) * ss(40, 20, zz), 0, 1) * np.clip(.45 + .55 * fbm(P, 9, 4, seed=147), 0, 1); col = mix(col, C(128, 116, 100), dirt * .34 * (~ou)); scuff = ss(1.7, 2.3, noise(P * [1, .35, 1], 4, 148)) * (md | ms); col = mix(col, C(120, 114, 106), scuff * .35); ro = ro + .10 * dirt + .1 * scuff
    sh = 1 - np.clip(t.occ, 0, 1); col = col * (1 - .30 * sh)[:, None]; t.h, t.c, t.ro = h.astype(np.float32), col.astype(np.float32), ro.astype(np.float32); t.finish(outdir, "Shoes"); return t


if __name__ == "__main__" and "--sim" in sys.argv:
    todo = [a for a in sys.argv if a in ("hoodie", "hood")] or ["hoodie", "hood"]
    simulate(todo)
    if "hood" in todo or "hoodie" in todo: simulate_hood()
