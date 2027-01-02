"""Seven scabbards, one per weapon: high-poly relief -> baked low-poly glb.

    python3 scabbards.py [names...] [--px 2048] [--fast] [--noexport]   ->  assets/models/scabbard_<weapon>.glb

Same coordinates as the weapons: origin = grip centre, blade along +Z, edge towards -Y, flats +-X. Put under the Sheath.L bone
with the same transform as the sheathed hilt, every scabbard sits exactly on its sword. There +X points at the hip, so -X is
the outer face that the player sees, -Y is the front / lower edge and +Y the rear / upper edge.
Every shape starts from the real blade mesh: cavity = the widest blade section that has to pass + CLR, outside = cavity + wall.
The straps end in loops on the sword belt (BELT = its outer surface on the knight's left hip).
Why each one looks the way it does: docs/SCABBARDS.md. Kit and base materials: weapons/swordkit.py, weapons/mats.py."""
import bpy, os, sys, math, time
import numpy as np
BL = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(BL, 'weapons'))
import swordkit as K
from swordkit import *
from mats import *
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from scipy.interpolate import PchipInterpolator as Pc, CubicSpline
from scipy.ndimage import gaussian_filter1d, maximum_filter1d
MODELS = os.path.normpath(os.path.join(BL, '..', 'assets', 'models'))
SRC = dict(sword='sword.glb', knife='knife.glb', **{k: f'weapons/{k}.glb' for k in ('longsword', 'katana', 'falchion', 'rapier', 'gladius')})
CLR = .0015                                                   # play between blade and wall
# distance between belt and scabbard added to the bone position. The game attaches weapon and scabbard with identity, so it is 0;
# if the game ever moves both outwards (position.x = -SHIFT), set the same number here and rebuild, then the loops meet the belt again
SHIFT = dict(sword=0., longsword=0., katana=0., falchion=0., rapier=0., gladius=0., knife=0.)
UP = np.array([-.046, .423, -.905])                           # "up" in the world, seen from the scabbard at rest
_belt = Pc([-.10, -.08, -.06, -.04, -.02, 0, .02, .04, .06, .08, .10], [.060, .044, .023, .020, .018, .018, .021, .028, .040, .068, .110])


def belt(w, y, k=0., off=.0012):
    """point on the outer surface of the sword belt at edge position y, k metres above its centre line"""
    p = np.array([0, y, .074 + .466 * y]) + UP * k; p[0] = float(_belt(y)) + SHIFT[w] - off; return p


# ================================================================== the blade decides the shape
def load_weapon(name):
    bpy.ops.import_scene.gltf(filepath=f'{MODELS}/{SRC[name]}'); V, T, o = [], [], 0
    for ob in list(bpy.context.selected_objects):
        if ob.type == 'MESH':
            me = ob.data; me.calc_loop_triangles(); v = np.array([ob.matrix_world @ q.co for q in me.vertices]); V.append(v); T.append(np.array([t.vertices for t in me.loop_triangles]) + o); o += len(v)
        bpy.data.objects.remove(ob, do_unlink=True)
    return np.concatenate(V), np.concatenate(T)


def slices(V, T, zs):
    E = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]); A, B = V[E[:, 0]], V[E[:, 1]]; out = []
    for z in zs:
        c = (A[:, 2] - z) * (B[:, 2] - z) < 0; t = (z - A[c, 2]) / (B[c, 2] - A[c, 2]); P = A[c] + t[:, None] * (B[c] - A[c]); out.append((P[:, 1].min(), P[:, 1].max(), P[:, 0].max()))
    return np.array(out).T


class Axis:
    """centre line cy(z), outer half width hy(z), outer half thickness hx(z); sections stand square to the centre line"""
    def __init__(s, name, zb, wall=(.0036, .0042), end=.012, p=2.5, curve=None, minw=.0075):
        V, T = s.V, s.T = load_weapon(name); s.name, s.p, s.wall = name, p, wall; s.tip = V[:, 2].max(); z = np.arange(zb, s.tip - .0004, .0015); a, b, x = slices(V, T, z)
        if curve:                                             # one arc all along: fit the centre line, then cover the widest offset
            k = np.polyfit(z[z < s.tip - .05], ((a + b) / 2)[z < s.tip - .05], 3); s.cy = lambda q: np.polyval(k, q); cs = 1 / np.sqrt(1 + np.polyval(np.polyder(k), z) ** 2)
            h = np.maximum(np.abs(a - s.cy(z)), np.abs(b - s.cy(z))) * cs; h = np.maximum.accumulate(h[::-1])[::-1]
        else:                                                 # everything nearer the tip has to pass the mouth
            a = np.minimum.accumulate(a[::-1])[::-1]; b = np.maximum.accumulate(b[::-1])[::-1]; c = gaussian_filter1d((a + b) / 2, 8, mode='nearest'); s.cy = lambda q: np.interp(q, z, c)
            h = np.maximum(b - c, c - a)
        x = np.maximum.accumulate(x[::-1])[::-1]; s.end = s.tip + end; g = lambda A, n: np.maximum(gaussian_filter1d(maximum_filter1d(A, 2 * n + 1, mode='nearest'), n * .6, mode='nearest'), A)
        zz = np.concatenate([z, [s.tip + .0005, s.end]]); H = np.concatenate([np.maximum(g(h, 5) + CLR + wall[1], minw), [minw, minw * .72]]); X = np.concatenate([g(x, 6) + CLR * .8 + wall[0]] + [[x[-8:].max() + wall[0] + .0008] * 2])
        s.hy = lambda q: np.interp(q, zz, H); s.hx = lambda q: np.interp(q, zz, X); s.bvh = BVHTree.FromPolygons([Vector(v) for v in V], [tuple(map(int, t)) for t in T]); s.zb = zb

    def frame(s, z):
        d = (s.cy(z + 1e-3) - s.cy(z - 1e-3)) / 2e-3; n = np.sqrt(1 + d * d); return s.cy(z), np.stack([z * 0, 1 / n, -d / n], -1)

    def at(s, z, b=0., out=0., side=-1):
        """point at height z, b along the width, `out` above the outer (side -1) or inner (side 1) face"""
        z = np.float64(z); c, B = s.frame(z); v = np.clip(abs(b) / s.hy(z), 0, 1); x = s.hx(z) * (1 - v ** s.p) ** (1 / s.p); return np.array([side * (x + out), c, z]) + B * b

    def edge(s, z, sgn, out=0.): z = np.float64(z); c, B = s.frame(z); return np.array([0, c, z]) + B * sgn * (s.hy(z) + out)

    def mouth(s, zlo, zhi):
        """height of the scabbard rim over the width, so that it follows the underside of the guard"""
        ys = np.linspace(-1.15, 1.15, 93); top = []
        for v in ys:
            m = zlo
            for sd in (-1, 1):
                for f in (.55, .8, 1.0):
                    vv = np.clip(abs(v), 0, 1); x = s.hx(zhi) * f * (1 - vv ** s.p) ** (1 / s.p) + .0005; h = s.bvh.ray_cast(Vector((sd * x, s.cy(zhi) + v * (s.hy(zhi) + .001), zhi + .02)), Vector((0, 0, -1)), .2)
                    if h[0] and h[0].z < zhi + .0005: m = max(m, h[0].z)
            top.append(m)
        t = np.array(top); t = np.maximum(t, t[::-1]) if s.name in ('sword', 'longsword', 'gladius', 'rapier', 'katana') else t; t = np.maximum(gaussian_filter1d(maximum_filter1d(t, 7, mode='nearest'), 2.5, mode='nearest'), gaussian_filter1d(t, 1)) + .0004
        s.zm = t.min(); s.zmax = t.max(); return lambda v, o=None: np.interp(v, ys, t) - s.zm


POLE = None
COARSE = float(os.environ.get('SCAB_COARSE', 1))               # >1: thinner high-poly grids for quick looks
def collar(ax, rows, g=None, center=0.):
    """ring-grid surface around the scabbard. rows: (z, grow or POLE[, weight of g[, p]]); g(v, outer) moves rows along z"""
    Z = np.array([r[0] for r in rows], float); k = np.array([0. if r[1] is None else 1. for r in rows]); G = np.array([rows[i][1] if rows[i][1] is not None else rows[1 if i == 0 else -2][1] for i in range(len(rows))], float)
    W = np.array([r[2] if len(r) > 2 and r[2] is not None else 0. for r in rows], float); PP = np.array([r[3] if len(r) > 3 else ax.p for r in rows], float); idx = np.arange(len(rows)); it = lambda A, t: np.interp(t, idx, A)
    # th runs evenly along the circumference (a plain super-ellipse angle would leave the middle of the flats coarse)
    zm_ = np.float64(Z[1:-1].mean()); q = np.linspace(0, TAU, 4001); e0 = 2 / ax.p; c0, s0 = np.cos(q), np.sin(q); ar = np.concatenate([[0], np.cumsum(np.hypot(np.diff(ax.hx(zm_) * np.sign(c0) * np.abs(c0) ** e0), np.diff(ax.hy(zm_) * np.sign(s0) * np.abs(s0) ** e0)))]); ar *= TAU / ar[-1]
    def co(t, th):
        t = np.asarray(t, float); e = 2 / it(PP, t); th = np.interp(th, ar, q); c, s_ = np.cos(th), np.sin(th); cx = np.sign(c) * np.abs(c) ** e; v = np.sign(s_) * np.abs(s_) ** e; z = it(Z, t)
        if g is not None: z = z + it(W, t) * g(v, c < 0)
        return z, v, cx, it(k, t), it(G, t)
    def f(t, th):
        z, v, cx, kk, gr = co(t, th); cy, B = ax.frame(z); b = v * (ax.hy(z) + gr) * kk; P = B * b[..., None]; P[..., 0] += cx * (ax.hx(z) + gr) * kk; P[..., 1] += cy; P[..., 2] += z; return P
    def loc(t, th): z, v, cx, kk, gr = co(t, th); return z, v * (ax.hy(z) + gr), v, np.cos(th) < 0
    f.n = len(rows) - 1; f.loc = loc; return f


def sheet(pts, bdir, w, t, p=5., res=300):
    """like ribbon, but the width direction is given along the way (panels between two edges that are not parallel)"""
    S = np.linspace(0, 1, res); ch = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]); ch /= ch[-1]; C = Pc(ch, np.array(pts))(S); B = unit(np.stack([np.interp(S, ch, np.array(bdir, float)[:, i]) for i in range(3)], -1)); T = unit(np.gradient(C, axis=0)); N = unit(np.cross(B, T)); N = np.where(N[:, :1] > 0, -N, N)
    L = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(C, axis=0), axis=1))]); Ln = L / L[-1]; e = 2 / p; it = lambda M, s: np.stack([np.interp(s, Ln, M[:, c]) for c in range(3)], -1)
    def f(s, th):
        s = np.asarray(s, float); c, q = np.cos(th), np.sin(th); cap = np.sqrt(np.clip(1 - (1 - np.minimum(np.minimum(s, 1 - s) * L[-1] / .0010, 1)) ** 2, 0, 1)); return it(C, s) + it(N, s) * (t / 2 * cap * np.sign(c) * np.abs(c) ** e)[..., None] + it(B, s) * (w(s) / 2 * np.minimum(.6 + .4 * cap, cap * 3) * np.sign(q) * np.abs(q) ** e)[..., None]
    f.n = 1; f.arc = arcmap(w(.5), t, p); f.L = L[-1]; f.loc = lambda s, th: (s * L[-1], w(s) / 2 * np.sign(np.sin(th)) * np.abs(np.sin(th)) ** e, np.cos(th) > 0); return f


def arcmap(w, t, p):
    """(even angle, super-ellipse angle): without it a flat strap would get hardly any grid points in the middle of its face"""
    q = np.linspace(0, TAU, 6001); e = 2 / p; c, s = np.cos(q), np.sin(q); ar = np.concatenate([[0], np.cumsum(np.hypot(np.diff(t * np.sign(c) * np.abs(c) ** e), np.diff(w * np.sign(s) * np.abs(s) ** e)))]); return ar * TAU / ar[-1], q


def unit(a): return a / np.maximum(np.linalg.norm(a, axis=-1, keepdims=True), 1e-12)


