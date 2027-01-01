"""Backdrop of the skyscraper level: skyline.glb (buildings 75-1550 m from the centre + low outskirts to 3.4 km) and street.glb
(roads, pavements, cars, trees to 330 m).  y = 0 is the STREET; the centre block 135 x 94 m stays free for the playable towers.
python3 roof_city.py [out_dir]   No collision."""
import sys; sys.path.insert(0, "/home/claude/game/blender")
from roof_common import *
OUT_ = sys.argv[1] if len(sys.argv) > 1 else ROOF
CELL, FL = 3.6, 3.6; BX, BZ = 67.5, 47.0; ROAD = 22.0; BL = 72.0
def axis(half, far):
    """blocks (lo, hi) on one axis: the centre block, then 72 m blocks with 22 m roads"""
    o = [(-half, half)]; a = half + ROAD
    while a < far: o += [(a, a + BL), (-a - BL, -a)]; a += BL + ROAD
    return sorted(o)
AX, AZ = axis(BX, 1500), axis(BZ, 1500)
class Geo:
    """quads / polygons with uv and colour in Godot axes (y up), one list per sector and material"""
    def __init__(s): s.b = {}
    def face(s, sec, mat, P, UV, C): v = s.b.setdefault(sec, {}).setdefault(mat, []); v.append((P, UV, [C] * len(P) if np.ndim(C) == 1 else C))
    def objects(s, pre):
        obs = []; tot = 0
        for sec, ms in s.b.items():
            V, F, U, C, I = [], [], [], [], []; names = list(ms)
            for mi, m in enumerate(names):
                for P, UV, K in ms[m]: n0 = len(V); V += [(p[0], -p[2], p[1]) for p in P]; F.append(tuple(range(n0, n0 + len(P)))); U += UV; C += [(*k, 1.) for k in K]; I.append(mi)
            me = bpy.data.meshes.new(f"{pre}_{sec}")
            for m in names: me.materials.append(bpy.data.materials.get(m) or bpy.data.materials.new(m))
            me.from_pydata(V, [], F); me.uv_layers.new(name="UVMap").data.foreach_set("uv", np.array(U, np.float32).ravel()); a = me.color_attributes.new("Col", 'FLOAT_COLOR', 'CORNER'); a.data.foreach_set("color", np.array(C, np.float32).ravel()); me.color_attributes.active_color = a; me.polygons.foreach_set("material_index", I); me.update()
            tot += sum(len(f) - 2 for f in F); o = bpy.data.objects.new(f"{pre}_{sec}", me); bpy.context.scene.collection.objects.link(o); obs.append(o)
        return obs, tot
G = Geo(); R = random.Random(20)
def shade(y, d=0): return .42 + .58 * min(1., max(0., y / 70.)) ** .8                  # the street canyons are darker
def wall(sec, a, b, y0, y1, band, tint, off=(0, 0)):
    """facade strip from a to b (x, z; outside is to the right of a->b seen from above = normal (dz, -dx))"""
    L = math.hypot(b[0] - a[0], b[1] - a[1]); nb = max(1, round(L / CELL)); y = y0
    while y < y1 - .01:
        fl = off[1] % 8 if y == y0 else 0; h = min((8 - fl) * FL, y1 - y); t0 = 1 - fl / 8; t1 = 1 - (fl + h / FL) / 8; e = .0006; v = lambda t: 1 - (band + t) / 8 + (e if t > .999 else -e if t < .001 else 0); U = []; u0, u1 = off[0] / 32, (off[0] + nb) / 32; c0, c1 = shade(y), shade(y + h); T_ = np.array(tint)
        G.face(sec, "facade", [(a[0], y, a[1]), (b[0], y, b[1]), (b[0], y + h, b[1]), (a[0], y + h, a[1])], [(u0, v(t0)), (u1, v(t0)), (u1, v(t1)), (u0, v(t1))], [T_ * c0, T_ * c0, T_ * c1, T_ * c1]); y += h
def sub7(sec, P, k, tint, scale=28.8, up=True):
    """polygon with one of the four plain parts of band 7 (0 gravel, 1 bitumen, 2 louvre, 3 cladding)"""
    if up: q = [(p[0], p[2]) for p in P]
    else: d = np.subtract(P[1], P[0]); d = d / np.linalg.norm(d); q = [(float(np.dot(np.subtract(p, P[0]), d)), -p[1] + P[0][1]) for p in P]
    x0, z0 = min(a for a, _ in q), min(b for _, b in q); S_ = max(scale, max(a for a, _ in q) - x0, max(b for _, b in q) - z0) * 1.02; G.face(sec, "facade", P, [((k + .01 + .98 * (a - x0) / S_) / 4, (1 - .01 - .98 * (b - z0) / S_) / 8) for a, b in q], tint)
