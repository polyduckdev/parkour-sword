"""Hoodie guy, part 4: the oversized hoodie with the hood up.  A flat pattern (front, back, dropped sleeves, ribs, hood) with
surplus length is draped by Blender's cloth solver; cached in textures_hoodie/top.npz (redo: python3 top_hoodie.py --sim [body|hood])."""
import os, sys, math
import bpy  # first: provides mathutils
import numpy as np
from scipy.interpolate import CubicSpline
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path: sys.path.insert(0, HERE)
import character_hoodie as ch
import outfit_hoodie as of
from character_hoodie import catmull, triangulate, vnormals, unit, TEX_DIR
from texkit_hoodie import ss
from outfit_hoodie import G, adjacency, relax, grid_faces, grid_gc, orient, normalise, nearest_weights, bspline

CACHE = os.path.join(TEX_DIR, "top.npz")
NF, K, NT, NH, NS, NC = 34, 17, 26, 4, 34, 4          # front columns, rows above the armpit, torso rows, hem rows, sleeve rows, cuff rows
PIT, HEM_TOP, HEM = 1.292, .902, .846; XS = .247      # armpit height, rib top, rib bottom, dropped shoulder seam
CUFF_IN, CUFF_X = .636, .694
P_FRONT, P_BACK, P_SLL, P_SLR, P_HEM, P_CUFL, P_CUFR = range(7)


def _sup(a, rx, ry, p=2.4): return 1 / (abs(math.sin(a) / rx) ** p + abs(math.cos(a) / ry) ** p) ** (1 / p)


def consistent(F):
    """Same winding for all quads of a connected sheet (flood fill over shared edges)."""
    F = F.copy(); E = {}
    for i, f in enumerate(F):
        for a, b in zip(f, np.roll(f, -1)): E.setdefault((min(a, b), max(a, b)), []).append((i, a < b))
    nb = [[] for _ in F]
    for v in E.values():
        if len(v) == 2: (i, p), (j, q) = v; nb[i].append((j, p == q)); nb[j].append((i, p == q))
    st = np.full(len(F), -1); st[0] = 0; todo = [0]
    while todo:
        i = todo.pop()
        for j, w in nb[i]:
            if st[j] < 0: st[j] = st[i] ^ int(w); todo.append(j)
    assert st.min() >= 0; k = st == 1; F[k] = F[k][:, ::-1]; return F


