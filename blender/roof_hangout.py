"""Hang-out props of the roof crew -> assets/models/roof/*.glb.  python3 roof_hangout.py [name ...]
Same axes and helpers as roof_props.py (front = -y = Godot +Z)."""
import sys; sys.path.insert(0, "/home/claude/game/blender")
from roof_props import *
B = {}
def prop(f): B[f.__name__[2:]] = f; return f
def hq(p, P, rect, mat="hang", **kw): return p.quad(P, rect, mat, **kw)
def huv(x, y): return (x / 2, 1 - y / 2)
def soft(p, c, size, r, mat, puff=.02, wr=.006, n=7, M=None, seed=0, sag=0., pipe_=None, uvf=None):
    """upholstered block: rounded corners (radius r), swollen faces, soft wrinkles. size = full extents; pipe_ = piping material"""
    h = np.array(size) / 2; c = np.array(c, float); rn = np.random.default_rng(seed); ph = rn.random((6, 4)) * 6.28; r = min(r, *(h * .98)); V, idx, F, U = [], {}, [], []; mu, mv = uvm(mat); o = rn.random(2)
    def ts(H): k = r / H; a = [-1, -1 + k * .35, -1 + k]; m = list(np.linspace(-1 + k, 1 - k, n)[1:-1]); return a + m + [-x for x in a[::-1]]
    def pt(d):
        q = d * h; inn = np.clip(q, -(h - r), h - r); e = q - inn; L = np.linalg.norm(e); nn = e / L if L > 1e-9 else np.zeros(3); P = inn + nn * r if L > 1e-9 else q.copy(); t = d
        f = (1 - t[0] ** 2) if abs(t[0]) < 1 else 0; g = (1 - t[1] ** 2) if abs(t[1]) < 1 else 0; k = (1 - t[2] ** 2) if abs(t[2]) < 1 else 0; a = int(np.argmax(np.abs(d))); b_ = [g * k, f * k, f * g][a] ** .6 if min([g * k, f * k, f * g][a], 1) > 0 else 0
        N_ = np.zeros(3); N_[a] = np.sign(d[a]); w = sum(math.sin(ph[i, 0] + P[(a + 1) % 3] * (17 + 7 * i) + P[(a + 2) % 3] * (11 - 5 * i) + ph[i, 1]) for i in range(4)) / 4; P = P + N_ * (b_ * puff + b_ * wr * w); 
        if a == 2 and d[2] > 0: P[2] -= sag * (f * g) ** .8
        return P
    for a in range(3):
        u_, v_ = (a + 1) % 3, (a + 2) % 3; tu, tv = ts(h[u_]), ts(h[v_])
        for sg in (-1, 1):
            g = {}
            for i, x in enumerate(tu):
                for j, y in enumerate(tv):
                    d = np.zeros(3); d[a] = sg; d[u_] = x; d[v_] = y; P = pt(d) if max(abs(x), abs(y)) < 1 else None
                    key = tuple(np.round(d * 1e4).astype(int)); 
                    if key not in idx: idx[key] = len(V); V.append(pt(d))
                    g[i, j] = idx[key]
            for i in range(len(tu) - 1):
                for j in range(len(tv) - 1):
                    f = [g[i, j], g[i + 1, j], g[i + 1, j + 1], g[i, j + 1]]; uv = [(tu[i], tv[j]), (tu[i + 1], tv[j]), (tu[i + 1], tv[j + 1]), (tu[i], tv[j + 1])]
                    if sg < 0: f, uv = f[::-1], uv[::-1]
                    F.append(tuple(f)); U.append([(q[0] * h[u_] / mu + o[0], q[1] * h[v_] / mv + o[1] + a * .31) for q in uv] if uvf is None else [uvf(a, sg, q[0], q[1]) for q in uv])
    Mw = T(*c) if M is None else M @ T(*c); p.add(V, F, mat, Mw, name="soft", uvs=U)
    if pipe_:                                                       # piping round the top or front edge
        a, sg = {'z': (2, 1), 'y': (1, -1)}[pipe_[0]]; u_, v_ = [q for q in range(3) if q != a]; k = .30 * r; hu, hv = h[u_] - k, h[v_] - k; rc = r * .9; P = []
        for cx, cy, a0 in ((hu - rc, hv - rc, 0), (-hu + rc, hv - rc, 90), (-hu + rc, -hv + rc, 180), (hu - rc, -hv + rc, 270)):
            for t in (0, 30, 60, 90): q = np.zeros(3); q[u_] = cx + rc * math.cos(math.radians(a0 + t)); q[v_] = cy + rc * math.sin(math.radians(a0 + t)); q[a] = sg * (h[a] - k); P.append(q)
        p.tube(P, .0055, pipe_[1], 6, True, Mw)
