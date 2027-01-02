"""Rooftop props -> assets/models/roof/*.glb.  python3 roof_props.py [name ...]
Blender axes: x right, -y = front (Godot +Z), z up. Real metres."""
import sys; sys.path.insert(0, "/home/claude/game/blender")
from roof_common import *
B = {}
def prop(f): B[f.__name__[2:]] = f; return f
def reg(name, fn, *a, **k): B[name] = lambda: fn(name, *a, **k)
pi = math.pi
def polar(cx, cy, r, n, a0=0): return [(cx + r * math.cos(a0 + 2 * pi * i / n), cy + r * math.sin(a0 + 2 * pi * i / n)) for i in range(n)]

# ------------------------------------------------------------------ building blocks
def fan_top(p, cx, cy, z, r, mat="galv", h=.10, grille=True):
    """axial fan set into a top panel; guard flush at z"""
    p.ring([(r, -h), (r + .035, -h), (r + .035, -.004), (r + .02, 0), (r, -.006)], mat, 28, T(cx, cy, z))
    p.cyl(r + .01, r + .01, .01, "dark", 28, T(cx, cy, z - h - .004)); blades(p, T(cx, cy, z - h * .55), r * .96)
    if grille: s = r * 1.04 / .487 * .5; p.quad([(cx - s, cy - s, z), (cx + s, cy - s, z), (cx + s, cy + s, z), (cx - s, cy + s, z)], (0, 0, 1, 1), ao=False)
def blades(p, M, r, n=5, mat="rubber"):
    p.cyl(r * .24, r * .22, .05, mat, 10, M @ T(0, 0, -.025))
    for i in range(n):
        m = M @ R('z', 360 / n * i) @ T(r * .6, 0, 0) @ R('x', 24); a, b, w = r * .40, r * .39, r * .30
        V = [(-a, -w * .55, -.004), (b, -w, -.004), (b, w * .8, -.004), (-a, w * .5, -.004), (-a, -w * .55, .004), (b, -w, .004), (b, w * .8, .004), (-a, w * .5, .004)]
        p.add(V, [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], mat, m, name="blade")
def louvre(p, M, w, h, mat, pitch=.075, depth=.05, fr=.035):
    """weather louvre on a wall: local x = width, z = up, -y = outwards, origin = lower left on the wall face"""
    p.box((0, -.004, 0), (w, .0, h), "dark", 0, M=M)
    for a, b in (((0, -depth, 0), (fr, 0, h)), ((w - fr, -depth, 0), (w, 0, h)), ((fr - .002, -depth, 0), (w - fr + .002, 0, fr)), ((fr - .002, -depth, h - fr), (w - fr + .002, 0, h))): p.box(a, b, mat, .004, M=M)
    n = max(2, round((h - 2 * fr) / pitch)); q = (h - 2 * fr) / n
    for i in range(n):
        z = fr + q * i; d = depth - .006; prof = [(-d, z - .004), (-d, z + .012), (-.006, z + q * .98), (-.006, z + q * .98 - .010), (-d + .008, z - .004)]
        V, F, K = prism_geo(prof, fr - .002, w - fr + .002); P = np.array([[0, 0, 1, 0], [1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 0, 1]], float); p.add(V, F, mat, M @ P, K, name="slat")
def panel(p, M, w, h, mat, t=.010, screws=True, handle=None, hinge=False):
    """raised service panel; local frame as louvre()"""
    p.box((0, -t, 0), (w, 0, h), mat, .004, M=M)
    if screws:
        for x in (.03, w - .03):
            for z in ((.03, h - .03) if h < .8 else (.03, h / 2, h - .03)): a = xform(M, [(x, -t, z), (x, -t - .1, z)]); p.bolt(a[0], a[1] - a[0], .009, .004)
    if handle: x, z = handle; p.box((x - .022, -t - .012, z - .07), (x + .022, -t, z + .07), "rubber", .005, M=M); p.box((x - .009, -t - .034, z - .055), (x + .009, -t - .010, z + .04), "stainless", .004, M=M)
    if hinge:
        for z in (h * .15, h * .85): a = xform(M, [(-.006, -t - .004, z - .05)])[0]; p.cyl(.010, .010, .10, "galv_dark", 8, T(*a))
def face(side, hx, hy, x0=0., z0=0., eps=0.):
    """frame on a box side: '-y' front, '+y' back, '+x', '-x'; x0 = offset from the centre of the side"""
    return {'-y': T(x0, -hy - eps, z0), '+y': T(-x0, hy + eps, z0) @ R('z', 180), '+x': T(hx + eps, x0, z0) @ R('z', 90), '-x': T(-hx - eps, -x0, z0) @ R('z', -90)}[side]
def label(p, M, x, z, w, rect, off=.0115):
    h = w * (rect[3] - rect[1]) / (rect[2] - rect[0]); P = xform(M, [(x, -off, z), (x + w, -off, z), (x + w, -off, z + h), (x, -off, z + h)]); p.quad(P, rect, "detail", ao=True)
L_BOLT, L_EXCL, L_PLATE, L_WARN, L_GAUGE, L_ACCESS, L_EXIT = (.02, 1.36, .24, 1.58), (.26, 1.36, .48, 1.58), (.5, 1.36, .94, 1.58), (.02, 1.6, .48, 1.72), (.02, 1.74, .24, 1.96), (.5, 1.74, .96, 1.96), (.26, 1.74, .48, 1.96)
def num(i): return (.5 + .115 * i, 1.6, .605 + .115 * i, 1.7)
def pipe(p, pts, r, mat="insul", n=12, bend=.12, seg=4, **kw):
    """pipe through points with rounded bends"""
    P = [np.array(q, float) for q in pts]; out = [P[0]]
    for a, b, c in zip(P[:-2], P[1:-1], P[2:]):
        u = (a - b) / np.linalg.norm(a - b); v = (c - b) / np.linalg.norm(c - b); d = min(bend, np.linalg.norm(a - b) * .49, np.linalg.norm(c - b) * .49); s, e = b + u * d, b + v * d
        for t in np.linspace(0, 1, seg + 1): out.append((1 - t) ** 2 * s + 2 * t * (1 - t) * b + t * t * e)
    out.append(P[-1]); p.tube(out, r, mat, n, False, **kw)
def skirt(p, x, y, r=.12, mat="galv", h=.12): p.lathe([(r * 1.5, 0), (r * 1.45, .012), (r * 1.02, .03), (r * 1.0, h), (r * .9, h + .012)], mat, 16, T(x, y, 0))
def cables(p, pts, n=3, r=.010, sp=.026, mat="rubber", rnd=.008):
    pts = np.array(pts, float); d = pts[-1] - pts[0]; s = np.cross((0, 0, 1.), d); s = s / (np.linalg.norm(s) + 1e-9) if np.linalg.norm(s) > 1e-6 else np.array((1., 0, 0))
    for i in range(n): p.tube([q + s * ((i - (n - 1) / 2) * sp + (p.rng.random() - .5) * rnd) + np.array((0, 0, r)) for q in pts], r, mat, 6)

# ------------------------------------------------------------------ HVAC
def hvac(name, X, Y, Z, fans, mat, kind):
    p = RB(name); hx, hy = X / 2, Y / 2; fb_ = .12
    for s in (-1, 1): p.c(0, s * (hy - .06), 0, X - .04, .09, fb_ + .002, "galv_dark", .006); p.c(s * (hx - .10), 0, .0, .06, Y - .2, .09, "rubber", .004)
    p.box((-hx + .012, -hy + .012, fb_), (hx - .012, hy - .012, Z - .035), mat, .014, name="body"); p.box((-hx, -hy, Z - .05), (hx, hy, Z - (.012 if fans else 0)), mat, .010, name="lid")
    if fans:                                                       # top rim keeps the guards flush with the walkable top
        for s in (-1, 1): p.box((-hx, s * hy - (.05 if s > 0 else 0), Z - .02), (hx, s * hy + (.05 if s < 0 else 0), Z), mat, .006); p.box((s * hx - (.05 if s > 0 else 0), -hy + .05, Z - .02), (s * hx + (.05 if s < 0 else 0), hy - .05, Z), mat, .006)
    for cx, cy, r in fans: p.ring([(r + .03, -.014), (r + .07, -.014), (r + .05, -.002), (r + .03, -.002)], "galv", 28, T(cx, cy, Z)); p.cyl(r + .032, r + .032, .006, "dark", 28, T(cx, cy, Z - .0125)); blades(p, T(cx, cy, Z - .006) @ S(1, 1, .18), r * .97); s = r * 1.06 / .487 * .5; z = Z - .001; p.quad([(cx - s, cy - s, z), (cx + s, cy - s, z), (cx + s, cy + s, z), (cx - s, cy + s, z)], (0, 0, 1, 1), ao=False)
    H = Z - .05 - fb_ - .03; z0 = fb_ + .02; f = lambda side, a, b=z0: face(side, hx - .012, hy - .012, a, b)
    if kind == 's':
        louvre(p, f('-y', -.53), .62, H, mat); panel(p, f('-y', .12), .42, H, mat, handle=(.05, H * .5), hinge=False); M = f('-y', .12); label(p, M, .14, H * .62, .22, L_PLATE); label(p, M, .14, H * .30, .11, L_BOLT)
        coil(p, f('+y', -.53), 1.06, H, mat); panel(p, f('+x', -.38), .76, H, mat); louvre(p, f('-x', -.36), .72, H * .5, mat); pipe(p, [(hx - .012, .25, .5), (hx + .07, .25, .5), (hx + .07, .25, 0)], .022); pipe(p, [(hx - .012, .17, .42), (hx + .055, .17, .42), (hx + .055, .17, 0)], .012, "galv_dark", 8)
    elif kind == 'm':
        for i, x in enumerate((-.96, -.30)): panel(p, f('-y', x), .62, H, mat, handle=((.56, H * .55) if i == 0 else (.06, H * .55)), hinge=False)
        louvre(p, f('-y', .36), .60, H, mat); M = f('-y', -.30); label(p, M, .16, H * .74, .30, L_PLATE); label(p, M, .16, H * .5, .30, L_WARN); label(p, f('-y', -.96), .22, H * .74, .14, num(1))
        coil(p, f('+y', -.94), 1.24, H, mat); panel(p, f('+y', .34), .60, H, mat, handle=(.07, H * .5)); louvre(p, f('-x', -.54), 1.08, H, mat); panel(p, f('+x', -.56), 1.12, H * .52, mat)
        M = f('+x', -.50, .78); p.box((0, -.14, 0), (.36, 0, .50), "paint_grey", .008, M=M); panel(p, M @ T(.02, -.14, .02), .32, .46, "paint_grey", .006, False, handle=(.05, .24)); label(p, M, .10, .30, .11, L_BOLT, .148)
        for d, r in ((.12, .032), (.24, .045)): pipe(p, [(hx - .03, d, .62), (hx + .10, d, .62), (hx + .10, d, 0)], r); skirt(p, hx + .10, d, r * 1.3, "galv", .07)
    else:
        xs = [-1.57, -.80, -.03, .74]; w = .74
        for i, x in enumerate(xs):
            if i in (0, 3): louvre(p, f('-y', x), w, H, mat, .09, .06, .04)
            else: panel(p, f('-y', x), w, H, mat, .012, handle=((w - .06, H * .5) if i == 1 else (.06, H * .5)))
        M = f('-y', xs[1]); label(p, M, .2, H * .78, .36, L_PLATE, .0135); label(p, M, .2, H * .62, .36, L_WARN, .0135); label(p, f('-y', xs[2]), .26, H * .76, .2, num(2), .0135); label(p, f('-y', xs[2]), .30, H * .55, .14, L_BOLT, .0135)
        for x in (-1.55, .02): coil(p, f('+y', x), 1.52, H, mat)
        louvre(p, f('-x', -.84), 1.68, H * .48, mat, .09, .06, .04); panel(p, f('-x', -.84, z0 + H * .5), 1.68, H * .5, mat); panel(p, f('+x', -.84), .80, H, mat, handle=(.07, H * .5)); 
        M = f('+x', .10, .75); p.box((0, -.20, 0), (.62, 0, 1.0), "paint_grey", .01, M=M); panel(p, M @ T(.03, -.20, .03), .56, .94, "paint_grey", .008, False, handle=(.06, .46)); label(p, M, .22, .62, .18, L_BOLT, .21); label(p, M, .22, .30, .10, L_GAUGE, .21)
        for i, (d, r) in enumerate(((-.30, .06), (-.48, .06))): pipe(p, [(hx - .03, d, 1.55), (hx + .15, d, 1.55), (hx + .15, d, 0)], r, n=14); skirt(p, hx + .15, d, r * 1.25, "galv", .08); p.ring([(.062, -.02), (.10, -.02), (.10, .02), (.062, .02)], "paint_blue", 14, T(hx + .15, d, .9))
        for x in (-.22, 1.26): p.box((x - .02, -hy, Z - .012), (x + .02, hy, Z - .001), mat, .003)
    p.col((-hx, -hy, 0), (hx, hy, Z)); return finish(p)
def coil(p, M, w, h, mat, fr=.04):
    """finned coil behind a frame"""
    n = max(1, round(w / 1.0)); 
    for i in range(n):
        a, b = w / n * i, w / n * (i + 1); k = max(1, round(h / .5))
        for j in range(k): P = xform(M, [(a, -.008, h / k * j), (b, -.008, h / k * j), (b, -.008, h / k * (j + 1)), (a, -.008, h / k * (j + 1))]); p.quad(P, (1.0, .0, 1.0 + min(1, (b - a)), .5), "detail")
    for a, b in (((0, -.035, 0), (fr, 0, h)), ((w - fr, -.035, 0), (w, 0, h)), ((fr, -.035, 0), (w - fr, 0, fr)), ((fr, -.035, h - fr), (w - fr, 0, h))): p.box(a, b, mat, .004, M=M)
    for z in (h / 3, h * 2 / 3): p.box((fr, -.024, z - .008), (w - fr, -.008, z + .008), mat, .002, M=M)
reg("hvac_s", hvac, 1.2, .9, 1.0, [(0, 0, .33)], "paint_white", 's'); reg("hvac_m", hvac, 2.0, 1.2, 1.5, [(-.45, 0, .40), (.45, 0, .40)], "paint_beige", 'm')
reg("hvac_l", hvac, 3.2, 1.8, 2.2, [(-.95, 0, .62), (.55, 0, .62)], "paint_white", 'l')

@prop
def p_chiller():
    p = RB("chiller"); X, Y, Z = 4.0, 2.2, 2.4; hx, hy = 2.0, 1.1
    for s in (-1, 1): p.c(0, s * .85, 0, X, .14, .18, "paint_dark", .008)
    for x in (-1.9, -.65, .65, 1.9): p.c(x, 0, .03, .12, 1.6, .13, "paint_dark", .006)
    for s in (-1, 1): p.box((s * hx - (.06 if s > 0 else 0), -hy + .04, .16), (s * hx + (.06 if s < 0 else 0), hy - .04, Z - .18), "paint_grey", .008)
    for sy in (-1, 1):                                           # V-coils leaning outwards
        for i in range(3):
            x0 = -1.94 + i * 1.2934; x1 = x0 + 1.28; b, t = (sy * .55, .95), (sy * 1.06, 2.2); P = [(x0, b[0], b[1]), (x1, b[0], b[1]), (x1, t[0], t[1]), (x0, t[0], t[1])]
            if sy > 0: P = [P[1], P[0], P[3], P[2]]
            p.quad(P, (1, 0, 2, .5), "detail")
            for z0, z1 in ((0, .05), (.95, 1.)): q = lambda k: (b[0] + (t[0] - b[0]) * k, b[1] + (t[1] - b[1]) * k); a, c = q(z0), q(z1); p.bar((x0, (a[0] + c[0]) / 2, (a[1] + c[1]) / 2), (x1, (a[0] + c[0]) / 2, (a[1] + c[1]) / 2), .03, .07, "paint_grey", .004)
            p.bar((x0, b[0], b[1]), (x0, t[0], t[1]), .07, .035, "paint_grey", .004, (0, 1, 0))
        p.bar((1.94, sy * .55, .95), (1.94, sy * 1.06, 2.2), .07, .035, "paint_grey", .004, (0, 1, 0))
    p.box((-1.94, -.5, .9), (1.94, .5, 1.0), "paint_dark", .01)
    for x, r in ((-.95, .24), (.75, .24)): p.lathe([(0, 0), (r * .6, .01), (r, .09), (r, 1.25), (r * .6, 1.33), (0, 1.34)], "rubber", 18, T(x - .67, -.52, .46) @ R('y', 90)); p.c(x, -.52, .18, .5, .30, .08, "paint_dark")
    p.lathe([(0, 0), (.10, .01), (.19, .05), (.19, 2.5), (.10, 2.54), (0, 2.55)], "insul", 18, T(-1.3, .42, .52) @ R('y', 90))
    for x in (-.6, 1.1): pipe(p, [(x, -.52, .70), (x, -.52, .84), (x + .25, -.1, .84), (x + .25, .42, .84), (x + .25, .42, .68)], .045, "insul", 10)
    for x in (1.2, 1.5): pipe(p, [(x, .42, .6), (x, .95, .6), (x, .95, .42), (x, 1.32, .42)], .075, "insul", 12)
    p.box((-1.94, -1.02, .22), (-1.22, -.55, 1.55), "paint_grey", .01); M = T(-1.90, -1.02, .26); panel(p, M, .64, 1.25, "paint_grey", .01, True, (.58, .62)); label(p, M, .16, .84, .36, L_PLATE); label(p, M, .16, .52, .16, L_BOLT); label(p, M, .36, .52, .16, L_EXCL)
    p.box((-hx, -hy, Z - .22), (hx, hy, Z - .014), "paint_grey", .012)
    for i in range(3):
        for s in (-1, 1): cx, cy, r = -1.3 + i * 1.3, s * .53, .44; p.ring([(r + .02, -.016), (r + .065, -.016), (r + .045, 0), (r + .02, 0)], "galv", 28, T(cx, cy, Z)); p.cyl(r + .022, r + .022, .004, "dark", 28, T(cx, cy, Z - .015)); blades(p, T(cx, cy, Z - .007) @ S(1, 1, .15), r * .96, 7); q = .5 * (r + .03) / .487; p.quad([(cx - q, cy - q, Z - .001), (cx + q, cy - q, Z - .001), (cx + q, cy + q, Z - .001), (cx - q, cy + q, Z - .001)], (0, 0, 1, 1), ao=False)
    p.col((-hx, -hy, 0), (hx, hy, Z)); return finish(p)