def prism(sec, poly, y0, y1, k, tint, roofk=None):
    n = len(poly); T_ = np.array(tint)
    for i in range(n): a, b = poly[i], poly[(i + 1) % n]; sub7(sec, [(a[0], y0, a[1]), (b[0], y0, b[1]), (b[0], y1, b[1]), (a[0], y1, a[1])], k, T_, 14.4, False)
    sub7(sec, [(x, y1, z) for x, z in poly], k if roofk is None else roofk, T_, 28.8)
def rect(cx, cz, w, d): return [(cx - w / 2, cz + d / 2), (cx + w / 2, cz + d / 2), (cx + w / 2, cz - d / 2), (cx - w / 2, cz - d / 2)]
def inset(poly, t):
    n = len(poly); P = np.array(poly, float); o = []
    for i in range(n):
        a, b, c = P[i - 1], P[i], P[(i + 1) % n]; u, v = (b - a) / np.linalg.norm(b - a), (c - b) / np.linalg.norm(c - b); nu, nv = np.array((u[1], -u[0])), np.array((v[1], -v[0])); m = nu + nv; o.append(tuple(b + m * t / max(.3, (1 + nu @ nv))))
    return o
def shape(kind, cx, cz, w, d):
    q = lambda v: max(2, round(v / CELL)) * CELL; w, d = q(w), q(d); W, D = w / 2, d / 2
    if kind == 'rect': p = [(-W, D), (W, D), (W, -D), (-W, -D)]
    elif kind == 'cham': c = CELL * 1.0; p = [(-W + c, D), (W - c, D), (W, D - c), (W, -D + c), (W - c, -D), (-W + c, -D), (-W, -D + c), (-W, D - c)]
    elif kind == 'round': n = 16; p = [(W * math.copysign(abs(math.cos(a)) ** .72, math.cos(a)), D * math.copysign(abs(math.sin(a)) ** .72, math.sin(a))) for a in [pi_ * 2 * i / n + pi_ / 2 + pi_ / n for i in range(n)]]; p = p[::-1]; p = p if sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(p, p[1:] + p[:1])) < 0 else p[::-1]
    else: p = [(-W, D), (W * .05, D), (W * .05, D * .1), (W, D * .1), (W, -D), (-W, -D)]                       # L
    return [(cx + x, cz + z) for x, z in p]
