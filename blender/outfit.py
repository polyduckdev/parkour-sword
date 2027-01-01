"""Cloth outfit ("OutfitMesh") for the player: scarf, silk sash, tabard tails.

    import rig_spec, outfit
    arm = rig_spec.build_armature()
    obj = outfit.build(arm)

Loose parts (ScarfA/B, SashA/B, TailL/R) are closed ~3 mm thick strips on the rig_spec cloth grids, weighted only to
the cloth bones of their own piece. Static parts (neck wraps, waist sash + knot, tail yoke) hide the pinned row 1.
Textures are generated with numpy into out_outfit/tex (JPEG, cached; repainted only when the painter code changes).
Running the file renders previews, writes outfit.blend and exports / re-imports out_outfit/outfit_test.glb.
"""
import bpy, math, os, sys
import numpy as np
from mathutils import Vector, Matrix

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import rig_spec

PI = math.pi
sin, cos, exp = math.sin, math.cos, math.exp
TEX = os.path.join(_HERE, "out_outfit", "tex")
MATS = ["Outfit_Wool", "Outfit_Silk", "Outfit_Tabard"]
WOOL, SILK, TAB = 0, 1, 2
SIZE = {WOOL: (2048, 2048), SILK: (1024, 2048), TAB: (1024, 2048)}
# atlas regions: (x, y, w, h) in px from the TOP left;  metric size (width, length) in m used by the painters
REG = {
    "ScarfA": (WOOL, (12, 12, 430, 1990), (0.160, 0.728)),
    "ScarfB": (WOOL, (466, 12, 380, 1540), (0.140, 0.558)),
    "wrap":   (WOOL, (466, 1576, 380, 420), (0.140, 0.16)),
    "loop1":  (WOOL, (870, 12, 500, 2020), (0.20, 0.72)),
    "loop2":  (WOOL, (1394, 12, 500, 2020), (0.20, 0.80)),
    "yarn":   (WOOL, (1918, 12, 110, 900), (0.045, 0.36)),
    "SashA":  (SILK, (10, 10, 290, 1300), (0.110, 0.460)),
    "SashB":  (SILK, (320, 10, 270, 1100), (0.100, 0.376)),
    "belt1":  (SILK, (610, 10, 185, 2026), (0.085, 0.96)),
    "belt2":  (SILK, (815, 10, 185, 2026), (0.085, 0.96)),
    "knot":   (SILK, (10, 1332, 290, 400), (0.120, 0.16)),
    "floss":  (SILK, (320, 1132, 130, 500), (0.050, 0.20)),
    "sgold":  (SILK, (470, 1132, 120, 200), (0.050, 0.08)),
    "TailF":  (TAB, (10, 10, 340, 1380), (0.132, 0.450)),
    "TailB":  (TAB, (370, 10, 340, 1380), (0.132, 0.450)),
    "leather": (TAB, (730, 10, 280, 1000), (0.110, 0.40)),
    "tfloss": (TAB, (10, 1410, 130, 500), (0.050, 0.20)),
    "gold":   (TAB, (160, 1410, 200, 200), (0.06, 0.06)),
    "steel":  (TAB, (380, 1410, 300, 300), (0.09, 0.09)),
}


def ss(a, b, x):
    t = min(max((x - a) / (b - a), 0.0), 1.0)
    return t * t * (3 - 2 * t)


def lerp(a, b, t):
    return a + (b - a) * t


# CACHE-KEY-BEGIN
# ================================================================================================ textures
OUT_SIZE = (1, 1, 2)        # size divisor of colour / normal / ORM
QUALITY = (90, 90, 88)      # JPEG quality


