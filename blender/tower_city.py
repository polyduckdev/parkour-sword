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
            core = 1.25 * math.exp(-((c[0] - 400) ** 2 + (c[1] + 330) ** 2) / 210 ** 2) + .8 * math.exp(-((c[0] + 430) ** 2 + (c[1] + 420) ** 2) / 170 ** 2) + .7 * math.exp(-((c[0] + 480) ** 2 + (c[1] - 520) ** 2) / 200 ** 2) + .8 * math.exp(-((c[0] - 640) ** 2 + (c[1] - 240) ** 2) / 200 ** 2); dens = math.exp(-(d / 420) ** 2) + core      # four centres beside our own
            nx, nz = (2 if x1 - x0 > 52 else 1), (2 if z1 - z0 > 56 else 1)
            if d > 750: nx, nz = (R.choice((1, 2)), 1)
            for a in range(nx):
                for b in range(nz):
                    w, e = (x1 - x0 - 6) / nx, (z1 - z0 - 6) / nz; a0, b0 = x0 + 3 + w * a, z0 + 3 + e * b; g = .8
                    h = 22 + 34 * R.random() + dens * 175 * R.random() ** 1.2 + (95 * dens if R.random() < .25 else 0)
                    if d < 190: h = min(h, R.uniform(70, 150) if R.random() < .6 else R.uniform(150, 205))
                    if 190 <= d < 700 and R.random() < .34: h = R.uniform(135, 262) * (.72 + .28 * dens)
                    if d >= 230 and core > .35 and R.random() < .75: h = max(h, 150 + 175 * min(core, 1.1) * R.random() ** .8)
                    houses.append([a0 + g, a0 + w - g, b0 + g, b0 + e - g, h, d])
    return X, Z, blocks, houses


