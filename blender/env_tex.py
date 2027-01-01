"""Tileable PBR texture sets generated with numpy (spectral noise => seamless).
Every set is derived from ONE height field: colour, tangent-space normal (OpenGL, +Y), ORM (R=occlusion,
G=roughness, B=metallic) and a separate height map (white = high) for parallax in the game.
Files: /home/claude/game/assets/textures/<set>_{color,normal,orm,height}.png
"""
import os, math, json
import numpy as np
from PIL import Image

TEXDIR = "/home/claude/game/assets/textures"
os.makedirs(TEXDIR, exist_ok=True)
SETS = {}      # set name -> dict(depth_m, uv_m, px, files)


def fbm(px, seed, beta=2.0, aniso=(1.0, 1.0), lo=0.0, py=None):
    """seamless spectral noise 0..1. aniso=(ax, ay): >1 stretches features along that axis."""
    py = py or px
    rng = np.random.default_rng(seed)
    fy = np.fft.fftfreq(py)[:, None] * py * aniso[1]
    fx = np.fft.fftfreq(px)[None, :] * px * aniso[0]
    f = np.sqrt(fx * fx + fy * fy)
    f[0, 0] = 1.0
    amp = 1.0 / f ** (beta / 2.0 + 0.5)
    amp[f < lo] = 0
    amp[0, 0] = 0
    ph = rng.random((py, px)) * 2 * np.pi
    a = np.real(np.fft.ifft2(amp * np.exp(1j * ph)))
    a -= a.min(); a /= a.max() + 1e-12
    return a


def blur(a, sigma):
    py, px = a.shape
    fy = np.fft.fftfreq(py)[:, None]; fx = np.fft.fftfreq(px)[None, :]
    g = np.exp(-2 * (np.pi * sigma) ** 2 * (fx * fx + fy * fy))
    return np.real(np.fft.ifft2(np.fft.fft2(a) * g))


def norm01(a):
    a = a - a.min()
    return a / (a.max() + 1e-12)


def write_set(name, height, color, rough, metal, depth_m, uv_m, nstrength=1.0, ao_strength=1.0, uv_m_y=None):
    """height 0..1 (HxW), color HxWx3 0..1 (sRGB values), rough HxW or float, metal HxW or float."""
    h = norm01(height)
    py, px = h.shape
    uv_m_y = uv_m_y or uv_m * py / px
    dx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * 0.5 * depth_m / (uv_m / px)
    dy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * 0.5 * depth_m / (uv_m_y / py)     # +row = down = -V
    nx = -dx * nstrength
    ny = dy * nstrength
    nz = np.ones_like(h)
    ln = np.sqrt(nx * nx + ny * ny + nz * nz)
    nrm = np.stack([nx / ln, ny / ln, nz / ln], -1) * 0.5 + 0.5
    cav = np.zeros_like(h)
    for s, w in ((2.0, 0.5), (6.0, 0.3), (16.0, 0.2)):
        cav += w * np.clip(blur(h, s * px / 1024.0) - h, 0, 1)
    ao = np.clip(1.0 - ao_strength * cav * 4.0, 0.25, 1.0)
    r = np.broadcast_to(np.asarray(rough, float), h.shape)
    m = np.broadcast_to(np.asarray(metal, float), h.shape)
    orm = np.stack([ao, np.clip(r, 0.04, 1), np.clip(m, 0, 1)], -1)
    files = {}
    for key, arr in (("color", color), ("normal", nrm), ("orm", orm)):
        if arr is None:
            continue
        p = f"{TEXDIR}/{name}_{key}.png"
        Image.fromarray(np.clip(arr * 255 + 0.5, 0, 255).astype(np.uint8), 'RGB').save(p, optimize=True)
        files[key] = p
    p = f"{TEXDIR}/{name}_height.png"
    Image.fromarray(np.clip(h * 255 + 0.5, 0, 255).astype(np.uint8), 'L').save(p, optimize=True)
    files["height"] = p
    SETS[name] = dict(depth_m=depth_m, uv_m=uv_m, px=(px, py), files=files, range=(float(h.min()), float(h.max())))
    return SETS[name]