def ribbon(pts, nrm, w, t, p=5., res=500, smooth=True):
    """strap with outer normals nrm; w, t = width and thickness (numbers or functions of the position 0..1). th 0 = outer face"""
    pts = np.array(pts, float); nrm = np.array(nrm, float); ch = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1) ** .6)]); ch /= ch[-1]; S = np.linspace(0, 1, res)
    C = CubicSpline(ch, pts)(S) if smooth and len(pts) > 2 else np.stack([np.interp(S, ch, pts[:, i]) for i in range(3)], -1); N = np.stack([np.interp(S, ch, nrm[:, i]) for i in range(3)], -1)
    T = unit(np.gradient(C, axis=0)); N = unit(N - T * (N * T).sum(-1, keepdims=True)); B = np.cross(T, N); L = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(C, axis=0), axis=1))]); Ln = L / L[-1]
    fw = w if callable(w) else (lambda s: s * 0 + w); ft = t if callable(t) else (lambda s: s * 0 + t); it = lambda M, s: np.stack([np.interp(s, Ln, M[:, c]) for c in range(3)], -1); e = 2 / p
    def f(s, th):
        s = np.asarray(s, float); c, q = np.cos(th), np.sin(th); cap = np.sqrt(np.clip(1 - (1 - np.minimum(np.minimum(s, 1 - s) * L[-1] / .0008, 1)) ** 2, 0, 1)); return it(C, s) + it(N, s) * (ft(s) / 2 * cap * np.sign(c) * np.abs(c) ** e)[..., None] + it(B, s) * (fw(s) / 2 * np.minimum(.6 + .4 * cap, cap * 3) * np.sign(q) * np.abs(q) ** e)[..., None]
    f.n = 1; f.arc = arcmap(float(fw(np.float64(.5))), float(ft(np.float64(.5))), p); f.L = L[-1]; f.loc = lambda s, th: (s * L[-1], fw(s) / 2 * np.sign(np.sin(th)) * np.abs(np.sin(th)) ** e, np.cos(th) > 0); return f


def ring(c, R, r, u, v, squash=1.):
    """closed wire ring in the plane u, v; its two ends hide in each other at -u"""
    c, u, v = (np.array(q, float) for q in (c, u, v)); n = np.cross(u, v)
    def f(t, th):
        a = math.pi + (np.asarray(t, float) * 1.03 - .015) * TAU; rr = r * np.sqrt(np.clip(1 - (1 - np.minimum(np.minimum(t, 1 - t) / .01, 1)) ** 2, 0, 1)); d = np.cos(a)[..., None] * u + np.sin(a)[..., None] * v
        cc = c + np.cos(a)[..., None] * u * R + np.sin(a)[..., None] * v * R * squash; return cc + d * (rr * np.cos(th))[..., None] + n * (rr * np.sin(th))[..., None]
    f.n = 1; return f


class P2(Part):
    """Part with its island cut into pieces along the length (splits = low ring indices) and texel weights per ring interval"""
    def __init__(s, name, f, mat, low_t, low_th, res=.0003, disp=None, dens=1., fit=1.01, splits=(), uw=None, ext=None, nmax=3600, hard='01', rth=None):
        res, rth = res * COARSE, (rth or res) * COARSE
        if hasattr(f, 'arc'):
            f0, d0, (ar, sa) = f, disp, f.arc; low_th = list(np.degrees(np.interp(np.radians(low_th) % TAU, sa, ar))) if not np.isscalar(low_th) else low_th; og = lambda th: np.interp(np.asarray(th) % TAU, ar, sa); f = lambda t, th: f0(t, og(th)); f.n = f0.n; disp = (lambda P, N, t, th: d0(P, N, t, og(th))) if d0 else None
        q = np.linspace(0, f.n, 900); hh = np.linspace(0, TAU, 90, endpoint=False); G = f(*np.meshgrid(q, hh, indexing='ij')); al = np.linalg.norm(np.diff(G, axis=0), axis=-1).max(1).sum(); pr = np.linalg.norm(np.roll(G, -1, 1) - G, axis=-1).sum(1).max()
        super().__init__(name, f, mat, low_t, low_th, int(np.clip(al / res, 60, nmax)), int(np.clip(pr / rth, 48, 900)), disp, dens, fit); s.hardcap = hard; n = len(s.U)
        d = np.diff(s.U) * (1 if uw is None else np.array([uw.get(i, 1.) for i in range(n - 1)])); L = s.size[0] * d.sum(); s.U = np.concatenate([[0], np.cumsum(d)]) / d.sum(); cut = [0] + list(splits) + [n - 1]
        s.islands = [dict(i=(a, b), j=(0, s.LP.shape[1]), size=(L * (s.U[b] - s.U[a]), s.size[1])) for a, b in zip(cut[:-1], cut[1:])]
        if ext: s.ext, s.maxd = ext, ext * 2.2


# ================================================================== relief helpers
def gr(x, c, w): return np.exp(-((x - c) / w) ** 2)
def frac(x): return x - np.floor(x)

def stitches(L, b, b0, pitch=.0040, seed=0):
    """saddle stitch along L at b = b0: (height, thread mask, hole mask)"""
    u = frac(L / pitch) - .5; e = (u / .36) ** 2 + ((b - b0 - u * .0005) / .00050) ** 2; h = np.sqrt(np.clip(1 - e, 0, 1)); hole = np.exp(-((np.abs(u) - .5) / .09) ** 2 - ((b - b0) / .00045) ** 2); return .00042 * h - .0005 * hole - .00022 * gr(b, b0, .0009) * (h <= 0), sstep(0, .25, h), hole

def lattice(z, b, pz, pb, w=.0004):
    """diamond lattice: (line mask, cell centre distance u, v in metres)"""
    a = z / pz + b / pb; c = z / pz - b / pb; l = np.maximum(gr(np.abs(frac(a) - .5) * pb * .8, 0, w), gr(np.abs(frac(c) - .5) * pb * .8, 0, w))
    i, j = np.floor(a + .5), np.floor(c + .5); return l, z - (i + j) / 2 * pz, b - (i - j) / 2 * pb

def rosette(u, v, r, n=4):
    q = np.hypot(u, v); a = np.arctan2(v, u); pet = q / (r * (.62 + .38 * np.abs(np.cos(a * n / 2)))); return np.sqrt(np.clip(1 - pet ** 2, 0, 1)) * (1 - .8 * gr(q, 0, r * .18)), pet

def vine(z, b, pitch, amp, leaf=1.):
    """scrolling stem; every bend holds a three-lobed leaf on a short stalk and two buds: relief 0..1"""
    k = TAU / pitch; st = amp * np.sin(z * k); h = .62 * np.sqrt(np.clip(1 - ((b - st) / np.sqrt(1 + (amp * k * np.cos(z * k)) ** 2) / max(.00055, amp * .085)) ** 2, 0, 1))
    i = np.round(z / pitch * 2 - .5); sg = np.where(i % 2 == 0, 1, -1); u = z - (i + .5) * pitch / 2; v = amp - b * sg                       # v: from the crest of the bend into the open side
    R = amp * leaf; h = np.maximum(h, .6 * gr(u, 0, max(.0004, amp * .05)) * (v > 0) * (v < .55 * R)); s0 = .42 * R
    for a, L, W in ((0, 1.28, .27), (1.02, .92, .22), (-1.02, .92, .22)):
        x, y = v - s0, u; X = (x * math.cos(a) + y * math.sin(a)) / (L * R); Y = (-x * math.sin(a) + y * math.cos(a)) / R; Y = Y + np.sign(a) * .16 * np.clip(X, 0, 1) ** 2; w = W * np.sin(math.pi * np.clip(X, 0, 1) ** .62) ** .8 + 1e-6
        r = np.sqrt(np.clip(1 - (Y / w) ** 2, 0, 1)) * (X > 0) * (X < 1); h = np.maximum(h, r * (1 - .55 * gr(Y, 0, .035)))
    for s in (-1, 1): h = np.maximum(h, np.sqrt(np.clip(1 - ((u - s * pitch * .215) ** 2 + (v - 1.72 * amp) ** 2) / (.15 * amp) ** 2, 0, 1)) * .8)
    return h

def beads(x, y, y0, pitch, r): u = (frac(x / pitch) - .5) * pitch; return np.sqrt(np.clip(1 - (np.hypot(u, y - y0) / r) ** 2, 0, 1))
def wear(P, seed=0): return sstep(.35, .8, vnoise(P * 120, seed)) * sstep(.1, .6, vnoise(P * 35, seed + 5))


# ================================================================== materials
def linen(base=(.34, .27, .17)):
    n = noise(pos(), 2400, 3, .7); return dict(c=cscale(base, .55 + n * .8), r=.85 + (n - .5) * .2, m=0., h=(n - .5) * 4e-5)
def enamel(base):
    n = noise(pos(), 300, 3); return dict(c=cscale(base, .8 + n * .35), r=.16 + (n - .5) * .1, m=0., h=(n - .5) * 4e-6)
def tin(): return iron(base=(.50, .49, .46), r0=.27, bright=(.80, .79, .76), wear=.8, rust=.12)
def steel_(): return iron(base=(.27, .255, .24), r0=.33, bright=(.62, .61, .59), rust=.35)
def darkiron(): return iron(base=(.13, .12, .115), r0=.44, rust=.6)
def lining(): n = noise(pos(), 900, 3); return dict(c=cscale((.035, .024, .016), .5 + n), r=.95, m=0., h=(n - .5) * 1e-4)
def hide(base, worn, gloss=0.):
    d = leather(base, worn); cl = noise(pos(1, 1, .45), 17, 4, .6); big = ss(.40, .72, cl); d['c'] = cmix(big * .45, d['c'], cscale(worn, .55)); d['r'] = d['r'] - gloss + (cl - .5) * .12
    sc = scratches(3, freq=240, seed=13, along=30, ang=.9); d['c'] = cmix(sc * .30, d['c'], worn); d['h'] = d['h'] - sc * 2.5e-5; return d
def lacquer(base=(.0065, .0055, .006), under=(.10, .016, .010)):
    """black urushi: deep gloss, fine dust and rubbing marks, red undercoat where the edges are worn through"""
    n = noise(pos(), 900, 3, .6); cl = noise(pos(1, 1, .4), 20, 4, .55); edge = ss(.95, .70, occ(.0014, inside=True)) * ss(.45, .65, noise(pos(), 90, 4, .6)); sc = scratches(6, freq=420, seed=3, along=6, ang=.35); cv = ss(.9, .45, occ(.003))
    c = cmix(edge * .7, cscale(base, .8 + cl * .5), under); c = cmix(sc * .22, c, (.10, .095, .095)); c = cmix(cv * .5, c, (.030, .022, .016)); return dict(c=c, r=.135 + (cl - .5) * .10 + (n - .5) * .03 + sc * .16 + edge * .2 + cv * .3, m=0., h=(cl - .5) * 5e-5 - sc * 2.5e-6)
def ishime():
    """stone-finish lacquer: fine pebbled black"""
    v = voro(pos(), 800); n = noise(pos(), 1500, 3, .6); cl = noise(pos(), 24, 4); c = cmix(v, (.030, .026, .025), (.009, .008, .009)); return dict(c=cscale(c, .8 + cl * .5), r=.44 + (n - .5) * .2 - v * .08, m=0., h=v * -1.3e-4 + (n - .5) * 4e-5)
def horn():
    st = noise(pos(700, 700, 30), 1, 4, .6); cl = noise(pos(), 60, 3); edge = ss(.95, .7, occ(.0014, inside=True)); c = cmix(ss(.50, .85, st) * .6, (.016, .012, .010), (.075, .045, .026)); c = cmix(edge * .35, c, (.20, .15, .10)); return dict(c=cscale(c, .7 + cl * .6), r=.24 + (st - .5) * .16, m=0., h=(st - .5) * 1.2e-5)
def velvet(base=(.16, .012, .022)):
    n = noise(pos(), 2200, 3, .7); cl = noise(pos(), 48, 4, .6); e = ss(.95, .6, occ(.0018, inside=True)); c = cscale(base, .35 + n * .6 + cl * .6); c = cmix(e * .6, c, cscale(base, 2.4)); return dict(c=c, r=.92, m=0., h=(n - .5) * 1.4e-4)
def silverthread():
    n = noise(pos(1200, 1200, 1200), 1, 2, .6); d = ss(.9, .4, occ(.002)); return dict(c=cmix(d * .7, cscale((.66, .62, .54), .7 + n * .6), (.10, .075, .05)), r=.36 + (n - .5) * .3, m=.9 - d * .4, h=(n - .5) * 6e-5)
def mixm(name, base, **over):
    """material from a base and overlays: attribute name = material function"""
    def fn():
        d = base()
        for a, m in over.items(): d = blend(attr(a), d, m())
        return d
    return material(name, fn)


STRAP = [215, 255, 285, 325, 395, 435, 465, 505]              # eight points, seam on the back
def around(n): u = np.arange(n) * TAU / n; return list(np.degrees(u + .28 * np.sin(2 * u)))                 # low-poly corners, closer together on the two narrow edges
BODYTH = around(28)


def body(ax, mat, z0, z1, disp, rows=12, dens=1., splits=2, res=.00032, grow=0., th=BODYTH, **kw):
    zs = np.linspace(z0, z1, rows); R = [(z0, POLE)] + [(z, grow) for z in zs] + [(z1, POLE)]; f = collar(ax, R); cut = [round((rows + 1) * (i + 1) / (splits + 1)) for i in range(splits)]
    def d(P, N, t, t_h): z, b, v, o = f.loc(t, t_h); h, a = disp(P, z, b, v, o); return h * ((t > .9) & (t < f.n - .9)), a
    return P2('body', f, mat, range(len(R)), th, res=res, disp=d, dens=dens, fit=1.006, splits=cut, **kw)