@prop
def p_sofa():
    """2.10 x 0.90 x 0.88 three-seater for two, sagging, one cushion taped"""
    p = RB("sofa", 11); f, d = "fabric_sofa", "fabric_dark"
    for x in (-.94, .94):
        for y in (-.36, .36): p.cyl(.024, .032, .11, "wood_dark", 10, T(x, y, 0))
    soft(p, (0, .01, .20), (1.72, .80, .18), .03, d, .0, .003, 3, seed=1); soft(p, (0, -.405, .205), (1.70, .06, .17), .025, f, .004, .004, 5, seed=2)
    for s, sg in ((-1, .030), (1, .018)): soft(p, (s * .405, -.075, .355), (.80, .70, .17), .05, f, .022, .010, 6, M=R('z', s * .8), seed=5 + s, sag=sg, pipe_=('z', d))
    for s in (-1, 1): soft(p, (0, 0, 0), (.79, .20, .48), .06, f, .030, .012, 6, M=T(s * .402, .285, .625) @ R('x', -11) @ R('z', s * 1.2), seed=9 + s, pipe_=('y', d))
    soft(p, (0, .395, .46), (1.74, .10, .70), .04, d, .004, .004, 4, seed=20)
    for s in (-1, 1): soft(p, (s * .950, -.01, .36), (.20, .86, .50), .075, f, .012, .008, 6, seed=14 + s); V, F, K = cyl_geo(.098, .098, .84, 20); p._round(V, F, K, f, T(s * .955, .415, .575) @ R('x', 90), "roll", [list(range(20)), list(range(20, 40))], 20); p.tube([(s * .955 + .096 * math.cos(a), -.427, .575 + .096 * math.sin(a)) for a in np.linspace(0, 2 * pi, 18)[:-1]], .0055, d, 6, True)
    soft(p, (0, 0, 0), (.44, .15, .42), .065, "fabric_pillow", .030, .010, 5, M=T(.60, .085, .625) @ R('z', -14) @ R('x', -20) @ R('y', 7), seed=31, pipe_=('y', "fabric_lace"))
    M = T(-.44, -.16, .4335) @ R('z', 24)                           # tape cross on the sagging cushion, laid on the cloth
    top = BVHTree.FromPolygons([Vector(v) for v in p.verts()], [tuple(q) for q in p.F])
    for a, L_ in ((0, .27), (78, .22)):
        m = M @ R('z', a); n_ = 8; q = []
        for i in range(n_ + 1):
            for sy in (-.024, .024): w = xform(m, [(-L_ / 2 + L_ * i / n_, sy, .25)])[0]; h = top.ray_cast(Vector(w), Vector((0, 0, -1))); q.append((w[0], w[1], h[0].z + .0016 + (.0008 if a else 0)))
        p.add(q, [(2 * i, 2 * i + 2, 2 * i + 3, 2 * i + 1) for i in range(n_)], "hang", None, name="sheet", ao=False, uvs=[[huv(.75 + L_ * (i + e) / n_, 1.80 + .05 * g) for e, g in ((0, 1), (1, 1), (1, 0), (0, 0))] for i in range(n_)])
    p.col((-1.05, -.44, 0), (1.05, .44, .44)); p.col((-.85, .18, .44), (.85, .45, .86)); [p.col((min(s * .85, s * 1.05), -.44, .44), (max(s * .85, s * 1.05), .44, .665)) for s in (-1, 1)]; return finish(p)
@prop
def p_boombox():
    p = RB("boombox", 4); w, h, z0 = .33, .30, .012; p.thin = .004
    for s in (-1, 1): p.c(s * .24, 0, 0, .06, .12, .014, "rubber", .003)
    p.box((-w, -.075, z0), (w, .080, z0 + h), "black", .014); p.box((-w + .006, -.083, z0 + .006), (w - .006, -.070, z0 + h - .006), "plastic_grey", .005)
    y = -.0835; hq(p, [(-w + .010, y, z0 + .010), (w - .010, y, z0 + .010), (w - .010, y, z0 + h - .010), (-w + .010, y, z0 + h - .010)], (1.012, .010, 1.988, .446), ao=False)
    for s in (-1, 1): p.ring([(.103, 0), (.112, 0), (.112, .004), (.107, .010), (.102, .007)], "stainless", 32, T(s * .205, y + .001, z0 + .1335) @ R('x', 90))
    p.box((-.096, y - .006, z0 + .115), (.096, y + .002, z0 + .1195), "stainless", 0); p.box((-.096, y - .006, z0 + .238 - .006), (.096, y + .002, z0 + .2425 - .006), "stainless", 0)
    for s in (-1, 1): p.box((s * .0945 - .0025, y - .006, z0 + .1195), (s * .0945 + .0025, y + .002, z0 + .2325), "stainless", 0)
    for i in range(6): a = -.0905 + i * .0315; p.box((a, y - .010, z0 + .082), (a + .027, y + .002, z0 + .100), "stainless" if i != 2 else "plastic_red", 0)
    for x in (-.29, -.25, .25, .29): p.cyl(.0135, .0125, .014, "stainless", 16, T(x, .0, z0 + h)); p.box((x - .001, -.0135, z0 + h + .012), (x + .001, -.006, z0 + h + .0155), "black", 0)
    zt = z0 + h; p.tube([(-.322, .01, zt - .06), (-.345, .01, zt - .03), (-.345, .01, zt + .025), (-.325, .01, zt + .052), (-.29, .01, zt + .060), (.29, .01, zt + .060), (.325, .01, zt + .052), (.345, .01, zt + .025), (.345, .01, zt - .03), (.322, .01, zt - .06)], .009, "stainless", 10); p.cyl(.0135, .0135, .30, "rubber", 12, T(-.15, .01, zt + .060) @ R('y', 90))
    p.cyl(.006, .006, .018, "stainless", 8, T(.30, .065, zt - .004)); a, b = np.array((.30, .065, zt + .010)), np.array((.52, .075, zt + .40)); k = (b - a) / 3
    for i, r_ in enumerate((.0034, .0026, .0018)): p.tube([a + k * i, a + k * (i + 1)], r_, "stainless", 6)
    p.cyl(.004, .004, .008, "stainless", 8, T(*b)); hq(p, [(.3302, -.045, .10), (.3302, .055, .10), (.3302, .055, .20), (.3302, -.045, .20)], (.72, 1.52, .94, 1.74), "hang", ao=False); hq(p, [(.14, .0803, .15), (-.10, .0803, .15), (-.10, .0803, .262), (.14, .0803, .262)], (.97, 1.53, 1.27, 1.67), "hang", ao=False)
    p.col((-.33, -.085, 0), (.33, .085, .375)); return finish(p, ground=False)
def drum_shell(p, side, hoop, n=36, top=True):
    R0 = .285; prof = [(0, .012), (R0 - .012, .012), (R0 - .006, 0), (R0 + .006, .002), (R0 + .008, .014), (R0, .026), (R0, .270), (R0 + .012, .285), (R0 + .012, .297), (R0, .312), (R0, .560), (R0 + .012, .575), (R0 + .012, .587), (R0, .602), (R0, .852), (R0 + .008, .864), (R0 + .006, .878), (R0 - .006, .880), (R0 - .010, .868)]
    prof += [(R0 - .012, .862), (0, .858)] if top else [(R0 - .010, .30), (0, .30)]
    p.lathe(prof, side, n)
