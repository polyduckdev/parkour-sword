"""Things the crew and the secrets need: sofa, boombox, burning drum, skate obstacles, fence, skip, band gear, cat ...
One glb each in assets/models/towers/, origin = footprint centre on the ground, front = +Z. python3 blender/tower_props.py [names]"""
import math, sys
import numpy as np
from tower_arch import Geo, V3
B = lambda x0, x1, y0, y1, z0, z1: [(x, y, z) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]


def cushion(g, x0, x1, y0, y1, z0, z1, mat, r=.07, n=4, puff=.03):
    """box with really round edges and a swollen top"""
    N = 10; c = V3((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2); h = V3(x1 - x0, y1 - y0, z1 - z0) / 2; r = min(r, *(h * .95))
    def sp(a, sg, u, v): d = np.zeros(3); d[a] = sg; d[(a + 1) % 3] = u; d[(a + 2) % 3] = v; q = d * h; inner = np.clip(q, -(h - r), h - r); o = q - inner; L = np.linalg.norm(o); nn = o / L if L > 1e-9 else d; p = inner + nn * r; p[1] += puff * (1 - (q[0] / h[0]) ** 2) * (1 - (q[2] / h[2]) ** 2) * np.sign(p[1]); return c + p, nn
    t = [-1, -.94, -.8, 0, .8, .94, 1]
    for a in range(3):
        for sg in (-1, 1):
            for i in range(6):
                for j in range(6):
                    k = [(t[i], t[j]), (t[i + 1], t[j]), (t[i + 1], t[j + 1]), (t[i], t[j + 1])]; k = k if sg > 0 else k[::-1]; q = [sp(a, sg, *uv) for uv in k]; g.poly([p for p, _ in q], mat, normals=[n_ for _, n_ in q], uv=[(p[(a + 1) % 3], p[(a + 2) % 3]) for p, _ in q])


def cyl(g, x, z, y0, y1, r, mat, n=16, r1=None, top=None): g.tube([(x, y0, z), (x, y1, z)], [r, r if r1 is None else r1], mat, n)
def frustum(g, rings, mat, n=16, x=0, z=0): g.tube([(x, y, z) for y, r in rings], [r for y, r in rings], mat, n)


def sofa():
    g = Geo(); g.box(-1.0, 1.0, .10, .26, -.42, .40, "tw_fabric", ch=.02); g.box(-1.02, 1.02, .26, .42, -.44, -.30, "tw_fabric", ch=.02)
    for x in (-.93, .93):
        for z in (-.36, .34): cyl(g, x, z, 0, .10, .03, "tw_deck", 8)
    cushion(g, -.80, -.01, .25, .45, -.28, .42, "tw_fabric", .07); cushion(g, .01, .80, .24, .43, -.27, .43, "tw_fabric", .07); cushion(g, -.80, .01, .42, .88, -.44, -.22, "tw_fabric", .09); cushion(g, .0, .80, .40, .86, -.45, -.20, "tw_fabric", .09)
    for s in (-1, 1): a, b = sorted((s * .80, s * 1.05)); cushion(g, a, b, .18, .64, -.44, .42, "tw_fabric", .10, puff=.0)
    cushion(g, .42, .78, .44, .74, -.20, -.04, "tw_red_cloth", .06); g.box(-.52, -.38, .452, .456, .05, .27, "tw_tape", "xXYzZ"); g.box(-.55, -.35, .453, .457, .12, .16, "tw_tape", "xXYzZ")
    return g, [B(-1.05, 1.05, 0, .46, -.44, .42), B(-1.05, 1.05, .46, .86, -.45, -.20)]


def boombox():
    g = Geo(); g.box(-.33, .33, 0, .28, -.08, .07, "tw_darksteel", ch=.018); g.box(-.315, .315, .012, .268, .07, .078, "tw_steel", "xXyYZ", .004)
    for s in (-1, 1):
        for r0, r1, z0, z1, m in ((.108, .100, .078, .088, "tw_steel"), (.094, .094, .080, .082, "tw_darksteel"), (.060, .034, .082, .092, "tw_grey"), (.030, .018, .09, .096, "tw_steel")): g.tube([(s * .205, .125, z0), (s * .205, .125, z1)], [r0, r1], m, 20)
    g.box(-.085, .085, .05, .165, .078, .088, "tw_darksteel", "xXyYZ", .004); g.box(-.065, .065, .07, .145, .088, .090, "tw_tape", "xXyYZ")
    for i in range(6): g.box(-.085 + i * .029, -.062 + i * .029, .022, .040, .078, .092, "tw_steel", "xXyYZ", .003)
    g.box(-.30, .30, .222, .255, .078, .083, "tw_tape", "xXyYZ"); g.box(.06, .064, .224, .253, .083, .086, "tw_red", "xXyYZ")
    for x in (.24, .28, -.26): g.tube([(x, .24, .083), (x, .24, .10)], [.014, .012], "tw_steel", 10)
    g.tube([(-.30, .25, 0), (-.30, .35, 0), (-.27, .375, 0), (.27, .375, 0), (.30, .35, 0), (.30, .25, 0)], .011, "tw_steel", 8); g.tube([(.27, .28, -.05), (.52, .74, -.07)], [.004, .002], "tw_steel", 6); return g, [B(-.33, .33, 0, .36, -.08, .09)]


def drum():
    g = Geo(); frustum(g, [(0, .285), (.02, .295), (.05, .285), (.28, .285), (.295, .297), (.31, .285), (.56, .285), (.575, .297), (.59, .285), (.84, .285), (.87, .297), (.885, .29)], "tw_rust", 22); n = 22
    top = max((i for i in range(len(g.P)) if len(g.P[i]) == n), key=lambda i: g.P[i][0][1]); [q.pop(top) for q in (g.P, g.N, g.U, g.M)]; g.tube([(0, .885, 0), (0, .62, 0)], [.277, .268], "tw_rust", n, caps=False)
    for i in range(len(g.P) - n, len(g.P)): g.P[i] = g.P[i][::-1]; g.N[i] = [-q for q in g.N[i][::-1]]; g.U[i] = g.U[i][::-1]
    g.tube([(.283 * math.cos(w), .884, .283 * math.sin(w)) for w in np.arange(n) / n * 2 * math.pi], .009, "tw_rust", 6, closed=True)
    a = np.arange(n) / n * 2 * math.pi; g.poly([(.27 * math.cos(q), .66, -.27 * math.sin(q)) for q in a], "tw_ember")
    for k in range(5): q = k * 1.31; g.beam((.20 * math.cos(q), .66, .20 * math.sin(q)), (-.16 * math.cos(q + .5), .80 + .06 * (k % 3), -.16 * math.sin(q + .5)), .05, .05, "tw_charwood", .008)
    for row in (0, 1):                                                                    # air holes, punched round, the fire shines through
        for k in range(8):
            q = (k + row * .5) * math.pi / 4; c = V3(math.cos(q), 0, math.sin(q)); t_ = V3(-c[2], 0, c[0]); p = c * .2875 + V3(0, .13 + row * .09, 0)
            for rr, o, m in ((.021, 0, "tw_charwood"), (.015, .0012, "tw_ember")): g.poly([p + c * o - t_ * rr * math.cos(w) + V3(0, rr * math.sin(w), 0) for w in np.arange(8) / 8 * 2 * math.pi], m)
    return g, [[(.29 * math.cos(q), y, .29 * math.sin(q)) for q in np.arange(12) / 12 * 6.283 for y in (0, .885)]]


def grindbox():
    g = Geo(); g.box(-1.2, 1.2, .02, .40, -.30, .30, "tw_ply", ch=.006); g.box(-1.2, 1.2, 0, .02, -.28, .28, "tw_darksteel", "xXyzZ")
    for z in (-.30, .30): s = 1 if z > 0 else -1; g.box(-1.2, 1.2, .355, .404, *sorted((z - s * .004, z + s * .005)), "tw_steel", "xXyYzZ", .002); g.box(-1.2, 1.2, .400, .405, *sorted((z - s * .05, z + s * .005)), "tw_steel", "xXYzZ", .002)
    return g, [B(-1.2, 1.2, 0, .405, -.305, .305)]


def quarter():
    """quarter pipe 3 m wide, 1.5 m high, rises to -Z, with a small deck and steel coping"""
    g = Geo(); R, H, n = 2.0, 1.5, 12; A = math.acos(1 - H / R); z0 = R * math.sin(A); pr = [(z0 - R * math.sin(a), R * (1 - math.cos(a))) for a in np.linspace(0, A, n + 1)]; pr = [(z + .0, y) for z, y in pr]; W = 1.5; run = 0; nr = lambda a: V3(0, math.cos(a), math.sin(a))
    for i in range(n):
        (za, ya), (zb, yb) = pr[i], pr[i + 1]; L = math.hypot(zb - za, yb - ya); a0, a1 = A * i / n, A * (i + 1) / n; g.poly([(-W, ya, za), (W, ya, za), (W, yb, zb), (-W, yb, zb)], "tw_ply", normals=[nr(a0), nr(a0), nr(a1), nr(a1)], uv=[(-W, run), (W, run), (W, run + L), (-W, run + L)]); run += L
        for s in (-1, 1): q = [(s * W, 0, za), (s * W, 0, zb), (s * W, yb, zb), (s * W, ya, za)]; g.poly(q if s > 0 else q[::-1], "tw_ply")
    g.box(-W, W, H - .03, H, -.60, 0, "tw_ply", "xXyYz", .005); g.tube([(-W, H, .01), (W, H, .01)], .03, "tw_steel", 10)
    for x in (-W + .04, 0, W - .04):
        g.box(x - .035, x + .035, 0, H - .03, -.58, -.51, "tw_deck", "xXzZ"); g.beam((x, .1, -.02), (x, H - .1, -.55), .06, .06, "tw_deck")
    for s in (-1, 1): g.tube([(s * (W - .1), .05, z0 * .8), (s * (W - .1), .05, z0 * .8)] if False else [(s * W * .9, H - .02, -.3), (s * W * .9, H + .0, -.3)], .02, "tw_steel", 6)
    g.box(-W, W, 0, .012, z0 - .02, z0 + .22, "tw_steel", ch=.004)
    for q, nn in [(q, nn) for q, nn, m in zip(g.P, g.N, g.M) if m == "tw_ply" and max(p[2] for p in q) > .001]:      # the sheets have a back: one can walk behind it
        e = np.cross(V3(*q[1]) - V3(*q[0]), V3(*q[2]) - V3(*q[1])); e = e / max(np.linalg.norm(e), 1e-9) * .018; g.poly([tuple(V3(*p) - e) for p in q][::-1], "tw_ply")
    col = [[(x, y, z) for x in (-W, W) for z, y in ((pr[i][0], 0), (pr[i + 1][0], 0), (pr[i][0], max(pr[i][1], .005)), (pr[i + 1][0], pr[i + 1][1]))] for i in range(n)]; return g, [*col, B(-W, W, 0, H, -.60, 0.0)]


def fence():
    g = Geo()
    for s in (1, -1): q = [(-1.16, .08, .0), (1.16, .08, .0), (1.16, 1.94, .0), (-1.16, 1.94, .0)]; (g.poly(q, "tw_chain", uv=[(p[0], p[1]) for p in q]) if s > 0 else None)
    for x in (-1.18, 1.18): cyl(g, x, 0, 0, 2.02, .024, "tw_steel", 8); g.box(x - .22, x + .22, 0, .12, -.14, .14, "tw_concrete", ch=.02)
    for y in (.08, 1.96): g.tube([(-1.18, y, 0), (1.18, y, 0)], .018, "tw_steel", 8)
    return g, [B(-1.2, 1.2, 0, 2.0, -.04, .04)]


def sneakers():
    """a pair of shoes tied together, hung over a cable of 6 m (origin = height of the cable ends)"""
    g = Geo(); sag = lambda x: -.34 * (1 - (x / 3) ** 2); g.tube([(x, sag(x), 0) for x in np.linspace(-3, 3, 13)], .008, "tw_darksteel", 5)
    for s, dy in ((-1, 0), (1, -.09)):
        y = sag(.4) - .46 + dy; z = s * .05; g.tube([(.4, sag(.4) + .008, 0), (.4 + s * .01, sag(.4) - .12, z * .7), (.4 + s * .03, y + .17, z)], .003, "tw_white", 4)
        M = np.eye(4); a = math.radians(64 + s * 9); M[:3, 0] = (math.cos(a), -math.sin(a), 0); M[:3, 1] = (math.sin(a), math.cos(a), 0); M[:3, 3] = (.4 + s * .03, y + .10, z)
        g.box(-.10, .17, -.045, -.02, -.042, .042, "tw_white", ch=.012, M=M); g.box(-.095, .03, -.02, .065, -.036, .036, "tw_red_cloth", ch=.016, M=M); g.box(.02, .16, -.02, .030, -.038, .038, "tw_red_cloth", ch=.018, M=M); g.box(.10, .168, -.02, .018, -.039, .039, "tw_white", ch=.014, M=M)
        for i in range(3): g.box(.02 + i * .025, .030 + i * .025, .045 - i * .011, .052 - i * .011, -.026, .026, "tw_white", "xXYzZ", M=M)
    return g, []


def _can(g, x, z, col, y=0.0, lying=None):
    M = [(0, .031), (.008, .033), (.155, .033), (.170, .024), (.172, .012)]
    if lying is None: frustum(g, [(y + a, r) for a, r in M], col, 12, x, z); cyl(g, x, z, y + .172, y + .192, .012, "tw_white", 8); cyl(g, x, z, y + .05, y + .11, .0336, "tw_white", 12)
    else: d = V3(math.cos(lying), 0, math.sin(lying)); p = V3(x, .033, z); g.tube([p + d * a for a, r in M], [r for a, r in M], col, 12); g.tube([p + d * .172, p + d * .192], .012, "tw_white", 8)


def cans():
    g = Geo(); [_can(g, x, z, c) for x, z, c in ((-.12, 0, "tw_red"), (-.03, .06, "tw_yellow"), (.06, -.03, "tw_teal"), (.16, .07, "tw_darksteel"))]; _can(g, .02, .22, "tw_yellow", lying=.6); _can(g, -.20, .18, "tw_teal", lying=2.4); return g, []


def goldcan():
    g = Geo(); g.box(-.19, .19, 0, .86, -.19, .19, "tw_concrete", ch=.01); g.box(-.21, .21, .86, .90, -.21, .21, "tw_darksteel", ch=.006); c = Geo(); frustum(c, [(0, .062), (.016, .066), (.31, .066), (.34, .048), (.344, .024)], "tw_gold", 24); cyl(c, 0, 0, .344, .384, .024, "tw_white", 12); cyl(c, 0, 0, .10, .22, .0672, "tw_gold", 24); return g, [B(-.21, .21, 0, .9, -.21, .21)], [("can", c, (0, .90, 0))]


def skateboard():
    g = Geo(); P = [(-.40, .135), (-.33, .105), (-.25, .098), (.25, .098), (.33, .105), (.40, .135)]; w = [.06, .098, .10, .10, .098, .06]
    for i in range(5):
        (x0, y0), (x1, y1) = P[i], P[i + 1]; a, b = w[i], w[i + 1]; g.poly([(x0, y0, a), (x1, y1, b), (x1, y1, -b), (x0, y0, -a)], "tw_darksteel"); g.poly([(x0, y0 - .012, -a), (x1, y1 - .012, -b), (x1, y1 - .012, b), (x0, y0 - .012, a)], "tw_teal")
        for s in (1, -1): q = [(x0, y0 - .012, s * a), (x1, y1 - .012, s * b), (x1, y1, s * b), (x0, y0, s * a)]; g.poly(q if s > 0 else q[::-1], "tw_ply")
    for x in (-.22, .22): g.box(x - .03, x + .03, .055, .086, -.03, .03, "tw_steel", ch=.005); [g.tube([(x, .027, s * .062), (x, .027, s * .095)], .027, "tw_yellow", 12) for s in (-1, 1)]; g.tube([(x, .035, -.06), (x, .035, .06)], .010, "tw_steel", 6)
    return g, []


def skip():
    """open container full of cardboard, 2.6 x 1.3 x 2.2"""
    g = Geo(); h = 1.3
    for s in (-1, 1):
        z = s * 1.07; a, b = sorted((z, z + s * .03)); g.box(-1.27, 1.27, .08, h, a, b, "tw_rust_blue", "xXyYzZ"); x = s * 1.27; a, b = sorted((x, x + s * .03)); g.box(a, b, .08, h, -1.10, 1.10, "tw_rust_blue", "xXyYzZ")
        for i in range(5): c = -1.0 + i * .5; a, b = sorted((z + s * .03, z + s * .09)); g.box(c - .04, c + .04, .08, h - .08, a, b, "tw_rust_blue", "xXyYzZ", .01)
        a, b = sorted((z - s * .02, z + s * .10)); g.box(-1.34, 1.34, h - .08, h, a, b, "tw_rust_blue", ch=.012); x = s * 1.27; a, b = sorted((x - s * .02, x + s * .10)); g.box(a, b, h - .08, h, -1.06, 1.06, "tw_rust_blue", ch=.012)
    g.box(-1.3, 1.3, 0, .08, -1.05, 1.05, "tw_darksteel"); g.box(-1.26, 1.26, .08, .80, -1.06, 1.06, "tw_cardboard", "Y"); R = np.random.default_rng(3)
    for i in range(15):
        a = R.uniform(0, 3.14); w, d, t = R.uniform(.25, .48), R.uniform(.2, .4), R.uniform(.10, .30); M = np.eye(4); b = R.uniform(-.35, .35); M[:3, :3] = np.array([[math.cos(a), 0, math.sin(a)], [0, 1, 0], [-math.sin(a), 0, math.cos(a)]]) @ np.array([[1, 0, 0], [0, math.cos(b), -math.sin(b)], [0, math.sin(b), math.cos(b)]]); M[:3, 3] = (R.uniform(-.85, .85), .82 + R.uniform(0, .12), R.uniform(-.65, .65)); g.box(-w, w, -t, t, -d, d, "tw_cardboard", ch=.008, M=M)
    return g, [B(-1.37, 1.37, 0, h, 1.05, 1.17), B(-1.37, 1.37, 0, h, -1.17, -1.05), B(1.25, 1.37, 0, h, -1.05, 1.05), B(-1.37, -1.25, 0, h, -1.05, 1.05), B(-1.25, 1.25, 0, .88, -1.05, 1.05)]


def mic():
    g = Geo(); frustum(g, [(0, .14), (.02, .14), (.03, .03)], "tw_darksteel", 16); cyl(g, 0, 0, .03, 1.42, .011, "tw_steel", 8); g.tube([(0, 1.42, 0), (0, 1.47, .06)], .014, "tw_darksteel", 8); g.tube([(0, 1.46, .04), (0, 1.50, .16), (0, 1.505, .18), (0, 1.52, .24), (0, 1.525, .265)], [.012, .016, .030, .036, .018], "tw_cloth", 12); return g, [B(-.05, .05, 0, 1.5, -.05, .05)]


def amp():
    g = Geo(); g.box(-.34, .34, .03, .98, -.16, .16, "tw_darksteel", ch=.02); g.box(-.30, .30, .07, .74, .16, .164, "tw_cloth", "xXyYZ"); g.box(-.30, .30, .79, .93, .16, .168, "tw_steel", "xXyYZ", .004)
    for i in range(7): g.tube([(-.24 + i * .08, .86, .168), (-.24 + i * .08, .86, .19)], [.018, .015], "tw_darksteel", 10)
    for s in (-1, 1):
        for y in (.24, .56): g.tube([(s * .15, y, .164), (s * .15, y, .166)], .115, "tw_darksteel", 20)
    for x in (-.28, .28):
        for z in (-.10, .10): cyl(g, x, z, 0, .03, .03, "tw_darksteel", 8)
    g.tube([(-.12, .98, 0), (-.10, 1.01, 0), (.10, 1.01, 0), (.12, .98, 0)], .012, "tw_darksteel", 6); return g, [B(-.34, .34, 0, .98, -.16, .17)]


def drums():
    g = Geo()
    def hoop_(c, ax, r):
        a = V3(*ax); a = a / np.linalg.norm(a); u = np.cross(a, V3(1, 0, 0)); u = u / np.linalg.norm(u); v = np.cross(a, u); g.tube([c + (u * math.cos(w) + v * math.sin(w)) * r for w in np.arange(24) / 24 * 2 * math.pi], .011, "tw_steel", 6, closed=True)
    k = lambda x, y, z, r, h, m, ax: (g.tube([V3(x, y, z) - V3(*ax) * h / 2, V3(x, y, z) + V3(*ax) * h / 2], r, m, 24), [hoop_(V3(x, y, z) + V3(*ax) * (s * h / 2), ax, r + .004) for s in (-1, 1)], [g.tube([V3(x, y, z) + V3(*ax) * (s * h / 2 + .001), V3(x, y, z) + V3(*ax) * (s * h / 2 + .004)], r - .004, "tw_white", 24) for s in (-1, 1)])
    k(0, .29, .15, .28, .38, "tw_red", (0, 0, 1)); k(-.24, .74, .10, .15, .20, "tw_red", (0, .96, -.28)); k(.16, .74, .10, .16, .22, "tw_red", (0, .96, -.28)); k(.56, .34, -.22, .20, .38, "tw_red", (0, 1, 0)); k(-.50, .56, -.28, .18, .13, "tw_steel", (0, 1, 0))
    for x, y, z, r in ((-.72, 1.06, .18, .23), (.66, 1.12, .24, .26), (-.84, .84, -.24, .18)):
        cyl(g, x, z, 0, y, .011, "tw_steel", 8); frustum(g, [(y - .012, r), (y, r * .3), (y + .016, .03)], "tw_gold", 24, x, z); frustum(g, [(y - .014, r), (y - .0121, r)], "tw_gold", 24, x, z)
        for a in range(3): q = a * 2.094; g.tube([(x, .22, z), (x + .22 * math.cos(q), .01, z + .22 * math.sin(q))], .009, "tw_steel", 6)
    for a in range(3): q = a * 2.094; g.tube([(-.50, .48, -.28), (-.50 + .2 * math.cos(q), .01, -.28 + .2 * math.sin(q))], .010, "tw_steel", 6)
    cyl(g, 0, -.52, 0, .46, .02, "tw_steel", 8); cushion(g, -.16, .16, .44, .53, -.68, -.36, "tw_darkcloth", .04); return g, [B(-.85, .85, 0, .75, -.45, .40)]


def coatchair():
    """folding chair with a fluffy coat over it"""
    g = Geo()
    for x in (-.20, .20): g.tube([(x, 0, .20), (x, .46, -.06), (x, .88, -.24)], .013, "tw_steel", 8); g.tube([(x, 0, -.24), (x, .46, .18)], .013, "tw_steel", 8)
    g.box(-.21, .21, .44, .47, -.18, .20, "tw_deck", ch=.008); cushion(g, -.27, .27, .50, .96, -.32, -.14, "tw_fur", .08); cushion(g, -.34, -.20, .28, .92, -.30, -.10, "tw_fur", .06); cushion(g, .20, .34, .24, .92, -.30, -.10, "tw_fur", .06); cushion(g, -.23, .23, .88, 1.02, -.33, -.10, "tw_fur", .06); return g, [B(-.3, .3, 0, .95, -.3, .2)]


def cat():
    """sitting-height 0.3 m walking cat; legs, head and tail are own nodes for the script"""
    g = Geo(); frustum_ = lambda q, pts, rr, m="tw_cat", n=10: q.tube(pts, rr, m, n); frustum_(g, [(0, .215, -.19), (0, .225, -.15), (0, .225, -.03), (0, .220, .08), (0, .235, .16), (0, .245, .19)], [.030, .058, .060, .057, .050, .030]); parts = []
    h = Geo(); frustum_(h, [(0, -.005, -.01), (0, .01, .02), (0, .012, .05), (0, .004, .078), (0, -.002, .088)], [.030, .046, .044, .026, .012])
    for s in (-1, 1): h.poly([(s * .038, .035, .018), (s * .012, .048, .022), (s * .032, .088, .012)][::s], "tw_cat"); h.poly([(s * .012, .048, .022), (s * .038, .035, .018), (s * .034, .030, .0), (s * .032, .088, .012)][::s], "tw_cat"); h.tube([(s * .020, .022, .050), (s * .022, .0225, .0625)], [.008, .006], "tw_cateye", 8)
    parts.append(("head", h, (0, .275, .20)))
    for nm, x, z in (("leg_fl", -.034, .135), ("leg_fr", .034, .135), ("leg_bl", -.036, -.145), ("leg_br", .036, -.145)): q = Geo(); frustum_(q, [(0, .02, 0), (0, -.08, -.008 if z > 0 else -.022), (0, -.175, .0), (0, -.190, .014)], [.026, .018, .012, .014], n=8); parts.append((nm, q, (x, .195, z)))
    t = Geo(); frustum_(t, [(0, 0, 0), (0, .02, -.06), (0, .09, -.11), (0, .18, -.11), (0, .24, -.07)], [.014, .013, .012, .011, .006], n=8); parts.append(("tail", t, (0, .225, -.185))); return g, [], parts


def plank():
    g = Geo(); g.box(-.19, .19, -.05, 0, -1.6, 1.6, "tw_deck", ch=.004, rot=True); return g, [B(-.19, .19, -.05, 0, -1.6, 1.6)]


def ladderhatch():
    g = Geo(); g.box(-.62, .62, 0, .05, -.02, 1.24, "tw_sheet", ch=.012); g.box(-.05, .05, .05, .09, 1.05, 1.15, "tw_yellow", ch=.01); return g, [B(-.62, .62, 0, .05, -.02, 1.24)]


# ------------------------------------------------------------------------------------------------ life on the roofs
def blob(g, c, r, mat, seed=0, n=10, m=6, squash=.0, lump=.12):
    """lumpy closed ball (rubbish bag); flat where it stands"""
    c = V3(*c); rng = np.random.default_rng(seed); ph = rng.uniform(0, 6.28, 6); R = V3(*((r, r, r) if np.isscalar(r) else r))
    def p(i, j):
        a, b = i / n * 2 * math.pi, -math.pi / 2 + j / m * math.pi; d = V3(math.cos(b) * math.cos(a), math.sin(b), math.cos(b) * math.sin(a)); k = 1 + lump * (math.sin(3 * a + ph[0]) * math.cos(b) * .6 + math.sin(5 * a + ph[1] + 2 * b) * .4 * math.cos(b) + .5 * math.sin(4 * b + ph[2])); q = c + d * R * k; q[1] = max(q[1], .0); return q, d
    for i in range(n):
        for j in range(m):
            q = [p(i, j), p(i, j + 1), p(i + 1, j + 1), p(i + 1, j)]; pts, nn = [v for v, _ in q], [d for _, d in q]
            if j == 0: pts, nn = pts[1:], nn[1:]
            elif j == m - 1: pts, nn = [pts[0], pts[1], pts[3]], [nn[0], nn[1], nn[3]]
            g.poly(pts, mat, normals=nn, uv=[(a[0] + a[2] * .6, a[1]) for a in pts])


def sheet2(g, q, mat, t=.004):
    """thin cloth or card with both sides; q counter-clockwise from the front"""
    q = [V3(*p) for p in q]; n = np.cross(q[1] - q[0], q[2] - q[0]); n /= np.linalg.norm(n); uv = [(float(np.linalg.norm(p - q[0]) if i in (0, 1) else np.linalg.norm(q[1] - q[0]) * (1 if i == 2 else 0)), float(0 if i < 2 else np.linalg.norm(q[2] - q[1]))) for i, p in enumerate(q)]; g.poly([p + n * t for p in q], mat, uv=uv); g.poly([p - n * t for p in q][::-1], mat, uv=uv[::-1])


def drape(g, f, U, V_, mat, t=.005):
    """cloth over a grid: f(u, v) -> point, both sides, smooth normals, no slits between the cells"""
    P = np.array([[f(u, v) for v in V_] for u in U], float); du, dv = np.gradient(P, axis=0), np.gradient(P, axis=1); N = np.cross(du, dv); N /= np.linalg.norm(N, axis=-1, keepdims=True); su = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P[:, 0], axis=0), axis=-1))]); sv = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P[0], axis=0), axis=-1))])
    for i in range(len(U) - 1):
        for j in range(len(V_) - 1):
            for tri in (((i, j), (i + 1, j), (i + 1, j + 1)), ((i, j), (i + 1, j + 1), (i, j + 1))): a, b, c = tri; g.poly([P[k] + N[k] * t for k in tri], mat, normals=[N[k] for k in tri], uv=[(su[k[0]], sv[k[1]]) for k in tri]); g.poly([P[k] - N[k] * t for k in tri[::-1]], mat, normals=[-N[k] for k in tri[::-1]], uv=[(su[k[0]], sv[k[1]]) for k in tri[::-1]])