pi_ = math.pi; TINT = {0: [(1, 1, 1), (.86, .94, 1), (.78, .84, .88), (.92, 1, .98)], 1: [(1, .97, .92), (.8, .8, .84), (.98, .84, .72)], 2: [(1, .98, .94), (.88, .9, .92), (.95, .88, .78)], 3: [(1, .97, .92), (.84, .82, .8), (.98, .88, .76)], 4: [(.95, 1, 1), (.74, .84, .88), (.96, 1, .92)], 5: [(1, 1, .98), (.92, .88, .82)], 6: [(1, 1, 1), (.9, .96, 1)]}
def building(sec, cx, cz, w, d, h, lod, style=None):
    """lod 0 = near (geometry on the facade, roof plant), 1 = middle, 2 = far"""
    tall = h > 85; st_ = style if style is not None else R.choices((0, 1, 2, 3, 4, 5, 6), (6, 3, 3, 2, .0, 2, 4) if tall else (2, 1, 4, 4, 3, 4, 1))[0]; t = np.array(R.choice(TINT[st_])) * R.uniform(.9, 1); kind = R.choices(('rect', 'cham', 'round', 'L'), (5, 2, 1, 2) if lod < 2 else (1, 0, 0, 0))[0]
    if min(w, d) < 22 and kind == 'L': kind = 'rect'
    y = 0.; h = max(2, round(h / FL)) * FL; tiers = []
    if tall and lod < 2 and R.random() < .75: ph = R.choice((3, 4, 5, 6)) * FL; tiers.append((w, d, ph, 'rect', R.choice((3, 2, 6)))); w, d = w * R.uniform(.66, .86), d * R.uniform(.66, .86)
    if tall and R.random() < .45: k = R.uniform(.55, .8); hh = round(h * k / FL) * FL; tiers.append((w, d, hh, kind, st_)); tiers.append((w * .78, d * .78, h, kind, st_))
    else: tiers.append((w, d, h, kind, st_))
    for ti, (w_, d_, top, kd, sb) in enumerate(tiers):
        poly = shape(kd, cx, cz, w_, d_); n = len(poly); o = [R.randrange(32), R.randrange(8)]; tt = t if sb == st_ else np.array(R.choice(TINT[sb])); par = 1.1 if lod < 2 else 0; acc = o[0]
        for i in range(n): a, b = poly[i], poly[(i + 1) % n]; wall(sec, a, b, y, top, sb, tt, (acc % 32, o[1])); acc += max(1, round(math.hypot(b[0] - a[0], b[1] - a[1]) / CELL))
        rk = R.choice((0, 0, 1, 1, 3)); rc = np.array((1, 1, 1)) * R.uniform(.75, 1) * shade(top + 15)
        if par:
            inn = inset(poly, -.5); pc = np.array((1, .99, .96)) * R.uniform(.55, 1) * shade(top + 10)
            for i in range(n):
                a, b, c, e = poly[i], poly[(i + 1) % n], inn[(i + 1) % n], inn[i]; up = top + par; sub7(sec, [(a[0], top, a[1]), (b[0], top, b[1]), (b[0], up, b[1]), (a[0], up, a[1])], 3, pc, 28.8, False); sub7(sec, [(a[0], up, a[1]), (b[0], up, b[1]), (c[0], up, c[1]), (e[0], up, e[1])], 3, pc); sub7(sec, [(c[0], top, c[1]), (e[0], top, e[1]), (e[0], up, e[1]), (c[0], up, c[1])], 3, pc * .8, 28.8, False)
            sub7(sec, [(x, top + .05, z) for x, z in inn], rk, rc, 40)
        else: sub7(sec, [(x, top, z) for x, z in poly], rk, rc, 40)
        last = ti == len(tiers) - 1
        if lod == 0:                                                 # relief on the facade: fins or balcony slabs, corner lines
            if sb in (1, 6) and kd != 'round':
                for i in range(n):
                    a, b = np.array(poly[i]), np.array(poly[(i + 1) % n]); L = np.linalg.norm(b - a); u = (b - a) / L; nn = np.array((-u[1], u[0])); m = max(1, round(L / CELL)); nn = nn if (nn @ ((a + b) / 2 - (cx, cz))) > 0 else -nn
                    for k in range(0, m + 1, 2): p = a + u * (L * k / m); q = [p - u * .14, p + u * .14, p + u * .14 + nn * .55, p - u * .14 + nn * .55]; fin(sec, q, y, top + par, tt * (.98 if sb == 6 else .45))
            if sb == 5 and kd != 'round' and top - y > 10:
                yy = y + FL
                while yy < top - 1: slab(sec, poly, inset(poly, 1.25), yy - .12, yy + .12, tt * .9 * shade(yy)); yy += FL
        if last and lod < 2:                                         # roof plant
            bw, bd = w_ * .42, d_ * .42; q = shape('rect', cx + R.uniform(-.06, .06) * w_, cz + R.uniform(-.06, .06) * d_, bw, bd); ph = R.choice((3.2, 4.5, 6.5)) if tall else 3.0; prism(sec, q, top, top + ph, R.choice((2, 2, 3)), np.ones(3) * R.uniform(.7, 1), 1)
            if kd == 'rect' and tall and R.random() < .4:           # crown screen round the whole top
                q0, q1 = poly, inset(poly, -.35); hh = R.choice((5.4, 7.2, 9)); m = 4; c = tt * .95
                for i in range(m): a, b, e, f = q0[i], q0[(i + 1) % m], q1[(i + 1) % m], q1[i]; wall(sec, a, b, top + par, top + par + hh, sb, tt, (0, 0)); sub7(sec, [(e[0], top + par, e[1]), (f[0], top + par, f[1]), (f[0], top + par + hh, f[1]), (e[0], top + par + hh, e[1])], 2, c, 14, False); sub7(sec, [(a[0], top + par + hh, a[1]), (b[0], top + par + hh, b[1]), (e[0], top + par + hh, e[1]), (f[0], top + par + hh, f[1])], 3, c)
            for _ in range(R.randrange(3, 8) if lod == 0 else 2):
                x_, z_ = cx + R.uniform(-.40, .40) * w_, cz + R.uniform(-.40, .40) * d_
                if not inside(poly, x_, z_, 2.4): continue
                prism(sec, rect(x_, z_, R.uniform(2, 4.5), R.uniform(1.6, 3)), top + .05, top + R.uniform(1.2, 2.4), R.choice((2, 3, 3)), np.ones(3) * R.uniform(.7, 1))
            if tall and R.random() < .5:
                hh = R.uniform(9, 26); z0 = top + ph
                for a, b, r in ((0, .55, .35), (.55, 1, .14)): prism(sec, rect(cx, cz, 2 * r, 2 * r), z0 + hh * a, z0 + hh * b, 3, np.array((.9, .9, .9)))
                c = (cx, z0 + hh + .5, cz); bx(sec, "beacon", c, .5, .5, .5, (1, 1, 1))
        y = top