def pattern():
    V, R, key = [], [], {}; rng = np.random.default_rng(5); FI = rng.uniform(0, 6.28, 20)
    def add(k, p, r=None): key[k] = len(V); V.append(np.asarray(p, float)); R.append(np.asarray(p if r is None else r, float))
    us = np.linspace(-1, 1, NF + 1); cy = .004
    def ring(z, k, side):
        """Torso ring: k = column -1..1 (his right .. left), side = front -1 / back +1."""
        a = math.asin(np.clip(k, -1, 1)) if False else k * math.pi / 2; f = lambda *v: np.interp(z, [HEM, HEM_TOP - .004, HEM_TOP + .020, 1.00, 1.15, PIT], v)
        rx = f(.212, .214, .236, .240, .240, XS); ry = f(.146, .148, .174, .176, .172, .165); r = _sup(a, rx, ry); return np.array([r * math.sin(a), cy + side * r * math.cos(a)])
    zs = np.concatenate([np.linspace(HEM, HEM_TOP, NH + 1), HEM_TOP + (PIT - HEM_TOP) * np.linspace(0, 1, NT + 1)[1:]])
    sur = lambda z: .10 * max(PIT - .05 - z, 0) ** 2 / (max(PIT - .05 - z, 0) + .10)          # surplus length, starts softly below the armpit
    rz = lambda z: z - sur(z) if z > HEM_TOP else z - sur(HEM_TOP)
    for i, z in enumerate(zs):
        for side in (-1, 1):
            for j, u in enumerate(us):
                if side > 0 and j in (0, NF): continue
                q = ring(z, u, side); a = math.atan2(q[0], -q[1]); e = ss(HEM_TOP, HEM_TOP + .03, z) * ss(PIT, PIT - .10, z)
                w = e * (.0050 * math.sin(3 * a + 2 * math.pi * z / .21 + FI[0]) + .0045 * math.sin(-2 * a + 2 * math.pi * z / .13 + FI[1]) + .0035 * math.sin(5 * a + 2 * math.pi * z / .30 + FI[2])) * (1 + 1.3 * ss(1.06, .92, z))
                add(("t", i, side, j), [q[0] + w * math.sin(a), q[1] - w * math.cos(a), z], [q[0], q[1], rz(z)])
    nt = len(zs) - 1; T = lambda i, s, j: key[("t", i, s if j not in (0, NF) else -1, j)]
    # ---- upper part: front and back panel up to the shoulder line, neck hole in the middle
    nk = XS * math.sin(5 / 17 * math.pi / 2)                                              # half width of the neck hole
    def topline(u, side):
        x = u * XS; ax = abs(x)
        if ax >= nk: k = (ax - nk) / (XS - nk); return np.array([x, .022 - .010 * k, 1.512 - .012 * k ** 1.5])
        c = math.cos(ax / nk * math.pi / 2); return np.array([x, .022 - .104 * c, 1.512 - .058 * c]) if side < 0 else np.array([x, .022 + .060 * c, 1.512 - .004 * c])
    for i in range(1, K + 1):
        ph = -math.pi / 2 + math.pi * i / K
        for side in (-1, 1):
            for j, u in enumerate(us):
                if i == K and side > 0 and abs(math.sin(u * math.pi / 2) * XS) >= nk - 1e-6: continue
                t = topline(math.sin(u * math.pi / 2), side); q = ring(PIT, u, side); c1 = math.cos(max(ph, 0)) ** .75; lin = .92 * (1 - abs(u) ** 5); s_ = (1 + math.sin(ph)) / 2 * (1 - lin) + i / K * lin; w = abs(u) ** 7
                y = (q[1] - cy) * c1 + t[1] * (1 - c1) + cy * c1 + side * .088 * math.cos(ph) * w; add(("u", i, side, j), [q[0] * (1 - s_) + t[0] * s_, y, PIT + (t[2] - PIT) * s_])
    def U(i, s, j):
        if i == 0: return T(nt, s, j)
        if i == K and s > 0 and ("u", K, 1, j) not in key: return key[("u", K, -1, j)]
        return key[("u", i, s, j)]
    F, pan = [], []
    def quad(a, b, c, d, p): F.append((a, b, c, d)); pan.append(p)
    for s in (-1, 1):
        for i in range(nt):
            for j in range(NF): quad(T(i, s, j), T(i, s, j + 1), T(i + 1, s, j + 1), T(i + 1, s, j), P_HEM if i < NH else P_FRONT if s < 0 else P_BACK)
        for i in range(K):
            for j in range(NF): quad(U(i, s, j), U(i, s, j + 1), U(i + 1, s, j + 1), U(i + 1, s, j), P_FRONT if s < 0 else P_BACK)
    # ---- sleeves: ring = armhole edge, from the armpit up the front, over the shoulder and down the back
    M = 2 * K; cut = []
    for s in (1, -1):
        j = NF if s > 0 else 0; loop = [U(i, -1, j) for i in range(K + 1)] + [U(i, 1, j) for i in range(K - 1, 0, -1)]
        xs = np.concatenate([np.linspace(XS, CUFF_IN, NS + 1), np.linspace(CUFF_IN, CUFF_X, NC + 1)[1:]]); prev = loop
        for i in range(1, len(xs)):
            x = xs[i]; cuff = i > NS; f = lambda *v: np.interp(x, [XS, .33, .45, .56, .612, CUFF_IN, CUFF_X], v); rzv, ry = f(.104, .096, .084, .078, .070, .0330, .0305), f(.088, .084, .078, .074, .068, .0385, .0365); tp = f(1.500, 1.498, 1.492, 1.490, 1.486, 1.4735, 1.4705); cz = tp - rzv; cur = []
            for m in range(M):
                a = -math.pi / 2 + 2 * math.pi * m / M; L_ = (x - XS) * 1.0; e = ss(.30, .46, x) * ss(CUFF_IN, CUFF_IN - .03, x); y_ = 2 * math.pi * x; w = sum(A * math.sin(y_ / l + k * a + FI[q + (3 if s > 0 else 10)]) for q, (A, l, k) in enumerate(((.9, .075, 2), (.9, .068, -2), (.6, .052, 1), (.5, .060, -3)))) * (.0022 + .0062 * e) * ss(XS, .30, x) * (0 if cuff else 1) * ss(CUFF_IN + .002, CUFF_IN - .02, x)
                p = np.array([x * s, -(ry + w) * math.cos(a), cz + (rzv + w) * math.sin(a)]); xr = XS + (min(x, CUFF_IN) - XS) * 1.20 + max(x - CUFF_IN, 0); add(("s", s, i, m), p, [xr * s, -ry * math.cos(a), cz + rzv * math.sin(a)]); cur.append(key[("s", s, i, m)])
            for m in range(M): quad(prev[m], prev[(m + 1) % M], cur[(m + 1) % M], cur[m], (P_CUFL if s > 0 else P_CUFR) if cuff else (P_SLL if s > 0 else P_SLR))
            cut.append((prev[0], cur[0])); prev = cur
    for i in range(NH): cut.append((T(i, -1, NF), T(i + 1, -1, NF)))
    V, R, F, pan = np.array(V), np.array(R), np.array(F), np.array(pan)
    F = consistent(F); c = R[F].mean(1); n = np.cross(R[F[:, 2]] - R[F[:, 0]], R[F[:, 3]] - R[F[:, 1]]); m = pan == P_FRONT
    if n[m, 1].mean() > 0: F = F[:, ::-1]
    return V, R, F, pan, cut