def trash():
    """three rubbish bags, one torn, with a pizza box and cans"""
    g = Geo()
    for c, r, sd in (((-.34, .30, .02), (.36, .32, .33), 1), ((.30, .26, -.06), (.33, .28, .34), 2), ((.02, .22, .36), (.30, .23, .27), 3)):
        blob(g, c, r, "tw_bag", sd, 14, 9, lump=.15); top = c[1] + r[1] * .95; frustum(g, [(top - .03, .07), (top + .05, .028), (top + .11, .075)], "tw_bag", 9, c[0], c[2])
    g.box(.38, .74, 0, .045, .22, .58, "tw_cardboard", ch=.004)
    for x, z, a in ((-.55, .42, .5), (-.42, .55, 2.1), (.80, .10, 1.2)): d = V3(math.cos(a), 0, math.sin(a)) * .06; p = V3(x, .033, z); g.tube([p - d, p - d * .9, p + d * .9, p + d], [.024, .033, .033, .024], "tw_red" if a > 1 else "tw_steel", 10)
    return g, [B(-.66, .62, 0, .42, -.36, .42)]


def boxes():
    """cardboard boxes, one open, one flat on the ground"""
    g = Geo(); c = "tw_cardboard"; R = lambda a, x, y, z: np.array([[math.cos(a), 0, math.sin(a), x], [0, 1, 0, y], [-math.sin(a), 0, math.cos(a), z], [0, 0, 0, 1]])
    def one(w, h, d, M, tape=True):
        g.box(-w / 2, w / 2, 0, h, -d / 2, d / 2, c, "xXyYzZ", .006, M=M)
        if tape: g.box(-w / 2 - .001, w / 2 + .001, h - .10, h + .002, -.03, .03, "tw_tape", "xXYzZ", M=M)
    one(.60, .42, .45, R(.12, -.32, 0, 0)); one(.50, .36, .40, R(-.25, -.30, .421, .0)); M = R(-.35, .36, 0, .08); w, h, d, t = .5, .38, .42, .006                # open box: walls, floor, four flaps
    g.box(-w / 2, w / 2, .004, .012, -d / 2, d / 2, c, "yY", M=M)
    for s_ in (-1, 1): a, b = sorted((s_ * w / 2, s_ * (w / 2 - t))); g.box(a, b, 0, h, -d / 2, d / 2, c, M=M); a, b = sorted((s_ * d / 2, s_ * (d / 2 - t))); g.box(-w / 2, w / 2, 0, h, a, b, c, M=M)
    T = lambda p: M[:3, :3] @ V3(*p) + M[:3, 3]
    for s_ in (-1, 1): sheet2(g, [T(p) for p in ((s_ * w / 2, h, -d / 2), (s_ * w / 2, h, d / 2), (s_ * (w / 2 + .17), h - .08, d / 2 - .02), (s_ * (w / 2 + .17), h - .08, -d / 2 + .02))], c, .003); sheet2(g, [T(p) for p in ((-w / 2, h, s_ * d / 2), (w / 2, h, s_ * d / 2), (w / 2 - .02, h + .10, s_ * (d / 2 + .13)), (-w / 2 + .02, h + .10, s_ * (d / 2 + .13)))], c, .003)
    g.box(-.45, .45, 0, .008, -.30, .30, c, M=R(.5, .12, .0, .70)); return g, [B(-.64, -.0, 0, .42, -.26, .26), B(-.56, -.04, .42, .78, -.22, .22), B(.08, .64, 0, .38, -.15, .31)]