def locket(ax, mat, zm, L, grow, disp, g=None, rim=.0008, slot=.042, dens=1.15, name='locket', steps=(), p=3.2, res=.0002, th=BODYTH):
    """mouth fitting with the open slot for the blade (dark lining inside)"""
    w = -min(ax.wall) * .93; R = [(zm + slot, POLE, 0, p), (zm + slot, w, 0, p), (zm + .0006, w, 1, p), (zm, w + .0006, 1), (zm, grow - rim, 1), (zm + rim, grow, 1)] + [(zm + a, b, .0) for a, b in steps] + [(zm + L - rim, grow), (zm + L, .0002), (zm + L, POLE)]
    f = collar(ax, R, g); n0 = 3.5
    def d(P, N, t, t_h): z, b, v, o = f.loc(t, t_h); h, a = disp(P, z, b, v, o); m = sstep(4.0, 4.6, t); a = {k: q * m for k, q in a.items()}; a['lin'] = (t < 2.6) * 1.; return h * m, a
    return P2(name, f, mat, range(len(R)), th, res=res, disp=d, dens=dens, fit=1.006, uw={0: .05, 1: .22, 2: .5}, hard='1')


def band(ax, mat, name, rows, disp, g=None, dens=1.1, th=BODYTH, res=.0002, **kw):
    f = collar(ax, rows, g)
    def d(P, N, t, t_h): z, b, v, o = f.loc(t, t_h); h, a = disp(P, z, b, v, o); e = sstep(.6, 1.2, t) * sstep(f.n - .6, f.n - 1.2, t); return h * e, a
    return P2(name, f, mat, range(len(rows)), th, res=res, disp=d, dens=dens, fit=1.006, **kw)


def chape(ax, mat, z0, grow, disp, g=None, knob=.0, dens=1.1, finial=None, rows=7, res=.0002, name='chape', th=BODYTH):
    """tip fitting from z0 to the end of the scabbard; finial: [(dz, radius), ...] profile of the button below it"""
    zs = np.linspace(z0 + .0035, ax.end, rows); R = [(z0, POLE, 1), (z0, -.0002, 1), (z0 + .0008, grow, 1)] + [(z, grow, 1 - min(1, (i + .6) / 2)) for i, z in enumerate(zs)] + [(ax.end + .0035, grow - .0032), (ax.end + .0045, POLE)]
    return band(ax, mat, name, R, disp, g, dens, res=res, hard='0', th=th)


def finial(ax, mat, prof, name='finial', n=14, disp=None):
    c, B = ax.frame(np.float64(ax.end)); z = ax.end; f = lathe([(z + prof[0][0], 0, 0)] + [(z + a, r, r) for a, r in prof] + [(z + prof[-1][0] + .0004, 0, 0)], center=(0, float(c), 0), smooth=True); return P2(name, f, mat, range(f.n + 1), n, res=.00018, disp=disp or (lambda P, N, t, th: (.00006 * fbm(P * 600, 3), {})), dens=.9, fit=1.03)


def strap(name, mat, pts, nrm, w, t=.0024, low=10, st=True, rivets=(), dens=1., tip=False, smooth=True, holes=(), extra=None, tl=None):
    f = ribbon(pts, nrm, w, t, smooth=smooth); ww = w if not callable(w) else None
    def d(P, N, s, th):
        L, b, o = f.loc(s, th); W2 = (w(s) if callable(w) else w) / 2; h = .00010 * fbm(P * 260, 3, 4); thr = b * 0; rv = b * 0; cav = b * 0; face = sstep(.55, .8, np.abs(N @ np.array([1, 0, 0]) * 0 + np.cos(th)))
        if st:
            for sg in (-1, 1): q, m, ho = stitches(L, b, sg * (W2 - .0022), .0038); k = face * sstep(.003, .006, L) * sstep(f.L - .003, f.L - .006, L); h = h + q * k; thr = np.maximum(thr, m * k); cav = np.maximum(cav, ho * k)
            h = h - .00022 * gr(np.abs(b), W2 - .0041, .00035) * face
        for L0, r in rivets: q = np.hypot(L - L0 * f.L, b); h = h + o * .0011 * np.sqrt(np.clip(1 - (q / r) ** 2, 0, 1)) - .0003 * gr(q, r * 1.1, .0003) * o; rv = np.maximum(rv, sstep(r, r * .93, q) * o)
        for L0 in holes: q = np.hypot(L - L0 * f.L, b); h = h - .0009 * sstep(.0016, .0011, q) * o; cav = np.maximum(cav, sstep(.0019, .0013, q) * o)
        a = dict(thr=thr, rv=rv, cav=cav)
        if extra: h, a = extra(P, L, b, o, h, a)
        return h * sstep(0, .0012, L) * sstep(0, .0012, f.L - L), a
    return P2(name, f, mat, tl if tl is not None else [0, .004] + list(np.linspace(0, 1, low)[1:-1]) + [.996, 1], STRAP, res=.00024, disp=d, dens=dens, fit=1.03, ext=.0016, rth=.0002)


def loop_strap(w, name, mat, c, R, y, width, mat_x=None, tab=.016, mid=(), t=.0024, k0=-.0160, **kw):
    """strap folded through the upper arc of a ring at c, running up behind the guard and over the sword belt at edge position y"""
    c = np.array(c, float); up = unit(belt(w, y, k0) - c); X = np.array([1., 0, 0]); u = unit(up - X * up[0]); top = c + u * (R + .0002); g = .0019 + t / 2 + .0002
    pts = [top + u * tab - X * (g - .0002), top + u * .0015 - X * g, top - u * (g * .95), top + u * .0015 + X * g, top + u * .012 + X * (g + .0006)]; nr = [-X, -X, -u, X, X]
    # the layer towards the hip turns its back on us: flip the normals continuously through the fold
    for m in mid: pts.append(np.array(m, float)); nr.append(X)
    for k in (k0, .0, .0150): pts.append(belt(w, y, k)); nr.append(X)
    pts.append(belt(w, y, .0190, off=-.0060)); nr.append(-UP)
    return strap(name, mat, pts, nr, width, t, low=18, rivets=((.030, .0030),) if 'rivets' not in kw else kw.pop('rivets'), **kw)


def wire(name, mat, c, R, r, u, v, n=8, seg=14, sq=1., dens=.8): return P2(name, ring(c, R, r, u, v, sq), mat, [0, .006] + list(np.linspace(0, 1, seg)[1:-1]) + [.994, 1], n, res=.0002, disp=lambda P, N, t, th: (.00005 * fbm(P * 600, 3), {}), dens=dens, fit=1.05, ext=.0012)


def staple(ax, name, mat, z, sgn, w=.007, L=.011, out=.0050, dens=.9):
    """loop on the scabbard edge that holds a ring"""
    a = ax.edge(z - L / 2, sgn, -.002); b = ax.edge(z, sgn, out); d = ax.edge(z + L / 2, sgn, -.002); n = unit(b - (a + d) / 2)
    f = ribbon([a, a * .55 + b * .45 + n * .0012, b, d * .55 + b * .45 + n * .0012, d], [n + [0, 0, -.9], n + [0, 0, -.6], n, n + [0, 0, .6], n + [0, 0, .9]], w, .0024); return P2(name, f, mat, [0, .01, .22, .36, .5, .64, .78, .99, 1], STRAP, res=.0002, disp=lambda P, N, t, th: (.00006 * fbm(P * 500, 3) - .0003 * gr(f.loc(t, th)[1], 0, .0005) * (np.cos(th) > 0), {}), dens=dens, fit=1.04, ext=.0014)


def buckle(name, mat, c, u, v, a, b, r=.0016, prong=True, dens=.8):
    """rounded frame (half sizes a along u, b along v) with a prong across"""
    c, u, v = (np.array(q, float) for q in (c, u, v)); n = np.cross(u, v)
    def f(t, th):
        q = math.pi + (np.asarray(t, float) * 1.03 - .015) * TAU; co, si = np.cos(q), np.sin(q); e = .45; cx, cy = np.sign(co) * np.abs(co) ** e, np.sign(si) * np.abs(si) ** e; rr = r * np.sqrt(np.clip(1 - (1 - np.minimum(np.minimum(t, 1 - t) / .01, 1)) ** 2, 0, 1)); d = unit(co[..., None] * u / a + si[..., None] * v / b)
        return c + cx[..., None] * u * a + cy[..., None] * v * b + d * (rr * np.cos(th))[..., None] + n * (rr * np.sin(th))[..., None]
    f.n = 1; out = [P2(name, f, mat, [0, .006] + list((np.arange(1, 16) / 16)) + [.994, 1], 6, res=.0002, disp=lambda P, N, t, th: (.00005 * fbm(P * 600, 3), {}), dens=dens, fit=1.06, ext=.0012)]
    if prong: out.append(P2(name + '_prong', ribbon([c - u * a * 1.1 + n * .0006, c + n * .0017, c + u * a * 1.15 + n * .0009], [n, n, n], .0020, .0016, p=2.4), mat, [0, .02, .3, .7, .98, 1], 6, res=.0002, disp=lambda P, N, t, th: (0 * t, {}), dens=dens, fit=1.05, ext=.001))
    return out


# ================================================================== arming sword: brass-mounted knightly scabbard, 14th century
def sword():
    w = 'sword'; ax = Axis(w, .110); g = ax.mouth(.0955, .106); zm = ax.zm; zc = .775
    ox = lambda: hide((.105, .026, .014), (.30, .125, .065), .06); lea = mixm('leather', ox, thr=linen); br = mixm('brass', brass, enam=lambda: enamel((.23, .010, .012)), lin=lining); dk = mixm('strapleather', lambda: hide((.062, .030, .018), (.24, .135, .075)), thr=linen, rv=brass)
    ris = (.268, .276, .420, .428, .572, .580)
    def bd(P, z, b, v, o):
        u = v * 1.; k = sum(gr(z, c, .0016) for c in ris); pan = 1.
        for c in (.272, .424, .576): pan = pan * sstep(.0085, .0100, np.abs(z - c))
        l, du, dv = lattice(z - .272, b, .0304, .0240, .00042); ro, pet = rosette(du, dv, .0036, 4); dot = sstep(.0008, .0004, np.hypot(np.abs(du) - .0070, dv)); m = sstep(.66, .60, np.abs(u)) * o * pan
        ln = sum(gr(np.abs(u), c, .016) for c in (.69, .75)) * o * pan; sh, thr, ho = stitches(z, b, 0., .0046); bk = (~o) * 1.; seam = gr(b, 0, .0003)
        h = .00105 * np.minimum(k, 1) - m * (.00042 * l + .00030 * dot) + m * (.00050 * ro - .00030 * (pet < 1.25) * (ro <= 0)) - .00038 * ln + bk * (sh - .0004 * seam) + .00016 * fbm(P * np.array([150, 150, 60]), 3, 3) - .00035 * wear(P, 3)
        return h, dict(cav=np.clip(m * np.maximum(l, dot) * .8 + ln * .8 + bk * (ho + seam), 0, 1), thr=thr * bk)
    def ld(P, z, b, v, o):
        e = z - zm; k = sum(gr(e, c, .0004) for c in (.0052, .0068, .0430, .0446)); q = np.hypot(b, e - .0250); cross = np.maximum(gr(b, 0, .0011 + .11 * np.abs(e - .0250)), gr(e, .0250, .0011 + .11 * np.abs(b))) * sstep(.0100, .0092, q); rim = gr(q, .0112, .0007)
        hat = np.maximum(gr(frac((e + b) / .0024) - .5, 0, .16), gr(frac((e - b) / .0024) - .5, 0, .16)) * sstep(.0122, .0128, q) * sstep(.0085, .0095, e) * sstep(.0412, .0402, e) * sstep(.92, .86, np.abs(v)); en = sstep(.0104, .0098, q) * (1 - sstep(.25, .5, cross)) * o
        bdz = beads(b, e, .0488, .0030, .0010)
        return -.00045 * k + o * (.00075 * sstep(.2, .7, cross) + .00085 * rim - .0004 * en) - .00030 * hat * o + .0006 * bdz + .00006 * fbm(P * 500, 3), dict(cav=np.clip(k + hat * o * .9, 0, 1), enam=en)
    def md(P, z, b, v, o):
        e = z - .207; k = sum(gr(np.abs(e), c, .0004) for c in (.0052, .0066)); sb = np.abs(b) - (.0074 - .00 - np.clip(-e, -9, 0) * 0); se = .0052
        return -.0004 * k + .00055 * beads(b, e, 0, .0046, .0017) + .00006 * fbm(P * 500, 3), dict(cav=k)
    gg = lambda v, o: -.0125 * np.where(o, np.clip(1 - np.abs(v) / .8, 0, 1) ** .75, .35 * np.clip(1 - np.abs(v) / .9, 0, 1)) + .0035 * gr(np.abs(v), .86, .10)
    def cd(P, z, b, v, o):
        e = z - zc - gg(v, o) * sstep(.02, .0, z - zc); k = gr(e, .0030, .0004) + gr(e, .0046, .0004) * .8; h = -.0004 * k; cav = k.copy(); op = b * 0
        for z0, s in ((.0190, 1.), (.0560, .82), (.0880, .64)):                                     # pierced trefoils
            x, y = z - zc - z0, b; q = np.minimum.reduce([np.hypot(x + .0042 * s, y), np.hypot(x - .0018 * s, y - .0042 * s), np.hypot(x - .0018 * s, y + .0042 * s)]) / (.0034 * s); q = np.minimum(q, np.maximum(np.abs(y) / .0008, np.abs(x - .0075 * s) / .0075)); op = np.maximum(op, sstep(1.06, .92, q)); h = h + .00035 * gr(q, 1.25, .12) * o
        edge = sum(gr(np.abs(v), c, .030) for c in (.80,)) * sstep(.010, .016, e); return h - (.0010 * op + .0004 * edge) * o + .00006 * fbm(P * 500, 3), dict(cav=np.clip(cav + edge * o, 0, 1), enam=b * 0, lin=op * o)
    parts = [body(ax, lea, zm + .030, .84, bd, rows=13, splits=2), locket(ax, br, zm, .0520, .0022, ld, g, steps=((.0400, .0022), (.0455, .0022), (.0465, .0030))),
             band(ax, br, 'midband', [(.1965, POLE), (.1965, .0000), (.1973, .0020), (.1990, .0024), (.2070, .0030), (.2150, .0024), (.2167, .0020), (.2175, 0), (.2175, POLE)], md), chape(ax, br, zc, .0020, cd, gg, rows=7),
             finial(ax, br, [(.0015, .0030), (.0030, .0044), (.0044, .0044), (.0056, .0030), (.0075, .0058), (.0105, .0074), (.0135, .0062), (.0155, .0026)])]
    for nm, z, sg, y, wd, mid in (('F', .1380, -1, -.052, .0135, [(.0125, -.0455, .0930)]), ('R', .2070, 1, .062, .0150, [])):
        e = ax.edge(z, sg, .0088); parts += [staple(ax, 'staple' + nm, br, z, sg), wire('ring' + nm, br, e, .0078, .0017, (0, -sg, 0), (0, 0, 1)), loop_strap(w, 'strap' + nm, dk, e, .0078, y, wd, mid=mid)]
    return ax, parts, zm