@prop
def p_oil_drum():
    """200 l drum, closed"""
    p = RB("oil_drum", 7); drum_shell(p, "rust_blue", None)
    for x, r in ((.17, .034), (-.19, .020)): p.cyl(r, r * .96, .010, "galv_dark", 16, T(x, .03, .858)); p.c(x, .03, .866, r * .9, .010, .008, "galv_dark", .002, R('z', 30))
    n = 8; W_ = .40; R0 = .2864; P = []; U = []
    for i in range(n + 1): a = -pi / 2 + (i / n - .5) * W_ / R0; P += [(R0 * math.cos(a), R0 * math.sin(a), .335), (R0 * math.cos(a), R0 * math.sin(a), .530)]
    p.add(P, [(2 * i, 2 * i + 2, 2 * i + 3, 2 * i + 1) for i in range(n)], "hang", None, name="sheet", ao=False, uvs=[[huv(1.53 + .44 * (i + e) / n, 1.53 + .21 * g) for e, g in ((0, 1), (1, 1), (1, 0), (0, 0))] for i in range(n)])
    p.hull([(.294 * math.cos(a), .294 * math.sin(a), z) for a in np.arange(12) * pi / 6 for z in (0, .88)]); return finish(p)
@prop
def p_oil_drum_fire():
    """open drum with charred wood, used as a fire barrel; node-free, put a light / flames at y = 0.95"""
    p = RB("oil_drum_fire", 8); drum_shell(p, "burnt", None, top=False); r = random.Random(4)
    for k in range(9): a = k * 2.4; rr = .05 + .018 * k; b = a + 2.2 + r.random(); p.bar((rr * math.cos(a), rr * math.sin(a), .36 + .01 * k), (.20 * math.cos(b), .20 * math.sin(b), .70 + .035 * (k % 5)), .05 + .02 * r.random(), .035, "char" if k % 3 else "wood_dark", .006)
    for k in range(10):                                            # air holes: dark discs with a rusty burr
        a = k * pi / 5; m, _ = aim((.2845 * math.cos(a), .2845 * math.sin(a), .13 + .05 * (k % 2)), (.40 * math.cos(a), .40 * math.sin(a), .13 + .05 * (k % 2))); p.cyl(.017, .017, .0035, "glow_warm" if k % 4 == 1 else "dark", 10, m, ao=False); p.ring([(.016, .0), (.022, .0), (.019, .005)], "rusty", 10, m)
    p.hull([(.294 * math.cos(a), .294 * math.sin(a), z) for a in np.arange(12) * pi / 6 for z in (0, .88)]); return finish(p)
def can(p, M, i, cap=True):
    """spray can r .033 x h .20"""
    n = 20; r = .033; cap_ = ("plastic_red", "paint_blue", "paint_yellow", "black")[i]; p.lathe([(0, .004), (.029, .004), (.0325, 0), (.0342, .003), (.033, .007), (.033, .008)], "stainless", n, M)
    V = [(r * math.cos(2 * pi * k / n), r * math.sin(2 * pi * k / n), z) for z in (.006, .166) for k in range(n)]; p.add(V, [(k, (k + 1) % n, n + (k + 1) % n, n + k) for k in range(n)], "hang", M, name="sheet", uvs=[[huv(1.001 + .25 * i + .248 * (k + e) / n, .719 - .258 * g) for e, g in ((0, 0), (1, 0), (1, 1), (0, 1))] for k in range(n)])
    p.lathe([(0, .160), (.033, .164), (.0342, .168), (.0335, .171), (.0315, .172), (.024, .184), (.0155, .190), (.0150, .194), (.0, .194)], "stainless", n, M)
    if cap: p.lathe([(0, .170), (.0285, .170), (.0285, .174), (.0275, .205), (.0262, .208), (0, .208)], cap_, n, M)
    else: p.cyl(.0055, .0055, .014, cap_, 10, M @ T(0, 0, .192)); p.box((-.004, -.0066, .200), (.004, -.004, .204), "dark", 0, M=M)
@prop
def p_spray_cans():
    p = RB("spray_cans", 5); p.thin = .002
    for x, y, a, i, c in ((-.17, .03, 200, 0, True), (-.09, .07, 262, 1, False), (-.075, -.02, 320, 2, True), (.03, .05, 290, 3, True)): can(p, T(x, y, 0) @ R('z', a), i, c)
    can(p, T(.07, -.06, .0342) @ R('z', 24) @ R('y', 90) @ R('z', 200), 0, False); can(p, T(-.16, -.10, .0342) @ R('z', -14) @ R('y', 90) @ R('z', 160), 1, False)
    p.lathe([(0, 0), (.0285, 0), (.0275, .033), (.0262, .036), (0, .036)], "paint_blue", 20, T(.12, .075, 0)); p.lathe([(0, 0), (.0285, 0), (.0275, .033), (.0262, .036), (0, .036)], "plastic_red", 20, T(.24, -.09, .0285) @ R('y', 90) @ R('z', 30)); return finish(p)