def extra_color(name, color):
    p = f"{TEXDIR}/{name}_color.png"
    Image.fromarray(np.clip(color * 255 + 0.5, 0, 255).astype(np.uint8), 'RGB').save(p, optimize=True)
    return p


# ----------------------------------------------------------------------------- the sets
def gen_concrete(px=1024):
    """5 m x 5 m greybox tile: fine concrete + shallow grooves on the 1 m / 5 m grid lines."""
    n = fbm(px, 1, 2.0); fine = fbm(px, 2, 0.8, lo=40)
    pits = np.clip((fbm(px, 3, 1.0, lo=25) - 0.68) * 8, 0, 1)
    h = 0.62 + 0.22 * (n - 0.5) + 0.16 * (fine - 0.5) - 0.45 * pits
    ppm = px / 5.0
    yy, xx = np.mgrid[0:px, 0:px]
    def dist_line(c, period):
        d = np.abs(((c + period / 2) % period) - period / 2)
        return d
    d1 = np.minimum(dist_line(xx, ppm), dist_line(yy, ppm))
    d5 = np.minimum(dist_line(xx, px), dist_line(yy, px))
    thin = d1 < 2.6; bold = d5 < 6.0
    h = np.where(thin, h - 0.25, h); h = np.where(bold, h - 0.4, h)
    tick = np.zeros((px, px), bool)
    for ky in range(5):
        for kx in range(5):
            cy, cx = int((ky + 0.5) * ppm), int((kx + 0.5) * ppm)
            tick[cy - 1:cy + 1, cx - 8:cx + 8] = True; tick[cy - 8:cy + 8, cx - 1:cx + 1] = True
    chk = ((np.floor(xx / ppm) + np.floor(yy / ppm)) % 2) * 0.012
    shade = 0.94 + 0.10 * (n - 0.5) + 0.05 * (fine - 0.5) - 0.10 * pits
    rough = 0.78 + 0.15 * (fine - 0.5) + 0.1 * pits
    cols = {}
    for key, (base, cthin, cbold) in {"wall": (0.715, 0.50, 0.36), "floor": (0.635, 0.42, 0.28)}.items():
        v = (base - chk) * shade
        v = np.where(thin | tick, cthin * shade, v)
        v = np.where(bold, cbold * shade, v)
        cols[key] = np.stack([v * 0.995, v, v * 1.01], -1)
    s = write_set("proto_concrete", h, cols["wall"], rough, 0.0, 0.004, 5.0, ao_strength=0.6)
    s["files"]["color_floor"] = extra_color("proto_concrete_floor", cols["floor"])
    # plain concrete colour (no grid lines baked in the colour) is not needed: trims use a flat colour factor


def gen_wood(px=1024):
    """grain along U. neutral light wood (tinted by the material colour)."""
    warp = fbm(px, 11, 2.6, aniso=(5.0, 1.0))
    warp2 = fbm(px, 12, 2.0, aniso=(12.0, 1.0), lo=3)
    yy, xx = np.mgrid[0:px, 0:px] / px
    phase = yy * 22 + 3.2 * (warp - 0.5) + 1.2 * (warp2 - 0.5)
    knots = [(0.22, 0.31, 0.035), (0.71, 0.77, 0.028), (0.55, 0.12, 0.02)]
    kmask = np.zeros((px, px))
    for kx, ky, ks in knots:
        dxw = ((xx - kx + 0.5) % 1.0 - 0.5) * 0.45       # knots elongated along the grain
        dyw = ((yy - ky + 0.5) % 1.0 - 0.5)
        r = np.sqrt(dxw * dxw + dyw * dyw)
        phase += 3.0 * np.exp(-(r / (ks * 1.8)) ** 2)
        kmask = np.maximum(kmask, np.exp(-(r / ks) ** 2))
    ring = 0.5 + 0.5 * np.sin(2 * np.pi * phase)
    ring = ring ** 1.6
    fibre = fbm(px, 13, 0.6, aniso=(30.0, 1.0), lo=0)          # long thin fibres along U
    pores = fbm(px, 14, 0.4, aniso=(8.0, 1.0), lo=30)
    crack = np.clip((fbm(px, 15, 1.2, aniso=(40.0, 1.0)) - 0.80) * 14, 0, 1)
    h = 0.55 + 0.20 * (ring - 0.5) + 0.22 * (fibre - 0.5) + 0.12 * (pores - 0.5) - 0.55 * crack - 0.25 * kmask
    tone = fbm(px, 16, 2.4, aniso=(3.0, 1.0))
    v = 0.80 - 0.16 * (1 - ring) * 0.9 + 0.10 * (fibre - 0.5) + 0.10 * (tone - 0.5) - 0.30 * crack - 0.32 * kmask
    col = np.stack([v, v * (0.95 - 0.05 * kmask), v * (0.88 - 0.12 * kmask)], -1)
    rough = 0.72 + 0.12 * (1 - ring) + 0.1 * crack
    write_set("wood", h, col, rough, 0.0, 0.0025, 1.0, nstrength=1.3)