# ================================================================== longsword: black leather, steel mounts, by-knife and pricker, 15th century
def longsword():
    w = 'longsword'; ax = Axis(w, .125, wall=(.0042, .0042)); g = ax.mouth(.1035, .1090); zm = ax.zm; zc = .770
    blk = lambda: hide((.020, .015, .013), (.135, .085, .055), .10); lea = mixm('leather', blk, thr=linen); st = mixm('steel', steel_, lin=lining, inl=brass); dk = mixm('strapleather', lambda: hide((.045, .024, .015), (.22, .125, .070)), thr=linen, rv=steel_)
    def bd(P, z, b, v, o):
        low = sstep(.372, .376, z); rid = .0012 * np.exp(-(np.abs(b) / .0016) ** 1.4) * low * sstep(.765, .755, z); ph = frac((z - np.abs(b) * .9 * 1.) / .0125); rib = gr(ph, .5, .13) * sstep(.0016, .0030, np.abs(b)) * sstep(.80, .74, np.abs(v)) * low; ln = gr(np.abs(v), .83, .018)
        top = 0
        for c in (.372, .560, .758): top = np.maximum(top, np.maximum(gr(z, c, .0013), .6 * np.maximum(gr(z, c - .0042, .0008), gr(z, c + .0042, .0008)))); rib = rib * sstep(.0055, .0070, np.abs(z - c)); rid = rid * sstep(.0050, .0065, np.abs(z - c))
        sh, thr, ho = stitches(z, b, 0., .0044); bk = (~o) * 1.; seam = gr(b, 0, .0003)
        return o * (rid + .00060 * rib - .00040 * ln) + .00095 * top + bk * (sh - .0004 * seam) + .00016 * fbm(P * np.array([150, 150, 60]), 3, 3) - .00030 * wear(P, 7), dict(cav=np.clip(o * (ln + low * sstep(.35, .1, rib) * .25) + bk * (ho + seam), 0, 1), thr=thr * bk)
    def ld(P, z, b, v, o):
        e = z - zm; k = sum(gr(e, c, .0004) for c in (.0035, .0050, .0410, .0425)); i = np.round(b / .0088); q = np.hypot(b - i * .0088, (e - .0365) * 1.); arch = np.abs(np.abs(b - i * .0088) - .0044); fl = sstep(.0070, .0085, e) * sstep(.0385, .037, e); arc = np.where(e < .030, arch, 1); tr = gr(arc, 0, .0005) * fl * sstep(.95, .88, np.abs(v)) * 0
        cus = np.hypot(b - i * .0088, e - .0145) / .0040; lan = np.minimum(np.maximum(np.abs(b - i * .0088) / .0036, np.abs(e - .0250) / .0105), cus); rec = sstep(1.05, .93, lan) * sstep(.95, .88, np.abs(v)); mul = gr(b - i * .0088, 0, .0005) * (e > .016)      # blind gothic tracery
        return -.0004 * k - .00075 * rec * (1 - mul) + (hammer(P, .005, 3) - .5) * .00010 + .00006 * fbm(P * 500, 3), dict(cav=np.clip(k + rec * (1 - mul) * .9, 0, 1))
    def md(P, z, b, v, o): e = z - .2440; k = sum(gr(np.abs(e), c, .0004) for c in (.0040, .0056)); return -.0004 * k + .0003 * gr(e, 0, .0016) + .00006 * fbm(P * 500, 3), dict(cav=k)
    gg = lambda v, o: -.018 * np.clip(1 - np.abs(v) / .55, 0, 1) ** 1.3 + .004 * gr(np.abs(v), .62, .12)
    def cd(P, z, b, v, o):
        e = z - zc - gg(v, o) * sstep(.03, .0, z - zc); k = gr(e, .0028, .0004) + gr(e, .0042, .0004) * .7; med = gr(b, 0, .0006) * sstep(.006, .010, e); ed = gr(np.abs(v), .80, .03) * sstep(.008, .012, e); cv = sum(gr(z - zc, c, .0004) for c in (.0560, .0580, .0620, .0640))
        u, q = z - zc - .034, b; lz = np.abs(u) / .0125 + np.abs(q) / .0064; rec = sstep(1.03, .95, lz); cr = np.maximum(gr(q, 0, .0005), gr(u, 0, .0006))
        return -.0004 * np.minimum(k + cv, 1) - o * (.0007 * rec * (1 - cr) + .0003 * ed) + .0004 * med * (1 - rec) * o + .00006 * fbm(P * 500, 3), dict(cav=np.clip(k + cv + o * (rec * (1 - cr) * .9 + ed * .7), 0, 1))
    parts = [body(ax, lea, zm + .030, .835, bd, rows=13, splits=2), locket(ax, st, zm, .0440, .0020, ld, g, steps=((.0060, .0020), (.0390, .0014), (.0400, .0024))),
             band(ax, st, 'midband', [(.2370, POLE), (.2370, .0000), (.2377, .0018), (.2390, .0022), (.2440, .0026), (.2490, .0022), (.2503, .0018), (.2510, 0), (.2510, POLE)], md), chape(ax, st, zc, .0018, cd, gg, rows=7),
             finial(ax, st, [(.0015, .0036), (.0030, .0050), (.0046, .0036), (.0066, .0062), (.0094, .0062), (.0112, .0040), (.0128, .0018)])]
    # by-knife and pricker in their own pocket on the outer face
    zp = .2550; x = lambda z, o: -(ax.hx(z) + o)
    pk = [(x(z, .0030), .0, z) for z in (zp, .272, .300, .330, .352, .366)]; pw = lambda s: np.interp(s, [0, .2, .75, 1], [.0300, .0300, .0215, .0120]); pt = lambda s: np.interp(s, [0, .5, 1], [.0098, .0088, .0040])
    def pe(P, L, b, o, h, a):
        k = gr(L, .0055, .0004) + gr(L, .0075, .0004); d = gr(b, -.0035, .0007) * sstep(.008, .014, L); W2 = .0150 - .00004 * L * 1000; vn = vine(L, b - .0055, .0150, .0034) * sstep(.011, .014, L) * sstep(.090, .082, L) * (b > -.0015) * (b < .0120); return h + o * (-.0004 * k - .0006 * d + .00045 * vn), dict(a, cav=np.clip(k * o + d * o + o * (b > -.0025) * sstep(.25, .05, vn) * .18, 0, 1))
    parts.append(strap('pocket', lea, pk, [(-1, 0, 0)] * len(pk), pw, pt, low=9, extra=pe, tl=[0, .008, .10, .28, .48, .66, .82, .93, .992, 1]))
    bonem = mixm('bone', bone, rv=steel_, col=steel_)
    for nm, y, r, L in (('knife', .0055, .0056, .062), ('pricker', -.0085, .0036, .050)):
        zt = zp - L; pf = lambda s, r=r: (r * np.interp(s, [0, .0, .03, .16, .55, .93, 1, 1], [0, .55, .86, 1.0, .82, .92, .92, 0]), r * 1.18 * np.interp(s, [0, .0, .03, .16, .55, .93, 1, 1], [0, .55, .86, 1.0, .82, .92, .92, 0]))
        xh = lambda z: -(ax.hx(z) + .0030 + (.0036 if z < .2545 else .0004)); f = sweep([(xh(zt), y * 1.05, zt), (xh(zt + .25 * L), y, zt + .25 * L), (xh(zp - .01), y, zp - .010), (xh(.255) + .001, y, zp + .006)], pf, p=2.6)
        def hd(P, N, t, th, L=L, r=r):
            s = t * (L + .006); col = np.maximum(sstep(.0060, .0052, s), sstep(L - .0095, L - .0087, s)); k = sum(gr(s, c, .0003) for c in (.0068, .0082, L - .0115, L - .0130)); rv = b0 = t * 0
            for c in (.34, .62): q = np.hypot(s - c * L, r * np.sin(th)); m = sstep(.0013, .0010, q) * (np.abs(np.cos(th)) > .5); rv = np.maximum(rv, m)
            return .00032 * col - .0003 * k + .0003 * rv + .00005 * fbm(P * 400, 3), dict(col=col, rv=rv, cav=np.clip(k, 0, 1))
        parts.append(P2(nm, f, bonem, [0, .004, .04, .16, .40, .65, .85, .99, 1], 10, res=.0002, disp=hd, dens=1.1, fit=1.04, ext=.0016))
    for nm, z, sg, y, wd, mid in (('F', .1400, -1, -.054, .0135, [(.0125, -.0475, .0960)]), ('R', .2440, 1, .066, .0150, [])):
        e = ax.edge(z, sg, .0086); parts += [staple(ax, 'staple' + nm, st, z, sg), wire('ring' + nm, st, e, .0076, .0017, (0, -sg, 0), (0, 0, 1)), loop_strap(w, 'strap' + nm, dk, e, .0076, y, wd, mid=mid)]
    # third strap of the harness: from the lower band across the back to the front strap's belt loop
    return ax, parts, zm