def shoulders():
    """Body the cloth falls on (without head and feet)."""
    V, Fb, c, hw = of.body_faces(); return V, Fb[(c[:, 2] > .70) & (c[:, 2] < 1.575) & (np.abs(c[:, 0]) < .73)]


def simulate_body(frames=14):
    import cargo_hoodie as cg
    X, R, F, pan, cut = pattern(); z0 = np.zeros((len(F), 4, 2)); A = adjacency(len(X), F); bd = np.zeros(len(X), bool); bd[np.concatenate(of.boundary_loops(F))] = 1
    ax = np.abs(X[:, 0]); k = bd | (X[:, 2] < HEM_TOP + .002) | (ax > CUFF_IN - .002); S = np.where(((X[:, 2] > 1.25) & (ax < .33))[:, None], relax(X, A, 5, .5, k), X); R = R + (S - X); X = S; V, Fb = shoulders(); T, = triangulate(V, Fb); X = of.push_out(X, None, V, T, .008, 2)
    X1, F1, _, _ = catmull(X, F, z0, {}); R1, _, _, _ = catmull(R, F, z0, {}); ax1 = np.abs(X1[:, 0]); loops = [l for l in of.boundary_loops(F1) if X1[l].mean(0)[2] > 1.44]; nl = loops[0]; dn = np.linalg.norm(X1[:, None] - X1[nl][None, ::2], axis=2).min(1)
    pin = np.where((X1[:, 2] < HEM_TOP - .001) | (ax1 > CUFF_IN + .001) | (dn < .010), 1., 0.); S = cg._sim(X1, R1, F1, pin, [(V, Fb)], frames); print("body moved", np.abs(S - X1).max().round(3), np.isfinite(S).all())
    save(b_sim=S, b_start=X1, b_F1=F1, b_F=F, b_rest0=R, b_pan=pan, b_cut=np.array(cut), b_n=len(X))


def save(**kw):
    d = dict(np.load(CACHE)) if os.path.exists(CACHE) else {}; d.update({k: (np.asarray(v, np.float32) if np.asarray(v).dtype == np.float64 else v) for k, v in kw.items()}); np.savez_compressed(CACHE, **d)