def _nss(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def _noise(shape, sx, sy, seed):
    """Smooth noise (~ -1..1), feature size sx, sy in px."""
    from scipy.ndimage import zoom
    rng = np.random.default_rng(seed)
    h, w = shape
    g = rng.standard_normal((int(h / sy) + 4, int(w / sx) + 4)).astype(np.float32)
    z = zoom(g, (h / (g.shape[0] - 3), w / (g.shape[1] - 3)), order=3 if max(sx, sy) > 1.5 else 1)[:h, :w]
    if z.shape != (h, w):
        z = np.pad(z, ((0, h - z.shape[0]), (0, w - z.shape[1])), mode="edge")
    return z * 0.6


def _mix(a, b, m):
    return a + (b - a) * m


class Patch:
    """One atlas region: metric coords x (across, 0..W), y (along from the top, 0..L) incl. an 8 px clamped bleed."""
    B = 8

    def __init__(s, name):
        s.mat, (s.x0, s.y0, s.w, s.h), (s.W, s.L) = REG[name]
        B = s.B
        xi = (np.arange(-B, s.w + B) + 0.5) / s.w
        yi = (np.arange(-B, s.h + B) + 0.5) / s.h
        s.u, s.v = np.meshgrid(xi.astype(np.float32), yi.astype(np.float32))
        s.u = np.clip(s.u, 0, 1); s.v = np.clip(s.v, 0, 1)
        s.x = s.u * s.W; s.y = s.v * s.L
        s.e = np.minimum(s.x, s.W - s.x)        # distance to the side edge
        s.b = s.L - s.y                         # distance to the lower end
        s.d = np.minimum(s.e, s.b)
        s.shape = s.u.shape
        s.px = s.W / s.w; s.py = s.L / s.h
        s.H = np.zeros(s.shape, np.float32)     # height in m
        s.C = np.zeros((*s.shape, 3), np.float32)
        s.R = np.full(s.shape, 0.85, np.float32)
        s.M = np.zeros(s.shape, np.float32)
        s.A = np.ones(s.shape, np.float32)
        s.T = np.zeros(s.shape, np.float32)     # thread mask (weave is suppressed there)

    def col(s, c, m=1.0):
        m = np.asarray(m, np.float32)
        s.C = _mix(s.C, np.asarray(c, np.float32), m[..., None] if m.ndim else m)

    def n(s, sx, sy, seed):
        """noise, feature size in metres"""
        return _noise(s.shape, max(sx / s.px, 1), max(sy / s.py, 1), seed)

    def thread(s, mask, col, h=0.0005, rough=0.6, metal=0.0, ang=0.7, pitch=0.0009):
        """Raised satin-stitch embroidery where mask ~ 1."""
        mask = np.clip(mask, 0, 1)
        st = 0.5 + 0.5 * np.sin(2 * PI * (s.x * cos(ang) + s.y * sin(ang)) / pitch)
        c = np.asarray(col, np.float32) * (0.68 + 0.42 * st)[..., None]
        s.C = _mix(s.C, c, mask[..., None])
        s.H = _mix(s.H, h * (0.72 + 0.28 * st), mask)
        s.R = _mix(s.R, rough, mask); s.M = _mix(s.M, metal, mask)
        halo = np.clip(_blur(mask, 2.5) - mask, 0, 1)
        s.A *= 1 - 0.6 * halo; s.C *= (1 - 0.45 * halo)[..., None]

    def stitches(s, line_d, along, col, half=0.0006, pitch=0.005, duty=0.62, h=0.0005, metal=0.0, rough=0.7):
        """Running stitch: dashes along a line (line_d = distance to the line, along = coordinate along it)."""
        f = (along / pitch) % 1.0
        dash = _nss(0, 0.10, f) * _nss(duty, duty - 0.10, f)
        m = _nss(half * 1.35, half * 0.65, line_d) * dash
        s.H -= 0.00035 * _nss(half * 3, 0, line_d)          # thread pulls the cloth in
        s.A *= 1 - 0.25 * _nss(half * 3, 0, line_d)
        s.thread(m, col, h, rough, metal, ang=0.3, pitch=0.0011)


def _blur(a, s):
    from scipy.ndimage import gaussian_filter
    return gaussian_filter(a, s)


def _line(d, half):
    return _nss(half * 1.3, half * 0.7, np.abs(d))


def p_wool(P, seed, edges=True, end=True, folds=None, band=True):
    tw = np.sin(2 * PI * (P.x + P.y) / 0.0042)
    yn = np.sin(2 * PI * P.x / 0.0021) * np.sin(2 * PI * P.y / 0.0021)
    fz = P.n(0.0005, 0.0011, seed); big = P.n(0.03, 0.05, seed + 1); mid = P.n(0.005, 0.009, seed + 2)
    P.H = 0.00022 * tw + 0.00014 * yn + 0.00010 * fz + 0.00025 * mid
    P.col((0.215, 0.012, 0.020))
    val = 1 + 0.16 * tw + 0.10 * yn + 0.13 * fz + 0.13 * big + 0.07 * mid
    P.C *= val[..., None]
    P.col((0.105, 0.007, 0.014), 0.55 * _nss(0.1, 1.0, big))
    P.R[:] = 0.90 + 0.05 * fz
    P.A *= 0.90 + 0.10 * tw
    black, gold = (0.050, 0.030, 0.034), (0.46, 0.31, 0.115)
    if edges:
        d = P.d if end else P.e
        along = np.where(P.e < P.b, P.y, P.x) if end else P.y
        # rolled hem + seam
        P.H += 0.0008 * _nss(0.0105, 0.006, d)
        P.A *= 1 - 0.35 * _line(d - 0.0112, 0.0012)
        P.stitches(np.abs(d - 0.0088), along, black, 0.0006, 0.0052)
        # narrow embroidered braid next to the hem: triangle wave between two cords
        if band:
            tri = np.abs(((along / 0.010) % 1.0) - 0.5) * 2
            c0 = 0.0175
            P.thread(_line(d - c0 - (tri - 0.5) * 0.0065, 0.0008), gold, 0.0006, 0.5, 0.35, 0.5)
            for o in (-0.0052, 0.0052):
                P.thread(_line(d - c0 - o, 0.00075), black, 0.0006, 0.75, 0, 1.2, 0.0012)
    if end:
        # diamond band above the fringe
        for yc, hh in ((0.066, 0.014),):
            inner = _nss(0.0265, 0.0285, P.e)
            per = P.W / max(round(P.W / 0.026), 1)
            dx = np.abs(((P.x / per) % 1) - 0.5) * per
            dia = dx / (per * 0.5) + np.abs(P.b - yc) / hh
            P.thread(_line(dia - 0.86, 0.075) * inner, gold, 0.0007, 0.5, 0.35, 0.8)
            P.thread(_nss(0.5, 0.42, dia) * inner, black, 0.0006, 0.75, 0, -0.8)
            P.thread(_nss(0.16, 0.10, dia) * inner, gold, 0.0008, 0.5, 0.35, 0.8)
            for o in (-0.0185, 0.0185):
                P.thread(_line(P.b - yc - o, 0.0012) * inner, black, 0.0006, 0.75, 0, 0.9, 0.0012)
        # wear: bleached, frayed edges and dirt towards the end
        wn = P.n(0.006, 0.010, seed + 5) + 0.6 * P.n(0.0016, 0.003, seed + 6)
        wear = np.clip(_nss(0.0075, 0.0, P.d) * (0.55 + 0.7 * wn), 0, 1)
        P.col((0.40, 0.12, 0.095), 0.75 * wear); P.H -= 0.0003 * wear
        dirt = _nss(0.30, 0.0, P.b) * _nss(-0.1, 0.9, P.n(0.02, 0.03, seed + 7))
        P.col((0.085, 0.040, 0.034), 0.45 * dirt)
        scuff = _nss(0.95, 1.35, P.n(0.004, 0.02, seed + 8))
        P.col((0.36, 0.085, 0.070), 0.35 * scuff)
    if folds is not None:
        f = folds(P.u, P.v)
        P.A *= 0.42 + 0.58 * _nss(0.0, 0.55, f); P.C *= (0.58 + 0.42 * _nss(0.0, 0.6, f))[..., None]
        cr = np.sin(2 * PI * (P.y / 0.030 + P.n(0.03, 0.05, seed + 9) * 0.9)) * _nss(-0.2, 0.9, P.n(0.04, 0.06, seed + 10))
        P.H += 0.0007 * cr


def p_silk(P, seed, grad=None, edges=True, end=True, folds=None, pattern=1.0):
    st = P.n(0.0005, 0.03, seed); wf = P.n(0.02, 0.0006, seed + 1); big = P.n(0.03, 0.05, seed + 2)
    satin = np.sin(2 * PI * (P.x * 0.55 + P.y) / 0.0016)
    P.H = 0.00003 * st + 0.00003 * wf + 0.00004 * satin + 0.0005 * P.n(0.014, 0.05, seed + 3)
    g = np.clip(grad(P.v) if grad else np.zeros(P.shape, np.float32), 0, 1)
    P.col((0.165, 0.006, 0.014)); P.col((0.014, 0.008, 0.012), g)
    P.C *= (1 + 0.10 * st + 0.06 * wf + 0.10 * big)[..., None]
    P.R[:] = (0.41 if folds is None else 0.47) + 0.05 * st + 0.04 * big
    gold = (0.72, 0.47, 0.155)
    # seigaiha (overlapping waves) in gold thread
    if pattern > 0:
        r = P.W / max(round(P.W / 0.038), 1) / 2
        best = np.full(P.shape, -1.0, np.float32); val = np.zeros(P.shape, np.float32)
        ry = r * 0.5
        row = np.floor(P.b / ry)
        for k in (0, 1, 2):                      # lower rows lie in front and are painted last
            rr = row - k
            xo = np.where(rr % 2 == 0, 0.0, r)
            dx = ((P.x - xo + r) % (2 * r)) - r
            dist = np.sqrt(dx * dx + (P.b - rr * ry) ** 2)
            ins = dist < r
            rings = np.maximum.reduce([_line(dist - r * q, 0.00042) for q in (0.96, 0.62)])
            val = np.where(ins, rings, val)
        inner = _nss(0.0125, 0.0135, P.e) if edges else 1.0
        fade = (_nss(0.30, 0.95, P.v) * 0.72 + 0.04) if end else 0.55
        keep = 0.80 + 0.2 * _nss(-0.8, 0.0, P.n(0.004, 0.006, seed + 4))
        P.thread(val * inner * fade * keep * pattern, gold, 0.00035, 0.36, 0.80, 0.9, 0.0010)
    if edges:
        d = P.d if end else P.e
        along = np.where(P.e < P.b, P.y, P.x) if end else P.y
        P.H += 0.0004 * _nss(0.0062, 0.0045, d); P.A *= 1 - 0.4 * _line(d - 0.0064, 0.0008)
        P.stitches(np.abs(d - 0.0050), along, (0.45, 0.28, 0.10), 0.0004, 0.0036, metal=0.5, rough=0.45, h=0.0003)
        P.thread(_line(d - 0.0098, 0.0012), gold, 0.0005, 0.34, 0.85, 0.8, 0.0011)
        P.thread(_line(d - 0.0126, 0.0004), gold, 0.0003, 0.36, 0.85, 0.8)
    if end:
        P.thread(_line(P.b - 0.034, 0.0011) * _nss(0.0098, 0.011, P.e), gold, 0.0005, 0.34, 0.85, 0.2, 0.0011)
    if folds is not None:
        f = folds(P.u, P.v)
        P.A *= 0.40 + 0.60 * _nss(0.0, 0.5, f); P.C *= (0.50 + 0.50 * _nss(0.0, 0.55, f))[..., None]


def p_tail_front(P, seed=300):
    hb = np.abs(((P.x / 0.012) % 1) - 0.5) * 0.024           # herringbone
    tw = np.sin(2 * PI * (P.y + hb) / 0.0026)
    fz = P.n(0.0005, 0.0009, seed); big = P.n(0.03, 0.05, seed + 1)
    P.H = 0.00016 * tw + 0.00010 * fz + 0.0004 * P.n(0.012, 0.03, seed + 2)
    P.col((0.046, 0.045, 0.051)); P.C *= (1 + 0.26 * tw + 0.18 * fz + 0.20 * big)[..., None]
    P.R[:] = 0.88 + 0.04 * fz; P.A *= 0.92 + 0.08 * tw
    d = P.d; along = np.where(P.e < P.b, P.y, P.x)
    red, gold, dark = (0.235, 0.012, 0.022), (0.66, 0.43, 0.15), (0.020, 0.019, 0.022)
    # crimson trim with a gold key pattern
    tm = _nss(0.0172, 0.0166, d)
    wv = np.sin(2 * PI * P.x / 0.0012) * np.sin(2 * PI * P.y / 0.0012)
    c = np.asarray(red, np.float32) * (1 + 0.14 * wv + 0.14 * big)[..., None]
    P.C = _mix(P.C, c, tm[..., None]); P.H = _mix(P.H, 0.0009 + 0.00005 * wv, tm); P.R = _mix(P.R, 0.66, tm)
    P.A *= 1 - 0.55 * _line(d - 0.0180, 0.0011); P.C *= (1 - 0.35 * _line(d - 0.0180, 0.0011))[..., None]
    f = (along / 0.014) % 1.0; q = d - 0.0105                # square meander
    lvl = np.where(f < 0.5, 0.0030, -0.0030)
    key = np.maximum(_line(q - lvl, 0.0006), (_line((f - 0.5) * 0.014, 0.0006) + _line(np.minimum(f, 1 - f) * 0.014, 0.0006)) * (np.abs(q) < 0.0033))
    wear = 0.75 + 0.25 * _nss(-0.9, 0.0, P.n(0.005, 0.008, seed + 3))
    P.thread(key * wear, gold, 0.0015, 0.40, 0.75, 0.8, 0.0010)
    P.stitches(np.abs(d - 0.0160), along, gold, 0.00045, 0.0040, metal=0.5, rough=0.5, h=0.0014)
    P.stitches(np.abs(d - 0.0035), along, dark, 0.0005, 0.0045, h=0.0013)
    P.thread(_line(d - 0.0205, 0.0006), gold, 0.0006, 0.4, 0.7, 0.9, 0.001)
    # emblem: crescent holding an upright sword, ring of dots
    cx, cy = P.W / 2, P.L * 0.70
    X = P.x - cx; Y = cy - P.y; r = np.hypot(X, Y)
    P.thread(_line(r - 0.0330, 0.0010), gold, 0.0007, 0.38, 0.8, 0.6, 0.0011)
    cres = _nss(0.0265, 0.0258, r) * _nss(0.0205, 0.0212, np.hypot(X, Y - 0.0105))
    P.thread(cres, red, 0.0010, 0.55, 0.0, 0.5, 0.0011)
    P.thread(np.maximum(_line(r - 0.0268, 0.0005) * (np.hypot(X, Y - 0.0105) > 0.0200), 0), gold, 0.0010, 0.38, 0.8, 0.9)
    blade = (np.abs(X) < 0.0022 * np.clip((0.052 - Y) / 0.012, 0, 1)) * (Y > -0.008) * (Y < 0.052)
    guard = (np.abs(Y + 0.0095) < 0.0016) * (np.abs(X) < 0.0105)
    grip = (np.abs(X) < 0.0013) * (Y > -0.022) * (Y < -0.008); pom = np.hypot(X, Y + 0.0235) < 0.0028
    P.thread(_blur(np.maximum.reduce([blade, guard, grip, pom]).astype(np.float32), 0.7), (0.74, 0.55, 0.26), 0.0013, 0.36, 0.8, 1.35, 0.0010)
    a = np.arctan2(X, Y); k = (a / (2 * PI) * 24) % 1 - 0.5
    P.thread(_nss(0.0016, 0.0011, np.hypot(k * 2 * PI / 24 * 0.038, r - 0.038)), red, 0.0009, 0.6, 0)
    # dust on the lower part, wear on the rim
    dirt = _nss(0.22, 0.0, P.b) * _nss(-0.3, 1.0, P.n(0.015, 0.03, seed + 5))
    P.col((0.105, 0.088, 0.070), 0.45 * dirt); P.M *= 1 - 0.4 * dirt
    P.col((0.42, 0.13, 0.11), 0.6 * _nss(0.0025, 0.0, d) * _nss(-0.4, 0.8, P.n(0.005, 0.008, seed + 6)))


def p_tail_back(P, seed=340):
    st = P.n(0.0005, 0.02, seed); big = P.n(0.03, 0.05, seed + 1)
    satin = np.sin(2 * PI * (P.x * 0.6 + P.y) / 0.0018)
    P.H = 0.00005 * satin + 0.0005 * P.n(0.014, 0.04, seed + 2)
    P.col((0.185, 0.008, 0.017)); P.C *= (1 + 0.08 * st + 0.06 * satin + 0.14 * big)[..., None]
    P.R[:] = 0.50 + 0.04 * st
    # tone-on-tone quatrefoil damask
    p = P.W / 4; X = ((P.x / p) % 1 - 0.5); Y = ((P.b / p) % 1 - 0.5)
    X2 = (((P.x / p) + 0.5) % 1 - 0.5); Y2 = (((P.b / p) + 0.5) % 1 - 0.5)
    q = lambda X, Y: np.minimum(np.hypot(np.abs(X) - 0.17, Y), np.hypot(X, np.abs(Y) - 0.17)) - 0.155
    m = np.maximum(_nss(0.02, -0.02, q(X, Y)), _nss(0.02, -0.02, q(X2, Y2) + 0.05))
    P.C *= (1 - 0.34 * m)[..., None]; P.R += 0.14 * m; P.H += 0.0001 * m
    d = P.d; along = np.where(P.e < P.b, P.y, P.x)
    tm = _nss(0.0146, 0.0140, d)                             # charcoal fold-over of the outer cloth
    tw = np.sin(2 * PI * (P.x + P.y) / 0.0026)
    P.C = _mix(P.C, np.asarray((0.046, 0.045, 0.051), np.float32) * (1 + 0.24 * tw)[..., None], tm[..., None])
    P.H = _mix(P.H, 0.0008 + 0.00015 * tw, tm); P.R = _mix(P.R, 0.88, tm)
    P.A *= 1 - 0.5 * _line(d - 0.0152, 0.001)
    P.stitches(np.abs(d - 0.0122), along, (0.40, 0.05, 0.06), 0.0005, 0.0045, h=0.0013)


def p_leather(P, seed=400):
    from scipy.ndimage import gaussian_filter
    g = P.n(0.0011, 0.0011, seed); big = P.n(0.02, 0.03, seed + 1)
    P.H = -0.00018 * np.abs(g) + 0.0003 * big * 0.5
    P.col((0.052, 0.033, 0.025)); P.C *= (1 + 0.25 * big - 0.25 * np.abs(g))[..., None]
    P.R[:] = 0.55 + 0.10 * np.abs(g) + 0.06 * big
    # tooled centre line pattern. The outer face occupies u 0.25..0.75
    q = P.x - P.W / 2
    for o in (-0.019, 0.019):
        gr = _line(q - o, 0.0009); P.H -= 0.0005 * gr; P.A *= 1 - 0.5 * gr; P.C *= (1 - 0.45 * gr)[..., None]
    for o in (-0.0222, 0.0222):
        P.stitches(np.abs(q - o), P.y, (0.42, 0.30, 0.16), 0.0006, 0.0046, h=0.0005)
    t = (P.y / 0.022) % 1 - 0.5
    for s_ in (1, -1):
        w = q - s_ * 0.0085 * np.cos(2 * PI * P.y / 0.044)
        gr = _line(w, 0.0008); P.H -= 0.0005 * gr; P.C *= (1 - 0.4 * gr)[..., None]; P.A *= 1 - 0.35 * gr
    P.col((0.16, 0.095, 0.058), 0.5 * _nss(0.5, 1.3, P.n(0.004, 0.006, seed + 3)))


def p_floss(P, seed, col, metal=0.0, rough=0.5, twist=0.0):
    a = P.n(0.0007, 0.06, seed)
    tw = np.sin(2 * PI * (P.x + P.y * twist) / 0.0024)
    P.H = 0.00025 * tw + 0.00012 * a
    P.col(col); P.C *= (1 + 0.30 * tw + 0.22 * a)[..., None]
    P.R[:] = rough; P.M[:] = metal; P.A *= 0.8 + 0.2 * tw


def p_metal(P, seed, col, rough):
    n = P.n(0.0012, 0.0012, seed); big = P.n(0.012, 0.012, seed + 1)
    sc = _nss(1.1, 1.5, P.n(0.0008, 0.014, seed + 2))
    P.H = 0.00005 * n + 0.00012 * big - 0.00008 * sc
    P.col(col); P.C *= (1 + 0.12 * big + 0.15 * sc)[..., None]
    P.M[:] = 1.0; P.R[:] = rough + 0.07 * big + 0.04 * n


# fold functions are shared between geometry and the occlusion painted into the textures: f(u section, v around) -> 0 valley .. 1 crest
def _fold(u, v, nb, phase, tw, lib):
    a = 2 * PI * v
    q = 2 * PI * nb * u + tw * (1.1 * lib.sin(a + phase) + 0.55 * lib.sin(2 * a + 1.7 * phase) + 0.3 * lib.sin(3 * a + phase))
    f = abs(lib.cos(q / 2)) if lib is math else np.abs(np.cos(q / 2))
    deep = 0.68 + 0.32 * lib.sin(a * 2 + nb * 2 * PI * u + phase)
    return 1 - (1 - f) * deep


FOLDS = {
    "loop1": lambda u, v, lib=np: _fold(u, v, 5, 0.6, 1.0, lib),
    "loop2": lambda u, v, lib=np: _fold(u, v, 5, 2.4, 1.3, lib),
    "belt1": lambda u, v, lib=np: _fold(u, v, 7, 1.1, 0.8, lib),
    "belt2": lambda u, v, lib=np: _fold(u, v, 7, 3.0, 1.0, lib),
    # knot: folds converge towards the turn of cloth in the middle (v runs along the knot)
    "knot": lambda u, v, lib=np: 1 - (1 - (abs(lib.cos(PI * 6 * u + 2.6 * (v - 0.5) + 0.8 * lib.sin(2 * PI * u + 7 * v))))) ** 1.3 * (0.75 + 0.25 * lib.sin(4 * PI * u + 9 * v)),
}


def _paint(name):
    P = Patch(name)
    if name in ("ScarfA", "ScarfB"):
        p_wool(P, 10 if name == "ScarfA" else 40)
    elif name == "wrap":
        p_wool(P, 70, edges=True, end=False, band=False)
    elif name in ("loop1", "loop2"):
        p_wool(P, 90 if name == "loop1" else 120, edges=False, end=False, folds=FOLDS[name])
    elif name == "yarn":
        p_floss(P, 150, (0.20, 0.014, 0.020), 0, 0.9, 0.35)
    elif name in ("SashA", "SashB"):
        p_silk(P, 200 if name == "SashA" else 220, grad=lambda v: 0.10 + 0.95 * _nss(0.10, 0.95, v))
    elif name in ("belt1", "belt2"):
        p_silk(P, 240 if name == "belt1" else 260, edges=False, end=False, folds=FOLDS[name],
               grad=lambda v, n=name: np.full_like(v, 0.12 if n == "belt1" else 0.55), pattern=0.9 if name == "belt2" else 0.0)
    elif name == "knot":
        p_silk(P, 280, edges=False, end=False, folds=FOLDS["knot"], grad=lambda v: np.full_like(v, 0.12), pattern=0.0)
    elif name == "floss":
        p_floss(P, 290, (0.13, 0.006, 0.013), 0, 0.42)
    elif name in ("sgold", "gold"):
        p_metal(P, 295 if name == "sgold" else 430, (0.56, 0.37, 0.14), 0.33)
    elif name == "TailF":
        p_tail_front(P)
    elif name == "TailB":
        p_tail_back(P)
    elif name == "leather":
        p_leather(P)
    elif name == "tfloss":
        p_floss(P, 440, (0.18, 0.010, 0.019), 0, 0.5)
    elif name == "steel":
        p_metal(P, 450, (0.23, 0.24, 0.27), 0.42)
    return P


def make_textures(force=False):
    from PIL import Image
    os.makedirs(TEX, exist_ok=True)
    files = {m: [os.path.join(TEX, f"{MATS[m]}_{k}.jpg") for k in ("BaseColor", "Normal", "ORM")] for m in SIZE}
    # cache key = painter source + atlas layout, so edits to the mesh code do not trigger a repaint
    import hashlib
    src = open(os.path.abspath(__file__), encoding="utf-8").read()
    key = hashlib.md5((src.split("# CACHE-KEY-" + "BEGIN")[1].split("# CACHE-KEY-" + "END")[0] + repr(REG) + repr(SIZE) + repr(OUT_SIZE) + repr(QUALITY)).encode()).hexdigest()
    kf = os.path.join(TEX, "cache_key.txt")
    if not force and os.path.exists(kf) and open(kf).read() == key and all(os.path.exists(f) for fs in files.values() for f in fs):
        return files
    for m, (tw, th) in SIZE.items():
        base = np.zeros((th, tw, 3), np.float32); nor = np.zeros((th, tw, 3), np.float32); nor[:] = (0.5, 0.5, 1)
        orm = np.zeros((th, tw, 3), np.float32); orm[:] = (1, 0.8, 0)
        first = True
        for name, (mm, _, _) in REG.items():
            if mm != m:
                continue
            P = _paint(name)
            gy, gx = np.gradient(P.H)
            nx = -gx / P.px; ny = gy / P.py                # image rows run down, V runs up
            l = np.sqrt(nx * nx + ny * ny + 1)
            N = np.stack([nx / l, ny / l, 1 / l], -1) * 0.5 + 0.5
            if first:
                base[:] = P.C.mean((0, 1)); first = False
            B = P.B
            ys = slice(P.y0 - B, P.y0 + P.h + B); xs = slice(P.x0 - B, P.x0 + P.w + B)
            base[ys, xs] = P.C; nor[ys, xs] = N
            orm[ys, xs] = np.stack([P.A, P.R, P.M], -1)
        lin = np.clip(base, 0, 1)
        srgb = np.where(lin <= 0.0031308, lin * 12.92, 1.055 * np.power(np.maximum(lin, 1e-6), 1 / 2.4) - 0.055)
        for k, (arr, f) in enumerate(zip((srgb, nor, orm), files[m])):
            im = Image.fromarray((np.clip(arr, 0, 1) * 255 + 0.5).astype(np.uint8))
            div = OUT_SIZE[k]
            if div > 1:
                im = im.resize((tw // div, th // div), Image.LANCZOS)
            im.save(f, quality=QUALITY[k], subsampling=0, optimize=True)
    with open(kf, "w") as fh:
        fh.write(key)
    return files


# CACHE-KEY-END


def make_materials():
    files = make_textures()
    grp = bpy.data.node_groups.get("glTF Material Output")      # name the glTF exporter looks for (occlusion)
    if grp is None:
        grp = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
        grp.interface.new_socket("Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
    out = []
    for m, name in enumerate(MATS):
        mat = bpy.data.materials.get(name)
        if mat is None:
            mat = bpy.data.materials.new(name)
            mat.use_nodes = True
            nt = mat.node_tree; N = nt.nodes; L = nt.links
            bs = N.get("Principled BSDF")
            def tex(f, data, y):
                t = N.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(f, check_existing=True)
                t.location = (-700, y)
                if data:
                    t.image.colorspace_settings.name = "Non-Color"
                t.image.pack()
                return t
            b, n, o = (tex(f, i > 0, 300 - 300 * i) for i, f in enumerate(files[m]))
            L.new(b.outputs[0], bs.inputs["Base Color"])
            nm = N.new("ShaderNodeNormalMap"); L.new(n.outputs[0], nm.inputs["Color"]); L.new(nm.outputs[0], bs.inputs["Normal"])
            sp = N.new("ShaderNodeSeparateColor"); L.new(o.outputs[0], sp.inputs[0])
            L.new(sp.outputs[1], bs.inputs["Roughness"]); L.new(sp.outputs[2], bs.inputs["Metallic"])
            g = N.new("ShaderNodeGroup"); g.node_tree = grp; L.new(sp.outputs[0], g.inputs[0])
            mat.use_backface_culling = True
        out.append(mat)
    return out


# ================================================================================================ mesh helpers
class Mesh:
    def __init__(s):
        s.v = []; s.w = []; s.f = []; s.uv = []; s.m = []; s.stats = {}; s.tagv = []

    def part(s, v, w, f, uv, mat, tag):
        """Add one closed component; faces are flipped if its signed volume is negative."""
        vol = 0.0
        for fc in f:
            a = v[fc[0]]
            for k in range(1, len(fc) - 1):
                vol += a.dot(v[fc[k]].cross(v[fc[k + 1]]))
        if vol < 0:
            f = [tuple(reversed(x)) for x in f]; uv = [list(reversed(x)) for x in uv]
        o = len(s.v)
        s.v += v; s.w += w; s.tagv += [tag] * len(v)
        s.f += [tuple(i + o for i in x) for x in f]; s.uv += uv; s.m += [mat] * len(f)
        s.stats[tag] = s.stats.get(tag, 0) + sum(len(x) - 2 for x in f)


def UV(reg, u, v):
    m, (x, y, w, h), _ = REG[reg]
    tw, th = SIZE[m]
    return ((x + u * w) / tw, 1 - (y + v * h) / th)


def tube(ME, P, W, reg, tag, u=(0, 1), v=(0, 1), loop=False):
    """Skin rings P[i][j] (closed in j). Fan caps unless loop (closed in i). W[i][j] = weight dicts."""
    m, n = len(P), len(P[0])
    vv = [p for r in P for p in r]; ww = [w for r in W for w in r]
    f = []; uv = []
    for i in range(m if loop else m - 1):
        i2 = (i + 1) % m
        for j in range(n):
            j2 = (j + 1) % n
            f.append((i * n + j, i * n + j2, i2 * n + j2, i2 * n + j))
            d = m if loop else m - 1
            q = lambda a, b: UV(reg, lerp(u[0], u[1], a / n), lerp(v[0], v[1], b / d))
            uv.append([q(j, i), q(j + 1, i), q(j + 1, i + 1), q(j, i + 1)])
    if not loop:
        for i, rev in ((0, True), (m - 1, False)):
            c = len(vv); vv.append(sum(P[i], Vector()) / n); ww.append(W[i][0])
            for j in range(n):
                j2 = (j + 1) % n
                f.append((c, i * n + j2, i * n + j) if rev else (c, i * n + j, i * n + j2))
                vt = v[0] if rev else v[1]
                t = [UV(reg, u[0] + (u[1] - u[0]) * (k + 0.5) / n, vt) for k in (j, j2, j)]
                uv.append([t[0], UV(reg, lerp(*u, (j + (1 if rev else 0)) / n), vt), UV(reg, lerp(*u, (j + (0 if rev else 1)) / n), vt)])
    ME.part(vv, ww, f, uv, REG[reg][0], tag)


def strand(ME, path, radii, n, wfn, reg, tag, u=(0, 1), v=(0, 1), phase=0.0, ribs=0.0, flat=1.0):
    """Round tube along a path. wfn(i) -> weight dict for ring i. ribs = radius modulation on alternating vertices."""
    P = []; W = []
    N = None
    for i, p in enumerate(path):
        T = (path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]).normalized()
        if N is None:
            N = T.orthogonal()
        N = (N - T * N.dot(T)).normalized(); B = T.cross(N)
        r = radii[i]
        P.append([p + (N * cos(2 * PI * j / n + phase) + B * sin(2 * PI * j / n + phase) * flat) * r * (1 - ribs * (j % 2)) for j in range(n)])
        W.append([wfn(i)] * n)
    tube(ME, P, W, reg, tag, u, v)


def ball(ME, c, r, w, reg, tag, n=8, m=5, axis=None, u=(0, 1), v=(0, 1)):
    ax = Vector(axis).normalized() if axis is not None else Vector((0, 0, -1))
    path = [c - ax * (r[1] * cos(PI * (i + 0.35) / (m - 0.3))) for i in range(m)]
    strand(ME, path, [r[0] * sin(PI * (i + 0.35) / (m - 0.3)) for i in range(m)], n, lambda i: w, reg, tag, u, v)


# ================================================================================================ cloth strips
def cloth_w(piece, row, col):
    """Weights of a point on a cloth grid: 4 surrounding bones. The eased hat function has zero slope at the particles,
    so together with the particle rotations the skin is tangent-continuous (no polygonal look between bones)."""
    d = rig_spec.CLOTH_CHAINS[piece]
    def hat(x, n):
        x = min(max(x, 1.0), float(n)); i = min(int(x), n - 1); f = x - i
        return i, lerp(f, f * f * (3 - 2 * f), EASE)
    i, a = hat(row, d["rows"]); j, b = hat(col, d["cols"])
    out = {}
    for r, c, k in ((i, j, (1 - a) * (1 - b)), (i, j + 1, (1 - a) * b), (i + 1, j, a * (1 - b)), (i + 1, j + 1, a * b)):
        if k > 1e-4:
            out[f"{piece}.{r}.{c}"] = k
    return out


EASE = 0.85
STRIP = {  # r0 = first mesh row (hidden), end = rows cut off at the lower end, point = extra rows in the middle (pointed end)
    "ScarfA": dict(r0=0.88, end=0.55, point=0.0, pleat=(2.5, 0.0052, 0.20), wave=0.0045, hem=0.0006, front="ScarfA", back="ScarfA", fray=0.0022, seed=1),
    "ScarfB": dict(r0=0.88, end=0.55, point=0.0, pleat=(2.5, 0.0052, 0.20), wave=0.0045, hem=0.0006, front="ScarfB", back="ScarfB", fray=0.0022, seed=2),
    "SashA":  dict(r0=0.95, end=0.62, point=0.0, pleat=(2.0, 0.0042, 0.13), wave=0.0035, hem=0.0002, front="SashA", back="SashA", fray=0.0, seed=3),
    "SashB":  dict(r0=0.95, end=0.62, point=0.0, pleat=(2.0, 0.0042, 0.13), wave=0.0035, hem=0.0002, front="SashB", back="SashB", fray=0.0, seed=4),
    "TailL":  dict(r0=0.95, end=0.75, point=0.45, pleat=(2.0, 0.0022, 0.20), wave=0.0030, hem=0.0006, front="TailF", back="TailB", fray=0.0, seed=5),
    "TailR":  dict(r0=0.95, end=0.75, point=0.45, pleat=(2.0, 0.0022, 0.20), wave=0.0030, hem=0.0006, front="TailF", back="TailB", fray=0.0, seed=6),
}
COLS = [0, 0.022, 0.065, 0.095] + [0.095 + 0.81 * k / 9 for k in range(1, 9)] + [0.905, 0.935, 0.978, 1]
HALF = 0.0015     # half thickness


def frame(piece):
    d = rig_spec.CLOTH_CHAINS[piece]
    dv = Vector(d["dir"]).normalized(); ac = Vector(d["across"]).normalized()
    ac = (ac - dv * ac.dot(dv)).normalized()
    n = ac.cross(dv)
    if n.dot(Vector((d["start"][0], d["start"][1], 0)) if "Sash" in piece else Vector((0, 1, 0))) < 0:
        n.negate()
    return dv, ac, n


def strip_surf(piece, u, v):
    """Mid surface of a strip: (point, row, col); u 0..1 across, v 0..1 along."""
    S = STRIP[piece]; d = rig_spec.CLOTH_CHAINS[piece]
    dv, ac, n = frame(piece)
    # the pointed end only stretches the last part of the strip, so the pattern above it stays undistorted
    row = lerp(S["r0"], d["rows"] - S["end"], v) + S["point"] * (1 - abs(2 * u - 1)) * max((v - 0.86) / 0.14, 0.0); col = 1 + 2 * u
    t = max(row - 1, 0) * d["seg"]; sd = S["seed"]
    k, amp, fall = S["pleat"]
    h = amp * sin(2 * PI * k * u + 0.5 * sd + 1.5 * t) * exp(-(t / fall) ** 2 * 0.7)
    g = ss(0.02, 0.20, t)
    h += S["wave"] * g * (0.6 * sin(2 * PI * (1.05 * u + 1.3 * t) + sd) + 0.4 * sin(2 * PI * (0.5 * u - 2.1 * t) + 2 * sd))
    p = rig_spec.cloth_point(piece, row, col) + n * h
    if S["fray"]:
        e = S["fray"] * ss(0.05, 0.3, t)
        x = row * 9.7 + sd * 3
        if u < 0.07 or u > 0.93:
            p += ac * e * 0.6 * (sin(x * 1.3) + 0.6 * sin(x * 2.9 + 1)) * (1 if u > 0.5 else -1) * 0.6
    return p, row, col


def build_strip(ME, piece):
    S = STRIP[piece]; dv, ac, n = frame(piece)
    nv = 44 if "Scarf" in piece else 36
    L = rig_spec.CLOTH_CHAINS[piece]["seg"] * (rig_spec.CLOTH_CHAINS[piece]["rows"] - S["r0"] - S["end"])
    VS = [0.97 * i / nv for i in range(nv + 1)] + [0.985, 0.995, 1.0]
    nc = len(COLS); nr = len(VS)
    vv = []; ww = []; f = []; uv = []
    for side in (1, -1):
        for v in VS:
            for u in COLS:
                p, row, col = strip_surf(piece, u, v)
                e = min(u, 1 - u) * 0.14; b = (1 - v) * L; d = min(e, b)
                half = HALF + S["hem"] * (1 - ss(0.009, 0.013, d))
                half *= 0.45 + 0.55 * ss(-0.0005, 0.0032, d)        # rounded rim
                eps = 1e-3                                             # thickness along the true surface normal
                pu = strip_surf(piece, min(u + eps, 1), v)[0] - strip_surf(piece, max(u - eps, 0), v)[0]
                pv = strip_surf(piece, u, min(v + eps, 1))[0] - strip_surf(piece, u, max(v - eps, 0))[0]
                nn = pu.cross(pv).normalized()
                if nn.dot(n) < 0:
                    nn.negate()
                vv.append(p + nn * half * side); ww.append(cloth_w(piece, row, col))
    A = lambda i, j: i * nc + j
    Bk = lambda i, j: nr * nc + i * nc + j
    fr = lambda i, j: UV(S["front"], COLS[j], VS[i]); bk = lambda i, j: UV(S["back"], COLS[j], VS[i])
    for i in range(nr - 1):
        for j in range(nc - 1):
            q = [(i, j), (i, j + 1), (i + 1, j + 1), (i + 1, j)]
            f.append(tuple(A(*x) for x in q)); uv.append([fr(*x) for x in q])
            q.reverse()
            f.append(tuple(Bk(*x) for x in q)); uv.append([bk(*x) for x in q])
    rim = [(0, j) for j in range(nc - 1)] + [(i, nc - 1) for i in range(nr - 1)] + \
          [(nr - 1, j) for j in range(nc - 1, 0, -1)] + [(i, 0) for i in range(nr - 1, 0, -1)]
    for a, b in zip(rim, rim[1:] + rim[:1]):
        f.append((A(*b), A(*a), Bk(*a), Bk(*b)))
        # the rim takes its colour from a narrow strip just inside the edge of the front texture
        def inn(x, k):
            i, j = x
            uu = min(max(COLS[j], 0.0 + k), 1 - k); vvv = min(max(VS[i], k * 0.3), 1 - k * 0.3)
            return UV(S["front"], uu, vvv)
        uv.append([inn(b, 0.001), inn(a, 0.001), inn(a, 0.014), inn(b, 0.014)])
    ME.part(vv, ww, f, uv, REG[S["front"]][0], piece)


def fringe_wool(ME, piece):
    import random
    rnd = random.Random(piece); dv, ac, n = frame(piece)
    N = 12 if piece == "ScarfA" else 11
    d = rig_spec.CLOTH_CHAINS[piece]
    for k in range(N):
        u = 0.035 + 0.93 * k / (N - 1)
        p, row, col = strip_surf(piece, u, 1.0)
        at = lambda s: cloth_w(piece, row + s / d["seg"], col)
        ball(ME, p + dv * 0.0045, (0.0040, 0.0058), at(0), "yarn", piece, 6, 4, axis=dv, u=(0, 0.5), v=(0, 0.04))
        for q in range(3):
            a = 2 * PI * q / 3 + rnd.random() * 2
            off = (ac * cos(a) + n * sin(a))
            L = 0.043 + 0.014 * rnd.random(); lean = (rnd.random() - 0.5) * 0.010
            pts = [p + dv * (0.006 + L * s) + off * (0.0014 + 0.0030 * s ** 1.3) + ac * lean * s * s + n * 0.0016 * sin(5 * s + a) for s in (0, 0.33, 0.68, 1.0)]
            strand(ME, pts, [0.0017, 0.0018, 0.0015, 0.0006], 4, lambda i, L=L: at(0.006 + L * (0, 0.33, 0.68, 1)[i]), "yarn", piece,
                   u=(0.1 * q, 0.1 * q + 0.25), v=(0.1 + 0.06 * k, 0.1 + 0.06 * k + 0.13))


def tassel(ME, piece, u, scale=1.0, regs=("sgold", "floss"), cord=0.010, start=0.003):
    """Cord, metal bead, bound neck and a ribbed skirt hanging from the lower hem."""
    dv, ac, n = frame(piece); d = rig_spec.CLOTH_CHAINS[piece]
    p, row, col = strip_surf(piece, u, 1.0)
    at = lambda s: cloth_w(piece, row + s / d["seg"], col)
    s = scale; c = cord
    strand(ME, [p - dv * start, p + dv * (c * 0.5), p + dv * (c + 0.004 * s)], [0.0014 * s] * 3, 5, lambda i: at(0), regs[1], piece, v=(0, 0.1))
    ball(ME, p + dv * (c + 0.004 * s), (0.0050 * s, 0.0044 * s), at(c), regs[0], piece, 8, 5, axis=dv)
    z = [0.0075, 0.0105, 0.014, 0.0165, 0.020, 0.030, 0.042, 0.050]
    r = [0.0030, 0.0056, 0.0054, 0.0040, 0.0056, 0.0068, 0.0076, 0.0070]
    strand(ME, [p + dv * (c + k * s) for k in z], [k * s for k in r], 12, lambda i: at(c + z[i] * s), regs[1], piece, v=(0.1, 0.5), ribs=0.16, flat=0.72)
    strand(ME, [p + dv * (c + k * s) for k in (0.0150, 0.0158, 0.0174, 0.0182)], [k * s for k in (0.0035, 0.0052, 0.0052, 0.0035)], 10, lambda i: at(c + 0.0165 * s),
           regs[0], piece, flat=0.80)


# ================================================================================================ static parts
def _sgn(x, p):
    return math.copysign(abs(x) ** p, x)


def wrap_ring(ME, reg, center, radial_h, height_h, amp, na, nb, wfn, tilt, tag, power=2.0, start=PI, sink=0.0):
    """Closed fabric ring. center(a) -> point; section: radial / vertical half axes, folds displace the outer side only.
    a = angle from the front (-Y) towards +X; the texture seam lies at `start`."""
    P = []; W = []
    for i in range(na):
        v = i / na; a = start + 2 * PI * v
        c = center(a)
        out = Vector((center(a).x, center(a).y - 0.004, 0)).normalized()
        tl = tilt(a); R_ = (out * cos(tl) + Vector((0, 0, 1)) * sin(tl)); U_ = (Vector((0, 0, 1)) * cos(tl) - out * sin(tl))
        rr, hh = radial_h(a), height_h(a)
        ring = []
        for j in range(nb):
            u = j / nb
            b = 2 * PI * (u - 0.5); b = b - 0.32 * sin(b)      # u = 0.5 faces outwards; more vertices there
            e = 2 / power
            x, y = _sgn(cos(b), e), _sgn(sin(b), e)
            f = FOLDS[reg](u, v, math)
            nrm = Vector((cos(b) / rr, sin(b) / hh)).normalized()
            k = amp * (f - 0.75) * ss(-0.45, 0.25, cos(b)) + 0.0016 * sin(9 * a + 5 * b) * ss(0, 0.5, cos(b))
            xx = rr * x + nrm.x * k; yy = hh * y + nrm.y * k
            if cos(b) < 0:
                xx -= sink * (-cos(b))
            ring.append(c + R_ * xx + U_ * yy)
        P.append(ring); W.append([wfn(p) for p in ring])
    tube(ME, P, W, reg, tag, loop=True)


def w_neck(p):
    k = 0.60 * ss(1.485, 1.555, p.z) * (1 - 0.55 * ss(0.05, 0.12, p.y))
    return {"Chest": 1 - k, "Neck": k} if k > 1e-3 else {"Chest": 1.0}


def w_waist(p):
    k = ss(1.08, 1.16, p.z) * ss(-0.165, -0.10, p.x)
    return {"Hips": 1 - k, "Spine": k} if k > 1e-3 else {"Hips": 1.0}


def patch_band(ME, pts, nrm, sect, wfn, reg, tag, v=(0, 1), u=(0, 1)):
    """Sweep: pts, outward normals, sect(i) -> list of (out, side) offsets."""
    P = []; W = []
    m = len(pts)
    for i in range(m):
        T = (pts[min(i + 1, m - 1)] - pts[max(i - 1, 0)]).normalized()
        N = (nrm[i] - T * nrm[i].dot(T)).normalized(); B = T.cross(N)
        ring = [pts[i] + N * a + B * b for a, b in sect(i)]
        P.append(ring); W.append([wfn(p) for p in ring])
    tube(ME, P, W, reg, tag, u, v)


def sec_cloth(w, t, n, folds, amp, ph=0.0, back=0.0):
    """Flat cloth-bundle section: folded outer side, flat inner side. Returns [(out, side)]."""
    o = []
    for k in range(n):
        s = -1 + 2 * k / (n - 1)
        edge = (1 - s ** 4) ** 0.5 if abs(s) < 1 else 0.0
        o.append((t * edge + amp * edge * (abs(cos(PI * folds * s / 2 + ph)) - 0.6), s * w))
    for s in (0.75, 0.0, -0.75):
        o.append((-t * 0.7 - back, s * w))
    return o


def build_scarf_static(ME):
    # inner wrap: high, close to the neck
    wrap_ring(ME, "loop1",
              lambda a: Vector((0.094 * sin(a), 0.006 - 0.096 * cos(a) * (1.02 if cos(a) > 0 else 0.98), 1.520 - 0.008 * cos(a) + 0.004 * sin(2 * a + 1))),
              lambda a: 0.0265, lambda a: 0.031 + 0.003 * sin(a + 2), 0.0105, 64, 26, w_neck, lambda a: 0.15, "scarf_wrap", sink=0.004)
    # outer wrap: wider, sagging on the chest, lying on the shoulders
    wrap_ring(ME, "loop2",
              lambda a: Vector((0.116 * sin(a) + 0.004 * cos(a), 0.010 - (0.119 if cos(a) > 0 else 0.112) * cos(a), 1.483 - 0.022 * max(cos(a), 0) ** 2 + 0.006 * max(-cos(a), 0) + 0.006 * sin(a + 0.5))),
              lambda a: 0.0285 + 0.003 * max(cos(a), 0), lambda a: 0.034 + 0.005 * max(cos(a), 0) ** 2, 0.0115, 68, 26, w_neck,
              lambda a: 0.10 + 0.35 * abs(sin(a)) ** 2, "scarf_wrap", sink=0.006)
    # a turn of cloth pulled around both wraps at the back: the two tails come out below it
    pts = []; nr = []
    for i in range(17):
        t = -0.62 + i / 16 * 1.24                       # angle over the back of the wraps, from above to below
        ang = t * PI
        c = Vector((0.0, 0.121, 1.497))
        pts.append(c + Vector((0.010 * sin(ang), 0.0345 * cos(ang), -0.050 * sin(ang))))
        nr.append(Vector((0, cos(ang) / 0.0345, -sin(ang) / 0.050)).normalized())
    patch_band(ME, pts, nr, lambda i: sec_cloth(0.027 + 0.005 * abs(i / 8 - 1) ** 2, 0.0062, 13, 4, 0.0050, 0.15 * i, back=0.006), lambda p: w_neck(Vector((p.x, 0.12, p.z))), "wrap", "scarf_wrap")


def torso_sec(z, a, rx, ry, cy=0.004, power=2.5):
    e = 2 / power
    return Vector((rx * _sgn(sin(a), e), cy - ry * _sgn(cos(a), e), z))


KNOT = Vector((-0.186, 0.053, 1.040))


def build_sash_static(ME):
    KA = math.atan2(KNOT.x, -KNOT.y)
    def zc(a, lo, hi, sh):
        k = 0.5 + 0.5 * cos(a - KA - sh)
        return lerp(hi, lo, k ** 1.6)
    wrap_ring(ME, "belt1", lambda a: torso_sec(zc(a, 1.040, 1.088, 0.0), a, 0.1625, 0.1165),
              lambda a: 0.016, lambda a: 0.0265, 0.0055, 72, 20, w_waist, lambda a: 0.0, "sash_wrap", power=2.8, start=KA, sink=0.012)
    wrap_ring(ME, "belt2", lambda a: torso_sec(zc(a, 1.050, 1.064, 1.9) , a, 0.1655, 0.1195),
              lambda a: 0.016, lambda a: 0.0190, 0.0050, 72, 18, w_waist, lambda a: 0.0, "sash_wrap", power=2.8, start=KA, sink=0.014)
    # knot: folded body + a turn across it
    H = {"Hips": 1.0}
    out = Vector((-0.97, 0.22, 0)).normalized(); side = Vector((0.22, 0.97, 0)).normalized(); up = Vector((0, 0, 1))
    P = []; m, n = 18, 32
    for i in range(m):
        th = PI * (i + 0.45) / (m - 0.1)
        s = -cos(th); r = sin(th) ** 0.8
        ring = []
        for j in range(n):
            b = 2 * PI * j / n
            f = FOLDS["knot"](j / n, i / (m - 1), math)
            k = 1 + 0.30 * (f - 0.72) - 0.10 * exp(-(s / 0.3) ** 2)
            ring.append(KNOT + side * (0.049 * s) + out * (0.027 * r * k * cos(b) + 0.002) + up * ((0.0345 - 0.005 * s) * r * k * sin(b) - 0.004 * s))
        P.append(ring)
    tube(ME, P, [[H] * n for _ in range(m)], "knot", "sash_knot")
    pts = []; nr = []
    for i in range(19):
        a = lerp(-0.72, 0.72, i / 18) * PI
        pts.append(KNOT + out * (0.0295 * cos(a) + 0.002) + up * (0.0355 * sin(a)) + side * (-0.004 - 0.011 * sin(a)))
        nr.append((out * cos(a) + up * sin(a)).normalized())
    patch_band(ME, pts, nr, lambda i: sec_cloth(0.0165 + 0.004 * abs(i / 9 - 1) ** 2, 0.0055, 11, 3, 0.0042, 0.10 * i, back=0.004), lambda p: H, "knot", "sash_knot", u=(0.1, 0.9))
    # two gathered throats: pleated cuffs that lead from the knot into the loose ends
    for piece, w in (("SashA", 0.030), ("SashB", 0.028)):
        dv, ac, nn = frame(piece); s0 = Vector(rig_spec.CLOTH_CHAINS[piece]["start"])
        PP = []
        for i, (t, kw, kt) in enumerate(((-0.004, 0.75, 0.010), (0.010, 0.92, 0.0115), (0.021, 1.0, 0.0108), (0.027, 1.03, 0.0095), (0.0285, 0.99, 0.0078), (0.022, 0.93, 0.0070))):
            ring = []
            for j in range(20):
                b = 2 * PI * j / 20
                ring.append(s0 + dv * (t + 0.0012 * sin(3 * b)) + ac * (w * kw * _sgn(cos(b), 0.8)) + nn * (kt * _sgn(sin(b), 0.8) * (1 + 0.16 * cos(5 * b))))
            PP.append(ring)
        tube(ME, PP, [[H] * 20 for _ in PP], "knot", "sash_knot", u=(0, 1), v=(0.0, 0.3))


def tail_y(x):
    """y of the pinned tail edge (both tails) at x, smoothed over the middle."""
    d = rig_spec.CLOTH_CHAINS["TailL"]; k = -d["across"][1] / d["across"][0]
    return d["start"][1] - k * (math.sqrt(x * x + 0.02 ** 2) - d["start"][0])


def build_yoke(ME):
    H = {"Hips": 1.0}
    zc = rig_spec.CLOTH_CHAINS["TailL"]["start"][2] + 0.003
    X1 = 0.142; n = 41
    P = []
    for i in range(n):
        s = -1 + 2 * i / (n - 1); x = X1 * s
        y = tail_y(x); dy = (tail_y(x + 1e-3) - tail_y(x - 1e-3)) / 2e-3
        o = Vector((-dy, 1, 0)).normalized()
        e = 1 - 0.28 * ss(0.90, 1.0, abs(s)); hi = 0.0245 * e; lo = 0.0235 * e + 0.007 * exp(-(x / 0.03) ** 2)
        c = Vector((x, y, zc)); f = 0.0105 * (1 - 0.35 * ss(0.93, 1, abs(s)))
        sec = [(-0.050, hi * 0.9), (-0.012, hi * 0.98), (f * 0.35, hi), (f * 0.95, hi * 0.985), (f * 1.25, hi * 0.90), (f * 1.2, hi * 0.80), (f, hi * 0.74),
               (f * 1.04, hi * 0.3), (f * 1.04, -lo * 0.3), (f, -lo * 0.74), (f * 1.2, -lo * 0.80), (f * 1.25, -lo * 0.90), (f * 0.95, -lo * 0.985), (f * 0.35, -lo), (-0.0055, -lo * 0.98), (-0.0065, -lo * 0.5), (-0.050, -lo * 0.4)]
        P.append([c + o * a + Vector((0, 0, b)) for a, b in sec])
    # section arc length -> u so that the tooling sits on the outer face
    tube_u(ME, P, H, "leather", "yoke")
    def on(x, z, off):
        y = tail_y(x); dy = (tail_y(x + 1e-3) - tail_y(x - 1e-3)) / 2e-3
        o = Vector((-dy, 1, 0)).normalized()
        return Vector((x, y, zc + z)) + o * (0.0108 + off), o
    for sx in (1, -1):
        for x in (0.040, 0.108, 0.131):
            for z in ((0.0, ) if x < 0.1 else (0.011, -0.011)):
                p, o = on(sx * x, z, 0.0)
                strand(ME, [p - o * 0.002, p + o * 0.0012, p + o * 0.0030, p + o * 0.0038], [0.0050, 0.0050, 0.0034, 0.0012], 8, lambda i: H, "gold", "yoke")
    # steel plates with a rolled brass rim: one in the centre, one on each tail
    for cx, w, h in ((0.0, 0.021, 0.0285), (0.073, 0.0185, 0.0165), (-0.073, 0.0185, 0.0165)):
        N_ = 24
        def outline(k, off, grow):
            r = []
            for j in range(N_):
                a = 2 * PI * j / N_
                q = (abs(cos(a)) ** 1.5 + abs(sin(a)) ** 1.5) ** (-1 / 1.5)      # soft diamond
                r.append(on(cx + (w + grow) * k * q * cos(a), (h + grow) * k * q * sin(a), off)[0])
            return r
        tube(ME, [outline(1, -0.006, 0), outline(1, 0.0022, 0), outline(0.90, 0.0030, 0), outline(0.55, 0.0050, 0), outline(0.16, 0.0072, 0)], [[H] * N_] * 5, "steel", "yoke")
        ring = outline(1, 0.0016, 0.0005); RR = []
        for j in range(N_):
            T = (ring[(j + 1) % N_] - ring[j - 1]).normalized(); o = on(ring[j].x, 0, 0)[1]; S_ = T.cross(o).normalized()
            RR.append([ring[j] + (o * cos(b) + S_ * sin(b)) * 0.0021 for b in (2 * PI * k / 6 for k in range(6))])
        tube(ME, RR, [[H] * 6] * N_, "gold", "yoke", loop=True)
        p, o = on(cx, 0, 0.0066)
        strand(ME, [p, p + o * 0.002, p + o * 0.0034], [0.0042, 0.0038, 0.0014], 8, lambda i: H, "gold", "yoke")


def tube_u(ME, P, w, reg, tag):
    """tube() with u from the section arc length, centred on the outer face."""
    m, n = len(P), len(P[0]); mid = P[m // 2]
    zz = [p.z for p in mid]; z0 = (zz[7] + zz[8]) / 2
    acc = [0.0]
    for j in range(n):
        acc.append(acc[-1] + (mid[(j + 1) % n] - mid[j]).length)
    c = (acc[7] + acc[8]) / 2; W = REG[reg][2][0]
    us = [min(max(0.5 - (a - c) / W, 0.0), 1.0) for a in acc]
    vv = [p for r in P for p in r]; f = []; uv = []
    for i in range(m - 1):
        for j in range(n):
            j2 = (j + 1) % n
            f.append((i * n + j, i * n + j2, (i + 1) * n + j2, (i + 1) * n + j))
            uv.append([UV(reg, us[j], i / (m - 1)), UV(reg, us[j + 1], i / (m - 1)), UV(reg, us[j + 1], (i + 1) / (m - 1)), UV(reg, us[j], (i + 1) / (m - 1))])
    for i, rev in ((0, 1), (m - 1, 0)):
        c0 = len(vv); vv.append(sum(P[i], Vector()) / n)
        for j in range(n):
            j2 = (j + 1) % n
            f.append((c0, i * n + j2, i * n + j) if rev else (c0, i * n + j, i * n + j2))
            q = UV(reg, us[j], 0.02); q2 = UV(reg, us[j + 1], 0.02); q0 = UV(reg, 0.5, 0.06)
            uv.append([q0, q2, q] if rev else [q0, q, q2])
    ME.part(vv, [w] * len(vv), f, uv, REG[reg][0], tag)


# ================================================================================================ build
def build_geometry():
    ME = Mesh()
    for piece in rig_spec.CLOTH_CHAINS:
        build_strip(ME, piece)
    fringe_wool(ME, "ScarfA"); fringe_wool(ME, "ScarfB")
    for piece in ("SashA", "SashB"):
        for u in (0.07, 0.285, 0.5, 0.715, 0.93):
            tassel(ME, piece, u, 0.85, cord=0.005)
    for piece in ("TailL", "TailR"):
        tassel(ME, piece, 0.5, 1.15, regs=("gold", "tfloss"), cord=0.006)
    build_scarf_static(ME); build_sash_static(ME); build_yoke(ME)
    return ME


def build(arm, name="OutfitMesh", verbose=False):
    """Create the skinned outfit for armature object `arm`; returns the mesh object."""
    ME = build_geometry()
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(p) for p in ME.v], [], ME.f)
    me.update()
    for m in make_materials():
        me.materials.append(m)
    me.polygons.foreach_set("material_index", ME.m)
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    lay = me.uv_layers.new(name="UVMap")
    lay.data.foreach_set("uv", [c for f in ME.uv for q in f for c in q])
    me.update()
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    used = {k for w in ME.w for k in w}
    groups = {b.name: obj.vertex_groups.new(name=b.name) for b in arm.data.bones if b.name in used}
    for i, w in enumerate(ME.w):
        t = sum(w.values())
        for k, x in w.items():
            groups[k].add([i], x / t, 'REPLACE')
    obj.parent = arm
    mod = obj.modifiers.new("Armature", 'ARMATURE'); mod.object = arm
    if verbose:
        print("OutfitMesh: %d verts, %d tris" % (len(me.vertices), sum(len(p.vertices) - 2 for p in me.polygons)))
        for k, v in ME.stats.items():
            print("   %-12s %6d tris" % (k, v))
    build.tags = ME.tagv
    return obj


# ================================================================================================ tests / main
def pose_cloth(arm, kind):
    """Move the cloth bones like the game does: particle positions on a curved surface, rotations from coarse central
    differences between neighbouring particles (not from the analytic surface)."""
    def sweep_pt(piece, row, col):
        d = rig_spec.CLOTH_CHAINS[piece]; dv, ac, n = frame(piece)
        p0 = rig_spec.cloth_point(piece, 1, 2); s = (row - 1) * d["seg"]; L = (d["rows"] - 1) * d["seg"]
        w = lerp(d["width"], d["width_end"], (row - 1) / (d["rows"] - 1)) * (col - 2) / 2
        y, z, x = p0.y, p0.z, p0.x; N = 60; ds = s / N; T = None
        for k in range(N + 1):
            q = k * ds / L
            if kind == "swept":      # blown backwards, S curve
                th = 1.45 * ss(0, 0.35, q) + 0.55 * sin(q * 7.5) * ss(0.25, 0.6, q)
            else:                    # twisted + curled up strongly
                th = 2.3 * ss(0, 0.9, q)
            T = Vector((0.10 * sin(4 * q) * (1 if p0.x > 0 else -1), sin(th), -cos(th))).normalized()
            if k < N:
                x += T.x * ds; y += T.y * ds; z += T.z * ds
        A = (ac - T * ac.dot(T)).normalized(); B = T.cross(A)
        q = s / L; tw = (0.5 * sin(5 * q) if kind == "swept" else 2.2 * ss(0.05, 1, q)) * (1 if p0.x >= 0 else -1)
        bend = 0.0 if kind == "swept" else 0.25
        return Vector((x, y, z)) + (A * cos(tw) + B * sin(tw)) * w + (B * cos(tw) - A * sin(tw)) * bend * abs(w) * ss(0, 0.3, q)
    for piece, d in rig_spec.CLOTH_CHAINS.items():
        R, C = d["rows"], d["cols"]
        rest = {(r, c): rig_spec.cloth_point(piece, r, c) for r in range(1, R + 1) for c in range(1, C + 1)}
        pos = {k: sweep_pt(piece, *k) for k in rest}
        def fr(P, r, c):
            dn = P[min(r + 1, R), c] - P[max(r - 1, 1), c]; ac = P[r, min(c + 1, C)] - P[r, max(c - 1, 1)]
            dn.normalize(); nn = dn.cross(ac).normalized(); ac = nn.cross(dn)
            return Matrix((ac, dn, nn)).transposed()
        for (r, c), p in pos.items():
            M = Matrix.Translation(p) @ (fr(pos, r, c) @ fr(rest, r, c).transposed()).to_4x4() if r > 1 else Matrix.Translation(p)
            pb = arm.pose.bones[f"{piece}.{r}.{c}"]
            B = pb.bone.matrix_local; rp = Matrix.Translation(rest[r, c])
            pb.matrix_basis = B.inverted() @ (M @ rp.inverted() @ B)
    bpy.context.view_layer.update()


def reset_pose(arm):
    for pb in arm.pose.bones:
        pb.matrix_basis = Matrix.Identity(4)
    bpy.context.view_layer.update()


def eval_bvh(obj):
    from mathutils.bvhtree import BVHTree
    e = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()); m = e.to_mesh()
    vs = [v.co.copy() for v in m.vertices]; ps = [tuple(p.vertices) for p in m.polygons]
    e.to_mesh_clear()
    return vs, ps, BVHTree.FromPolygons(vs, ps)


def check_fit(char, obj, label):
    """Report intersections between loose cloth and body, and between the cloth pieces."""
    from mathutils.bvhtree import BVHTree
    vs, ps, tree = eval_bvh(char); vo, po, _ = eval_bvh(obj); tags = build.tags
    res = {}
    T = {}
    for tg in rig_spec.CLOTH_CHAINS:
        F = [p for p in po if tags[p[0]] == tg]
        T[tg] = (BVHTree.FromPolygons(vo, F), F)
    for tg, (t, F) in T.items():
        hit = t.overlap(tree)
        pts = [sum((vo[i] for i in F[a]), Vector()) / 4 for a, _ in hit]
        md = min(tree.find_nearest(v)[3] for v, g in zip(vo, tags) if g == tg)
        res[tg] = (len(hit), round(md * 1000, 1), [tuple(round(c, 3) for c in p) for p in pts[:3]])
    keys = list(T)
    pair = {(a, b): len(T[a][0].overlap(T[b][0])) for i, a in enumerate(keys) for b in keys[i + 1:]}
    print("FIT", label); [print("   ", k, "hits/min mm:", v) for k, v in res.items()]
    print("    cloth/cloth:", {k: v for k, v in pair.items() if v})


def smooth_report(obj, label):
    """Largest bend between successive rows of each strip (deg); a kinked skin shows large isolated values."""
    vo, po, _ = eval_bvh(obj); off = 0; nc = len(COLS)
    for piece in rig_spec.CLOTH_CHAINS:
        nr = (44 if "Scarf" in piece else 36) + 4
        ang = []
        for j in range(nc):
            pts = [vo[off + i * nc + j] for i in range(nr - 3)]
            d = [(b - a) for a, b in zip(pts, pts[1:])]
            ang += [math.degrees(a.angle(b)) for a, b in zip(d, d[1:])]
        print("   ", label, piece, "max bend per row %.1f deg, mean %.1f" % (max(ang), sum(ang) / len(ang)))
        off += 2 * nr * nc


def _character(arm):
    """The body for fitting / previews only; untextured, so that no texture bake of the character is started."""
    import character, inspect
    kw = {"textured": False} if "textured" in inspect.signature(character.build).parameters else {}
    return character.build(arm, **kw)


def _main():
    import render_util, character
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    fast = "fast" in args
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if "tex" in args:
        make_textures(True)
    arm = rig_spec.build_armature(); char = _character(arm); obj = build(arm, verbose=True)
    rd = os.path.join(_HERE, "renders", "outfit"); os.makedirs(rd, exist_ok=True)
    sc = bpy.context.scene; sc.view_settings.view_transform = "Standard"; sc.view_settings.exposure = -0.35
    R = lambda n, c, t, **k: render_util.render_from(os.path.join(rd, n + ".png"), c, t, res=k.pop("res", (640, 540)), samples=k.pop("samples", 14), **k)
    want = [a for a in args if a not in ("fast", "tex", "nor")]
    def shot(n, c, t, **k):
        if not want or any(n.startswith(w) for w in want):
            R(n, c, t, **k)
    check_fit(char, obj, "rest (T-pose)")
    character.set_pose(arm, character.POSES["armsdown"])
    check_fit(char, obj, "arms down")
    if "nor" not in args:
        shot("full_front", (0.3, -3.1, 1.3), (0, 0, 0.92), lens=45); shot("full_back", (-0.5, 3.1, 1.3), (0, 0, 0.92), lens=45)
        shot("full_right", (-3.1, -0.3, 1.2), (0, 0.05, 0.92), lens=45); shot("full_left", (3.1, 0.5, 1.2), (0, 0.05, 0.92), lens=45)
        shot("full_below", (-0.8, 1.6, -0.9), (0, 0.05, 0.95), lens=40)
        reset_pose(arm)
        shot("cu_neck_f", (0.25, -0.95, 1.72), (0, 0, 1.49), lens=50); shot("cu_neck_b", (-0.3, 1.0, 1.75), (0, 0.06, 1.46), lens=50)
        shot("cu_hip", (-0.95, 0.15, 1.12), (-0.15, 0.04, 0.97), lens=50); shot("cu_waist_f", (-0.45, -0.95, 1.2), (0, 0, 1.03), lens=50)
        shot("cu_yoke", (0.25, 0.95, 1.05), (0, 0.1, 0.90), lens=45)
        shot("cu_yoke_under", (0.1, 0.65, 0.55), (0, 0.13, 0.93), lens=45)
        shot("cu_scarfend", (0.0, 0.85, 0.95), (0.02, 0.2, 0.86), lens=60); shot("cu_sashend", (-0.95, 0.35, 0.65), (-0.24, 0.07, 0.62), lens=60)
        shot("cu_tailend", (0.12, 0.9, 0.55), (0.03, 0.2, 0.58), lens=50); shot("cu_lining", (0.05, -0.75, 0.55), (0.05, 0.2, 0.62), lens=45)
        for pn, c in (("overhead", (-0.9, 1.9, 1.9)), ("crouch", (-1.7, 1.7, 1.1)), ("run", (1.6, 1.9, 1.3))):
            character.set_pose(arm, character.POSES[pn]); shot("body_" + pn, c, (0, 0.05, 1.15 if pn != "crouch" else 0.95), lens=42)
        reset_pose(arm)
        for kind in ("swept", "twisted"):
            pose_cloth(arm, kind); smooth_report(obj, kind)
            shot(f"pose_{kind}_side", (-2.6, 0.9, 1.3), (0, 0.4, 1.15), lens=42); shot(f"pose_{kind}_back", (1.0, 2.6, 1.7), (0, 0.35, 1.2), lens=42)
            shot(f"pose_{kind}_cu", (0.9, 1.0, 1.75), (0.06, 0.45, 1.45), lens=45)
    reset_pose(arm)
    render_util.cleanup_preview()
    if want or fast:
        return
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(_HERE, "outfit.blend"))
    glb = os.path.join(_HERE, "out_outfit", "outfit_test.glb")
    bpy.ops.object.select_all(action='DESELECT'); arm.select_set(True); obj.select_set(True)
    bpy.ops.export_scene.gltf(filepath=glb, export_format='GLB', export_yup=True, use_selection=True, export_tangents=False)
    verify(glb)