# ================================================================== katana: lacquered saya hung edge-down in a koshi-ate
def katana():
    w = 'katana'; ax = Axis(w, .163, wall=(.0044, .0044), p=2.35, curve=True, end=.006, minw=.0135); zm = .1383; ax.zm = ax.zmax = zm; zc = .838
    blk = mixm('urushi', lacquer, ish=ishime, gold=lambda: brass(base=(.80, .56, .22))); ho = mixm('horn', horn, lin=lining, gold=lambda: brass(base=(.80, .56, .22))); navy = mixm('sageo', lambda: cord((.020, .026, .048), (.13, .135, .16)), thr=lambda: linen((.50, .42, .26)))
    fe = mixm('fuchi', lambda: iron(base=(.060, .055, .055), r0=.36, bright=(.26, .25, .24), rust=.25), inl=lambda: brass(base=(.78, .55, .23))); dk = mixm('koshiate', lambda: hide((.050, .022, .014), (.23, .115, .060), .05), thr=lambda: linen((.11, .02, .018)), rv=brass)
    def bd(P, z, b, v, o):
        sp = sstep(.3985, .4015, z); k = gr(z, .4000, .0007); h = .00022 * k + .00003 * fbm(P * 90, 3); gd = b * 0                       # upper third polished, the rest stone finish
        for c, n in ((.3930, 0), (.3955, 1)): gd = np.maximum(gd, gr(z, c, .00042 - n * .0001) > .45)
        return h, dict(ish=sp, gold=gd * 1., cav=b * 0)
    def kd(P, z, b, v, o): e = z - zm; k = gr(e, .0300, .0005); return -.0004 * k + .00003 * fbm(P * 300, 3), dict(cav=k, gold=b * 0)
    def jd(P, z, b, v, o):
        e = z - zc; st = .010 + 0 * b; h = np.zeros_like(b); a = np.arctan2(np.where(o, -1, 1) * np.sqrt(np.clip(1 - v * v, 0, 1)) * .5, v); u = a * .0125; vn = vine(u + .004, e - .0162, .0262, .0062) * sstep(.0060, .0075, e) * sstep(.0262, .0245, e); k = sum(gr(e, c, .0004) for c in (.0036, .0050, .0275)); return .00055 * vn - .0004 * k + (hammer(P, .0020, 2) - .5) * .00007, dict(inl=sstep(.18, .35, vn), cav=np.clip(k + sstep(.0, .25, vn) * .4 * (vn < .3), 0, 1))
    zs = np.linspace(zm + .020, .862, 14)
    parts = [body(ax, blk, zm + .020, .862, bd, rows=14, splits=2, res=.00036), locket(ax, ho, zm, .0300, .0007, kd, None, rim=.0016, slot=.036, p=3.6),
             band(ax, fe, 'kojiri', [(zc, POLE), (zc, .0000), (zc + .0008, .0012), (zc + .006, .0014), (zc + .016, .0014), (zc + .026, .0012), (ax.end - .003, .0010), (ax.end + .002, -.0012), (ax.end + .0042, -.0050), (ax.end + .0046, POLE)], jd, dens=1.2)]
    # kurigata: horn knob with gilt-lined cord hole on the outer face
    zk = .2120; c = ax.at(zk, .0, 0); X = np.array([-1., 0, 0]); f = ribbon([c - [0, 0, .0125] - X * .003, c - [0, 0, .0090] + X * .0020, c - [0, 0, .0040] + X * .0078, c + [0, 0, .0040] + X * .0078, c + [0, 0, .0090] + X * .0020, c + [0, 0, .0125] - X * .003], [X + [0, 0, -1.2], X + [0, 0, -.8], X, X, X + [0, 0, .8], X + [0, 0, 1.2]], .0125, .0052, p=2.8)
    def qd(P, N, t, th): q = np.hypot((P[..., 2] - zk) / 1.25, (P[..., 0] - c[0]) + .0047); sd = np.abs(N[..., 1]) > .6; g_ = sstep(.0042, .0039, q) * sd; i = sstep(.0031, .0028, q) * sd; return .0005 * g_ - .0016 * i, dict(gold=g_ * (1 - i), cav=i)
    parts.append(P2('kurigata', f, ho, [0, .01, .2, .36, .5, .64, .8, .99, 1], 12, res=.00016, disp=qd, dens=1.3, fit=1.03, ext=.002))
    # sageo: flat braided cord, three turns round the scabbard, knot and two hanging ends
    def braid(L, b, W):
        u = b / W * 2; s1 = np.abs(frac(L / .0026 + np.abs(u) * 1.1) - .5) * 2; return .00034 * np.sqrt(np.clip(1 - s1 ** 2, 0, 1)) - .00028 * gr(u, 0, .10), sstep(.30, .05, 1 - s1)
    def turns(s):                                             # starts behind, crosses the outer face through the knob, then winds down
        a = -1.9 * math.pi + s * TAU * 3.9; z = np.interp(a / math.pi, [-1.9, -.85, -.35, 5.9], [.2120, .2125, .2245, .2560]); cz, B = ax.frame(z); e = 2 / 2.35; cx, v = np.sign(np.cos(a)) * np.abs(np.cos(a)) ** e, np.sign(np.sin(a)) * np.abs(np.sin(a)) ** e; up = .0016 + .0032 * np.exp(-((a + math.pi) / .30) ** 2)
        C = B * (v * (ax.hy(z) + .0016))[..., None]; C[..., 0] += cx * (ax.hx(z) + up); C[..., 1] += cz; C[..., 2] += z; return C
    s = np.linspace(0, 1, 110); C = turns(s); cc = np.stack([0 * s, ax.cy(C[:, 2]), C[:, 2]], -1); Nn = unit((C - cc) * np.array([1.6, 1, 0])); hole = lambda q: np.exp(-((-1.9 + q * 7.8 + 1.0) / .16) ** 2); fs = ribbon(C, Nn, lambda q: .0074 - .0026 * hole(q), .0028, p=3.)
    def sd(P, N, t, th): L, b, o = fs.loc(t, th); h, k = braid(L, b, .0074); return h * o, dict(cav=k * .5 * o, thr=0 * b)
    parts.append(P2('sageo', fs, navy, [0, .004] + list(np.linspace(0, 1, 58)[1:-1]) + [.996, 1], [215, 285, 325, 395, 435, 505], res=.00024, disp=sd, dens=.95, fit=1.03, ext=.0014))
    kn = ax.at(.2420, -.0020, .0034)
    for nm, pts, wd in (('knot', [kn + [-.0006, -.0070, -.0060], kn + [-.0042, -.0020, -.0020], kn + [-.0046, .0030, .0030], kn + [-.0006, .0075, .0065]], .0085), ('tassel1', [kn + [-.0026, .0010, .0010], kn + [-.0046, -.0080, .0120], ax.at(.2750, -.0100, .0026), ax.at(.3050, -.0110, .0020), ax.at(.3340, -.0100, .0020)], .0070), ('tassel2', [kn + [-.0026, -.0010, .0010], kn + [-.0050, .0050, .0140], ax.at(.2700, .0040, .0030), ax.at(.2930, .0030, .0022), ax.at(.3160, .0040, .0020)], .0070), ('bow', [kn + [-.0020, .0, .0], kn + [-.0060, .0100, -.0060], kn + [-.0055, .0195, .0010], kn + [-.0050, .0170, .0080], kn + [-.0030, .0040, .0030]], .0068)):
        fq = ribbon(pts, [X] * len(pts), wd, .0028, p=3.)
        def td(P, N, t, th, fq=fq, wd=wd, nm=nm): L, b, o = fq.loc(t, th); h, k = braid(L, b, wd); e = (L > fq.L - .010) * ('tassel' in nm); fr = np.abs(frac(b / .0009) - .5) * 2; return np.where(e, .0002 * fr - .0003 * gr(L, fq.L - .0100, .0006), h), dict(cav=np.where(e, (1 - fr) * .6, k * .5), thr=gr(L, fq.L - .0112, .0009) * ('tassel' in nm))
        parts.append(P2(nm, fq, navy, [0, .01, .14, .28, .42, .56, .70, .85, .99, 1], [215, 285, 325, 395, 435, 505], res=.0002, disp=td, dens=.95, fit=1.03, ext=.0014))
    # koshi-ate: leather waist plate on the belt and two leather loops that hold the saya by its back
    ys = np.linspace(-.046, .080, 9); pl = [belt(w, y, -.004, off=.0022) for y in ys]; pn = [np.array([-1, float(_belt(y + .004) - _belt(y - .004)) / .008 * .9, 0]) for y in ys]
    def pe(P, L, b, o, h, a):
        q = np.hypot(np.abs(L - .060) - .034, b); k = gr(np.abs(b), .0165, .0004); vn = vine(L, b, .0330, .0080) * sstep(.0140, .0125, np.abs(b)) * sstep(.012, .016, L) * sstep(.128, .122, L); return h + o * (.0006 * vn - .00035 * k), dict(a, cav=np.clip(o * (k + sstep(.25, .0, vn) * .15), 0, 1))
    parts.append(strap('plate', dk, pl, pn, lambda s: .044 * np.clip(1 - (np.abs(2 * s - 1) - .86).clip(0, 1) ** 2 / .14 ** 2 * .35, .3, 1), .0034, low=12, extra=pe, dens=.95))
    for nm, z, y, mid in (('A', .1830, .046, []), ('B', .2880, .068, [])):
        rows = [(z - .0095, POLE), (z - .0095, .0001), (z - .0089, .0022), (z - .005, .0026), (z + .005, .0026), (z + .0089, .0022), (z + .0095, .0001), (z + .0095, POLE)]
        def ad(P, zz, b, v, o, z=z):
            e = zz - z; h = .00012 * fbm(P * 260, 3); thr = b * 0; a = np.arctan2(np.where(o, -1, 1) * np.sqrt(np.clip(1 - v * v, 0, 1)), v) * .0135
            for sg in (-1, 1): q, m, k = stitches(a, e, sg * .0068, .0036); h = h + q; thr = np.maximum(thr, m)
            return h - .0003 * gr(np.abs(e), .0046, .0004), dict(thr=thr, rv=b * 0, cav=gr(np.abs(e), .0046, .0004))
        parts.append(band(ax, dk, 'band' + nm, rows, ad, dens=.95, th=around(20))); e0 = ax.edge(z, 1, -.0015); e1 = ax.edge(z, 1, .0045); tp = belt(w, y, -.018, off=.0050); nrm0 = np.array([-1., .15, 0])
        pts = [ax.at(z, ax.hy(z) * .45, .0030), ax.at(z, ax.hy(z) * .86, .0032) + [0, .0022, 0], e1 + [.004, .002, -.006]] + [np.array(m) for m in mid] + [tp, belt(w, y, -.004, off=.0052)]; nn = [X, X + [0, .9, 0], X + [0, .7, 0]] + [nrm0] * len(mid) + [nrm0, nrm0]
        parts.append(strap('hang' + nm, dk, pts, nn, .0130, .0026, low=12, rivets=((.07, .0026), (.955, .0030)), dens=.95))
    return ax, parts, zm