class Mesh:
    def __init__(s): s.b = {}
    def quad(s, sec, mat, P, N, UV, C):
        mat = {"tw_curtain": "tw_city_glass", "tw_cassette": "tw_city_metal"}.get(mat, mat); e1, e2 = np.subtract(P[1], P[0]), np.subtract(P[2], P[0])
        if np.dot(np.cross(e1, e2), N) < 0: P, UV, C = P[::-1], UV[::-1], C[::-1]              # front = the side the normal points to
        v = s.b.setdefault(sec, {}).setdefault(mat, [[], [], [], []]); v[0].append(P); v[1].append([N] * 4); v[2].append(UV); v[3].append(C)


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
    BAY = {"tw_curtain": (4, 2, 4, 2), "tw_cassette": (1, 1, 4, 4)}                            # bays and floors in one picture, and in one module
    def modules(sec, mat, o, u, n, lu, lv, tint, tl):
        """facade face cut into modules; windows stay whole because the cuts lie between the bays"""
        bx, by, mx, my = BAY.get(mat, (8, 8, 4, 4)); nb = max(1, round(lu / tl[0] * bx)); bw = lu / nb; fh = tl[1] / by; us = [*range(0, nb, mx), nb]; top = lv / fh; vs = [*np.arange(0, top - .05, my), top]; o, u, n = (np.array(q, float) for q in (o, u, n)); v = np.array((0, 1., 0))
        for i, j in zip(us, us[1:]):
            for k, l in zip(vs, vs[1:]):
                P = [o + u * bw * a + v * fh * b for a, b in ((i, k), (j, k), (j, l), (i, l))]; q = lit(np.array(P) + n * .6) if n @ sun > 0 else np.ones(4); f = [(SH + (1 - SH) * q[m_]) * (.50 + .50 * np.clip((P[m_][1] - ST) / 130, 0, 1) ** .7) for m_ in range(4)]; ox, oy = R.randrange(bx) / bx, R.randrange(by) / by; g = R.uniform(.92, 1.05)
                M.quad(sec, mat, P, n, [(ox + a / bx, oy + b / by) for a, b in ((0, 0), (j - i, 0), (j - i, l - k), (0, l - k))], [tuple(np.clip(np.array(tint) * e * g * .8, 0, 1)) + (1,) for e in f])
        return bw, nb, fh
    def relief(sec, mat, o, u, n, lu, lv, tint, bw, nb, fh, r):
        """piers or floor slabs that stand out of the facade, and a cornice: real edges against the sky, real shade"""
        o, u, n = (np.array(q, float) for q in (o, u, n)); v = np.array((0, 1., 0)); kl = tuple(.9 * t_ for t_ in tint)
        def block(a0, a1, c0, c1, dp, tn, mt="tw_city_plain"):
            p = lambda a, c, e: o + u * a + v * c + n * e
            shade = lambda nn, c: tuple(np.clip(np.array(tn) * (.50 + .50 * np.clip((o[1] + c - ST) / 130, 0, 1) ** .7) * .8 * (1 if nn else .55), 0, 1)) + (1,)
            for pts, nr, br in (([p(a0, c0, dp), p(a1, c0, dp), p(a1, c1, dp), p(a0, c1, dp)], n, 1), ([p(a0, c0, 0), p(a0, c0, dp), p(a0, c1, dp), p(a0, c1, 0)], -u, 1), ([p(a1, c0, dp), p(a1, c0, 0), p(a1, c1, 0), p(a1, c1, dp)], u, 1), ([p(a0, c1, dp), p(a1, c1, dp), p(a1, c1, 0), p(a0, c1, 0)], v, 1), ([p(a0, c0, 0), p(a1, c0, 0), p(a1, c0, dp), p(a0, c0, dp)], -v, 0)):
                if max(np.linalg.norm(pts[1] - pts[0]), np.linalg.norm(pts[2] - pts[1])) < .5: continue
                w_, h_ = np.linalg.norm(pts[1] - pts[0]), np.linalg.norm(pts[2] - pts[1]); M.quad(sec, mt, pts, nr, [(0, 0), (w_ / 2.5, 0), (w_ / 2.5, h_ / 2.5), (0, h_ / 2.5)], [shade(br, c0), shade(br, c0), shade(br, c1), shade(br, c1)])
        low = max(0.0, -75 - o[1])                                                            # nobody sees this deep down the street at an angle that shows relief
        if r == "slab":
            for k in range(1, int(lv / fh)):
                if k * fh > low: block(-.3, lu + .3, k * fh - .30, k * fh + .12, .42, kl)
        elif r == "pier":
            for i in range(0, nb + 1): block(max(i * bw - .28, -.3), min(i * bw + .28, lu + .3), low, lv, .38, kl)
        elif r == "frame":
            for i in range(0, nb + 1, 4): block(max(i * bw - .22, 0), min(i * bw + .22, lu), low, lv, .30, kl)
            for k in range(8, int(lv / fh), 8):
                if k * fh > low: block(0, lu, k * fh - .9, k * fh, .22, tuple(.35 * t_ for t_ in tint))    # plant floor: a dark band
        if lv > 9: block(-.5, lu + .5, lv - .5, lv + 1.1, .5, tuple(1.05 * t_ for t_ in tint))
    spots = []; wanted = [n_ for n_ in ("raccoon", "wallart_bird", "piece_oben", "wallart_prism", "roller_angst")]
    for a0, a1, b0, b1, y0, y1, mat, tint, roof, d in rows:
        sec = sector((a0 + a1) / 2, (b0 + b1) / 2); tl = TILE[mat]; cs = 22 if d < 260 else 45 if d < 450 else 1e9; uv = (R.randrange(8) / 8, R.randrange(8) / 8); H = y1 - y0
        for o, u, n, w in (((a0, y0, b1), (1, 0, 0), (0, 0, 1), a1 - a0), ((a1, y0, b0), (-1, 0, 0), (0, 0, -1), a1 - a0), ((a1, y0, b1), (0, 0, -1), (1, 0, 0), b1 - b0), ((a0, y0, b0), (0, 0, 1), (-1, 0, 0), b1 - b0)):
            if d > 450 and (n[0] * ((a0 + a1) / 2 - mid[0]) + n[2] * ((b0 + b1) / 2 - mid[1])) > 0 and abs(n[0] * (a0 + a1 - 2 * mid[0]) + n[2] * (b0 + b1 - 2 * mid[1])) > 260: continue      # back sides nobody can see
            toward = n[0] * ((a0 + a1) / 2 - mid[0]) + n[2] * ((b0 + b1) / 2 - mid[1]) < 0; side = {(0, 1): "S", (0, -1): "N", (1, 0): "E", (-1, 0): "W"}[(n[0], n[2])]; mc = np.array((o[0] + u[0] * w / 2, y1, o[2] + u[2] * w / 2)); dm = math.hypot(mc[0] - mid[0], mc[2] - mid[1])
            if d < 260 and wanted and toward and w > 14 and H > 30 and y1 > -14 and dm < 260 and not any(np.linalg.norm(mc - q_) < 60 for q_ in [x_["c"] for x_ in spots]):      # blind party wall with a picture as high as a house
                modules(sec, "tw_city_plain", o, u, n, w, H, tuple(min(1, 1.1 * t_) for t_ in tint), (10, 10)); asp = dict(raccoon=.75, wallart_bird=1, piece_oben=2, wallart_prism=1, roller_angst=4)[wanted[0]]; ph = min(w * .84 / asp, 30.0); spots.append(dict(img=wanted.pop(0), c=mc, side=side, pos=[float(mc[0]), float(y1 - ph / 2 - 3.0), float(mc[2])], w=float(ph * asp), h=float(ph))); continue
            if d < 450 and H > 7: bw, nb, fh = modules(sec, mat, o, u, n, w, H, tint, tl)
            else: face(sec, mat, o, u, (0, 1, 0), w, H, n, tint, (w / max(1, round(w / tl[0] * 8)) * 8, tl[1]), cs, uv); continue
            if d < 330 and H > 12 and y1 > -95: relief(sec, mat, o, u, n, w, H, tint, bw, nb, fh, {"tw_city_band": "slab", "tw_city_flat": "slab", "tw_city_grid": "pier", "tw_curtain": "frame"}.get(mat, ""))
        if y1 < 75: face(sec, "tw_city_roof", (a0, y1, b1), (1, 0, 0), (0, 0, -1), a1 - a0, b1 - b0, (0, 1, 0), roof, (6, 6), cs)
        if d < 300 and y1 < 60 and a1 - a0 > 8:                                              # parapet: a darker line round the roof
            for q in ((a0, a1, b0, b0 + .5), (a0, a1, b1 - .5, b1), (a0, a0 + .5, b0, b1), (a1 - .5, a1, b0, b1)): face(sec, "tw_city_roof", (q[0], y1 + .02, q[3]), (1, 0, 0), (0, 0, -1), q[1] - q[0], q[3] - q[2], (0, 1, 0), (.95, .95, .95), (6, 6), 1e9)
    json.dump([{k: v for k, v in q.items() if k != "c"} for q in spots], open(os.path.join(ROOT, "tools/city_art.json"), "w"), indent=1); print("walls with pictures:", [q["img"] for q in spots])
    roofs(rows, M, sector, mid); landmarks(M, sector, mid)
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