def gen_plaster(px=2048):
    n = fbm(px, 21, 2.4); mid = fbm(px, 22, 1.6, lo=8); fine = fbm(px, 23, 0.7, lo=60)
    trowel = fbm(px, 24, 2.0, aniso=(4.0, 1.0), lo=4)
    c1 = fbm(px, 25, 2.8); c2 = fbm(px, 26, 2.8); cm = fbm(px, 27, 2.2)
    def contour(c, w):
        gy, gx = np.gradient(c)
        g = np.sqrt(gx * gx + gy * gy) + 1e-9
        return np.clip(1 - np.abs(c - 0.5) / (g * w), 0, 1)
    crack = np.maximum(contour(c1, 1.6) * (cm > 0.55), contour(c2, 1.3) * (cm < 0.38))
    crack = np.clip(blur(crack, 0.6) * 1.6, 0, 1)
    chips = np.clip((fbm(px, 28, 1.4, lo=12) - 0.74) * 10, 0, 1)
    h = 0.62 + 0.18 * (n - 0.5) + 0.22 * (mid - 0.5) + 0.18 * (trowel - 0.5) + 0.12 * (fine - 0.5) - 0.5 * crack - 0.3 * chips
    stain = np.clip((fbm(px, 29, 2.6) - 0.45) * 2.2, 0, 1)
    damp = np.clip((fbm(px, 30, 3.0) - 0.6) * 3, 0, 1)
    v = 0.90 + 0.07 * (mid - 0.5) + 0.05 * (fine - 0.5) - 0.10 * stain - 0.45 * crack - 0.12 * chips
    col = np.stack([v, v * (0.985 - 0.03 * stain), v * (0.95 - 0.09 * stain - 0.03 * damp)], -1)
    col[..., 1] += 0.02 * damp * v
    rough = 0.88 + 0.08 * (fine - 0.5) + 0.05 * chips
    write_set("plaster", h, col, rough, 0.0, 0.005, 2.5, nstrength=1.2)


def gen_stone(px=1024):
    n = fbm(px, 31, 2.6); mid = fbm(px, 32, 1.8, lo=6); fine = fbm(px, 33, 0.8, lo=50)
    strata = fbm(px, 34, 2.2, aniso=(4.0, 1.0), lo=3)
    pits = np.clip((fbm(px, 35, 1.0, lo=20) - 0.66) * 7, 0, 1)
    fr = fbm(px, 36, 2.8)
    gy, gx = np.gradient(fr)
    fract = np.clip(1 - np.abs(fr - 0.5) / ((np.sqrt(gx * gx + gy * gy) + 1e-9) * 1.5), 0, 1) * (fbm(px, 37, 2.2) > 0.6)
    h = 0.6 + 0.3 * (n - 0.5) + 0.3 * (mid - 0.5) + 0.2 * (strata - 0.5) + 0.12 * (fine - 0.5) - 0.45 * pits - 0.4 * fract
    warm = fbm(px, 38, 2.6); lichen = np.clip((fbm(px, 39, 1.6, lo=6) - 0.7) * 6, 0, 1)
    v = 0.80 + 0.16 * (mid - 0.5) + 0.12 * (n - 0.5) + 0.08 * (fine - 0.5) - 0.2 * pits - 0.25 * fract
    col = np.stack([v * (1.0 + 0.06 * (warm - 0.5)), v, v * (1.0 - 0.08 * (warm - 0.5))], -1)
    lc = np.array([0.72, 0.76, 0.52])
    col = col * (1 - 0.55 * lichen[..., None]) + lc * (0.55 * lichen[..., None])
    rough = 0.86 + 0.1 * (fine - 0.5) + 0.08 * pits
    write_set("stone", h, col, rough, 0.0, 0.009, 1.0, nstrength=1.2)