# ================================================================== falchion: heavy laced leather scabbard of the 13th century
def falchion():
    w = 'falchion'; ax = Axis(w, .100, wall=(.0044, .0044), p=2.7, end=.010, minw=.0120); g = ax.mouth(.0560, .0760); zm = ax.zm; zc = .722
    raw = lambda: hide((.155, .070, .030), (.40, .235, .115), .02); lea = mixm('leather', raw, thr=lambda: linen((.42, .33, .20)), lace=lambda: hide((.46, .33, .19), (.66, .52, .34))); fe = mixm('iron', darkiron, lin=lining, rv=brass); dk = mixm('strapleather', lambda: hide((.085, .040, .020), (.30, .165, .085)), thr=lambda: linen((.42, .33, .20)), rv=darkiron, lace=lambda: hide((.46, .33, .19), (.66, .52, .34)))
    def bd(P, z, b, v, o):
        hy = ax.hy(z); eb = b + hy; sh, thr, ho = stitches(z, eb, .0085, .0068); th2 = sh * 1.5; ln = gr(eb, .0125, .0005) + gr(hy - b, .0075, .0005) + gr(hy - b, .0095, .0004)           # thick seam along the belly edge
        welt = sstep(.0078, .0060, eb); ce = z * 0; m = sstep(.0155, .0170, eb) * sstep(.0125, .0135, hy - b) * sstep(.222, .226, z) * sstep(.712, .706, z); vn = vine(z, b - .0015, .0560, .0128) * m; grd = m * (1 - sstep(.0, .25, vn)); st = gr(np.hypot((frac(z / .0042) - .5) * .0042, (frac(b / .0042 + .5 * (np.floor(z / .0042) % 2)) - .5) * .0042), 0, .0007) * grd
        cr = gr(vnoise(P * np.array([90, 90, 34]), 8), 0, .035) * sstep(.1, .5, vnoise(P * 24, 9))
        return o * (-.00045 * ln + .00095 * vn - .00032 * st) + th2 - .0005 * welt * gr(eb, .0015, .0010) + .00024 * fbm(P * np.array([120, 120, 50]), 3, 3) - .00030 * cr - .0005 * wear(P, 11), dict(cav=np.clip(o * (ln * .8 + st * .8 + grd * .25) + ho + cr * .6, 0, 1), thr=thr, lace=b * 0)
    def ld(P, z, b, v, o): e = z - zm; k = gr(e, .0125, .0005) + gr(e, .0045, .0004); rv = b * 0; q = np.hypot(np.abs(np.abs(b) - .0170) - .0085, e - .0085); d = np.sqrt(np.clip(1 - (q / .0022) ** 2, 0, 1)); return -.0005 * k + .0010 * d + (hammer(P, .005, 3) - .5) * .00024 + .0001 * fbm(P * 420, 3), dict(cav=k, rv=sstep(0, .2, d))
    gg = lambda v, o: .0100 * np.abs(v) ** 2 - .0120 * np.clip(1 - np.abs(v) / .35, 0, 1)
    def cd(P, z, b, v, o):
        e = z - zc - gg(v, o) * sstep(.03, 0, z - zc); k = gr(e, .0035, .0005) + gr(e, .0055, .0004) * .7; rv = b * 0
        for x, y in ((.016, -.016), (.016, .016), (.050, 0.)): q = np.hypot(z - zc - x, b - y); d = np.sqrt(np.clip(1 - (q / .0026) ** 2, 0, 1)); rv = np.maximum(rv, d)
        return -.0005 * k + .0012 * rv + (hammer(P, .0060, 6) - .5) * .00030 + .0001 * fbm(P * 420, 3), dict(cav=k, rv=sstep(0, .2, rv))
    parts = [body(ax, lea, zm + .012, .790, bd, rows=14, splits=2, res=.00036), locket(ax, fe, zm, .0160, .0018, ld, g, slot=.040, steps=((.0080, .0020),)), chape(ax, fe, zc, .0017, cd, gg, rows=7)]
    parts.append(finial(ax, fe, [(.0015, .0046), (.0035, .0060), (.0070, .0052), (.0090, .0022)], n=12))
    # belt halves laced to the scabbard: wide upper wrap with X lacing, narrower lower wrap, joined by an oblique strap
    def wrap(nm, z, hw, lacing):
        rows = [(z - hw, POLE), (z - hw, .0001), (z - hw + .0007, .0026), (z - hw * .5, .0030), (z, .0030), (z + hw * .5, .0030), (z + hw - .0007, .0026), (z + hw, .0001), (z + hw, POLE)]
        def d(P, zz, b, v, o):
            e = zz - z; lc = b * 0; h = .00018 * fbm(P * 240, 3); cav = b * 0
            if lacing:
                for i in range(lacing):
                    y0 = (i - (lacing - 1) / 2) * .0190
                    for sg in (1, -1):
                        u = (b - y0) * .55 + sg * e * .60; q = np.abs(u) / .0024; on = (np.abs(e) < hw * .70) & (np.abs(b - y0) < .0125); pr = np.sqrt(np.clip(1 - q ** 4, 0, 1)) * on; h = np.maximum(h, pr * (.0019 if sg > 0 else .0014)); lc = np.maximum(lc, (q < 1) * on * 1.)
                    for sg in (1, -1):
                        for s2 in (1, -1): q = np.hypot(b - y0 - s2 * .0100 * 1., e - sg * hw * .70); cav = np.maximum(cav, sstep(.0030, .0020, q)); h = h - .0009 * sstep(.0028, .0018, q) * (lc < .5)
            k = gr(np.abs(e), hw - .0028, .0005); return h * np.where(o | (lc < .5), 1, 1) - .0004 * k, dict(lace=lc, cav=np.clip(k + cav * (lc < .5), 0, 1), thr=b * 0, rv=b * 0)
        return band(ax, dk, nm, rows, d, dens=1.0)
    parts += [wrap('wrapU', zm + .0365, .0165, 3), wrap('wrapL', .2100, .0095, 2)]
    a = [ax.at(z, b, .0042) for z, b in ((.1120, -.0230), (.1350, -.0120), (.1700, .0080), (.1990, .0220))]; parts.append(strap('oblique', dk, a, [(-1, 0, 0)] * 2 + [(-1, .15, 0)] * 2, .0150, .0026, low=8))
    eR = ax.edge(.2080, 1, 0)
    X = np.array([-1., 0, 0])
    pF = [ax.at(zm + .0385, -ax.hy(.10) * .45, .0042, side=1), ax.at(zm + .0340, -ax.hy(.10) * .80, .0046, side=1), np.array([.0175, -.0480, .0800]), belt(w, -.060, -.012), belt(w, -.060, .0), belt(w, -.060, .0150), belt(w, -.060, .0190, off=-.006)]; parts.append(strap('strapF', dk, pF, [X] * 6 + [UP], .0200, .0028, low=12))
    pR = [ax.at(.2100, ax.hy(.21) * .50, .0042), ax.at(.2085, ax.hy(.21) * .88, .0040) + [0, .0016, 0], eR + [.0060, .0060, -.0100], belt(w, .064, -.0160), belt(w, .064, .0), belt(w, .064, .0150), belt(w, .064, .0190, off=-.006)]; parts.append(strap('strapR', dk, pR, [X, X + [0, .9, 0], X + [0, .9, 0], X, X, X, UP], .0180, .0028, low=14, rivets=((.07, .0032),), holes=(.50, .56, .62)))
    return ax, parts, zm


# ================================================================== rapier: slim scabbard in a multi-strap hanger, about 1600
def rapier():
    w = 'rapier'; ax = Axis(w, .108, wall=(.0036, .0040), p=2.3, end=.010, minw=.0058); zm = .1040; ax.zm = ax.zmax = zm; zc = .905
    blk = lambda: hide((.017, .013, .012), (.12, .078, .052), .14); lea = mixm('leather', blk, thr=linen); st = mixm('steel', steel_, lin=lining, gilt=lambda: brass(base=(.80, .56, .22))); vel = mixm('velvet', velvet, sil=silverthread, edg=lambda: hide((.030, .018, .014), (.16, .09, .06)), rv=steel_); dk = mixm('strapleather', lambda: hide((.030, .018, .014), (.18, .105, .065), .08), thr=lambda: linen((.50, .44, .33)), rv=steel_)
    def bd(P, z, b, v, o):
        ln = sum(gr(np.abs(v), c, .030) for c in (.34, .62)) * o; k = b * 0; sh, thr, ho = stitches(z, b, 0., .0036); bk = (~o) * 1.; di = gr(frac(z / .0052) - .5, 0, .10) * (np.abs(v) < .30) * o
        return .00050 * o * np.exp(-(np.abs(v) / .20) ** 2) - .00032 * ln - .00022 * di + bk * (sh * .8 - .0003 * gr(b, 0, .0003)) + .00012 * fbm(P * np.array([170, 170, 50]), 3, 3) - .00022 * wear(P, 5), dict(cav=np.clip(ln * .8 + di * .5 + bk * ho, 0, 1), thr=thr * bk)
    def ld(P, z, b, v, o):
        e = z - zm; k = sum(gr(e, c, .00035) for c in (.0030, .0042, .0440, .0452)); vn = vine(e, b, .0180, .0042) * sstep(.0060, .0075, e) * sstep(.0425, .041, e) * sstep(.95, .8, np.abs(v)); gd = sstep(.0055, .0060, e) * sstep(.0428, .0423, e); return -.0004 * k + .0004 * vn - .00022 * gd, dict(cav=np.clip(k + gd * (1 - sstep(.0, .3, vn)) * .75, 0, 1), gilt=sstep(.15, .35, vn))
    gg = lambda v, o: -.0140 * np.clip(1 - np.abs(v) / .7, 0, 1)
    def cd(P, z, b, v, o): e = z - zc - gg(v, o) * sstep(.02, 0, z - zc); k = gr(e, .0022, .0004) + sum(gr(z - zc, c, .0004) for c in (.0300, .0316, .0600, .0616)); vn = vine(z - zc, b, .0130, .0030) * sstep(.0040, .0055, e) * sstep(.029, .028, z - zc); return -.0004 * np.minimum(k, 1) + .0003 * vn, dict(cav=np.clip(k + (e > .004) * (z - zc < .029) * (vn < .15) * .6, 0, 1), gilt=sstep(.15, .35, vn))
    parts = [body(ax, lea, zm + .030, .985, bd, rows=14, splits=3, res=.00032, th=around(22)), locket(ax, st, zm, .0480, .0014, ld, None, slot=.040, p=3.4, th=around(22)), chape(ax, st, zc, .0013, cd, gg, rows=7, th=around(20)), finial(ax, st, [(.0010, .0028), (.0024, .0040), (.0038, .0028), (.0062, .0050), (.0088, .0050), (.0108, .0026)], n=12)]
    # hanger: velvet-covered panel between belt and scabbard, its lower edge cut into five straps with buckles
    zb = [.178, .212, .246, .280, .314]; X = np.array([-1., 0, 0]); zmid = .246
    bt = np.array([0, .906, .422]); ez = np.array([0, 0, 1.]); wf = lambda s: np.interp(s, [0, .25, .45, .70, .90, 1], [.046, .046, .054, .098, .138, .150])
    pts = [belt(w, .046, .0190, off=-.0060), belt(w, .046, .0160, off=.0022), belt(w, .046, 0, off=.0026), np.array([.0330, .0420, .1350]), np.array([.0200, .0270, .1900]), np.array([.0110, .0120, .2330]), np.array([.0102, .0010, .2460])]
    f = sheet(pts, [bt, bt, bt, bt * .8 + ez * .2, bt * .3 + ez * .8, ez, ez], wf, .0034)
    def pd(P, N, t, th):
        L, b, o = f.loc(t, th); b = b if f(np.array(.9), np.array(1.5))[2] > f(np.array(.9), np.array(4.6))[2] else -b; W2 = wf(t) / 2; e = W2 - np.abs(b); k = gr(e, .0042, .0009); rope = .0006 * k * (.6 + .4 * np.sin(L / .0009 + b / .0013)); u = L - .046
        m = sstep(.0068, .0082, e) * sstep(.046, .050, L); ed = sstep(.0032, .0024, e); rv = b * 0
        vn = vine(L - .0480, b, .0500, .0118) * (np.abs(b) < .0140); l_, du, dv = lattice(L - .0480 + .0125, b, .0340, .0400); q2 = np.maximum(vn, rosette(du, dv, .0052, 5)[0] * (np.abs(b) > .0165) * (np.abs(b - dv) > .0190)) * m      # silver tendril, flowers strewn beside it
        bd_ = gr(L, .0440, .0008) * (e > .004); rope = np.maximum(rope, .0006 * bd_)
        for y0 in (-.013, .013): d = np.hypot(b - y0, L - .0230); rv = np.maximum(rv, np.sqrt(np.clip(1 - (d / .0030) ** 2, 0, 1)) * o)
        return (rope + .00085 * q2 * (.85 + .15 * np.sin(L / .0005))) * o + .0011 * rv + .00010 * fbm(P * 300, 3), dict(sil=np.clip(sstep(.3, .6, np.maximum(k, bd_)) + sstep(.12, .35, q2), 0, 1) * o, edg=np.clip(ed + (~o), 0, 1) * 1., rv=sstep(0, .2, rv), cav=gr(e, .0060, .0009) * .5)
    parts.append(P2('hanger', f, vel, [0, .008, .07, .14, .22, .32, .44, .56, .68, .80, .91, .992, 1], [180, 215, 255, 270, 285, 325, 360, 395, 435, 450, 465, 505], res=.0003, disp=pd, dens=.85, fit=1.01, ext=.0022))
    for i, z in enumerate(zb):
        hw = .0066; tilt = lambda v, o: np.where(o, 1, 1) * v * .0035; rows = [(z - hw, POLE, 1), (z - hw, .0001, 1), (z - hw + .0006, .0020, 1), (z, .0023, 1), (z + hw - .0006, .0020, 1), (z + hw, .0001, 1), (z + hw, POLE, 1)]
        def ad(P, zz, b, v, o, z=z):
            e = zz - z - v * .0035; h = .00012 * fbm(P * 260, 3); thr = b * 0; a = np.arctan2(np.where(o, -1, 1) * np.sqrt(np.clip(1 - v * v, 0, 1)), v) * .0120
            for sg in (-1, 1): q, m, k = stitches(a, e, sg * .0046, .0032); h = h + q * .8; thr = np.maximum(thr, m)
            return h, dict(thr=thr, rv=b * 0, cav=b * 0)
        parts.append(band(ax, dk, 'band%d' % i, rows, ad, tilt, dens=.9, th=around(16))); c = ax.at(z, .0, .0030); parts += buckle('buckle%d' % i, st, c, (0, 1., .17), (0, -.17, 1.), .0066, .0080, .0013, dens=.7)
    # front strap: keeps the hilt from tipping, from the top band forward to the belt
    e = ax.edge(.178, -1, .0); pf = [ax.at(.180, -.0060, .0032), ax.at(.177, -ax.hy(.178) * .9, .0034) + [0, -.002, 0], e + [.0060, -.0090, -.0120], np.array([.0200, -.0480, .1150]), np.array([.0330, -.0600, .0800]), belt(w, -.066, -.0130), belt(w, -.066, 0), belt(w, -.066, .0150), belt(w, -.066, .0190, off=-.006)]
    parts.append(strap('front', dk, pf, [X, X + [0, -.9, 0], X + [0, -.9, 0], X, X, X, X, X, UP], .0120, .0024, low=14, rivets=((.06, .0026),), holes=(.50, .55, .60)))
    return ax, parts, zm


