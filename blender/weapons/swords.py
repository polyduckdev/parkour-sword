"""Five swords: high-poly relief -> baked low-poly glb.   python3 swords.py [names...] [--px 2048] [--fast] [--noexport]"""
import sys, json
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from swordkit import *
from mats import *
from scipy.interpolate import PchipInterpolator as Pc
OUT = '/home/claude/game/assets/models/weapons'

def seg(bp, n):
    """piecewise uniform samples with breakpoints bp and n[i] cells per piece"""
    return np.concatenate([np.linspace(bp[i], bp[i + 1], n[i], endpoint=False) for i in range(len(n))] + [[bp[-1]]])
def sym(h): return np.concatenate([h, 1 - h[::-1][1:]])
def box(deg=20): return [deg, 90 - deg, 90 + deg, 180 - deg, 180 + deg, 270 - deg, 270 + deg, 360 - deg]
def damp(t, n, k=.04): return sstep(0, k * n, t) * sstep(n, n - k * n, t)

def blade_disp(nick=.00035, wob=.00004, hamr=None, extra=None, double=True, nick_freq=30, seed=0):
    def d(P, eta, side, ya, yb):
        W = np.abs(yb - ya) + 1e-9; z = P[..., 2]; P = P.copy(); att = {}
        ea = eta * W; eb = (1 - eta) * W; de = np.minimum(ea, eb) if double else ea
        P0 = P.copy()
        for k, e, sg in ((0, ea, 1), (1, eb, -1)) if double else ((0, ea, 1),):       # edge nicks: outline moves inwards
            Zn = np.stack([z * nick_freq * 9, z * 0 + 5 * k + seed, z * 0], -1); big = np.stack([z * nick_freq, z * 0 + 3 * k + seed, z * 0 + 9], -1)
            nk = sstep(.35, .8, vnoise(Zn, seed)) * sstep(.05, .5, vnoise(big, seed + 3)) + .10 * (fbm(Zn * .6, 3, seed + 5) + 1) * .5
            P[..., 1] += sg * nk * nick * np.clip(1 - e / .0035, 0, 1) * np.clip(W / .012, 0, 1)
        sx = side * sstep(0, .0012, de) * sstep(0, .0012, eb)
        P[..., 0] += sx * wob * fbm(P0 * np.array([1, 90, 32]), 2, seed + 11)
        att['de'] = de * 1000
        if extra: extra(P, P0, eta, side, W, de, sx, att)
        return P, att
    return d

def ring_engrave(x, c, w): return np.exp(-((x - c) / w) ** 2)

# =================================================================== longsword
def longsword():
    Z0, Z1 = .100, .905
    def w(z):
        z = np.asarray(z, float); b = np.interp(z, [.10, .835], [.0255, .0140]); u = np.clip((z - .825) / (Z1 - .825), 0, 1); return b * (1 - u ** 1.75)
    T = lambda z: np.interp(z, [.10, .55, .84, Z1], [.0031, .0026, .0019, .0008])
    fr = lambda z: np.interp(z, [.10, .56], [.0088, .0060]); fd = lambda z: .00195 * sstep(.575, .47, z)
    def X(e, z):
        W = w(z); s = np.abs(2 * e - 1); y = s * W; x = T(z) * (1 - s * .93); x = x - fd(z) * np.sqrt(np.clip(1 - (y / fr(z)) ** 2, 0, 1)) ** .8
        return np.minimum(x, (1 - s) * W * math.tan(math.radians(21)))
    def r(z): return np.where(z < .575, fr(z) / np.maximum(w(z), 1e-4), .5) if z < .575 else .5
    le = lambda z: [0, .5 - r(z) / 2, .5, .5 + r(z) / 2, 1]
    def he(z):
        q = .5 - r(z) / 2; d = .010; ed = .00035 / max(2 * w(z), .002); ed = min(ed, .1)
        return sym(seg([0, ed, .07, q - d, q + d, .5], [4, 14, 22, 16, 30]))
    def mark(P, P0, eta, side, W, de, sx, att):
        z, y = P0[..., 2], P0[..., 1]; u, v = (z - .215) / .0062, y / .0062      # small inlaid mark: ring, cross, two dots
        rr = np.hypot(u, v); m = np.maximum(sstep(.16, .08, np.abs(rr - .92)), sstep(.15, .08, np.minimum(np.abs(u), np.abs(v))) * sstep(.85, .80, rr))
        for q in (-1, 1): m = np.maximum(m, sstep(.30, .22, np.hypot(u - q * 1.7, v))); m = np.maximum(m, sstep(.13, .07, np.abs(v)) * sstep(.55, .48, np.abs(u - q * 2.7)))
        P[..., 0] -= sx * m * .00016; att['inlay'] = m; att['cav'] = sstep(.0, 1, fd(z) / .00195 * np.clip(1 - (y / fr(z)) ** 2, 0, 1)) * .75 + .25 * sstep(.16, .10, z)
    st = material('steel', lambda: blend(attr('inlay'), blade_steel(), brass()))
    parts = [Blade('blade', Z0, Z1, lambda z: -w(z), w, X, st, [.100, .106, .22, .36, .47, .535, .575, .68, .78, .825, .855, .880, .895, Z1], le, he, 1700, splits=[.47], strip_h=250, disp=blade_disp(extra=mark, seed=2))]
    # cross guard, bars bend gently towards the blade
    g = lathe([(-.1005, 0, 0), (-.1005, .0040, .0052), (-.0975, .0058, .0078), (-.0915, .0058, .0078), (-.0870, .0044, .0054), (-.0180, .0062, .0060), (-.0110, .0092, .0078), (.0110, .0092, .0078), (.0180, .0062, .0060), (.0870, .0044, .0054), (.0915, .0058, .0078), (.0975, .0058, .0078), (.1005, .0040, .0052), (.1005, 0, 0)], p=5, axis='y')
    def gf(t, th): P = g(t, th).copy(); P[..., 2] += .1005 + .95 * P[..., 1] ** 2; return P
    gf.n = g.n
    def gd(P, N, t, th):
        y = P[..., 1]; h = hammer(P, .0052, 3); gr = sum(ring_engrave(np.abs(y), c, .00045) for c in (.0845, .0826, .0205, .0224))
        line = ring_engrave(np.abs(P[..., 2] - .1005 - .95 * y ** 2), .0, .0004) * sstep(.030, .034, np.abs(y)) * sstep(.080, .076, np.abs(y)) * (np.abs(N[..., 0]) > .5)
        k = np.minimum(gr + line, 1); return (h - .5) * .00022 * (1 - k) + .00012 * fbm(P * 400, 3) - .00055 * k, dict(cav=k)
    ir = material('iron', lambda: iron(base=(.25, .24, .23), r0=.38, rust=.4))
    parts.append(Part('guard', gf, ir, range(14), box(), 900, 120, gd, fit=1.0))
    # leather over cord
    gp = lathe([(-.0975, 0, 0), (-.0975, .0128, .0138), (-.055, .0136, .0148), (0, .0146, .0160), (.050, .0142, .0158), (.0945, .0146, .0162), (.0945, 0, 0)], p=2.25, smooth=True)
    def ld(P, N, t, th):
        z = P[..., 2]; ph = z / .0044 + th / TAU; f = np.abs((ph % 1) - .5) * 2; co = np.sqrt(np.clip(1 - f ** 2 * .98, 0, 1))
        ris = sum(np.clip(1 - ((z - c) / .0019) ** 2, 0, 1) ** .5 * a for c, a in ((-.0885, .0013), (-.0840, .0013), (-.0022, .0008), (.0022, .0008), (.0815, .0013), (.0860, .0013)))
        sm = ((th - 1.5 * math.pi + .05 * vnoise(np.stack([z * 90, z * 0, z * 0], -1))) + math.pi) % TAU - math.pi; lap = sstep(-.03, .0, sm) * sstep(.55, .05, sm)
        gap = ring_engrave(sm, -.02, .022); wr = fbm(P * np.array([300, 300, 900]), 3, 4)
        d = np.maximum(.00062 * co, ris) + .00032 * lap - .00055 * gap + .00013 * wr
        return d * damp(t, gp.n, .01), dict(cav=np.clip(gap + sstep(.35, .0, co) * .6 * (ris < .0002), 0, 1))
    parts.append(Part('grip', gp, material('leather', leather), [0, 1, 2, 3, 4, 5, 6], 16, 1300, 440, ld, fit=1.022, dens=1.1))
    # wheel pommel
    R = .0240; prof = [(0.0118, 0), (.0118, .0112), (.0078, .0148), (.0078, .0200), (.0050, R)]
    pm = lathe([(-h, r, r) for h, r in prof] + [(h, r, r) for h, r in prof[::-1]], axis='x', center=(0, 0, -.1190))
    def pd(P, N, t, th):
        y, z = P[..., 1], P[..., 2] + .1190; rr = np.hypot(y, z); a = np.arctan2(z, y); face = np.abs(N[..., 0]) > .5
        arm = np.abs(((a + math.pi / 4) % (math.pi / 2)) - math.pi / 4) * rr; cr = sstep(.0003, -.0003, arm - (.0008 + .0000 + rr * .22)) * sstep(.0092, .0088, rr) * sstep(.0012, .0016, rr) * face
        rim = (ring_engrave(rr, .0100, .00022) + ring_engrave(rr, .0174, .00035)) * face; k = np.clip(rim, 0, 1)
        dots = sstep(.00075, .00045, np.hypot(((a * 24 / TAU) % 1 - .5) * TAU * .0190 / 24, rr - .0190)) * face
        return -.00045 * cr - .00045 * k + .00045 * dots + (hammer(P, .006, 8) - .5) * .00015 + .00007 * fbm(P * 500, 3), dict(cav=k, inlay=cr)
    pi = material('pommel', lambda: blend(attr('inlay'), iron(base=(.25, .24, .23), r0=.36, rust=.35), brass()))
    parts.append(Part('pommel', pm, pi, range(10), 20, 420, 420, pd, fit=1.006, dens=.8))
    pb = lathe([(-.1470, 0, 0), (-.1470, .0030, .0034), (-.1455, .0046, .0050), (-.1415, .0046, .0050), (-.1415, 0, 0)])
    parts.append(Part('peen', pb, ir, range(5), 8, 60, 80, lambda P, N, t, th: (.00015 * fbm(P * 700, 3), {}), fit=1.03, dens=.8))
    return parts, Z1