def gen_roof(px=1024):
    """weathered clay tile surface with moss and dark run-off (terracotta baked in)."""
    n = fbm(px, 41, 2.4); mid = fbm(px, 42, 1.5, lo=8); fine = fbm(px, 43, 0.6, lo=60)
    pits = np.clip((fbm(px, 44, 1.0, lo=25) - 0.7) * 8, 0, 1)
    mossm = np.clip((fbm(px, 45, 2.2) - 0.66) * 5, 0, 1) * np.clip(0.5 + 2 * (fbm(px, 46, 1.2, lo=10) - 0.4), 0, 1)
    mossb = fbm(px, 47, 0.8, lo=30)
    h = 0.45 + 0.2 * (n - 0.5) + 0.22 * (mid - 0.5) + 0.12 * (fine - 0.5) - 0.3 * pits + mossm * (0.25 + 0.3 * mossb)
    soot = np.clip((fbm(px, 48, 2.8) - 0.5) * 2, 0, 1)
    v = 0.86 + 0.18 * (mid - 0.5) + 0.12 * (n - 0.5) + 0.08 * (fine - 0.5) - 0.15 * pits - 0.18 * soot
    clay = np.stack([v * 0.69, v * 0.345, v * 0.24], -1)
    moss = np.stack([0.22 + 0.10 * mossb, 0.31 + 0.14 * mossb, 0.11 + 0.05 * mossb], -1)
    a = (mossm * 0.9)[..., None]
    col = clay * (1 - a) + moss * a
    rough = 0.74 + 0.1 * (fine - 0.5) + 0.2 * mossm
    write_set("roof_tile", h, col, rough, 0.0, 0.004, 1.0, nstrength=1.2)


def weave_height(py, px, threads_x, threads_y, seed):
    yy, xx = np.mgrid[0:py, 0:px]
    u = xx / px * threads_x; v = yy / py * threads_y
    chk = ((np.floor(u) + np.floor(v)) % 2)
    warp = np.abs(np.sin(np.pi * u)) ** 0.7          # vertical threads profile across x
    weft = np.abs(np.sin(np.pi * v)) ** 0.7
    over = np.where(chk > 0.5, warp * (0.75 + 0.25 * np.abs(np.sin(np.pi * v))), weft * (0.75 + 0.25 * np.abs(np.sin(np.pi * u))))
    fuzz = fbm(px, seed, 0.6, lo=20, py=py)
    lump = fbm(px, seed + 1, 2.2, py=py)
    return np.clip(0.15 + 0.7 * over + 0.12 * (fuzz - 0.5) + 0.1 * (lump - 0.5), 0, 1), fuzz, lump


def gen_burlap(px=512):
    h, fuzz, lump = weave_height(px, px, 48, 48, 51)
    v = 0.62 + 0.36 * h + 0.10 * (fuzz - 0.5) + 0.08 * (lump - 0.5)
    col = np.stack([v, v * 0.96, v * 0.88], -1)
    write_set("burlap", h, col, 0.93, 0.0, 0.0015, 0.16, nstrength=1.0)