def solidbox(M, sec, mat, x0, x1, y0, y1, z0, z1, tint, under=False, lum=1.0):
    c = lambda k: tuple(min(1, v * k * lum * .8) for v in tint) + (1,)
    for p, n, k in (([(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], (0, 0, 1), 1), ([(x1, y0, z0), (x0, y0, z0), (x0, y1, z0), (x1, y1, z0)], (0, 0, -1), .8), ([(x1, y0, z1), (x1, y0, z0), (x1, y1, z0), (x1, y1, z1)], (1, 0, 0), .8), ([(x0, y0, z0), (x0, y0, z1), (x0, y1, z1), (x0, y1, z0)], (-1, 0, 0), 1), ([(x0, y1, z1), (x1, y1, z1), (x1, y1, z0), (x0, y1, z0)], (0, 1, 0), 1), ([(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)], (0, -1, 0), .5)):
        if n[1] < 0 and not under: continue
        e1, e2 = (math.dist(p[0], p[1]), math.dist(p[1], p[2])); M.quad(sec, mat, p, n, [(0, 0), (e1 / 2.5, 0), (e1 / 2.5, e2 / 2.5), (0, e2 / 2.5)], [c(k)] * 4)


def rod(M, sec, mat, a, b, w, tint, lum=1.0):
    """thin square bar between two points"""
    a, b = np.array(a, float), np.array(b, float); z = (b - a) / np.linalg.norm(b - a); x = np.cross((0, 1., 0) if abs(z[1]) < .9 else (1., 0, 0), z); x /= np.linalg.norm(x); y = np.cross(z, x); h = w / 2
    for n, s_ in ((x, y), (y, -x), (-x, -y), (-y, x)): p = [a + n * h - s_ * h, a + n * h + s_ * h, b + n * h + s_ * h, b + n * h - s_ * h]; M.quad(sec, mat, p, tuple(n), [(0, 0), (w, 0), (w, 1), (0, 1)], [tuple(min(1, v * lum * .8) for v in tint) + (1,)] * 4)


def lathe(M, sec, mat, x, z, rings, tint, n=12, bands=None):
    """round tower from (height, radius) rings"""
    for k, ((y0, r0), (y1, r1)) in enumerate(zip(rings, rings[1:])):
        t = tint if bands is None else bands[k % len(bands)]
        for i in range(n):
            a, b = i / n * 2 * math.pi, (i + 1) / n * 2 * math.pi; q = lambda ang, r, y: (x + r * math.cos(ang), y, z - r * math.sin(ang)); m = (a + b) / 2; sl = (r0 - r1) / max(y1 - y0, .01); nn = np.array((math.cos(m), sl, -math.sin(m))); nn /= np.linalg.norm(nn); g = tuple(min(1, v * .8) for v in t) + (1,); M.quad(sec, mat, [q(a, r0, y0), q(b, r0, y0), q(b, r1, y1), q(a, r1, y1)], tuple(nn), [(i / 2, y0 / 5), ((i + 1) / 2, y0 / 5), ((i + 1) / 2, y1 / 5), (i / 2, y1 / 5)], [g] * 4)


def roofs(rows, M, sector, mid):
    """what stands on the roofs around the level: machines, tanks on legs, masts, billboards seen from behind, sheds, laundry"""
    Q = random.Random(5); steel, rust, tar, white, red = (.55, .57, .60), (.42, .24, .15), (.16, .16, .17), (.85, .85, .83), (.62, .12, .08); n = 0
    for a0, a1, b0, b1, y0, y1, mat, tint, roof, d in rows:
        if d > 300 or y1 < -110 or y1 > 30 or min(a1 - a0, b1 - b0) < 11 or mat == "tw_cassette": continue
        sec = sector((a0 + a1) / 2, (b0 + b1) / 2); taken = [(r[0], r[1], r[2], r[3]) for r in rows if r[4] >= y1 - .1 and r[4] < y1 + 1 and r[0] >= a0 - .1 and r[1] <= a1 + .1 and r[2] >= b0 - .1 and r[3] <= b1 + .1]
        def place(w, e):
            for _ in range(30):
                x, z = Q.uniform(a0 + 1.5, a1 - 1.5 - w), Q.uniform(b0 + 1.5, b1 - 1.5 - e)
                if not any(x < t[1] + 1 and x + w > t[0] - 1 and z < t[3] + 1 and z + e > t[2] - 1 for t in taken): taken.append((x, x + w, z, z + e)); return x, z
            return None
        kinds = ["ac"] * Q.randint(2, 6) + ["duct"] * Q.randint(0, 2) + Q.sample(["tank", "mast", "board", "shed", "line", "dome", "solar"], 2 if d < 200 else 1)
        for k in kinds:
            w, e = dict(ac=(2.4, 1.6), duct=(Q.uniform(5, 9), .9), tank=(3.6, 3.6), mast=(2, 2), board=(9, 2.5), shed=(4, 5), line=(7, 1), dome=(6, 2), solar=(8, 5))[k]
            if w > a1 - a0 - 4 or e > b1 - b0 - 4: continue
            r = place(w, e)
            if r is None: continue
            x, z = r; n += 1; box = lambda *a, **kw: solidbox(M, sec, "tw_city_plain", *a, **kw)
            if k == "ac": box(x, x + w, y1, y1 + 1.5, z, z + e, white); box(x + .3, x + 1.1, y1 + 1.5, y1 + 1.62, z + .4, z + 1.2, tar); box(x + 1.3, x + 2.1, y1 + 1.5, y1 + 1.62, z + .4, z + 1.2, tar)
            elif k == "duct": box(x, x + w, y1 + .3, y1 + 1.1, z, z + e, steel, under=True); [box(x + w * f, x + w * f + .2, y1, y1 + .3, z, z + e, tar) for f in (.1, .5, .88)]
            elif k == "tank":
                for i in (0, 1):
                    for j in (0, 1): rod(M, sec, "tw_city_plain", (x + .5 + i * 2.6, y1, z + .5 + j * 2.6), (x + .7 + i * 2.2, y1 + 3.2, z + .7 + j * 2.2), .22, rust)
                lathe(M, sec, "tw_city_plain", x + 1.8, z + 1.8, [(y1 + 3.2, .01), (y1 + 3.21, 1.7), (y1 + 6.4, 1.7), (y1 + 7.5, .05)], rust, 12)
            elif k == "mast":
                h = Q.uniform(7, 14); rod(M, sec, "tw_city_plain", (x + 1, y1, z + 1), (x + 1, y1 + h, z + 1), .18, steel)
                for q in (.55, .75, .93): rod(M, sec, "tw_city_plain", (x + .1, y1 + h * q, z + 1), (x + 1.9, y1 + h * q, z + 1), .08, steel)
                for i in (-.6, .6): box(x + 1 + i - .1, x + 1 + i + .1, y1 + h * .72, y1 + h * .72 + 1.9, z + .8, z + .95, white, under=True)
            elif k == "board":
                for i in (.6, 4.4, 8.2): rod(M, sec, "tw_city_plain", (x + i, y1, z + .4), (x + i, y1 + 7, z + .4), .2, tar); rod(M, sec, "tw_city_plain", (x + i, y1, z + 2.3), (x + i, y1 + 5, z + .4), .16, tar)
                box(x, x + 9, y1 + 2.4, y1 + 7.2, z + .5, z + .75, Q.choice((red, (.10, .34, .40), (.78, .52, .08), (.72, .70, .66))), under=True)
            elif k == "shed": box(x, x + w, y1, y1 + 2.8, z, z + e, Q.choice((tint, rust, (.35, .42, .38)))); box(x - .2, x + w + .2, y1 + 2.8, y1 + 2.95, z - .2, z + e + .2, tar, under=True); box(x + 1.3, x + 2.3, y1, y1 + 2.1, z + e, z + e + .05, (.2, .28, .24))
            elif k == "line":
                for i in (0, 7): rod(M, sec, "tw_city_plain", (x + i, y1, z), (x + i, y1 + 2.2, z), .09, tar)
                u = x + .4
                while u < x + 6: g = Q.uniform(.5, 1.1); box(u, u + g, y1 + 2.1 - Q.uniform(.7, 1.3), y1 + 2.1, z - .02, z + .02, Q.choice((white, red, (.15, .25, .5), (.7, .6, .2), tar)), under=True); u += g + .25
            elif k == "dome": [lathe(M, sec, "tw_city_plain", x + 1 + i * 2, z + 1, [(y1, .8), (y1 + .5, .75), (y1 + .9, .3), (y1 + .95, .02)], (.55, .62, .66), 8) for i in range(3)]
            else:
                for j in range(3): p = [(x, y1 + .2, z + 1.2 + j * 1.6), (x + 8, y1 + .2, z + 1.2 + j * 1.6), (x + 8, y1 + 1.0, z + .2 + j * 1.6), (x, y1 + 1.0, z + .2 + j * 1.6)]; M.quad(sec, "tw_city_plain", p, (0, .78, .62), [(0, 0), (1, 0), (1, 1), (0, 1)], [(.03, .045, .09, 1)] * 4); M.quad(sec, "tw_city_plain", p[::-1], (0, -.78, -.62), [(0, 0), (1, 0), (1, 1), (0, 1)], [(.2, .2, .2, 1)] * 4)
    print("things on the roofs around:", n)


def landmarks(M, sector, mid):
    """what one recognises the city by, all own designs: television tower, cranes over a building site, two striped chimneys, a gas holder, hills"""
    con, yel, red, whi = (.62, .60, .56), (.95, .62, .06), (.75, .12, .08), (.88, .88, .86); mt = "tw_city_plain"
    x, z = mid[0] - 330, mid[1] - 560; s = sector(x, z); lathe(M, s, mt, x, z, [(ST, 13), (ST + 40, 8), (ST + 120, 5.5), (ST + 236, 4.2)], con, 14); lathe(M, s, mt, x, z, [(ST + 236, 4.2), (ST + 243, 13), (ST + 247, 15), (ST + 252, 15), (ST + 257, 12), (ST + 262, 6), (ST + 270, 3.2)], con, 18, bands=[con, whi, (.10, .14, .17), whi, con, con]); lathe(M, s, mt, x, z, [(ST + h, r) for h, r in ((270, 2.0), (284, 1.8), (298, 1.5), (312, 1.1), (326, .8), (340, .4))], red, 8, bands=[red, whi])
    for x, z, hh, an, col in ((mid[0] + 150, mid[1] - 215, 246, .9, yel), (mid[0] + 205, mid[1] - 190, 222, 3.9, red), (mid[0] - 190, mid[1] - 240, 228, 5.3, yel), (mid[0] + 300, mid[1] + 120, 240, 2.3, yel)):
        s = sector(x, z); t = ST + hh; w = 1.0
        for i in (-1, 1):
            for j in (-1, 1): rod(M, s, mt, (x + i * w, ST, z + j * w), (x + i * w, t, z + j * w), .32, col)
        k = t - 110
        while k < t - 1: [rod(M, s, mt, (x + a * w, k, z + b * w), (x + c * w, k + 4.4, z + e * w), .18, col) for a, b, c, e in ((-1, -1, 1, -1), (1, -1, 1, 1), (1, 1, -1, 1), (-1, 1, -1, -1))]; k += 4.4
        solidbox(M, s, mt, x - 1.3, x + 1.3, t, t + 2.6, z - 1.3, z + 1.3, whi, under=True); u = np.array((math.cos(an), 0, math.sin(an))); v = np.array((-u[2], 0, u[0])); o = np.array((x, t + 2.6, z)); A = o + (0, 9, 0)
        for q in (-.8, .8): rod(M, s, mt, o - u * 14 + v * q, o + u * 46 + v * q, .28, col)
        rod(M, s, mt, o + (0, 1.7, 0) - u * 2, o + (0, 1.7, 0) + u * 45, .28, col)
        for i in range(0, 45, 3): [rod(M, s, mt, o + u * i + v * q, o + u * (i + 1.5) + (0, 1.7, 0), .14, col) for q in (-.8, .8)]; rod(M, s, mt, o + u * (i + 1.5) + (0, 1.7, 0), o + u * (i + 3) + v * .8, .14, col)
        rod(M, s, mt, o, A, .5, col); rod(M, s, mt, A, o + u * 32 + (0, 1.7, 0), .12, (.2, .2, .2)); rod(M, s, mt, A, o - u * 13, .12, (.2, .2, .2)); c = o - u * 12.5; solidbox(M, s, mt, c[0] - 1.6, c[0] + 1.6, c[1] - 3.2, c[1], c[2] - 1.6, c[2] + 1.6, (.45, .45, .44), under=True); c = o + u * 24; rod(M, s, mt, c, c - (0, 30, 0), .10, (.15, .15, .15)); solidbox(M, s, mt, c[0] - 2.5, c[0] + 2.5, c[1] - 31, c[1] - 30.4, c[2] - .5, c[2] + .5, rgbrust, under=True)
    for dx in (0, 42): x, z = mid[0] + 540 + dx, mid[1] + 430; lathe(M, sector(x, z), mt, x, z, [(ST, 7)] + [(ST + 110 + i * 16, 5.4 - i * .25) for i in range(8)], whi, 12, bands=[con] + [red, whi] * 4)
    x, z = mid[0] - 520, mid[1] + 80; lathe(M, sector(x, z), mt, x, z, [(ST, 34), (ST + 96, 34), (ST + 104, 20), (ST + 107, .5)], (.34, .38, .40), 26)
    n, r = 96, 1385; H = lambda i: ST + 95 + 70 * (.5 + .5 * math.sin(i / n * 2 * math.pi * 3 + 1)) + 45 * math.sin(i / n * 2 * math.pi * 7 + 2) + 18 * math.sin(i / n * 2 * math.pi * 19)
    for i in range(n):
        a, b = i / n * 2 * math.pi, (i + 1) / n * 2 * math.pi; h0, h1 = H(i), H((i + 1) % n); q = lambda t, y, k=1.0: (mid[0] + r * k * math.cos(t), y, mid[1] + r * k * math.sin(t)); m = (a + b) / 2; M.quad(sector(*q(m, 0)[::2]), "tw_city_green", [q(a, ST - 2), q(b, ST - 2), q(b, h1, 1.03), q(a, h0, 1.03)], (-math.cos(m) * .5, .8, -math.sin(m) * .5), [(i * 3, 0), (i * 3 + 3, 0), (i * 3 + 3, 9), (i * 3, 9)], [(.30, .34, .34, 1)] * 2 + [(.24, .29, .31, 1)] * 2)


rgbrust = (.42, .24, .15)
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