# =================================================================== katana
def katana():
    Z0, Z1, YK = .140, .870, .836
    c = lambda z: .064 * np.clip((np.asarray(z, float) - .14) / .73, 0, 2) ** 2
    def W(z):
        z = np.asarray(z, float); b = np.interp(z, [.14, YK], [.0315, .0225]); u = np.clip((z - YK) / (Z1 - YK), 0, 1); return b * (1 - u ** 1.7)
    yB = lambda z: c(z) + .0152
    yA = lambda z: yB(z) - W(z)
    T = lambda z: np.interp(z, [.14, YK], [.0037, .0027]) * (np.maximum(W(z), 1e-6) / np.interp(z, [.14, YK], [.0315, .0225])) ** .7
    ER, EC = .695, .958
    def X(e, z):
        t = T(z); q = e / ER; a = t * (q + .16 * q * (1 - q)); b = np.interp(e, [ER, EC, 1], [1, .80, 0]) * t
        return np.where(e < ER, a, b)
    he = lambda z: seg([0, .012, .30, ER - .012, ER + .012, EC - .006, EC + .006, 1], [5, 30, 36, 12, 20, 6, 8])
    def ham(P, P0, eta, side, W_, de, sx, att):
        z = P0[..., 2]; k = np.stack([z * 0 + side * 4, z * 0, z], -1); sc = np.clip(W_ / .024, .0, 1)
        wav = 7.2 + 2.1 * vnoise(k * np.array([1, 1, 46]), 21) + 1.1 * np.abs(vnoise(k * np.array([1, 1, 130]), 22)) * 2 - .6
        att['ham'] = wav * sc - de * 1000; yk = ring_engrave(z + (eta - .4) * .0016, YK, .00022) * (eta < ER); P[..., 0] -= sx * yk * .00005
        att['kis'] = sstep(YK - .0002, YK + .0002, z + (eta - .4) * .0016) * (eta < ER); att['shi'] = sstep(ER - .004, ER + .004, eta); att['de'] = np.where(eta > .9, 30, att['de'])
    def steel():
        lon = noise(pos(900, 2600, 6), 1, 3, .6); hada = noise(pos(1, 1, .16), 420, 4, .62, 1.6); cl = noise(pos(), 20, 3); h = attr('ham'); wisp = noise(pos(1, 1, .35), 900, 4, .7) - .5
        hz = ss(-.9, .8, h + wisp * 2.4); nioi = ss(1.1, .0, M('ABSOLUTE', h + wisp * 2.2)) * ss(.30, .6, noise(pos(), 1500, 2) + .1); shi, kis = attr('shi'), attr('kis'); dirt = ss(.85, .4, occ(.005)); sc = scratches(3, seed=6, along=9, ang=.12)
        c = cmix(hz, cscale((.27, .28, .30), .74 + hada * .34 + cl * .1), (.70, .70, .69)); c = cmix(nioi * .8, c, (.84, .84, .835)); c = cmix(shi, c, cscale((.33, .34, .36), .9 + lon * .2)); c = cmix(kis * .45 * (1. - hz * .5), c, (.62, .62, .62)); c = cmix(dirt * .8, c, (.05, .04, .03)); c = cmix(sc * .3, c, (.7, .7, .7))
        r = .15 + hz * .22 + nioi * .10 - shi * .05 + kis * .07 + (hada - .5) * .12 * (1. - shi) + (lon - .5) * .08 + sc * .08 + dirt * .3
        return dict(c=c, r=r, m=1. - dirt * .5, h=(lon - .5) * 1.8e-6 + (hada - .5) * 3e-6 * (1. - shi) - sc * 3.5e-6)
    lz = [Z0, .146, .24, .34, .44, .54, .64, .74, YK, .848, .857, .8645, .868, Z1]
    parts = [Blade('blade', Z0, Z1, yA, yB, X, material('tamahagane', steel), lz, lambda z: [0, ER, EC, 1], he, 1700, splits=[.54], spine=2, strip_h=230, disp=blade_disp(.00006, .000012, extra=ham, double=False, seed=7))]
    # tsuba
    Zt = .1335; R = .0385; tb = lathe([(-.0021, 0, 0), (-.0026, .0362, .0368), (-.0016, R, .0392), (.0016, R, .0392), (.0026, .0362, .0368), (.0021, 0, 0)], center=(0, 0, Zt))
    def td(P, N, t, th):
        x, y = P[..., 0], P[..., 1]; s = np.sign(P[..., 2] - Zt); rr = np.hypot(x, y); face = sstep(.0361, .0355, rr); hm = hammer(P, .0030, 5); fl = fbm(P * 900, 3, 2)
        d = -.00075 * sstep(.0336, .0326, rr) * face                                            # sunk web, raised rim
        q = .0052; row = np.floor(y / (q * .5)); best = np.zeros_like(x); idx = np.full_like(x, -1e9)                # wave scales (seigaiha) in the lower field
        for k in (1, 0, -1):
            r_ = row - k; cx = (np.round(x / q - .5 * (r_ % 2)) + .5 * (r_ % 2)) * q; dd = np.hypot(x - cx, y - r_ * q * .5) / (q * .5); use = (dd <= 1.02) & (idx < -1e8); idx = np.where(use, dd, idx)
        wv = np.where(idx >= 0, np.maximum.reduce([ring_engrave(idx, a, .07) for a in (.95, .66, .37)]), 0); zone = sstep(-.003, -.005, y + .006 * np.sin(x * 130)) * sstep(.0318, .0310, rr) * sstep(.0215, .0225, np.hypot(x / .78, y))
        plug = 0
        for sx_ in (-1, 1):                                                                       # brass-filled side openings
            u, v = np.abs(x - sx_ * .0195), y - .0015; lobe = np.hypot(u / .0052, v / .0092); plug = np.maximum(plug, sstep(1.0, .95, lobe)); d = d + .0006 * sstep(.28, .16, np.abs(lobe - 1.16)) * face
        rs = np.random.RandomState(4); st = 0
        for i in range(9):
            a, b = rs.uniform(.3, 2.85), rs.uniform(.024, .031); st = np.maximum(st, sstep(1, .8, np.hypot(x - b * math.cos(a), y - b * math.sin(a)) / rs.uniform(.0006, .0013)))
        inl = np.maximum(plug, st) * face * 1.; k = wv * zone * face
        return d + face * (-.00045 * k) + st * face * .00025 + (hm - .5) * .00016 * (1 - inl) + .00007 * fl, dict(cav=k, inlay=inl)
    ts = material('tsuba', lambda: blend(attr('inlay'), iron(base=(.085, .075, .070), r0=.46, bright=(.30, .28, .26), wear=.7, rust=.6), brass(base=(.74, .52, .22))))
    parts.append(Part('tsuba', tb, ts, range(6), 28, 760, 620, td, fit=1.004, dens=.62))
    br = material('brass', brass)
    sp = lathe([(.1290, 0, 0), (.1290, .0150, .0205), (.1381, .0140, .0195), (.1381, 0, 0)])
    parts.append(Part('seppa', sp, br, range(4), 16, 130, 640, lambda P, N, t, th: (.00016 * np.sin(th * 90) * sstep(.5, .2, np.abs(N[..., 2])) + .00004 * fbm(P * 700, 2), {}), fit=1.01, dens=.55))
    hb = lathe([(.1370, 0, 0), (.1370, .0056, .0170), (.1600, .0049, .0166), (.1612, .0042, .0160), (.1612, 0, 0)], p=4.5, center=(0, -.0003, 0))
    def hd(P, N, t, th):
        u = (P[..., 2] * .8 + P[..., 1] * .6) / .00085; k = np.abs((u % 1) - .5) * 2; f = sstep(.5, .8, np.abs(N[..., 0])) * sstep(.1405, .1412, P[..., 2]) * sstep(.1585, .1578, P[..., 2]); return -.00016 * sstep(.45, .9, k) * f + .00005 * fbm(P * 500, 2), dict(cav=sstep(.45, .9, k) * f * .5)
    parts.append(Part('habaki', hb, br, range(5), box(17), 200, 260, hd, dens=1.1))
    # cord-wrapped grip
    A, Bb = .0118, .0146
    gp = lathe([(-.1260, 0, 0), (-.1260, A, Bb), (-.060, A * .985, Bb * .97), (0, A * .97, Bb * .95), (.060, A, Bb), (.1160, A * 1.06, Bb * 1.05), (.1160, 0, 0)], p=2.3, smooth=True)
    def kd(P, N, t, th):
        z = P[..., 2]; y = P[..., 1]; H = .046; sg = np.where(P[..., 0] >= 0, 1, -1); s = np.clip(np.arcsin(np.clip(y / Bb, -1, 1)) / math.pi, -.5, .5) * H   # unrolled distance from the centre of the flat
        pz = .0186; cs = pz / (2 * H); hw = pz * .262; best = np.full_like(z, -1.); along = np.zeros_like(z); across = np.zeros_like(z)
        # two-dome ray skin nodules
        f1, f2, rn = cells(P, .0021, 3); nod = np.sqrt(np.clip(1 - (f1 / .62) ** 2, 0, 1)); skin = .00050 * nod * (.65 + .5 * rn); hgt = skin.copy(); iscord = np.zeros_like(z)
        mid = np.exp(-(s / .0052) ** 2); zz = z + np.where(sg > 0, 0, pz / 2) + .0004 * vnoise(P * 130, 4)
        for fam in (1, -1):
            k = np.round((zz - fam * cs * s) / pz); q = zz - fam * cs * s - k * pz; w_ = hw * (1 - .30 * mid); u = q / w_; ins = np.abs(u) < 1
            top = ((k % 2 == 0) == (fam > 0)); pr = (1 - np.abs(u) ** 5) ** .5 * ins if False else np.where(ins, np.sqrt(np.clip(1 - np.abs(u) ** 4, 0, 1)), 0)
            L = s * fam + z * cs; br1 = np.abs(((L / .0011 + np.abs(u) * 1.7) % 1) - .5) * 2; weave = (1 - br1 ** 2) * .5 + .5
            lay = pr * (.00125 + mid * (.00105 * top + .0002)) + ins * (.00022 * weave - .00018 * ring_engrave(u, 0, .10) - .00018 * ring_engrave(np.abs(u), .5, .08))
            use = ins & (lay > hgt); hgt = np.where(use, lay, hgt); iscord = np.where(use, 1, iscord)
        # small gilt ornament under the wrap, one per side
        mk = np.zeros_like(z)
        for sd, zc in ((1, .0186 * 2.5), (-1, -.0186 * 2)):
            u, v = (z - zc - 0.0) / .0125, s / .0030; e = np.hypot(u, v * (1 + .5 * np.abs(u))); hgtm = .0016 * np.sqrt(np.clip(1 - e ** 2, 0, 1)) * (1 + .22 * np.cos(u * 16 + np.abs(v) * 3)); use = (sg == sd) & (e < 1) & (hgtm > hgt); hgt = np.where(use, hgtm, hgt); mk = np.where(use, 1, mk); iscord = np.where(use, 0, iscord)
        e = damp(t, gp.n, .012); return hgt * e, dict(cord=iscord, gilt=mk, cav=sstep(.45, .1, nod) * (1 - iscord) * (1 - mk))
    gm = material('tsuka', lambda: blend(attr('gilt'), blend(attr('cord'), rayskin(), cord()), brass(base=(.80, .56, .22))))
    parts.append(Part('grip', gp, gm, [0, 1, 2, 3, 4, 5, 6], 14, 1500, 620, kd, fit=1.0, dens=1.25))
    parts[-1].LP[1:-1] = parts[-1].LP[1:-1] + (parts[-1].LP[1:-1] - parts[-1].LP[1:-1].mean(1, keepdims=True)) * .085
    fm = material('fuchi', lambda: blend(attr('inlay'), iron(base=(.060, .055, .055), r0=.36, bright=(.26, .25, .24), rust=.25), brass(base=(.78, .55, .23))))
    def leaf(zc, n):
        def d(P, N, t, th):
            z = P[..., 2]; stem = zc + .0022 * np.sin(th * 3); l = ring_engrave(z, stem, .00035) * .6; m = sstep(.3, .7, l / .6)
            for i in range(n):
                a = TAU * (i + .5) / n; zz = zc + .0022 * math.sin(a * 3) + .0030 * (-1) ** i; da = ((th - a + math.pi) % TAU - math.pi) * .0165; u, v = da / .0034, (z - zz) / .0017
                e = np.hypot(u, v * (1 + .7 * np.abs(u))); m = np.maximum(m, sstep(1, .9, e)); l = np.maximum(l, np.sqrt(np.clip(1 - e * e, 0, 1)) * (1 - .55 * ring_engrave(v, 0, .18)))
            b = sstep(.35, .6, np.abs(N[..., 2])); return .00055 * l * (1 - b) + .00009 * (hammer(P, .0018, 2) - .5), dict(inlay=m * (1 - b), cav=sstep(.0, .5, l) * (1 - m))
        return d
    fu = lathe([(.1130, 0, 0), (.1130, .0150, .0178), (.1138, .0156, .0184), (.1290, .0152, .0180), (.1298, .0146, .0174), (.1298, 0, 0)], p=2.3)
    ka = lathe([(-.1350, 0, 0), (-.1350, .0090, .0118), (-.1328, .0133, .0162), (-.1290, .0147, .0176), (-.1200, .0150, .0180), (-.1190, .0144, .0172), (-.1190, 0, 0)], p=2.3)
    parts.append(Part('fuchi', fu, fm, [0, 1.5, 3.5, 5], 14, 260, 720, leaf(.1213, 11), fit=1.02, dens=1.0)); parts.append(Part('kashira', ka, fm, [0, 1, 2, 3, 4.5, 6], 14, 320, 640, leaf(-.1242, 9), fit=1.02, dens=.95))
    return parts, Z1

