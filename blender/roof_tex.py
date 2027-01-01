"""Tiling PBR sets for the roof props (numpy, seamless, 2048 px). Files: assets/textures/roof/<set>_{color,normal,orm,height}
Heights are in millimetres, normals are computed from the real slope. python3 roof_tex.py [set ...]"""
import os, sys, json, math, time
import numpy as np, cv2
from scipy import fft as sf
from scipy.spatial import cKDTree
OUT = "/home/claude/game/assets/textures/roof"; os.makedirs(OUT, exist_ok=True)
META = OUT + "/sets.json"
N = 2048

def fb(seed, beta=2.0, lo=0, hi=1e9, ax=1.0, ay=1.0, px=N, py=None):
    """seamless noise, mean 0, std 1. lo/hi = cycles per tile; ax/ay > 1 stretch along u / v"""
    py = py or px; r = np.random.default_rng(seed)
    fy = (np.fft.fftfreq(py) * py * ay)[:, None].astype(np.float32); fx = (np.fft.rfftfreq(px) * px * ax)[None].astype(np.float32)
    f = np.sqrt(fx * fx + fy * fy); f[0, 0] = 1
    A = f ** (-(beta / 2 + .5)); A *= np.clip((f - lo) / (lo * .3 + 1e-3), 0, 1) if lo else 1
    A *= np.exp(-(f / hi) ** 2); A[0, 0] = 0
    a = sf.irfft2((A * np.exp(2j * np.pi * r.random(A.shape))).astype(np.complex64), s=(py, px)); return (a / (a.std() + 1e-12)).astype(np.float32)
def bl(a, s, sy=None):
    p = 64 if s < 20 else 200; return cv2.GaussianBlur(np.pad(a, p, mode='wrap'), (0, 0), s, sigmaY=sy or s)[p:-p, p:-p]
def st(x, a, b): t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)
def mixc(c, d, m): return c + (np.asarray(d, np.float32) - c) * m[..., None]
def drip(src, length_px, w=1.0):
    """run-off: every source pixel leaves a tail downwards (v down), periodic"""
    py, px = src.shape; k = np.zeros(py, np.float32); n = min(py - 1, int(length_px * 4)); k[:n] = np.exp(-np.arange(n) / length_px)
    s = bl(src, w) if w else src
    return sf.irfft(sf.rfft(s, axis=0) * sf.rfft(k)[:, None], n=py, axis=0).astype(np.float32)