def gen_metal(px=512):
    n = fbm(px, 61, 2.4); fine = fbm(px, 62, 0.6, lo=40)
    sc = np.zeros((px, px))
    for i, (ax, ay) in enumerate(((50.0, 1.0), (1.0, 50.0), (20.0, 3.0))):
        sc = np.maximum(sc, np.clip((fbm(px, 63 + i, 0.8, aniso=(ax, ay), lo=10) - 0.72) * 9, 0, 1))
    dents = np.clip((fbm(px, 67, 2.6, lo=3) - 0.62) * 4, 0, 1)
    h = 0.7 + 0.12 * (n - 0.5) + 0.06 * (fine - 0.5) - 0.3 * sc - 0.35 * dents
    rust = np.clip((fbm(px, 68, 2.0) - 0.68) * 4, 0, 1) * 0.3
    v = 0.86 + 0.10 * (n - 0.5) + 0.06 * (fine - 0.5) + 0.10 * sc - 0.1 * dents
    col = np.stack([v * (1 - 0.15 * rust), v * (1 - 0.35 * rust), v * (1 - 0.5 * rust)], -1)
    rough = 0.42 + 0.25 * (n - 0.5) + 0.25 * rust - 0.12 * sc + 0.1 * dents
    write_set("metal", h, col, rough, 1.0 - 0.6 * rust, 0.0008, 0.5, nstrength=1.5, ao_strength=0.5)


def paint_cuts(img, h, rng, count, xr, yr, lr, cutc, frayc, wmax=2.2):
    py, px = h.shape
    yy, xx = np.mgrid[0:py, 0:px]
    for _ in range(count):
        x0 = rng.uniform(*xr); y0 = rng.uniform(*yr)
        ang = rng.uniform(-1.0, 1.0) + (math.pi / 2 if rng.random() < 0.3 else 0)
        L = rng.uniform(*lr)
        dx, dy = math.cos(ang), math.sin(ang)
        t = (xx - x0) * dx + (yy - y0) * dy
        s = np.abs(-(xx - x0) * dy + (yy - y0) * dx)
        inside = (t > 0) & (t < L)
        wdt = wmax * np.sin(np.pi * np.clip(t / L, 0, 1)) + 0.4
        cut = inside & (s < wdt)
        fray = inside & (s < wdt + 2.5) & ~cut
        img[fray] = img[fray] * 0.5 + np.array(frayc) * 0.5
        img[cut] = np.array(cutc)
        h[cut] = 0.0
        h[fray] = np.minimum(h[fray] + 0.15, 1.0)


def gen_dummy_torso():
    """1024x512, u = angle around the torso (0.5 = front), v = height. Painted target + sword cuts."""
    py, px = 512, 1024
    h, fuzz, lump = weave_height(py, px, 300, 146, 71)
    v = 0.62 + 0.36 * h + 0.10 * (fuzz - 0.5) + 0.10 * (lump - 0.5)
    base = np.array([0.72, 0.60, 0.415])
    img = v[..., None] * base[None, None, :] / 0.80
    yy, xx = np.mgrid[0:py, 0:px]
    cx, cy = 512, 205
    d = np.hypot((xx - cx) * (1.44 / px), (yy - cy) * (0.73 / py))
    wear = fbm(px, 73, 2.0, py=py); fine = fbm(px, 74, 0.5, lo=30, py=py)
    red = np.array([0.66, 0.13, 0.11]); white = np.array([0.88, 0.855, 0.80])
    paint = np.zeros((py, px))
    for r1, r0, colr in ((0.150, 0.118, red), (0.118, 0.086, white), (0.086, 0.054, red), (0.054, 0.024, white), (0.024, 0.0, red)):
        m = (d <= r1) & (d > r0)
        alpha = np.clip(0.55 + 1.3 * (wear - 0.4), 0.0, 0.95) * (0.7 + 0.3 * fine) * (0.55 + 0.45 * h)
        a = (m * alpha)
        paint = np.maximum(paint, a)
        img = img * (1 - a[..., None]) + (colr[None, None, :] * (0.8 + 0.25 * v[..., None])) * a[..., None]
    h = h * (1 - 0.35 * paint) + 0.2 * paint           # paint fills the weave a little
    paint_cuts(img, h, np.random.default_rng(9), 9, (330, 700), (90, 400), (50, 130), (0.13, 0.10, 0.07), (0.86, 0.78, 0.52))
    rough = 0.93 - 0.2 * paint
    write_set("dummy_torso", h, img, rough, 0.0, 0.002, 1.44, nstrength=1.0, uv_m_y=0.73)


