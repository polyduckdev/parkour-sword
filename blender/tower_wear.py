"""Wear of the skyscraper roofs, painted into the vertex colours of the tower models (no texture, no extra draw call):
dirt in the corners of walls and round everything that stands on the roof, washed-out and dark areas over metres, run-off on walls.
Big faces are cut into small ones for it. Terrace slabs are cut along their joints and every slab shows another slab of the
texture in its own tone, so the 2 m tile never repeats. Used by tower_arch.py."""
import math
import numpy as np
import rooftop_layout as L

FLOOR = {"tw_paver": .5, "tw_bitumen": .8, "tw_gravel": .8, "tw_deck": .9, "tw_helipad": 1.0}
WALL = ("tw_concrete", "tw_panel", "tw_render", "tw_cassette", "tw_louver")
DEEP = 9.0                      # walls are cut down to this far below the roof
_rng = np.random.default_rng(77)
_N = _rng.random((4, 64, 64))


def noise(x, z, size, k=0):
    """smooth 0..1, one value per point, blobs of `size` metres"""
    u, v = np.asarray(x) / size + 100, np.asarray(z) / size + 100; i, j = np.floor(u).astype(int), np.floor(v).astype(int); f, g = u - i, v - j; f, g = f * f * (3 - 2 * f), g * g * (3 - 2 * g); n = lambda a, b: _N[k][a % 64, b % 64]
    return (n(i, j) * (1 - f) + n(i + 1, j) * f) * (1 - g) + (n(i, j + 1) * (1 - f) + n(i + 1, j + 1) * f) * g


def hsh(i, j, k): v = math.sin(i * 127.1 + j * 311.7 + k * 74.7) * 43758.5453; return v - math.floor(v)


def obstacles(tower):
    """footprints (x0, x1, z0, z1) of everything that stands on this roof"""
    import importlib.util, os
    sp = importlib.util.spec_from_file_location("build_rooftops", os.path.join(os.path.dirname(os.path.abspath(L.__file__)), "build_rooftops.py")); br = importlib.util.module_from_spec(sp); sp.loader.exec_module(br); y = L.TOWERS[tower]["y"]; out = []
    for b in [*[b for b in br.boxes() if b[1] != "Body"], *[br.prop_box(p) for p in L.PROPS if p[1] not in br.ON_WALL]]:
        if abs(b[4] - y) < .25 and b[5] > y + .08: out.append((b[2], b[3], b[6], b[7]))
    for r in L.RAMPS:
        if r[1] == tower: out.append(r[2])
    x0, x1, z0, z1 = L.TOWERS[tower]["rect"]                                                # higher neighbours are walls too
    for n, t in L.TOWERS.items():
        if n != tower and t["y"] > y + .5: a = t["rect"]; out.append(a) if a[0] < x1 + .3 and a[1] > x0 - .3 and a[2] < z1 + .3 and a[3] > z0 - .3 else None
    return np.array(out, float).reshape(-1, 4)


def near(obs, x, z):
    """distance to the nearest foot of a wall"""
    if not len(obs): return np.full(np.shape(x), 9.0)
    dx = np.maximum(np.maximum(obs[:, 0] - x[..., None], x[..., None] - obs[:, 1]), 0); dz = np.maximum(np.maximum(obs[:, 2] - z[..., None], z[..., None] - obs[:, 3]), 0); return np.hypot(dx, dz).min(-1)


def floor_colour(obs, x, z, mat, tone=1.0):
    d = near(obs, x, z); k = .46 * np.exp(-d / .38) + .16 * np.exp(-d / 1.6); big = noise(x, z, 5.5, 0); mid = noise(x, z, 1.7, 1); stain = np.clip((noise(x, z, 3.1, 2) * .7 + mid * .3 - .56) / .16, 0, 1); pale = np.clip((noise(x, z, 4.3, 3) - .62) / .2, 0, 1)
    v = (.80 + .26 * big + .12 * (mid - .5)) * (1 - k) * (1 - .34 * stain) * (1 + (.22 if mat != "tw_paver" else .10) * pale) * tone; w = k + .5 * stain * .6
    return np.stack([v * (1 + .03 * pale), v * (1 - .05 * w), v * (1 - .17 * w)], -1)


def wall_colour(feet, top, u, y, seed):
    """u = metres along the wall"""
    d = np.min([np.where(y > f - .06, np.abs(y - f), 9.0) for f in feet], 0); k = .42 * np.exp(-d / .30) + .14 * np.exp(-d / 1.3); run = np.clip((noise(u, np.zeros_like(u) + seed, .9, 1) - .48) / .3, 0, 1) * np.exp(-np.maximum(top - y, 0) / 1.5); big = noise(u, y * .7 + seed, 4.5, 2); v = (.82 + .24 * big) * (1 - k) * (1 - .36 * run); w = k + .4 * run
    return np.stack([v, v * (1 - .04 * w), v * (1 - .13 * w)], -1)