def laundry():
    """two steel posts in paint buckets filled with concrete, two lines, clothes and a flag"""
    g = Geo()
    for x in (-2.5, 2.5): cyl(g, x, 0, 0, .28, .15, "tw_white", 16, .17); cyl(g, x, 0, .25, 2.25, .024, "tw_steel", 8); g.tube([(x, 2.15, -.32), (x, 2.15, .32)], .02, "tw_steel", 8)
    sag = lambda x: 2.16 - .10 * (1 - (x / 2.5) ** 2)
    for z in (-.28, .28): g.tube([(x, sag(x), z) for x in np.linspace(-2.5, 2.5, 9)], .005, "tw_white", 5)
    def cloth(x0, x1, z, drop, mat, shape=None, k=6):
        """hangs in soft folds; shape = outline from the top left, in parts of width and drop"""
        fold = lambda x, h: z + .035 * h * math.sin(x * 15 + x0 * 9) + .05 * h * math.sin(x * 5 + x0); n = 7; X = np.linspace(x0, x1, n + 1)
        drape(g, lambda x, h: (x, sag(x) + .004 - drop * h, fold(x, h)), X, np.linspace(1, 0, k + 1), mat, .003)
        for x in (x0 + .03, x1 - .03): g.box(x - .008, x + .008, sag(x) - .03, sag(x) + .035, z - .012, z + .012, "tw_yellow")
    def shirt(x, z, mat):
        cloth(x - .24, x + .24, z, .68, mat)
        for s_ in (-1, 1): y = sag(x) - .004; q = [(x + s_ * .24, y - .22, z + .004), (x + s_ * .24, y, z), (x + s_ * .43, y - .16, z + .02), (x + s_ * .36, y - .31, z + .02)]; sheet2(g, q if s_ > 0 else q[::-1], mat, .003)
    cloth(-2.2, -.85, .28, 1.25, "tw_bedsheet"); shirt(-.35, .28, "tw_cloth"); shirt(.65, .28, "tw_red_cloth"); shirt(1.55, .28, "tw_denim"); cloth(-1.9, -1.45, -.28, .95, "tw_denim"); shirt(-.75, -.28, "tw_white"); cloth(.1, 1.0, -.28, .62, "tw_red_cloth"); shirt(1.8, -.28, "tw_cloth"); return g, [B(x - .15, x + .15, 0, 2.2, -.15, .15) for x in (-2.5, 2.5)]


