"""The city around the skyscraper level: assets/models/towers/tw_city.glb (towers, blocks, streets, cars, trees) and its facade textures
assets/textures/world/tw_city_*.png.     python3 blender/tower_city.py [--tex]

World metres like the level (y = 0 is the start roof, the street is at rooftop_layout.STREET). Nobody can get closer than about
30 m, so a building is a few boxes with real proportions: podium, shaft, setbacks, plant room, crown. Vertex colours carry the tint of the
building, the darkening toward the street and the shadows that the buildings throw on each other for the sun of the level (the real
shadow map only reaches 130 m).
"""
import json, math, os, random, sys
import numpy as np
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path += [os.path.join(ROOT, "tools"), os.path.join(ROOT, "blender")]
import rooftop_layout as L
ST = L.STREET; PX0, PX1, PZ0, PZ1, _ = L.PODIUM
R = random.Random(21)


# ------------------------------------------------------------------------------------------------------ facade textures
def textures():
    """Four facades, 8 bays x 8 floors each. Every window has its own blind, interior and tilt, so nothing looks stamped."""
    from PIL import Image
    d = os.path.join(ROOT, "assets/textures/world"); N = 1024; rng = np.random.default_rng(5); y, x = np.mgrid[0:N, 0:N] / N * 8; cx, cy = x % 1, y % 1; ix, iy = x.astype(int), y.astype(int)
    noise = lambda k: np.asarray(Image.fromarray(rng.random((k, k)).astype(np.float32)).resize((N, N), Image.BICUBIC)); cell = lambda: rng.random((8, 8))[iy, ix]
    soft = sum(noise(k) * w for k, w in ((8, .5), (32, .3), (128, .2))); sm = lambda e, a: np.clip((a - e[0]) / (e[1] - e[0]), 0, 1)
    def rect(x0, x1, y0, y1, e=.012): return sm((x0, x0 + e), cx) * (1 - sm((x1 - e, x1), cx)) * sm((y0, y0 + e), cy) * (1 - sm((y1 - e, y1), cy))      # cy runs down from the floor above
    def write(n, wall, win, tint, rough, extra=None):
        blind = cell(); drop = np.where(cell() > .45, blind * .8, 0); wy = cy; inside = .035 + .05 * cell() + .05 * noise(64); glass = inside[..., None] * np.array((.75, .95, 1.1)); bl = (np.array((.55, .54, .50)) * (.6 + .4 * cell())[..., None])
        g = np.where(((wy - .12) < drop * .8)[..., None], bl * .55, glass); col = np.clip(wall, 0, 1) * (1 - win[..., None]) + g * win[..., None]
        edge = np.clip(win - np.roll(win, 7, 0), 0, 1); col *= (1 - .55 * edge)[..., None]                       # shade below the lintel
        ro = np.where(win > .5, .08 + .10 * cell(), rough); me = np.where(win > .5, .35, 0.0)
        s = lambda a: Image.fromarray((np.clip(a, 0, 1) * 255 + .5).astype(np.uint8)); srgb = np.where(col < .0031, col * 12.92, 1.055 * np.maximum(col, 1e-6) ** (1 / 2.4) - .055)
        s(srgb).save(f"{d}/tw_city_{n}_color.png"); s(np.stack([1 - .3 * edge, ro, me], -1)).save(f"{d}/tw_city_{n}_orm.png")
        h = win * -1.0; gx, gy = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * .6, (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * .6; til = (cell() - .5) * .012 * win; nn = np.stack([-gx + til, gy + til, np.ones_like(h)], -1); nn /= np.linalg.norm(nn, axis=-1, keepdims=True); s(nn * .5 + .5).save(f"{d}/tw_city_{n}_normal.png")
    drip = np.clip(1 - .25 * np.abs(noise(40) - .5) * (cy > .8), .7, 1)
    base = lambda c, a=.25: np.array(c) * ((1 - a) + a * 2 * soft)[..., None] * drip[..., None]
    write("grid", base((.42, .40, .37)), rect(.16, .84, .16, .80), 0, .85)                                       # concrete frame, deep windows
    w = rect(-.1, 1.1, .20, .72); mull = np.minimum(np.abs(cx * 2 % 1 - .5), 1) > .47; write("band", base((.46, .47, .48)), w * np.where((cx * 2 % 1 < .04), .0, 1.0), 0, .6)
    flats = np.maximum(rect(.10, .44, .22, .70), rect(.56, .92, .10, .96)); balc = ((cx > .50) & (cx < .98) & (cy > .62) & (cy < .96)); wl = base((.48, .43, .37)); wl = np.where(balc[..., None], base((.30, .31, .32)), wl); write("flat", wl, flats * ~balc, 0, .9)
    brick = base((.30, .155, .11), .3) * (1 - .10 * ((y * 40 % 1) < .18))[..., None]; br = rect(.24, .76, .18, .76); sill = (cy > .76) & (cy < .81) & (cx > .2) & (cx < .8); write("brick", np.where(sill[..., None], base((.45, .43, .40)), brick), br, 0, .9)


# ------------------------------------------------------------------------------------------------------ where things stand
def axis(lo, hi, far):
    """street centre lines along one axis; the block of the level (lo..hi) stays one piece"""
    a = [lo - 11.0]; b = [hi + 11.0]
    while a[-1] > -far: a.append(a[-1] - R.uniform(62, 104))
    while b[-1] < far: b.append(b[-1] + R.uniform(62, 104))
    return a[::-1] + b


def plan():
    far = 1150; X, Z = axis(PX0, PX1, far), axis(PZ0, PZ1, far); mx, mz = (PX0 + PX1) / 2, (PZ0 + PZ1) / 2; blocks, houses = [], []
    for i in range(len(X) - 1):
        for j in range(len(Z) - 1):
            x0, x1, z0, z1 = X[i] + 11, X[i + 1] - 11, Z[j] + 11, Z[j + 1] - 11; c = ((x0 + x1) / 2 - mx, (z0 + z1) / 2 - mz); d = math.hypot(*c); own = abs(x0 - PX0) < 1 and abs(z0 - PZ0) < 1; park = not own and R.random() < .06 and d > 150; blocks.append((x0, x1, z0, z1, park, d))
            if own or park or d > far: continue
            dens = math.exp(-(d / 420) ** 2) + .55 * math.exp(-((c[0] - 620) ** 2 + (c[1] + 420) ** 2) / 240 ** 2) + .45 * math.exp(-((c[0] + 560) ** 2 + (c[1] - 560) ** 2) / 200 ** 2)
            nx, nz = (2 if x1 - x0 > 52 else 1), (2 if z1 - z0 > 56 else 1)
            if d > 750: nx, nz = (R.choice((1, 2)), 1)
            for a in range(nx):
                for b in range(nz):
                    w, e = (x1 - x0 - 6) / nx, (z1 - z0 - 6) / nz; a0, b0 = x0 + 3 + w * a, z0 + 3 + e * b; g = .8
                    h = 22 + 34 * R.random() + dens * 175 * R.random() ** 1.2 + (95 * dens if R.random() < .25 else 0)
                    if d < 190: h = min(h, R.uniform(70, 150) if R.random() < .6 else R.uniform(150, 205))
                    if 190 <= d < 700 and R.random() < .34: h = R.uniform(135, 262) * (.72 + .28 * dens)
                    houses.append([a0 + g, a0 + w - g, b0 + g, b0 + e - g, h, d])
    return X, Z, blocks, houses


class Mesh:
    def __init__(s): s.b = {}
    def quad(s, sec, mat, P, N, UV, C):
        mat = {"tw_curtain": "tw_city_glass", "tw_cassette": "tw_city_metal"}.get(mat, mat); v = s.b.setdefault(sec, {}).setdefault(mat, [[], [], [], []]); v[0].append(P); v[1].append([N] * 4); v[2].append(UV); v[3].append(C)


def build():
    X, Z, blocks, houses = plan(); M = Mesh(); mid = ((PX0 + PX1) / 2, (PZ0 + PZ1) / 2)
    sky = json.load(open(os.path.join(ROOT, "assets/sky/sky.json"))); s0 = sky["sun"]["direction_to_sun"]; want = (-.55, .42); turn = math.atan2(*want) - math.atan2(s0[0], s0[2]); c, s = math.cos(turn), math.sin(turn); sun = np.array((c * s0[0] + s * s0[2], s0[1], -s * s0[0] + c * s0[2])); sun /= np.linalg.norm(sun)
    lo, hi = [], []; rows = []                                                                # every box throws a shadow
    def put(a0, a1, b0, b1, y0, y1, mat, tint, roof, d): rows.append((a0, a1, b0, b1, y0, y1, mat, tint, roof, d)); lo.append((a0, y0, b0)); hi.append((a1, y1, b1))
    glassy = [(.80, .95, 1.05), (.95, .98, 1.0), (.70, .85, .85), (1.1, 1.02, .90), (.62, .74, .90)]; stone = [(1, 1, 1), (1.15, 1.1, 1.0), (.85, .85, .88), (.72, .70, .68), (1.2, 1.18, 1.14)]
    for a0, a1, b0, b1, h, d in houses:
        kind = R.choices(("tw_curtain", "tw_city_grid", "tw_city_band", "tw_city_flat", "tw_city_brick"), (5, 2, 3, 1, 0) if h > 110 else (2, 3, 2, 3, 3))[0]; t = R.choice(glassy if kind == "tw_curtain" else stone); roof = R.choice(((.55, .55, .56), (.80, .78, .74), (.42, .44, .47))); y = ST; w, e = a1 - a0, b1 - b0
        if h > 75:                                                                              # podium, shaft, sometimes a setback and a crown
            p = R.uniform(10, 24); put(a0, a1, b0, b1, y, y + p, R.choice(("tw_city_band", "tw_city_grid", kind)), t, roof, d); m = R.uniform(.06, .18); sx, sz = w * m, e * m; a0, a1, b0, b1 = a0 + sx * R.uniform(.4, 1.6), a1 - sx, b0 + sz * R.uniform(.4, 1.6), b1 - sz; y += p; top = ST + h
            if h > 120 and R.random() < .55: k = y + (top - y) * R.uniform(.55, .85); put(a0, a1, b0, b1, y, k, kind, t, roof, d); q = R.uniform(.10, .2); a0, a1, b0, b1 = a0 + (a1 - a0) * q, a1 - (a1 - a0) * q * R.choice((0, 1)), b0 + (b1 - b0) * q, b1 - (b1 - b0) * q * R.choice((0, 1)); y = k
            put(a0, a1, b0, b1, y, top, kind, t, roof, d)
        else:
            top = ST + h
            if R.random() < .4 and min(w, e) > 26: put(a0, a1, b0, b0 + e * .38, y, top, kind, t, roof, d); put(a0, a0 + w * .42, b0 + e * .38, b1, y, top - R.choice((0, 7, 10.5)), kind, t, roof, d)
            else: put(a0, a1, b0, b1, y, top, kind, t, roof, d)
        if d < 620:                                                                           # plant on the roof
            w, e = a1 - a0, b1 - b0
            for _ in range(R.choice((1, 2, 3)) if d < 400 else 1): u, v, q, r = R.uniform(.12, .45), R.uniform(.12, .45), R.uniform(4, 9), R.uniform(4, 8); xx, zz = a0 + w * u, b0 + e * v; put(xx, min(xx + q, a1 - 1.5), zz, min(zz + r, b1 - 1.5), top, top + R.uniform(2.5, 5.5), "tw_cassette", (.8, .8, .82), roof, d)
            if h > 120 and R.random() < .35: xx, zz = (a0 + a1) / 2, (b0 + b1) / 2; put(xx - .35, xx + .35, zz - .35, zz + .35, top, top + R.uniform(14, 34), "tw_cassette", (.9, .9, .9), roof, d)
    for n, t in L.TOWERS.items(): x0, x1, z0, z1 = t["rect"]; lo.append((x0, L.PODIUM[4], z0)); hi.append((x1, t["y"], z1))
    lo.append((PX0, ST, PZ0)); hi.append((PX1, L.PODIUM[4], PZ1)); lo, hi = np.array(lo), np.array(hi)
    def lit(P):
        """share of sun (0 shadow, 1 free) at points, rays against all boxes"""
        P = np.asarray(P, float); inv = 1 / np.where(np.abs(sun) < 1e-6, 1e-6, sun); near = (hi[:, 0] > P[:, 0].min() - 260) & (lo[:, 0] < P[:, 0].max() + 260) & (hi[:, 2] > P[:, 2].min() - 260) & (lo[:, 2] < P[:, 2].max() + 260); l, h_ = lo[near], hi[near]
        a = (l[None] - P[:, None]) * inv; b = (h_[None] - P[:, None]) * inv; t0 = np.minimum(a, b).max(2); t1 = np.maximum(a, b).min(2); return 1.0 - ((t1 > np.maximum(t0, .3)).any(1))
    SH = .42                                                                                  # what is left in a shadow (the sun gives about 2/3 of the light)
    def face(sec, mat, o, u, v, lu, lv, n, tint, tile, cellsize, uv0=(0, 0)):
        o, u, v, n = (np.array(q, float) for q in (o, u, v, n)); nu, nv = max(1, round(lu / cellsize)), max(1, round(lv / cellsize)); gu, gv = np.linspace(0, lu, nu + 1), np.linspace(0, lv, nv + 1); G = o + gu[:, None, None] * u + gv[None, :, None] * v
        k = lit(G.reshape(-1, 3) + n * .6).reshape(nu + 1, nv + 1) if n @ sun > 0 else np.ones((nu + 1, nv + 1)); depth = np.clip((G[..., 1] - ST) / 130, 0, 1); k = (SH + (1 - SH) * k) * (.50 + .50 * depth ** .7)
        for i in range(nu):
            for j in range(nv): q = ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)); M.quad(sec, mat, [G[a] for a in q], n, [(uv0[0] + gu[a] / tile[0], uv0[1] + gv[b] / tile[1]) for a, b in q], [tuple(np.clip(np.array(tint) * k[a] * .8, 0, 1)) + (1,) for a in q])
    TILE = {"tw_curtain": (6, 8), "tw_cassette": (3, 3), "tw_city_grid": (26, 29), "tw_city_band": (24, 30), "tw_city_flat": (30, 25), "tw_city_brick": (22, 27)}
    def sector(x, z): a = math.atan2(z - mid[1], x - mid[0]); return f"{'near' if math.hypot(x - mid[0], z - mid[1]) < 330 else 'far'}{int((a + math.pi) / (2 * math.pi) * 8) % 8}"
    for a0, a1, b0, b1, y0, y1, mat, tint, roof, d in rows:
        sec = sector((a0 + a1) / 2, (b0 + b1) / 2); tl = TILE[mat]; cs = 22 if d < 260 else 45 if d < 450 else 1e9; uv = (R.randrange(8) / 8, R.randrange(8) / 8); H = y1 - y0
        for o, u, n, w in (((a0, y0, b1), (1, 0, 0), (0, 0, 1), a1 - a0), ((a1, y0, b0), (-1, 0, 0), (0, 0, -1), a1 - a0), ((a1, y0, b1), (0, 0, -1), (1, 0, 0), b1 - b0), ((a0, y0, b0), (0, 0, 1), (-1, 0, 0), b1 - b0)):
            if d > 450 and (n[0] * ((a0 + a1) / 2 - mid[0]) + n[2] * ((b0 + b1) / 2 - mid[1])) > 0 and abs(n[0] * (a0 + a1 - 2 * mid[0]) + n[2] * (b0 + b1 - 2 * mid[1])) > 260: continue      # back sides nobody can see
            face(sec, mat, o, u, (0, 1, 0), w, H, n, tint, (w / max(1, round(w / tl[0] * 8)) * 8, tl[1]), cs, uv)
        if y1 < 75: face(sec, "tw_city_roof", (a0, y1, b1), (1, 0, 0), (0, 0, -1), a1 - a0, b1 - b0, (0, 1, 0), roof, (6, 6), cs)
        if d < 300 and y1 < 60 and a1 - a0 > 8:                                              # parapet: a darker line round the roof
            for q in ((a0, a1, b0, b0 + .5), (a0, a1, b1 - .5, b1), (a0, a0 + .5, b0, b1), (a1 - .5, a1, b0, b1)): face(sec, "tw_city_roof", (q[0], y1 + .02, q[3]), (1, 0, 0), (0, 0, -1), q[1] - q[0], q[3] - q[2], (0, 1, 0), (.95, .95, .95), (6, 6), 1e9)
    # ---- street level
    F = 1400.0
    def ground(x0, x1, z0, z1, y, mat, tint, cs, tile=(8, 8)): face(sector((x0 + x1) / 2, (z0 + z1) / 2), mat, (x0, y, z1), (1, 0, 0), (0, 0, -1), x1 - x0, z1 - z0, (0, 1, 0), tint, tile, cs)
    for i in range(len(X) - 1):
        for j in range(len(Z) - 1):
            d = math.hypot((X[i] + X[i + 1]) / 2 - mid[0], (Z[j] + Z[j + 1]) / 2 - mid[1]); ground(X[i], X[i + 1], Z[j], Z[j + 1], ST, "tw_city_road", (.42, .42, .44), 12 if d < 200 else 24 if d < 420 else 1e9)
    for x0, x1, z0, z1, park, d in blocks: ground(x0 - 1, x1 + 1, z0 - 1, z1 + 1, ST + .15, "tw_city_road" if not park else "tw_city_green", (.95, .93, .9) if not park else (1, 1, 1), 10 if d < 200 else 1e9)
    up = lambda x0, x1, z0, z1, mat, tint, y=ST + .05: ground(x0, x1, z0, z1, y, mat, tint, 1e9)
    for A, B, ax in ((X, Z, 0), (Z, X, 1)):
        for c_ in A:
            for p, q in zip(B, B[1:]):
                m = (p + q) / 2; dd = math.hypot((c_ if ax == 0 else m) - mid[0], (m if ax == 0 else c_) - mid[1])
                if dd > 330: continue
                r = lambda u0, u1, v0, v1, *a: up(u0, u1, v0, v1, *a) if ax == 0 else up(v0, v1, u0, u1, *a)
                for s_ in np.arange(p + 16, q - 18, 9): r(c_ - .09, c_ + .09, s_, s_ + 4, "tw_city_line", (1, 1, 1))
                for e_ in (-3.4, 3.4):
                    for s_ in np.arange(p + 16, q - 18, 9): r(c_ + e_ - .07, c_ + e_ + .07, s_, s_ + 4, "tw_city_line", (1, 1, 1))
                for end in (p + 11.2, q - 14.2):
                    for k in range(10): r(c_ - 8.6 + k * 1.8, c_ - 8.6 + k * 1.8 + .8, end, end + 3, "tw_city_line", (1, 1, 1))
                # cars with their paint, glass and shadow, mostly in lane, some parked
                for side in (-1, 1):
                    for lane, every in ((1.7, 17), (5.1, 21), (8.3, 9)):
                        s_ = p + 17 + R.uniform(0, 9)
                        while s_ < q - 20:
                            if R.random() < .62:
                                col = R.choice(((.75, .76, .78), (.10, .10, .11), (.30, .31, .33), (.85, .85, .84), (.42, .05, .04), (.05, .12, .28), (.85, .55, .04), (.2, .2, .2))); ln = R.uniform(4.2, 4.8); w = 1.85; cc = c_ + side * lane; hh = .75
                                if R.random() < .05: ln, w, hh, col = 11.5, 2.5, 2.9, (.80, .78, .70)
                                box = lambda a, b, l0, l1, y0, y1, colr, mt="tw_city_car": car((a, b, l0, l1) if ax == 0 else (l0, l1, a, b), y0, y1, colr, mt); r(cc - w / 2 - .15, cc + w / 2 + .15, s_ - .1, s_ + ln + .1, "tw_city_road", (.10, .10, .11), ST + .07); box(cc - w / 2, cc + w / 2, s_, s_ + ln, ST + .25, ST + .25 + hh, col)
                                if hh < 1: box(cc - w / 2 + .14, cc + w / 2 - .14, s_ + ln * .24, s_ + ln * .82, ST + 1.0, ST + 1.48, (.03, .035, .04)); box(cc - w / 2 + .2, cc + w / 2 - .2, s_ + ln * .36, s_ + ln * .70, ST + 1.47, ST + 1.50, col)
                            s_ += every * R.uniform(.7, 1.6)
                # street trees
                if dd < 260:
                    for side in (-1, 1):
                        for s_ in np.arange(p + 18, q - 18, 11.5):
                            if R.random() < .75: tree((c_ + side * 12.6, s_ + R.uniform(-1, 1)) if ax == 0 else (s_ + R.uniform(-1, 1), c_ + side * 12.6), R.uniform(2.1, 3.4))
    for x0, x1, z0, z1, park, d in blocks:
        if park and d < 420:
            for _ in range(46): tree((R.uniform(x0 + 3, x1 - 3), R.uniform(z0 + 3, z1 - 3)), R.uniform(2.5, 4.5))
    return M, sector, lit, SH