@prop
def p_spray_can(): p = RB("spray_can", 6); p.thin = .002; can(p, np.eye(4) @ R('z', 210), 0, True); return finish(p)
def shoe(p, M, c, side):
    """canvas high-top, 0.30 m; heel at x = 0, toe +x, sole at z = 0. c = colour column, side = left/right"""
    L = .30; st_ = np.array([0, .012, .035, .07, .11, .15, .185, .215, .245, .27, .288, .297]); hw = np.array([.016, .030, .036, .036, .034, .037, .044, .048, .047, .040, .026, .010]); cy = side * np.interp(st_, [0, .1, .2, .3], [0, 0, .006, .002]); top = np.array([.060, .164, .168, .166, .156, .118, .084, .071, .066, .058, .046, .032]); n = 12
    ow = [(x, y + w * 1.07) for x, w, y in zip(st_, hw, cy)] + [(x, y - w * 1.07) for x, w, y in zip(st_[::-1], hw[::-1], cy[::-1])]; ow = [(x * 1.012 - .002, y) for x, y in ow]; V, F, K = prism_geo(ow, 0, .024); p.add(V, F, "sole", M, K, name="sole"); V, F, K = prism_geo([(x * 1.006, y * 1.03) for x, y in ow], .0085, .0125); p.add(V, F, "plastic_red" if c == 0 else "rubber", M, K, name="foxing")
    V = []; 
    for x, w, t, y in zip(st_, hw, top, cy):
        for k in range(n + 1):
            a = pi * k / n; cx, sx = math.cos(a), math.sin(a); e = .62 if x < .15 else .80; V.append((x + (.006 * (sx ** 2) if x < .01 else 0), y + w * math.copysign(abs(cx) ** e, cx) * (1 - .30 * sx ** 3 * (x < .13)), .020 + (t - .020) * sx ** e))
    m = n + 1; F = []; K = []
    for i in range(len(st_) - 1):
        for k in range(n): F.append((i * m + k, (i + 1) * m + k, (i + 1) * m + k + 1, i * m + k + 1)); K.append('toe' if st_[i] > .24 else 'side')
        F.append((i * m, i * m + n, (i + 1) * m + n, (i + 1) * m)); K.append('side')
    F += [tuple(range(m)), tuple((len(st_) - 1) * m + k for k in range(m))[::-1]]; K += ['side', 'toe']; v0 = np.array(V); vol = sum(np.dot(v0[f[0]], np.cross(v0[f[k]], v0[f[k + 1]])) for f in F for k in range(1, len(f) - 1))
    if vol < 0: F = [f[::-1] for f in F]
    uv = [[huv(1 + .5 * c + np.clip(V[i][0], .003, .297) * .5 / .30, 1.0 - np.clip(V[i][2], .003, .165) * .5 / .30) if kk == 'side' else (V[i][0], V[i][1] + V[i][2]) for i in f] for f, kk in zip(F, K)]; p.add(V, F, {'side': "hang", 'toe': "sole"}, M, K, name="upper", uvs=uv)
    p.lathe([(0, 0), (1, 0), (1, .0035), (.92, .005), (.90, .002), (0, .002)], "dark", 18, M @ T(.060, 0, .1625) @ R('y', 2) @ S(.046, .026, 1)); ring = [(.060 + .050 * math.cos(a), .028 * math.sin(a), .1655 + .004 * math.cos(a)) for a in np.linspace(0, 2 * pi, 17)[:-1]]; p.tube(ring, .0045, "fabric_lace", 6, True, M)
    for k in range(7): x = .118 + k * .0125; z = .151 - k * .0125; w = .019 + .0012 * k; p.tube([(x, -w, z - .004), (x + .004, -w * .5, z + .0065), (x + .004 * (-1) ** k, 0, z + .0095), (x + .004, w * .5, z + .0065), (x, w, z - .004)], .0026, "fabric_lace", 5, False, M)
@prop
def p_sneakers_cable():
    p = RB("sneakers_cable", 12); L = 6.0; sag = .28; z = lambda x: -sag * (1 - (2 * x / L) ** 2)
    p.tube([(x, 0, z(x)) for x in np.linspace(-L / 2, L / 2, 25)], .008, "rubber", 8)
    for s in (-1, 1): p.ring([(.008, -.02), (.02, -.02), (.02, .02), (.008, .02)], "galv", 12, T(s * (L / 2 - .01), 0, 0) @ R('y', 90)); p.tube([(s * L / 2, 0, 0), (s * (L / 2 + .04), 0, .004)], .006, "galv_dark", 6)
    for i, (x0, dz, a, side, tx) in enumerate(((.14, -.46, 24, 1, 14), (.20, -.58, -150, -1, -10))):
        zc = z(x0); M = T(x0, -.03 if i else .03, zc + dz) @ R('z', a) @ R('x', tx) @ R('y', 62) @ T(-.13, 0, -.155); shoe(p, M, 0, side); q = xform(M, [(.118, .017, .152), (.118, -.017, .152)])
        y1 = .017 if i == 0 else -.017
        for j, e in enumerate(q): kn = np.array((x0 - .03 + .03 * i, 0, zc + .010)); mid_ = (e + kn) / 2 + np.array((.012 * (-1) ** j, y1, -.01)); p.tube([e, e * .7 + mid_ * .3 + (0, 0, .01), mid_, mid_ * .3 + kn * .7 + (0, y1 * .5, 0), kn + (0, -y1 * .6, .002)], .0026, "fabric_lace", 5)
    zc = z(.15); p.tube([(.155 + .012 * math.sin(a * 2), .0135 * math.cos(a), zc + .0135 * math.sin(a)) for a in np.linspace(0, 4 * pi, 22)], .0028, "fabric_lace", 5)
    for s in (-1, 1): p.tube([(.155, 0, zc + .014), (.155 + s * .03, -.01, zc + .035), (.155 + s * .05, -.015, zc + .01), (.155 + s * .03, -.012, zc - .005), (.156, -.006, zc + .012)], .0024, "fabric_lace", 5); p.tube([(.155, 0, zc + .012), (.155 + s * .02, -.022, zc - .03), (.155 + s * .03, -.024, zc - .11 - .03 * s)], .0024, "fabric_lace", 5)
    return finish(p, ground=False)