# =================================================================== falchion
def falchion():
    Z0, Z1 = .050, .817
    fa = Pc([.05, .25, .45, .60, .68, .74, .78, .805, Z1], [-.0210, -.0250, -.0335, -.0430, -.0430, -.0365, -.0265, -.0165, -.0085]); fb = Pc([.05, .30, .58, .61, .64, .70, .76, .80, Z1], [.0205, .0205, .0195, .0178, .0140, .0062, -.0012, -.0060, -.0085])
    yA, yB = lambda z: fa(z), lambda z: fb(z); W = lambda z: np.maximum(fb(z) - fa(z), 1e-6)
    T = lambda z: np.interp(z, [.05, .45, .68, .80, Z1], [.0031, .0023, .0017, .0011, .0004]); EB, C = .40, .975; F0, F1, F2 = .755, .835, .915
    fd = lambda z: .00135 * sstep(.555, .50, z) * sstep(.066, .078, z)
    def X(e, z):
        t = T(z); x = np.where(e < EB, t * (.06 + .84 * (e / EB) ** .95), np.interp(e, [EB, C, 1], [.90, 1.0, .0]) * t); x = x - fd(z) * np.sqrt(np.clip(1 - ((e - F1) / (F2 - F1)) ** 2, 0, 1)) ** .8
        return np.minimum(x, e * W(z) * math.tan(math.radians(20)))
    he = lambda z: seg([0, .012, .05, EB - .012, EB + .012, F0 - .01, F0 + .01, F2 - .01, F2 + .01, C - .004, C + .004, 1], [5, 10, 34, 14, 24, 8, 22, 8, 6, 5, 6])
    def ex(P, P0, eta, side, W_, de, sx, att):
        hm = hammer(P0 * np.array([1, 1, .8]), .012, 12); fl = sstep(EB - .01, EB + .03, eta); n = fbm(P0 * 260, 4, 3); P[..., 0] += sx * fl * ((hm - .6) * .00022 + n * .00006)
        z = P0[..., 2]; gl = EB * (1 + .10 * vnoise(np.stack([z * 28, side, z * 0], -1), 4) + .03 * vnoise(np.stack([z * 160, side, z * 0], -1), 5)); att['sca'] = sstep(-.018, .03, eta - gl); att['cav'] = (fd(z) > 2e-4) * np.clip(1 - ((eta - F1) / (F2 - F1)) ** 2, 0, 1) * .8; att['de'] = np.where(eta > .9, 30, att['de'])
    def steel():
        A = blade_steel(r0=.27, stain=.9, scr=1.2, grain=1.4); n = noise(pos(), 300, 5, .65); cl = noise(pos(1, 1, .5), 26, 5, .6); w = ss(.52, .66, cl) * ss(.38, .6, n); dirt = ss(.85, .4, occ(.005)); ed = ss(.95, .7, occ(.0012, inside=True)); cv = attr('cav')
        c = cmix(cl, (.045, .042, .042), (.15, .135, .125)); c = cmix(ss(.6, .75, noise(pos(), 60, 5, .65)) * .45, c, (.15, .07, .035)); c = cmix(ss(.42, .55, noise(pos(1, 1, .4), 12, 3)) * .25, c, (.075, .09, .125)); c = cmix(sat(w * .45 + ed * .8), c, (.40, .39, .38)); c = cmix(sat(dirt + cv * .4) * .7, c, (.03, .022, .016))
        pit = ss(.38, .1, voro(pos(), 480)) * ss(.45, .6, cl); B = dict(c=c, r=.50 + (n - .5) * .3 - w * .14 - ed * .1 + dirt * .2, m=.9 - dirt * .5, h=(n - .5) * 5e-5 - pit * 1.3e-4); return blend(attr('sca') * (.9 - w * .2), A, B)
    lz = [Z0, .056, .20, .33, .45, .535, .60, .64, .68, .72, .755, .782, .800, .811, Z1]
    parts = [Blade('blade', Z0, Z1, yA, yB, X, material('forged', steel), lz, lambda z: [0, EB, F0, F1, F2, C, 1], he, 1600, splits=[.45], spine=5, strip_h=300, disp=blade_disp(.0006, .00005, extra=ex, double=False, nick_freq=24, seed=5))]
    ir = material('iron', lambda: iron(base=(.13, .12, .115), r0=.45, rust=.7))
    def pf(t):
        a = np.abs(t - .5) * 2; return np.interp(a, [0, .10, .18, .72, .86, .95, .985, 1, 1], [.0092, .0092, .0062, .0046, .0060, .0074, .0060, .0040, 0]), np.interp(a, [0, .10, .18, .72, .86, .95, .985, 1, 1], [.0078, .0078, .0058, .0046, .0060, .0076, .0062, .0042, 0])
    gs = sweep([(0, -.083, .026), (0, -.050, .050), (0, -.012, .0585), (0, .012, .0600), (0, .050, .0685), (0, .083, .0930)], pf, p=3.2)
    def gd(P, N, t, th):
        a = np.abs(t - .5) * 2; k = np.clip(sum(ring_engrave(a, c, .006) for c in (.20, .225, .80, .825)), 0, 1); tw = np.abs((((a - .25) * 11 + th / math.pi) % 1) - .5) * 2; zone = sstep(.25, .28, a) * sstep(.77, .74, a)
        return -.0007 * k + zone * .0007 * (1 - tw ** 3) - zone * .0003 + (hammer(P, .005, 3) - .5) * .0002 + .00013 * fbm(P * 420, 3), dict(cav=np.clip(k + zone * sstep(.75, 1, tw), 0, 1))
    parts.append(Part('guard', gs, ir, [0, .008, .025, .07, .14, .27, .41, .45, .55, .59, .73, .86, .93, .975, .992, 1], box(24), 900, 170, gd, dens=.95))
    gp = lathe([(-.0600, 0, 0), (-.0600, .0130, .0162), (-.040, .0130, .0165), (-.010, .0140, .0166), (.020, .0132, .0156), (.0530, .0128, .0165), (.0530, 0, 0)], p=3.0, smooth=True)
    def wd(P, N, t, th):
        x, y, z = P[..., 0], P[..., 1], P[..., 2]; tang = sstep(.0030, .0028, np.abs(x)); gap = ring_engrave(np.abs(x), .0031, .00025); d = -.00015 * tang - .0006 * gap; rv = np.zeros_like(x); cv = gap.copy()
        for zc in (-.041, -.004, .034):
            r_ = np.hypot(y, z - zc); on = np.abs(x) > .006; m = sstep(.0040, .0038, r_) * on; rv = np.maximum(rv, m); d = d + m * (.00085 * np.sqrt(np.clip(1 - (r_ / .0046) ** 2, 0, 1))) - .0005 * ring_engrave(r_, .0043, .0003) * on; cv = np.maximum(cv, ring_engrave(r_, .0043, .0003) * on)
        for c in (-.0545, -.0515, .0455, .0485): k = ring_engrave(z, c, .0004) * (1 - tang); d = d - .0006 * k; cv = np.maximum(cv, k)
        dent = sstep(.45, .8, vnoise(P * 170, 9)); return d - .00025 * dent * (1 - rv) * (1 - tang) + .00006 * fbm(P * np.array([900, 900, 60]), 3, 2), dict(tang=tang, rv=rv, cav=np.clip(cv + dent * .25, 0, 1))
    wm = material('scales', lambda: blend(attr('rv'), blend(attr('tang'), wood(), iron(base=(.25, .24, .23), r0=.4)), brass()))
    parts.append(Part('grip', gp, wm, [0, 1, 2, 3, 4, 5, 6], [0, 30, 62, 90, 118, 150, 180, 210, 242, 270, 298, 330], 900, 640, wd, fit=1.01, dens=1.15))
    def qf(t): return np.interp(t, [0, 0, .06, .40, .70, .92, 1, 1], [0, .0132, .0146, .0150, .0125, .0080, .0045, 0]), np.interp(t, [0, 0, .06, .40, .70, .92, 1, 1], [0, .0165, .0182, .0185, .0160, .0100, .0058, 0])
    ps = sweep([(0, 0, -.0580), (0, -.0010, -.0740), (0, -.0085, -.0900), (0, -.0190, -.1005)], qf, p=2.8)
    def pd(P, N, t, th):
        k = np.clip(sum(ring_engrave(t, c, .008) for c in (.12, .16, .84)), 0, 1); fl = np.abs(((th / TAU * 10) % 1) - .5) * 2; zone = sstep(.24, .30, t) * sstep(.80, .70, t); gr = sstep(.72, 1, fl) * zone
        return -.0007 * k - .0009 * gr + (hammer(P, .005, 6) - .5) * .00022 + .00013 * fbm(P * 420, 3), dict(cav=np.clip(k + gr, 0, 1))
    parts.append(Part('pommel', ps, ir, [0, .003, .08, .30, .52, .72, .90, .992, 1], 12, 420, 420, pd, fit=1.02, dens=.95))
    return parts, Z1