CARS = []; TREES = []
def car(r, y0, y1, c, mt):
    a0, a1, b0, b1 = r
    for o, u, v, n, lu, lv in (((a0, y1, b1), (1, 0, 0), (0, 0, -1), (0, 1, 0), a1 - a0, b1 - b0), ((a0, y0, b1), (1, 0, 0), (0, 1, 0), (0, 0, 1), a1 - a0, y1 - y0), ((a1, y0, b0), (-1, 0, 0), (0, 1, 0), (0, 0, -1), a1 - a0, y1 - y0), ((a1, y0, b1), (0, 0, -1), (0, 1, 0), (1, 0, 0), b1 - b0, y1 - y0), ((a0, y0, b0), (0, 0, 1), (0, 1, 0), (-1, 0, 0), b1 - b0, y1 - y0)):
        o, u, v = (np.array(q, float) for q in (o, u, v)); CARS.append((o, [o, o + u * lu, o + u * lu + v * lv, o + v * lv], n, c, mt))
def tree(p, r): TREES.append((p[0], p[1], r, R.uniform(.75, 1.15), R.uniform(0, 6.28)))


def main():
    import bpy
    M, sector, lit, SH = build_all()
    bpy.ops.wm.read_factory_settings(use_empty=True); total = 0; mats = {}
    for sec, by in sorted(M.b.items()):
        V, F, N, U, C, I, names = [], [], [], [], [], [], sorted(by)
        for k, m in enumerate(names):
            p, n, u, c = by[m]
            for i in range(len(p)): F.append([len(V) + j for j in range(len(p[i]))]); V += [(q[0], -q[2], q[1]) for q in p[i]]; N += [(q[0], -q[2], q[1]) for q in n[i]]; U += u[i]; C += c[i]; I.append(k)
        me = bpy.data.meshes.new("city_" + sec); [me.materials.append(mats.setdefault(m, bpy.data.materials.get(m) or bpy.data.materials.new(m))) for m in names]; me.from_pydata(V, [], F); me.uv_layers.new(name="UVMap").data.foreach_set("uv", np.array(U, np.float32).ravel()); me.polygons.foreach_set("material_index", I); me.polygons.foreach_set("use_smooth", [True] * len(F)); me.normals_split_custom_set(N)
        ca = me.color_attributes.new("Color", "FLOAT_COLOR", "CORNER"); ca.data.foreach_set("color", np.array(C, np.float32).ravel()); me.color_attributes.active_color = ca; me.color_attributes.render_color_index = 0
        for m in me.materials: m.use_backface_culling = True
        bpy.context.scene.collection.objects.link(bpy.data.objects.new("city_" + sec, me)); t = sum(len(f) - 2 for f in F); total += t
    bpy.ops.export_scene.gltf(filepath=os.path.join(ROOT, "assets/models/towers/tw_city.glb"), export_format="GLB", export_yup=True, export_materials="EXPORT", export_apply=False, export_vertex_color="ACTIVE", export_all_vertex_colors=True); print(f"tw_city: {total} triangles in {len(M.b)} sectors")