# ------------------------------------------------------------------------------------------------ hood
#       front edge .. nape; columns: neck seam (sewn to the neckline, so only a guess here), jaw, temple, crown side, crown
HT = np.array([0, .12, .28, .5, .66, .80, .92, 1.])
HOOD = np.array([
    [(.000, -.084, 1.455), (.068, -.116, 1.545), (.090, -.117, 1.640), (.070, -.129, 1.729), (0, -.134, 1.762)],
    [(.040, -.076, 1.462), (.100, -.090, 1.548), (.110, -.086, 1.655), (.082, -.096, 1.768), (0, -.100, 1.803)],
    [(.076, -.050, 1.482), (.120, -.046, 1.552), (.120, -.032, 1.668), (.086, -.040, 1.792), (0, -.042, 1.827)],
    [(.108, .012, 1.505), (.128, .026, 1.560), (.123, .044, 1.668), (.086, .046, 1.786), (0, .046, 1.823)],
    [(.100, .050, 1.506), (.123, .078, 1.556), (.114, .098, 1.650), (.076, .112, 1.745), (0, .118, 1.783)],
    [(.084, .070, 1.508), (.106, .108, 1.548), (.095, .134, 1.612), (.058, .156, 1.675), (0, .166, 1.706)],
    [(.066, .080, 1.508), (.082, .116, 1.532), (.068, .142, 1.566), (.036, .158, 1.596), (0, .163, 1.606)],
    [(.060, .081, 1.508), (.045, .084, 1.508), (.030, .086, 1.508), (.015, .088, 1.508), (0, .088, 1.508)]])
HN, HM = 58, 36                     # columns over the head, rows from the front edge to the nape


def neckline(h):
    """f(q): point on the neck hole of the hoodie and the two vertices + blend there; q = -1..1, 0 = throat, +-1 = nape, + = his left."""
    l = next(x for x in of.boundary_loops(h.F) if h.V[x].mean(0)[2] > 1.45 and abs(h.V[x].mean(0)[0]) < .05); l = np.array(l); c = h.V[l].mean(0); a = np.arctan2(h.V[l][:, 0] - c[0], -(h.V[l][:, 1] - c[1])); l = l[np.argsort(a)]
    X = h.V[l]; X = np.concatenate([X[-1:], X, X[:1]]); l = np.concatenate([l[-1:], l, l[:1]]); L = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(X, axis=0), axis=1))]); i = np.where((X[:-1, 0] <= 0) & (X[1:, 0] > 0) & (X[:-1, 1] < 0))[0][0]; s0 = L[i] + (L[i + 1] - L[i]) * (-X[i, 0]) / (X[i + 1, 0] - X[i, 0]); half = (L[-2] - L[0]) / 2
    def f(q):
        s = (s0 + q * half - L[0]) % (2 * half) + L[0]; k = int(np.clip(np.searchsorted(L, s) - 1, 0, len(L) - 2)); t = (s - L[k]) / max(L[k + 1] - L[k], 1e-9); return X[k] * (1 - t) + X[k + 1] * t, (l[k], l[k + 1], t)
    return f


SEAM_END = .74                      # share of the half neckline taken by the sides of the hood; the nape panel gets the rest
OVERLAP = .085


def seam_q(i, j):
    """Position of a seam vertex of the hood grid on the neckline."""
    if j in (0, HN): q = -OVERLAP + (SEAM_END + OVERLAP) * ((i / (HM - 1)) ** .95); return q if j == 0 else -q
    s = 2 * j / HN - 1; return 1 - (1 - SEAM_END) * abs(s) if s < 0 else -(1 - (1 - SEAM_END) * abs(s))