def inside(poly, x, z, m):
    P = inset(poly, -m); c = False
    for (x0, z0), (x1, z1) in zip(P, P[1:] + P[:1]):
        if (z0 > z) != (z1 > z) and x < (x1 - x0) * (z - z0) / (z1 - z0) + x0: c = not c
    return c
def fin(sec, q, y0, y1, c):
    q = q if sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(q, q[1:] + q[:1])) < 0 else q[::-1]; u = [((3 + e) / 4, .06 + f * .05) for e, f in ((.3, 0), (.34, 0), (.34, .5), (.3, .5))]
    for a, b in zip(q, q[1:] + q[:1]): G.face(sec, "facade", [(a[0], y0, a[1]), (b[0], y0, b[1]), (b[0], y1, b[1]), (a[0], y1, a[1])], u, [np.array(c) * shade(y0)] * 2 + [np.array(c) * shade(y1)] * 2)
    G.face(sec, "facade", [(x, y1, z) for x, z in q], u, np.array(c))
def slab(sec, poly, out, y0, y1, c):
    n = len(poly); u = [((3 + e) / 4, .06 + f * .05) for e, f in ((.3, 0), (.34, 0), (.34, .5), (.3, .5))]; c = np.array(c)
    for i in range(n):
        a, b, e, f = poly[i], poly[(i + 1) % n], out[(i + 1) % n], out[i]
        G.face(sec, "facade", [(f[0], y0, f[1]), (e[0], y0, e[1]), (e[0], y1, e[1]), (f[0], y1, f[1])], u, c); G.face(sec, "facade", [(f[0], y1, f[1]), (e[0], y1, e[1]), (b[0], y1, b[1]), (a[0], y1, a[1])], u, c * .9)
def bx(sec, mat, c, w, h, d, col, uv=(.02, .05, .2, .3), taper=(1, 1), rot=0., bottom=False):
    x, y, z = c; co, si = math.cos(rot), math.sin(rot); P = lambda a, e, b: (x + a * co + b * si, y + e, z - a * si + b * co); W, D = w / 2, d / 2; tw, td = W * taper[0], D * taper[1]; u = [(uv[0], uv[1]), (uv[2], uv[1]), (uv[2], uv[3]), (uv[0], uv[3])]; c_ = np.array(col, float)
    b_ = [(-W, D), (W, D), (W, -D), (-W, -D)]; t_ = [(-tw, td), (tw, td), (tw, -td), (-tw, -td)]
    for i in range(4): a, b, e, f = b_[i], b_[(i + 1) % 4], t_[(i + 1) % 4], t_[i]; G.face(sec, mat, [P(a[0], 0, a[1]), P(b[0], 0, b[1]), P(e[0], h, e[1]), P(f[0], h, f[1])], u, c_)
    G.face(sec, mat, [P(q[0], h, q[1]) for q in t_], u, c_)
# ------------------------------------------------------------------ city plan
SX, SZ = .25, 1 / 3                                                       # rt_street: 4 x 3 fields
def field(i, j, a, b, e=.004): return ((i + e + (1 - 2 * e) * a) * SX, 1 - (j + e + (1 - 2 * e) * b) * SZ)
def ground(sec, x0, x1, z0, z1, y, f, c, tile=28.8):
    nx, nz = max(1, math.ceil((x1 - x0) / tile - .01)), max(1, math.ceil((z1 - z0) / tile - .01))
    for i in range(nx):
        for j in range(nz): a, b = x0 + (x1 - x0) * i / nx, x0 + (x1 - x0) * (i + 1) / nx; p, q = z0 + (z1 - z0) * j / nz, z0 + (z1 - z0) * (j + 1) / nz; G.face(sec, "street", [(a, y, q), (b, y, q), (b, y, p), (a, y, p)], [field(*f, 0, (q - p) / tile), field(*f, (b - a) / tile, (q - p) / tile), field(*f, (b - a) / tile, 0), field(*f, 0, 0)], np.array(c, float))