def build_all():
    """streets and houses first, then cars and trees with the light of the place they stand in"""
    M, sector, lit, SH = build(); near = CARS
    if near:
        P = np.array([a[0] for a in near]) + (0, .5, 0); k = np.concatenate([lit(P[i:i + 400]) for i in range(0, len(P), 400)])
        for (o, pts, n, c, mt), q in zip(near, k): f = (SH + (1 - SH) * q) * .8; M.quad(sector(o[0], o[2]), mt, pts, n, [(0, 0), (1, 0), (1, 1), (0, 1)], [tuple(min(v * f, 1) for v in c) + (1,)] * 4)
    for x, z, r, g, a in TREES:                                                               # crown: a lumpy low dome, seen from above
        k = lit(np.array([(x, ST + 5, z)]))[0]; f = (SH + (1 - SH) * k) * g; rings = [(1.0, 3.4), (.92, 5.4), (.5, 7.4)]; n = 6; sec = sector(x, z); rng = [1 + .22 * math.sin(a * 3 + i * 2.4) for i in range(n)]
        pt = lambda i, j: np.array((x + r * rings[j][0] * rng[i % n] * math.cos(a + i * 1.0472 + j * .3), ST + rings[j][1] * (.6 + r * .16), z + r * rings[j][0] * rng[i % n] * math.sin(a + i * 1.0472 + j * .3)))
        for j in range(2):
            for i in range(n): q = [pt(i + 1, j), pt(i, j), pt(i, j + 1), pt(i + 1, j + 1)]; m = np.mean(q, 0) - (x, ST + 3.5, z); m /= np.linalg.norm(m); s_ = (.45 + .55 * j / 1) * f; M.quad(sec, "tw_city_green", q, tuple(m), [(p[0] / 3, p[2] / 3) for p in q], [(s_, s_, s_, 1)] * 4)
        cap = [pt(i, 2) for i in range(n)][::-1]; [M.quad(sec, "tw_city_green", [cap[0], cap[i], cap[i + 1], cap[min(i + 2, 5)]], (0, 1, 0), [(p[0] / 3, p[2] / 3) for p in (cap[0], cap[i], cap[i + 1], cap[min(i + 2, 5)])], [(f, f, f, 1)] * 4) for i in (1, 3)]
    return M, sector, lit, SH


if __name__ == "__main__":
    if "--tex" in sys.argv or not os.path.exists(os.path.join(ROOT, "assets/textures/world/tw_city_grid_color.png")): textures()
    main()