# =================================================================== rapier
def rapier():
    Z0, Z1 = .050, 1.000
    def w(z): z = np.asarray(z, float); b = np.interp(z, [.05, .104, .112, .93], [.0078, .0078, .0100, .0046]); u = np.clip((z - .945) / (Z1 - .945), 0, 1); return b * (1 - u ** 1.5)
    T = lambda z: np.interp(z, [.05, .30, .93, Z1], [.0036, .0031, .0021, .0008]); fd = lambda z: .0015 * sstep(.33, .26, z) * sstep(.110, .118, z)
    def X(e, z):
        s = np.abs(2 * e - 1); ric = sstep(.110, .102, z); x = T(z) * ((1 - s * .90) * (1 - ric) + ric * np.where(s < .84, 1, 1 - (s - .84) / .16 * .55)); x = x - fd(z) * np.sqrt(np.clip(1 - (s / .34) ** 2, 0, 1)) ** .8
        return np.minimum(x, (1 - s) * w(z) * (math.tan(math.radians(24)) * (1 - ric) + ric * 9) + ric * .0)
    he = lambda z: sym(seg([0, .015, .08, .32, .35, .5], [5, 10, 18, 8, 16]))
    def ex(P, P0, eta, side, W_, de, sx, att):
        z, y = P0[..., 2], P0[..., 1]; u = (z - .150) / .0042; m = 0                                # row of engraved lozenges in the fuller
        for i in range(7): a = np.abs(u - 2.3 * i) + np.abs(y) / .0020; m = np.maximum(m, sstep(1.0, .85, a) * sstep(.45, .6, a)); m = np.maximum(m, sstep(.28, .2, np.hypot(u - 2.3 * i - 1.15, y / .0042)))
        P[..., 0] -= sx * m * .00018; att['cav'] = np.clip(m + .6 * (fd(z) > 2e-4) * sstep(.34, .2, np.abs(2 * eta - 1)), 0, 1)
    parts = [Blade('blade', Z0, Z1, lambda z: -w(z), w, X, material('steel', lambda: blade_steel(r0=.22, stain=.8, scr=.8)), [Z0, .056, .103, .112, .20, .27, .33, .50, .70, .88, .945, .972, .989, Z1], lambda z: [0, .33, .5, .67, 1], he, 2200, splits=[.33, .70], strip_h=150, disp=blade_disp(.0002, .00003, extra=ex, seed=9))]
    ir = material('hiltsteel', lambda: iron(base=(.27, .255, .24), r0=.33, bright=(.60, .59, .57), rust=.45))
    def bar(nm, pts, r0, rings, n=6, swell=1.35, knobs=(), up=(1, 0, 0), ends=(1, 1), dens=.8):
        def pr(t):
            b = r0 * (.80 + (swell - .80) * np.sin(math.pi * np.clip(t, 0, 1)) ** 2)
            for c, a, wd in knobs: b = b + r0 * a * np.exp(-((t - c) / wd) ** 2)
            cap = np.sqrt(np.clip(1 - (1 - np.minimum(np.minimum(t / .018, (1 - t) / .018), 1)) ** 2, 0, 1)); return b * cap, b * cap * .88
        f = sweep(pts, pr, p=2.2, up=up)
        def d(P, N, t, th):
            k = 0
            for c, a, wd in knobs: k = np.maximum(k, np.maximum(ring_engrave(np.abs(t - c), wd * 1.35, wd * .22), .8 * ring_engrave(t, c, wd * .16)))
            q = np.cos(th) ; line = ring_engrave(np.abs(np.sin(th)), .0, .10) * sstep(.10, .14, t) * sstep(.90, .86, t) * (1 - sstep(.0, .25, sum(np.exp(-((t - c) / (wd * 1.7)) ** 2) for c, a, wd in knobs) if knobs else t * 0)); k = np.clip(k + .0 + line * .8, 0, 1)
            return -.00042 * k + .00006 * fbm(P * 500, 3), dict(cav=k)
        cp = np.array(pts, float); L = np.linalg.norm(np.diff(cp, axis=0), axis=1).sum(); return Part(nm, f, ir, [0, .006] + list(rings) + [.994, 1], n, max(160, int(L * 5200)), 96, d, fit=1.06, dens=dens)
    # quillons (straight, along Y), knuckle bow on the -Y side, swept rings mostly on +X (outer side of the hand)
    parts += [
        bar('quillons', [(0, -.098, .0485), (0, -.050, .0530), (0, 0, .0540), (0, .050, .0550), (0, .098, .0595)], .0036, [.035, .065, .12, .30, .44, .56, .70, .88, .935, .965], n=8, swell=1.45, knobs=[(.045, 1.15, .024), (.955, 1.15, .024), (.5, .85, .05)], dens=.9),
        bar('bow', [(0, -.012, .0540), (.001, -.040, .0480), (.002, -.0600, .0220), (.002, -.0610, -.0150), (.001, -.0470, -.0500), (0, -.0200, -.0690), (0, -.0060, -.0730)], .0031, [.08, .16, .24, .32, .40, .455, .5, .545, .61, .70, .79, .88], knobs=[(.5, .75, .03)]),
        bar('armA', [(0, -.0100, .0540), (0, -.0235, .0680), (0, -.0230, .0900), (0, -.0070, .1010)], .0027, [.18, .32, .46, .60, .75, .88]),
        bar('armB', [(0, .0100, .0540), (0, .0235, .0680), (0, .0230, .0900), (0, .0070, .1010)], .0027, [.18, .32, .46, .60, .75, .88]),
        bar('ringlow', [(0, -.0340, .0520), (.0270, -.0330, .0530), (.0500, 0, .0560), (.0270, .0330, .0550), (0, .0340, .0540)], .0030, [.10, .20, .30, .39, .455, .5, .545, .61, .70, .80, .90], up=(0, 0, 1), knobs=[(.5, .8, .035)]),
        bar('ringtop', [(0, -.0232, .0820), (.0200, -.0240, .0860), (.0370, 0, .0900), (.0200, .0240, .0860), (0, .0232, .0820)], .0026, [.12, .22, .32, .44, .5, .56, .68, .78, .88], up=(0, 0, 1), knobs=[(.5, .7, .04)]),
        bar('sweepA', [(.002, -.0600, .0200), (.0250, -.0520, .0330), (.0440, -.0270, .0500), (.0420, -.0060, .0720), (.0240, .0200, .0858)], .0026, [.14, .28, .42, .56, .70, .85]),
        bar('sweepB', [(.0480, .0060, .0560), (.0480, .0070, .0700), (.0365, .0030, .0898)], .0023, [.25, .5, .75]),
        bar('inner', [(.002, -.0600, .0240), (-.0200, -.0460, .0400), (-.0290, -.0160, .0620), (-.0200, .0080, .0800), (0, .0232, .0850)], .0025, [.15, .30, .45, .6, .75, .88])]
    blk = lathe([(.0440, 0, 0), (.0440, .0085, .0120), (.0470, .0100, .0140), (.0600, .0092, .0130), (.0640, .0065, .0105), (.0640, 0, 0)], p=3.5)
    def bd(P, N, t, th): k = ring_engrave(P[..., 2], .0485, .0004) + ring_engrave(P[..., 2], .0590, .0004); return -.0005 * k + .00008 * fbm(P * 450, 3), dict(cav=np.clip(k, 0, 1))
    parts.append(Part('block', blk, ir, [0, 1, 2, 3, 4, 5], box(22), 200, 160, bd, dens=.8))
    gp = lathe([(-.0480, 0, 0), (-.0480, .0112, .0122), (-.015, .0140, .0152), (.012, .0142, .0155), (.0455, .0118, .0135), (.0455, 0, 0)], p=2.4, smooth=True)
    def wr(P, N, t, th):
        z = P[..., 2]; ph = z / .00225 + th / TAU * 1.; k = np.floor(ph); f = ph - k; big = f < .62; u = np.where(big, (f / .62 - .5) * 2, ((f - .62) / .38 - .5) * 2); r_ = np.where(big, .00070, .00043); b = np.sqrt(np.clip(1 - u * u, 0, 1)); L = th * .0145; tw = np.abs(((L / .0011 + u * .55) % 1) - .5) * 2
        h = r_ * b * (1 - .42 * sstep(.55, 1, tw) * big) ; kn = np.zeros_like(z)
        for c in (-.0440, .0415):                                   # braided (turk's head) knots
            v = (z - c) / .0036; on = np.abs(v) < 1; a = th * 7; s1 = np.cos(a + v * 2.4); s2 = np.cos(a - v * 2.4); over = np.cos(a) * np.cos(v * 2.4) > 0
            hh = np.maximum(np.where(over, 1, .72) * np.clip(s1, 0, 1) ** .5, np.where(over, .72, 1) * np.clip(s2, 0, 1) ** .5); kh = (.0004 + .0011 * hh) * np.sqrt(np.clip(1 - v ** 4, 0, 1)); h = np.where(on, kh, h); kn = np.where(on, 1, kn)
        return h * damp(t, gp.n, .01), dict(alt=np.where(big, 0, 1) * (1 - kn), cav=sstep(.35, .05, np.where(kn > 0, h / .0015, b)) )
    gm = material('wire', lambda: blend(attr('alt'), iron(base=(.50, .49, .47), r0=.30, bright=(.72, .71, .69), rust=.15), brass(r0=.28)))
    parts.append(Part('grip', gp, gm, [0, 1, 1.5, 2, 3, 3.5, 4, 5], 16, 1150, 620, wr, fit=1.045, dens=1.45))
    po = lathe([(-.1040, 0, 0), (-.1040, .0032, .0032), (-.1015, .0048, .0048), (-.0990, .0046, .0046), (-.0940, .0115, .0115), (-.0830, .0162, .0162), (-.0710, .0155, .0155), (-.0600, .0100, .0100), (-.0540, .0078, .0078), (-.0515, .0108, .0108), (-.0470, .0108, .0108), (-.0470, 0, 0)], smooth=False)
    po2 = lathe([(-.1040, 0, 0), (-.1040, .0032, .0032), (-.1015, .0048, .0048), (-.0990, .0046, .0046), (-.0940, .0115, .0115), (-.0830, .0162, .0162), (-.0710, .0155, .0155), (-.0600, .0100, .0100), (-.0540, .0078, .0078), (-.0515, .0108, .0108), (-.0470, .0108, .0108), (-.0470, 0, 0)], smooth=True)
    def pd(P, N, t, th):
        z = P[..., 2]; zone = sstep(-.0965, -.0935, z) * sstep(-.0585, -.062, z); f = np.abs((((th / TAU) * 9 + (z + .08) * 22) % 1) - .5) * 2; gr = np.clip(1 - ((f - 1) / .55) ** 2, 0, 1) * (f > .45); k = ring_engrave(z, -.0985, .0005) + ring_engrave(z, -.0492, .0005)
        return -.0015 * gr * zone - .0005 * k + .00006 * fbm(P * 500, 3), dict(cav=np.clip(gr ** 3 * zone + k, 0, 1))
    parts.append(Part('pommel', po2, ir, [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11], 12, 420, 480, pd, fit=1.015, dens=.95))
    return parts, Z1