def verify(glb):
    import json, struct
    b = open(glb, "rb").read(); n = struct.unpack("<I", b[12:16])[0]; J = json.loads(b[20:20 + n])
    print("GLB %.1f MB, images:" % (len(b) / 1e6), [(i.get("name"), i["mimeType"]) for i in J["images"]])
    for m in J["materials"]:
        print("   ", m["name"], {k: v for k, v in m.items() if k not in ("name", "extensions")})
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=glb)
    o = next(x for x in bpy.data.objects if x.type == 'MESH' and x.name.startswith("OutfitMesh"))
    a = next(x for x in bpy.data.objects if x.type == 'ARMATURE')
    me = o.data; names = {g.index: g.name for g in o.vertex_groups}
    mx = 0; bad = 0; mixed = 0; usedn = set()
    for v in me.vertices:
        g = [(names[x.group], x.weight) for x in v.groups if x.weight > 1e-5]
        mx = max(mx, len(g)); bad += abs(sum(w for _, w in g) - 1) > 0.01
        pc = {k.split(".")[0] for k, _ in g}; usedn |= {k for k, _ in g}
        mixed += len(pc) > 1 and not pc <= {"Hips", "Spine", "Chest", "Neck"}
    print("REIMPORT tris", sum(len(p.vertices) - 2 for p in me.polygons), "verts", len(me.vertices), "mats", [m.name for m in me.materials],
          "max influences", mx, "non-normalised", bad, "verts mixing pieces", mixed)
    cb = set(rig_spec.cloth_bone_names())
    print("cloth bones", len(cb), "missing in rig", len(cb - set(a.data.bones.keys())), "without vertices", sorted(cb - usedn), "static bones", sorted(usedn - cb))


if __name__ == "__main__":
    _main()