def hood_grid(h):
    cs = CubicSpline(HT, HOOD); t = np.linspace(0, 1, HM) ** .92; P = np.zeros((HM, HN + 1, 3)); rng = np.random.default_rng(9); fi = rng.uniform(0, 6.28, 9); nl = neckline(h)
    for i, q in enumerate(t):
        L = cs(q); R_ = L[::-1][1:] * [-1, 1, 1]; A, B = L.copy(), R_.copy(); A[0], B[-1] = nl(seam_q(i, 0))[0], nl(seam_q(i, HN))[0]; lay = .007 * ss(.12, 0, q); A[0, 1] -= lay; A[1, 1] -= lay * .5
        C_ = bspline(np.concatenate([A, B]), HN + 1); s = np.linspace(-1, 1, HN + 1); n = unit(C_ - np.array([0, -.015, 1.63])); edge = ss(0, .25, 1 - np.abs(s))
        e = np.exp(-((C_[:, 2] - 1.550) / .040) ** 2) * ss(.02, .15, q) * edge; w = e * (.0055 * np.sin(q * 21 + 5 * s + fi[0]) + .0050 * np.sin(C_[:, 2] * 150 + 7 * q + fi[1]) + .0035 * np.sin(C_[:, 2] * 95 - 12 * q + 3 * np.abs(s) + fi[2])); w += .0022 * np.sin(6 * s + 9 * q + fi[3]) * ss(.1, .3, q) * ss(1.60, 1.70, C_[:, 2]); P[i] = C_ + n * (w * ss(1, .9, q))[:, None]
    for j in range(1, HN): P[HM - 1, j] = nl(seam_q(HM - 1, j))[0]
    return P


def head_collider():
    V, F, U, at = ch.head_piece(); return V, F


def simulate_hood(frames=12):
    import cargo_hoodie as cg
    h = hoodie_main(); P = hood_grid(h); X = P.reshape(-1, 3); F = grid_faces(HM, HN + 1); R = X + unit(X - [0, -.01, 1.64]) * .004; n = np.cross(X[F[:, 2]] - X[F[:, 0]], X[F[:, 3]] - X[F[:, 1]])
    if (n * (X[F].mean(1) - [0, 0, 1.64])).sum() < 0: F = F[:, ::-1]
    z0 = np.zeros((len(F), 4, 2)); rows = np.repeat(np.arange(HM), HN + 1); cols = np.tile(np.arange(HN + 1), HM); X1, F1, _, at = catmull(X, F, z0, {"r": rows * 1., "c": np.minimum(cols, HN - cols) * 1.}); R1, _, _, _ = catmull(R, F, z0, {})
    pin = np.maximum(np.where((at["c"] < .6) | (at["r"] > HM - 1.6), 1., 0.), .55 * ss(2.2, 0, at["r"])); hf = h.F[(h.V[h.F].mean(1)[:, 2] > 1.36) & (np.abs(h.V[h.F].mean(1)[:, 0]) < .25)]; S = cg._sim(X1, R1, F1, pin, [(h.V, hf), head_collider()], frames); print("hood moved", np.abs(S - X1).max().round(3), np.isfinite(S).all()); save(d_sim=S, d_F1=F1, d_F=F, d_rest=X)


# ------------------------------------------------------------------------------------------------ parts
def unwrap(R, F, pan, cut, axis):
    bpy.ops.wm.read_factory_settings(use_empty=True); me = bpy.data.meshes.new("u"); me.from_pydata([tuple(map(float, v)) for v in R], [], [tuple(map(int, f)) for f in F]); o = bpy.data.objects.new("u", me); bpy.context.scene.collection.objects.link(o); E = {}; C_ = {tuple(sorted(map(int, c))) for c in cut}
    for fi, f in enumerate(F):
        for a, b in zip(f, np.roll(f, -1)): E.setdefault((min(a, b), max(a, b)), []).append(fi)
    for e in me.edges: k = tuple(sorted(e.vertices)); fs = E[k]; e.use_seam = bool(len(fs) < 2 or pan[fs[0]] != pan[fs[1]] or k in C_)
    me.uv_layers.new(name="UVMap"); bpy.context.view_layer.objects.active = o; o.select_set(True); bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT"); bpy.ops.uv.unwrap(method="ANGLE_BASED", margin=.001); bpy.ops.object.mode_set(mode="OBJECT")
    uv = np.empty(len(me.loops) * 2, np.float32); me.uv_layers[0].data.foreach_get("uv", uv); return of.straighten(R, F, uv.reshape(-1, 4, 2).astype(float), pan, axis)