# ================================================================== gladius: Mainz type, tinned bronze frame with gilt relief plates
def gladius():
    w = 'gladius'; ax = Axis(w, .078, wall=(.0044, .0046), p=3.0, end=.008, minw=.0105); g = ax.mouth(.0690, .0745); zm = ax.zm; zc = .470
    red = lambda: hide((.215, .030, .016), (.46, .165, .085), .05); gil = lambda: brass(base=(.80, .54, .20), r0=.26); lea = mixm('leather', red, thr=linen); tn = mixm('tinned', tin, gilt=gil, lin=lining); dk = mixm('strapleather', lambda: hide((.120, .050, .024), (.36, .20, .105)), thr=linen, rv=gil); wood_ = None
    def wreath(r, a, R, n=26): u = frac(a * n / TAU) - .5; sd = np.where(r > R, 1, -1); x = u * R * TAU / n; y = (r - R) * sd; X1, Y1 = (x * .8 + y * .6) / .0021, (-x * .6 + y * .8 - .0010) / .0010; return np.sqrt(np.clip(1 - X1 ** 2 - Y1 ** 2, 0, 1))
    def bust(x, y, s):
        """profile portrait, x up, y forward; 0..1 relief"""
        E = lambda cx, cy, rx, ry, k=0.: np.sqrt(np.clip(1 - (((x - cx * s) * math.cos(k) + (y - cy * s) * math.sin(k)) / (rx * s)) ** 2 - ((-(x - cx * s) * math.sin(k) + (y - cy * s) * math.cos(k)) / (ry * s)) ** 2, 0, 1))
        h = np.maximum.reduce([E(.20, -.05, .52, .42), E(.02, .17, .36, .24, .25), E(.07, .40, .11, .09), E(-.30, .17, .15, .17), E(-.42, -.10, .42, .20, .15), E(-.82, -.08, .26, .56), E(-.10, .33, .05, .07), E(-.17, .31, .045, .06)]); lau = .16 * np.sin(np.arctan2(x - .2 * s, y + .05 * s) * 22) * (E(.24, -.08, .54, .46) > 0) * (E(.10, .10, .36, .30) <= 0); return h * (1 + lau) - .25 * E(.16, .24, .05, .07) - .2 * E(.02, -.10, .09, .05)
    def bd(P, z, b, v, o):
        ln = gr(np.abs(b), .0205, .0006) * o; sh, thr, ho = stitches(z, b, 0., .0046); bk = (~o) * 1.; m = o * sstep(.222, .226, z) * sstep(.455, .449, z); l, du, dv = lattice(z - .335, b, .0320, .0330, .00048); l = l * (np.abs(b) < .0195) * m * sstep(.0215, .0235, np.hypot(z - .335, b)); ro, pt_ = rosette(du, dv, .0034, 6); ro = ro * m * sstep(.0215, .0235, np.hypot(z - .335, b)) * (np.abs(b) < .0175)
        return -.00042 * ln - .00042 * l + .0005 * ro + bk * (sh - .0004 * gr(b, 0, .0003)) + .00018 * fbm(P * np.array([150, 150, 60]), 3, 3) - .00022 * wear(P, 2), dict(cav=np.clip(ln + l * .9 + bk * ho, 0, 1), thr=thr * bk)
    def ld(P, z, b, v, o):
        e = z - zm; fr = np.maximum(gr(np.abs(b), .0235, .0008), 0) * (e > .005); k = gr(e, .0036, .0004); m = o * sstep(.0062, .0072, e) * sstep(.0360, .0350, e) * sstep(.0228, .0218, np.abs(b)); x, y = .0225 - e, b
        # two standing figures left and right of an altar under a gable
        al = np.maximum.reduce([np.sqrt(np.clip(1 - (np.maximum(np.abs(y) / .0034, np.abs(x + .0070) / .0050)) ** 6, 0, 1)), np.sqrt(np.clip(1 - (np.maximum(np.abs(y) / .0044, np.abs(x + .0015) / .0011)) ** 6, 0, 1)), np.sqrt(np.clip(1 - (y / .0016) ** 2 - ((x - .0025) / .0032) ** 2, 0, 1))]); fig = y * 0
        for s_ in (-1, 1):
            yy = (y - s_ * .0125) * s_; E = lambda cx, cy, rx, ry, q=0.: np.sqrt(np.clip(1 - (((x - cx) * math.cos(q) + (yy - cy) * math.sin(q)) / rx) ** 2 - ((-(x - cx) * math.sin(q) + (yy - cy) * math.cos(q)) / ry) ** 2, 0, 1)); fig = np.maximum.reduce([fig, E(.0098, 0, .0025, .0021), E(.0030, .0002, .0052, .0036), E(-.0070, .0004, .0066, .0042) * (1 - .25 * np.abs(np.sin(yy * 3800))), E(.0040, -.0050, .0014, .0042, -.5), E(.0015, .0048, .0052, .0012, .3)]); fig = np.maximum(fig, .8 * gr(yy, .0066, .0005) * (x > -.0125) * (x < .0115))
        gab = np.maximum(gr(x - .0128 - (.0 - np.abs(y)) * .0, 0, .0006), 0) ; rel = np.maximum(al, fig) * m; return o * (.0013 * rel + .00075 * fr + .0005 * gab * m) - .0004 * k + .00005 * fbm(P * 500, 3), dict(gilt=np.clip(sstep(.05, .25, rel) + fr * .0 + gab * m, 0, 1) * o, cav=np.clip(k + m * (rel < .05) * .28, 0, 1))
    def banded(z0):
        def d(P, z, b, v, o): e = z - z0; k = sum(gr(np.abs(e), c, .0004) for c in (.0044, .0056)); wv = np.sin(b / .0040 * math.pi); lf = vine(b, e, .0110, .0025) * (np.abs(e) < .0040); return -.0004 * k + .0005 * lf * o + .00005 * fbm(P * 500, 3), dict(gilt=sstep(.1, .3, lf) * o, cav=np.clip(k + (np.abs(e) < .004) * (lf < .1) * .35 * o, 0, 1))
        return d
    gg = lambda v, o: .0015 * np.abs(v) * 0
    def cd(P, z, b, v, o):
        e = z - zc; hy = ax.hy(z); k = gr(e, .0030, .0004) + gr(e, .0118, .0004); ed = gr(hy - np.abs(b), .0030, .0006) * (e > .012); h = -.0004 * k - .00035 * ed * o; x, y = e - .0165, b; pal = b * 0                  # palmette growing out of the cross band
        for a, L, W in ((0, .032, .0034), (.42, .027, .0030), (-.42, .027, .0030), (.86, .0185, .0026), (-.86, .0185, .0026), (1.28, .0125, .0022), (-1.28, .0125, .0022)):
            u, q = x * math.cos(a) + y * math.sin(a), -x * math.sin(a) + y * math.cos(a) - np.sign(a) * .10 * (np.clip(x * math.cos(a) + y * math.sin(a), 0, 1) ** 2) / L; s_ = np.clip(u / L, 0, 1); ww = W * (.25 + 1.0 * s_ ** 1.5) * np.sqrt(np.clip(1 - s_ ** 7, 0, 1)) + 1e-6; r = np.sqrt(np.clip(1 - (q / ww) ** 2, 0, 1)) * (u > 0) * (u < L); pal = np.maximum(pal, r * (1 - .45 * gr(q, 0, ww * .22)))
        boss = np.sqrt(np.clip(1 - ((x + .0005) ** 2 + y ** 2) / .0036 ** 2, 0, 1)); pal = np.maximum(pal, boss); st_ = b * 0
        for zc2, s in ((.064, .0046), (.083, .0036)): st_ = np.maximum(st_, rosette(e - zc2, b, s, 6)[0])
        zz = beads(b, e, .0074, .0042, .0015); rel = np.clip(np.maximum(pal, st_), 0, 1) * o; return h + .0012 * rel + .0007 * zz * o + .00005 * fbm(P * 500, 3), dict(gilt=np.clip(sstep(.04, .2, rel) + sstep(.0, .2, zz) * o, 0, 1), cav=np.clip(k + ed * .8 * o + (e > .013) * (rel < .04) * o * .25, 0, 1))
    parts = [body(ax, lea, zm + .020, .560, bd, rows=12, splits=2), locket(ax, tn, zm, .0380, .0016, ld, g, slot=.040, p=4., dens=1.25), chape(ax, tn, zc, .0019, cd, None, rows=9, dens=1.15)]
    parts.append(finial(ax, tn, [(.0010, .0042), (.0028, .0052), (.0040, .0034), (.0056, .0046), (.0092, .0086), (.0126, .0092), (.0160, .0074), (.0180, .0030)], n=16, disp=lambda P, N, t, th: (-.0004 * gr(P[..., 2], ax.end + .0110, .0005), dict(gilt=t * 0 + 1., cav=gr(P[..., 2], ax.end + .0110, .0006)))))
    for nm, z0 in (('bandA', .1185), ('bandB', .2060)): parts.append(band(ax, tn, nm, [(z0 - .0072, POLE), (z0 - .0072, 0), (z0 - .0065, .0024), (z0 - .0045, .0028), (z0 + .0045, .0028), (z0 + .0065, .0024), (z0 + .0072, 0), (z0 + .0072, POLE)], banded(z0)))
    for sg, nm in ((-1, 'L'), (1, 'R')):                                                     # edge guttering from the mouth to the chape
        zs = np.linspace(zm + .030, zc + .006, 9); pts = [ax.edge(z, sg, -.0019) for z in zs]; f = ribbon(pts, [(0, sg, 0)] * 9, lambda s: 2 * .76 * np.interp(s, np.linspace(0, 1, 9), [ax.hx(z) for z in zs]) + .0012, .0062, p=3.2)
        def gd(P, N, t, th, f=f): L, b, o = f.loc(t, th); return .00005 * fbm(P * 500, 3) - .0002 * gr(np.abs(b), .0034, .0004) * o, dict(gilt=t * 0, cav=t * 0)
        parts.append(P2('gutter' + nm, f, tn, [0, .004] + list(np.linspace(0, 1, 9)[1:-1]) + [.996, 1], [205, 250, 290, 335, 385, 430, 470, 515], res=.0003, disp=gd, dens=.75, fit=1.02, ext=.002))
    # portrait medallion in a laurel wreath, halfway down
    c = ax.at(.335, 0, 0); f = lathe([(.004, 0, 0), (.004, .0192, .0192), (.0, .0192, .0192), (-.0017, .0180, .0180), (-.0017, .0085, .0085), (-.0017, 0, 0)], axis='x', center=c)
    def rd(P, N, t, th): x, y = -(P[..., 2] - .335), P[..., 1] - c[1]; r, a = np.hypot(x, y), np.arctan2(x, y); m = sstep(.0182, .0176, r) * (N[..., 0] < -.5); wr = wreath(r, a, .0150); bu = bust(x, y, .0115) * (r < .0125); k = gr(r, .0123, .0004) + gr(r, .0178, .0003); return m * (.0008 * wr + .0017 * bu - .0003 * k), dict(gilt=m * np.clip(sstep(.05, .2, bu) + sstep(.1, .3, wr), 0, 1), cav=np.clip(k * m + m * (r < .012) * (bu < .05) * .3, 0, 1))
    parts.append(P2('medallion', f, tn, [0, 1, 2, 3, 4, 5], 24, res=.00013, disp=rd, dens=1.8, fit=1.01, uw={0: .05, 1: .3, 2: .6}))
    for nm, z, sg in (('F1', .1185, -1), ('R1', .1185, 1), ('F2', .2060, -1), ('R2', .2060, 1)): e = ax.edge(z, sg, .0098); parts += [staple(ax, 'staple' + nm, tn, z, sg, w=.0062, L=.0100, out=.0058, dens=.7), wire('ring' + nm, tn, e, .0078, .0016, (0, -sg, 0), (0, 0, 1), dens=.7)]
    eF, eR, eR2 = ax.edge(.1185, -1, .0098), ax.edge(.1185, 1, .0098), ax.edge(.2060, 1, .0098)
    parts += [loop_strap(w, 'strapF', dk, eF, .0078, -.054, .0130, tab=.014), loop_strap(w, 'strapR', dk, eR2, .0078, .066, .0130, tab=.014)]
    return ax, parts, zm