HALF = {"rt_art": 4, "rt_soil": 2, "rt_tarp": 2, "rt_insul": 2, "rt_sack": 2, "rt_plastic": 2, "rt_street": 2}   # normal + orm of calm or small surfaces at lower size
HGT = "/home/claude/game/blender/out_roof/height"; os.makedirs(HGT, exist_ok=True)              # heights are only sources, they do not belong into the game
def save(name, col, h_mm, rough, metal, uv_m, ao=None, alpha=None, uv_y=None, nmul=1.0):
    py, px = h_mm.shape; mx = uv_m * 1000 / px; my = (uv_y or uv_m) * 1000 / py
    dx = (np.roll(h_mm, -1, 1) - np.roll(h_mm, 1, 1)) / (2 * mx) * nmul; dy = (np.roll(h_mm, -1, 0) - np.roll(h_mm, 1, 0)) / (2 * my) * nmul
    n = np.stack([-dx, dy, np.ones_like(dx)], -1); n /= np.linalg.norm(n, axis=-1, keepdims=True)
    if ao is None:
        ao = 1 - np.clip(sum((bl(h_mm, s) - h_mm) * w / (s * mx) for s, w in ((3, .9), (10, .8), (30, .6))), 0, .75)
    o = np.stack([ao, np.clip(np.broadcast_to(rough, h_mm.shape), .05, 1), np.clip(np.broadcast_to(metal, h_mm.shape), 0, 1)], -1)
    w = lambda k, a, e, f=(): cv2.imwrite(f"{OUT}/{name}_{k}.{e}", (np.clip(a, 0, 1) * 255 + .5).astype(np.uint8)[..., ::-1] if k == "color" or name not in HALF else cv2.resize((np.clip(a, 0, 1) * 255 + .5).astype(np.uint8)[..., ::-1], (px // HALF[name], py // HALF[name]), interpolation=cv2.INTER_AREA), f)
    if alpha is not None:
        c = (np.clip(np.concatenate([col[..., ::-1], alpha[..., None]], -1), 0, 1) * 255 + .5).astype(np.uint8); cv2.imwrite(f"{OUT}/{name}_color.png", c); ce = "png"
    else: w("color", col, "jpg", [cv2.IMWRITE_JPEG_QUALITY, 94]); ce = "jpg"
    w("normal", n * .5 + .5, "png"); w("orm", o, "jpg", [cv2.IMWRITE_JPEG_QUALITY, 92])
    a, b = float(h_mm.min()), float(h_mm.max()); cv2.imwrite(f"{HGT}/{name}_height.png", ((h_mm - a) / (b - a + 1e-9) * 255).astype(np.uint8))
    m = json.load(open(META)) if os.path.exists(META) else {}
    m[name] = dict(color=f"{name}_color.{ce}", normal=f"{name}_normal.png", orm=f"{name}_orm.jpg", uv_m=uv_m, uv_y=uv_y or uv_m); json.dump(m, open(META, "w"), indent=1)
def rgb(*c): return np.array(c, np.float32) / 255
def full(c, px=N, py=None): return np.broadcast_to(np.asarray(c, np.float32), (py or px, px, 3)).copy()
def voro(n, seed, px=N, py=None):
    py = py or px; r = np.random.default_rng(seed); p = r.random((n, 2)) * (px, py)
    t = cKDTree(p, boxsize=(px, py)); q = np.stack(np.meshgrid(np.arange(px) + .5, np.arange(py) + .5), -1).reshape(-1, 2)
    d, i = t.query(q, k=2); return i[:, 0].reshape(py, px), (d[:, 1] - d[:, 0]).reshape(py, px).astype(np.float32), r.random((n, 3)).astype(np.float32)

def galv():
    i, e, r = voro(9000, 3); sp = r[i]
    big = fb(1, 3, hi=14); mid = fb(2, 2, lo=6, hi=90); fine = fb(3, .6, lo=200)
    scr = np.clip(st(fb(4, .6, ax=30, lo=40), 2.3, 3.4) + st(fb(5, .6, ax=1.4, ay=22, lo=40), 2.5, 3.6), 0, 1)
    streak = fb(6, 1.5, ay=26, lo=3); dust = st(fb(7, 2.4) + .35 * mid, -.3, 2.2)
    ox = st(fb(8, 2.2, lo=3) + .35 * fb(9, 1.2, lo=30), 1.6, 2.6)
    v = .66 + .05 * (sp[..., 0] - .5) * (1 - ox) + .018 * big + .012 * mid
    c = v[..., None] * rgb(246, 250, 255)
    c = mixc(c, rgb(118, 116, 110), .30 * st(streak, .2, 2.4)); c = mixc(c, rgb(166, 162, 152), .16 * dust); c = mixc(c, rgb(198, 201, 201), .30 * ox)
    c = c * (1 + .10 * scr)[..., None]
    h = 1.3 * big + .10 * mid + .012 * sp[..., 1] + .004 * fine - .05 * scr + .03 * ox
    ro = .36 + .10 * (sp[..., 2] - .5) + .025 * mid + .07 * dust + .10 * ox + .05 * st(streak, .2, 2.4) - .06 * scr + .06
    save("rt_galv", c, h, ro, np.full_like(big, .62) - .10 * ox - .05 * dust, 2.0)

def paint():
    big = fb(11, 3, hi=10); mid = fb(12, 2, lo=8, hi=160); peel = fb(13, 1.0, lo=150, hi=420)
    a = fb(14, 1.7, lo=5, hi=420); ch = st(a, 2.2, 2.3) * st(fb(15, 2.2, lo=2, hi=12), .2, .9); ch = np.where(bl(ch, 2.2) > .32, 1.0, 0.0).astype(np.float32)
    chs = bl(ch, .9); halo = bl(ch, 9); rn = fb(16, 1.4, lo=30); rust = bl(ch, 1.0) * st(rn, -1.2, .6)
    run = np.clip(drip(ch * st(fb(18, 1.5, lo=8), .2, 1.2), 190, 1.2) * .11, 0, 1) * (1 - ch)
    streak = fb(17, 1.5, ay=30, lo=3); grime = st(fb(19, 2.4) + .4 * mid, .2, 2.4); scr = st(fb(20, .6, ax=26, lo=30), 2.6, 3.5)
    c = full((.84, .84, .825)) * (1 + .018 * big + .012 * mid)[..., None]
    c = mixc(c, rgb(140, 133, 118), .34 * st(streak, .3, 2.6)); c = mixc(c, rgb(160, 153, 136), .18 * grime)
    c = mixc(c, rgb(146, 92, 52), np.clip(.9 * run + .30 * np.clip(halo * 2, 0, 1) * (1 - ch), 0, .8)); c = mixc(c, rgb(226, 226, 222), .35 * scr)
    rc = mixc(full(rgb(96, 56, 34)), rgb(152, 92, 48), st(rn, -.8, 1.4)); c = c * (1 - chs[..., None]) + rc * chs[..., None]
    h = .5 * big + .05 * mid + .010 * peel - .30 * chs + .09 * chs * rn - .04 * scr
    save("rt_paint", c, h, (.46 + .02 * mid + .07 * grime) + .14 * st(streak, .3, 2.6) + .42 * rust + .2 * run, .12 * ch, 2.0)

def rusty():
    big = fb(21, 2.6, hi=16); mid = fb(22, 1.8, lo=6); fine = fb(23, .9, lo=90); m = st(big + .6 * mid, 1.05, 1.32)
    edge = np.clip(1 - np.abs(bl(m, 2) * 2 - 1), 0, 1); streak = fb(24, 1.5, ay=20, lo=4)
    c = full(rgb(88, 92, 94)) * (1 + .03 * mid)[..., None]; c = mixc(c, rgb(66, 62, 56), .4 * st(streak, 0, 2.4)); c = mixc(c, rgb(128, 86, 56), .35 * st(-streak, .6, 2.4))
    r = mixc(full(rgb(84, 54, 40)), rgb(122, 80, 54), st(mid, -1, 1.6)); r = mixc(r, rgb(66, 44, 36), .7 * st(-mid, .5, 2))
    mm = bl(m, .9); c = c * (1 - mm[..., None]) + r * mm[..., None]; c = mixc(c, rgb(150, 148, 140), .22 * edge * (1 - m))
    save("rt_rusty", c, .35 * big - .28 * mm + mm * (.14 * mid + .05 * fine) + .05 * edge, .48 + .38 * mm + .05 * mid * mm, .15 * (1 - mm), 2.0)

def wood():
    """8 weathered boards (rows), grain along u. 2 m x 1 m"""
    H = np.zeros((N, N), np.float32); C = np.zeros((N, N, 3), np.float32); Rg = np.zeros((N, N), np.float32); b = N // 8
    for k in range(8):
        r = np.random.default_rng(300 + k); y, x = np.mgrid[0:b, 0:N].astype(np.float32); v = y / b
        w1 = fb(310 + k, 2.6, ax=7, px=N, py=b); w2 = fb(330 + k, 1.6, ax=26, lo=3, px=N, py=b); fib = fb(350 + k, .5, ax=46, lo=20, px=N, py=b)
        s = v * r.uniform(5, 9) + r.uniform(-3, 3) * (v - .5) ** 2 * 2 + .55 * w1 + .10 * w2 + r.random() * 9; kn = np.zeros_like(v)
        for _ in range(r.integers(1, 4)):
            kx, ky, ks = r.random() * N, r.uniform(.2, .8) * b, r.uniform(13, 26); dx = ((x - kx + N / 2) % N - N / 2) * .62; d = np.hypot(dx, y - ky) / ks
            s += 2.6 * np.exp(-d * .55) * np.sign(y - ky + .1) * np.minimum(1, np.abs(y - ky) / 14); kn = np.maximum(kn, 1 - st(d, .75, 1.05)); s = np.where(d < 1, d * 3.2, s)
        ring = (s % 1); late = st(ring, .55, .93) * (1 - st(ring, .95, 1.0)); cr = np.zeros_like(v)
        for _ in range(r.integers(4, 9)):
            x0, L, y0, wd = r.random() * N, r.uniform(120, 620), r.uniform(.08, .92) * b, r.uniform(1.0, 2.8); t = ((x - x0) % N) / L
            yc = y0 + 5 * np.interp(t, np.linspace(0, 1, 9), r.normal(size=9).cumsum() * .5); cr = np.maximum(cr, np.clip(1.4 - np.abs(y - yc) / (wd * np.sin(np.pi * np.clip(t, 0, 1)) + .01), 0, 1) * (t < 1))
        tone = r.uniform(.88, 1.1); grey = np.clip(r.uniform(.45, .8) + .12 * w1, 0, 1)
        base = rgb(176, 132, 88) * (1 - grey[..., None]) + rgb(164, 156, 144) * grey[..., None]
        c = base * tone * (1 + .05 * fib - .20 * late + .05 * w2)[..., None]; c = mixc(c, rgb(84, 56, 38), .62 * kn); c = mixc(c, rgb(36, 29, 24), .85 * cr)
        edge = np.minimum(y, b - 1 - y); c *= (.45 + .55 * st(edge, 0, 7))[..., None]
        sl = slice(k * b, k * b + b); C[sl] = c; Rg[sl] = .74 + .05 * (1 - late) + .08 * grey - .1 * kn
        H[sl] = .36 * late + .16 * fib + .10 * w2 - 3.0 * cr + .5 * kn - 2.5 * (1 - st(edge, 0, 7)) + .5 * w1
    C = mixc(C, rgb(92, 84, 72), .35 * st(fb(390, 2.2, ax=2), .8, 2.4))
    save("rt_wood", C, H, Rg, 0, 2.0, uv_y=1.0)

def brick():
    bw, bh, j = N // 8, N / 24, 12.0; y, x = np.mgrid[0:N, 0:N].astype(np.float32); wx = 2.2 * fb(41, 1.6, lo=8, hi=120); wy = 1.8 * fb(42, 1.6, lo=8, hi=120)
    row = np.floor(((y + wy) % N) / bh).astype(int) % 24; xs = (x + wx + (row % 2) * bw / 2) % N; col = np.floor(xs / bw).astype(int) % 8
    R = np.random.default_rng(43).random((24, 8, 5)).astype(np.float32); q = R[row, col]
    u = xs % bw - bw / 2; vv = ((y + wy) % bh) - bh / 2; a = (q[..., 3] - .5) * .018; u2 = u + a * vv; v2 = vv - a * u
    big = fb(44, 2.4); mid = fb(45, 1.7, lo=12); fine = fb(46, .8, lo=120); ch = fb(47, 1.6, lo=14, hi=200)
    dx = bw / 2 - j / 2 - np.abs(u2); dy = bh / 2 - j / 2 - np.abs(v2); rc = 7.0
    d = np.where((dx < rc) & (dy < rc), rc - np.hypot(rc - np.minimum(dx, rc), rc - np.minimum(dy, rc)), np.minimum(dx, dy)) - 2.6 * np.clip(ch - .6, 0, 3)
    m = st(d, -1, 2.5); dome = st(d, 0, 14)
    pal = np.stack([rgb(150, 74, 54), rgb(128, 60, 46), rgb(166, 92, 66), rgb(112, 58, 48), rgb(140, 84, 66), rgb(92, 54, 48)]); pal = pal * .82 + pal.mean(1, keepdims=True) * .18; c = pal[np.minimum((q[..., 0] * 6).astype(int), 5)] * (.86 + .28 * q[..., 1:2])
    c = c * (1 + .07 * mid + .02 * fine)[..., None]; fl = st(fb(48, 1.5, lo=25), 1.5, 2.4); c = mixc(c, rgb(70, 48, 44), .5 * fl)
    mo = full(rgb(164, 156, 142)) * (1 + .05 * mid + .04 * fine)[..., None]; c = mo * (1 - m[..., None]) + c * m[..., None]
    soot = st(big + .3 * mid, .1, 2.3); c = mixc(c, rgb(52, 46, 42), .48 * soot); eff = st(fb(49, 2, lo=3, ay=.5) + .4 * mid, 1.3, 2.6); c = mixc(c, rgb(206, 200, 190), .42 * eff)
    h = m * (4.6 + 1.3 * dome + (q[..., 4] - .5) * 2.2 + .30 * mid + .12 * fine - .7 * fl) + (1 - m) * (.35 * mid + .25 * fine)
    save("rt_brick", c, h, .88 + .03 * mid, 0, 2.0)

def concrete():
    big = fb(51, 2.8, hi=20); mid = fb(52, 1.9, lo=8, hi=260); fine = fb(53, .7, lo=160)
    ho = st(fb(55, 1.2, lo=28, hi=90), 2.35, 2.7); streak = fb(56, 1.6, ay=18, lo=3); st2 = st(fb(57, 2.4) + .3 * mid, .1, 2.2)
    c = full(rgb(158, 155, 148)) * (1 + .030 * big + .030 * mid + .012 * fine)[..., None]; c = mixc(c, rgb(104, 98, 88), .38 * st2); c = mixc(c, rgb(92, 88, 80), .30 * st(streak, .5, 2.6)); c = mixc(c, rgb(112, 108, 102), .45 * ho)
    li = st(fb(58, 1.5, lo=9, hi=200), 2.0, 2.5); c = mixc(c, rgb(150, 152, 112), .35 * li)
    save("rt_concrete", c, .5 * big + .28 * mid + .07 * fine - 1.3 * ho, .86 - .03 * mid, 0, 2.0)

def sack():
    """woven sack cloth, 1 m"""
    y, x = np.mgrid[0:N, 0:N].astype(np.float32); T = 256; wx = .9 * fb(61, 1.8, lo=6, hi=90); wy = .9 * fb(62, 1.8, lo=6, hi=90); u = (x + wx) / N * T; v = (y + wy) / N * T
    chk = (np.floor(u) + np.floor(v)) % 2; a = np.abs(np.sin(np.pi * u)); b = np.abs(np.sin(np.pi * v)); wv = np.where(chk > .5, a ** .8 * (.7 + .3 * b), b ** .8 * (.7 + .3 * a))
    tv = fb(63, 1, ay=60, lo=20) * (chk > .5) + fb(64, 1, ax=60, lo=20) * (chk < .5); fold = -np.abs(fb(65, 2.2, lo=3, hi=40)); fold2 = -np.abs(fb(66, 2.2, lo=4, hi=50, ay=2.5)); big = fb(67, 2.4)
    c = full(rgb(176, 158, 122)) * (.70 + .32 * wv + .05 * tv + .03 * big)[..., None]; c = mixc(c, rgb(98, 82, 60), .48 * st(big + .5 * fb(68, 1.6, lo=8), .1, 2))
    c = c * (1 + .07 * (fold + .8))[..., None]; save("rt_sack", c, .55 * wv + .05 * tv + 2.2 * fold + 1.8 * fold2, .92, 0, 1.0)

def solar():
    """one module 1.05 x 1.75 m, 6 x 10 mono cells, unique 0..1"""
    px, py = 1024, 2048; W, L = 1050., 1750.; y, x = np.mgrid[0:py, 0:px].astype(np.float32); X = (x + .5) * W / px; Y = (y + .5) * L / py
    fr = np.minimum(np.minimum(X, W - X), np.minimum(Y, L - Y)); cw = 162.; gx = (X - (W - 6 * cw) / 2); gy = (Y - (L - 10 * cw) / 2); ins = (gx > 0) & (gx < 6 * cw) & (gy > 0) & (gy < 10 * cw)
    cx = gx % cw - cw / 2; cy = gy % cw - cw / 2; ix = np.clip(gx // cw, 0, 5).astype(int); iy = np.clip(gy // cw, 0, 9).astype(int); cut = np.abs(cx) + np.abs(cy)
    cell = ins & (np.maximum(np.abs(cx), np.abs(cy)) < 79) & (cut < 146); r = np.random.default_rng(71).random((10, 6)).astype(np.float32)
    bus = cell & (np.abs((cx + 79) % 31.6 - 15.8) < 1.1); fing = .5 + .5 * np.cos(2 * np.pi * cy / 4.0)
    c = full(rgb(196, 200, 204), px, py); cc = rgb(34, 44, 76) * ((.85 + .35 * r[iy, ix]) * (1 + .12 * fing))[..., None]; c[cell] = cc[cell]; c[bus] = rgb(168, 172, 178)
    frame = fr < 30; c[frame] = rgb(168, 170, 172); seam = (np.abs(fr - 30) < 1.6); c[seam] = rgb(40, 40, 42)
    big = fb(72, 2.4, px=px, py=py); mid = fb(73, 1.7, lo=6, px=px, py=py); run = fb(74, 1.6, ay=14, lo=5, px=px, py=py)
    du = np.clip(np.clip(.20 + .10 * big + .07 * mid + .10 * st(run, .2, 2), 0, .6) + .45 * np.exp(-np.clip(fr - 30, 0, None) / 28) * (Y > L / 2) * (~frame), 0, .62)
    c = mixc(c, rgb(168, 158, 138), du * .55); h = bl(np.where(frame, 8 + .05 * mid, 0).astype(np.float32), 1.2)
    save("rt_solar", c, h, np.where(frame, .42, .10 + .5 * du), np.where(frame, .9, 0.0), 1.05, uv_y=1.75, ao=np.where(seam, .5, 1.0))

def soil():
    i, e, r = voro(5200, 81); i2, e2, r2 = voro(40000, 82); mid = fb(84, 1.6, lo=10); s1 = r[i]; g = st(e, 1, 9); g2 = st(e2, .5, 4)
    h = g * (3 + 7 * s1[..., 0]) + g2 * (1 + 2 * r2[i2][..., 0]) + 1.5 * mid; c = full(rgb(112, 90, 70)) * (.66 + .5 * s1[..., 1:2]) * (.72 + .30 * g[..., None]) * (1 + .07 * mid)[..., None]
    bark = (s1[..., 2] > .72); c[bark] = (c * 1.1 + rgb(40, 24, 14))[bark]; save("rt_soil", c, h, .95, 0, 1.0)

def plastic():
    """neutral plastic / rubber / cable sheath, tinted by the material colour"""
    mid = fb(91, 1.8, lo=5); fine = fb(92, .8, lo=160); d = st(fb(93, 2.2) + .4 * mid, -.2, 2.2); scr = st(fb(94, .7, ax=20, lo=30), 2.5, 3.4)
    c = full(rgb(200, 200, 200)) * (1 + .03 * mid)[..., None]; c = mixc(c, rgb(176, 166, 148), .42 * d); c = mixc(c, rgb(235, 235, 235), .3 * scr); save("rt_plastic", c, .035 * mid + .006 * fine - .03 * scr, .60 + .08 * d + .03 * mid, 0, 1.0)

def insul():
    """aluminium jacket of insulated pipes, crimped joints every 0.5 m; u along the pipe, v round it"""
    y, x = np.mgrid[0:N, 0:N].astype(np.float32); p = N / 4; s = np.abs((x % p) - p / 2); joint = np.exp(-((s - 9) / 3.2) ** 2) + .6 * np.exp(-(s / 4.5) ** 2); cr = fb(101, 2.0, lo=4, hi=120); cr2 = -np.abs(fb(102, 2, lo=6, hi=70)); d = st(fb(103, 2.3) + .3 * cr, 0, 2.3)
    c = full(rgb(192, 194, 196)) * (1 + .03 * cr)[..., None]; c = mixc(c, rgb(140, 132, 118), .40 * d); c = mixc(c, rgb(84, 80, 74), .5 * np.exp(-((s - 3) / 3) ** 2))
    save("rt_insul", c, 1.6 * joint + .55 * cr + .8 * cr2, .34 + .30 * d + .04 * cr, 1 - .4 * d, 2.0)

ALL = dict(galv=galv, paint=paint, rusty=rusty, wood=wood, brick=brick, concrete=concrete, sack=sack, solar=solar, soil=soil, plastic=plastic, insul=insul)
if __name__ == "__main__":
    cv2.setNumThreads(1)
    for k in sys.argv[1:] or ALL:
        t = time.time(); ALL[k](); print(k, round(time.time() - t, 1), "s", flush=True)