def fence(name, kind):
    p = RB(name, 9); H, W_ = 2.0, 2.4; h = W_ / 2; r = .021; mesh = lambda x0, x1, z0, z1, y=0.: hq(p, [(x0, y, z0), (x1, y, z0), (x1, y, z1), (x0, y, z1)], None, "hang_cut")
    def sheet(pts):                                                # one mesh piece, uv from its own x/z so that the pattern runs on
        P = [(x, y, z) for x, z, y in pts]; p.add(P, [tuple(range(len(P)))], "hang_cut", None, ['sheet'], name="sheet", uvs=[[((x / 2) % 2, .5 + z / 2) for x, z, y in pts]])
    def grid(x0, x1, z0, z1, f=lambda x, z: 0., hole=None, axis='x'):
        nx, nz = max(1, round((x1 - x0) / 1.0)), max(1, round((z1 - z0) / 1.0)); xs = sorted({x0, x1, *[x for x in np.arange(math.ceil(x0), x1, 1.0) if x > x0 + .01]}); zs = sorted({z0, z1, *[z for z in np.arange(math.ceil(z0), z1, 1.0) if z > z0 + .01]})
        for a, b in zip(xs[:-1], xs[1:]):
            for c, d in zip(zs[:-1], zs[1:]):
                n = 4 if f(a + .5 * (b - a), c + .5 * (d - c)) != 0 or hole else 1; o = (math.floor(a + 1e-6), math.floor(c + 1e-6))
                for i in range(n):
                    for j in range(n):
                        xa, xb, za, zb = a + (b - a) * i / n, a + (b - a) * (i + 1) / n, c + (d - c) * j / n, c + (d - c) * (j + 1) / n
                        if hole and hole((xa + xb) / 2, (za + zb) / 2): continue
                        q = [(xa, za), (xb, za), (xb, zb), (xa, zb)]; P = [(x, f(x, z), z) if axis == 'x' else (f(x, z), x, z) for x, z in q]
                        e = .002; p.add(P, [(0, 1, 2, 3)], "hang_cut", None, ['sheet'], name="sheet", uvs=[[((min(max(x - o[0], e), 1 - e)) / 2, .5 + (min(max(z - o[1], e), 1 - e)) / 2) for x, z in q]])
    def post(x, y=0.): p.cyl(r * 1.15, r * 1.15, H + .03, "galv", 14, T(x, y, .0)); p.lathe([(r * 1.4, 0), (r * 1.4, .025), (r * .9, .045), (0, .052)], "galv_dark", 14, T(x, y, H + .02)); p.c(x, y, 0, .15, .15, .010, "galv", .002); [p.bolt((x + a * .055, y + b * .055, .010), (0, 0, 1), .009, .012) for a in (-1, 1) for b in (-1, 1)]
    def rail(a, b, rr=r): p.tube([a, b], rr, "galv", 12)
    def clamps(x, d, y=0.):
        for z in (.10, .98, H - .06): p.ring([(r * 1.16, -.014), (r * 1.34, -.014), (r * 1.34, .014), (r * 1.16, .014)], "galv_dark", 14, T(x, y, z)); p.bar((x + d * r * 1.2, y - .0, z), (x + d * (r * 1.2 + .03), y, z), .024, .010, "galv_dark", .002)
    if kind == 'panel':
        for s in (-1, 1): post(s * (h - .024)); clamps(s * (h - .024), -s)
        for z in (.10, H - .06): rail((-h + .03, 0, z), (h - .03, 0, z))
        grid(-h + .045, h - .045, .10, H - .05, lambda x, z: -.020 - .012 * math.sin(pi * (x + h) / W_) * math.sin(pi * z / H))
        for z in (.10, .72, 1.36, H - .06): p.tube([(-h + .03, -.019, z), (h - .03, -.019, z)], .0026, "galv_dark", 5) if 0 < z < H - .1 and z > .11 else None
        for z in (.10, H - .06):
            for x in np.linspace(-.95, .95, 6): p.ring([(r + .001, -.003), (r + .006, -.003), (r + .006, .003), (r + .001, .003)], "galv_dark", 10, T(x, 0, z) @ R('y', 90))
        p.col((-h, -.03, 0), (h, .03, H + .05))
    elif kind == 'hole':
        for s in (-1, 1): post(s * (h - .024)); clamps(s * (h - .024), -s)
        for z in (H - .06,): rail((-h + .03, 0, z), (h - .03, 0, z))
        ho = lambda x, z: -.45 < x < .55 and z < 1.15 - .25 * abs(x - .05) / .5; grid(-h + .045, h - .045, .05, H - .05, lambda x, z: -.02, ho)
        n = 5                                                       # cut mesh folded to the left
        for i in range(n):
            for j in range(4):
                g = lambda a, b: (-.45 - .62 * a * (1 - .1 * b), -.03 - .16 * math.sin(a * 2.6) * (1 - b * .55), .06 + 1.0 * b - .10 * a * b); P = [g(i / n, j / 4), g((i + 1) / n, j / 4), g((i + 1) / n, (j + 1) / 4), g(i / n, (j + 1) / 4)]; p.add(P, [(0, 1, 2, 3)], "hang_cut", None, ['sheet'], name="sheet", uvs=[[(.005 + .49 * (a * .9) , .505 + .49 * b) for a, b in ((i / n, j / 4), ((i + 1) / n, j / 4), ((i + 1) / n, (j + 1) / 4), (i / n, (j + 1) / 4))]])
        for s, a, b in ((-1, -h, -.45), (1, .55, h)): p.col((a, -.03, 0), (b, .03, H + .05))
        p.col((-.45, -.03, 1.12), (.55, .03, H + .05))
    else:                                                           # corner: post at the origin, legs 1.2 m to -X and +Z
        post(0); L = 1.2
        for z in (.10, H - .06): rail((-L, 0, z), (-.02, 0, z)); rail((0, -L, z), (0, -.02, z))
        clamps(0, -1); grid(-L, -.03, .10, H - .05, lambda x, z: -.02); grid(-L, -.03, .10, H - .05, lambda x, z: .02, axis='y'); p.col((-L, -.03, 0), (.03, .03, H + .05)); p.col((-.03, -L, 0), (.03, -.03, H + .05))
    return finish(p)
B["fence_panel"] = lambda: fence("fence_panel", 'panel'); B["fence_hole"] = lambda: fence("fence_hole", 'hole'); B["fence_corner"] = lambda: fence("fence_corner", 'corner')
@prop
def p_skate_rail():
    """square grind rail 3.0 m, top 0.45"""
    p = RB("skate_rail", 3); p.box((-1.5, -.03, .39), (1.5, .03, .45), "stainless", .006); 
    for a, b in ((-.46, .0), (.46, .0)): p.box((-1.48 if a < 0 else .0, -.0305, .392), (0 if a < 0 else 1.48, .0305, .438), "rusty", .004)
    for x in (-1.15, 1.15):
        p.box((x - .025, -.025, .012), (x + .025, .025, .392), "rusty", .005); p.box((x - .11, -.25, 0), (x + .11, .25, .012), "rusty", .003)
        for s in (-1, 1): p.bar((x, s * .20, .012), (x, s * .02, .20), .04, .012, "rusty", .003); p.bolt((x + .07, s * .2, .012), (0, 0, 1), .012, .010); p.bolt((x - .07, s * .2, .012), (0, 0, 1), .012, .010)
    for x in (-1.5, 1.5): p.box((x - .006, -.032, .388), (x + .006, .032, .452), "galv_dark", .003)
    p.col((-1.5, -.035, .36), (1.5, .035, .45)); [p.col((x - .10, -.12, 0), (x + .10, .12, .36)) for x in (-1.15, 1.15)]; return finish(p)