def cart():
    """shopping cart that somebody carried up 160 m"""
    g = Geo(); w = .24; P = lambda x, y, z: V3(x, y, z); F, K = -.42, .36                         # front -Z, handle +Z
    top = [P(-w * .8, .92, F), P(w * .8, .92, F), P(w, .98, K), P(-w, .98, K)]; bot = [P(-w * .6, .50, F + .08), P(w * .6, .50, F + .08), P(w * .85, .46, K - .02), P(-w * .85, .46, K - .02)]
    g.tube(top, .010, "tw_steel", 6, closed=True); g.tube(bot, .008, "tw_steel", 6, closed=True)
    for i in range(4):
        a, b, c, d = top[i], top[(i + 1) % 4], bot[(i + 1) % 4], bot[i]; n = 6 if i % 2 == 0 else 10
        for k in range(n + 1): f = k / n; g.tube([a * (1 - f) + b * f, d * (1 - f) + c * f], .0035, "tw_steel", 4, caps=False)
        for f in (.25, .5, .75): g.tube([a * (1 - f) + d * f, b * (1 - f) + c * f], .0035, "tw_steel", 4, caps=False)
    for k in range(7): f = k / 6; g.tube([bot[0] * (1 - f) + bot[1] * f, bot[3] * (1 - f) + bot[2] * f], .0035, "tw_steel", 4, caps=False)
    for s_ in (-1, 1):
        g.tube([P(s_ * w, 1.02, K + .08), P(s_ * w, .98, K), P(s_ * w * .9, .30, K - .02), P(s_ * w * .95, .14, K - .02), P(s_ * w * .75, .14, F + .06), P(s_ * w * .6, .50, F + .08)], .012, "tw_steel", 7)
        for z in (F + .08, K - .04): x = s_ * w * (.76 if z < 0 else .94); g.box(x - .008, x + .008, .05, .14, z - .02, z + .02, "tw_steel"); g.tube([(x - .014, .05, z), (x + .014, .05, z)], .05, "tw_darksteel", 12)
    g.tube([(-w, 1.02, K + .08), (w, 1.02, K + .08)], .016, "tw_red", 8); blob(g, (0, .66, 0), (.19, .17, .26), "tw_bag", 9, 12, 8); return g, [B(-.25, .25, .10, .98, -.42, .40)]