def sector(x, z, d): return ("near" if d < 330 else "mid" if d < 800 else "far") + str(int((math.atan2(z, x) + pi_) / (2 * pi_) * (4 if d < 330 else 8)) % 8)
def skyline():
    for x0, x1 in AX:
        for z0, z1 in AZ:
            cx, cz = (x0 + x1) / 2, (z0 + z1) / 2; d = math.hypot(cx, cz); 
            if (x0, z0) == (-BX, -BZ) or d > 1560: continue
            sec = sector(cx, cz, d); lod = 0 if d < 260 else 1 if d < 800 else 2; W, D = x1 - x0 - 7, z1 - z0 - 7; r = R.random(); core = math.exp(-((cx - 340) / 420) ** 2 - ((cz + 420) / 380) ** 2) + .8 * math.exp(-((cx + 620) / 300) ** 2 - ((cz - 260) / 330) ** 2)
            if d < 330 and (round(cx), round(cz)) in PARKS: continue
            if d > 330 and r < .045: ground(sec, x0, x1, z0, z1, .15, (2, 1), np.ones(3) * .75); [tree(sec, R.uniform(x0 + 5, x1 - 5), R.uniform(z0 + 5, z1 - 5), R.uniform(7, 12), 0) for _ in range(10 if d < 800 else 3)]; continue
            base = (R.uniform(70, 150) if d < 330 else 24 + R.random() * 42 + 120 * core * R.uniform(.5, 1.1)) if d < 800 else 14 + R.random() * 22 + 95 * core * R.uniform(.4, 1)
            if d > 330: ground(sec, x0, x1, z0, z1, .15, (1, 1), np.ones(3) * .62, 72)
            m = R.choices((1, 2, 3, 4), (3, 3, 1, 3) if base > 70 else (1, 2, 1, 5))[0]; slots = {1: [(0, 0, 1, 1)], 2: [(-.25, 0, .5, 1), (.25, 0, .5, 1)] if R.random() < .5 or W > 80 else [(0, -.25, 1, .5), (0, .25, 1, .5)], 3: [(-.25, 0, .5, 1), (.25, -.25, .5, .5), (.25, .25, .5, .5)], 4: [(a, b, .5, .5) for a in (-.25, .25) for b in (-.25, .25)]}[m]
            for a, b, w, e in slots:
                h = base * R.uniform(.55, 1.15); 
                if d < 330 and R.random() < .16: h = R.uniform(165, 235)               # a few rise above the player
                if 330 <= d < 800 and R.random() < .05 + .22 * core: h = R.uniform(130, 255)
                if d >= 800 and R.random() < .09 * core: h = R.uniform(120, 260)
                ww, dd = W * w - (5 if w < 1 else 0), D * e - (5 if e < 1 else 0); k = min(1, 46 / ww), min(1, 46 / dd)
                if h > 85: ww, dd = ww * k[0], dd * k[1]
                building(sec, x0 + (x1 - x0) * (.5 + a), z0 + (z1 - z0) * (.5 + b), ww, dd, h, lod)
    # outskirts: single low volumes, 1.5-3.4 km, mostly a texture for the haze
    for _ in range(1500):
        a = R.uniform(0, 2 * pi_); r = 1540 + 1900 * R.random() ** 1.25; x, z = r * math.cos(a), r * math.sin(a); w, e, h = R.uniform(30, 95), R.uniform(30, 95), R.choice((9, 12, 15, 18, 24, 30)) * R.uniform(.8, 1.2) * (1 if R.random() > .05 else 3.5); sec = "rim" + str(int(a / (2 * pi_) * 4) % 4); q = rect(x, z, w, e); b = R.choice((2, 3, 4, 5)); t = np.array(R.choice(TINT[b])); h = round(h / FL) * FL
        for i in range(4): wall(sec, q[i], q[(i + 1) % 4], 0, h, b, t, (R.randrange(32), R.randrange(4)))
        sub7(sec, [(x_, h, z_) for x_, z_ in q], R.choice((0, 1)), np.ones(3) * .8, 60)
    n = 48                                                                # ground disc under everything, 3.4 -> 5 km fades into the fog
    for r0, r1, f, c in ((0, 1600, (0, 1), .8), (1600, 5000, (2, 1), .62)):
        for i in range(n):
            a, b = [2 * pi_ * k / n for k in (i, i + 1)]; P = [(r0 * math.cos(a), -.25, r0 * math.sin(a)), (r1 * math.cos(a), -.25, r1 * math.sin(a)), (r1 * math.cos(b), -.25, r1 * math.sin(b)), (r0 * math.cos(b), -.25, r0 * math.sin(b))]; P = P[1:] if r0 == 0 else P; u = [field(*f, .5, .5), field(*f, .9, .1), field(*f, .9, .9), field(*f, .1, .5)]; P = P[::-1]; G.face("rim" + str(i * 4 // n), "street", P, u[:len(P)], np.ones(3) * c)
PARKS = set()
_v = [b for b in AX if b[0] > 0][0], AZ[len(AZ) // 2]; PARKS.add((round(sum(_v[0]) / 2), round(sum(_v[1]) / 2)))   # one open square next to the level
_v = AX[len(AX) // 2 - 1], AZ[len(AZ) // 2 + 1]; PARKS.add((round(sum(_v[0]) / 2), round(sum(_v[1]) / 2)))
def tree(sec, x, z, h, lod=1):
    c = np.array((R.uniform(.8, 1.05), R.uniform(.85, 1.05), R.uniform(.6, .9))) * .85; r = h * R.uniform(.34, .42); rot = R.uniform(0, 3); u = lambda a, b: field(3, 1, (.1 + a) % .9, b); ang = lambda k, n: rot + 2 * pi_ * k / n; n = 7 if lod else 5
    if lod: bx(sec, "street", (x, .1, z), .35, h * .45, .35, (.34, .27, .2), (.02, .05, .2, .3), (.7, .7), rot)
    rg = [(r * f * R.uniform(.9, 1.1), h * (y + R.uniform(-.02, .02))) for f, y in (((.45, .30), (.98, .48), (.88, .72), (.42, .92)) if lod else ((.7, .25), (.95, .55), (.4, .95)))]; V = [[(x + a * math.cos(ang(k, n)) * (w := 1 + .13 * math.sin(k * 2.3 + i * 1.7)), y, z + a * math.sin(ang(k, n)) * w) for k in range(n)] for i, (a, y) in enumerate(rg)]
    for i in range(len(V) - 1):
        for k in range(n): q = [V[i][k], V[i + 1][k], V[i + 1][(k + 1) % n], V[i][(k + 1) % n]]; s0, s1 = .55 + .45 * i / len(V), .55 + .45 * (i + 1) / len(V); G.face(sec, "street", q, [u(k * .3 % .6, .3 * i), u(k * .3 % .6, .3 * i + .28), u(k * .3 % .6 + .28, .3 * i + .28), u(k * .3 % .6 + .28, .3 * i)], [c * s0, c * s1, c * s1, c * s0])
    G.face(sec, "street", V[-1][::-1], [u(.3 + .15 * math.cos(ang(k, n)), .5 + .2 * math.sin(ang(k, n))) for k in range(n)], c)
PAINT = [(.86, .86, .84), (.80, .81, .82), (.10, .10, .11), (.28, .29, .31), (.40, .42, .44), (.52, .06, .05), (.06, .14, .34), (.10, .26, .20), (.62, .56, .44), (.90, .62, .06)]
def car(sec, x, z, rot, kind=None):
    WH, GL = (.03, .04, .22, .30), (.78, .04, .97, .30); k = kind or R.choices(('car', 'van', 'bus', 'truck'), (14, 3, .7, .8))[0]; c = np.array(R.choices(PAINT, (5, 4, 5, 4, 3, 2, 2, 1, 1, 1.4))[0]); co, si = math.cos(rot), math.sin(rot); at = lambda a, y, b=0: (x + a * co + b * si, y, z - a * si + b * co)
    if k == 'car':
        L, W = R.uniform(4.1, 4.9), 1.82; bx(sec, "street", at(0, .24), L, .58, W, c, WH, (.97, .93), rot); bx(sec, "street", at(-.25, .82), L * .56, .56, W * .92, (1, 1, 1), GL, (.70, .80), rot); bx(sec, "street", at(-.25, 1.375), L * .56 * .70, .03, W * .92 * .80, c, WH, (.96, .96), rot)
        for a in (-.31, .31): bx(sec, "street", at(L * a, .0), .64, .5, W + .02, (.05, .05, .05), WH, (.6, 1), rot)
        bx(sec, "street", at(L / 2 - .05, .55), .12, .16, W * .84, (1, 1, .95), WH, (1, 1), rot); bx(sec, "street", at(-L / 2 + .05, .55), .12, .16, W * .84, (.5, .03, .03), WH, (1, 1), rot)
    elif k == 'van': bx(sec, "street", at(0, .3), 5.4, 1.9, 2.0, c, WH, (.95, .93), rot); bx(sec, "street", at(2.0, 1.25), 1.25, .75, 2.02, (1, 1, 1), GL, (.72, .93), rot); bx(sec, "street", at(0, .0), 4.2, .4, 2.0, (.05, .05, .05), WH, (1, 1), rot)
    elif k == 'bus': bx(sec, "street", at(0, .3), 12, 1.0, 2.5, c, WH, (1, 1), rot); bx(sec, "street", at(0, 1.3), 11.95, 1.15, 2.46, (1, 1, 1), GL, (1, .99), rot); bx(sec, "street", at(0, 2.45), 12, .55, 2.5, (.85, .85, .83), WH, (.99, .95), rot); bx(sec, "street", at(-2, 3.0), 3, .25, 1.6, (.6, .6, .6), WH, (.95, .95), rot)
    else: bx(sec, "street", at(3.0, .5), 2.0, 2.0, 2.3, c, WH, (.85, .95), rot); bx(sec, "street", at(3.35, 1.5), 1.4, .75, 2.32, (1, 1, 1), GL, (.9, .97), rot); bx(sec, "street", at(-1.1, .8), 5.8, 2.5, 2.45, (.84, .84, .82), WH, (1, 1), rot); bx(sec, "street", at(-.5, .1), 7, .7, 2.2, (.06, .06, .06), WH, (1, 1), rot)
def street(far=345):
    near = lambda ax: [b for b in ax if max(abs(b[0]), abs(b[1])) < far + 75]; X, Z = near(AX), near(AZ); sec = lambda x, z: "q" + str((x > 0) + 2 * (z > 0))
    def road(a0, a1, c, ax):                                         # segment between two junctions, centre c, 22 m wide; ends keep their zebra crossings
        L = a1 - a0; n = max(0, round((L - 36) / 36)); cuts = [(a0, 0., a0 + 18 * (L / (36 + 36 * n)), .25)]; q = (L / (36 + 36 * n)); p = a0 + 18 * q
        for _ in range(n): cuts.append((p, .25, p + 36 * q, .75)); p += 36 * q
        cuts.append((p, .75, a1, 1.))
        for s0, u0, s1, u1 in cuts:
            uv = [(u0 * .998 + .001, 1 - SZ + .002), (u1 * .998 + .001, 1 - SZ + .002), (u1 * .998 + .001, .998), (u0 * .998 + .001, .998)]; P = [(s0, 0, c + 11), (s1, 0, c + 11), (s1, 0, c - 11), (s0, 0, c - 11)] if ax == 0 else [(c - 11, 0, s0), (c + 11, 0, s0), (c + 11, 0, s1), (c - 11, 0, s1)]
            if ax == 1: P = [P[0], P[3], P[2], P[1]]; P = [P[0], P[1], P[2], P[3]]
            n_ = np.cross(np.subtract(P[1], P[0]), np.subtract(P[2], P[0])); 
            if n_[1] < 0: P, uv = P[::-1], uv[::-1]
            G.face(sec(P[0][0], P[0][2]), "street", P, uv, np.ones(3) * .9)
        for lane, dr in ((-9.0, 1), (-4.9, 1), (4.9, -1), (9.0, -1)):      # traffic; direction = right-hand driving
            s = a0 + R.uniform(9, 20)
            while s < a1 - 9:
                if R.random() < .62:
                    w = -lane if ax == 0 else lane; car(sec(s if ax == 0 else c, c if ax == 0 else s), *((s, c + lane) if ax == 0 else (c - lane, s)), (0 if dr < 0 else pi_) if ax == 0 else (pi_ / 2 if dr > 0 else -pi_ / 2)) if False else car(sec(s if ax == 0 else c, c if ax == 0 else s), *((s, c + lane * 0.9) if ax == 0 else (c + lane * .9, s)), (pi_ if lane < 0 else 0) if ax == 0 else (-pi_ / 2 if lane < 0 else pi_ / 2))
                s += R.uniform(9, 24)
    gapsX = [(X[i][1], X[i + 1][0]) for i in range(len(X) - 1)]; gapsZ = [(Z[i][1], Z[i + 1][0]) for i in range(len(Z) - 1)]
    for a, b in gapsZ: [road(x0, x1, (a + b) / 2, 0) for x0, x1 in X]
    for a, b in gapsX: [road(z0, z1, (a + b) / 2, 1) for z0, z1 in Z]
    for a, b in gapsX:
        for c, d in gapsZ: ground(sec(a, c), a, b, c, d, 0, (0, 1), np.ones(3) * .9, 22)
    for x0, x1 in X:
        for z0, z1 in Z:
            cx, cz = (x0 + x1) / 2, (z0 + z1) / 2; d = math.hypot(cx, cz); s = sec(cx, cz); ctr = x0 == -BX and z0 == -BZ; park = (round(cx), round(cz)) in PARKS; ground(s, x0, x1, z0, z1, .15, (2, 2) if ctr else (1, 1), np.ones(3) * .88)
            for a, b in (((x0, z1), (x1, z1)), ((x1, z1), (x1, z0)), ((x1, z0), (x0, z0)), ((x0, z0), (x0, z1))): G.face(s, "street", [(a[0], 0, a[1]), (b[0], 0, b[1]), (b[0], .15, b[1]), (a[0], .15, a[1])], [field(1, 1, *q) for q in ((.1, .1), (.9, .1), (.9, .12), (.1, .12))], np.ones(3) * .8)
            if park:
                ground(s, x0 + 6, x1 - 6, z0 + 6, z1 - 6, .20, (2, 1), np.ones(3))
                for w_ in ((x0 + 6, x1 - 6, cz - 2, cz + 2), (cx - 2, cx + 2, z0 + 6, z1 - 6)): ground(s, *w_, .24, (2, 2), np.ones(3))
                for _ in range(46): tx, tz = R.uniform(x0 + 9, x1 - 9), R.uniform(z0 + 9, z1 - 9); (abs(tx - cx) > 5 and abs(tz - cz) > 5) and tree(s, tx, tz, R.uniform(7, 13))
            step = 12 if d < 220 else 18
            for sx in np.arange(x0 + 8, x1 - 6, step):
                for z in (z0 + 1.7, z1 - 1.7): R.random() < .8 and tree(s, sx, z, R.uniform(5.5, 9.5), d < 260)
            for sz in np.arange(z0 + 14, z1 - 12, step):
                for x in (x0 + 1.7, x1 - 1.7): R.random() < .8 and tree(s, x, sz, R.uniform(5.5, 9.5), d < 260)
            if d < 260:
                for sx in np.arange(x0 + 2, x1, 24):
                    for z, dz in ((z0 + .8, -1), (z1 - .8, 1)): bx(s, "street", (sx, .15, z), .16, 8.5, .16, (.22, .23, .24), (.02, .05, .2, .3), (.6, .6)); bx(s, "street", (sx, 8.55, z + dz * .9), .22, .12, 2.0, (.3, .31, .32), (.02, .05, .2, .3))
            for _ in range(int(14 * max(0, 1 - d / 420))): px, pz = (R.uniform(x0 + 1, x1 - 1), R.choice((z0 + 2.6, z1 - 2.6))) if R.random() < .5 else (R.choice((x0 + 2.6, x1 - 2.6)), R.uniform(z0 + 1, z1 - 1)); c = [R.uniform(.05, .6) for _ in range(3)]; bx(s, "street", (px, .15, pz), .42, 1.45, .28, c, (.02, .05, .2, .3), (.8, .8), R.uniform(0, 3)); bx(s, "street", (px, 1.6, pz), .2, .25, .2, (.5, .36, .28), (.02, .05, .2, .3), (.8, .8))
if __name__ == "__main__":
    bpy.ops.wm.read_factory_settings(use_empty=True); st_ = TMP + "/stats.json"; S_ = json.load(open(st_))
    for nm, fn in (("skyline", skyline), ("street", street)):
        G.b.clear(); R.seed(20 if nm == "skyline" else 5); fn(); obs, t = G.objects(nm); write_glb(f"{OUT_}/{nm}.glb", obs); P = np.array([p for ms in G.b.values() for fs in ms.values() for f in fs for p in f[0]]); S_[nm] = dict(tris=t, mats=sorted({m for ms in G.b.values() for m in ms}), lo=P.min(0).round(1).tolist(), hi=P.max(0).round(1).tolist()); print(nm, t, "tris", len(obs), "parts", S_[nm]["lo"], S_[nm]["hi"], os.path.getsize(f"{OUT_}/{nm}.glb") // 1024, "KB")
        # winding check: outward faces of closed volumes are checked by the renderer (back-face culling on)
        for o in obs: bpy.data.objects.remove(o, do_unlink=True)
    json.dump(S_, open(st_, "w"), indent=1)