@prop
def p_cooling_tower():
    p = RB("cooling_tower"); h = 1.5
    for sx in (-1, 1):
        for sy in (-1, 1): p.c(sx * 1.38, sy * 1.38, 0, .16, .16, 1.3, "galv_dark"); p.c(sx * 1.38, sy * 1.38, 0, .3, .3, .03, "galv_dark")
    p.box((-h + .03, -h + .03, .28), (h - .03, h - .03, .62), "paint_grey", .02)
    for side in ('-y', '+y', '+x', '-x'): louvre(p, face(side, h - .06, h - .06, -1.32, .64), 2.64, .86, "paint_grey", .14, .09, .05)
    p.box((-h + .02, -h + .02, 1.5), (h - .02, h - .02, 2.94), "paint_grey", .012)
    for side in ('-y', '+y', '+x', '-x'):
        for i in range(3): panel(p, face(side, h - .02, h - .02, -1.45 + i * .975, 1.56), .95, 1.32, "paint_grey", .014, True, ((.08, .7) if side == '-y' and i == 1 else None))
    p.box((-h, -h, 2.94), (h, h, 3.0), "galv", .01)
    r = 1.12; p.ring([(r, -.02), (r + .05, -.02), (r + .05, .05), (r + .03, .06), (r + .09, .58), (r + .05, .58), (r - .01, .06)], "paint_grey", 36, T(0, 0, 3.0)); p.cyl(r + .01, r + .01, .01, "dark", 36, T(0, 0, 2.995)); blades(p, T(0, 0, 3.28), r * .95, 6, "plastic_grey")
    p.cyl(.16, .14, .22, "paint_blue", 16, T(0, 0, 3.05)); q = .5 * (r + .06) / .487; p.quad([(-q, -q, 3.57), (q, -q, 3.57), (q, q, 3.57), (-q, q, 3.57)], (0, 0, 1, 1), ao=False)
    for a in range(3): an = a * pi / 3; p.bar((-math.cos(an) * (r + .05), -math.sin(an) * (r + .05), 3.13), (math.cos(an) * (r + .05), math.sin(an) * (r + .05), 3.13), .05, .05, "galv_dark")
    M = face('-y', h - .02, h - .02, -.475, 1.56); label(p, M, .30, .95, .34, L_PLATE, .0155); label(p, M, .30, .70, .34, L_WARN, .0155); label(p, M, .30, .3, .2, num(0), .0155)
    pipe(p, [(1.4, .7, .45), (1.72, .7, .45), (1.72, .7, 2.6), (1.45, .7, 2.6)], .09, "insul", 14, .18); pipe(p, [(1.4, .3, .40), (1.66, .3, .40), (1.66, .3, 0)], .09, "insul", 14, .18); skirt(p, 1.66, .3, .12)
    for s in (-1, 1): p.tube([(-1.56, s * .22, 0), (-1.56, s * .22, 3.0)], .02, "galv", 8)
    for i in range(10): p.tube([(-1.56, -.22, .25 + i * .29), (-1.56, .22, .25 + i * .29)], .012, "galv", 6)
    for z in (.5, 1.7, 2.85):
        for s in (-1, 1): p.bar((-1.56, s * .22, z), (-1.47, s * .22, z), .04, .008, "galv")
    p.col((-h, -h, 0), (h, h, 3.0)); p.hull([(x, y, z) for z, rr in ((3.0, r + .07), (3.58, r + .07)) for x, y in polar(0, 0, rr, 12)]); return finish(p)

# ------------------------------------------------------------------ ducts
def duct_body(p, L, w, h, z, mat="galv", x0=None, M=None, seam=1.0, n=None):
    """rectangular sheet-metal duct along x with flanges and cross-broken panels"""
    x0 = -L / 2 if x0 is None else x0; n = n or max(1, round(L / seam)); M = np.eye(4) if M is None else M
    for i in range(n):
        a, b = x0 + L / n * i, x0 + L / n * (i + 1); c = (a + b) / 2; k = .012; hw = w / 2
        V = [(a, -hw, z), (b, -hw, z), (b, hw, z), (a, hw, z), (a, -hw, z + h), (b, -hw, z + h), (b, hw, z + h), (a, hw, z + h), (c, -hw - k, z + h / 2), (c, hw + k, z + h / 2), (c, 0, z + h + k * .3), (c, 0, z - k * .3)]
        F = [(0, 1, 8), (1, 5, 8), (5, 4, 8), (4, 0, 8), (2, 3, 9), (3, 7, 9), (7, 6, 9), (6, 2, 9), (4, 5, 10), (5, 6, 10), (6, 7, 10), (7, 4, 10), (1, 0, 11), (2, 1, 11), (3, 2, 11), (0, 3, 11), (0, 4, 7, 3), (1, 2, 6, 5)]; p.add(V, F, mat, M, name="duct")
    for i in range(n + 1): flange(p, M @ T(x0 + L / n * i, 0, 0), w, h, z, mat, (i == 0) - (i == n))
def flange(p, M, w, h, z, mat="galv", end=0, t=.028, o=.032):
    a, b = (0, t) if end == 1 else (-t, 0) if end == -1 else (-t, t); hw = w / 2; top = min(o, .03)
    p.box((a, -hw - o, z), (b, -hw + .002, z + h), mat, .003, M=M); p.box((a, hw - .002, z), (b, hw + o, z + h), mat, .003, M=M); p.box((a, -hw - o, z + h - .012), (b, hw + o, z + h + .001), mat, .003, M=M); p.box((a, -hw - o, z - .001), (b, hw + o, z + .02), mat, .003, M=M)
    for s in (-1, 1):
        for q in (.15, .5, .85): u = xform(M, [(b, s * (hw + o * .5), z + h * q), (b + 1, s * (hw + o * .5), z + h * q)]); p.bolt(u[0], u[1] - u[0], .010, .009)
def duct(name, L, h, w, z0, legs, riser=False):
    p = RB(name); hh = h - .002; duct_body(p, L, w - .064, hh, z0)
    n = max(2, round(L / 2) + 1); xs = [-L / 2 + .25 + (L - .5) / (n - 1) * i for i in range(n)]
    for x in xs:
        if legs:
            for s in (-1, 1): p.c(x, s * (w / 2 - .03), .02, .045, .045, z0 + h * .62 - .02, "galv_dark", .004); p.c(x, s * (w / 2 - .03), 0, .16, .12, .022, "galv_dark", .004); p.bolt((x + .05, s * (w / 2 - .03), .022), (0, 0, 1)); p.bolt((x - .05, s * (w / 2 - .03), .022), (0, 0, 1))
            p.c(x, 0, z0 - .042, .045, w - .02, .042, "galv_dark", .004); p.col((x - .05, -w / 2, 0), (x + .05, -w / 2 + .1, z0)); p.col((x - .05, w / 2 - .1, 0), (x + .05, w / 2, z0))
        else: p.c(x, 0, 0, .09, w * .86, z0, "rubber", .006)
    M = T(-L / 2 + .18, -w / 2 + .03, z0 + h * .22); panel(p, M, .5, h * .56, "galv", .012, True, (.07, h * .28)); label(p, M, .28, h * .2, .14, L_EXCL)
    p.col((-L / 2, -w / 2, z0 if legs else 0), (L / 2, w / 2, z0 + h)); return finish(p)
for n_, L_ in (("2", 2.), ("4", 4.)):
    reg("duct_low_" + n_, duct, L_, .42, .6, .08, False); reg("duct_high_" + n_, duct, L_, .90, .8, .10, False); reg("duct_slide_" + n_, duct, L_, .60, .8, 1.05, True)
def duct_corner(name, S_, h, w, z0):
    """-X end to front (-Y = Godot +Z) end, radius elbow"""
    p = RB(name); e = S_ / 2; hw = w / 2 - .032; cx, cy = -e, -e; ri, ro = e - hw, e + hw; n = 8; hh = h - .002
    V = [];
    for i in range(n + 1): a = pi / 2 * (1 - i / n); V += [(cx + r_ * math.cos(a), cy + r_ * math.sin(a), z) for r_, z in ((ri, z0), (ro, z0), (ro, z0 + hh), (ri, z0 + hh))]
    F = [(0, 1, 2, 3), tuple(4 * n + k for k in (3, 2, 1, 0))]
    for i in range(n): b = 4 * i; F += [(b + k, b + 4 + k, b + 4 + (k + 1) % 4, b + (k + 1) % 4) for k in range(4)]
    p.add(V, F, "galv", None, name="elbow", recalc=True) if False else p.add(V, fixo(V, F), "galv", None, name="elbow")
    flange(p, T(-e, 0, 0), w - .064, hh, z0, end=1); flange(p, T(0, -e, 0) @ R('z', 90), w - .064, hh, z0, end=1)
    for q in (1, 2): a = pi / 2 * (1 - q / 3); flange(p, T(cx, cy, 0) @ R('z', math.degrees(a) + 90) @ T(0, -e, 0) if False else T(cx + e * math.cos(a), cy + e * math.sin(a), 0) @ R('z', math.degrees(a) - 90), w - .064, hh, z0, t=.014)
    p.c(-e + .12, 0, 0, .09, w * .86, z0, "rubber"); p.c(0, -e + .12, 0, w * .86, .09, z0, "rubber"); H = z0 + h
    p.col((-e, -w / 2, 0), (w * .1, w / 2, H)); p.col((-w / 2, -e, 0), (w / 2, w * .1, H)); p.hull([(x, y, z) for z in (0, H) for x, y in ((-w * .3, w / 2), (w / 2, -w * .3), (w * .30, w * .30), (-w * .3, -w * .3))]); return finish(p)
def fixo(V, F):
    from env_common import _recalc
    return _recalc(np.array(V, float), F)
reg("duct_low_corner", duct_corner, 1.0, .42, .6, .08); reg("duct_high_corner", duct_corner, 1.4, .90, .8, .10)
@prop
def p_duct_riser():
    p = RB("duct_riser"); w, d = .64, .70; x1 = .40                   # vertical part at +x, mouth at -x
    p.box((x1 - w / 2 - .07, -d / 2 - .07, 0), (x1 + w / 2 + .07, d / 2 + .07, .22), "galv_dark", .012)
    M = T(x1, 0, 0) @ R('y', -90); duct_body(p, 1.02, d, w, -w / 2, x0=.20, M=M, n=1)
    n = 7; cx, cz = x1 - w / 2 - .14, 1.22; ri, ro = .14, .14 + w; V = []
    for i in range(n + 1): a = pi / 2 * i / n; V += [(cx + r_ * math.cos(a), y, cz + r_ * math.sin(a)) for r_, y in ((ri, -d / 2), (ro, -d / 2), (ro, d / 2), (ri, d / 2))]
    F = [(0, 1, 2, 3), tuple(4 * n + k for k in (3, 2, 1, 0))]
    for i in range(n): b = 4 * i; F += [(b + k, b + 4 + k, b + 4 + (k + 1) % 4, b + (k + 1) % 4) for k in range(4)]
    p.add(V, fixo(V, F), "galv", None, name="elbow"); z0 = cz + .14; duct_body(p, cx + .75 - .14, d, w, z0, x0=-.61, n=1)
    hw, zz = d / 2, z0; V = [(-.61, -hw, zz), (-.61, hw, zz), (-.61, hw, zz + w), (-.61, -hw, zz + w), (-.75, -hw, zz + w), (-.75, hw, zz + w), ]; p.add(V, fixo(V, [(0, 1, 2, 3), (0, 3, 4), (1, 5, 2), (3, 2, 5, 4), (0, 4, 5, 1)]), "galv", name="hood")
    P = [(-.617, hw - .02, zz + .02), (-.617, -hw + .02, zz + .02), (-.752, -hw + .02, zz + w - .02), (-.752, hw - .02, zz + w - .02)]; p.quad(P, (1, 1.4, 1.66, 2.06 - .0), "dark"); P = [(a - .01, b, c) for a, b, c in P]; p.quad(P, (1.0, 1.40, 1.48, 1.88), ao=False)
    for s in (-1, 1): p.bar((-.45, s * .33, 0), (-.45, s * .33, z0 + .02), .045, .045, "galv_dark"); p.c(-.45, s * .33, 0, .14, .12, .02, "galv_dark")
    p.bar((-.45, -.36, z0 - .02), (-.45, .36, z0 - .02), .045, .045, "galv_dark"); label(p, T(x1 - .1, -d / 2 - .012, .7), 0, 0, .2, L_EXCL)
    p.col((x1 - w / 2 - .05, -.4, 0), (.75, .4, 2.0)); p.col((-.75, -.4, z0), (x1 - w / 2, .4, 2.0)); return finish(p)
@prop
def p_duct_bridge_6():
    p = RB("duct_bridge_6"); duct_body(p, 6.0, 1.136, .84, .05, seam=1.2)
    for s in (-1, 1): p.box((-3, s * .57 - .035, 0), (3, s * .57 + .035, .14), "rusty", .006)
    for i in range(6): p.c(-2.85 + i * 1.14, 0, 0, .07, 1.1, .05, "rusty", .004)
    for i in range(6): a = -3 + i; p.quad([(a, -.34, .898), (a + 1, -.34, .898), (a + 1, .34, .898), (a, .34, .898)], (1, .5, 2, 1.0), ao=False)
    for s in (-1, 1): p.bar((-3, s * .35, .893), (3, s * .35, .893), .03, .014, "galv_dark", .002)
    cables(p, [(-3, .46, .892), (-1, .47, .892), (1, .45, .892), (3, .46, .892)], 2, .007, .02); p.col((-3, -.6, 0), (3, .6, .9)); return finish(p, ground=False)

# ------------------------------------------------------------------ small vents
@prop
def p_vent_mushroom():
    p = RB("vent_mushroom"); p.box((-.35, -.35, 0), (.35, .35, .05), "galv_dark", .01); p.lathe([(.33, .05), (.30, .09), (.235, .14), (.235, .46)], "galv", 20); p.cyl(.20, .20, .1, "dark", 20, T(0, 0, .44))
    for i in range(6): a = i * pi / 3; p.bar((.22 * math.cos(a), .22 * math.sin(a), .42), (.22 * math.cos(a), .22 * math.sin(a), .60), .03, .006, "galv_dark", .001)
    p.lathe([(.30, .50), (.335, .50), (.34, .54), (.33, .58), (.27, .66), (.17, .71), (.05, .735), (0, .738)], "galv", 24); p.cyl(.02, .016, .02, "galv_dark", 6, T(0, 0, .735)); p.col((-.34, -.34, 0), (.34, .34, .72)); return finish(p)