def gym():
    """weight bench of planks and crates with a loaded bar: the rooftop gym"""
    g = Geo(); g.box(-.16, .16, .40, .46, -.95, .35, "tw_deck", ch=.01); cushion(g, -.15, .15, .455, .52, -.93, .33, "tw_darkcloth", .03, puff=.006)
    for z in (-.75, .18): g.box(-.20, .20, 0, .40, z - .05, z + .05, "tw_deck", ch=.008)
    for x in (-.55, .55): g.box(x - .03, x + .03, 0, 1.02, -.78, -.72, "tw_rust", ch=.005); g.box(x - .04, x + .04, 0, .05, -1.05, -.45, "tw_rust", ch=.005); g.box(x - .035, x + .035, 1.0, 1.03, -.82, -.66, "tw_rust"); [g.box(x - .035, x + .035, 1.03, 1.09, z - .012, z + .012, "tw_rust") for z in (-.81, -.67)]
    g.beam((-.55, .20, -.75), (.55, .20, -.75), .05, .05, "tw_rust", .005); y, z = 1.044, -.74; g.tube([(-1.08, y, z), (1.08, y, z)], .014, "tw_steel", 10)
    for s_ in (-1, 1):
        for x, r, t, m in ((.72, .225, .04, "tw_darksteel"), (.765, .225, .04, "tw_darksteel"), (.81, .17, .035, "tw_red")): a = V3(s_ * x, y, z); d = V3(t / 2, 0, 0); g.tube([a - d, a - d * .8, a + d * .8, a + d], [r - .012, r, r, r - .012], m, 22); g.tube([a - d * 1.15, a + d * 1.15], r * .55, m, 16)
        g.tube([(s_ * .85, y, z), (s_ * .88, y, z)], .03, "tw_steel", 10)
    for x, z, r in ((.62, .42, .17), (.60, .10, .11)): frustum(g, [(0, r - .01), (.01, r), (.035, r), (.045, r - .01)], "tw_darksteel", 20, x, z); cyl(g, x, z, .045, .047, .03, "tw_steel", 10)
    for dx in (0, .30):                                                                       # two dumb-bells
        g.tube([(-.72 + dx, .09, .15), (-.72 + dx, .09, .45)], .014, "tw_steel", 8)
        for z in (.16, .44): g.tube([(-.72 + dx, .09, z - .03), (-.72 + dx, .09, z + .03)], .09, "tw_darksteel", 12)
    return g, [B(-.20, .20, 0, .51, -.95, .35), B(-1.05, 1.05, .8, 1.27, -.96, -.52), *[B(x - .05, x + .05, 0, 1.0, -.95, -.5) for x in (-.55, .55)]]