def body_weights(X, A):
    RW = dict(np.load(os.path.join(TEX_DIR, "rig_weights.npz"))); V, Fb, c, hw = of.body_faces(); u = np.unique(Fb); W = nearest_weights(X, V[u], {k: w[u] for k, w in RW.items()}, 12); x, z = X[:, 0], X[:, 2]; l = ss(-.03, .03, x)
    for k in list(W):
        if k.endswith(".L"): W[k] = W[k] * np.where(np.abs(x) < .03, l, x > 0)
        elif k.endswith(".R"): W[k] = W[k] * np.where(np.abs(x) < .03, 1 - l, x <= 0)
    for s in (".L", ".R"):
        W["LowerArm" + s] = W["LowerArm" + s] + W.pop("Hand" + s); q = (x > 0) if s == ".L" else (x <= 0); t = ss(.30, .36, np.abs(x)) * q; k = ss(.40, .505, np.abs(x)); W["LowerArm" + s] = W["LowerArm" + s] * (1 - t) + k * t; W["UpperArm" + s] = W["UpperArm" + s] * (1 - t) + (1 - k) * t       # the wide tube bends as a ring
        for b in ("Foot", "Toes", "LowerLeg"): W.pop(b + s, None)
    for b in ("Spine", "Hips", "Chest", "Neck"): W[b] = W[b] * ss(.36, .30, np.abs(x))
    hd = W.pop("Head"); W["Neck"] = W["Neck"] * .6; W["Chest"] = W["Chest"] + hd + W["Neck"] * .6667; k = list(W); M = np.stack([W[b] for b in k], 1); M /= np.maximum(M.sum(1, keepdims=True), 1e-9)
    for _ in range(14): M = M + .5 * (A @ M - M)
    M /= M.sum(1, keepdims=True); return of.hip_rule({b: M[:, j] for j, b in enumerate(k)}, X)


def slim(S):
    """Loose, but not fat: takes the simulated cloth in at waist, chest and upper arms; neckline, shoulders and cuffs stay."""
    P = S.copy(); ax = np.abs(P[:, 0]); z = P[:, 2]; arm = ss(.255, .34, ax); t = (1 - arm) * ss(1.43, 1.24, z); kx = np.interp(z, [HEM, HEM_TOP, 1.00, 1.15, 1.30], [.90, .88, .80, .80, .86]); ky = np.interp(z, [HEM, HEM_TOP, 1.00, 1.15, 1.30], [.93, .91, .82, .82, .86])
    P[:, 0] *= 1 - t * (1 - kx); P[:, 1] = .004 + (P[:, 1] - .004) * (1 - t * (1 - ky))
    k = arm * ss(CUFF_IN - .005, CUFF_IN - .11, ax) * .27; P[:, 1] *= 1 - k; P[:, 2] = 1.462 + (P[:, 2] - 1.462) * (1 - k)
    V, Fb = shoulders(); T, = triangulate(V, Fb); return of.push_out(P, None, V, T, .010, 2)


def hoodie_main():
    d = np.load(CACHE); n = int(d["b_n"]); S = d["b_sim"].astype(float); F1, F, R, pan = d["b_F1"], d["b_F"], d["b_rest0"].astype(float), d["b_pan"]; S = relax(S, adjacency(len(S), F1), 2, .5, (d["b_start"][:, 2] < HEM_TOP) | (np.abs(d["b_start"][:, 0]) > CUFF_IN)); S = slim(S); X = S[:n].copy()
    ax = {P_SLL: (-1, 0, 0), P_SLR: (1, 0, 0), P_CUFL: (-1, 0, 0), P_CUFR: (1, 0, 0)}; GC = unwrap(R, F, pan, d["b_cut"], lambda p: ax.get(int(p), (0, 0, 1))); A = adjacency(n, F); g = G(X, F, GC, pan, normalise(body_weights(X, A)), "hoodie"); g.hi = S; g.rest = d["b_start"][:n].astype(float); return g