@prop
def p_vent_turbine():
    p = RB("vent_turbine"); p.lathe([(.30, 0), (.29, .02), (.19, .10), (.185, .42), (.21, .43), (.21, .47), (.18, .48)], "galv", 20); q = RB("rotor"); q.cyl(.20, .20, .02, "galv_dark", 20, T(0, 0, 0)); q.lathe([(0, .346), (.14, .35), (.15, .362), (.06, .405), (0, .41)], "galv", 20); q.cyl(.13, .13, .32, "dark", 12, T(0, 0, .02))
    n = 18
    for i in range(n):
        a0 = 2 * pi * i / n; V = []
        for k in range(7): t = k / 6; z = .01 + .35 * t; r = .20 + .095 * math.sin(pi * (t * .86 + .02)) - .05 * t; a = a0 + .75 * t; V += [(r * math.cos(a), r * math.sin(a), z), ((r - .035) * math.cos(a + .30), (r - .035) * math.sin(a + .30), z), ((r - .045) * math.cos(a + .30), (r - .045) * math.sin(a + .30), z - .001), ((r - .010) * math.cos(a), (r - .010) * math.sin(a), z - .001)]
        F = [(0, 1, 2, 3), (27, 26, 25, 24)]
        for k in range(6): b = 4 * k; F += [(b + j, b + 4 + j, b + 4 + (j + 1) % 4, b + (j + 1) % 4) for j in range(4)]
        q.add(V, fixo(V, F), "galv", None, name="vane")
    p.col((-.27, -.27, 0), (.27, .27, .88)); return finish(p, [(q, "rotor", (0, 0, .48))])
@prop
def p_vent_pipe():
    p = RB("vent_pipe"); skirt(p, 0, 0, .075, "galv", .14); p.cyl(.062, .062, .72, "galv", 16, T(0, 0, .02)); 
    for i in range(3): a = 2 * pi * i / 3; p.bar((.06 * math.cos(a), .06 * math.sin(a), .68), (.075 * math.cos(a), .075 * math.sin(a), .84), .018, .004, "galv_dark", .001)
    p.lathe([(.145, .79), (.15, .795), (.145, .81), (.04, .885), (0, .89)], "galv", 18); p.cyl(.05, .05, .02, "dark", 14, T(0, 0, .735)); p.col((-.08, -.08, 0), (.08, .08, .88)); return finish(p)

# ------------------------------------------------------------------ masonry, tank
@prop
def p_chimney():
    p = RB("chimney"); buv = lambda V, W, k: None
    def bb(lo, hi, m="brick", b=.006, **k): p.box(lo, hi, m, b, **k)
    bb((-.75, -.35, 0), (.75, .35, 1.92)); bb((-.78, -.38, 1.667), (.78, .38, 1.75)); bb((-.80, -.40, 1.917), (.80, .40, 2.083)); bb((-.78, -.38, 2.08), (.78, .38, 2.165))
    p.box((-.79, -.39, 2.16), (.79, .39, 2.25), "concrete", .025); 
    for x in (-.45, 0, .45): p.lathe([(.15, 2.25), (.145, 2.28), (.12, 2.30), (.11, 2.50), (.135, 2.52), (.135, 2.57), (.115, 2.58), (.10, 2.58), (.10, 2.44)], "terracotta", 18, T(x, 0, 0)); p.cyl(.10, .10, .01, "dark", 18, T(x, 0, 2.44))
    for s in (-1, 1): p.add([(-.80, s * .35, .30), (.80, s * .35, .30), (.80, s * .365, .30), (-.80, s * .365, .30), (-.80, s * .35, 0), (.80, s * .35, 0), (.80, s * .40, 0), (-.80, s * .40, 0)], fixo([(-.80, s * .35, .30), (.80, s * .35, .30), (.80, s * .365, .30), (-.80, s * .365, .30), (-.80, s * .35, 0), (.80, s * .35, 0), (.80, s * .40, 0), (-.80, s * .40, 0)], [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]), "galv_dark", name="flashing")
    for s in (-1, 1): p.box((s * .75 - .003, -.35, 0), (s * .75 + .018, .35, .30) if s > 0 else (s * .75 + .003, .35, .30), "galv_dark", .003) if s > 0 else p.box((-.768, -.35, 0), (-.747, .35, .30), "galv_dark", .003)
    M = T(.28, -.35, .55); panel(p, M, .30, .30, "rusty", .015, False, (.05, .15)); p.col((-.8, -.4, 0), (.8, .4, 2.25)); return finish(p)
@prop
def p_water_tank():
    p = RB("water_tank"); z1 = 2.2; r = 1.30
    for sx in (-1, 1):
        for sy in (-1, 1): x, y = sx * .98, sy * .98; p.c(x, y, 0, .36, .36, .10, "concrete", .012); p.c(x, y, .10, .24, .24, .016, "rusty", .003); p.box((x - .07, y - .07, .11), (x + .07, y + .07, z1), "rusty", .006); [p.bolt((x + a, y + b, .116), (0, 0, 1), .014, .018) for a in (-.095, .095) for b in (-.095, .095)]; p.col((x - .1, y - .1, 0), (x + .1, y + .1, z1))
    for s in (-1, 1): p.box((-1.35, s * .98 - .06, z1), (1.35, s * .98 + .06, z1 + .16), "rusty", .006)
    for i in range(7): x = -1.2 + i * .4; p.box((x - .05, -1.35, z1 + .16), (x + .05, 1.35, z1 + .30), "wood_dark", .006)
    for a, b in (((-1, -1), (1, -1)), ((1, -1), (1, 1)), ((1, 1), (-1, 1)), ((-1, 1), (-1, -1))):
        A, C = np.array(a) * .98, np.array(b) * .98; p.bar((*A, z1 - .18), (*C, z1 - .18), .07, .07, "rusty"); q = lambda P, Q, t: P + (Q - P) * t
        p.bar((*A, 1.45), (*q(A, C, .32), z1 - .2), .05, .05, "rusty"); p.bar((*C, 1.45), (*q(C, A, .32), z1 - .2), .05, .05, "rusty")
    z = z1 + .30; H = 2.45; p.cyl(r, r * .985, H, "wood_dark", 36, T(0, 0, z), name="staves")
    for k, q in enumerate((.06, .24, .46, .74, 1.10, 1.55, 2.05, 2.36)): rr = r * (1 - .015 * q / H); p.ring([(rr - .01, q - .014), (rr + .012, q - .014), (rr + .012, q + .014), (rr - .01, q + .014)], "rusty", 36, T(0, 0, z)); a = .5 + k * .8; p.bar(((rr + .02) * math.cos(a), (rr + .02) * math.sin(a), z + q - .03), ((rr + .02) * math.cos(a), (rr + .02) * math.sin(a), z + q + .03), .06, .035, "galv_dark", .004, (math.cos(a), math.sin(a), 0))
    zt = z + H; p.lathe([(r + .02, zt - .03), (r + .10, zt - .03), (r + .10, zt + .02), (.34, zt + .60), (.10, zt + .65), (0, zt + .652)], "galv_dark", 24); p.cyl(.09, .09, .05, "galv", 12, T(0, 0, zt + .63)); b = zt + .30
    p.obox((.62, 0, zt + .40), (.5, .46, .05), "galv", .008, R('y', 31)) if False else p.add(*cbox_geo(.25, .23, .03, .006)[:2], "galv", T(.70, 0, zt + .385) @ R('y', 29), name="hatch")
    for s in (-1, 1): p.tube([(s * .2, -1.47, .0), (s * .2, -1.47, zt + .05), (s * .2, -1.30, zt + .16)], .02, "rusty", 8)
    for i in range(16): p.tube([(-.2, -1.47, .3 + i * .29), (.2, -1.47, .3 + i * .29)], .011, "rusty", 6)
    for q in (1.0, 2.3, 3.6, 4.7):
        for s in (-1, 1): p.bar((s * .2, -1.47, q), (s * .2, -1.24 if q > 2.2 else -1.0, q), .03, .008, "rusty", .002) if q > 2.2 else None
    pipe(p, [(.3, .3, z + .1), (.3, .3, 0)], .06, "insul", 12); skirt(p, .3, .3, .085); pipe(p, [(-.35, .2, z + .1), (-.35, .2, 0)], .035, "galv_dark", 10); p.ring([(.062, -.03), (.11, -.03), (.11, .03), (.062, .03)], "paint_red", 14, T(.3, .3, 1.2))
    p.hull([(x, y, q) for q in (z1, zt) for x, y in polar(0, 0, r + .03, 12)]); p.hull([(x, y, zt) for x, y in polar(0, 0, r + .1, 12)] + [(x, y, zt + .63) for x, y in polar(0, 0, .2, 6)]); return finish(p)

# ------------------------------------------------------------------ solar, aerials
def solar(name, n):
    p = RB(name); W_ = 1.05; L = 1.75; an = 30; g = .02; tot = n * W_ + (n - 1) * g; c, s = math.cos(math.radians(an)), math.sin(math.radians(an)); y0, z0 = -.80, .28
    for i in range(n):
        x = -tot / 2 + i * (W_ + g); M = T(x, y0, z0) @ R('x', an); V, F, K = cbox_geo(W_ / 2, L / 2, .0175, .003); M2 = M @ T(W_ / 2, L / 2, .0175); uv = []
        for f, k in zip(F, K): uv.append([((V[j][0] / W_ + .5) if k == '+z' else .01, (V[j][1] / L + .5) if k == '+z' else .01 + .9 * (V[j][0] / W_ + .5)) for j in f])
        p.add(V, F, "solar", M2, K, name="module", uvs=uv); p.add(*cbox_geo(W_ / 2 - .03, L / 2 - .03, .002)[:2], "plastic_white", M @ T(W_ / 2, L / 2, -.001), name="backsheet"); p.add(*cbox_geo(.06, .05, .012, .003)[:2], "rubber", M @ T(W_ / 2, L - .2, -.012), name="jbox")
    for t in (.38, 1.37): y, z = y0 + c * t + s * .022, z0 + s * t - c * .022; p.bar((-tot / 2 - .04, y, z), (tot / 2 + .04, y, z), .04, .04, "galv", .003, (0, -s, c))
    m = n // 2 + 1 if n > 2 else 2
    for i in range(m):
        x = -tot / 2 + .22 + (tot - .44) * i / (m - 1); p.bar((x, y0 + .05, .10), (x, y0 + c * L - .05, .10), .045, .045, "galv", .003); a = (.38, 1.37)
        for t, yy in zip(a, (y0 + c * .38 + .01, y0 + c * 1.37 + .06)): p.bar((x, yy, .10), (x, y0 + c * t + s * .04, z0 + s * t - c * .045), .04, .04, "galv", .003, (0, 1, 0))
        p.bar((x, y0 + .35, .12), (x, y0 + c * 1.37, z0 + s * 1.37 - .08), .03, .006, "galv", .001, (0, 1, 0))
        for yy in (y0 + .22, y0 + c * L - .25): p.c(x, yy, 0, .40, .20, .08, "concrete", .008); p.c(x, yy, .08, .05, .2, .012, "galv_dark", .002)
    cables(p, [(-tot / 2 + .5, y0 + 1.3, .78), (0, y0 + 1.32, .70), (tot / 2 - .4, y0 + 1.3, .78), (tot / 2 - .2, y0 + 1.34, .1), (tot / 2 - .15, y0 + 1.5, 0)], 2, .006, .015); yb, zb = y0 + c * L, z0 + s * L
    for s_ in [0]: p.hull([(x, *q) for x in (-tot / 2, tot / 2) for q in ((y0, z0), (yb, zb), (y0 - .02, z0 + .03), (yb - .02, zb + .03))])
    for i in range(m): x = -tot / 2 + .22 + (tot - .44) * i / (m - 1); p.col((x - .05, y0 + .1, 0), (x + .05, y0 + c * 1.45, .3))
    return finish(p)
reg("solar_row_2", solar, 2); reg("solar_row_4", solar, 4)
def dish(p, M, r, mat="plastic_white", n=28, arm=True):
    """offset dish, opens towards local -y"""
    prof = [(0, 0), (r * .35, r * .035), (r * .7, r * .14), (r * .97, r * .27), (r, r * .28), (r * 1.0, r * .265), (r * .7, r * .118), (r * .35, r * .012), (0, -.018)]
    N_ = M @ R('x', 90); V, F, K = lathe_geo([(a, b) for a, b in prof[::-1]], n); p._round(V, F, K, mat, N_, "dish", _rings(prof[::-1], n), n)
    if arm:
        f = np.array((0, -r * 1.05, -r * .25))
        for a in ((-r * .55, -r * .09, -r * .55), (r * .55, -r * .09, -r * .55), (0, -r * .25, r * .93)): q = xform(M, [a, f]); p.tube(q, .009, "galv_dark", 6)
        p._lnb = None; q = xform(M, [f, f + np.array((0, r * .22, r * .04))]); p.rod(q[0], q[1], .035, "plastic_grey", 10); q = xform(M, [f + np.array((0, -.07, -.01)), f]); p.rod(q[0], q[1], .024, "plastic_grey", 10)
def _rings(prof, n):
    o = []; c = 0
    for r, z in prof: m = 1 if r <= 1e-9 else n; o.append(list(range(c, c + m))); c += m
    return o
@prop
def p_sat_dish():
    p = RB("sat_dish"); p.c(0, .15, 0, .55, .55, .07, "galv_dark", .006)
    for sx in (-1, 1):
        for sy in (-1, 1): p.c(sx * .17, .15 + sy * .16, .07, .30, .26, .09, "concrete", .01)
    p.cyl(.035, .035, .98, "galv", 14, T(0, .15, .07)); p.c(0, .12, .86, .14, .14, .2, "galv_dark", .008); dish(p, T(0, -.02, 1.0) @ R('x', -24), .48); cables(p, [(0, .19, .8), (.02, .20, .4), (.05, .3, .09), (.3, .45, 0), (.5, .5, 0)], 1, .006); p.col((-.27, -.12, 0), (.27, .42, .16)); p.col((-.06, .09, .16), (.06, .21, 1.0)); p.col((-.44, -.25, .58), (.44, .02, 1.45)); return finish(p)
def lattice(p, x, y, z0, z1, w, mat="galv", n=None, r=.018):
    P = [(x + w * math.cos(a), y + w * math.sin(a)) for a in (pi / 2, pi / 2 + 2 * pi / 3, pi / 2 + 4 * pi / 3)]; n = n or round((z1 - z0) / .45); dz = (z1 - z0) / n
    for q in P: p.cyl(r, r, z1 - z0, mat, 8, T(*q, z0))
    for i in range(n):
        for k in range(3): a, b = P[k], P[(k + 1) % 3]; a, b = (a, b) if i % 2 else (b, a); p.tube([(*a, z0 + dz * i), (*b, z0 + dz * (i + 1))], r * .5, mat, 5)
@prop
def p_antenna_mast():
    p = RB("antenna_mast"); p.c(0, 0, 0, .7, .7, .14, "concrete", .012); p.c(0, 0, .14, .42, .42, .016, "galv_dark", .003); lattice(p, 0, 0, .15, 4.6, .13); p.cyl(.024, .020, 1.5, "galv", 10, T(0, 0, 4.35))
    for z in (3.4, 4.9):
        for a in (.5, 2.6, 4.7): q = np.array((math.cos(a), math.sin(a), 0)) * .62; p.tube([(0, 0, z), (*q[:2], z)], .016, "galv", 6); p.c(*q[:2], z - .35, .10, .16, .8, "plastic_white", .02, R('z', math.degrees(a))); p.tube([q + (0, 0, z - .35), (q[0] * .6, q[1] * .6, z - .5), (q[0] * .22, q[1] * .22, z - .7)], .008, "rubber", 6)
    for i in range(5): w = .55 - .07 * i; p.tube([(-w / 2, .1 * i - .2, 5.65), (w / 2, .1 * i - .2, 5.65)], .006, "galv", 5)
    p.tube([(0, -.3, 5.65), (0, .3, 5.65)], .01, "galv", 6); dish(p, T(0, -.20, 2.6), .26, n=20, arm=False); p.cyl(.05, .05, .09, "glow_red", 12, T(0, 0, 5.85)); p.lathe([(.05, 5.94), (.035, 5.97), (0, 5.98)], "glow_red", 12)
    for a in (.3, 2.4, 4.5): q = (.66 * math.cos(a), .66 * math.sin(a)); p.c(*q, 0, .26, .26, .10, "concrete", .01); p.tube([(*q, .1), (.12 * math.cos(a), .12 * math.sin(a), 3.0)], .005, "galv_dark", 5)
    cables(p, [(.06, -.05, 4.6), (.06, -.05, .4), (.12, -.2, .18), (.35, -.36, .02), (.6, -.6, 0)], 3, .008, .02); p.col((-.16, -.16, 0), (.16, .16, 4.6)); return finish(p)
