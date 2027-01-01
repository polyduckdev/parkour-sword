"""Surface textures of the game world (the shader assets/shaders/surface.gdshaderinc uses them), made with numpy.
Every surface starts as a height field in MILLIMETRES on a seamless tile of known size, so relief, normals, occlusion and
parallax depth agree with each other and with the real size of the thing.

  assets/textures/world/<set>_color.png    sRGB colour            <set>_normal.png  tangent space normal (+Y up)
  assets/textures/world/<set>_orm.png      occlusion/rough/metal  <set>_height.png  8 bit height, 1 = surface, 0 = deepest
  assets/textures/detail/<name>.png        R,G = normal  B = height  A = brightness/roughness change (0.5 = none)
  assets/textures/world/macro.png          slow colour noise that hides the tiling
  assets/textures/surfaces.json            tile size and depth of every set + which material uses which set

python3 blender/surface_tex.py [names...]      then tools/fix_texture_imports.py and an import
"""
import os, sys, json, math, struct, time
import numpy as np
import scipy.fft as sfft
from scipy.spatial import cKDTree
from numba import njit
from PIL import Image

ROOT = os.environ.get("GAME_ROOT") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
WORLD = os.path.join(ROOT, "assets", "textures", "world")
DETAIL = os.path.join(ROOT, "assets", "textures", "detail")
LIST = os.path.join(ROOT, "assets", "textures", "surfaces.json")
for d in (WORLD, DETAIL): os.makedirs(d, exist_ok=True)
INFO = {"sets": {}, "details": {}}


# ------------------------------------------------------------------------------------------------ noise and shapes
def fbm(px, seed, beta=2.0, lo=0.0, hi=1e9, aniso=(1, 1), py=None):
    """Seamless noise, mean 0, std 1. lo/hi = features per tile; aniso > 1 stretches along that axis (x, y)."""
    py = py or px; rng = np.random.default_rng(seed)
    fy = np.fft.fftfreq(py)[:, None] * py * aniso[1]; fx = np.fft.rfftfreq(px)[None] * px * aniso[0]
    f = np.sqrt(fx * fx + fy * fy); f[0, 0] = 1
    a = f ** (-beta / 2 - .5); a[(f < lo) | (f > hi)] = 0; a[0, 0] = 0
    n = sfft.irfft2(a * np.exp(2j * np.pi * rng.random(a.shape)), s=(py, px), workers=2).astype(np.float32)
    return n / n.std()


def blur(h, s):
    fy = np.fft.fftfreq(h.shape[0])[:, None]; fx = np.fft.rfftfreq(h.shape[1])[None]
    return sfft.irfft2(sfft.rfft2(h, workers=2) * np.exp(-2 * (np.pi * s) ** 2 * (fx * fx + fy * fy)), s=h.shape, workers=2).astype(np.float32)


def ss(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)


def lerp(a, b, t): return a + (b - a) * t


def cells(px, n, seed, warp=0.0, py=None, k=2, aniso=1.0):
    """Seamless Voronoi: distance to the k nearest points (in units of the mean spacing) and the id of the nearest."""
    py = py or px; rng = np.random.default_rng(seed); ny = max(2, round(n * py / px))
    P = rng.random((n * ny, 2)) * (px, py)
    yy, xx = np.mgrid[0:py, 0:px].astype(np.float32)
    if warp:
        xx = xx + fbm(px, seed + 1, 2.0, lo=n * .5, py=py) * warp * px / n; yy = yy + fbm(px, seed + 2, 2.0, lo=n * .5, py=py) * warp * px / n
    Q = np.stack([np.mod(xx, px), np.mod(yy, py)], -1).reshape(-1, 2)
    d, i = cKDTree(P, boxsize=(px, py)).query(np.minimum(Q, np.array([px, py]) - 1e-3), k=k, workers=2)
    return [d[:, j].reshape(py, px).astype(np.float32) * n / px for j in range(k)], i[:, 0].reshape(py, px), rng.random((len(P), 4)).astype(np.float32)


@njit(cache=True)
def _stamp(h, mask, pts, mode):
    """pts: x, y, radius, depth, stretch, angle, wobble seed. mode 0: round hole, 1: cone (crack), 2: bump."""
    H, W = h.shape
    for n in range(len(pts)):
        x, y, r, dep, st, an, sd = pts[n]
        R = int(r * max(st, 1.0) * 1.3) + 2; ca, sa = math.cos(an), math.sin(an)
        for j in range(int(y) - R, int(y) + R + 1):
            for i in range(int(x) - R, int(x) + R + 1):
                dx = i - x; dy = j - y; u = (dx * ca + dy * sa) / st; v = -dx * sa + dy * ca
                d = math.sqrt(u * u + v * v)
                if sd != 0.0:
                    a = math.atan2(v, u); d /= 1 + .16 * math.sin(2 * a + sd) + .11 * math.sin(3 * a + sd * 2.3) + .07 * math.sin(5 * a + sd * 4.1)
                if d >= r: continue
                t = d / r; jj = j % H; ii = i % W
                if mode == 0: v2 = dep * min(1.0, 1.25 * math.sqrt(1 - t * t)); h[jj, ii] = max(h[jj, ii], v2)
                elif mode == 1: v2 = dep * (1 - t); h[jj, ii] = max(h[jj, ii], v2)
                else: v2 = dep * math.sqrt(1 - t * t); h[jj, ii] = max(h[jj, ii], v2)
                mask[jj, ii] = max(mask[jj, ii], 1 - t * t * t)


def holes(px, n, r_mm, dep, mmpx, seed, stretch=(1, 1.5), mode=0, py=None, density=None, power=2.5):
    """Many holes with a natural size distribution (few big, many small). Returns depth in mm and a soft mask."""
    py = py or px; rng = np.random.default_rng(seed); P = np.zeros((n, 7), np.float64)
    P[:, 0] = rng.random(n) * px; P[:, 1] = rng.random(n) * py
    if density is not None: P = P[density[P[:, 1].astype(int), P[:, 0].astype(int)] > rng.random(n)]; n = len(P)
    t = rng.random(n) ** power; r = lerp(r_mm[0], r_mm[1], t); P[:, 2] = np.maximum(r / mmpx, .8)
    P[:, 3] = lerp(dep[0], dep[1], t) * rng.uniform(.6, 1.1, n); P[:, 4] = rng.uniform(*stretch, n); P[:, 5] = rng.random(n) * math.pi; P[:, 6] = rng.random(n) * 6 + .1
    h = np.zeros((py, px), np.float32); m = np.zeros((py, px), np.float32); _stamp(h, m, P, mode); return h, m