def spool():
    """wooden cable drum as a table, with what stayed on it"""
    g = Geo(); cyl(g, 0, 0, 0, .045, .52, "tw_ply", 24); cyl(g, 0, 0, .045, .60, .24, "tw_deck", 18); cyl(g, 0, 0, .60, .645, .52, "tw_ply", 24)
    for k in range(6): a = k * 1.047; g.tube([(.34 * math.cos(a), .645, .34 * math.sin(a)), (.34 * math.cos(a), .655, .34 * math.sin(a))], .016, "tw_steel", 6)
    for x, z, m in ((.15, .12, "tw_bottle"), (.22, -.02, "tw_bottle"), (-.25, .20, "tw_bottle")): frustum(g, [(.645, .030), (.65, .033), (.79, .033), (.83, .014), (.875, .013)], m, 10, x, z)
    g.box(-.30, .02, .645, .685, -.34, -.02, "tw_cardboard", ch=.004); frustum(g, [(.645, .05), (.67, .065), (.672, .055), (.655, .045)], "tw_grey", 12, .05, .32); return g, [[(.52 * math.cos(q), y, .52 * math.sin(q)) for q in np.arange(12) / 12 * 6.283 for y in (0, .645)]]


PIGEONS = ((0, 0, .3, 0), (.34, .16, 2.2, 1), (-.28, .30, -1.2, 0), (.18, -.34, 3.6, 1), (-.42, -.20, 1.2, 0))
def pigeons():
    """five city pigeons, pecking, walking, looking; every bird and its wings are own nodes, scripts/world/pigeons.gd lets them fly"""
    parts = []
    for i, (x, z, yaw, head) in enumerate(PIGEONS):
        g = Geo(); c, s_ = math.cos(yaw), math.sin(yaw); T = lambda a, b, d=0.0: (a * c - d * s_, b, a * s_ + d * c)
        g.tube([T(-.135, .095), T(-.09, .105), T(-.03, .115), T(.04, .120), T(.085, .135)], [.010, .034, .050, .048, .026], "tw_pigeon", 9); g.tube([T(-.10, .108), T(-.20, .092)], [.026, .020], "tw_darksteel", 6)
        for q in (-1, 1): g.tube([T(.045, .128, q * .030), T(-.03, .122, q * .041), T(-.12, .104, q * .026)], [.012, .024, .008], "tw_grey", 6); g.tube([T(-.05, .116, q * .050), T(-.07, .112, q * .046)], [.016, .014], "tw_darksteel", 5)
        H = [T(.075, .130), T(.10, .165), T(.112, .195), T(.125, .205), T(.14, .20)] if not head else [T(.075, .125), T(.115, .115), T(.145, .085), T(.155, .065), T(.158, .05)]
        g.tube(H, [.030, .020, .019, .019, .008], "tw_pigeonneck", 8); e = V3(*H[-1]); d = V3(*H[-1]) - V3(*H[-2]); d /= np.linalg.norm(d); g.tube([e, e + d * .018], [.005, .001], "tw_grey", 5)
        for q in (-.02, .02): g.tube([T(.0, .075, q), T(.005, .006, q)], .0035, "tw_red", 5); [g.tube([T(.005, .004, q), T(.03, .003, q + w)], .003, "tw_red", 4) for w in (-.012, 0, .012)]
        parts.append((f"bird_{i}", g, (x, 0, z)))
        for q, nm in ((-1, "l"), (1, "r")):
            w = Geo()
            for a, b, m in (([(.05, 0), (.06, .13), (-.07, .13), (-.07, 0)], 0, "tw_pigeon"), ([(.06, .13), (.02, .30), (-.06, .22), (-.07, .13)], 0, "tw_grey")): k = [T(u, 0, q * v) for u, v in a]; sheet2(w, k if q < 0 else k[::-1], m, .002)
            o = T(0, .135, q * .03); parts.append((f"wing_{i}_{nm}", w, (x + o[0], o[1], z + o[2])))
    return Geo(), [], parts