# ================================================================== knife: stitched and tooled belt sheath
def knife():
    w = 'knife'; ax = Axis(w, .078, wall=(.0030, .0034), p=2.4, end=.008, minw=.0065); g = ax.mouth(.0610, .0680); zm = ax.zm; zc = .222
    bro = lambda: hide((.130, .052, .024), (.36, .195, .100), .05); lea = mixm('leather', bro, thr=linen); br = mixm('brass', brass, lin=lining); dk = mixm('strapleather', lambda: hide((.062, .030, .018), (.25, .140, .078)), thr=linen, rv=brass)
    def bd(P, z, b, v, o):
        hy = ax.hy(z); e = hy - np.abs(b); z1 = .138; fr = gr(e, .0038, .0004) + gr(e, .0050, .0004); k = sum(gr(z, c, .0004) for c in (.0865, .0880, z1 - .0008, z1 + .0008, zc - .006)); up = sstep(.0892, .0900, z) * sstep(z1 - .0016, z1 - .0026, z) * (e > .0056); lo = sstep(z1 + .0018, z1 + .0026, z) * sstep(zc - .0066, zc - .0076, z) * (e > .0056)
        vn = vine(z - .1130, b, .0330, .0100) * up; l, du, dv = lattice(z, b, .0105, .0105, .00036); ro = sstep(.0011, .0006, np.hypot(du, dv)); q = o * 1.
        return q * (-.00038 * np.minimum(fr + k, 1) + .00070 * vn - .00018 * up * (vn < .05) - lo * (.00036 * l + .0003 * ro)) + .00014 * fbm(P * np.array([170, 170, 70]), 3, 3) - .00028 * wear(P, 4), dict(cav=np.clip(q * (fr + k + lo * np.maximum(l, ro) * .9 + up * sstep(.15, .0, vn) * .30), 0, 1), thr=b * 0)
    def ld(P, z, b, v, o): e = z - zm; k = sum(gr(e, c, .00035) for c in (.0030, .0042, .0128)); return -.0004 * k + .0005 * beads(b, e, .0086, .0032, .0012) + .00005 * fbm(P * 500, 3), dict(cav=k)
    gg = lambda v, o: -.0060 * np.clip(1 - np.abs(v) / .6, 0, 1)
    def cd(P, z, b, v, o): e = z - zc - gg(v, o) * sstep(.014, 0, z - zc); k = gr(e, .0022, .0004) + gr(e, .0036, .0003); return -.0004 * k + .0005 * beads(b, z - zc, .0130, .0030, .0010) * o + .00005 * fbm(P * 500, 3), dict(cav=k)
    parts = [body(ax, lea, zm + .010, .246, bd, rows=12, splits=1, res=.00018), locket(ax, br, zm, .0150, .0014, ld, g, slot=.034, steps=((.0060, .0014),)), chape(ax, br, zc, .0013, cd, gg, rows=6), finial(ax, br, [(.0010, .0030), (.0024, .0040), (.0036, .0026), (.0058, .0050), (.0084, .0050), (.0102, .0020)], n=12)]
    # welted seam: both leather layers run out into a stitched flange along the back edge
    zs = np.linspace(zm + .016, zc + .004, 8); pts = [ax.edge(z, 1, .0016) for z in zs]; f = ribbon(pts, [(-1, 0, 0)] * 8, lambda s: .0110 * np.interp(s, [0, .05, .93, 1], [.75, 1, 1, .55]), .0048, p=4.)
    def fd(P, N, t, th): L, b, o = f.loc(t, th); s, m, h = stitches(L, np.where(o, b, b), .0016 * (1 if f.loc(.5, np.array(1.))[1] > 0 else 1) * FS, .0042); fc = np.abs(np.cos(th)) > .45; lay = gr(np.cos(th), 0, .10) * (np.abs(b) > .003); return s * 1.1 * fc - .0005 * lay + .0001 * fbm(P * 260, 3), dict(thr=m * fc, cav=np.clip(h * fc + lay, 0, 1))
    a, b = f(np.array(.5), np.array(math.pi / 2)), f(np.array(.5), np.array(0.)); FS = 1. if a[1] > b[1] else -1.
    parts.append(P2('seam', f, lea, [0, .006] + list(np.linspace(0, 1, 8)[1:-1]) + [.994, 1], STRAP, res=.00018, disp=fd, dens=1.1, fit=1.03, ext=.0016))
    # belt loop: wide strap riveted to the back, up over the belt
    X = np.array([-1., 0, 0]); I = lambda z, o: ax.at(z, -.0005, o, side=1); pts = [I(.1620, .0016), I(.1450, .0016), I(.1220, .0017), I(.1040, .0034)] + [belt(w, y, k) for y, k in ((.0040, -.0120), (.0020, .0), (.0000, .0150))] + [belt(w, .0000, .0190, off=-.0060)]
    parts.append(strap('beltloop', dk, pts, [X] * 7 + [UP], lambda s: np.interp(s, [0, .06, .4, 1], [.0140, .0200, .0230, .0230]), .0028, low=14, rivets=((.08, .0030), (.24, .0030))))
    # thong that ties sheath and hilt side to the belt: two turns under the mouth band with a small knot on the outer face
    zt = zm + .0205
    def turns(s): a = -math.pi * .5 + s * TAU * 2.1; z = zt + s * .0075; c, B = ax.frame(z); e = 2 / 2.4; v = np.sign(np.sin(a)) * np.abs(np.sin(a)) ** e; C = B * (v * (ax.hy(z) + .0012 + .0052 * (v > 0) * np.abs(v) ** 6))[..., None]; C[..., 0] += np.sign(np.cos(a)) * np.abs(np.cos(a)) ** e * (ax.hx(z) + .0012); C[..., 1] += c; C[..., 2] += z; return C
    s = np.linspace(0, 1, 40); C = turns(s); N = unit((C - np.stack([0 * s, ax.cy(C[:, 2]), C[:, 2]], -1)) * np.array([1.6, 1, 0])); th_ = mixm('thong', lambda: hide((.30, .19, .10), (.55, .40, .25)), thr=linen)
    parts.append(P2('thong', ribbon(C, N, .0034, .0022, p=2.6), th_, [0, .006] + list(np.linspace(0, 1, 30)[1:-1]) + [.994, 1], 6, res=.0002, disp=lambda P, N, t, th: (.0001 * fbm(P * 400, 3), {}), dens=.8, fit=1.05, ext=.0012)); k = ax.at(zt + .004, -.0030, .0026)
    for nm, q in (('knot', [k + [0, -.0045, -.0030], k + [-.0024, 0, 0], k + [0, .0045, .0030]]), ('end1', [k + [-.0010, 0, 0], k + [-.0022, -.0030, .0090], ax.at(zt + .024, -.0062, .0016), ax.at(zt + .036, -.0055, .0014)]), ('end2', [k + [-.0010, 0, 0], k + [-.0024, .0032, .0080], ax.at(zt + .020, .0036, .0016), ax.at(zt + .029, .0046, .0014)])): parts.append(P2(nm, ribbon(q, [X] * len(q), .0036, .0022, p=2.6), th_, [0, .02, .25, .5, .75, .98, 1], 6, res=.0002, disp=lambda P, N, t, th: (.0001 * fbm(P * 400, 3), {}), dens=.8, fit=1.05, ext=.0012))
    return ax, parts, zm


ALL = dict(sword=sword, longsword=longsword, katana=katana, falchion=falchion, rapier=rapier, gladius=gladius, knife=knife)


def bake_parts(full, parts, px, spp, tmp):
    """like swordkit.bake, but only one high-poly part exists at a time (a third of the memory), and finished parts are kept in
    tmp, so that an interrupted run goes on where it stopped"""
    import hashlib
    sc = bpy.context.scene; os.makedirs(tmp, exist_ok=True); tgt = bpy.data.materials.new('BAKE_TARGET'); tgt.use_nodes = True; node = tgt.node_tree.nodes.new('ShaderNodeTexImage'); tgt.node_tree.nodes.active = node; rows, ims = {}, {}
    for p in parts: p.lo.data.materials.clear(); p.lo.data.materials.append(tgt); p.lo.hide_render = True
    bk = sc.render.bake; bk.use_selected_to_active = True; bk.use_cage = False; bk.margin = 0; bk.use_clear = False; bk.normal_space = 'TANGENT'; bk.normal_r, bk.normal_g, bk.normal_b = 'POS_X', 'POS_Y', 'POS_Z'
    buf = np.zeros(px * px * 4, np.float32); res = {}
    for key in ('col', 'orm', 'nrm'): ims[key] = bpy.data.images.new(full + '_' + key, px, px, alpha=True, float_buffer=True); ims[key].colorspace_settings.name = 'Non-Color'; ims[key].pixels.foreach_set(buf); res[key] = np.zeros((px, px, 4), np.float32)
    for p in parts:
        h = hashlib.md5(np.round(p.LP, 6).tobytes() + np.round(p.HP, 6).tobytes() + repr([i['rect'] for i in p.islands]).encode() + repr(spp).encode())
        for a in sorted(p.att): h.update(np.round(np.asarray(p.att[a], float), 3).tobytes())
        fn = f'{tmp}/{p.name}_{h.hexdigest()[:10]}.npz'; cut = [tuple(int(q) for q in (max(y - 3, 0), y + b + 4, max(x - 3, 0), x + a + 4)) for x, y, a, b in (i['rect'] for i in p.islands)]; t = time.time()
        if os.path.exists(fn):
            d = np.load(fn)
            for key in res:
                for i, (y0, y1, x0, x1) in enumerate(cut): res[key][y0:y1, x0:x1] = np.maximum(res[key][y0:y1, x0:x1], d[f'{key}{i}'])
            rows[p.name] = 0; p.HP = None; p.att = {}; continue
        p.build_high(); p.HP = None; p.att = {}; save = {}
        for key, src, typ, n in (('col', 'ECOL', 'EMIT', spp[0]), ('orm', 'EORM', 'EMIT', spp[1]), ('nrm', 'BSDF', 'NORMAL', spp[2])):
            route(p.mat, src); ims[key].pixels.foreach_set(buf); node.image = ims[key]; sc.cycles.samples = n
            for q in parts: q.lo.hide_render = key != 'orm' and q is not p                                     # low-poly neighbours act as occluders
            bpy.ops.object.select_all(action='DESELECT'); p.hi.select_set(True); p.lo.hide_render = False; p.lo.select_set(True); bpy.context.view_layer.objects.active = p.lo
            bk.cage_extrusion = getattr(p, 'ext', .0035); bk.max_ray_distance = getattr(p, 'maxd', .0075); bpy.ops.object.bake(type=typ); p.lo.hide_render = True
            a = np.empty(px * px * 4, np.float32); ims[key].pixels.foreach_get(a); a = a.reshape(px, px, 4)
            for i, (y0, y1, x0, x1) in enumerate(cut): c = a[y0:y1, x0:x1].copy(); save[f'{key}{i}'] = c; res[key][y0:y1, x0:x1] = np.maximum(res[key][y0:y1, x0:x1], c)
        me = p.hi.data; bpy.data.objects.remove(p.hi, do_unlink=True); bpy.data.meshes.remove(me); np.savez(fn + '.tmp.npz', **save); os.replace(fn + '.tmp.npz', fn); print('    baked', p.name, '%.0fs' % (time.time() - t), flush=True)
    for m in {p.mat.name: p.mat for p in parts}.values(): route(m, 'BSDF')
    for im in ims.values(): bpy.data.images.remove(im)
    return res


def build(name, px=2048, fast=False, export=True, geo=False):
    print('=====', name, flush=True); reset(); t = time.time(); ax, parts, zm = ALL[name]()
    for p in parts: p.name = '%s_%s' % (name, p.name)
    pack(parts, px); nh = sum(p.HP.shape[0] * p.HP.shape[1] for p in parts)
    for p in parts: p.build_low(px)
    tr = {p.name.split('_', 1)[1]: len(p.lo.data.polygons) for p in parts}; print('  mouth z=%.4f..%.4f end z=%.4f' % (ax.zm, ax.zmax, ax.end)); print('  tris', sum(tr.values()), tr, 'high faces', nh, '%.0fs' % (time.time() - t), flush=True)
    if geo:
        for p in parts: p.build_high()
        return ax, parts
    import shutil, tempfile
    full = 'scabbard_' + name; tmp = f'{tempfile.gettempdir()}/scabbard_bake/{name}'; res = bake_parts(full, parts, px, (1, 2, 1) if fast else (2, 4, 2), tmp); contact_dirt(res); tex = finish(full, res, px, uv_mask(parts, px)); gm = game_material(full, tex); bpy.ops.object.select_all(action='DESELECT')
    for p in parts: p.lo.data.materials.clear(); p.lo.data.materials.append(gm); p.lo.hide_render = False; p.lo.select_set(True)
    lo = parts[0].lo; bpy.context.view_layer.objects.active = lo; bpy.ops.object.join(); lo.name = lo.data.name = full
    bpy.data.orphans_purge(do_recursive=True) if hasattr(bpy.data, 'orphans_purge') else None
    bpy.ops.object.select_all(action='DESELECT'); lo.select_set(True); bpy.context.view_layer.objects.active = lo
    if export: bpy.ops.export_scene.gltf(filepath=f'{MODELS}/{full}.glb', export_format='GLB', use_selection=True, export_apply=False, export_tangents=True, export_image_format='AUTO', export_yup=True, export_animations=False)
    bpy.ops.wm.save_as_mainfile(filepath=f'{BL}/weapons/{full}.blend', compress=True); shutil.rmtree(tmp, ignore_errors=True); print('  total %.0fs' % (time.time() - t), flush=True)


if __name__ == '__main__':
    a = sys.argv[1:]; names = [x for x in a if x in ALL] or list(ALL); px = int(a[a.index('--px') + 1]) if '--px' in a else 2048
    for n in names: build(n, px, '--fast' in a, '--noexport' not in a, '--geo' in a)