# =================================================================== gladius
def gladius():
    Z0, Z1 = .068, .597
    fw = Pc([.05, .07, .18, .30, .42, .465, .50, .55, Z1], [.0275, .0275, .0255, .0243, .0258, .0258, .0222, .0125, 0]); w = lambda z: np.maximum(fw(z), 0)
    T = lambda z: np.interp(z, [.07, .46, .56, Z1], [.0036, .0030, .0024, .0006])
    def X(e, z): s = np.abs(2 * e - 1); return np.minimum(T(z) * (1 - s * .93), (1 - s) * w(z) * math.tan(math.radians(20)))
    he = lambda z: sym(seg([0, .008, .06, .47, .5], [5, 14, 60, 10]))
    def ex(P, P0, eta, side, W_, de, sx, att):
        z, y = P0[..., 2], P0[..., 1]; n = fbm(P0 * np.array([1, 55, 14]) + np.array([7, 0, 0]) * side[..., None], 3, 31); att['lam'] = np.sin(n * 16) * .5 + .5
        pz = fbm(P0 * 60, 3, 33); pits = sstep(.25, .05, cells(P0, .0032, 8)[0]) * sstep(.1, .4, pz) * sstep(.001, .003, de); P[..., 0] -= sx * (pits * .00022 + .00005 * sstep(.05, .5, pz) * (1 + fbm(P0 * 700, 2, 4)))
        att['cav'] = np.clip(pits + .35 * sstep(.1, .5, pz) + .5 * sstep(.11, .075, z), 0, 1)
    def steel():
        A = blade_steel(r0=.27, stain=1.15, scr=1.1, grain=1.1); l = ss(.25, .75, attr('lam')); return dict(c=cmix(l * .30, A['c'], (.27, .26, .255)), r=A['r'] + l * .09, m=A['m'], h=A['h'] + l * 2.5e-6)
    parts = [Blade('blade', Z0, Z1, lambda z: -w(z), w, X, material('steel', steel), [Z0, .074, .18, .30, .42, .465, .50, .55, .585, Z1], lambda z: [0, .5, 1], he, 1500, splits=[.30], strip_h=290, disp=blade_disp(.0005, .00005, extra=ex, nick_freq=34, seed=13))]
    br = material('bronze', lambda: brass(base=(.66, .41, .17), pat=1.2))
    pl = lathe([(.0690, 0, 0), (.0690, .0195, .0365), (.0697, .0203, .0374), (.0718, .0203, .0374), (.0727, .0195, .0366), (.0727, 0, 0)], p=2.5)
    def pld(P, N, t, th):
        x, y, z = P[..., 0], P[..., 1], P[..., 2]; top = sstep(.5, .9, np.abs(N[..., 2])) * (z > .071); e = (np.abs(x / .0203) ** 2.5 + np.abs(y / .0374) ** 2.5) ** .4; k = (ring_engrave(e, .86, .016) + ring_engrave(e, .70, .016)) * top; da = ((th / TAU * 44) % 1 - .5) * 2.4; dt = sstep(1, .6, np.hypot((e - .78) / .05, da)) * top
        return -.00035 * k + .0004 * dt + .00006 * fbm(P * 500, 3), dict(cav=np.clip(k, 0, 1))
    parts.append(Part('plate', pl, br, [0, 1.5, 3.5, 5], 20, 420, 760, pld, fit=1.012, dens=.55))
    wm = material('wood', lambda: wood(a=(.155, .070, .030), b=(.045, .020, .010)))
    gu = lathe([(.0440, 0, 0), (.0440, .0150, .0170), (.0450, .0170, .0245), (.0490, .0188, .0315), (.0560, .0198, .0355), (.0640, .0200, .0365), (.0695, .0199, .0364), (.0695, 0, 0)], p=2.4, smooth=True)
    def wdd(bands, s=1):
        def d(P, N, t, th):
            z = P[..., 2]; k = np.clip(sum(ring_engrave(z, c, .00045) for c in bands), 0, 1); dent = sstep(.45, .85, vnoise(P * 150, 6)); return -.0007 * k - .0003 * dent + .00005 * fbm(P * np.array([900, 900, 70]), 3), dict(cav=np.clip(k + dent * .25, 0, 1))
        return d
    parts.append(Part('guard', gu, wm, [0, 1, 2, 3, 4, 5.5, 7], 18, 360, 640, wdd((.0615, .0635)), fit=1.015, dens=.85))
    def gr(z): return .0148 + .0013 * np.cos((z) * TAU / .0200 + math.pi) + .0010 * (np.abs(z) / .045) ** 3
    zz = np.linspace(-.0455, .0455, 19); gp = lathe([(-.0460, 0, 0), (-.0460, gr(-.0455) * .95, gr(-.0455))] + [(z, gr(z) * .95, gr(z) * 1.02) for z in zz[1:-1]] + [(.0460, gr(.0455) * .95, gr(.0455)), (.0460, 0, 0)], p=2.5, smooth=True)
    def bd(P, N, t, th):
        z = P[..., 2]; k = sum(ring_engrave(z, c + s * .0009, .00022) for c in (-.030, -.010, .010, .030) for s in (-1, 1)); fc = np.abs(((th / TAU * 8) % 1) - .5) * 2
        k = np.clip(k + 1.0 * sum(ring_engrave(z, c, .00035) for c in (-.0435, -.0418, .0418, .0435)), 0, 1); return -.00042 * k - .00012 * sstep(.6, 0, fc) + .00009 * fbm(P * np.array([260, 260, 60]), 3), dict(cav=k)
    parts.append(Part('grip', gp, material('bone', bone), [0, 1, 3, 5, 7, 9, 10, 11, 13, 15, 17, 19, 20][:13], 12, 900, 480, bd, fit=1.03, dens=1.2))
    zc = -.0685; po = lathe([(zc - .0225, 0, 0), (zc - .0225, .0070, .0070)] + [(zc + .0245 * math.sin(a), .0215 * math.cos(a) ** .9, .0245 * math.cos(a) ** .9) for a in np.radians([-50, -28, 0, 28, 50])] + [(zc + .0235, .0085, .0095), (zc + .0235, 0, 0)], smooth=True)
    parts.append(Part('pommel', po, wm, range(9), 16, 420, 560, wdd((-.0705, -.0665)), fit=1.015, dens=.85))
    nut = lathe([(-.1020, 0, 0), (-.1020, .0022, .0022), (-.1002, .0042, .0042), (-.0975, .0046, .0046), (-.0952, .0036, .0036), (-.0940, .0085, .0085), (-.0905, .0102, .0102), (-.0880, .0102, .0102), (-.0880, 0, 0)], smooth=False)
    parts.append(Part('nut', nut, br, range(9), 10, 200, 220, lambda P, N, t, th: (-.0003 * ring_engrave(np.hypot(P[..., 0], P[..., 1]), .0078, .0004) + .00006 * fbm(P * 600, 3), {}), fit=1.03, dens=.8))
    return parts, Z1