@prop
def p_antenna_cluster():
    p = RB("antenna_cluster")
    for s in (-1, 1): p.c(0, s * .8, .10, 2.0, .12, .12, "galv_dark"); p.c(s * .8, 0, .20, .12, 1.9, .10, "galv_dark"); [p.c(q * .72, s * .8, 0, .46, .40, .10, "concrete", .012) for q in (-1, 1)]; [p.c(q * .72, s * .8, .22, .44, .38, .10, "concrete", .012) for q in (-1, 1)]
    for i in range(3):
        a = pi / 2 + 2 * pi * i / 3; x, y = .62 * math.cos(a), .62 * math.sin(a); p.cyl(.055, .055, 3.9 if i else 4.3, "galv", 14, T(x, y, .22)); ca, sa = math.cos(a), math.sin(a)
        for s in (-1, 1): q = (x + .30 * ca - s * .20 * sa, y + .30 * sa + s * .20 * ca); p.c(*q, 2.35, .13, .28, 1.75, "plastic_white", .035, R('z', math.degrees(a))); [p.tube([(x, y, z), (*q, z)], .02, "galv_dark", 6) for z in (2.6, 3.8)]; p.tube([(*q, 2.36), (q[0] - .1 * ca, q[1] - .1 * sa, 2.2), (x + .08 * ca, y + .08 * sa, 2.0), (x + .07 * ca, y + .07 * sa, .5)], .012, "rubber", 6)
        p.c(x + .16 * ca, y + .16 * sa, 1.35, .14, .30, .42, "plastic_grey", .012, R('z', math.degrees(a))); b = a + 2 * pi / 3; p.bar((x, y, 1.1), (.62 * math.cos(b), .62 * math.sin(b), 1.1), .05, .05, "galv"); p.bar((x, y, 3.2), (.62 * math.cos(b), .62 * math.sin(b), 3.2), .05, .05, "galv")
    dish(p, T(.62 * math.cos(pi / 2 + 4 * pi / 3), .62 * math.sin(pi / 2 + 4 * pi / 3) - .12, 1.75), .30, n=20, arm=False); p.box((-.95, -.12, .30), (-.55, .24, 1.25), "paint_grey", .01); M = T(-.93, -.12, .33); panel(p, M, .36, .88, "paint_grey", .01, False, (.05, .45)); label(p, M, .13, .55, .14, L_EXCL); p.cyl(.05, .05, .09, "glow_red", 12, T(0, .62, 4.52)); p.lathe([(.05, 4.61), (.03, 4.64), (0, 4.65)], "glow_red", 12)
    cables(p, [(-.5, .1, .35), (-.2, .3, .36), (0, .5, .5), (0, .55, 1.0)], 4, .012, .028); p.col((-1, -1, 0), (1, 1, .32)); [p.col((.62 * math.cos(a) - .1, .62 * math.sin(a) - .1, 0), (.62 * math.cos(a) + .1, .62 * math.sin(a) + .1, 4.2)) for a in (pi / 2, pi / 2 + 2 * pi / 3, pi / 2 + 4 * pi / 3)]; p.col((-.95, -.12, .3), (-.55, .24, 1.25)); return finish(p)

# ------------------------------------------------------------------ electrics and pipes
@prop
def p_elec_cabinet():
    p = RB("elec_cabinet"); p.c(0, 0, 0, 1.16, .44, .12, "concrete", .01); p.box((-.58, -.21, .12), (.58, .23, 1.54), "paint_grey", .010); V = [(-.60, -.25, 1.54), (.60, -.25, 1.54), (.60, .25, 1.54), (-.60, .25, 1.54), (-.60, -.25, 1.56), (.60, -.25, 1.56), (.60, .25, 1.60), (-.60, .25, 1.60)]; p.add(V, fixo(V, [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]), "paint_grey", name="roof")
    for i in (0, 1):
        M = T(-.56 + i * .565, -.21, .16); panel(p, M, .555, 1.34, "paint_grey", .022, False, ((.505, .68) if i == 0 else (.05, .68))); louvre(p, M @ T(.13, -.022, .10), .30, .16, "paint_grey", .035, .014, .012); louvre(p, M @ T(.13, -.022, 1.10), .30, .16, "paint_grey", .035, .014, .012); label(p, M, .19, .80, .17, L_BOLT if i == 0 else L_EXCL, .0235)
        for z in (.2, 1.15): p.cyl(.011, .011, .10, "galv_dark", 8, T(-.566 if i == 0 else .566, -.236, .16 + z))
    label(p, T(.005, -.21, .16), .17, .62, .21, num(0), .0235)
    for i, r in enumerate((.022, .022, .03)): x = .22 + i * .1; p.tube([(x, .255, 0), (x, .255, 1.2)], r, "galv", 8); p.c(x, .245, .6, .08, .03, .03, "galv_dark", .003)
    p.col((-.6, -.25, 0), (.6, .25, 1.6)); return finish(p)
def tray(name, L):
    p = RB(name); z = .15; w = .30
    for i in range(round(L)): x = -L / 2 + .5 + i; p.c(x, 0, 0, .24, .40, .06, "rubber", .01); p.c(x, 0, .06, .041, .34, .041, "galv_dark", .003); p.c(x, 0, .10, .041, .041, .05, "galv_dark", .003)
    for s in (-1, 1): p.box((-L / 2, s * w / 2 - .003, z), (L / 2, s * w / 2 + .003, z + .085), "galv", .001); p.box((-L / 2, s * w / 2 - .014, z + .080), (L / 2, s * w / 2 + .014, z + .088), "galv", .001)
    n = round(L / .25)
    for i in range(n): x = -L / 2 + L / n * (i + .5); p.box((x - .018, -w / 2, z), (x + .018, w / 2, z + .010), "galv", .001)
    xs = np.linspace(-L / 2, L / 2, round(L / .33) + 1)
    for i, (r, m) in enumerate(((.022, "rubber"), (.017, "rubber"), (.022, "rubber"), (.012, "plastic_orange"), (.016, "plastic_grey"), (.019, "rubber"))): y = -.105 + i * .042; p.tube([(x, y + (.010 * math.sin(x * 2.1 + i * 1.7) if 0 < k < len(xs) - 1 else 0), z + .01 + r) for k, x in enumerate(xs)], r, m, 7)
    p.col((-L / 2, -.2, 0), (L / 2, .2, .24)); return finish(p)
reg("cable_tray_2", tray, 2.); reg("cable_tray_4", tray, 4.)
def pipes(name, L):
    p = RB(name); 
    for i in range(max(2, round(L / 1.33))):
        k = max(2, round(L / 1.33)); x = -L / 2 + L / k * (i + .5); p.c(x, 0, 0, .22, .48, .07, "rubber", .01); p.c(x, 0, .07, .041, .46, .041, "galv_dark", .003)
        for s in (-1, 1): p.c(x, s * .21, .11, .041, .041, .30, "galv_dark", .003)
        for y, r in ((-.10, .10), (.115, .075)): p.ring([(r, -.02), (r + .006, -.02), (r + .006, .02), (r, .02)], "galv_dark", 14, T(x, y, .11 + .115) @ R('y', 90))
    p.cyl(.099, .099, L, "insul", 18, T(-L / 2, -.10, .225) @ R('y', 90)); p.cyl(.074, .074, L, "insul", 16, T(-L / 2, .115, .225) @ R('y', 90))
    p.ring([(.05, -.03), (.135, -.03), (.135, .03), (.05, .03)], "paint_blue", 18, T(L / 2 - .35, -.10, .225) @ R('y', 90)); p.cyl(.02, .02, .14, "galv_dark", 8, T(L / 2 - .35, -.10, .32)); p.ring([(.075, -.008), (.09, -.008), (.09, .008), (.075, .008)], "paint_red", 16, T(L / 2 - .35, -.10, .44)); p.bar((L / 2 - .43, -.1, .44), (L / 2 - .27, -.1, .44), .015, .01, "paint_red", .002)
    p.col((-L / 2, -.22, 0), (L / 2, .22, .36)); return finish(p)
reg("pipe_run_2", pipes, 2.); reg("pipe_run_4", pipes, 4.)
@prop
def p_pipe_corner():
    p = RB("pipe_corner"); e = .4
    # pipes at y=-.10 (r .10) and y=.115 (r .075); front end keeps the same left/right order seen along the run
    for y, r in ((-.10, .099), (.115, .074)):
        R_ = e + y; P = [(-e, y, .225)] + [(-e + R_ * math.sin(a), -e + R_ * math.cos(a), .225) for a in np.linspace(0, pi / 2, 9)][1:-1] + [(y, -e, .225)]; p.tube(P, r, "insul", 16)
    for M in (T(-e + .07, 0, 0), T(0, -e + .07, 0) @ R('z', 90)): p.box((-.05, -.24, 0), (.05, .24, .07), "rubber", .01, M=M); p.box((-.02, -.23, .07), (.02, .23, .112), "galv_dark", .003, M=M)
    p.col((-e, -.22, 0), (.1, .22, .36)); p.col((-.22, -e, 0), (.22, .1, .36)); return finish(p)

# ------------------------------------------------------------------ building material
def pallet_geo(p, z=0, M0=None, mat="wood"):
    M0 = np.eye(4) if M0 is None else M0
    for y in (-.35, 0, .35): p.box((-.6, y - .05, z), (.6, y + .05, z + .022), mat, .003, M=M0); [p.box((x - .07, y - .05, z + .022), (x + .07, y + .05, z + .10), mat, .003, M=M0) for x in (-.53, 0, .53)]
    for x in (-.53, 0, .53): p.box((x - .07, -.4, z + .10), (x + .07, .4, z + .122), mat, .003, M=M0)
    for i in range(5): y = -.35 + i * .175; w = .07 if i % 2 == 0 else .05; p.box((-.6, y - w, z + .122), (.6, y + w, z + .144), mat, .003, M=M0)
@prop
def p_pallet(): p = RB("pallet"); pallet_geo(p); p.col((-.6, -.4, 0), (.6, .4, .145)); return finish(p)
@prop
def p_pallet_stack():
    p = RB("pallet_stack"); r = random.Random(4)
    for i in range(5): pallet_geo(p, .145 * i, T(r.uniform(-.015, .015), r.uniform(-.015, .015), 0) @ R('z', r.uniform(-1.4, 1.4)), "wood" if i != 2 else "wood_warm")
    p.col((-.61, -.41, 0), (.61, .41, .725)); return finish(p)
@prop
def p_pallet_bricks():
    p = RB("pallet_bricks"); pallet_geo(p); r = random.Random(7); bx, by, bz = .24, .115, .071; z = .146; rows = 12
    # closed block with brick texture would look flat: outer bricks are single bodies where they show
    for k in range(rows):
        full_ = k < rows - 1
        for j in range(6):
            for i in range(4):
                edge = i in (0, 3) or j in (0, 5); top = k >= rows - 2
                if not (edge or top) or (k == rows - 1 and (i == 3 or (i == 2 and j > 2))): continue
                x = -.504 + .126 + i * .252 + r.uniform(-.004, .004); y = -.363 + .0605 + j * .121 + r.uniform(-.003, .003); M = T(x, y, z + bz / 2 + k * bz) @ R('z', r.uniform(-1.2, 1.2)); V, F, K = cbox_geo(bx / 2, by / 2, bz / 2 - .0008, .004 if (k >= rows - 2) else 0); u0 = (r.randrange(8)) * .25; v0 = r.randrange(24) / 12. ; uv = []
                for f, kk in zip(F, K): a = 'xyz'.index(kk[1]) if kk != 'bev' else 1; o = [q for q in range(3) if q != a]; uv.append([((V[q][o[0]] * .86 + .125 + u0 + (.125 if int(round(v0 * 12)) % 2 == 0 else 0)) / 2, (V[q][o[1]] * (.84 if a != 2 else .5) + .0417 + v0) / 2) for q in f])
                p.add(V, F, "brick", M, K, name="brick", uvs=uv)
    for x in (-.25, .25): p.box((x - .008, -.375, .144), (x + .008, -.3665, z + bz * 11), "plastic_grey", .001); p.box((x - .008, .3665, .144), (x + .008, .375, z + bz * 11), "plastic_grey", .001)
    p.col((-.6, -.4, 0), (.6, .4, z + bz * 11)); p.col((-.5, -.37, z + bz * 11), (0, .37, z + bz * 12)); return finish(p)
def crate(name, s, mat):
    p = RB(name); p.thin = .023; h = s / 2; t = .02; n = round(s / .12); w = s / n
    p.box((-h + .03, -h + .03, .01), (h - .03, h - .03, s - .012), "dark", 0)
    for i in range(n):
        a = -h + w * i + .002; b = a + w - .005; p.box((a, -h + .012, s - t), (b, h - .012, s - .001), mat, .003); zz = (w * i + .002, w * i + w - .004)
        if i == n - 1: zz = (zz[0], s - t)
        for S_ in (0, 90, 180, 270): p.box((-h + .034, -h + .014, zz[0]), (h - .034, -h + .034, zz[1]), mat, .003, M=R('z', S_))
    c = .09 if s > .8 else .07
    for S_ in (0, 90, 180, 270):
        M = R('z', S_); 
        for sx in (-1, 1): p.box((sx * (h - c / 2) - c / 2 + (.016 if sx < 0 else 0), -h, 0), (sx * (h - c / 2) + c / 2, -h + .016, s), mat, .003, M=M); [p.bolt(xform(M, [(sx * (h - c / 2), -h, z)])[0], M[:3, :3] @ np.array((0, -1, 0)), .005, .002) for z in (.05, .09, s - .09, s - .05)]
        for z in (.0, s - c): p.box((-h + c, -h + .001, z), (h - c, -h + .016, z + c), mat, .003, M=M)
        if s > .8: p.bar(xform(M, [(-h + c, -h + .008, c)])[0], xform(M, [(h - c, -h + .008, s - c)])[0], c * .9, .014, mat, .003, M[:3, :3] @ np.array((0, 1., 0)))
    p.col((-h, -h, 0), (h, h, s)); return finish(p)
reg("crate_s", crate, .6, "wood_new"); reg("crate_l", crate, 1.0, "wood_warm")
def bag(p, M, L, W_, H, mat, seed=0, flat=.5, nu=14, nv=8):
    """soft filled sack: superellipsoid grid with pinched ends"""
    r = random.Random(seed); ph = [r.random() * 6.28 for _ in range(6)]; V = []; 
    for i in range(nu + 1):
        u = -1 + 2 * i / nu; e = (1 - abs(u) ** 5) ** .5; e = max(e, .0)
        for j in range(nv):
            a = 2 * pi * j / nv; cx, sx = math.cos(a), math.sin(a); k = lambda q, pw: math.copysign(abs(q) ** pw, q); w = .86 + .14 * e; b = 1 + .05 * math.sin(3 * a + ph[0] + 3 * u) + .05 * math.sin(5 * u + ph[1] + a)
            V.append((u * L / 2, k(cx, .6) * W_ / 2 * w * b, k(sx, .75) * H / 2 * max(.10, e ** .8) * b))
    F = [tuple(range(nv))[::-1], tuple(nu * nv + j for j in range(nv))]; uv = [[(.0, .0)] * nv] * 2; per = 2 * (W_ + H) * .9; o = (r.random(), r.random()); mu, mv = uvm(mat)
    for i in range(nu):
        for j in range(nv): j2 = (j + 1) % nv; F.append((i * nv + j, i * nv + j2, (i + 1) * nv + j2, (i + 1) * nv + j)); uv.append([(i * L / nu / mu + o[0], j * per / nv / mv + o[1]), (i * L / nu / mu + o[0], (j + 1) * per / nv / mv + o[1]), ((i + 1) * L / nu / mu + o[0], (j + 1) * per / nv / mv + o[1]), ((i + 1) * L / nu / mu + o[0], j * per / nv / mv + o[1])])
    v0 = np.array(V); vol = sum(np.dot(v0[f[0]], np.cross(v0[f[k]], v0[f[k + 1]])) for f in F for k in range(1, len(f) - 1)); 
    if vol < 0: F = [f[::-1] for f in F]; uv = [q[::-1] for q in uv]
    p.add(V, F, mat, M, name="bag", uvs=uv)
@prop
def p_sandbags():
    p = RB("sandbags"); r = random.Random(2)
    for k, (n, off, y) in enumerate(((3, 0, 0), (3, .0, 0), (2, .0, 0), (2, .12, 0))):
        for i in range(n):
            x = (i - (n - 1) / 2) * .54 + (off if k % 2 else 0) + (.0 if k != 1 else (.0)); rows = (-.13, .14) if k < 2 else (0,)
            for q, yy in enumerate(rows): bag(p, T(x + r.uniform(-.02, .02) + (.05 if q else 0), yy, .075 + k * .128) @ R('z', r.uniform(-5, 5)) @ R('x', r.uniform(-3, 3)), .56, .30 if k < 2 else .36, .165, "sack", k * 31 + i * 7 + q)
    p.hull([(sx * (.80 if z < .3 else .6), sy * (.28 if z < .3 else .18), z) for sx in (-1, 1) for sy in (-1, 1) for z in (0, .28, .54)]); return finish(p)