@prop
def p_skate_ledge():
    """grind box 2.4 x 0.6 x 0.42 with steel angle on both edges"""
    p = RB("skate_ledge", 2); L, W_, H = 1.2, .30, .42
    for x in (-1.12, -.56, 0, .56, 1.12): p.box((x - .03, -.28, .0), (x + .03, .28, .05), "wood_dark", .004)
    for s in (-1, 1): M = T(0, s * .284, 0) @ R('z', 0 if s < 0 else 180); [p.box((-L, -.016, .05 + k * .1235), (L, .004, .05 + k * .1235 + .1195), ("wood_warm", "wood", "wood_new")[(k + (s > 0)) % 3], .004, M=M) for k in range(3)]
    for s in (-1, 1): p.box((s * L - (.02 if s > 0 else 0), -.28, .05), (s * L + (.02 if s < 0 else 0), .28, H - .018), "wood", .004)
    p.box((-L - .004, -W_, H - .020), (L + .004, W_, H - .002), "masonite", .004)
    for s in (-1, 1):
        p.box((-L - .006, min(s * .250, s * .304), H - .004), (L + .006, max(s * .250, s * .304), H), "steel", 0); p.box((-L - .006, min(s * .300, s * .306), H - .055), (L + .006, max(s * .300, s * .306), H), "steel", 0)
        for x in np.linspace(-1.05, 1.05, 8): p.bolt((x, s * .306, H - .035), (0, s, 0), .007, .002); p.bolt((x + .08, s * .268, H), (0, 0, 1), .007, .0015)
    hq(p, [(.35, -.3022, .09), (.62, -.3022, .09), (.62, -.3022, .36), (.35, -.3022, .36)], (.72, 1.52, .94, 1.74), "hang_cut" if False else "hang", ao=False) if False else None
    p.col((-1.206, -.306, 0), (1.206, .306, H)); return finish(p)