def cracks(px, n, width_mm, dep, mmpx, seed, length=(.25, .9), wander=.10, branch=2, heading=None, spread=3.2):
    """Cracks: a direction with fractal sideways jitter (jagged, never curling back), side branches, changing width.
    wander = sideways jitter as a part of the length, branch = mean number of side cracks."""
    rng = np.random.default_rng(seed); pts = []
    todo = [(rng.random() * px, rng.random() * px, (rng.random() * 2 * math.pi if heading is None else heading + rng.normal() * .03), rng.uniform(*length) * px, 1.0, 0) for _ in range(n)]
    while todo:
        x, y, a, L, w, lv = todo.pop(); m = max(int(L / .6), 8); k = np.arange(1, m // 2 + 1); sh = rng.normal(size=len(k)) + 1j * rng.normal(size=len(k))
        f = lambda e, hi: np.fft.irfft(np.concatenate([[0], sh * k ** -e * (k < hi)]), m * 2)[:m]
        off = f(1.6, m / 6); off = (off - np.linspace(off[0], off[-1], m)) / (off.std() + 1e-9) * L * wander * .5; t = np.linspace(0, 1, m); ww = np.fft.irfft(np.concatenate([[0], sh[::-1] * k ** -1.0 * (k < m / 30 + 2)]), m * 2)[:m]; ww = .68 + .22 * ww / (ww.std() + 1e-9)
        X = x + np.cos(a) * L * t - np.sin(a) * off; Y = y + np.sin(a) * L * t + np.cos(a) * off; taper = np.minimum(1, (1 - t) / .35 + .08) * np.minimum(1, t / .10 + (.15 if lv == 0 else .8)); W = np.clip(ww, .3, 1.1) * w * taper
        pts.append(np.stack([X % px, Y % px, np.maximum(width_mm * W / mmpx, .85), dep * np.clip(W, .1, 1) ** .6, np.ones(m), np.zeros(m), np.zeros(m)], 1))
        for _ in range(rng.poisson(branch) if lv < 2 else 0):
            i = int(rng.uniform(.1, .8) * m); todo.append((X[i], Y[i], a + rng.choice((-1, 1)) * rng.uniform(.45, 1.15), L * rng.uniform(.12, .45), w * rng.uniform(.4, .7), lv + 1))
    h = np.zeros((px, px), np.float32); m = np.zeros((px, px), np.float32); P = np.concatenate(pts).astype(np.float64); _stamp(h, m, P, 1)
    wide = np.zeros((px, px), np.float32); m2 = np.zeros((px, px), np.float32); P[:, 2] = P[:, 2] * spread + 2; P = P[::3].copy(); _stamp(wide, m2, P, 1)
    return h, m, m2


# ------------------------------------------------------------------------------------------------------- output files
def png(path, a): Image.fromarray(np.clip(a * 255 + .5, 0, 255).astype(np.uint8)).save(path, compress_level=6)


def normals(h, mmx, mmy=None, k=1.0):
    dx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * .5 / mmx * k; dy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * .5 / (mmy or mmx) * k
    z = 1 / np.sqrt(dx * dx + dy * dy + 1); return np.stack([-dx * z, dy * z, z], -1)


def occlusion(h, mmpx, k=1.0):
    """How much of the sky a point sees: depth below the surroundings compared with their distance."""
    o = 0
    for s in (1.2, 4, 12): o = o + np.clip((blur(h, s / mmpx) - h) / s, 0, 1.5) * (.55, .9, 1.1)[(1.2, 4, 12).index(s)]
    return np.clip(1 - k * o, .18, 1)


def save(name, h, col, rough, metal=0.0, tile=1.0, tile_y=None, hpx=1024, nk=1.0, ao=1.0, unique=False):
    py, px = h.shape; tile_y = tile_y or tile * py / px; mm = tile * 1000 / px; mmy = tile_y * 1000 / py
    top = np.percentile(h, 99.5); low = np.percentile(h, .05); depth = float(top - low)
    png(f"{WORLD}/{name}_color.png", col); png(f"{WORLD}/{name}_normal.png", normals(h, mm, mmy, nk) * .5 + .5)
    o = occlusion(h, mm, ao); b = lambda v: np.broadcast_to(np.asarray(v, np.float32), h.shape); png(f"{WORLD}/{name}_orm.png", np.stack([o, np.clip(b(rough), .05, 1), np.clip(b(metal), 0, 1)], -1))
    H = np.clip((h - low) / depth, 0, 1.0); k = px // hpx
    if k > 1: H = H.reshape(py // k, k, px // k, k).mean((1, 3))
    Image.fromarray(np.clip(H * 255 + .5, 0, 255).astype(np.uint8)).save(f"{WORLD}/{name}_height.png", compress_level=6); lum = (np.clip(col, 0, 1) ** 2.2).mean((0, 1))
    INFO["sets"][name] = dict(tile=[round(tile, 5), round(tile_y, 5)], depth=round(depth / 1000, 5), mean=[round(float(x), 4) for x in lum], texels_per_cm=round(px / tile / 100, 1), **({"unique": True} if unique else {}))
    print(f"{name}: {px}x{py}, {tile} m, {px / tile / 100:.1f} texels/cm, depth {depth:.1f} mm, mean height {H.mean():.2f}, colour {lum.round(3)}")


def detail(name, h, mod, tile, k=1.0):
    """h in mm, mod = brightness/roughness change, std about 1."""
    px = h.shape[1]; n = normals(h, tile * 1000 / px, k=k); lo, hi = np.percentile(h, (.5, 99.5))
    png(f"{DETAIL}/{name}.png", np.stack([n[..., 0] * .5 + .5, n[..., 1] * .5 + .5, np.clip((h - lo) / (hi - lo), 0, 1), np.clip(.5 + .16 * mod, 0, 1)], -1))
    INFO["details"][name] = dict(tile=tile, depth=round(float(hi - lo) / 1000, 6), variance=round(float((n[..., 0] ** 2 + n[..., 1] ** 2).mean()), 4), texels_per_cm=round(px / tile / 100, 1))
    print(f"detail {name}: {px / tile / 100:.0f} texels/cm, {hi - lo:.2f} mm, slope variance {INFO['details'][name]['variance']}")


rgb = lambda *c: np.array(c, np.float32)


# ------------------------------------------------------------------------------------------------------------- world
def concrete():
    """Cast concrete: sand and cement skin with a few shallow air holes (many dark ones read as noise), worn patches that show the gravel, cracks, run-off stains."""
    px, tile = 2048, 5 / 3; mm = tile * 1000 / px
    slow = fbm(px, 1, 2.6, hi=12); mid = fbm(px, 2, 1.8, lo=8, hi=120); sand = fbm(px, 3, .3, lo=250); grit = fbm(px, 4, 1.0, lo=90)
    wear = ss(1.15, 1.85, .95 * fbm(px, 5, 2.4, hi=40) + .22 * fbm(px, 6, 1.6, lo=15))               # where the skin is gone
    (d1, d2), idx, rnd = cells(px, 150, 7, .22); stone = ss(0, .24, d2 - d1) * (rnd[idx, 0] > .30)   # gravel about 11 mm
    dome = np.sqrt(np.clip(1 - (d1 * 1.25) ** 2, 0, 1)) * stone
    air, airm = holes(px, 620, (1.0, 6.0), (.7, 3.6), mm, 8, density=np.clip(.45 + .4 * fbm(px, 9, 2.2, hi=10), .03, 1), power=3.2)
    spall, spm = holes(px, 26, (10, 34), (2.5, 5.0), mm, 10, stretch=(1, 2.2), power=1.6); spall *= .8 + .2 * np.clip(grit, -2, 2); rough_floor = spm > .02
    c, cm, cw = cracks(px, 2, .9, 6.0, mm, 11, length=(.5, .9), wander=.09, branch=2); hc, hm, hw = cracks(px, 4, .35, 2.0, mm, 12, length=(.10, .35), wander=.11, branch=1)
    h = .55 * slow + .28 * mid + .16 * grit * (.5 + wear) + .07 * sand
    h += wear * (-1.5 + 2.3 * dome) + rough_floor * (.9 * dome + .25 * grit); h -= spall + cw * .5 * (.6 + .4 * np.clip(grit, -1, 1))
    h = np.minimum(h, h - air); h -= np.maximum(c, hc)
    tone = .62 + .030 * slow + .018 * mid + .010 * sand + .010 * grit
    col = tone[..., None] * rgb(1.0, .992, .972); warm = fbm(px, 13, 2.6, hi=10)[..., None]; col *= 1 + .012 * warm * rgb(1, .1, -1.0)
    pal = np.stack([.47 + .30 * rnd[:, 1], .45 + .27 * rnd[:, 1] + .02 * rnd[:, 2], .42 + .22 * rnd[:, 1] + .05 * (rnd[:, 2] - .5)], -1)
    g = (np.maximum(wear, rough_floor * .9) * ss(.1, .6, dome))[..., None]; col = lerp(col, pal[idx] * (1 + .05 * grit[..., None]), .8 * g)
    col *= 1 - .22 * (wear[..., None] * (1 - ss(.0, .5, dome[..., None])))
    run = ss(.6, 2.3, fbm(px, 14, 1.8, lo=10, aniso=(1, 6)) + .6 * slow); col *= 1 - .13 * run[..., None] * rgb(.8, 1, 1.2)
    lime = ss(1.1, 2.4, fbm(px, 15, 2.2, lo=3, hi=90)); col = lerp(col, rgb(.76, .76, .74), .30 * lime[..., None])
    rust = ss(1.9, 3.0, fbm(px, 16, 2.0, lo=4, hi=200)); col = lerp(col, rgb(.50, .36, .24), .22 * rust[..., None])
    dark = np.maximum.reduce([.24 * ss(.05, .9, airm) * np.clip(air / 2, .25, 1), .60 * np.clip(cm * 1.5, 0, 1), .55 * np.clip(hm * 1.4, 0, 1), .16 * cw, .10 * hw]); col *= 1 - dark[..., None]
    save("concrete", h, col, .80 + .05 * sand * .6 - .10 * g[..., 0] + .07 * wear - .07 * lime + .06 * run, tile=tile, hpx=2048)


def wood():
    """Weathered sawn board, grain along U: raised late wood, fibres, drying cracks, knots."""
    px, tile = 2048, 1.0; mm = tile * 1000 / px; yy, xx = (np.mgrid[0:px, 0:px] / px).astype(np.float32)
    warp = fbm(px, 21, 3.0, aniso=(5, 1), hi=24); w2 = fbm(px, 22, 2.2, aniso=(11, 1), lo=4, hi=400); ph = yy * 46 + 1.9 * warp + .22 * w2; kn = np.zeros((px, px), np.float32); kring = np.zeros((px, px), np.float32); rng = np.random.default_rng(23)
    for kx, ky, r in ((.21, .31, .017), (.70, .78, .021), (.52, .09, .011), (.90, .55, .008), (.40, .62, .013)):
        dx = ((xx - kx + .5) % 1 - .5) * .62; dy = (yy - ky + .5) % 1 - .5; d = np.sqrt(dx * dx + dy * dy) * (1 + .05 * warp); ph += np.sign(dy + 1e-6) * r * 62 * np.exp(-(d / (r * 2.6)) ** 2) * (1 - np.exp(-(np.abs(dy) / (r * .35)) ** 2)); k = 1 - ss(r * .82, r * 1.02, d); kn = np.maximum(kn, k); kring = np.where(k > 0, .5 + .5 * np.sin(d * 2300 + 2 * w2), kring)
    t = ph % 1.0; ring = np.where(t < .80, (t / .80) ** 2.6, 1 - ss(.80, .97, t)); ring = ring * (1 - kn) + kring * kn       # slow rise, sharp end
    fib = fbm(px, 24, .5, aniso=(46, 1), lo=60); fine = fbm(px, 25, .2, aniso=(22, 1), lo=250); tone = fbm(px, 26, 2.4, aniso=(4, 1), hi=30)
    c, cm, cw = cracks(px, 13, .85, 7.0, mm, 27, length=(.10, .55), wander=.022, branch=0, heading=0.0); hc, hm, hw = cracks(px, 90, .30, 2.0, mm, 28, length=(.02, .12), wander=.03, branch=0, heading=0.0, spread=2)
    pore, pm = holes(px, 5200, (.3, .55), (.3, .9), mm, 29, stretch=(6, 22), power=1.5); P = pore                    # random angle is wrong for pores
    pores = ss(1.15, 2.3, fbm(px, 30, .3, aniso=(16, 1), lo=170)) * (1 - ring * .6)
    worm, wm = holes(px, 26, (.7, 1.3), (3, 5), mm, 31, stretch=(1, 1.15), power=1)
    dents = np.clip(fbm(px, 32, 2.6, lo=4, hi=40) - 1.3, 0, 2); h = .95 * ring + .22 * fib + .09 * fine - .55 * pores - .7 * dents + .28 * tone + .5 * kn
    h -= np.maximum.reduce([c, hc, worm]) + .35 * cw
    v = .775 - .25 * ring + .035 * fib + .022 * fine + .040 * tone - .14 * pores; col = v[..., None] * rgb(1, .955, .885) * (1 - .10 * ring[..., None] * rgb(0, .25, .55))
    col = lerp(col, (.34 + .14 * kring)[..., None] * rgb(1, .80, .62), .85 * kn[..., None])
    grey = ss(.3, 2.0, fbm(px, 33, 2.4, aniso=(3, 1), hi=40)); col = lerp(col, col.mean(-1, keepdims=True) * rgb(.95, .97, .97), .45 * grey[..., None])
    col *= 1 - np.maximum.reduce([.80 * np.clip(cm * 1.5, 0, 1), .55 * np.clip(hm * 1.3, 0, 1), .85 * ss(.05, .5, wm), .14 * cw])[..., None]
    save("wood", h, col, .74 - .14 * ring + .05 * fib * .5 + .10 * grey + .1 * cm, tile=tile)


def plaster():
    """Lime plaster put on by hand: overlapping trowel strokes, sand, crazing, places where the top coat fell off."""
    px, tile = 2048, 1.25; mm = tile * 1000 / px; rng = np.random.default_rng(41); stroke = np.zeros((px, px), np.float32)
    yy, xx = np.mgrid[0:px, 0:px].astype(np.float32); sd = .0
    for i in range(70):                                            # arcs of the trowel, each leaves a small ridge at its edge
        cx, cy, R, a0, sp, w = rng.random() * px, rng.random() * px, rng.uniform(260, 620), rng.random() * 6.283, rng.uniform(.5, 1.1), rng.uniform(70, 150)
        dx = (xx - cx + px / 2) % px - px / 2; dy = (yy - cy + px / 2) % px - px / 2; r = np.hypot(dx, dy); a = np.abs((np.arctan2(dy, dx) - a0 + math.pi) % (2 * math.pi) - math.pi)
        m = ss(0, 60, R - r) * ss(0, 60, r - R + w) * ss(0, .35, sp - a); e = np.exp(-((r - R + 30) / 9) ** 2) * ss(0, .35, sp - a); stroke = lerp(stroke, .5 * rng.uniform(-1, 1) + 1.6 * (r - R + w) / w * .5, m * .8) + 1.15 * e
    slow = fbm(px, 42, 2.6, hi=10); mid = fbm(px, 43, 1.8, lo=6, hi=90); sand = fbm(px, 44, .2, lo=240); grit = fbm(px, 45, .9, lo=80)
    c, cm, cw = cracks(px, 3, .7, 4.5, mm, 46, length=(.3, .9), wander=.10, branch=2); (d1, d2), _, _ = cells(px, 9, 47, .30); craze = (1 - ss(.004, .016, d2 - d1)) * ss(.1, 1.1, fbm(px, 48, 2.4, hi=8))
    ch = fbm(px, 49, 2.4, lo=3, hi=260); chip = ss(1.72, 1.80, ch); halo = ss(1.45, 1.72, ch) * (1 - chip); pits, pm = holes(px, 900, (.5, 2.6), (.5, 2.2), mm, 50)
    h = .9 * slow + .45 * mid + .75 * stroke + .09 * sand + .20 * grit - pits - craze * 1.0 - chip * (3.6 - .55 * grit - .25 * sand) + .5 * halo; h -= c + .3 * cw
    v = .885 + .016 * mid + .010 * sand + .020 * np.clip(stroke, -1, 2) + .014 * slow; col = v[..., None] * rgb(1, .985, .952)
    st = ss(.3, 2.2, fbm(px, 51, 2.4, hi=60)); col *= 1 - .11 * st[..., None] * rgb(.7, 1, 1.6); run = ss(.6, 2.4, fbm(px, 52, 1.6, lo=14, aniso=(1, 7)) + .7 * slow); col *= 1 - .07 * run[..., None] * rgb(.9, 1, 1.15)
    under = (.60 + .035 * grit + .03 * sand)[..., None] * rgb(1, .88, .72); col = lerp(col, under, .92 * chip[..., None]); col *= 1 + .05 * halo[..., None]
    col *= 1 - np.maximum.reduce([.60 * np.clip(cm * 1.5, 0, 1), .30 * craze, .12 * cw, .35 * ss(.1, .9, pm)])[..., None]; save("plaster", h, col, .87 + .03 * sand + .06 * chip - .03 * np.clip(stroke, -1, 1), tile=tile)


def stone():
    """Rough hewn limestone: broken facets, chisel marks, fossils and pits, cracks, lichen."""
    px, tile = 2048, 1.0; mm = tile * 1000 / px
    (d1, d2), idx, rnd = cells(px, 11, 61, .28); yy, xx = np.mgrid[0:px, 0:px] / px * 11
    tilt = (rnd[idx, 0] - .5) * np.sin(xx * 2 * math.pi / 11 * 3 + rnd[idx, 2] * 6) + (rnd[idx, 1] - .5) * np.cos(yy * 2 * math.pi / 11 * 3 + rnd[idx, 3] * 6)
    facet = blur((rnd[idx, 3] - .5) * 5 + 5 * tilt, 5) - 1.4 * (1 - ss(0, .12, d2 - d1)); slow = fbm(px, 62, 2.6, hi=14); mid = fbm(px, 63, 1.9, lo=8, hi=160); grit = fbm(px, 64, .8, lo=100); sand = fbm(px, 65, .2, lo=300)
    bed = fbm(px, 66, 1.8, aniso=(7, 1), lo=3, hi=300); rng = np.random.default_rng(67); ch = np.zeros((px, px), np.float32); hm = np.zeros((px, px), np.float32); P = []
    for g in range(34):                                            # groups of parallel chisel marks
        x, y, a = rng.random() * px, rng.random() * px, rng.normal(.9, .25); n = rng.integers(3, 8); sp = rng.uniform(16, 26)
        for i in range(n): P.append((x + math.cos(a + 1.57) * sp * i, y + math.sin(a + 1.57) * sp * i, rng.uniform(5, 8), rng.uniform(1.2, 2.6), rng.uniform(6, 13), a + rng.normal() * .06, rng.random() * 6 + .1))
    _stamp(ch, hm, np.array([[p[0] % px, p[1] % px, *p[2:]] for p in P]), 0)
    pits, pm = holes(px, 650, (1.0, 6.5), (.8, 4.5), mm, 68, stretch=(1, 2), density=np.clip(.4 + .4 * fbm(px, 69, 2, hi=14), .02, 1), power=3); c, cm, cw = cracks(px, 5, 1.2, 9, mm, 70, length=(.2, .6), wander=.14)
    h = facet + 1.3 * slow + .95 * mid + .17 * grit + .06 * sand + .40 * bed - ch - pits - c - .6 * cw
    v = .775 + .030 * mid + .018 * slow + .020 * grit * .8 + .012 * sand + .020 * bed + .05 * (rnd[idx, 2] - .5) + .035 * ss(.1, .9, hm); w = fbm(px, 71, 2.4, hi=20)[..., None]; col = v[..., None] * (rgb(1, .985, .955) + .013 * w * rgb(1, .2, -1))
    li = fbm(px, 72, 1.6, lo=6, hi=400); l1 = ss(1.35, 1.75, li); l2 = ss(1.5, 1.9, fbm(px, 73, 1.6, lo=9, hi=400)); col = lerp(col, rgb(.66, .70, .58) * (1 + .06 * grit[..., None]), .50 * l1[..., None]); col = lerp(col, rgb(.72, .62, .40) * (1 + .08 * grit[..., None]), .34 * l2[..., None]); h += .5 * l1 + .4 * l2
    dirt = np.clip((blur(h, 10 / mm) - h) / 7, 0, 1); col *= 1 - .42 * dirt[..., None] * rgb(.85, 1, 1.15); col *= 1 - np.maximum(.70 * np.clip(cm * 1.4, 0, 1), .18 * ss(.1, .9, pm))[..., None]
    save("stone", h, col, .84 + .03 * sand + .06 * dirt + .05 * l1, tile=tile)


def roof():
    """Old clay tile: drag marks of the press, lime spots, soot, lichen discs and moss cushions."""
    px, tile = 2048, .8; mm = tile * 1000 / px; slow = fbm(px, 81, 2.5, hi=14); mid = fbm(px, 82, 1.8, lo=8, hi=200); grit = fbm(px, 83, .8, lo=100); sand = fbm(px, 84, .2, lo=300)
    drag = fbm(px, 85, 1.0, aniso=(1, 26), lo=20); pits, pm = holes(px, 1500, (.5, 3.4), (.5, 2.6), mm, 86, power=3); pop, popm = holes(px, 34, (5, 14), (1.5, 3.2), mm, 87, stretch=(1, 1.5), power=1.4); c, cm, cw = cracks(px, 4, .6, 4, mm, 88, length=(.10, .3), wander=.12)
    m = fbm(px, 89, 1.9, hi=90) + .25 * grit; moss = ss(1.35, 1.8, m); (d1, d2), idx, rnd = cells(px, 120, 90, .2); cush = np.sqrt(np.clip(1 - (d1 * 1.1) ** 2, 0, 1)); disc, dm = holes(px, 60, (4, 15), (1, 1), mm, 91, stretch=(1, 1.2), mode=2, power=1.5); dm = ss(.05, .35, dm) * (1 - .45 * ss(.55, .95, dm))
    h = .8 * slow + .40 * mid + .30 * drag + .16 * grit + .07 * sand - pits - pop - c + .35 * dm * (1 + .5 * grit) + moss * (1.2 + 3.2 * cush * (.5 + .5 * rnd[idx, 0]) + .35 * sand)
    v = .84 + .035 * mid + .030 * slow + .020 * drag + .014 * sand; col = v[..., None] * rgb(.70, .385, .275); col *= 1 + .07 * fbm(px, 92, 2.2, hi=24)[..., None] * rgb(.5, .1, -.6)
    soot = ss(.2, 2.2, fbm(px, 93, 2.2, hi=40) + .4 * drag); col *= 1 - .36 * soot[..., None]; lime = ss(1.3, 2.6, fbm(px, 94, 1.8, lo=4, hi=200)); col = lerp(col, rgb(.72, .60, .52), .40 * lime[..., None]); col = lerp(col, rgb(.62, .33, .22), .7 * ss(.1, .5, popm)[..., None]); col = lerp(col, rgb(.66, .67, .58) * (1 + .07 * grit[..., None]), .72 * dm[..., None])
    mc = (.20 + .15 * cush * rnd[idx, 1] + .03 * sand)[..., None] * rgb(1.05, 1.13, .55) + rgb(.03, .03, .01); col = lerp(col, mc, .95 * moss[..., None]); col *= 1 - np.maximum(.6 * np.clip(cm * 1.4, 0, 1), .38 * ss(.1, .9, pm) * (1 - moss))[..., None]
    save("roof", h, col, .74 + .03 * sand + .08 * soot + .18 * moss + .06 * dm, tile=tile)


def metal():
    """Forged and used iron: hammer marks, scratches in all directions, pitting, a little rust in the low places."""
    px, tile = 1024, .5; mm = tile * 1000 / px; slow = fbm(px, 101, 2.4, hi=14); mid = fbm(px, 102, 1.6, lo=10, hi=120); fine = fbm(px, 103, .3, lo=150)
    (d1, _), idx, rnd = cells(px, 20, 104, .1); ham = -.55 * np.clip(1 - d1 * d1 * 1.5, 0, 1) * (.4 + .6 * rnd[idx, 0]); rng = np.random.default_rng(105); P = []
    for i in range(300):
        x, y, a, L, w, dp = rng.random() * px, rng.random() * px, rng.normal(.4, .9), rng.exponential(70) + 10, rng.uniform(.8, 1.3), rng.uniform(.05, .22)
        for s in np.arange(0, L, .7): P.append((x + math.cos(a) * s, y + math.sin(a) * s, w, dp * min(1, 4 * s / L, 4 * (L - s) / L + .05), 1, 0, 0))
    sc = np.zeros((px, px), np.float32); sm = np.zeros((px, px), np.float32); P = np.array(P); P[:, 0] %= px; P[:, 1] %= px; _stamp(sc, sm, P, 1)
    pit, pm = holes(px, 1100, (.4, 1.7), (.1, .5), mm, 106, density=np.clip(.35 + .5 * fbm(px, 107, 2, hi=14), 0, 1)); rust = ss(.9, 2.2, fbm(px, 108, 1.8, hi=200) + .6 * pm - .4 * ham)
    h = ham + .16 * slow + .05 * mid + .012 * fine - sc - pit + rust * .10 * (1 + fine)
    v = .84 + .025 * slow + .02 * mid + .015 * fine; col = v[..., None] * rgb(1, .995, .985); col = lerp(col, (.55 + .07 * fine)[..., None] * rgb(1, .62, .38), .55 * rust[..., None]); col *= 1 - .28 * ss(.1, .9, pm)[..., None]; col = lerp(col, rgb(.97, .97, .97), .5 * np.clip(sm * 1.3, 0, 1)[..., None])
    save("metal", h, col, .40 + .05 * slow + .04 * mid + .03 * fine + .36 * rust - .10 * sm + .12 * pm, 1 - .75 * rust, tile=tile, ao=1.5)


def threads(px, nx, ny, seed, tile_mm, py=None, slub=.22, twist=5.0):
    """Plain weave with twisted yarns of uneven thickness. Height 0..1, mask of the gaps, tint per yarn."""
    py = py or px; rng = np.random.default_rng(seed); yy, xx = np.mgrid[0:py, 0:px].astype(np.float32); wob = .10
    u = xx / px * nx + wob * fbm(px, seed + 1, 2.0, lo=3, hi=nx * 2, py=py); v = yy / py * ny + wob * fbm(px, seed + 2, 2.0, lo=3, hi=nx * 2, py=py)
    iu = np.floor(u).astype(int) % nx; iv = np.floor(v).astype(int) % ny; fu = u - np.floor(u) - .5; fv = v - np.floor(v) - .5; over = (iu + iv) % 2
    wu = .47 + slub * .3 * (fbm(px, seed + 3, 1.5, aniso=(nx, 1), hi=nx * 30, py=py)) * .5; wv = .47 + slub * .3 * (fbm(px, seed + 4, 1.5, aniso=(1, ny), hi=ny * 30, py=py)) * .5
    pu = np.sqrt(np.clip(1 - (fu / np.clip(wu, .3, .5)) ** 2, 0, 1)); pv = np.sqrt(np.clip(1 - (fv / np.clip(wv, .3, .5)) ** 2, 0, 1)); arch_u = np.cos(np.pi * fv); arch_v = np.cos(np.pi * fu)
    hu = pu * (.45 + .55 * np.where(over == 1, arch_u, -.55 * arch_u)); hv = pv * (.45 + .55 * np.where(over == 0, arch_v, -.55 * arch_v)); top = hu > hv
    tw = np.where(top, np.sin(2 * np.pi * (fv * twist * .8 + fu * 1.6)), np.sin(2 * np.pi * (fu * twist * .8 + fv * 1.6))); h = np.maximum(hu, hv) + .055 * tw * (np.maximum(hu, hv) > .1)
    t = np.where(top, rng.random(nx)[iu], rng.random(ny)[iv]).astype(np.float32); return h.astype(np.float32), t


def burlap():
    px, tile = 1024, .16; h, t = threads(px, 48, 48, 121, 160); f = fbm(px, 125, .5, lo=120); l = fbm(px, 126, 2.0, hi=20); fuzz = ss(1.5, 2.6, fbm(px, 127, .4, lo=60, aniso=(4, 1))) + ss(1.5, 2.6, fbm(px, 128, .4, lo=60, aniso=(1, 4)))
    H = 1.55 * h + .05 * f + .25 * l + .25 * np.clip(fuzz, 0, 1); v = .50 + .30 * np.clip(h, 0, 1) + .10 * (t - .5) + .025 * f + .020 * l + .06 * np.clip(fuzz, 0, 1); col = v[..., None] * rgb(1, .955, .86) * 1.08
    save("burlap", H, col, .93, tile=tile, hpx=512)


def endgrain():
    """Cut end of a log: rings, rays, drying cracks, saw marks."""
    px, tile = 1024, .6; mm = tile * 1000 / px; yy, xx = (np.mgrid[0:px, 0:px] / px).astype(np.float32); w = fbm(px, 131, 2.6, hi=10); ph = yy * 38 + 1.1 * w + 2.0 * np.sin(2 * np.pi * xx) * .8; t = ph % 1; ring = np.where(t < .75, (t / .75) ** 2, 1 - ss(.75, .98, t))
    ray = fbm(px, 132, .6, aniso=(1, 22), lo=60); saw = np.sin(2 * np.pi * (xx * 31 + yy * 9 + .12 * w)); fine = fbm(px, 133, .3, lo=150); c, cm, cw = cracks(px, 12, 1.3, 9, mm, 134, length=(.08, .35), wander=.05, branch=0, heading=math.pi / 2)
    h = .6 * ring + .2 * ray + .45 * saw + .12 * fine + .5 * w - c - .5 * cw; v = .76 - .17 * ring + .03 * ray + .02 * fine + .025 * saw; col = v[..., None] * rgb(1, .95, .87) * (1 - .78 * np.clip(cm * 1.5, 0, 1))[..., None]; save("endgrain", h, col, .88, tile=tile)


def bark():
    px, tile = 1024, .5; mm = tile * 1000 / px; (d1, d2), idx, rnd = cells(px, 16, 141, .35); yy, xx = np.mgrid[0:px, 0:px]
    rid = fbm(px, 142, 1.8, aniso=(5, 1), lo=5, hi=200); fur = np.abs(fbm(px, 143, 2.0, aniso=(4.5, 1), lo=5, hi=150)); plate = ss(.05, .75, fur); mid = fbm(px, 144, 1.2, lo=30); fine = fbm(px, 145, .3, lo=150); c, cm, cw = cracks(px, 26, .9, 4, mm, 146, length=(.03, .12), wander=.10, branch=0, heading=math.pi / 2)
    h = 8.5 * plate + .9 * rid + .8 * mid * plate + .25 * fine - c; v = .44 + .30 * plate + .05 * mid + .03 * fine; col = v[..., None] * rgb(1, .93, .84); li = ss(1.5, 2.1, fbm(px, 147, 1.7, lo=5, hi=300)) * plate; col = lerp(col, rgb(.66, .70, .56), .6 * li[..., None]); save("bark", h, col * (1 - .5 * np.clip(cm * 1.4, 0, 1))[..., None], .93, tile=tile)


def _cuts(h, col, n, box, L, rng, edge, inside, w=3.0, dep=2.0):
    """Sword cuts: an open slit with frayed, raised lips."""
    py, px = h.shape; yy, xx = np.mgrid[0:py, 0:px].astype(np.float32)
    for _ in range(n):
        x, y, a, l = rng.uniform(box[0], box[1]), rng.uniform(box[2], box[3]), rng.uniform(-1, 1) + (1.57 if rng.random() < .3 else 0), rng.uniform(*L); t = (xx - x) * math.cos(a) + (yy - y) * math.sin(a); s = np.abs(-(xx - x) * math.sin(a) + (yy - y) * math.cos(a)); f = np.clip(t / l, 0, 1); ok = (t > 0) & (t < l)
        ww = w * np.clip(np.sin(np.pi * f), 0, 1) ** .6 + .5; cut = (ok * (1 - ss(ww * .7, ww * 1.15, s)))[..., None]; lip = (ok * ss(ww * .8, ww * 1.2, s) * (1 - ss(ww * 1.6, ww * 2.8, s)))
        col[:] = lerp(col, edge, .55 * lip[..., None]); col[:] = lerp(col, inside, cut); h += .5 * lip; h[:] = lerp(h, h.min() * 0 - dep, cut[..., 0])


def dummy_torso():
    """Sack around the straw body, u = angle (0.5 = front). Painted rings, patched dirt, cuts."""
    px, py = 2048, 1024; h, t = threads(px, 300, 152, 151, 1440, py=py); f = fbm(px, 155, .5, lo=150, py=py); l = fbm(px, 156, 2.2, hi=24, py=py); v = .56 + .27 * np.clip(h, 0, 1) + .11 * (t - .5) + .02 * f + .025 * l; col = v[..., None] * rgb(.93, .775, .535) * 1.05
    dirt = ss(.5, 2.2, fbm(px, 157, 2.2, hi=60, py=py)); col *= 1 - .28 * dirt[..., None]; yy, xx = np.mgrid[0:py, 0:px].astype(np.float32); d = np.hypot((xx - 1024) * 1.44 / px, (yy - 410) * .73 / py) + .0012 * l; wear = fbm(px, 158, 1.9, lo=3, py=py); red, white = rgb(.60, .10, .085), rgb(.86, .83, .76); paint = np.zeros((py, px), np.float32)
    for r1, r0, c in ((.150, .118, red), (.118, .086, white), (.086, .054, red), (.054, .024, white), (.024, 0, red)):
        a = ((d <= r1) & (d > r0)) * ss(-1.1, .1, wear + 1.4 * (h - .55) + .2 * f) * .94; paint = np.maximum(paint, a); col = lerp(col, c * (.66 + .42 * np.clip(h, 0, 1))[..., None], a[..., None])
    H = 1.7 * h + .5 * l + .08 * f; H = H * (1 - .30 * paint) + .55 * paint; rng = np.random.default_rng(9); _cuts(H, col, 10, (640, 1420, 180, 800), (110, 270), rng, rgb(.86, .76, .50), rgb(.13, .095, .06), 4.5, 3.2); save("dummy_torso", H, col, .93 - .16 * paint, tile=1.44, tile_y=.73, unique=True, hpx=1024, nk=.9)


def shield():
    """Round practice shield, 0.5 m: six planks, thick brushed paint that flakes off, cuts."""
    px, tile = 1024, .5; mm = tile * 1000 / px; yy, xx = (np.mgrid[0:px, 0:px]).astype(np.float32); pw = px / 6; pl = np.minimum((xx / pw).astype(int), 5); rng = np.random.default_rng(161); off = rng.integers(0, px, 6)[pl]
    w = fbm(px, 162, 2.8, aniso=(1, 5), hi=24); w = w[(yy.astype(int) + off) % px, xx.astype(int)]; t = (xx / px * 52 + 1.6 * w) % 1; ring = np.where(t < .8, (t / .8) ** 2.5, 1 - ss(.8, .97, t)); fib = fbm(px, 163, .5, aniso=(1, 40), lo=40); fine = fbm(px, 164, .3, lo=200)
    v = (.72 - .20 * ring + .04 * fib) * rng.uniform(.88, 1.1, 6)[pl]; col = v[..., None] * rgb(.90, .665, .44); h = .6 * ring + .25 * fib + .08 * fine + rng.uniform(-.5, .5, 6)[pl]
    d = np.hypot(xx - px / 2 + .5, yy - px / 2 + .5) / (px / 2); a = np.arctan2(yy - px / 2, xx - px / 2); wear = fbm(px, 165, 1.7, lo=3) + .35 * fib + .8 * (ring - .5); red, white = rgb(.55, .10, .08), rgb(.85, .82, .74); brush = np.sin(d * 420 + 2.5 * fbm(px, 166, 2, hi=30)); paint = np.zeros((px, px), np.float32); edge = 1 - ss(.0, .04, np.abs(d - .5)) * 0
    for r1, r0, c in ((1.0, .74, red), (.74, .50, white), (.50, .28, red), (.28, 0, white)):
        m = ((d <= r1) & (d > r0)) * ss(-.75, -.60, wear); paint = np.maximum(paint, m); col = lerp(col, c * (.94 + .035 * brush + .03 * fib)[..., None], .96 * m[..., None])
    h += paint * (.55 + .07 * brush); ed = np.abs(blur(paint, 2.0) - paint) * paint; col *= 1 - .3 * ed[..., None]; gap = 1 - ss(1.2, 3.2, np.minimum(xx % pw, pw - xx % pw)); h -= 4.5 * gap; col *= 1 - .82 * gap[..., None]
    _cuts(h, col, 16, (140, 880, 140, 880), (80, 300), rng, rgb(.74, .58, .38), rgb(.30, .20, .12), 2.2, 2.6); save("shield", h, col, .80 - .30 * paint + .05 * fine, tile=tile, unique=True, hpx=512)


def macro():
    a = np.stack([fbm(512, 171 + i, b, hi=c) * .16 + .5 for i, (b, c) in enumerate(((2.2, 200), (2.4, 60), (1.6, 250)))], -1); png(f"{WORLD}/macro.png", a)


# ------------------------------------------------------------------------------------------------------------ details
def d_grit():
    """Concrete, mortar, clay from 20 cm: sand grains and pinholes."""
    px, tile = 1024, .3125; mm = tile * 1000 / px; (d1, d2), idx, rnd = cells(px, 210, 201, .15); g = np.sqrt(np.clip(1 - (d1 * 1.15) ** 2, 0, 1)) * rnd[idx, 0] ** 2; p, m = holes(px, 1500, (.3, 1.3), (.25, 1.1), mm, 202, power=2.5); n = fbm(px, 203, .9, lo=40); f = fbm(px, 204, .2, lo=250); detail("grit", .32 * g + .10 * n + .035 * f - p, .55 * n + .5 * f + 1.6 * (g - .2) - 2.2 * m, tile)


def d_fibre():
    """Wood from 20 cm, grain along U."""
    px, tile = 1024, .25; f = fbm(px, 211, .4, aniso=(30, 1), lo=60); g = fbm(px, 212, .2, aniso=(9, 1), lo=200); p = ss(1.3, 2.4, fbm(px, 213, .3, aniso=(14, 1), lo=130)); detail("fibre", .085 * f + .045 * g - .38 * p, .8 * f + .4 * g - 2.0 * p, tile)


def d_rock():
    px, tile = 1024, .25; mm = tile * 1000 / px; n = fbm(px, 221, 1.3, lo=14); f = fbm(px, 222, .3, lo=200); (d1, d2), idx, rnd = cells(px, 90, 223, .3); fa = blur(rnd[idx, 0], 1.0) + ss(0, .2, d2 - d1) * .5; p, m = holes(px, 700, (.3, 1.6), (.3, 1.3), mm, 224, stretch=(1, 2)); detail("rock", .20 * n + .05 * f + .22 * fa - p, .7 * n + .5 * f + 1.2 * (rnd[idx, 1] - .5) - 2 * m, tile)


def d_steel():
    """Ground steel: lines along U of every width, a few stray scratches."""
    px, tile = 1024, .10; a = fbm(px, 231, .25, aniso=(70, 1), lo=40); b = fbm(px, 232, .2, aniso=(18, 1), lo=160); s = np.zeros((px, px), np.float32); rng = np.random.default_rng(233); P = []
    for i in range(46):
        x, y, an, L = rng.random() * px, rng.random() * px, rng.normal(0, .5), rng.exponential(130) + 20
        for t in np.arange(0, L, .7): P.append(((x + math.cos(an) * t) % px, (y + math.sin(an) * t) % px, 1.0, .03 * min(1, 5 * t / L, 5 * (L - t) / L + .05), 1, 0, 0))
    m = np.zeros_like(s); _stamp(s, m, np.array(P), 1); detail("steel", .0055 * a + .0035 * b - s * .5, .9 * a + .6 * b + 1.2 * m, tile)


def d_weave():
    """Wool and linen cloth."""
    px, tile = 512, .024; h, t = threads(px, 26, 26, 241, 24, slub=.25, twist=6); f = fbm(px, 245, .5, lo=60); fz = ss(1.6, 2.6, fbm(px, 246, .5, lo=24, aniso=(3, 1))); detail("weave", .30 * h + .018 * f + .05 * fz, 2.0 * (np.clip(h, 0, 1) - .62) + 1.2 * (t - .5) + .25 * f, tile, k=.8)


def d_knit():
    """Jersey / fleece of the hoodie: rows of V-shaped loops."""
    px, tile = 512, .024; n = 20; yy, xx = np.mgrid[0:px, 0:px] / px * n; u = xx % 1 - .5; s = np.sign(u); v = (yy + .9 * np.abs(u) + .06 * fbm(px, 251, 2, hi=40)) % 1 - .5; loop = np.sqrt(np.clip(1 - ((np.abs(u) - .25) / .25) ** 2, 0, 1)) * (.45 + .55 * np.sqrt(np.clip(1 - (v / .5) ** 2, 0, 1))); f = fbm(px, 252, .5, lo=60); tw = np.sin(2 * np.pi * (v * 2 + np.abs(u) * 5)); detail("knit", .30 * loop + .020 * f + .012 * tw, 1.9 * (loop - .6) + .3 * f, tile, k=.8)


def d_denim():
    """Twill: diagonal ribs."""
    px, tile = 512, .024; n = 32; yy, xx = np.mgrid[0:px, 0:px] / px * n; w = .07 * fbm(px, 261, 2, hi=50); u = xx + w; i = np.floor(u).astype(int); fu = u - i - .5; v = (yy + i) / 4 % 1 - .5; h = np.sqrt(np.clip(1 - (fu / .5) ** 2, 0, 1)) * (.25 + .75 * np.sqrt(np.clip(1 - (v / .46) ** 2, 0, 1))); f = fbm(px, 262, .5, lo=60); r = np.random.default_rng(263).random(n)[i % n]; detail("denim", .24 * h + .015 * f, 1.9 * (h - .55) + 1.4 * (r - .5) + .3 * f, tile, k=.8)


def d_leather():
    """Grain leather: small pebbles with creases between them, pores."""
    px, tile = 512, .045; (d1, d2), idx, rnd = cells(px, 34, 271, .28); p = ss(0, .42, d2 - d1); (e1, e2), _, _ = cells(px, 13, 275, .3); big = ss(0, .10, e2 - e1); f = fbm(px, 278, .6, lo=60); po, m = holes(px, 700, (.08, .17), (.05, .10), tile * 1000 / px, 279); n = fbm(px, 280, 2, hi=20)
    detail("leather", .17 * p * (.7 + .3 * rnd[idx, 0]) + .10 * big + .010 * f + .04 * n - po, 1.5 * (p - .7) + .9 * (big - .8) + .3 * f - 1.0 * m, tile)


def d_skin():
    """Skin: fine crossing lines and pores."""
    px, tile = 512, .030; (d1, d2), idx, rnd = cells(px, 40, 291, .22); p = ss(0, .35, d2 - d1); po, m = holes(px, 420, (.10, .2), (.04, .09), tile * 1000 / px, 295); f = fbm(px, 296, .8, lo=40); detail("skin", .045 * p + .006 * f - po, .5 * (p - .7) + .25 * f - .8 * m, tile)


# what each material of the models is made of. "uv" = metres per UV unit in the model (blender/env_common.py: make_mat)
def materials():
    M = {}; f = lambda names, **k: [M.__setitem__(n, dict(k)) for n in names.split()]
    f("proto_floor", set="concrete", uv=5.0, detail="grit", grid=1, tint=.74, edge=.5); f("proto_grid", set="concrete", uv=5.0, detail="grit", grid=2, tint=1.16, edge=1)
    f("proto_dark proto_trim proto_accent", set="concrete", uv=5.0, detail="grit", paint=1, edge=1); f(" ".join("stripe_%03d" % h for h in (50, 100, 150, 200, 250, 300, 400, 600, 800)), set="concrete", uv=5.0, detail="grit", paint=1, edge=1)
    f("wood_plank wood_light wood_dark wood_beam wood_old", set="wood", uv=1.0, detail="fibre", edge=1); f("wood_endgrain", set="endgrain", uv=.6, detail="fibre", edge=.6); f("bark", set="bark", uv=.5, detail="rock")
    f("proto_metal iron_dark steel steel_worn brass lead", set="metal", uv=.5, detail="steel", edge=.7); f("plaster", set="plaster", uv=2.5, detail="grit", edge=.5); f("mortar", set="concrete", uv=2.5, detail="grit", tint=1.9)
    f("stone_a stone_b stone_c", set="stone", uv=1.0, detail="rock", edge=1); f("roof_tile_a roof_tile_b roof_tile_c", set="roof", uv=1.0, detail="grit", edge=.7)
    f("burlap_plain burlap_patch", set="burlap", uv=.16); f("rope", set="burlap", uv=.08); M["burlap"] = dict(set="dummy_torso", uv=[1.44, .73]); M["shield_paint"] = dict(set="shield", uv=.5, detail="fibre"); return M


SETS = [concrete, wood, plaster, stone, roof, metal, burlap, endgrain, bark, dummy_torso, shield, macro, d_grit, d_fibre, d_rock, d_steel, d_weave, d_knit, d_denim, d_leather, d_skin]
if __name__ == "__main__":
    if os.path.exists(LIST): INFO.update(json.load(open(LIST)))
    for g in SETS:
        if len(sys.argv) > 1 and g.__name__ not in sys.argv[1:]: continue
        t = time.time(); g(); print(f"   {g.__name__} {time.time() - t:.0f} s", flush=True)
    INFO["materials"] = materials(); json.dump(INFO, open(LIST, "w"), indent=1)