def shelter():
    """lean-to: tarpaulin over a timber frame, pallet floor, mattress, blanket, candle"""
    g = Geo(); d = "tw_deck"
    for x in (-1.45, 1.45): g.beam((x, 0, .85), (x, 2.05, .85), .07, .07, d, .006); g.beam((x, 0, -.85), (x, 1.35, -.85), .07, .07, d, .006); g.beam((x, 2.0, .92), (x, 1.3, -.92), .06, .09, d, .006)
    for y, z in ((2.02, .85), (1.32, -.85)): g.beam((-1.6, y, z), (1.6, y, z), .07, .07, d, .006)
    X, Z = np.linspace(-1.72, 1.72, 11), np.linspace(-1.05, 1.10, 7); h = lambda x, z: 1.40 + (z + .85) * .41 - .05 * math.sin((x + 1.72) / 3.44 * math.pi) * math.sin((z + 1.05) / 2.15 * math.pi) + .012 * math.sin(x * 7 + z * 3)
    def tarp(x, k):
        if k >= 5: z = Z[int(k) - 5]; return x, h(x, z), z
        t = 1 - k / 5; return x, h(x, -1.05) * (1 - t) + .02 * t, -1.05 - .03 * math.sin(t * 3.1) + .05 * t * math.sin(x * 9)
    drape(g, lambda x, k: tarp(x, k), X, range(0, 5 + len(Z)), "tw_tarp", .005)
    for i in range(3):                                                                        # two pallets wide
        g.box(-1.2, 1.2, 0, .10, -.68 + i * .56, -.60 + i * .56, d, ch=.005)
    for i in range(9): g.box(-1.2 + i * .27, -1.2 + i * .27 + .20, .10, .122, -.70, .54, d, ch=.003)
    cushion(g, -1.05, .85, .122, .30, -.66, .14, "tw_bedsheet", .07, puff=.01); cushion(g, -1.02, -.60, .29, .42, -.60, .08, "tw_darkcloth", .05); cushion(g, -.25, .88, .20, .345, -.70, .22, "tw_red_cloth", .05, puff=.015)
    cyl(g, 1.02, .36, .122, .20, .030, "tw_white", 10); cyl(g, 1.02, .36, .20, .215, .004, "tw_ember", 6); return g, [B(-1.2, 1.2, 0, .31, -.70, .54), *[B(x - .05, x + .05, 0, 2.0, .80, .90) for x in (-1.45, 1.45)], [(x, y, z) for x in (-1.7, 1.7) for y, z in ((1.28, -1.05), (1.36, -1.05), (2.16, 1.10), (2.24, 1.10))], B(-1.7, 1.7, 0, 1.32, -1.08, -.98)]