@prop
def p_quarter_pipe():
    """2.4 m wide, 1.0 m high, radius 1.7; rises towards +y (Godot -Z), deck 0.5 m; origin = footprint centre"""
    p = RB("quarter_pipe", 3); Rr, H, W_ = 1.7, 1.0, 1.2; A = math.acos(1 - H / Rr); n = 14; run = Rr * math.sin(A); dk = .50; tot = run + dk; y0 = -tot / 2; cur = [(y0 + Rr * math.sin(A * i / n), Rr * (1 - math.cos(A * i / n)) + .012) for i in range(n + 1)]; yt = cur[-1][0]; ye = tot / 2
    V = []; U = []; F = []                                          # riding surface 9 mm masonite, three sheets
    for s_ in range(3):
        x0, x1 = -W_ + .8 * s_ + .0015, -W_ + .8 * (s_ + 1) - .0015; V = []
        for y, z in cur: V += [(x0, y, z), (x1, y, z)]
        nn = [(-math.sin(A * i / n), math.cos(A * i / n)) for i in range(n + 1)]; m = len(V); V += [(x0 if k == 0 else x1, cur[i][0] - nn[i][0] * .010, max(cur[i][1] - nn[i][1] * .010, .0005)) for i in range(n + 1) for k in (0, 1)]
        F = [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(n)] + [(m + 2 * i, m + 2 * i + 2, m + 2 * i + 3, m + 2 * i + 1) for i in range(n)] + [(2 * i, 2 * i + 2, m + 2 * i + 2, m + 2 * i) for i in range(n)] + [(2 * i + 1, m + 2 * i + 1, m + 2 * i + 3, 2 * i + 3) for i in range(n)] + [(0, m, m + 1, 1), (2 * n, 2 * n + 1, m + 2 * n + 1, m + 2 * n)]; arc = lambda i: Rr * A * (i % m // 2) / n; o = .37 * s_
        p.add(V, F, "masonite", None, name="skin", uvs=[[(V[i][0] + o, arc(i) + o) for i in f] for f in F])
        for i in range(1, n, 2):
            for x in (x0 + .03, (x0 + x1) / 2, x1 - .03): p.bolt((x, cur[i][0], cur[i][1]), (0, nn[i][0], nn[i][1]), .0055, .0012)
    for x in (-W_ + .009, -.4, .4, W_ - .009):                     # plywood sides / ribs
        pr = [(y, max(z - .011, .0)) for y, z in cur] + [(ye - .02, H - .006), (ye - .02, 0), (cur[0][0], 0)]; pr = [pr[0]] + [q for a, q in zip(pr, pr[1:]) if math.hypot(a[0] - q[0], a[1] - q[1]) > 1e-4]; pr = pr[:-1] if math.hypot(pr[0][0] - pr[-1][0], pr[0][1] - pr[-1][1]) < 1e-4 else pr; V, F, K = prism_geo(pr, x - .009, x + .009); p.add(V, F, "wood_warm", np.array([[0, 0, 1, 0], [1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 0, 1]], float), K, name="rib", grain=0)
    for k in range(4): a = yt + .005 + k * (ye - yt) / 4; p.box((-W_, a, H - .006), (W_, a + (ye - yt) / 4 - .005, H + .014), ("wood", "wood_new", "wood_warm")[k % 3], .003)
    for k in range(7): p.box((-W_ + .004, ye - .022, .01 + k * .141), (W_ - .004, ye - .002, .01 + k * .141 + .135), ("wood_warm", "wood", "wood_new", "wood")[k % 4], .003)
    p.cyl(.030, .030, 2 * W_ + .02, "steel", 16, T(-W_ - .01, yt - .004, H + .004) @ R('y', 90)); p.box((-W_, y0 - .22, 0), (W_, y0 + .05, .004), "steel", 0)
    for x in np.linspace(-1.1, 1.1, 7): p.bolt((x, y0 - .12, .004), (0, 0, 1), .008, .002)
    for i in range(0, n, 2): a, b = cur[i], cur[i + 2]; p.hull([(x, y, z) for x in (-W_, W_) for y, z in ((a[0], 0), (b[0], 0), (a[0], a[1]), (b[0], b[1]))])
    p.col((-W_, yt - .01, 0), (W_, ye, H + .014)); return finish(p)
@prop
def p_mattress():
    """old foam mattress 1.90 x 0.90 x 0.16 flat on the roof, one corner lifted; soft landing"""
    p = RB("mattress", 2); L, W_, H = 1.9, .9, .15; ht = lambda a, sg, u, v: huv(*{2: (1.02 + .94 * ((u + 1) % 1 if u < 1 else 1), 1.02 + .46 * (v * .5 + .5)), 1: (1.02 + .94 * (v * .5 + .5), 1.02 + .46 * .16 * (u * .5 + .5)), 0: (1.02 + .47 * (u * .5 + .5), 1.02 + .075 * (v * .5 + .5))}[a])
    nx, ny = 38, 18; r = random.Random(3); ph = [r.random() * 6 for _ in range(8)]; bt = [(-.95 + .19 + .38 * i, -.45 + .15 + .30 * j) for i in range(5) for j in range(3)]
    def top(x, y):
        e = min(L / 2 - abs(x), W_ / 2 - abs(y)); z = H + .012 * min(1, e / .12) + .008 * math.sin(3.1 * x + ph[0]) * math.sin(4.2 * y + ph[1]) - .020 * math.exp(-((x - .2) / .5) ** 2 - (y / .28) ** 2)
        for a, b in bt: d = math.hypot(x - a, y - b); z -= .020 * math.exp(-(d / .035) ** 2) + .010 * math.exp(-(d / .10) ** 2)
        k = min(1, max(0, e) / .045); return z - .040 * (1 - math.sqrt(1 - (1 - k) ** 2))
    lift = lambda x, y: .14 * max(0, (x - .50) / .45) ** 2 * max(0, (y + .20) / .65) ** 1.5; X_ = [-L / 2 + L * i / nx for i in range(nx + 1)]; Y_ = [-W_ / 2 + W_ * j / ny for j in range(ny + 1)]; X_[1] = X_[0] + .018; X_[-2] = X_[-1] - .018; Y_[1] = Y_[0] + .018; Y_[-2] = Y_[-1] - .018
    V = [(x, y, top(x, y) + lift(x, y)) for x in X_ for y in Y_]; m = ny + 1; F = [(i * m + j, (i + 1) * m + j, (i + 1) * m + j + 1, i * m + j + 1) for i in range(nx) for j in range(ny)]; U = []
    for f in F: c = sum(V[i][0] for i in f) / 4; s_ = 0 if c < 0 else 1; U.append([huv(1.02 + .94 * (abs((V[i][0]) / .95) if s_ else -V[i][0] / .95), 1.02 + .46 * ((V[i][1] + .45) / .9)) for i in f])
    rim = [(i, 0) for i in range(nx)] + [(nx, j) for j in range(ny)] + [(i, ny) for i in range(nx, 0, -1)] + [(0, j) for j in range(ny, 0, -1)]; nr = len(rim); t0 = [i * m + j for i, j in rim]; lev = []
    for o, z in ((.010, .115), (.014, .075), (.010, .034), (-.012, .004)):
        b0 = len(V); lev.append(b0)
        for i, j in rim: x, y = X_[i], Y_[j]; nx_ = np.array((x / (L / 2), y / (W_ / 2))); nx_ = np.where(np.abs(nx_) > .99, np.sign(nx_), 0); V.append((x + nx_[0] * o, y + nx_[1] * o + .003 * math.sin(9 * x + 20 * z), z + lift(x, y)))
    lev = [None] + lev; per = np.concatenate([[0], np.cumsum([math.hypot(X_[rim[(k + 1) % nr][0]] - X_[rim[k][0]], Y_[rim[(k + 1) % nr][1]] - Y_[rim[k][1]]) for k in range(nr)])]); zv = (.14, .115, .075, .034, .004)
    for a in range(4):
        for k in range(nr): k2 = (k + 1) % nr; g = (lambda l, q: t0[q] if l == 0 else lev[l] + q); F.append((g(a + 1, k), g(a + 1, k2), g(a, k2), g(a, k))); U.append([huv(1.01 + (per[k] % .9) + (per[k + 1] - per[k]) * e, 1.18 - zv[a + 1 - w] * 1.0) for e, w in ((0, 0), (1, 0), (1, 1), (0, 1))])
    F.append(tuple(lev[4] + k for k in range(nr))[::-1]); U.append([(.0, .0)] * nr); p.add(V, F, "hang", None, name="soft", uvs=U)
    for z, o in ((.128, .008), (.012, .004)): p.tube([(X_[i] + np.sign(X_[i]) * (abs(X_[i]) > .94) * o, Y_[j] + np.sign(Y_[j]) * (abs(Y_[j]) > .44) * o, z + lift(X_[i], Y_[j])) for i, j in rim[::1]], .006, "fabric_pillow", 6, True)
    for a, b in bt: p.lathe([(0, -.002), (.011, .0), (.009, .004), (0, .005)], "fabric_lace", 10, T(a, b, top(a, b) + .001 + lift(a, b)))
    p.col((-.95, -.45, 0), (.95, .45, .15)); return finish(p, sharp=70)
def tyre(p, M, seed=0):
    n = 40; prof = [(.205, -.085), (.215, -.100), (.255, -.109), (.290, -.106), (.315, -.092), (.326, -.078), (.330, -.040), (.331, 0), (.330, .040), (.326, .078), (.315, .092), (.290, .106), (.255, .109), (.215, .100), (.205, .085), (.212, .070), (.300, .066), (.316, 0), (.300, -.066), (.212, -.070)]
    V, F = ring_geo(prof, n); m = len(prof); uv = []; ro = random.Random(seed).random() * 6.28
    def sw(k, j): a = 2 * pi * k / n + ro; r = prof[j % m][0]; return huv(.35 + math.cos(a) * r, 1.60 - math.sin(a) * r)
    for k in range(n):
        for j in range(m):
            if 4 <= j < 10: z = [prof[4 + i][1] for i in range(7)]; L = [1.245 - .24 * i / 6 for i in range(7)]; uv.append([huv(min(.997, max(.003, (k + e) * 2 / n % 1 if not (e == 1 and (k + 1) * 2 % n == 0) else 1)), L[j - 4 + w]) for e, w in ((0, 0), (1, 0), (1, 1), (0, 1))])
            else: uv.append([sw(k, j), sw(k + 1, j), sw(k + 1, j + 1), sw(k, j + 1)])
    p.add(V, F, "hang", M, None, name="tyre", uvs=uv)
@prop
def p_tyre_stack():
    p = RB("tyre_stack", 6); r = random.Random(2); z = .111
    for k in range(4): tyre(p, T(r.uniform(-.03, .03), r.uniform(-.03, .03), z) @ R('z', r.uniform(0, 360)) @ R('x', r.uniform(-1, 1)), k); z += .214
    p.hull([(.335 * math.cos(a), .335 * math.sin(a), z_) for a in np.arange(12) * pi / 6 for z_ in (0, .85)]); return finish(p)
@prop
def p_tyre(): p = RB("tyre", 6); tyre(p, T(0, 0, .111), 2); p.hull([(.33 * math.cos(a), .33 * math.sin(a), z_) for a in np.arange(12) * pi / 6 for z_ in (0, .215)]); return finish(p)
def bottle(p, M, cap=True):
    p.lathe([(0, .006), (.022, .004), (.029, .0), (.0305, .006), (.0305, .125), (.029, .138), (.017, .170), (.0135, .190), (.013, .222), (.0145, .224), (.0145, .232), (.012, .234), (0, .234)], "bottle", 12, M)
    if cap: p.cyl(.0155, .0150, .008, "stainless", 12, M @ T(0, 0, .2285))
    p.cyl(.0308, .0308, .055, "paper", 12, M @ T(0, 0, .040), caps=False) if False else p.ring([(.0300, .040), (.0309, .040), (.0309, .098), (.0300, .098)], "paper", 12, M)
def crate_b(p, M, mat, full_, seed=0):
    """bottle crate .40 x .30 x .27, 20 bottles; grid of ribs, hand holes"""
    L, W_, H, t = .20, .15, .27, .008; p.thin = .0045; r = random.Random(seed); p.box((-L + .004, -W_ + .004, .0), (L - .004, W_ - .004, .010), mat, .002, M=M)
    for s in (-1, 1):
        y0, y1 = sorted((s * W_, s * (W_ - t))); x0, x1 = sorted((s * L, s * (L - t)))
        for z0, z1 in ((.004, .055), (.095, .165), (.235, H)): p.box((-L, y0, z0), (L, y1, z1), mat, .003, M=M); p.box((x0, -W_ + t, z0), (x1, W_ - t, z1), mat, .003, M=M)
        for x in (-.196, -.10, 0, .10, .196): p.box((x - .010 if abs(x) < .15 else (x - .004 if x < 0 else x - .016), y0 - (.0015 if s < 0 else -.0015), .004), (x + .010 if abs(x) < .15 else (x + .016 if x < 0 else x + .004), y1 - (.0015 if s < 0 else -.0015), H - .001), mat, .002, M=M)
        for y in (-.095, .095): p.box((x0 - (.0015 if s < 0 else -.0015), y - .012, .004), (x1 - (.0015 if s < 0 else -.0015), y + .012, H - .001), mat, .002, M=M)
        a, b = sorted((s * (L + .004), s * (L - t - .002))); p.box((a, -.055, .226), (b, .055, .240), mat, .004, M=M)
        a, b = sorted((s * (W_ + .004), s * (W_ - t - .002))); p.box((-L - .003, a, H - .012), (L + .003, b, H), mat, .003, M=M); a, b = sorted((s * (L + .004), s * (L - t - .002))); p.box((a, -W_ - .002, H - .012), (b, W_ + .002, H), mat, .003, M=M)
    for i in range(1, 5): x = -L + .08 * i; p.box((x - .0015, -W_ + t, .01), (x + .0015, W_ - t, .15), mat, 0, M=M)
    for j in range(1, 4): y = -W_ + .075 * j; p.box((-L + t, y - .0015, .01), (L - t, y + .0015, .1495), mat, 0, M=M)
    for i in range(5):
        for j in range(4):
            if r.random() < full_: bottle(p, M @ T(-.16 + .08 * i, -.1125 + .075 * j, .010) @ R('z', r.uniform(0, 90)), r.random() < .6)
    p.thin = .0135
@prop
def p_beer_crate(): p = RB("beer_crate", 3); crate_b(p, np.eye(4), "plastic_red", .55, 5); p.col((-.20, -.15, 0), (.20, .15, .27)); return finish(p)
@prop
def p_beer_crates():
    """three crates: two stacked, one beside it as a seat, loose bottles"""
    p = RB("beer_crates", 4); crate_b(p, T(-.21, .0, 0) @ R('z', 3), "plastic_green", .0, 1); crate_b(p, T(-.215, .005, .271) @ R('z', -5), "plastic_red", .5, 7); M = T(.28, -.04, 0) @ R('z', 82); crate_b(p, M @ T(0, 0, .27) @ R('x', 180), "plastic_green", 0, 1)
    for x, y, a in ((.02, -.24, 0), (.075, -.20, 40)): bottle(p, T(x, y, 0) @ R('z', a), False)
    bottle(p, T(-.16, -.27, .031) @ R('z', 12) @ R('y', 90), False); p.col((-.42, -.17, 0), (-.01, .17, .54)); p.col((.13, -.24, 0), (.43, .16, .27)); return finish(p)

if __name__ == "__main__":
    bpy.ops.wm.read_factory_settings(use_empty=True); names = sys.argv[1:] or list(B); st_ = TMP + "/stats.json"
    for n in names:
        try: r = B[n](); S_ = json.load(open(st_)) if os.path.exists(st_) else {}; S_[n] = r; json.dump(S_, open(st_, "w"), indent=1)
        except Exception as e:
            import traceback; traceback.print_exc(limit=-3); print("FAILED", n, e)