@prop
def p_material_stack():
    p = RB("material_stack"); r = random.Random(3)
    for x in (-.85, 0, .85): p.c(x, .2, 0, .10, .72, .09, "wood_dark", .004)
    for k in range(5):
        for j in range(5): y = -.11 + j * .142 + r.uniform(-.004, .004); p.box((-1.18 + r.uniform(-.03, .03), y - .066, .09 + k * .077), (1.16 + r.uniform(-.06, .03), y + .066, .09 + k * .077 + .074), ("wood_new", "wood_warm", "wood")[r.randrange(3)], .004)
    z = .09 + 5 * .077
    for x in (-.7, .7): p.c(x, .18, z, .05, .70, .03, "wood", .003)
    z += .03
    for k in range(7): o = r.uniform(-.015, .015); p.box((-1.05 + o, -.17, z + k * .0185), (1.0 + o, .53, z + k * .0185 + .018), "wood_new" if k % 2 else "wood_warm", .002)
    zt = z + 7 * .0185
    for i in range(3): bag(p, T(-.62 + i * .58, .18, zt + .06) @ R('z', r.uniform(-4, 4) + 90), .62, .42, .13, "paper", 40 + i, nu=12)
    for k in range(4): bag(p, T(.80 - (k % 2) * .05, -.36, .07 + k * .115) @ R('z', r.uniform(-5, 5)), .66, .42, .135, "paper", 50 + k, nu=12)
    for i in range(3): p.cyl(.055 - .006 * i, .055 - .006 * i, 1.55, ("plastic_orange", "plastic_grey", "plastic_orange")[i], 14, T(-1.15, -.28 - i * .115, .056) @ R('y', 90))
    p.col((-1.2, -.18, 0), (1.18, .58, .63)); p.hull([(x, y, z) for x in (-.84, .76) for y in (-.12, .48) for z in (.6, .76)]); p.col((.45, -.58, 0), (1.15, -.16, .52)); p.col((-1.15, -.58, 0), (.42, -.2, .12)); return finish(p)

# ------------------------------------------------------------------ scaffold, rails, ladders, stairs
def coupler(p, x, y, z, ax='x'): p.c(x, y, z - .045, .085, .085, .09, "galv_dark", .010); p.bolt((x, y - .042, z + .02), (0, -1, 0), .012, .03)
def base(p, x, y): p.c(x, y, 0, .15, .15, .008, "galv_dark", .002); p.cyl(.019, .019, .20, "galv_dark", 10, T(x, y, .008)); p.cyl(.036, .036, .035, "galv_dark", 6, T(x, y, .15)); p.c(x, y, -.0, .30, .22, .0005, "wood", 0) if False else None
@prop
def p_scaffold_bar():
    p = RB("scaffold_bar"); R_ = .0242
    for sx in (-1, 1):
        x = sx * 1.5
        for y in (-.55, .55): base(p, x, y); p.cyl(R_, R_, 1.45, "galv", 14, T(x, y, .12)); coupler(p, x, y, .25); coupler(p, x, y, 1.45)
        base(p, x, 0); p.cyl(R_, R_, 2.88, "galv", 14, T(x, 0, .12)); p.cyl(R_, R_, 1.2, "galv", 14, T(x + .05 * sx, -.6, .25) @ R('x', -90)); p.cyl(R_, R_, 1.2, "galv", 14, T(x + .05 * sx, -.6, 1.45) @ R('x', -90))
        for y in (-.55, .55): p.rod((x, y, 1.5), (x, y * .05, 2.55), R_, "galv", 12); p.rod((x + .05 * sx, y, .3), (x + .05 * sx, -y * .0, 1.4), R_ * .9, "galv", 10)
        coupler(p, x, 0, 2.5); coupler(p, x, 0, 2.7); p.cyl(.03, .03, .012, "plastic_orange", 14, T(x, 0, 3.0)); p.quad([(x - .0501, .05, 1.9), (x - .0501, -.05, 1.9), (x - .0501, -.05, 2.3), (x - .0501, .05, 2.3)], (0, 1.12, .2, 1.22), "detail") if False else None
        p.cyl(.0262, .0262, .30, "paint_red", 14, T(x, 0, 2.02)); p.cyl(.0264, .0264, .10, "paint_white", 14, T(x, 0, 2.12)); p.c(x, 0, 0, .30, 1.35, .0, "wood", 0) if False else None
        p.col((x - .085, -.085, 0), (x + .085, .085, 2.76))
    p.cyl(R_, R_, 3.36, "galv", 20, T(-1.68, 0, 2.7) @ R('y', 90), name="bar")
    for s in (-1, 1): p.cyl(.027, .027, .03, "plastic_orange", 14, T(s * 1.685 - .015, 0, 2.7) @ R('y', 90))
    return finish(p)
@prop
def p_scaffold_tower():
    p = RB("scaffold_tower"); R_ = .0242
    for sx in (-1, 1):
        for y in (-.45, .45):
            base(p, sx * 1.2, y); p.cyl(R_, R_, 4.95, "galv", 12, T(sx * 1.2, y, .12)); p.col((sx * 1.2 - .04, y - .04, 0), (sx * 1.2 + .04, y + .04, 5.05))
            for z in (1.9, 3.9): coupler(p, sx * 1.2, y, z)
        for z in (.35, 1.0, 1.45, 1.92, 2.5, 3.0, 3.45, 3.92, 4.5, 5.0): p.cyl(R_ * .8, R_ * .8, .9, "galv", 10, T(sx * 1.2, -.45, z) @ R('x', -90))
    for z in (2.0, 4.0):
        for j in range(3): y = -.40 + .267 * (j + .5); p.box((-1.27, y - .128, z - .045), (1.27, y + .128, z), "wood_warm" if j != 1 else "wood", .004); [p.box((s * 1.235 - .04, y - .129, z - .047), (s * 1.235 + .04, y + .129, z + .002), "galv", .002) for s in (-1, 1)]
        p.col((-1.27, -.42, z - .05), (1.27, .42, z)); 
        for y in (-.45, .45): p.box((-1.2, y - .012, z), (1.2, y + .012, z + .15), "wood_warm", .003)
    for z in (4.5, 5.0, 2.5, 3.0):
        for y in (.45,) if z < 4 else (-.45, .45): p.cyl(R_ * .9, R_ * .9, 2.5, "galv", 10, T(-1.25, y, z) @ R('y', 90))
    for z in (1.9, 3.9, .35):
        for y in (-.45, .45): p.cyl(R_, R_, 2.5, "galv", 10, T(-1.25, y, z) @ R('y', 90))
    for z0, z1, s in ((.35, 1.9, 1), (1.95, 3.9, -1)): p.rod((-1.2 * s, .48, z0), (1.2 * s, .48, z1), R_ * .9, "galv", 10)
    for s in (-1, 1): p.cyl(.0266, .0266, .22, "paint_red", 12, T(s * 1.2, -.45, 1.2))
    for y in (-.45, .45): p.col((-1.2, y - .03, 4.1), (1.2, y + .03, 5.05))
    for s in (-1, 1): p.col((s * 1.2 - .03, -.45, 4.1), (s * 1.2 + .03, .45, 5.05))
    return finish(p)
def railing(name, L):
    p = RB(name); n = round(L)
    for i in range(n + 1):
        x = -L / 2 + L / n * i; x += .024 if i == 0 else -.024 if i == n else 0; p.cyl(.0213, .0213, 1.06, "galv", 12, T(x, 0, .01)); p.c(x, 0, 0, .12 if 0 < i < n else .048, .12, .010, "galv_dark", .002); [p.bolt((x, s * .043, .01), (0, 0, 1), .009, .010) for s in (-1, 1)]
    for z, r in ((1.079, .0213), (.72, .0169), (.40, .0169)): p.cyl(r, r, L, "galv", 12, T(-L / 2, 0, z) @ R('y', 90))
    p.box((-L / 2, -.027, .02), (L / 2, -.021, .15), "galv", .001); p.col((-L / 2, -.03, 0), (L / 2, .03, 1.1)); return finish(p)
reg("railing_2", railing, 2.); reg("railing_1", railing, 1.)
@prop
def p_railing_corner():
    p = RB("railing_corner"); p.cyl(.0213, .0213, 1.06, "galv", 12, T(0, 0, .01)); p.c(0, 0, 0, .12, .12, .01, "galv_dark", .002)
    for z, r in ((1.079, .0213), (.72, .0169), (.40, .0169)): pipe(p, [(-.5, 0, z), (0, 0, z), (0, -.5, z)], r, "galv", 12, .07)
    for x, y in ((-.476, 0), (0, -.476)): p.cyl(.0213, .0213, 1.06, "galv", 12, T(x, y, .01)); p.c(x, y, 0, .048 if y == 0 else .12, .12 if y == 0 else .048, .01, "galv_dark", .002)
    p.box((-.5, -.027, .02), (0, -.021, .15), "galv", .001); p.box((-.027, -.5, .02), (-.021, 0, .15), "galv", .001) ; p.col((-.5, -.03, 0), (.03, .03, 1.1)); p.col((-.03, -.5, 0), (.03, .03, 1.1)); return finish(p)
@prop
def p_railing_gate():
    p = RB("railing_gate")
    for s in (-1, 1): p.cyl(.0213, .0213, 1.09, "galv", 12, T(s * .476, 0, .01)); p.c(s * .476, 0, 0, .048, .12, .010, "galv_dark", .002)
    pipe(p, [(-.42, 0, 1.06), (.42, 0, 1.06), (.42, 0, .14), (-.42, 0, .14), (-.42, 0, 1.06)], .0169, "paint_yellow", 12, .06)
    for x in (-.21, 0, .21): p.cyl(.009, .009, .90, "paint_yellow", 8, T(x, 0, .15))
    for z in (.3, .9): p.c(-.448, 0, z, .05, .03, .05, "galv_dark", .004)
    p.c(.44, -.01, .62, .08, .05, .12, "rubber", .008); p.c(.44, -.045, .67, .03, .05, .02, "stainless", .005); p.quad([(-.11, -.014, .50), (.11, -.014, .50), (.11, -.014, .61), (-.11, -.014, .61)], L_ACCESS, "detail"); p.box((-.115, -.012, .495), (.115, -.006, .615), "galv", .001); p.col((-.5, -.03, 0), (.5, .03, 1.1)); return finish(p)
def ladder(name, H):
    p = RB(name); yw = .20; w = .23; top = H + 1.1
    for s in (-1, 1):
        P = [(s * w, 0, .02), (s * w, 0, H + .05), (s * (w + .06), 0, H + .2), (s * (w + .06), 0, top - .12), (s * (w + .06), .10, top - .02), (s * (w + .06), .24, top), (s * (w + .06), .38, top - .04), (s * (w + .06), .42, top - .15), (s * (w + .06), .42, H + .02)]; p.tube(P, .022, "galv", 10); p.cyl(.03, .034, .03, "rubber", 10, T(s * w, 0, 0))
        k = max(2, round(H / 1.5) + 1)
        for i in range(k): z = .35 + (H - .6) * i / (k - 1); p.bar((s * w, .0, z), (s * w, yw - .006, z), .05, .008, "galv_dark", .002); p.c(s * w, yw - .004, z - .07, .07, .008, .14, "galv_dark", .002); [p.bolt((s * w, yw - .008, z + q), (0, -1, 0), .010, .010) for q in (-.045, .045)]
        p.c(s * (w + .06), .42, H, .10, .10, .01, "galv_dark", .002)
    n = round(H / .28)
    for i in range(n): z = .28 + (H - .28) / (n - 1) * i; p.cyl(.0145, .0145, 2 * w, "galv", 10, T(-w, 0, z) @ R('y', 90))
    p.col((-.25, -.025, 0), (.25, .025, H)); [p.col((s * .29 - .025, -.03, H), (s * .29 + .025, .44, top)) for s in (-1, 1)]; return finish(p)
for h_ in (3, 4, 6): reg(f"ladder_{h_}", ladder, float(h_))
def stairs(name, rise, n):
    p = RB(name); w = .50; g = .27; h = rise / n; yt = (2.6 if rise < 2 else 4.9) / 2; land = .44; y0 = yt - land - (n - 1) * g
    a = math.atan2(h, g); p0, p1 = np.array((0, y0 - .10, h * .55)), np.array((0, yt - land + .02, rise - .10 + .0))
    for s in (-1, 1):
        x = s * (w + .03); A, C = (x, y0 + .08, .15), (x, yt - land + .03, rise - .11); p.bar(A, C, .010, .22, "galv", .002); [p.bar(np.array(A) + np.array((s * .018, 0, q)), np.array(C) + np.array((s * .018, 0, q)), .045, .010, "galv", .002) for q in (-.13, .13)]; p.bar((x, yt - land, rise - .11), (x, yt, rise - .11), .010, .22, "galv", .002); p.c(x, y0 + .06, 0, .09, .22, .012, "galv_dark", .002); p.bolt((x + s * .025, y0 + .02, .012), (0, 0, 1)); p.bolt((x + s * .025, y0 + .12, .012), (0, 0, 1))
        rail = [(x, y0 + .05, h), (x, y0 + .05, h + .93), (x, yt - land, rise + 1.03), (x, yt - .03, rise + 1.03), (x, yt - .03, rise - .1)]; pipe(p, rail, .0213, "galv", 10, .10); pipe(p, [(x, y0 + .05, h + .48), (x, yt - land, rise + .55), (x, yt - .03, rise + .55)], .013, "galv", 8, .08)
        m = 2 if rise < 2 else 4
        for i in range(1, m): t = i / m; yy = y0 + .05 + (yt - land - y0 - .05) * t; zz = h + (rise - h) * t; p.cyl(.017, .017, 1.0, "galv", 10, T(x, yy, zz - .05))
        if rise > 2: p.bar((x, yt - .10, 0), (x, yt - .10, rise - .2), .08, .08, "galv"); p.c(x, yt - .10, 0, .16, .16, .012, "galv_dark", .002)
    for i in range(n):
        y = y0 + i * g; z = h * (i + 1); d = g + .01 if i < n - 1 else land; p.quad([(-w, y, z - .002), (w, y, z - .002), (w, y + d, z - .002), (-w, y + d, z - .002)], (1, .5, 2, .5 + d), ao=False); p.box((-w, y, z - .036), (w, y + .028, z), "galv", .003); p.box((-w, y + d - .008, z - .034), (w, y + d, z), "galv", .001); [p.box((s * w - .006, y, z - .036), (s * w + .006, y + d, z), "galv", .001) for s in (-1, 1)]; p.quad([(-w + .02, y - .0008, z - .030), (w - .02, y - .0008, z - .030), (w - .02, y - .0008, z - .006), (-w + .02, y - .0008, z - .006)], (0, 1.24, .96, 1.264), "detail", ao=False)
    p.hull([(x, *q) for x in (-.56, .56) for q in ((y0 - .05, 0), (yt - land, rise), (yt, rise), (yt, max(0, rise - .25)), (y0 + .35, 0))]); [p.hull([(s * .53 + o, *q) for o in (-.03, .03) for q in ((y0 + .05, h), (y0 + .05, h + .95), (yt - land, rise + 1.05), (yt, rise + 1.05), (yt, rise))]) for s in (-1, 1)]; return finish(p)
reg("stairs_150", stairs, 1.5, 8); reg("stairs_300", stairs, 3.0, 16)
def balustrade(name, L):
    p = RB(name); p.box((-L / 2, -.06, 0), (L / 2, .06, .10), "galv", .006); p.box((-L / 2, -.022, .098), (L / 2, .022, .106), "rubber", .002); n = round(L); 
    for i in range(n): a = -L / 2 + L / n * i + .008; b = a + L / n - .016; p.box((a, -.0088, .104), (b, .0088, 1.065), "glass", 0, ao=False); [p.box((q - .0015, -.0087, .106), (q + .0015, .0087, 1.06), "glass_edge", 0) for q in (a + .0015, b - .0015)]
    p.box((-L / 2, -.022, 1.055), (L / 2, .022, 1.10), "stainless", .008)
    for i in range(n * 2): x = -L / 2 + L / n / 2 * (i + .5); p.bolt((x, -.06, .05), (0, -1, 0), .011, .005, "stainless")
    p.col((-L / 2, -.06, 0), (L / 2, .06, 1.1)); return finish(p)