def tvs():
    """tower of dead tube televisions, painted"""
    g = Geo()
    def tv(w, h, d, x, y, z, a, face, body):
        M = np.array([[math.cos(a), 0, math.sin(a), x], [0, 1, 0, y], [-math.sin(a), 0, math.cos(a), z], [0, 0, 0, 1]], float); g.box(-w / 2, w / 2, 0, h, -d * .2, d / 2, body, ch=.015, M=M); g.box(-w * .32, w * .32, h * .12, h * .85, -d / 2, -d * .2, body, "xXyYz", .02, M=M); g.box(-w * .42, w * .24, h * .12, h * .88, d / 2, d / 2 + .012, face, "xXyYZ", .010, M=M)
        for i in range(2): c = M[:3, :3] @ V3(w * .36, h * (.75 - i * .2), d / 2) + M[:3, 3]; n = M[:3, :3] @ V3(0, 0, .02); g.tube([c, c + n], [.022, .018], "tw_steel", 10)
    tv(.78, .60, .55, 0, 0, 0, .10, "tw_screen", "tw_darksteel"); tv(.62, .50, .48, -.04, .601, .01, -.22, "tw_teal", "tw_deck"); tv(.50, .42, .40, .03, 1.102, 0, .30, "tw_screen", "tw_grey")
    for s_ in (-1, 1): g.tube([(.03, 1.522, 0), (.03 + s_ * .22, 1.90, -.05)], .004, "tw_steel", 5)
    return g, [B(-.40, .40, 0, .60, -.30, .32), B(-.38, .30, .60, 1.10, -.28, .30), B(-.26, .32, 1.10, 1.52, -.24, .26)]


def cables():
    """loose cable loops on the roof, 3 m"""
    g = Geo(); P = lambda f: [(x, .014, f(x)) for x in np.linspace(-1.5, 1.5, 26)]; g.tube(P(lambda x: .22 * math.sin(x * 2.1) + .06 * math.sin(x * 7)), .012, "tw_darksteel", 6); g.tube([(x, .036 if abs(z) < .3 else .014, z) for x, _, z in P(lambda x: -.20 * math.sin(x * 1.7 + .6) + .1)], .010, "tw_red", 6)
    a = np.linspace(0, 6 * math.pi, 50); g.tube([(1.55 + (.20 + .006 * t) * math.cos(t), .016 + t * .0035, .1 + (.20 + .006 * t) * math.sin(t)) for t in a], .012, "tw_darksteel", 6); return g, []


ALL = dict(sofa=sofa, boombox=boombox, drum=drum, grindbox=grindbox, quarter=quarter, fence=fence, sneakers=sneakers, cans=cans, goldcan=goldcan, skateboard=skateboard, skip=skip, mic=mic, amp=amp, drums=drums, coatchair=coatchair, cat=cat, plank=plank, hatch=ladderhatch, trash=trash, boxes=boxes, laundry=laundry, cart=cart, gym=gym, spool=spool, pigeons=pigeons, shelter=shelter, tvs=tvs, cables=cables)
if __name__ == "__main__":
    for n in sys.argv[1:] or ALL: r = ALL[n](); r[0].export("tw_" + n, r[1], r[2] if len(r) > 2 else ())