def hood_weights(X, h):
    """On the seam exactly the weights of the hoodie (no gap in any pose), with the distance from it the head takes over."""
    from scipy.spatial import cKDTree
    nl = neckline(h); n = len(X); g = np.arange(n).reshape(HM, HN + 1); q = np.linspace(-1, 1, 400); LP = np.array([nl(a)[0] for a in q]); tr = cKDTree(LP); d, k = tr.query(X); W = {b: np.zeros(n) for b in h.W}
    for v in range(n):
        i, j = divmod(v, HN + 1); a, b, t = nl(seam_q(i, j))[1] if j in (0, HN) or i == HM - 1 else nl(q[k[v]])[1]
        for m in W: W[m][v] = h.W[m][a] * (1 - t) + h.W[m][b] * t
    d = d.reshape(HM, HN + 1); d[:, [0, HN]] = 0; d[HM - 1] = 0; d = d.reshape(-1); hw = ss(.020, .125, d); nk = np.clip(ss(0, .055, d) - hw, 0, 1) * .85; W = {k_: v * (1 - hw - nk) for k_, v in W.items()}; W["Head"] = W.get("Head", 0) + hw; W["Neck"] = W.get("Neck", 0) + nk; return normalise(W)


def slim_hood(S, A, edge):
    """The simulated hood stood far off the back of the head; this lays it closer to the skull. Opening (edge) and neck seam stay."""
    P = S.copy(); y, z = P[:, 1], P[:, 2]; up = ss(1.470, 1.545, z); bk = ss(-.10, .06, y) * up
    P[:, 1] = np.where(y > -.03, -.03 + (y + .03) * (1 - bk * .33), y); P[:, 0] *= 1 - bk * .12; P[:, 2] = np.where(z > 1.66, 1.66 + (z - 1.66) * (1 - bk * .07), z)
    V, F = head_collider(); T, = triangulate(V, F); Q = of.push_out(P, None, V, T, .012, 2); m = (ss(.02, .30, bk))[:, None]; P = P * (1 - m) + Q * m
    R = relax(P, A, 6, .5, edge); return P * (1 - m) + R * m