ALL = dict(longsword=longsword, katana=katana, falchion=falchion, rapier=rapier, gladius=gladius)

def build(name, px, fast=False, export=True):
    print('=====', name, flush=True); reset(); t = time.time(); parts, tip = ALL[name]()
    pack(parts, px)
    for p in parts:
        if p.name in ('grip', 'seppa', 'habaki', 'fuchi', 'block'): p.hardcap = '01'
    for p in parts: p.build_high(); p.build_low(px)
    tr = {p.name: len(p.lo.data.polygons) for p in parts}; print('  tris', sum(tr.values()), tr, 'high faces', sum(len(p.hi.data.polygons) for p in parts), '%.0fs' % (time.time() - t), flush=True)
    res = bake(name, parts, px, spp=(2, 3, 2) if fast else (2, 3, 2)); contact_dirt(res); tex = finish(name, res, px, uv_mask(parts, px))
    gm = game_material(name, tex); bpy.ops.object.select_all(action='DESELECT')
    for p in parts: p.lo.data.materials.clear(); p.lo.data.materials.append(gm); p.lo.hide_render = False; p.lo.select_set(True)
    lo = parts[0].lo; bpy.context.view_layer.objects.active = lo; bpy.ops.object.join(); lo.name = name; lo.data.name = name
    his = [p.hi for p in parts]
    if export:
        os.makedirs(OUT, exist_ok=True); bpy.ops.object.select_all(action='DESELECT'); lo.select_set(True)
        bpy.ops.export_scene.gltf(filepath=f'{OUT}/{name}.glb', export_format='GLB', use_selection=True, export_apply=False, export_tangents=True, export_image_format='AUTO', export_yup=True, export_animations=False)
        print('  glb %.1f MB' % (os.path.getsize(f'{OUT}/{name}.glb') / 1e6))
    previews(name, lo, his, tip, 16 if fast else 24, ['hilt', 'full', 'guard'] if fast else None)
    for o in his: bpy.data.objects.remove(o, do_unlink=True)
    for m in list(bpy.data.meshes):
        if not m.users: bpy.data.meshes.remove(m)
    bpy.ops.file.make_paths_relative() if False else None
    bpy.ops.wm.save_as_mainfile(filepath=f'{HERE}/{name}.blend', compress=True); print('  total %.0fs' % (time.time() - t), flush=True)

