"""Hoodie guy, part 3: baggy camouflage cargo trousers.  The pattern is a real trouser block (front and back panel per leg,
dropped crotch) that is longer than the leg; Blender's cloth solver lets the surplus buckle and stack on the sneakers.
Result cached in textures_hoodie/cargo.npz; redo it with `python3 cargo_hoodie.py --sim`."""
import os, sys, math
import bpy  # first: provides mathutils
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path: sys.path.insert(0, HERE)
import character_hoodie as ch
import outfit_hoodie as of
import texkit_hoodie as tk
from character_hoodie import catmull, triangulate, vnormals, unit, C, TEX_DIR, OUT_TEX
from texkit_hoodie import ss, mix, noise, fbm
from outfit_hoodie import G, adjacency, relax, grid_faces, grid_gc, orient, normalise, nearest_weights, patch

CACHE = os.path.join(TEX_DIR, "cargo.npz")
KO, KI = 28, 12                     # columns: outside of the leg (front centre .. side .. back centre) and inside of the leg
NP, NL = 11, 58                     # rows: waist .. crotch, crotch .. ankle
WAIST, CROTCH, HEM = 1.022, .782, .100
LEN = .790                          # cloth length of the inseam; the leg is only CROTCH - HEM long, the rest stacks up
T_FL, T_FR, T_BL, T_BR = 50, 51, 52, 53


def _ring_leg(t):
    """Centre and radii of the leg tube; t = 0 crotch .. 1 hem."""
    f = lambda *v: np.interp(t, [0, .18, .45, .70, .90, .965, 1], v)
    return f(.1150, .1130, .1110, .1110, .1085, .1045, .1035), f(-.006, -.004, .004, .010, .010, .008, .006), f(.1045, .1000, .0930, .0920, .0850, .0580, .0530), f(.1260, .1120, .0900, .0880, .0900, .0730, .0680), f(.1260, .1160, .1060, .1040, .0980, .0730, .0680)


def rows_t():
    """Row positions along the inseam, 0..1 in cloth length: coarse on the thigh, fine where the cloth stacks."""
    d = np.interp(np.arange(NL), [0, NL * .30, NL * .48, NL - 5, NL - 1], [1.55, 1.45, .92, .86, .70]); return np.concatenate([[0], np.cumsum(d)]) / d.sum()