def hood_parts(h):
    d = np.load(CACHE); S = d["d_sim"].astype(float); F1, F, X0 = d["d_F1"], d["d_F"], d["d_rest"].astype(float); n = len(X0); S = relax(S, adjacency(len(S), F1), 2, .5); S = slim_hood(S, adjacency(len(S), F1), np.isin(np.arange(len(S)), np.concatenate(of.boundary_loops(F1)))); X = S[:n].copy(); W = hood_weights(X, h); rows = np.repeat(np.arange(HM), HN + 1); cols = np.tile(np.arange(HN + 1), HM); fc = cols[F].min(1); fr = rows[F].min(1)
    pan = np.where(fc < HN // 2, 21, 22); GC = unwrap(X0, F, pan, [], lambda p: (0, 0, 1)); Pg = X.reshape(HM, HN + 1, 3); ed = np.concatenate([np.zeros((1, HN + 1)), np.cumsum(np.linalg.norm(np.diff(Pg, axis=0), axis=2), 0)]).reshape(-1) * 1000
    nl = neckline(h); keep = [(i, j) for i in range(HM) for j in (0, HN)] + [(HM - 1, j) for j in range(1, HN)]
    for i, j in keep: X[i * (HN + 1) + j] = nl(seam_q(i, j))[0] + [0, -.007 * ss(.12, 0, i / (HM - 1)) * (j == 0), 0]
    Pg = X.reshape(HM, HN + 1, 3); g = G(X, F, GC, pan, W, "hood"); g.hi = S; g.ed = ed
    # inside: thick rolled hem at the face, then the fleece lining
    T, = triangulate(X, F); N = vnormals(X, T).reshape(HM, HN + 1, 3); m = HM; fw = unit(Pg[0] - Pg[1]); r0 = Pg[0]; L = [r0, r0 + fw * .0035 - N[0] * .0018, r0 + fw * .0035 - N[0] * .0062, r0 - N[0] * .0085, Pg[1] - N[1] * .0085, Pg[2] - N[2] * .0075] + [Pg[i] - N[i] * .0060 for i in range(3, m)]; Q = np.array(L); nr = len(Q); V = Q.reshape(-1, 3); f = grid_faces(nr, HN + 1); gc = grid_gc(Q); nn = np.cross(V[f[:, 2]] - V[f[:, 0]], V[f[:, 3]] - V[f[:, 1]]); c = V[f].mean(1)
    flip = (nn[HN * 6:] * (c[HN * 6:] - [0, 0, 1.64])).sum() > 0
    if flip: f, gc = f[:, ::-1], gc[:, ::-1]
    src = np.concatenate([np.zeros(4, int), np.arange(1, m)]); w = {k: v.reshape(HM, HN + 1)[src].reshape(-1) for k, v in W.items()}; fi = np.repeat(np.arange(nr - 1), HN); lin = G(V, f, gc, np.where(fi < 5, 23, 20), w, "hood"); lin.ed = np.repeat(np.concatenate([[0, 2, 5, 8], 8 + np.arange(1, m) * 9.]), HN + 1) + 60; return [g, lin]


def shirt_weights(X, h):
    """Exactly like the hoodie around it; build_hoodie.tuck_neck gives the skin below it the same weights."""
    return normalise(nearest_weights(X, h.V, h.W, 6))


def shirt_part(h):
    """Crew neck of a dark T-shirt in the opening at the throat."""
    from mathutils.bvhtree import BVHTree
    from mathutils import Vector
    V, F = head_collider(); T, = triangulate(V, F); b = BVHTree.FromPolygons([tuple(v) for v in V], [tuple(map(int, t)) for t in T]); n = 40; Z = [(1.500, .0005), (1.5025, .0030), (1.4985, .0048), (1.488, .0050), (1.480, .0040), (1.472, .0015), (1.462, -.0060)]; P = np.zeros((len(Z), n, 3))
    for j in range(n):
        a = 2 * math.pi * j / n; o = np.array([math.sin(a), -math.cos(a), 0])
        for i, (z, off) in enumerate(Z):
            z_ = z - .001 * (1 + math.cos(a)) / 2 - .002; q = b.ray_cast(Vector(np.array([0, .012, z_]) + o * .25), Vector(-o)); p = np.array(q[0]) if q[0] is not None else np.array([0, .012, z_]) + o * .07; r = min(np.linalg.norm((p - [0, .012, z_])[:2]), .086); P[i, j] = np.array([0, .012, z_]) + o * (r + off)
    X = P.reshape(-1, 3); f = grid_faces(len(Z), n, True); gc = grid_gc(P, True); f, gc = orient(X, f, gc, lambda c: c * [0, 0, 1] + [0, .012, -.01]); z = X[:, 2]; nk = .5 * ss(1.455, 1.50, z); return G(X, f, gc, np.full(len(f), 46), shirt_weights(X, h), "shirt")


def top_parts(rs):
    h = hoodie_main(); hood = hood_parts(h); pk = of.pocket_part(h, HEM_TOP + .010, .205, 1.16); cl, cr = of.cord_part(rs, "CordL", 1, (h, hood[0])), of.cord_part(rs, "CordR", -1, (h, hood[0])); return [h] + hood + [pk, cl, cr, of.eyelet_part(cl.eye, 1), of.eyelet_part(cr.eye, -1), shirt_part(h)] + of.turn_in(h, lambda m: m[2] < 1.0 or abs(m[0]) > .5, lambda m: (0, 0, 1) if m[2] < 1 else (-np.sign(m[0]), 0, 0))


if __name__ == "__main__" and "--sim" in sys.argv:
    if "hood" not in sys.argv: simulate_body()
    simulate_hood()