def previews(name, lo, his, tip, spp=24, only=None):
    studio(); R = f'{HERE}/renders'; on = lambda k: only is None or k in only
    co = np.array([v.co for v in lo.data.vertices]); hl = co[co[:, 2] < .07 + (.05 if name != 'gladius' else .0)]; yw = hl[:, 1].max() - hl[:, 1].min(); z0 = co[:, 2].min(); gz = {'longsword': .10, 'katana': .134, 'falchion': .060, 'rapier': .055, 'gladius': .072}[name]
    off = yw + .015; top = gz + .075; cz = (z0 + top) / 2; cy = (hl[:, 1].max() + hl[:, 1].min() + off) / 2; d = max(top - z0, yw + off) * 1.08 * 85 / 36
    for o in his: o.location.y = off                         # LEFT/RIGHT: low-poly at y=0, high-poly at +y (right-hand side when seen from +X)
    if on('hilt'): shot(f'{R}/{name}_hilt.png', (d, cy + .12, cz + .12), (0, cy, cz), 85, (720, 720), spp)
    for o in his: o.hide_render = True
    if on('grip'): shot(f'{R}/{name}_grip.png', (.36, -.20, .05), (0, 0, 0), 75, (720, 540), spp)
    if on('guard'): shot(f'{R}/{name}_guard.png', (.30, .20, gz + .20), (0, 0, gz), 65, (720, 540), spp)
    if on('blade'): shot(f'{R}/{name}_blade.png', (.42, -.06, tip + .16), (0, co[co[:, 2].argmax(), 1] * .7, tip - .11), 75, (720, 540), spp, roll=math.radians(90))
    if on('full'): shot(f'{R}/{name}_full.png', (2.9, -.5, tip / 2 + .3), (0, 0, (tip + z0) / 2), 80, (540, 720), spp)
    if on('game'): shot(f'{R}/{name}_game.png', (2.6, -1.9, 1.0), (0, 0, .4), 32, (720, 540), 16)
    for o in his: o.hide_render = False; o.location.y = 0

if __name__ == '__main__':
    a = [x for x in sys.argv[1:] if not x.startswith('--')]; names = [x for x in a if x in ALL] or list(ALL); px = int(sys.argv[sys.argv.index('--px') + 1]) if '--px' in sys.argv else 2048
    for n in names: build(n, px, '--fast' in sys.argv, '--noexport' not in sys.argv)