def pattern():
    """Quad mesh of both legs: (start shape, rest lengths shape, faces, row info). Vertices are shared, panels come later."""
    th = np.linspace(0, math.pi, KO + 1); V, R, key = [], [], {}; t = rows_t(); n_up = NP
    def add(k, p, r): key[k] = len(V); V.append(p); R.append(r)
    sup = lambda a, rx, ry, p=2.3: (1 / (abs(math.sin(a) / rx) ** p + abs(math.cos(a) / ry) ** p) ** (1 / p))
    # ---- pelvis rings, row 0 = waist; side +1 = his left
    for i in range(n_up + 1):
        v = i / n_up; z = WAIST + (CROTCH - WAIST) * v
        rx = np.interp(z, [.78, .84, .89, .93, 1.02], [.2240, .2080, .1850, .1780, .1680]); ry0 = np.interp(z, [.78, .84, .89, .93, 1.02], [.1300, .1290, .1230, .1200, .1130]); ry1 = np.interp(z, [.78, .84, .89, .93, 1.02], [.1260, .1300, .1260, .1210, .1180])
        for s in (1, -1):
            for j, a in enumerate(th):
                if s < 0 and j in (0, KO): continue
                ry = ry0 if math.cos(a) > 0 else ry1; r = sup(a, rx, ry); p = np.array([s * r * math.sin(a), .004 - r * math.cos(a), z]); add(("p", i, s, j), p, p)
    f = []
    P = lambda i, s, j: key[("p", i, s if j not in (0, KO) else 1, j)]
    for i in range(n_up):
        for s in (1, -1):
            for j in range(KO): q = (P(i, s, j), P(i, s, j + 1), P(i + 1, s, j + 1), P(i + 1, s, j)); f.append(q if s > 0 else q[::-1])
    # ---- crotch seam: from the front centre underneath to the back centre, shared by both legs
    a, b = np.array(V[P(n_up, 1, 0)]), np.array(V[P(n_up, 1, KO)])
    for k in range(1, KI):
        u = k / KI; p = b + (a - b) * u; p = p + [0, 0, -.034 * math.sin(math.pi * u) ** .8]; add(("c", k), p, p)
    M = KO + KI                       # ring of a leg: 0..KO outside, then back .. front along the inseam
    def L(i, s, j):
        j %= M
        if i == 0: return P(n_up, s, j) if j <= KO else key[("c", j - KO)]
        return key[("l", i, s, j)]
    # angle of every column on the leg tube: front centre sits at the inner front
    ang = np.concatenate([np.linspace(-.62, math.pi + .62, KO + 1), np.linspace(math.pi + .62, 2 * math.pi - .62, KI + 1)[1:-1]]); hz = CROTCH - HEM; FI = np.random.default_rng(11).uniform(0, 6.28, 12)
    for i in range(1, NL + 1):
        for s in (1, -1):
            cx, cy, rx, ryf, ryb = _ring_leg(t[i])
            for j in range(M):
                r = sup(ang[j], rx, ryf if math.cos(ang[j]) > 0 else ryb, 2.15); tube = np.array([cx + r * math.sin(ang[j]), cy - r * math.cos(ang[j])])
                top = np.array(V[L(0, s, j)]) * [s, 1, 1]; w = float(ss(0, .17, t[i])); w0 = float(ss(0, .05, t[i])); xy = top[:2] * (1 - w) + tube * w; xy[0] = max(xy[0], .010 * w0)
                drop = (CROTCH - top[2]) * (1 - w)
                # rest lengths: straight long tube. start: the surplus is taken up by slanted accordion folds
                zr = CROTCH - LEN * t[i] - drop
                # start: the surplus is taken up by crossed helical waves, which settle into diagonal, broken folds
                g = np.interp(t[i], [0, .25, .50, .72, 1], [0, .250, .520, .735, 1]); zc = CROTCH - hz * g - drop; a_ = ang[j]; y_ = 2 * math.pi * LEN * t[i]; k = 0 if s > 0 else 6
                e = ss(.38, .80, t[i]) * ss(1, .965, t[i]); wv = sum(A_ * math.sin(y_ / L_ + m_ * a_ + FI[k + n_]) for n_, (A_, L_, m_) in enumerate(((.95, .088, 2), (.85, .079, -2), (.60, .061, 3), (.55, .067, -1), (.35, .047, -4))))
                am = .0046 * ss(.06, .22, t[i]) + .0052 * e; o = unit(tube - [cx, cy]); inner = ss(.045, .020, xy[0]); q = xy + o * am * wv * ss(1, .965, t[i]) * (1 - .8 * inner); q[0] = max(q[0], .006 * w0)
                add(("l", i, s, j), np.array([q[0] * s, q[1], zc]), np.array([xy[0] * s, xy[1], zr]))
    for s in (1, -1):
        for i in range(NL):
            for j in range(M): q = (L(i, s, j), L(i, s, j + 1), L(i + 1, s, j + 1), L(i + 1, s, j)); f.append(q if s > 0 else q[::-1])
    V, R, F = np.array(V), np.array(R), np.array(f); c = R[F].mean(1); n = np.cross(R[F[:, 2]] - R[F[:, 0]], R[F[:, 3]] - R[F[:, 1]])
    k = np.abs(c[:, 2] - .9) < .05
    if (n[k][:, 0] * np.sign(c[k][:, 0])).sum() < 0: F = F[:, ::-1]
    # panels: side seam and inseam split every leg into front and back
    pan = []
    for i in range(n_up):
        for s in (1, -1): pan += [(T_FL if s > 0 else T_FR) if j < KO // 2 else (T_BL if s > 0 else T_BR) for j in range(KO)]
    for s in (1, -1):
        for i in range(NL): pan += [(T_FL if s > 0 else T_FR) if (j < KO // 2 or j >= KO + KI // 2) else (T_BL if s > 0 else T_BR) for j in range(M)]
    return V, R, F, np.array(pan)


def simulate(frames=8):
    """The long legs settle on the sneakers; the ankle is held by the drawcord."""
    X, R, F, pan = pattern(); z0 = np.zeros((len(F), 4, 2)); X1, F1, _, at = catmull(X, F, z0, {"r": R}); nv = len(X)
    # level 1 = subdivided once: enough for the folds (about 10 mm), the game mesh keeps the pattern's own vertices
    R1 = at["r"].copy(); R1c, _, _, _ = catmull(R, F, z0, {}); R1 = R1c; zr = R1[:, 2]; hem = CROTCH - LEN
    V, Fb, c, hw = of.body_faces(); leg = Fb[(c[:, 2] < 1.06) & (c[:, 2] > .125) & (np.abs(c[:, 0]) < .3)]
    shoe = [g for g in of.shoe_parts() if g.kind in ("upper", "tongue", "sock")]; shoe += [of.mirror(g) for g in shoe]
    col = [(V, leg)] + [(g.V, g.F) for g in shoe if g.kind != "sock"]
    pin = np.where((zr > .935) | (zr < hem + .017), 1., 0.); pin = np.maximum(pin, .35 * ss(.85, .93, zr)); S = _sim(X1, R1, F1, pin, col, frames)
    print("moved", np.abs(S - X1).max().round(3), np.isfinite(S).all()); np.savez_compressed(CACHE, sim=S.astype(np.float32), rest=R1.astype(np.float32), start=X1.astype(np.float32), F1=F1, F=F, n=nv, pan=pan, rest0=R.astype(np.float32))


def _sim(X, R, F, pin, body, frames):
    bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene; sc.gravity = (0, 0, -6.0)
    def mk(nm, V, Fc):
        me = bpy.data.meshes.new(nm); me.from_pydata([tuple(map(float, v)) for v in V], [], [tuple(dict.fromkeys(map(int, f))) for f in Fc]); o = bpy.data.objects.new(nm, me); sc.collection.objects.link(o); return o
    for V_, F_ in body:
        o = mk("body", V_, F_); o.modifiers.new("c", "COLLISION"); o.collision.thickness_outer = .003; o.collision.thickness_inner = .02; o.collision.cloth_friction = 18
    o = mk("cargo", X, F); o.shape_key_add(name="Basis"); k = o.shape_key_add(name="rest"); k.value = 0; k.data.foreach_set("co", R.astype(np.float32).reshape(-1)); g = o.vertex_groups.new(name="pin")
    for i in np.where(pin > 0)[0]: g.add([int(i)], float(pin[i]), "REPLACE")
    m = o.modifiers.new("cloth", "CLOTH"); s = m.settings; s.quality = 8; s.mass = .32; s.tension_stiffness = 18; s.compression_stiffness = 18; s.shear_stiffness = 7; s.bending_stiffness = 2.2; s.air_damping = 3; s.tension_damping = s.compression_damping = s.shear_damping = 14; s.bending_damping = 1.5
    s.rest_shape_key = k; s.vertex_group_mass = "pin"; s.pin_stiffness = 1
    q = m.collision_settings; q.use_collision = True; q.collision_quality = 3; q.distance_min = .003; q.use_self_collision = True; q.self_distance_min = .0035; q.self_friction = 8; m.point_cache.frame_end = frames
    import time
    t0 = time.time()
    for fr in range(1, frames + 1):
        sc.frame_set(fr)
        if fr % 4 == 0:
            print("   frame", fr, round(time.time() - t0), "s", flush=True)
            if os.environ.get("SNAP"): A = np.empty(len(X) * 3, np.float32); o.evaluated_get(bpy.context.evaluated_depsgraph_get()).data.vertices.foreach_get("co", A); np.save(os.environ["SNAP"] + str(fr), A.reshape(-1, 3))
    ev = o.evaluated_get(bpy.context.evaluated_depsgraph_get()); A = np.empty(len(X) * 3, np.float32); ev.data.vertices.foreach_get("co", A); return A.reshape(-1, 3).astype(float)


# ------------------------------------------------------------------------------------------------ parts
LEGX = .118


def cargo_main(RW):
    d = np.load(CACHE); n = int(d["n"]); S = d["sim"].astype(float); F1 = d["F1"]; F = d["F"]; R = d["rest0"].astype(float); z = d["rest"][:, 2]
    S = relax(S, adjacency(len(S), F1), 2, .5, (z > .95) | (z < CROTCH - LEN + .014)); S = relax(S, adjacency(len(S), F1), 8, .5, (z > CROTCH - LEN + .075) | (z < CROTCH - LEN + .012)); S = of.inside_hem(S)
    # never inside the shoe or the skin
    sh = [g for g in of.shoe_parts() if g.kind in ("upper", "tongue")]
    for s in (1, -1):
        for g in sh:
            g = g if s > 0 else of.mirror(g); T, = triangulate(g.V, g.F); m = np.where((S[:, 2] < .135) & (S[:, 0] * s > 0))[0]
            if len(m): S[m] = outside_cylinder(S[m], g.V, T, s)
    X = S[:n].copy(); GC = of.unwrap(R, F, d["pan"], lambda p: (0, 0, 1)); A = adjacency(n, F); W = leg_weights(X, RW, A)
    g = G(X, F, GC, d["pan"], normalise(W), "cargos"); g.hi = S; g.rest = R; return g


def outside_cylinder(X, V, T, s):
    """Points of the trousers that sit inside the shoe's upper move outwards, away from the ankle axis."""
    from mathutils.bvhtree import BVHTree
    from mathutils import Vector
    b = BVHTree.FromPolygons([tuple(v) for v in V], [tuple(map(int, t)) for t in T]); X = X.copy(); ax = np.array([.1035 * s, .006])
    for i, p in enumerate(X):
        q = p[:2] - ax; r = np.linalg.norm(q); o = q / max(r, 1e-6); h = b.ray_cast(Vector((ax[0], ax[1], p[2])), Vector((o[0], o[1], 0)), .2); far = None
        if h[0] is not None:
            far = h[3]; h2 = b.ray_cast(h[0] + Vector((o[0], o[1], 0)) * .0005, Vector((o[0], o[1], 0)), .03)
            if h2[0] is not None: far += .0005 + h2[3]
        if far is not None and far < .075 and r < far + .0035: X[i, :2] = ax + o * (far + .0035)
    return X


def leg_weights(X, RW, A):
    V, Fb, c, hw = of.body_faces(); u = np.unique(Fb); W = nearest_weights(X, V[u], {k: w[u] for k, w in RW.items()}, 10); x = X[:, 0]; z = X[:, 2]
    w = np.interp(z, [.70, .78, .85], [.008, .022, .03]); l = ss(-1, 1, x / w)
    for k in list(W):
        if k.endswith(".L"): W[k] = W[k] * l
        elif k.endswith(".R"): W[k] = W[k] * (1 - l)
    for s, q in ((".L", l), (".R", 1 - l)):
        W["LowerLeg" + s] = W["LowerLeg" + s] + W["Foot" + s] + W.get("Toes" + s, 0); W.pop("Toes" + s, None); W["Foot" + s] = 0 * z
        # every height of a leg bends as one ring: no twisting between front and back of the wide tube
        k = ss(.60, .44, z); t = ss(.80, .74, z); low = W["LowerLeg" + s] + W["UpperLeg" + s]; W["LowerLeg" + s] = W["LowerLeg" + s] * (1 - t) + k * q * t; W["UpperLeg" + s] = W["UpperLeg" + s] * (1 - t) + (1 - k) * q * t
    for k in W:
        if k[-2:] not in (".L", ".R"): W[k] = W[k] * ss(.72, .80, z)
    k = list(W); M = np.stack([W[b] for b in k], 1); M /= np.maximum(M.sum(1, keepdims=True), 1e-9)
    for _ in range(10): M = M + .5 * (A @ M - M)
    M /= M.sum(1, keepdims=True); W = of.hip_rule({b: M[:, j] for j, b in enumerate(k)}, X); f = .40 * ss(.150, .100, z)
    for s in (".L", ".R"): W["Foot" + s] = W.get("Foot" + s, 0 * z) + W["LowerLeg" + s] * f; W["LowerLeg" + s] = W["LowerLeg" + s] * (1 - f)
    return W


def surf(t, side, a0, a1, z0, z1, nr, nc, skew=0., smooth=4, cx=LEGX, cy=-.002):
    """Smooth grid on a leg: angles in degrees from the front outwards, heights z0 (top) .. z1. Returns points, normals."""
    O = np.zeros((nr, nc, 3)); D = np.zeros_like(O)
    for i in range(nr):
        for j in range(nc):
            v = i / (nr - 1); u = j / (nc - 1); a = math.radians(a0 + (a1 - a0) * u + skew * v); q = np.array([side * math.sin(a), -math.cos(a), 0]); O[i, j] = np.array([side * cx, cy, z0 + (z1 - z0) * v]) + q * .40; D[i, j] = -q
    T, = triangulate(t.V, t.F); S, N, _ = patch(t.V, T, O, D, np.zeros((nr, nc)), smooth); return S, N


def rim(P, k):
    """Outer border of a grid moved a fraction k towards the next inner row / column."""
    Q = P.copy(); Q[0] += (P[1] - P[0]) * k; Q[-1] += (P[-2] - P[-1]) * k; Q[:, 0] += (P[:, 1] - P[:, 0]) * k; Q[:, -1] += (P[:, -2] - P[:, -1]) * k; return Q


def shell(t, S, N, off, rings, panel, kind, side, cx=LEGX):
    """Grid S lifted by off, closed at its border by rings [(offset, inset)]."""
    P = S + N * np.asarray(off)[..., None]
    for o, k in rings:
        nr, nc = P.shape[:2]; Q = np.pad(P, ((1, 1), (1, 1), (0, 0)), mode="edge"); b = rim(S, k) + N * (np.asarray(o) if np.ndim(o) else np.full(S.shape[:2], o))[..., None]
        m = (nr - S.shape[0]) // 2 + 1; B = np.pad(b, ((m, m), (m, m), (0, 0)), mode="edge"); e = np.ones(Q.shape[:2], bool); e[1:-1, 1:-1] = 0; Q[e] = B[e]; P = Q
    nr, nc = P.shape[:2]; V = P.reshape(-1, 3); F = grid_faces(nr, nc); GC = grid_gc(P); F, GC = orient(V, F, GC, lambda c: c * [0, 0, 1] + [side * cx, -.002, 0])
    g = G(V, F, GC, np.full(len(F), panel), normalise(nearest_weights(V, t.V, t.W)), kind); g.nr, g.nc = nr, nc; return g


def tube_part(t, paths, panel, kind, n=6):
    Vs, Fs, Gs = [], [], []; o = 0
    for path, r in paths:
        path = np.asarray(path, float); P = of.tube(path, r, n, (.3, -1, .2)); V = P.reshape(-1, 3); F = grid_faces(len(P), n, True); GC = grid_gc(P, True); F, GC = orient(V, F, GC, lambda c: path[np.argmin(np.linalg.norm(c[:, None] - path[None], axis=2), 1)]); GC = GC + [len(Vs) * 24., 0]; Vs.append(V); Fs.append(F + o); Gs.append(GC); o += len(V)
    V = np.concatenate(Vs); F = np.concatenate(Fs); return G(V, F, np.concatenate(Gs), np.full(len(F), panel), normalise(nearest_weights(V, t.V, t.W)), kind)


def details(t):
    out = []
    for side, p in ((1, 60), (-1, 64)):
        # ---- bellows pocket: front face, folded gusset at the sides and the bottom
        nr, nc = 11, 11; S, N = surf(t, side, 52, 124, .722, .535, nr, nc, 0, 5); u = np.linspace(-1, 1, nc); v = np.linspace(0, 1, nr)
        off = .0195 + .0060 * ((1 - np.abs(u) ** 2.5)[None] * np.sin(np.pi * np.clip(v * .9 + .05, 0, 1))[:, None] ** .8) + .0016 * np.sin(u * 5 + 1)[None] * np.sin(v * 6)[:, None]
        out.append(shell(t, S, N, off, [(.0150, 0), (.0100, .55), (.0050, 0), (-.0035, .05)], p, "cargo", side))
        # ---- flap with clipped corners, buttoned down
        nr, nc = 6, 12; S, N = surf(t, side, 49, 127, .742, .664, nr, nc, 0, 5); u = np.linspace(-1, 1, nc); v = np.linspace(0, 1, nr); S[-1] += (S[-2] - S[-1]) * (ss(.72, 1, np.abs(u)) * .75)[:, None]
        off = np.interp(v, [0, .2, 1], [.0060, .0240, .0290])[:, None] + .0015 * np.sin(u * 7)[None] * v[:, None]; lo = off - .0030; lo[0] = -.003
        f = shell(t, S, N, off, [(lo, 0), (lo - .0012, .5)], p + 1, "flap", side); out.append(f)
        for j in (2, nc - 3):
            c = S[-2, j] + N[-2, j] * (off[-2, j] + .0002); nn = N[-2, j]; ux = unit(np.cross([0, 0, 1], nn)); uy = np.cross(nn, ux); a = np.arange(12) * 2 * np.pi / 12; P = np.array([[c + (ux * math.cos(x) + uy * math.sin(x)) * r + nn * h for x in a] for r, h in ((.0080, 0), (.0080, .0016), (.0070, .0026), (.0052, .0020), (.0001, .0019))]); V = P.reshape(-1, 3); F = grid_faces(5, 12, True); GC = np.array([[((V[i] - c) @ ux * 1000, (V[i] - c) @ uy * 1000) for i in q] for q in F])
            rr = np.repeat([0, .0016, .0026, .0020, .0019], 12); k = np.hypot(GC[..., 0], GC[..., 1]); first = (F < 24).all(1); GC[first] *= np.where(F[first] < 12, 1.25, 1.)[..., None]; F, GC = orient(V, F, GC, lambda x: c - nn * .004 + 0 * x); out.append(G(V, F, GC, np.full(len(F), 67), normalise(nearest_weights(V, t.V, t.W)), "button"))
        # ---- slanted front pocket: facing with an open edge; his left one carries the phone and gapes a little
        nr, nc = 13, 4; S, N = surf(t, side, 20, 31, .905, .775, nr, nc, 42, 3); v = np.linspace(0, 1, nr); gap = np.sin(np.pi * np.clip(v * 1.05, 0, 1)) ** .8 * (.0090 if side > 0 else .0035); off = np.stack([np.full(nr, .0016), .0028 + .25 * gap, .0034 + .65 * gap, .0036 + gap], 1); out.append(shell(t, S, N, off, [(off - .0018, 0), (-.002, .35)], p + 2, "welt", side))
        # ---- drawcord at the ankle with a cord lock
        a = math.radians(74); q = np.array([side * math.sin(a), -math.cos(a), 0]); T, = triangulate(t.V, t.F)
        from mathutils.bvhtree import BVHTree
        from mathutils import Vector
        b = BVHTree.FromPolygons([tuple(x) for x in t.V], [tuple(map(int, x)) for x in T])
        def on(ang, z, lift):
            a_ = math.radians(ang); q_ = np.array([side * math.sin(a_), -math.cos(a_), 0]); h = b.ray_cast(Vector(np.array([side * .1035, .006, z]) + q_ * .30), Vector(-q_)); r = h[0] if h[0] is not None else Vector(np.array([side * .1035, .006, z]) + q_ * .056); return np.array([r[0], r[1], z]) + q_ * lift
        r0 = on(74, .108, .0030); k = [on(66, .109, -.002), on(68, .107, .0035), on(71, .101, .0075), on(73, .092, .0100), on(74, .083, .0115), on(75, .072, .0120), on(77, .062, .0115)]; k2 = [on(83, .109, -.002), on(81, .107, .0035), on(78, .101, .0080), on(76, .092, .0105), on(75.5, .083, .0118), on(72, .073, .0130), on(69, .060, .0125)]
        out.append(tube_part(t, [(of.bspline(k, 11), .0017), (of.bspline(k2, 11), .0017)], 68, "anklecord")); c = (np.array(k[3]) + k2[3]) / 2; out.append(tube_part(t, [([c + [0, 0, .0085], c + [0, 0, .0075], c, c - [0, 0, .0075], c - [0, 0, .0085]], [.0052, .0064, .0066, .0064, .0052])], 69, "lock", 10))
    for a in (-62, -24, 24, 62, 180):                      # belt loops on the waistband
        sd = 1 if a >= 0 else -1; S, N = surf(t, sd, abs(a) - 2.6, abs(a) + 2.6, 1.012, .962, 5, 3, 0, 1, 0., .004); off = np.array([.0015, .0060, .0068, .0060, .0015])[:, None] * np.ones((1, 3)); out.append(shell(t, S, N, off, [(-.001, 0)], 63, "loop", sd, 0.))
    return out


def cargo_parts(rs, RW):
    t = cargo_main(RW); ban = of.bandana_part(rs)
    # hangs outside the wide leg, its particles collide with the slim one; towards the top it lies between trousers and hem,
    # and the part tucked into the pocket moves with the trousers, so there is never a gap when a leg bends
    from mathutils.bvhtree import BVHTree
    from mathutils import Vector
    tr = BVHTree.FromPolygons([tuple(x) for x in t.V], [tuple(map(int, x)) for x in triangulate(t.V, t.F)[0]])
    for g, l in zip(ban, (.0065, .0053)):
        V = g.V + unit(np.array([-.25, 1, 0.])) * .024; k = ss(.832, .852, V[:, 2])
        for i in np.where(k > 0)[0]:
            h = tr.ray_cast(Vector((V[i, 0], .4, V[i, 2])), Vector((0, -1, 0)))[0]
            if h is not None: V[i, 1] += (h[1] + l - V[i, 1]) * k[i]
        w = of.nearest_weights(V, t.V, t.W, 6); q = ss(.868, .915, V[:, 2]); z0 = np.zeros(len(V)); g.V = V; g.W = {b: g.W.get(b, z0) * (1 - q) + w.get(b, z0) * q for b in set(g.W) | set(w)}
    return [t] + details(t) + ban + of.turn_in(t, lambda m: m[2] < .5, lambda m: (0, 0, 1), .03)


# ------------------------------------------------------------------------------------------------ painting
SAND, GREY, OLIVE, BROWN, DARK = C(151, 143, 118), C(118, 119, 98), C(86, 89, 62), C(82, 67, 51), C(44, 43, 38)


def camo(Q):
    """Own pattern: five muted tones, each a warped organic field printed over the one before. Q = cloth coordinates in m."""
    w = np.stack([noise(Q, 75, 201), noise(Q, 75, 202), 0 * Q[:, 0]], 1) * .017 + np.stack([noise(Q, 20, 203), noise(Q, 20, 204), 0 * Q[:, 0]], 1) * .0032; q = Q + w; f = lambda s, seed, sq=(1, 1, 1), e=.34: noise(q * sq, s, seed) + e * noise(q * sq, s * .38, seed + 1) + .11 * noise(q, s * .12, seed + 2)
    th = lambda x, t: ss(t - .020, t + .020, x); c = np.tile(SAND, (len(Q), 1)); c = mix(c, GREY, th(f(120, 211), .05)); c = mix(c, OLIVE, th(f(135, 221, (1, 1.35, 1)), .12)); c = mix(c, BROWN, th(f(115, 231, (1, 1.55, 1)), .52)); k = f(105, 251, (1, 1.4, 1)); c = mix(c, DARK, th(k, .84)); return c


def paint_trousers(parts, S, size, occ, outdir=OUT_TEX):
    full = of.Set(parts, size, S, occ); uv = full.gc; lk = full.panel == 69; mid = np.median(uv[lk, 1]); but = {k: (uv[full.own == k].min(0) + uv[full.own == k].max(0)) / 2 for k, g in enumerate(parts) if g.kind == "button"}; step = 1200000
    for i in range(0, len(full.P), step): _paint_slice(full.part(i, i + step), mid, but)
    full.finish(outdir, "Trousers"); return full


def _paint_slice(t, lock_mid, but):
    P = t.P; n = len(P); u, v = t.gc.T; panel = t.panel; R0 = t.R0; z = P[:, 2]; d, a = t.d, t.a; main = t.kind("cargos"); fab = t.kind("cargos", "cargo", "flap", "welt", "loop")
    Q = np.stack([u / 1000 + panel * .731, v / 1000 + panel * .417, 0 * u], 1).astype(np.float32); big, med, sml, fib = fbm(P, 60, 3, seed=121), fbm(P, 9, 3, seed=122), noise(Q, 1.5, 123), noise(Q * [1, .25, 1], 1.1, 124); fib2 = noise(Q * [.25, 1, 1], 1.1, 125)
    # ---- ripstop: plain weave with a thicker double thread every 6.4 mm in both directions
    wu, wv = u + .18 * noise(P, 14, 126), v + .18 * noise(P, 14, 127); pw = 1.28; wa, wb = np.sin(2 * np.pi * wu / pw), np.sin(2 * np.pi * wv / pw); weave = np.where((np.floor(2 * wu / pw) + np.floor(2 * wv / pw)) % 2 == 0, np.abs(wa), np.abs(wb)); g1 = np.abs((wu / 6.4) % 1 - .5) * 6.4; g2 = np.abs((wv / 6.4) % 1 - .5) * 6.4; rip = np.maximum(np.exp(-((g1 - .36) / .25) ** 2), np.exp(-((g2 - .36) / .25) ** 2))
    h = .055 * weave + .150 * rip + .03 * med + .012 * sml; col = camo(Q); lum = 1 + .020 * big + .05 * (weave - .6) + .050 * rip + .030 * fib + .030 * fib2; col = col * lum[:, None]; ro = .86 + .03 * med - .05 * rip
    # ---- seams: felled, two rows of stitches
    sew = fab; gp = np.exp(-(d / .8) ** 2) * sew; h += np.where(sew, .34 * ss(0, .8, d) * ss(9.5, 8.6, d) - .55 * gp + .07 * np.cos(2 * np.pi * a / 3.1) * np.exp(-((d - 5.5) / 4) ** 2), 0); s1, m1 = of.stitch(d, a, 2.3, 3.1, .50); s2, m2 = of.stitch(d, a + 1.4, 7.6, 3.1, .50); two = ~t.kind("welt", "loop"); st, sm = np.maximum(s1, s2 * two) * sew, np.maximum(m1, m2 * two) * sew; h = h - .10 * (np.exp(-((d - 2.3) / .9) ** 2) + np.exp(-((d - 7.6) / .9) ** 2) * two) * sew + .32 * st
    # waistband, drawcord casing at the ankle
    R2 = R0[:, 2]; wb_ = main & (R2 > .978); hemz = CROTCH - LEN + .020; cas = main & (R2 < hemz + .004); arc = np.arctan2(R0[:, 1] - .006, np.abs(R0[:, 0]) - .1035) * 60
    for z0, off in ((.978, 0), (hemz, 3)):
        dz = np.abs(R2 - z0) * 1000; s3, m3 = of.stitch(dz, arc if off else a, 1.9, 3.1, .5); h += np.where(main, .32 * s3 - .5 * np.exp(-(dz / .7) ** 2), 0); sm = np.maximum(sm, m3 * main); gp = np.maximum(gp, np.exp(-(dz / .7) ** 2) * main)
    h += np.where(cas, .55 * np.sin(arc / 1.25 + .8 * noise(P, 16, 128)) * ss(hemz + .004, hemz - .003, R2) * .6 + .8 * np.exp(-((R2 - hemz + .010) / .0045) ** 2), 0)
    # ---- fading: knees, seat, every seam edge and the ridges of the folds
    kz = CROTCH - (CROTCH - .52) / (CROTCH - HEM) * LEN; knee = np.exp(-((z - .515) / .075) ** 2) * ss(.01, -.07, P[:, 1]) * main; seat = np.exp(-((z - .84) / .05) ** 2) * ss(.07, .12, P[:, 1]) * main; patchy = np.clip(.62 + .38 * fbm(P, 12, 3, seed=129), 0, 1.2); edge = (np.exp(-((d - 1.0) / 1.1) ** 2) + .5 * np.exp(-((d - 8.9) / .8) ** 2)) * sew * np.clip(.55 + .6 * fbm(P, 5, 3, seed=130), 0, 1); ridge = np.clip(-t.cav, 0, 1) * fab; fade = np.clip(.40 * knee * patchy + .22 * seat * patchy + .50 * edge + .30 * ridge + .10 * rip * fab, 0, .8)
    grey = col @ np.array([.3, .55, .15], np.float32); col = mix(col, mix(col, np.stack([grey] * 3, 1), .25 + 0 * grey) * .55 + C(178, 172, 150) * .45, fade)
    col = mix(col, C(104, 100, 78) * (1 + .1 * sml)[:, None], sm * .85); ro = mix(ro, .62, sm); col = col * (1 - .50 * gp)[:, None]
    dust = ss(.24, .09, z) * np.clip(.35 + .5 * fbm(P, 16, 3, seed=131), 0, 1) * fab; col = mix(col, C(140, 128, 106), dust * .22); ro += .05 * dust
    # ---- cord, lock, buttons
    cd = panel == 68; br = np.maximum(np.sin(u * 2.3 + v * 1.9), np.sin(u * 2.3 - v * 1.9)); h = np.where(cd, .14 * br, h); col = np.where(cd[:, None], C(52, 52, 44) * (.82 + .22 * br)[:, None], col); ro = np.where(cd, .78, ro); lk = panel == 69; col = np.where(lk[:, None], C(34, 34, 33) * (1 + .05 * sml)[:, None], col); h = np.where(lk, .03 * sml - .25 * np.exp(-((v - lock_mid) / .7) ** 2), h); ro = np.where(lk, .46 + .04 * med, ro)
    bt = panel == 67
    if bt.any():
        for k in np.unique(t.own[bt]):
            m = t.own == k; cu, cv = but[k]; x, y = u[m] - cu, v[m] - cv; rr = np.hypot(x, y); hole = np.min([np.hypot(x - i, y - j) for i in (-1.25, 1.25) for j in (-1.25, 1.25)], 0); ho = ss(.75, .45, hole); thr = ss(.5, .2, np.abs(np.abs(x) - 1.25)) * ss(1.3, 1.1, np.abs(y)); c = C(62, 55, 44) * (1 + .10 * noise(P[m] * [1, .3, 1], 5, 132) + .04 * sml[m])[:, None]; c = mix(c, C(18, 16, 14), ho); c = mix(c, C(104, 100, 78), thr); col[m] = c; h[m] = -.35 * ho + .28 * thr + .02 * sml[m]; ro[m] = mix(np.full(m.sum(), .36) + .05 * med[m], .7, thr)
    # ---- light, occlusion, inside of the pocket
    t.occ *= (1 - .42 * gp) * (1 - .14 * (1 - weave) * fab); sh = 1 - np.clip(t.occ, 0, 1); col *= (1 - .30 * sh)[:, None]; col *= (1 - .18 * np.clip(t.cav, 0, 1) * fab)[:, None]
    of.paint_bandana(t, col, h, ro, fib, med); t.h[:], t.c[:], t.ro[:] = h, col, ro


if __name__ == "__main__" and "--sim" in sys.argv: simulate()