reg("balustrade_2", balustrade, 2.); reg("balustrade_1", balustrade, 1.)
@prop
def p_balustrade_corner(): p = RB("balustrade_corner"); p.box((-.06, -.06, 0), (.06, .06, .10), "galv", .006); p.box((-.022, -.022, .10), (.022, .022, 1.07), "stainless", .006); p.box((-.06, -.022, 1.055), (.022, .022, 1.10), "stainless", .006); p.box((-.0219, -.06, 1.0551), (.0219, .02, 1.0999), "stainless", .006); p.col((-.06, -.06, 0), (.06, .06, 1.1)); return finish(p)
def screen(name):
    p = RB(name); H = 2.5
    for s in (-1, 1): p.box((s * .97 - .03, -.05, 0), (s * .97 + .03, .07, H), "paint_grey", .006); p.box((s * .97 - .03, -.10, 0), (s * .97 + .03, .125, .016), "galv_dark", .003); p.bar((s * .9, .06, 1.9), (s * .9, .115, .02), .04, .03, "galv_dark"); p.bolt((s * .97, -.075, .016), (0, 0, 1))
    n = 15
    for i in range(n): z = .12 + (H - .22) / (n - 1) * i; V, F, K = cbox_geo(.943, .075, .010, .006); p.add(V, F, "paint_grey", T(0, -.045, z) @ R('x', 38), K, name="blade")
    p.box((-1, -.06, H - .03), (1, .06, H), "paint_grey", .006); p.box((-.02, .02, .05), (.02, .05, H - .05), "galv_dark", .003); p.col((-1, -.11, 0), (1, .11, H)); return finish(p)
reg("louvre_screen_2", screen)
@prop
def p_louvre_screen_corner(): p = RB("louvre_screen_corner"); p.box((-.125, -.125, 0), (.125, .125, 2.5), "paint_grey", .012); p.box((-.13, -.13, 2.48), (.13, .13, 2.505), "paint_grey", .006); p.col((-.125, -.125, 0), (.125, .125, 2.5)); return finish(p)

# ------------------------------------------------------------------ doors, skylight
def door(p, M, w=.90, h=2.05, mat="paint_green"):
    """steel door in a frame; local origin = lower centre on the wall face, -y outwards"""
    o = w / 2
    for a, b in (((-o - .10, -.06, 0), (-o, .0, h + .10)), ((o, -.06, 0), (o + .10, .0, h + .10)), ((-o, -.06, h), (o, .0, h + .10))): p.box(a, b, "paint_dark", .006, M=M)
    p.box((-o + .004, -.045, .012), (o - .004, -.005, h - .004), mat, .006, M=M); m = M @ T(0, -.045, 0)
    for z0, z1 in ((.16, .92), (1.06, h - .14)): 
        for a, b in (((-o + .10, -.008, z0), (o - .10, 0, z0 + .02)), ((-o + .10, -.008, z1 - .02), (o - .10, 0, z1)), ((-o + .10, -.008, z0), (-o + .12, 0, z1)), ((o - .12, -.008, z0), (o - .10, 0, z1))): p.box(a, b, mat, .003, M=m)
    p.box((-o + .004, -.004, .012), (o - .004, 0, .15), "stainless", .002, M=m); x = o - .07; p.box((x - .025, -.010, .93), (x + .025, 0, 1.17), "stainless", .006, M=m); q = xform(m, [(x, -.008, 1.06), (x, -.05, 1.06), (x - .13, -.05, 1.06)]); p.tube(q, .010, "stainless", 8); p.cyl(.013, .013, .006, "dark", 10, m @ T(x, -.010, .98) @ R('x', 90))
    for z in (.25, 1.02, 1.80): p.cyl(.013, .013, .11, "galv_dark", 8, m @ T(-o + .0, -.004, z))
    p.box((-o + .02, -.06, h - .09), (-o + .32, 0, h - .03), "galv_dark", .006, M=m); p.tube(xform(m, [(-o + .17, -.05, h - .05), (-o + .42, -.16, h - .02), (-o + .60, -.03, h + .02)]), .008, "galv_dark", 6); label(p, m, -.21, 1.36, .42, L_ACCESS, .002)
def lamp(p, M): p.box((-.11, -.02, -.07), (.11, 0, .07), "paint_dark", .008, M=M); V, F, K = cbox_geo(.10, .045, .055, .02); p.add(V, F, "glow_warm", M @ T(0, -.06, 0), K, name="lens"); [p.tube(xform(M, [(x, -.015, -.065), (x, -.115, -.065), (x, -.115, .065), (x, -.015, .065)]), .004, "galv_dark", 5) for x in (-.06, 0, .06)]
@prop
def p_roof_door(): p = RB("roof_door"); door(p, T(0, .08, 0)); p.box((-.58, -.07, 0), (.58, .08, .02), "galv_dark", .004); p.col((-.58, 0, 0), (.58, .08, 2.15)); return finish(p)
@prop
def p_door_house():
    p = RB("door_house"); hx, hy, H = 1.34, 1.14, 2.56; p.box((-hx, -hy, 0), (hx, hy, H), "concrete_light", .012); p.box((-hx - .005, -hy - .005, 0), (hx + .005, hy + .005, .16), "galv_dark", .006); p.box((-1.4, -1.2, H - .02), (1.4, 1.2, H + .09), "concrete", .012); p.box((-1.4, -1.2, H + .085), (1.4, 1.2, 2.7), "galv", .008)
    door(p, T(-.35, -hy, .03)); p.box((-.95, -hy - .32, 0), (.25, -hy, .03), "galv_dark", .005); lamp(p, T(-.35, -hy, 2.33)); p.box((.45, -hy - .11, .95), (.80, -hy, 1.50), "paint_grey", .01); M = T(.47, -hy - .11, .97); panel(p, M, .31, .51, "paint_grey", .007, False, (.04, .25)); label(p, M, .11, .28, .12, L_BOLT, .008); p.tube([(.55, -hy - .03, 1.5), (.55, -hy - .03, 2.54)], .014, "galv", 8); p.tube([(.70, -hy - .03, .95), (.70, -hy - .03, 0)], .018, "galv", 8); [p.c(.70, -hy - .02, z, .07, .04, .02, "galv_dark", .003) for z in (.3, .7)]
    louvre(p, face('+x', hx, hy, -.35, 1.55), .7, .6, "galv", .07, .04, .03); pipe(p, [(hx + .07, .95, 2.56), (hx + .07, .95, .12), (hx + .18, .95, .04)], .045, "galv", 12, .06); [p.c(hx + .05, .95, z, .1, .12, .03, "galv_dark", .003) for z in (.6, 1.6, 2.3)]
    for s in (-1, 1): p.tube([(-hx - .15, -.2 + s * .2, .25), (-hx - .15, -.2 + s * .2, 2.72)], .018, "galv", 8)
    for i in range(9): p.tube([(-hx - .15, -.4, .35 + i * .28), (-hx - .15, 0, .35 + i * .28)], .012, "galv", 6)
    for z in (.5, 1.4, 2.4):
        for s in (-1, 1): p.bar((-hx - .15, -.2 + s * .2, z), (-hx, -.2 + s * .2, z), .035, .008, "galv_dark", .002)
    label(p, face('-x', hx, hy, .5, 1.5), 0, 0, .3, L_EXIT, .003); p.col((-hx, -hy, 0), (hx, hy, H)); p.col((-1.4, -1.2, H - .02), (1.4, 1.2, 2.7)); return finish(p)