def cuts(a, b, cell):
    """grid lines of the world between a and b; no slivers"""
    c = [v * cell for v in range(math.ceil(a / cell), math.floor(b / cell) + 1)]; return [a, *[v for v in c if a + .02 < v < b - .02], b]


def apply(g, tower):
    """cuts the big level faces of g and fills g.C with one colour per corner"""
    t = L.TOWERS[tower]; roof = t["y"]; obs = obstacles(tower); x0, x1, z0, z1 = t["rect"]; feet = [roof] + [n["y"] for m, n in L.TOWERS.items() if m != tower and n["y"] < roof and n["rect"][0] < x1 + .3 and n["rect"][1] > x0 - .3 and n["rect"][2] < z1 + .3 and n["rect"][3] > z0 - .3]
    P, N, U, M, C = [], [], [], [], []
    def add(p, n, u, m, c): P.append(p); N.append(n); U.append(u); M.append(m); C.append(c)
    one = lambda k: [(1, 1, 1)] * k
    for p, n, u, m in zip(g.P, g.N, g.U, g.M):
        q = np.array(p, float); nn = np.cross(q[1] - q[0], q[2] - q[0]); nn = nn / max(np.linalg.norm(nn), 1e-9); lo, hi = q.min(0), q.max(0); sz = hi - lo
        flat4 = len(p) == 4 and min(np.sort(np.abs(nn))[:2]) < 1e-6 and np.sort(np.abs(nn))[1] < 1e-6 and all(min(abs(v[i] - lo[i]), abs(v[i] - hi[i])) < 1e-6 for v in q for i in range(3))
        if m in FLOOR and flat4 and nn[1] > .9 and lo[1] > roof - .2:
            A = np.array([[v[0], v[2], 1] for v in q]); su = np.linalg.lstsq(A, np.array(u, float), rcond=None)[0]; cell = FLOOR[m]; slab = m == "tw_paver"; X, Z = cuts(lo[0], hi[0], cell), cuts(lo[2], hi[2], cell)
            for a, b in zip(X, X[1:]):
                for c, d in zip(Z, Z[1:]):
                    r = [V(a, lo[1], d), V(b, lo[1], d), V(b, lo[1], c), V(a, lo[1], c)]; uu = np.array([[v[0], v[2], 1] for v in r]) @ su; i, j = math.floor((a + b) / 2 / cell), math.floor((c + d) / 2 / cell); xx, zz = np.array([v[0] for v in r]), np.array([v[2] for v in r]); tone = 1.0
                    if slab:
                        uu = uu + .5 * np.array([int(hsh(i, j, 1) * 4), int(hsh(i, j, 2) * 4)]); h = hsh(i, j, 3); tone = .84 + .26 * hsh(i, j, 4); tone = tone * (1.28 if h > .965 else .62 if h < .05 else 1.0)
                        xx = xx * .35 + .65 * xx.mean(); zz = zz * .35 + .65 * zz.mean()                     # a slab is dirty as a whole, with a slight change inside
                    add(r, [(0, 1, 0)] * 4, [tuple(v) for v in uu], m, [tuple(v) for v in floor_colour(obs, xx, zz, m, tone)])
            continue
        if m in WALL and flat4 and abs(nn[1]) < .1 and sz[1] > .34 and max(sz[0], sz[2]) > .5 and hi[1] > roof - DEEP:
            ax = 0 if sz[0] > sz[2] else 2; A = np.array([[v[ax], v[1], 1] for v in q]); su = np.linalg.lstsq(A, np.array(u, float), rcond=None)[0]; off = nn; ccw = np.cross(V(1, 0, 0) if ax == 0 else V(0, 0, 1), V(0, 1, 0)) @ nn > 0
            H = cuts(lo[ax], hi[ax], .7); yl = max(lo[1], roof - DEEP); ys = cuts(yl, hi[1], .7); ys = sorted({*ys, *[f + e for f in feet for e in (0, .12, .35) if yl + .05 < f + e < hi[1] - .05]}); ys = ([lo[1]] if lo[1] < yl - .01 else []) + ys; top = hi[1]; seed = lo[2 - ax] * .37 + (nn.sum() > 0) * 5.3
            for a, b in zip(H, H[1:]):
                for c, d in zip(ys, ys[1:]):
                    r = []
                    for s, yy in ((a, c), (b, c), (b, d), (a, d)): v = lo.copy(); v[ax] = s; v[1] = yy; r.append(v)
                    if not ccw: r = r[::-1]
                    uu = np.array([[v[ax], v[1], 1] for v in r]) @ su; add(r, [tuple(nn)] * 4, [tuple(v) for v in uu], m, [tuple(v) for v in wall_colour(feet, top, np.array([v[ax] for v in r]), np.array([v[1] for v in r]), seed)])
            continue
        add(p, n, u, m, one(len(p)))
    g.P, g.N, g.U, g.M, g.C = P, N, U, M, C


def V(*a): return np.array(a, float)