def gen_shield(px=512):
    """round shield front, 0.5 m across: 6 vertical planks, painted rings, chipped paint, cuts."""
    yy, xx = np.mgrid[0:px, 0:px]
    warp = fbm(px, 81, 2.6, aniso=(1.0, 5.0))
    ring = (0.5 + 0.5 * np.sin(2 * np.pi * (xx / px * 34 + 2.5 * (warp - 0.5)))) ** 1.5
    fibre = fbm(px, 82, 0.6, aniso=(1.0, 30.0))
    plank = (xx * 6 // px)
    tone = np.array([0.95, 1.05, 0.9, 1.0, 1.08, 0.93])[plank]
    wood = (0.62 + 0.16 * (ring - 0.5) + 0.14 * (fibre - 0.5)) * tone
    img = np.stack([wood * 0.80, wood * 0.58, wood * 0.38], -1)
    h = 0.5 + 0.18 * (ring - 0.5) + 0.22 * (fibre - 0.5)
    d = np.hypot(xx - px / 2 + 0.5, yy - px / 2 + 0.5) / (px / 2)
    wear = fbm(px, 83, 1.8, lo=2)
    red = np.array([0.59, 0.12, 0.10]); white = np.array([0.87, 0.84, 0.77])
    paint = np.zeros((px, px))
    for r1, r0, c in ((1.0, 0.74, red), (0.74, 0.50, white), (0.50, 0.28, red), (0.28, 0.0, white)):
        m = (d <= r1) & (d > r0)
        alpha = np.clip(0.4 + 2.6 * (wear - 0.40), 0.0, 0.96)
        a = m * alpha
        paint = np.maximum(paint, a)
        img = img * (1 - a[..., None]) + c[None, None, :] * (0.75 + 0.3 * wood[..., None]) * a[..., None]
    h = h * (1 - 0.5 * paint) + 0.62 * paint
    seam = (xx % (px // 6) < 3)
    img[seam] *= 0.3; h[seam] = 0.0
    paint_cuts(img, h, np.random.default_rng(17), 14, (60, 450), (60, 450), (40, 150), (0.2, 0.13, 0.08), (0.72, 0.58, 0.40), wmax=1.4)
    rough = 0.8 - 0.25 * paint
    write_set("shield", h, img, rough, 0.0, 0.003, 0.5, nstrength=1.2)


GENERATORS = [gen_concrete, gen_wood, gen_plaster, gen_stone, gen_roof, gen_burlap, gen_metal, gen_dummy_torso, gen_shield]
_META = f"{TEXDIR}/_sets.json"


def generate_all(force=False):
    """generate (or load cached) all sets; returns SETS"""
    if not force and os.path.exists(_META):
        d = json.load(open(_META))
        if all(os.path.exists(p) for s in d.values() for p in s["files"].values()):
            SETS.update(d)
            return SETS
    for g in GENERATORS:
        g()
    json.dump(SETS, open(_META, "w"), indent=1)
    return SETS


if __name__ == "__main__":
    import time, sys
    t = time.time()
    if len(sys.argv) > 1:
        generate_all()
        for g in GENERATORS:
            if g.__name__[4:] in sys.argv[1:]:
                g()
        json.dump(SETS, open(_META, "w"), indent=1)
    else:
        generate_all(force=True)
    for k, s in SETS.items():
        print(k, s["px"], s["depth_m"], s["uv_m"], {a: os.path.getsize(b) // 1024 for a, b in s["files"].items()}, "height range", s["range"])
    print("sec", time.time() - t)