@prop
def p_skylight_dome():
    p = RB("skylight_dome"); k = .64
    for M in (0, 90, 180, 270): p.add([(-.70, -.70, 0), (.70, -.70, 0), (.60, -.60, .36), (-.60, -.60, .36), (-.64, -.64, 0), (.64, -.64, 0), (.54, -.54, .36), (-.54, -.54, .36)], fixo([(-.70, -.70, 0), (.70, -.70, 0), (.60, -.60, .36), (-.60, -.60, .36), (-.64, -.64, 0), (.64, -.64, 0), (.54, -.54, .36), (-.54, -.54, .36)], [(0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (3, 2, 6, 7), (0, 3, 7, 4), (1, 5, 6, 2)]), "galv_dark", R('z', M), name="kerb")
    for M in (0, 90, 180, 270): p.box((-.65, -.65, .355), (.65, -.55, .41), "galv", .006, M=R('z', M) @ T(0, 0, 0.0001 * M / 90)); [p.bolt(xform(R('z', M), [(x, -.60, .411)])[0], (0, 0, 1), .014, .008) for x in (-.4, 0, .4)]
    n = 12; V = []; idx = lambda i, j, l: l * (n + 1) ** 2 + i * (n + 1) + j
    for l in (0, 1):
        for i in range(n + 1):
            for j in range(n + 1): u, v = -1 + 2 * i / n, -1 + 2 * j / n; z = .33 * ((1 - u ** 4) * (1 - v ** 4)) ** .42 * (1 - .12 * (u * u + v * v)); V.append((u * .555, v * .555, .41 + z if l else .405))
    F = []; 
    for i in range(n):
        for j in range(n): F.append((idx(i, j, 1), idx(i + 1, j, 1), idx(i + 1, j + 1, 1), idx(i, j + 1, 1)))
    F.append(tuple([idx(i, 0, 0) for i in range(n)] + [idx(n, j, 0) for j in range(n)] + [idx(i, n, 0) for i in range(n, 0, -1)] + [idx(0, j, 0) for j in range(n, 0, -1)])[::-1])
    for q in range(n): F += [(idx(q, 0, 0), idx(q + 1, 0, 0), idx(q + 1, 0, 1), idx(q, 0, 1)), (idx(q + 1, n, 0), idx(q, n, 0), idx(q, n, 1), idx(q + 1, n, 1)), (idx(0, q + 1, 0), idx(0, q, 0), idx(0, q, 1), idx(0, q + 1, 1)), (idx(n, q, 0), idx(n, q + 1, 0), idx(n, q + 1, 1), idx(n, q, 1))]
    p.add(V, F, "dome", None, name="dome", ao=False); p.quad([(-.54, .54, .195), (.54, .54, .195), (.54, -.54, .195), (-.54, -.54, .195)], (0, 0, 1, 1), "plastic_white"); p.quad([(-.54, -.54, .2), (.54, -.54, .2), (.54, .54, .2), (-.54, .54, .2)], (0, 0, 1, 1), "plastic_white"); p.col((-.68, -.68, 0), (.68, .68, .41)); p.hull([(x * s, y * s, z) for s, z in ((.54, .41), (.46, .62), (.25, .72)) for x in (-1, 1) for y in (-1, 1)]); return finish(p)

# ------------------------------------------------------------------ garden and furniture
def plant(p, x, y, z, w, h, rect, a=0, n=3, tilt=0):
    """crossed cards from the plant atlas"""
    for i in range(n):
        an = a + pi * i / n; c, s = math.cos(an) * w / 2, math.sin(an) * w / 2; tx, ty = -math.sin(an) * tilt, math.cos(an) * tilt; p.quad([(x - c, y - s, z), (x + c, y + s, z), (x + c + tx, y + s + ty, z + h), (x - c + tx, y - s + ty, z + h)], rect, "plants", ao=False)
PL = json.load(open(TEXR + "/plants.json")) if os.path.exists(TEXR + "/plants.json") else {}
def pr(k): return PL.get(k, (0, 0, 1, 1))
@prop
def p_garden_box():
    p = RB("garden_box"); r = random.Random(5); hx, hy, H = 1.0, .35, .55; p.box((-hx + .04, -hy + .04, .04), (hx - .04, hy - .04, .47), "soil", 0)
    for k in range(4):
        z = .04 + k * .125
        for s in (-1, 1): p.box((-hx + .02, s * (hy - .018) - .014, z), (hx - .02, s * (hy - .018) + .014, z + .121), "wood_warm", .004); p.box((s * (hx - .018) - .014, -hy + .05, z), (s * (hx - .018) + .014, hy - .05, z + .121), "wood_warm", .004)
    for x in (-hx + .035, 0, hx - .035):
        for s in (-1, 1): p.box((x - .035, s * (hy - .0) - (.022 if s > 0 else 0), 0), (x + .035, s * hy + (.022 if s < 0 else 0), H - .03), "wood_dark", .004); [p.bolt((x, s * hy, z), (0, s, 0), .007, .003) for z in (.10, .24, .36, .48)]
    for s in (-1, 1): p.box((-hx, s * (hy - .04) - .05, H - .03), (hx, s * (hy - .04) + .05, H), "wood_warm", .005); p.box((s * (hx - .05) - .05, -hy + .09, H - .03), (s * (hx - .05) + .05, hy - .09, H), "wood_warm", .005)
    n = 10; nx = 20; V = []; 
    for i in range(nx + 1):
        for j in range(7): V.append((-.9 + 1.8 * i / nx, -.25 + .5 * j / 6, .475 + .03 * math.sin(i * 1.3 + j * 2.1) * math.sin(j * 1.7 + i * .6)))
    p.add(V, [(i * 7 + j, (i + 1) * 7 + j, (i + 1) * 7 + j + 1, i * 7 + j + 1) for i in range(nx) for j in range(6)], "soil", None, name="sheet")
    for i, x in enumerate(np.linspace(-.82, .82, 9)): k = ("lavender", "grass", "broad", "lavender", "daisy", "grass", "lavender", "broad", "daisy")[i]; y = r.uniform(-.06, .10); h = {"lavender": .55, "grass": .62, "broad": .42, "daisy": .44}[k] * r.uniform(.9, 1.1); plant(p, x, y, .47, h * (1.0 if k != "grass" else .9), h, pr(k), r.random() * 3)
    for i, x in enumerate(np.linspace(-.75, .75, 7)): plant(p, x, -.19, .46, .30, .25, pr(("broad", "daisy", "ivy")[i % 3]), r.random() * 3, 2)
    for x in (-.6, .15, .7): p.quad([(x - .16, -hy - .035, .24), (x + .16, -hy - .035, .24), (x + .16, -hy + .02, .58), (x - .16, -hy + .02, .58)], pr("ivy"), "plants", ao=False)
    p.col((-hx, -hy, 0), (hx, hy, H)); return finish(p)
@prop
def p_planter():
    p = RB("planter"); r = random.Random(8); a, b, H = .24, .30, .55
    for M in (0, 90, 180, 270): V = [(-a, -a, 0), (a, -a, 0), (b, -b, H), (-b, -b, H), (-a + .03, -a + .03, 0), (a - .03, -a + .03, 0), (b - .035, -b + .035, H), (-b + .035, -b + .035, H)]; p.add(V, fixo(V, [(0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (3, 2, 6, 7), (0, 3, 7, 4), (1, 5, 6, 2)]), "concrete", R('z', M), name="tub")
    p.box((-.262, -.262, .3), (.262, .262, .49), "soil", 0); p.tube([(0, 0, .46), (.02, .01, .7), (-.01, .02, .92), (.02, 0, 1.2)], .018, "wood_dark", 7)
    for i in range(16):
        u = r.random() * 6.28; v = math.acos(r.uniform(-.8, .95)); q = np.array((math.sin(v) * math.cos(u), math.sin(v) * math.sin(u), math.cos(v))); c = np.array((0, 0, 1.06)) + q * (.15, .15, .22); M, _ = aim(c, c + q + np.array((0, 0, .2))); s = .25; P = xform(M @ R('z', r.random() * 360), [(-s, -s, 0), (s, -s, 0), (s, s, 0), (-s, s, 0)]); p.quad(P, pr("shrub"), "plants", ao=False)
    plant(p, .1, -.1, .48, .32, .22, pr("broad"), .4, 2); plant(p, -.12, .1, .48, .3, .24, pr("grass"), 1.2, 2); p.col((-.3, -.3, 0), (.3, .3, .55)); p.col((-.2, -.2, .8), (.2, .2, 1.4)); return finish(p)
@prop
def p_deck_bench():
    p = RB("deck_bench")
    for i in range(7): y = -.45 + .9 / 7 * (i + .5); p.box((-1.2, y - .0605, .42), (1.2, y + .0605, .45), "wood_warm", .005); [p.bolt((x, y + q, .45), (0, 0, 1), .006, .0015, "stainless") for x in (-1.0, 0, 1.0) for q in (-.035, .035)]
    for x in (-1.0, 0, 1.0): p.box((x - .035, -.42, .34), (x + .035, .42, .42), "wood_dark", .004)
    for s in (-1, 1): p.box((-1.17, s * .40 - .02, .30), (1.17, s * .40 + .02, .42), "wood_warm", .004); [p.box((x - .045, s * .36 - .045, 0), (x + .045, s * .36 + .045, .34), "wood_dark", .005) for x in (-1.08, 0, 1.08)]
    p.box((-1.15, .3, .08), (1.15, .34, .17), "wood_dark", .004); p.col((-1.2, -.45, 0), (1.2, .45, .45)); return finish(p)
@prop
def p_bench_back():
    p = RB("bench_back")
    for x in (-.75, .75):
        for a, b in (((x, -.26, 0), (x, -.20, .43)), ((x, .20, 0), (x, .12, .43)), ((x, -.24, .41), (x, .20, .395)), ((x, .16, .38), (x, .27, .85))): p.bar(a, b, .05, .035, "black", .005, (0, 1, 0) if abs(b[2] - a[2]) > .2 else (0, 0, 1))
    for i in range(4): y = -.24 + i * .115; p.box((-.9, y - .05, .425 - .004 * i), (.9, y + .05, .457 - .004 * i), "wood_warm", .006)
    for i in range(3): t = .25 + i * .30; c = (0, .16 + .11 * t - .035, .38 + .47 * t + .02); p.box((-.9, -.014, -.05), (.9, .014, .05), "wood_warm", .006, M=T(*c) @ R('x', -13))
    p.col((-.9, -.29, 0), (.9, .2, .45)); p.hull([(x, *q) for x in (-.9, .9) for q in ((.1, .45), (.2, .45), (.20, .86), (.29, .86))]); return finish(p)
@prop
def p_table():
    p = RB("table")
    for i in range(6): y = -.4 + .8 / 6 * (i + .5); p.box((-.7, y - .063, .722), (.7, y + .063, .75), "wood_warm", .005)
    for s in (-1, 1):
        p.box((-.60, s * .33 - .012, .64), (.60, s * .33 + .012, .722), "wood_warm", .003); p.box((s * .60 - .012, -.33, .64), (s * .60 + .012, .33, .722), "wood_warm", .003)
        for q in (-1, 1): p.box((s * .60 - .033, q * .32 - .033, 0), (s * .60 + .033, q * .32 + .033, .722), "wood_dark", .005)
    p.lathe([(.06, .75), (.075, .755), (.085, .80), (.08, .84), (.07, .842), (.072, .80), (.05, .765)], "terracotta", 16, T(.25, .08, 0)); p.cyl(.07, .07, .01, "soil", 12, T(.25, .08, .815)); plant(p, .25, .08, .82, .22, .22, pr("broad"), .3, 3); p.col((-.7, -.4, 0), (.7, .4, .75)); return finish(p)
def chair(name, folded):
    p = RB(name); f = "black"
    if not folded:
        for s in (-1, 1): x = s * .205; p.tube([(x, -.23, .012), (x, .19, .78), (x, .215, .82)], .011, f, 8); p.tube([(x - s * .02, .23, .012), (x - s * .02, -.17, .44)], .011, f, 8)
        for y, z in ((-.20, .066),): p.tube([(-.205, y, z), (.205, y, z)], .008, f, 6)
        p.tube([(-.185, .20, .05), (.185, .20, .05)], .008, f, 6); p.tube([(-.205, .0, .435), (.205, .0, .435)], .008, f, 6)
        for i in range(6): y = -.19 + i * .066; p.box((-.215, y - .027, .445), (.215, y + .027, .460), "wood_warm", .004)
        for z in (.66, .755): y = -.23 + (z - .012) * .42 / .768; p.box((-.20, -.008, -.037), (.20, .006, .037), "wood_warm", .004, M=T(0, y, z) @ R('x', -28))
        p.col((-.22, -.24, 0), (.22, .22, .46)); p.hull([(x, *q) for x in (-.22, .22) for q in ((.02, .46), (.06, .46), (.20, .82), (.23, .82))])
    else:
        L = R('x', -6) ; M = T(0, -.045, 0) @ L
        for s in (-1, 1): x = s * .205; p.tube(xform(M, [(x, 0, .012), (x, 0, .94)]), .011, f, 8); p.tube(xform(M, [(x - s * .02, .018, .05), (x - s * .02, .018, .62)]), .011, f, 8)
        for i in range(6): p.box((-.215, -.034, .30 + i * .066), (.215, -.019, .354 + i * .066), "wood_warm", .004, M=M)
        for z in (.80, .90): p.box((-.20, -.007, z - .037), (.20, .007, z + .037), "wood_warm", .004, M=M)
        p.tube(xform(M, [(-.2, 0, .08), (.2, 0, .08)]), .008, f, 6); p.col((-.22, -.085, 0), (.22, .09, .94))
    return finish(p)
reg("chair", chair, False); reg("chair_folded", chair, True)
def bulb(p, x, y, z): p.cyl(.017, .019, .055, "rubber", 8, T(x, y, z - .055)); p.lathe([(0, -.145), (.02, -.138), (.03, -.115), (.028, -.088), (.016, -.060), (.014, -.055)], "glow_warm", 10, T(x, y, z))
@prop
def p_light_pole():
    p = RB("light_pole"); p.lathe([(.17, 0), (.175, .01), (.20, .30), (.195, .315), (.03, .318)], "concrete", 20); p.cyl(.022, .022, 2.46, "galv", 12, T(0, 0, .30)); p.lathe([(.026, 2.76), (.026, 2.785), (0, 2.80)], "rubber", 12); p.tube([(-.03, 0, 2.70), (-.06, 0, 2.70), (-.06, 0, 2.735)], .005, "galv_dark", 6); p.tube([(.03, 0, 2.70), (.06, 0, 2.70), (.06, 0, 2.735)], .005, "galv_dark", 6); p.ring([(.022, -.015), (.033, -.015), (.033, .015), (.022, .015)], "galv_dark", 12, T(0, 0, 2.70)); p.tube([(0, -.024, 2.6), (.01, -.026, 1.4), (0, -.026, .32), (.05, -.19, .31), (.07, -.21, 0)], .005, "rubber", 6); p.col((-.2, -.2, 0), (.2, .2, .32)); p.col((-.04, -.04, .32), (.04, .04, 2.78)); return finish(p)
@prop
def p_string_lights_4():
    p = RB("string_lights_4"); f = lambda x: -.30 * (1 - (x / 2) ** 2); xs = np.linspace(-2, 2, 21); p.tube([(x, 0, f(x)) for x in xs], .005, "rubber", 6)
    for x in np.linspace(-1.75, 1.75, 8): bulb(p, x, 0, f(x) + .004)
    return finish(p, ground=False, ao=True)
@prop
def p_ac_condenser():
    p = RB("ac_condenser"); w, z0, z1 = .41, .13, .73; f, b = -.20, .12
    for s in (-1, 1): p.bar((s * .27, .20, .11), (s * .27, -.19, .11), .04, .035, "galv", .003); p.bar((s * .27, .196, .0), (s * .27, .196, .32), .04, .006, "galv", .001, (0, 1, 0)); p.bar((s * .27, .19, .015), (s * .27, -.10, .10), .03, .006, "galv", .001); p.c(s * .27, -.04, .125, .06, .2, .012, "rubber", .002); p.bolt((s * .27, .19, .27), (0, -1, 0))
    p.box((-w, f, z0), (w, b, z1), "paint_white", .016); cx, cz, r = -.10, (z0 + z1) / 2, .255; M = T(cx, f - .002, cz) @ R('x', 90)
    p.ring([(r, -.006), (r + .028, -.006), (r + .022, .016), (r, .018)], "paint_white", 28, M); p.cyl(r + .005, r + .005, .003, "dark", 28, M); blades(p, M @ T(0, 0, .009) @ S(1, 1, .22), r * .95, 3, "rubber"); q = .5 * (r + .012) / .487; p.quad([(cx - q, f - .022, cz - q), (cx + q, f - .022, cz - q), (cx + q, f - .022, cz + q), (cx - q, f - .022, cz + q)], (0, 0, 1, 1), ao=False)
    panel(p, T(.20, f, z0 + .03), .195, z1 - z0 - .06, "paint_white", .006, True); label(p, T(.20, f, z0), .035, .40, .13, L_PLATE, .0065); label(p, T(.20, f, z0), .06, .24, .07, L_BOLT, .0065); coil(p, face('-x', w, 0, -.10, z0 + .03), .18 if False else .2, .54, "paint_white", .014) if False else None
    M = T(w, -.02, z0 + .07); p.box((0, -.07, 0), (.035, .07, .16), "paint_white", .006, M=M); pipe(p, [(w + .02, -.02, .26), (w + .06, -.02, .26), (w + .06, .10, .22), (w + .06, .17, .22), (w + .06, .17, 0)], .018, "plastic_white", 8, .05); pipe(p, [(w + .02, .01, .22), (w + .035, .04, .20), (w + .035, .17, .16), (w + .035, .17, 0)], .010, "rubber", 6, .04); p.col((-w, f, .08), (w, .2, .75)); return finish(p, ground=False)
@prop
def p_billboard():
    p = RB("billboard"); hx = 3.0; z0, z1 = 1.5, 5.0; yf = -.45
    for i in range(4):
        x = -2.55 + i * 1.7; p.box((x - .06, yf + .10, 0), (x + .06, yf + .22, z1 - .05), "rusty", .005); p.box((x - .05, .62, 0), (x + .05, .72, 2.0), "rusty", .005) ; p.bar((x, .67, 1.95), (x, yf + .18, 4.3), .08, .08, "rusty", .004, (0, 1, 0)); p.bar((x, yf + .2, .5), (x, .65, 1.9), .06, .06, "rusty", .004, (0, 1, 0)); p.bar((x, yf + .2, 2.0), (x, .67, 2.0), .06, .06, "rusty", .004)
        p.c(x, .12, 0, .34, 1.45, .12, "concrete", .012); [p.c(x, yy, .12, .22, .24, .014, "galv_dark", .002) for yy in (yf + .16, .67)]; p.col((x - .08, yf + .08, 0), (x + .08, yf + .24, z0)); p.col((x - .17, -.6, 0), (x + .17, .84, .13)); p.hull([(x + o, *q) for o in (-.05, .05) for q in ((.6, 0), (.74, 0), (.74, 2.0), (yf + .2, 4.3), (.6, 1.8), (yf + .2, 4.1))])
    for s in (0, 2): a, b = -2.55 + s * 1.7, -2.55 + (s + 1) * 1.7; p.bar((a, .67, .3), (b, .67, 1.95), .05, .05, "rusty", .004, (0, 1, 0)); p.bar((b, .675, .3), (a, .675, 1.95), .05, .05, "rusty", .004, (0, 1, 0))
    for z in (1.62, 2.45, 3.25, 4.05, 4.85): p.box((-hx + .03, yf + .03, z - .035), (hx - .03, yf + .11, z + .035), "galv", .004)
    p.box((-hx + .02, yf, z0 + .02), (hx - .02, yf + .035, z1 - .02), "galv", .002); uv = [(0, 0), (1, 0), (1, 1), (0, 1)]; p.add([(-hx + .05, yf - .002, z0 + .05), (hx - .05, yf - .002, z0 + .05), (hx - .05, yf - .002, z1 - .05), (-hx + .05, yf - .002, z1 - .05)], [(0, 1, 2, 3)], "art", None, ['sheet'], name="sheet", uvs=[uv])
    for a, b in (((-hx, yf - .03, z0), (hx, yf + .04, z0 + .06)), ((-hx, yf - .03, z1 - .06), (hx, yf + .04, z1)), ((-hx, yf - .03, z0 + .055), (-hx + .06, yf + .04, z1 - .055)), ((hx - .06, yf - .03, z0 + .055), (hx, yf + .04, z1 - .055))): p.box(a, b, "paint_dark", .006)
    for i in range(6): a = -3 + i; p.quad([(a, yf - .45, 1.35), (a + 1, yf - .45, 1.35), (a + 1, yf + .02, 1.35), (a, yf + .02, 1.35)], (1, .5, 2, .97), ao=False)
    p.bar((-3, yf - .45, 1.335), (3, yf - .45, 1.335), .04, .06, "rusty", .004); p.bar((-3, yf, 1.335), (3, yf, 1.335), .04, .06, "rusty", .004)
    for i in range(4): x = -2.55 + i * 1.7; p.bar((x, yf + .12, 1.30), (x, yf - .47, 1.30), .05, .05, "rusty", .004); p.bar((x, yf + .12, .9), (x, yf - .42, 1.28), .04, .04, "rusty", .004)
    for x in (-2.1, -.7, .7, 2.1): p.tube([(x, yf - .45, 1.34), (x, yf - .62, 1.40)], .016, "galv_dark", 8); p.add(*cbox_geo(.16, .07, .05, .01)[:2], "paint_dark", T(x, yf - .62, 1.46) @ R('x', 40), name="flood"); p.add(*cbox_geo(.14, .055, .004, 0)[:2], "glow_warm", T(x, yf - .62 + .035, 1.46 + .042) @ R('x', 40), name="floodglass")
    p.col((-hx, yf - .03, z0), (hx, yf + .11, z1)); p.col((-3, yf - .47, 1.29), (3, yf + .02, 1.35)); return finish(p)
@prop
def p_bucket():
    p = RB("bucket"); p.lathe([(0, .0), (.105, .0), (.11, .008), (.145, .29), (.155, .292), (.156, .305), (.142, .306), (.138, .29), (.105, .03), (0, .028)], "galv", 22); [p.ring([(.118 + k * .012, -.004), (.127 + k * .012, -.004), (.128 + k * .012, .004), (.118 + k * .012, .004)], "galv", 22, T(0, 0, .09 + k * .10)) for k in (0, 1)]; p.tube([(.15 * math.cos(a), .155 * math.sin(a) * .35 - .10 * math.sin(a), .275 + .0 * a + .03 * math.sin(a)) for a in np.linspace(0, pi, 11)], .004, "galv_dark", 6); [p.c(s * .152, 0, .255, .012, .035, .04, "galv_dark", .003) for s in (-1, 1)]; p.cyl(.128, .128, .006, "concrete", 18, T(0, 0, .17)); p.col((-.14, -.14, 0), (.14, .14, .3)); return finish(p)
@prop
def p_paint_cans():
    p = RB("paint_cans")
    def can(x, y, z, r, h, c, open_=False, M=None):
        M = T(x, y, z) if M is None else M; p.lathe([(0, 0), (r - .003, 0), (r + .002, .004), (r - .001, .01), (r - .001, h - .012), (r + .003, h - .006), (r + .003, h), (r - .008, h + .001), (r - .010, h - .008), (0, h - .009 if not open_ else h - .009)], "galv", 22, M); p.cyl(r + .0006, r + .0006, h - .05, c, 22, M @ T(0, 0, .022)); 
        if open_: p.cyl(r - .012, r - .012, .004, open_, 20, M @ T(0, 0, h - .012))
    can(-.20, .08, 0, .085, .20, "plastic_white"); can(-.18, .07, .201, .085, .20, "paint_blue"); can(.0, .12, 0, .085, .20, "paint_yellow"); can(-.03, -.08, 0, .055, .13, "plastic_white", "paint_red"); can(.24, .13, 0, .085, .20, "plastic_white", M=T(.16, .14, .087) @ R('y', 90) @ R('z', 20)); p.lathe([(0, 0), (.075, 0), (.078, .006), (.0, .007)], "galv", 20, T(-.22, -.14, 0))
    M = T(.20, -.10, 0) @ R('z', 12); V = [(-.16, -.12, .0), (.10, -.12, .0), (.10, .12, .0), (-.16, .12, .0), (-.17, -.13, .05), (.18, -.13, .05), (.18, .13, .05), (-.17, .13, .05), (-.155, -.115, .05), (.165, -.115, .05), (.165, .115, .05), (-.155, .115, .05), (-.15, -.11, .008), (.08, -.11, .008), (.08, .11, .008), (-.15, .11, .008)]; F = [(0, 3, 2, 1)]
    for a in range(4): b = (a + 1) % 4; F += [(a, b, 4 + b, 4 + a), (4 + a, 4 + b, 8 + b, 8 + a), (8 + a, 8 + b, 12 + b, 12 + a)]
    F.append((12, 13, 14, 15)); p.add(V, F, "rubber", M, name="tray"); p.rod(xform(M, [(.05, -.10, .055)])[0], xform(M, [(.05, .10, .055)])[0], .028, "sack", 12); p.tube(xform(M, [(.05, .12, .055), (.12, .13, .07), (.14, .0, .08), (.28, -.02, .10)]), .004, "galv_dark", 5); p.tube(xform(M, [(.26, -.018, .097), (.38, -.035, .115)]), .014, "plastic_orange", 8); p.col((-.29, -.02, 0), (.26, .22, .2)); return finish(p)
@prop
def p_barrier():
    p = RB("barrier")
    def board(z0, z1, rect):
        for s in (-1, 1):
            a = (-.75, .75) if s < 0 else (.75, -.75); p.quad([(a[0], s * .0125, z0), (a[1], s * .0125, z0), (a[1], s * .0125, z1), (a[0], s * .0125, z1)], rect, "detail")
        p.box((-.752, -.012, z0 - .002), (.752, .012, z1 + .002), "plastic_white", .002)
    board(.80, .99, (.02, 1.125, 1.52, 1.215)); board(.44, .63, (.145, 1.125, 1.645, 1.215)); p.cyl(.02, .02, 1.5, "paint_white", 10, T(-.75, 0, .25) @ R('y', 90))
    for s in (-1, 1): p.box((s * .68 - .02, -.016, .07), (s * .68 + .02, .016, .97), "paint_white", .003); p.box((s * .68 - .10, -.25, 0), (s * .68 + .07, .25, .075), "rubber", .02); p.box((s * .68 - .04, -.05, .07), (s * .68 + .04, .05, .12), "rubber", .01)
    p.c(-.60, 0, .99, .07, .05, .09, "paint_yellow", .008); p.cyl(.075, .075, .05, "glow_warm", 20, T(-.60, .025, 1.13) @ R('x', 90)) if False else None; p.col((-.75, -.03, .4), (.75, .03, 1.0)); p.col((-.78, -.25, 0), (-.58, .25, .1)); p.col((.58, -.25, 0), (.78, .25, .1)); return finish(p)

# ------------------------------------------------------------------ skyscraper extras
@prop
def p_bmu_crane():
    p = RB("bmu_crane"); m = "paint_yellow"
    for sx in (-1, 1):
        for sy in (-1, 1): x, y = sx * 1.1, sy * .65; p.cyl(.14, .14, .09, "galv_dark", 20, T(x, y + .045, .22) @ R('x', 90)); p.cyl(.165, .165, .02, "galv_dark", 20, T(x, y - sy * .045 + .01, .22) @ R('x', 90)); p.box((x - .20, y - .09, .24), (x + .20, y + .09, .42), m, .012)
    p.box((-1.45, -.78, .40), (1.45, .78, .58), m, .015); p.box((-1.35, -.70, .58), (.35, .70, 1.26), m, .02); p.box((-1.4, -.74, 1.25), (.4, .74, 1.30), "paint_grey", .01)
    for i in range(2): panel(p, T(-1.30 + i * .82, -.70, .64), .78, .56, m, .012, True, (.07, .28)); panel(p, T(-.50 + i * .82, .70, .64) @ R('z', 180), .78, .56, m, .012)
    louvre(p, face('-x', 1.35, .7, -.45, .70), .9, .42, "paint_dark", .07, .04, .03); label(p, T(-1.3, -.70, .64), .25, .20, .26, L_PLATE, .0135); label(p, T(-.48, -.70, .64), .30, .16, .22, L_EXCL, .0135)
    for s in (-1, 1): p.box((.55, s * .55 - .18, .58), (1.35, s * .55 + .18, .95), "concrete", .02)
    p.cyl(.30, .30, .10, "galv_dark", 24, T(.95 - .95, 0, 1.30)); p.cyl(.22, .20, 2.72, m, 20, T(0, 0, 1.40)); p.cyl(.27, .27, .12, "galv_dark", 24, T(0, 0, 4.02)); p.box((-.25, -.45, 4.12), (.25, .55, 4.64), m, .02)
    # jib: box-section lattice towards the facade (-y), counterweight at the back
    zt, zb = 4.57, 4.17
    for sx in (-1, 1): p.bar((sx * .22, 2.0, zt), (sx * .22, -6.9, zt), .06, .06, m, .005); p.bar((sx * .22, 2.0, zb), (sx * .22, -6.2, zb), .06, .06, m, .005)
    n = 14
    for i in range(n + 1):
        y = 2.0 - 8.2 * i / n; p.bar((-.22, y, zt), (.22, y, zt), .04, .04, m, .003); p.bar((-.22, y, zb), (.22, y, zb), .04, .04, m, .003)
        if i < n:
            y2 = 2.0 - 8.2 * (i + 1) / n
            for sx in (-1, 1): a, b = (zb, zt) if i % 2 else (zt, zb); p.bar((sx * .22, y, a), (sx * .22, y2, b), .035, .035, m, .003, (1, 0, 0))
    for i in range(9): y = 1.95 - i; p.quad([(-.2, y - 1, 4.602), (.2, y - 1, 4.602), (.2, y, 4.602), (-.2, y, 4.602)], (1, .5, 2, .9) if False else (1.0, .5, 1.4, 1.0), ao=False) if y - 1 > -7.1 else None
    for sx in (-1, 1): p.bar((sx * .24, 2.0, 4.59), (sx * .24, -6.9, 4.59), .03, .03, "galv_dark", .002); p.bar((sx * .22, -6.2, zb), (sx * .22, -6.9, zt), .05, .05, m, .004, (1, 0, 0))
    for k in range(3): p.box((-.32, 1.30 + k * .24, 4.02), (.32, 1.52 + k * .24, 4.72), "concrete", .015)
    p.box((-1.5, -6.98, 4.30), (1.5, -6.86, 4.44), m, .008)
    for sx in (-1, 1): p.cyl(.13, .13, .05, "galv_dark", 18, T(sx * 1.35 - .025, -6.92, 4.28) @ R('y', 90)); p.bar((sx * 1.35, -6.92, 4.30), (sx * .1, -6.0, 4.50), .05, .05, m, .004); p.tube([(sx * 1.35, -7.05, 4.28), (sx * 1.35, -7.05, 2.3)], .006, "galv_dark", 6)
    p.cyl(.24, .24, .5, "galv_dark", 20, T(-.25, .9, 4.86) @ R('y', 90)); [p.cyl(.30, .30, .03, m, 20, T(x, .9, 4.86) @ R('y', 90)) for x in (-.28, .25)]; p.box((-.3, .75, 4.60), (.3, 1.05, 4.72), m, .006); cables(p, [(0, .7, 5.05), (0, -2, 4.72), (0, -6.5, 4.63)], 2, .006, .2)
    cables(p, [(.2, 0, 4.1), (.26, 0, 2.5), (.24, .05, 1.35)], 3, .012, .03); p.cyl(.05, .05, .09, "glow_red", 12, T(0, 1.9, 4.72)); p.col((-1.45, -.78, 0), (1.45, .78, .58)); p.col((-1.4, -.74, .58), (.4, .74, 1.3)); p.col((-.25, -.25, 1.3), (.25, .25, 4.1)); p.col((-.25, -7.0, 4.12), (.25, 2.05, 4.6)); p.col((-.32, 1.28, 4.0), (.32, 2.05, 4.72)); return finish(p)
@prop
def p_bmu_gondola():
    p = RB("bmu_gondola"); m = "galv"
    for s in (-1, 1): p.box((-1.5, s * .37 - .02, .11), (1.5, s * .37 + .02, .17), m, .004); [p.tube([(-1.48, s * .37, z), (1.48, s * .37, z)], .02, m, 8) for z in (.65, 1.1)]; [p.box((x - .02, s * .37 - .02, .15), (x + .02, s * .37 + .02, 1.1), m, .004) for x in (-1.48, -.74, 0, .74, 1.48)]; p.box((-1.47, s * .385 - .004, .17), (1.47, s * .385 + .004, .62), "paint_yellow", .002)
    for s in (-1, 1): p.box((s * 1.48 - .02, -.37, .11), (s * 1.48 + .02, .37, .17), m, .004); [p.tube([(s * 1.48, -.37, z), (s * 1.48, .37, z)], .02, m, 8) for z in (.65, 1.1)]; p.c(s * 1.28, 0, .15, .28, .34, .48, "paint_grey", .015); label(p, T(s * 1.28 - .07, -.17, .36), 0, 0, .14, L_BOLT, .003); p.bar((s * 1.36, -.37, 1.1), (s * 1.36, 0, 1.75), .05, .05, m); p.bar((s * 1.36, .37, 1.1), (s * 1.36, 0, 1.75), .05, .05, m); p.cyl(.05, .05, .06, "galv_dark", 12, T(s * 1.36 - .03, 0, 1.76) @ R('y', 90)); p.tube([(s * 1.35, 0, 1.78), (s * 1.35, 0, 2.2)], .006, "galv_dark", 6)
    for i in range(3): a = -1.5 + i; p.quad([(a, -.37, .15), (a + 1, -.37, .15), (a + 1, .37, .15), (a, .37, .15)], (1, .5, 2, 1.0), ao=False)
    for x in (-1.0, 0, 1.0): p.box((x - .02, -.37, .11), (x + .02, .37, .148), m, .002); [p.cyl(.06, .06, .05, "rubber", 14, T(x - .025, .44, z) @ R('y', 90)) for z in (.25, 1.0)]; p.bar((x, .37, 1.0), (x, .44, 1.0), .03, .03, m); p.bar((x, .37, .25), (x, .44, .25), .03, .03, m)
    q = (.55, -.05); p.lathe([(0, .0), (.105, .0), (.11, .008), (.145, .29), (.155, .292), (.156, .305), (.142, .306), (.138, .29), (.105, .03), (0, .028)], "paint_blue", 18, T(*q, .155)); p.cyl(.134, .134, .005, "window", 16, T(*q, .40)); p.col((-1.5, -.4, .1), (1.5, .4, .16)); [p.col((-1.5, s * .38 - .03, .16), (1.5, s * .38 + .03, 1.12)) for s in (-1, 1)]; [p.col((s * 1.48 - .03, -.38, .16), (s * 1.48 + .03, .38, 1.12)) for s in (-1, 1)]; return finish(p, ground=False)
@prop
def p_bmu_rail_4():
    p = RB("bmu_rail_4")
    for s in (-1, 1):
        y = s * .65; p.box((-2, y - .06, .07), (2, y + .06, .08), "galv_dark", .002); p.box((-2, y - .007, .08), (2, y + .007, .16), "galv_dark", .001); p.box((-2, y - .03, .155), (2, y + .03, .195), "steel", .006)
        for i in range(4): x = -1.5 + i; p.c(x, y, 0, .34, .30, .07, "concrete", .012); [p.bolt((x + a, y + b, .078), (0, 0, 1), .011, .012) for a in (-.06, .06) for b in (-.045, .045)]
    for x in (-1.5, .5): p.box((x - .025, -.6, .07), (x + .025, .6, .078), "galv_dark", .002)
    [p.col((-2, s * .65 - .08, 0), (2, s * .65 + .08, .195)) for s in (-1, 1)]; return finish(p)
@prop
def p_helipad_light(): p = RB("helipad_light"); p.lathe([(.15, 0), (.15, .012), (.125, .05), (.085, .075), (.085, .10), (.075, .105)], "paint_yellow", 20); p.lathe([(.07, .10), (.072, .13), (.066, .19), (.045, .225), (0, .235)], "glow_green", 18); [p.bolt((.13 * math.cos(a), .13 * math.sin(a), .03), (0, 0, 1), .009, .012) for a in (0, 1.57, 3.14, 4.71)]; p.tube([(.1, .05, .02), (.2, .1, .008), (.35, .14, .008)], .008, "rubber", 6); return finish(p)
@prop
def p_helipad_flood(): p = RB("helipad_flood"); p.c(0, .06, 0, .44, .24, .03, "galv_dark", .006); [p.bar((s * .20, .06, .03), (s * .20, .06, .24), .05, .008, "galv_dark", .001) for s in (-1, 1)]; M = T(0, 0, .25) @ R('x', 8); p.box((-.19, -.10, -.11), (.19, .09, .11), "paint_yellow", .015, M=M); [p.box((-.17, .09, -.09 + i * .035), (.17, .13, -.082 + i * .035), "paint_yellow", .001, M=M) for i in range(6)]; p.box((-.17, -.104, -.09), (.17, -.098, .09), "glow_warm", .002, M=M); p.box((-.20, -.16, .105), (.20, -.02, .117), "paint_yellow", .002, M=M); p.col((-.22, -.16, 0), (.22, .18, .36)); return finish(p)
@prop
def p_windsock():
    p = RB("windsock"); p.c(0, 0, 0, .44, .44, .10, "concrete", .012); p.c(0, 0, .10, .26, .26, .014, "galv_dark", .002); p.lathe([(.05, .11), (.05, .40), (.04, .44)], "paint_white", 14); p.cyl(.036, .028, 3.66, "paint_white", 12, T(0, 0, .42)); p.cyl(.04, .04, .14, "galv_dark", 12, T(0, 0, 4.02)); p.cyl(.03, .03, .05, "glow_red", 10, T(0, 0, 4.16))
    for i in range(5): pass
    n = 16; seg = 12; L = 1.35; x0 = .10
    p.ring([(.215, -.006), (.228, -.006), (.228, .006), (.215, .006)], "galv_dark", 20, T(x0, 0, 3.95) @ R('y', 90)); [p.tube([(0, 0, z), (x0, y, 3.95 + q)], .005, "galv_dark", 5) for z, y, q in ((4.1, 0, .22), (4.0, .2, 0), (4.0, -.2, 0))]
    def ringp(k): t = k / seg; r = .222 - .10 * t; x = x0 + L * t * (1 - .05 * t); z = 3.95 - .30 * t ** 1.8 + .02 * math.sin(t * 9); return [(x, r * math.cos(a) * (1 + .06 * math.sin(3 * a + t * 7)), z + r * math.sin(a) * (1 - .10 * t) + .01 * math.sin(5 * a + t * 11)) for a in np.linspace(0, 2 * pi, n + 1)[:-1]]
    for b in range(5):
        k0, k1 = [(0, 3), (3, 5), (5, 8), (8, 10), (10, 12)][b]; V = []; 
        for k in range(k0, k1 + 1): V += ringp(k)
        F = [(i * n + j, (i + 1) * n + j, (i + 1) * n + (j + 1) % n, i * n + (j + 1) % n) for i in range(k1 - k0) for j in range(n)]; uv = [[((k0 + i) * .11, j * .08), ((k0 + i + 1) * .11, j * .08), ((k0 + i + 1) * .11, (j + 1) * .08), ((k0 + i) * .11, (j + 1) * .08)] for i in range(k1 - k0) for j in range(n)]; p.add(V, F, "wind_orange" if b % 2 == 0 else "wind_white", None, name="sheet", uvs=uv)
    p.col((-.22, -.22, 0), (.22, .22, .11)); p.col((-.05, -.05, .11), (.05, .05, 4.1)); return finish(p)
@prop
def p_aviation_light():
    p = RB("aviation_light"); p.c(0, 0, 0, .24, .24, .012, "galv_dark", .002); p.cyl(.022, .022, .24, "galv", 12, T(0, 0, .01)); p.lathe([(.05, .22), (.11, .24), (.12, .27), (.12, .31), (.105, .32)], "paint_yellow", 20); p.cyl(.115, .115, .018, "paint_yellow", 20, T(0, 0, .555)); p.lathe([(.10, .573), (.05, .595), (0, .60)], "paint_yellow", 18); [p.tube([(.118 * math.cos(a), .118 * math.sin(a), .31), (.118 * math.cos(a), .118 * math.sin(a), .56)], .004, "galv_dark", 5) for a in np.linspace(0, 2 * pi, 7)[:-1]]
    q = RB("glow"); q.lathe([(.098, 0), (.103, .02), (.103, .05), (.098, .06), (.103, .07), (.103, .11), (.098, .12), (.103, .13), (.103, .17), (.098, .18), (.103, .19), (.103, .22), (.098, .235)], "glow_red", 20); p.tube([(.05, .06, .012), (.14, .12, .008), (.2, .2, .008)], .007, "rubber", 6); p.col((-.12, -.12, 0), (.12, .12, .6)); return finish(p, [(q, "glow", (0, 0, .32))])
@prop
def p_tarp_pile():
    p = RB("tarp_pile"); d = np.load(TMP + "/tarp.npz"); q_ = np.array((.79, .76, 1.08)); V, n = d["V"] * q_, int(d["n"]); N1 = n + 1
    F = [(i * N1 + j, (i + 1) * N1 + j, (i + 1) * N1 + j + 1, i * N1 + j + 1) for i in range(n) for j in range(n)]; W_ = float(d["size"]); g = lambda q: ((q // N1) / n * W_ / 2, (q % N1) / n * W_ / 2); p.add(V, F, "tarp", None, name="sheet", uvs=[[g(q) for q in f] for f in F])
    r = random.Random(6)
    for k in range(4): a = d["ropes"][k] * q_; p.tube([tuple(q) for q in a], .007, "sack", 6)
    for x, y in ((-.82, -.60), (.84, -.55), (-.80, .62), (.80, .62), (0, -.72)): p.c(x, y, float(r.uniform(.0, .01)), .24, .12, .075, "terracotta", .006, R('z', r.uniform(-40, 40)))
    p.hull([(sx * {0: .86, .45: .78, .88: .60}[z], sy * {0: .66, .45: .58, .88: .42}[z], z) for sx in (-1, 1) for sy in (-1, 1) for z in (0, .45, .88)]); return finish(p)

if __name__ == "__main__":
    bpy.ops.wm.read_factory_settings(use_empty=True); names = sys.argv[1:] or list(B); st_ = TMP + "/stats.json"; S_ = json.load(open(st_)) if os.path.exists(st_) else {}
    for n in names:
        try: S_[n] = B[n]()
        except Exception as e:
            import traceback; traceback.print_exc(limit=-3); print("FAILED", n, e)
    json.dump(S_, open(st_, "w"), indent=1)
