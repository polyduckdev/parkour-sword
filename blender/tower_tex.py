"""Surface textures of the skyscraper level's architecture, made with the height-field kit of surface_tex.py.
Every set is a seamless tile of real size: assets/textures/world/tw_<name>_{color,normal,orm}.png + _height.png.
Tile sizes and the material list go to assets/textures/surfaces_tower.json; wall art and stains to assets/textures/decals.

python3 blender/tower_tex.py [names...]
"""
import json, math, os, sys, time
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import surface_tex as S
from surface_tex import fbm, blur, ss, lerp, cells, holes, cracks, save, rgb
from PIL import Image, ImageDraw, ImageFilter
LIST = os.path.join(S.ROOT, "assets", "textures", "surfaces_tower.json")


def grid(px, nx, ny, shift=0.0):
    """Rows of slabs: distance to the slab edge in px (x, y), slab id, position inside the slab."""
    yy, xx = np.mgrid[0:px, 0:px].astype(np.float32); w, h = px / nx, px / ny; r = np.floor(yy / h).astype(int); x = xx / w + (r % 2) * shift; c = np.floor(x).astype(int) % nx; fx = (x % 1) * w; fy = yy - r * h
    return np.minimum(fx, w - fx), np.minimum(fy, h - fy), r * nx + c, fx / w, fy / h


def rnd(n, k, seed): return np.random.default_rng(seed).random((n, k)).astype(np.float32)


def gravel():
    """Washed round gravel 16-32 mm, two layers, grey with a few warm and dark stones."""
    px, tile = 2048, 1.6; out = None
    for n, seed, z in ((46, 301, 0.0), (52, 311, -9.0)):
        (d1, d2), idx, r = cells(px, n, seed, 0); rad = .44 + .20 * r[idx, 0]; e = np.clip(d2 - d1, 0, 1); dome = np.sqrt(np.clip(1 - (d1 / rad) ** 2, 0, 1)) * ss(0, .22, e); hh = np.where(dome > .02, z + 15 * dome * (.65 + .5 * r[idx, 1]), z - 10)
        v = .40 + .26 * r[idx, 2]; col = v[..., None] * (rgb(1, .975, .94) + (r[idx, 3][..., None] - .5) * rgb(.16, 0, -.18)); col = np.where((r[idx, 3] > .93)[..., None], col * rgb(.52, .53, .56), col); col = np.where((r[idx, 2] > .95)[..., None], rgb(.80, .79, .76), col)
        if out is None: out = (hh, col, dome)
        else: m = hh > out[0]; out = (np.where(m, hh, out[0]), np.where(m[..., None], col, out[1]), np.where(m, dome, out[2]))
    h, col, dome = out; g = fbm(px, 303, .7, lo=90); m = fbm(px, 304, 1.6, lo=20, hi=300); h = blur(h + .30 * m + .10 * g, .8); dust = np.clip((blur(h, 14) - h) / 9, 0, 1)
    col = col * (1 + .05 * m + .035 * g)[..., None]; col = col * (1 - .62 * dust[..., None] * rgb(.9, 1, 1.08)); col *= 1 + .05 * fbm(px, 305, 2.4, hi=6)[..., None]; save("tw_gravel", h, col, .84 - .10 * dome + .03 * g, tile=tile, hpx=2048, ao=.9)


def bitumen():
    """Slate-granule bitumen sheets, 1 m wide with lapped seams, squeezed-out bitumen, wrinkles, dry puddle rings."""
    px, tile = 2048, 2.0; mm = tile * 1000 / px; yy, xx = np.mgrid[0:px, 0:px].astype(np.float32); gr = fbm(px, 321, .25, lo=330); (d1, d2), idx, r = cells(px, 420, 322, .1); chip = r[idx, 0] * np.sqrt(np.clip(1 - (d1 * 1.1) ** 2, 0, 1)); slow = fbm(px, 323, 2.6, hi=10); mid = fbm(px, 324, 2.0, lo=6, hi=60)
    wob = 2.2 * fbm(px, 325, 2.0, aniso=(1, 8), hi=90)[0:1]; seam = np.full((px, px), 1e9, np.float32); lap = np.zeros((px, px), np.float32)
    for k in range(2): d = yy - k * px / 2 - px * .11 - wob - 2 * fbm(px, 326 + k, 1.8, lo=3, hi=60)[3:4]; seam = np.where(np.abs(d) < np.abs(seam), d, seam); lap = np.maximum(lap, ss(0, 3, d) * (1 - ss(75, 110, d)))
    for k, x0 in enumerate((.30, .82)): d = xx - x0 * px - 2 * fbm(px, 330 + k, 1.8, lo=3, hi=60)[:, 5:6]; lane = (((yy - px * .11) % px) // (px / 2)).astype(int) == k; seam = np.where(lane & (np.abs(d) < np.abs(seam)), d, seam); lap = np.maximum(lap, lane * ss(0, 3, d) * (1 - ss(75, 110, d)))
    bead = np.exp(-((seam + 5) / (4.5 + 2.2 * np.clip(mid, -1, 1.5))) ** 2); wr = ss(1.0, 2.6, fbm(px, 333, 2.2, aniso=(1, 4), lo=3, hi=40)); h = .9 * slow + .30 * mid + 1.1 * chip + .22 * gr + 2.6 * lap + 2.2 * bead + 1.5 * wr; bald = ss(1.5, 2.3, fbm(px, 334, 2.0, lo=3, hi=200)); h -= .8 * bald * chip
    v = .285 + .045 * (r[idx, 1] - .5) * 2 + .014 * gr + .012 * slow; col = v[..., None] * rgb(.96, 1.0, 1.03); col = np.where((r[idx, 2] > .94)[..., None], col * 1.35, col); pud = fbm(px, 335, 3.0, hi=6); ring = np.exp(-((pud - .75) / .09) ** 2) + .7 * np.exp(-((pud - .95) / .05) ** 2); silt = ss(.75, 1.5, pud)
    col = lerp(col, rgb(.40, .385, .355), .10 * silt[..., None]); col = lerp(col, rgb(.47, .455, .42), .09 * ring[..., None] * (1 - .3 * np.clip(mid, -1, 1)[..., None] ** 2)); col = lerp(col, rgb(.085, .085, .09), .85 * np.maximum(bead * ss(-.3, .8, mid + .6), .16 * bald)[..., None]); col *= 1 - .30 * np.exp(-((seam - 1) / 3.5) ** 2)[..., None]
    moss = ss(1.6, 2.4, fbm(px, 336, 1.7, lo=8, hi=300) + .8 * np.exp(-((seam - 6) / 14) ** 2)); col = lerp(col, rgb(.20, .23, .12), .30 * moss[..., None]); h += .5 * moss; save("tw_bitumen", h, col, .90 - .34 * bead * ss(0, .8, mid + .6) - .08 * silt + .03 * gr, tile=tile, hpx=1024, ao=1.1)


def panel():
    """Fair-faced concrete, 2.5 x 1.25 m formwork boards: joint fins, plugged tie holes, a few shallow air holes (many dark ones read as noise), cement bleeding, run-off."""
    px, tile = 2048, 2.5; mm = tile * 1000 / px; dx, dy, idx, u, v = grid(px, 1, 2); r = rnd(2, 4, 381); yy, xx = np.mgrid[0:px, 0:px].astype(np.float32); e = np.minimum(dx, dy) * mm; slow = fbm(px, 382, 2.6, hi=14); mid = fbm(px, 383, 1.9, lo=10, hi=160); sand = fbm(px, 384, .3, lo=260); cloud = fbm(px, 385, 2.2, lo=2, hi=40)
    air, airm = holes(px, 420, (1.0, 5.0), (.4, 1.8), mm, 386, density=np.clip(.35 + .4 * fbm(px, 387, 2.2, hi=10), .02, 1), power=3.4); hc, hm, hw = cracks(px, 2, .3, 1.5, mm, 388, length=(.08, .2), wander=.1); h = .35 * slow + .14 * mid + .05 * sand + 1.2 * (r[idx, 0] - .5) - air - hc; h -= 4.5 * (1 - ss(1.2, 3.6, e)); tie = np.zeros_like(h)
    for cy in (.125, .375, .625, .875):
        for cx in (.16, .84): d = np.hypot(xx - cx * px, yy - cy * px) * mm; tie = np.maximum(tie, 1 - ss(11, 13, d)); h = np.where(d < 13, np.minimum(h, -3.2 + .25 * np.maximum(d - 9, 0)), h)
    col = (.60 + .026 * cloud + .016 * slow + .012 * mid + .010 * sand + .035 * (r[idx, 1] - .5))[..., None] * rgb(1, .993, .975); col *= 1 - .32 * (1 - ss(1, 6, e))[..., None]; col *= 1 - .05 * (np.exp(-((e - 9) / 9) ** 2) * (1 + .5 * mid))[..., None]; run = ss(.4, 2.3, fbm(px, 389, 1.7, lo=14, aniso=(1, 8)) + .4 * slow); col *= 1 - .09 * run[..., None] * rgb(.92, 1, 1.06)
    lime = ss(1.2, 2.5, fbm(px, 390, 1.9, lo=5, aniso=(1, 3), hi=120)); col = lerp(col, rgb(.76, .76, .74), .26 * lime[..., None]); col *= 1 - np.maximum.reduce([.16 * ss(.05, .9, airm) * np.clip(air / 1.5, .25, 1), .45 * np.clip(hm * 1.4, 0, 1), .22 * tie])[..., None]; save("tw_panel", h, col, .74 + .03 * sand + .05 * run - .025 * cloud, tile=tile, hpx=2048)


def paver():
    """Concrete terrace slabs 50 x 50 cm on open joints."""
    px, tile = 2048, 2.0; mm = tile * 1000 / px; dx, dy, idx, u, v = grid(px, 4, 4); r = rnd(16, 6, 401); e = np.minimum(dx, dy) * mm + .5 * fbm(px, 402, 1.6, lo=20, hi=400); e = e - 9 * ss(1.9, 2.5, fbm(px, 403, 1.8, lo=12, hi=200)) * ss(22, 3, e); face = ss(2.2, 4.4, e); sand = fbm(px, 404, .25, lo=300); grit = fbm(px, 405, .8, lo=110); mid = fbm(px, 406, 2.0, lo=5, hi=80)
    (d1, d2), ix, rn = cells(px, 300, 407, .1); ag = np.sqrt(np.clip(1 - (d1 * 1.2) ** 2, 0, 1)) * rn[ix, 0]; pits, pm = holes(px, 1800, (.6, 3.0), (.5, 2.0), mm, 408, power=3); tilt = (r[idx, 0] - .5) * 3 + (r[idx, 1] - .5) * 2.2 * (u - .5) * 2 + (r[idx, 2] - .5) * 2.2 * (v - .5) * 2; h = lerp(-11 + 1.3 * grit + 1.2 * mid, tilt + .5 * ag + .16 * grit + .06 * sand + .25 * mid - 1.5 * (1 - ss(3, 8, e)) - pits, face)
    col = (.56 + .075 * (r[idx, 3] - .5) * 2 + .022 * mid + .016 * sand + .018 * grit)[..., None] * (rgb(1, .982, .95) + (r[idx, 4][..., None] - .5) * rgb(.03, 0, -.04)); col = lerp(col, (.42 + .34 * rn[ix, 1])[..., None] * rgb(1, .97, .92), .30 * (ag > .25)[..., None]); st = ss(.5, 2.2, fbm(px, 409, 2.3, hi=30)); col *= 1 - .17 * st[..., None]; col *= 1 - .17 * np.exp(-(e / 26) ** 2)[..., None]; col *= 1 - .4 * ss(.1, .9, pm)[..., None]
    jm = ss(-.2, 1.2, fbm(px, 410, 1.9, lo=3, hi=120)); joint = lerp(rgb(.15, .145, .13), rgb(.17, .20, .09), jm[..., None]) * (1 + .12 * grit[..., None]); col = lerp(joint, col, face[..., None]); h += (1 - face) * jm * 4; col = lerp(col, rgb(.66, .67, .60), .5 * (ss(1.75, 2.1, fbm(px, 411, 1.6, lo=8, hi=300)) * face)[..., None]); save("tw_paver", h, col, .83 + .03 * sand + .04 * st, tile=tile, hpx=2048)


def deck():
    """Thermo-treated decking: 145 mm grooved boards along U, 5 mm gaps, steel screws, greyed in the sun."""
    px, tile, n = 2048, 1.8, 12; mm = tile * 1000 / px; yy, xx = np.mgrid[0:px, 0:px].astype(np.float32); w = px / n; b = np.floor(yy / w).astype(int); r = rnd(n, 6, 421); fy = (yy - b * w) * mm; W = w * mm; e = np.minimum(fy, W - fy); off = (r[b, 0] * px).astype(int); j = (xx.astype(int) + off) % px; gx = np.minimum(j, px - j) * mm
    base = fbm(px, 422, 2.6, aniso=(7, 1), hi=40); w2 = fbm(px, 423, 2.0, aniso=(14, 1), lo=6, hi=500); sh = np.empty_like(base)
    for k in range(n): m = b == k; sh[m] = np.roll(base, int(r[k, 1] * px), 0)[m]
    t = (fy / 9 * (.7 + .6 * r[b, 2]) + 1.5 * sh + .16 * w2 + r[b, 3] * 9) % 1; ring = np.where(t < .8, (t / .8) ** 2.2, 1 - ss(.8, .98, t)); fib = fbm(px, 424, .5, aniso=(46, 1), lo=70); fine = fbm(px, 425, .2, aniso=(20, 1), lo=260); groove = (.5 + .5 * np.cos(fy / W * 2 * math.pi * 16)) ** 3 * ss(6, 10, e)
    c, cm, cw = cracks(px, 34, .5, 3.5, mm, 426, length=(.06, .30), wander=.02, branch=.2, heading=0.0); h = .45 * ring + .24 * fib + .09 * fine - 1.5 * groove + (r[b, 4] - .5) * 1.6 - c - 2.6 * (1 - ss(0, 5, e - 2.5)); gap = np.maximum(1 - ss(1.8, 3.2, e), 1 - ss(1.2, 2.4, gx)); h = lerp(h, -13 + .6 * fib, gap); scr = np.zeros_like(h)
    for k in range(n):
        for s in (.5, .25, .75):
            x0 = (s * px - off[int((k + .5) * w), 0]) % px; ddx = (xx - x0 + px / 2) % px - px / 2
            for yk in (.25, .75): d = np.hypot(ddx, yy - (k + yk) * w) * mm; scr = np.maximum(scr, 1 - ss(3.0, 3.6, d)); h = np.where(d < 3.4, -1.0 - .6 * ((np.abs(ddx * mm) < .8) & (d < 2.4)), h)
    v = .50 - .12 * ring + .03 * fib + .02 * fine + .09 * (r[b, 5] - .5); col = v[..., None] * rgb(1.0, .80, .615); grey = np.clip(.45 + .25 * fbm(px, 427, 2.3, aniso=(3, 1), hi=30) + .5 * (r[b, 3] - .5), 0, .9); col = lerp(col, (col.mean(-1, keepdims=True) * 1.12) * rgb(1, .965, .915), grey[..., None]); col *= 1 - .24 * groove[..., None]; col *= 1 - .6 * np.clip(cm * 1.5, 0, 1)[..., None]
    col = lerp(col, rgb(.035, .03, .026), .93 * gap[..., None]); col = lerp(col, rgb(.55, .55, .54), scr[..., None]); save("tw_deck", h, col, .70 - .08 * ring + .10 * grey + .02 * fib - .35 * scr, .9 * scr, tile=tile, hpx=2048)


def sheet():
    """Folded coated sheet metal: almost flat, drip marks, fine scratches."""
    px, tile = 1024, 1.0; mm = tile * 1000 / px; slow = fbm(px, 441, 2.8, hi=5); mid = fbm(px, 442, 1.8, lo=8, hi=100); fine = fbm(px, 443, .4, lo=120); sp = fbm(px, 444, 1.2, lo=30, hi=260); hc, hm, hw = cracks(px, 60, .35, .12, mm, 445, length=(.02, .2), wander=.03, branch=0); drip = ss(.7, 2.4, fbm(px, 446, 1.6, lo=10, aniso=(1, 9))); wash = ss(.6, 2.2, fbm(px, 447, 2.2, lo=2, hi=60))
    col = (.60 + .018 * mid + .02 * sp + .012 * fine)[..., None] * rgb(.985, 1.0, 1.01); col *= 1 - .05 * drip[..., None] * rgb(.95, 1, 1.05); col = lerp(col, rgb(.70, .71, .71), .30 * wash[..., None]); col = lerp(col, rgb(.78, .79, .80), .5 * np.clip(hm, 0, 1)[..., None]); save("tw_sheet", .9 * slow + .05 * mid + .012 * fine - hc, col, .46 + .05 * mid + .03 * sp + .16 * drip + .10 * wash, .55 - .25 * wash - .2 * drip, tile=tile, hpx=512)


def render():
    """Fine scraped exterior render (2 mm grain), off-white, rain streaks."""
    px, tile = 2048, 1.6; mm = tile * 1000 / px; (d1, d2), idx, r = cells(px, 560, 461, .2); g = np.sqrt(np.clip(1 - (d1 * 1.15) ** 2, 0, 1)) * (r[idx, 0] > .25); slow = fbm(px, 462, 2.6, hi=10); mid = fbm(px, 463, 1.8, lo=8, hi=120); sand = fbm(px, 464, .3, lo=300); pits, pm = holes(px, 2400, (1.2, 4.5), (1.0, 2.2), mm, 465, stretch=(1, 1.8), power=2); hc, hm, hw = cracks(px, 1, .35, 1.6, mm, 466, length=(.08, .2), wander=.12)
    col = (.845 + .012 * mid + .010 * sand + .02 * (r[idx, 2] - .5) + .012 * slow)[..., None] * rgb(1, .988, .962); run = ss(.3, 2.3, fbm(px, 467, 1.6, lo=10, aniso=(1, 9)) + .5 * slow); col *= 1 - .055 * run[..., None] * rgb(.92, 1, 1.1); col *= 1 - .07 * ss(.2, 2, fbm(px, 468, 2.3, hi=40))[..., None]; col *= 1 - np.maximum(.25 * ss(.1, .9, pm), .4 * np.clip(hm * 1.4, 0, 1))[..., None]; col *= 1 - .10 * (1 - ss(0, .5, g))[..., None]
    save("tw_render", g * (.6 + .6 * r[idx, 1]) + .8 * slow + .35 * mid + .1 * sand - pits - hc, col, .90 + .02 * sand, tile=tile, hpx=1024)


def louver():
    """Weather louvre of a plant room: 10 cm blades of coated aluminium, mullion every metre."""
    px, tile = 1024, 1.0; mm = tile * 1000 / px; yy, xx = np.mgrid[0:px, 0:px].astype(np.float32); t = (yy / px * 10) % 1; blade = np.where(t < .72, t / .72, 1 - ss(.72, .80, t)); post = 1 - ss(24, 26, np.minimum(xx, px - xx) * mm); f = fbm(px, 601, 1.4, aniso=(4, 1), lo=6, hi=200); dr = ss(.5, 2.3, fbm(px, 602, 1.6, lo=10, aniso=(1, 9)))
    col = (.50 + .012 * f)[..., None] * rgb(.97, 1, 1.03); dark = ss(.45, .0, blade) * (1 - post); col *= 1 - .88 * dark[..., None]; col *= 1 - .18 * dr[..., None] * rgb(.8, 1, 1.15); save("tw_louver", lerp(-46 + 42 * blade, 2.0 + 0 * t, post), col, .48 + .12 * dr + .03 * f, .35, tile=tile, hpx=1024, ao=.35, nk=.6)


def cassette():
    """Aluminium composite cassettes 1.5 x 0.75 m with 15 mm shadow joints."""
    px, tile = 2048, 3.0; mm = tile * 1000 / px; dx, dy, idx, u, v = grid(px, 2, 4); r = rnd(8, 4, 611); e = np.minimum(dx, dy) * mm; face = ss(7, 9.5, e); sl = fbm(px, 612, 2.8, hi=8); f = fbm(px, 613, .8, lo=100); dr = ss(.6, 2.3, fbm(px, 614, 1.6, lo=8, aniso=(1, 10)) + .5 * np.exp(-(dy * mm / 40) ** 2)); h = lerp(-22 + 0 * e, .8 * sl - 1.2 * (1 - ss(9, 15, e)) + (r[idx, 0] - .5), face)
    col = (.47 + .012 * f + .022 * (r[idx, 1] - .5))[..., None] * rgb(.97, 1, 1.03); col *= 1 - .09 * dr[..., None] * rgb(.95, 1, 1.05); col = lerp(rgb(.03, .03, .032) + 0 * col, col, face[..., None]); save("tw_cassette", h, col, .38 + .18 * dr + .03 * f, .45 * face, tile=tile, hpx=1024, ao=.5)


def grating():
    """Pressed steel grating 30 x 30 mm, alpha = bars."""
    px, tile, n = 1024, .30, 10; w = px / n; yy, xx = np.mgrid[0:px, 0:px].astype(np.float32); dx = np.abs((xx + w / 2) % w - w / 2); dy = np.abs((yy + w / 2) % w - w / 2); bear = 1 - ss(7, 8.5, dy); cross = 1 - ss(5.5, 7, dx); a = np.maximum(bear, cross); f = fbm(px, 481, .6, lo=60); m = fbm(px, 482, 1.8, lo=3, hi=40); rust = ss(1.2, 2.2, m + .3 * f)
    h = np.maximum(bear * (1 - .25 * (dy / 8) ** 2), .75 * cross * (1 - .5 * (dx / 6) ** 2)); col = (.56 + .04 * f + .04 * m)[..., None] * rgb(.98, 1, 1.01); col = lerp(col, rgb(.36, .21, .12), .6 * rust[..., None]); S.png(f"{S.WORLD}/tw_grating_color.png", np.concatenate([col, a[..., None]], -1)); S.png(f"{S.WORLD}/tw_grating_normal.png", S.normals(h * 2.0, tile * 1000 / px) * .5 + .5)
    S.png(f"{S.WORLD}/tw_grating_orm.png", np.stack([np.clip(.55 + .45 * h, 0, 1), np.clip(.5 + .06 * f + .3 * rust, 0, 1), np.clip(.85 - .8 * rust, 0, 1)], -1)); S.INFO["sets"]["tw_grating"] = dict(tile=[tile, tile], depth=0.0, alpha=True)


def chain():
    """Chain-link mesh, 50 mm diamonds of 3 mm galvanised wire, alpha = wire."""
    px, tile, n = 1024, .5, 7; yy, xx = np.mgrid[0:px, 0:px].astype(np.float32); u = (xx + yy) / px * n; v = (xx - yy) / px * n; w = tile / n * 1000 / 1.414; du = np.abs((u + .5) % 1 - .5) * w; dv = np.abs((v + .5) % 1 - .5) * w; r = 2.1
    ha = np.sqrt(np.clip(r * r - du ** 2, 0, None)); hb = np.sqrt(np.clip(r * r - dv ** 2, 0, None)); over = ((np.floor(u + .5) + np.floor(v + .5)) % 2) * 2 - 1; h = np.maximum(ha + over * .8 * (ha > 0), hb - over * .8 * (hb > 0)); a = np.clip(np.maximum(r - du, r - dv) * 2 + .5, 0, 1); m = fbm(px, 651, 1.8, lo=4, hi=60); f = fbm(px, 652, .6, lo=60); ru = ss(1.0, 2.0, m)
    col = (.60 + .05 * m + .03 * f)[..., None] * rgb(.98, 1, 1.01); col = lerp(col, rgb(.36, .22, .13), .6 * ru[..., None]); S.png(f"{S.WORLD}/tw_chain_color.png", np.concatenate([col, a[..., None]], -1)); S.png(f"{S.WORLD}/tw_chain_normal.png", S.normals(h, tile * 1000 / px) * .5 + .5); S.png(f"{S.WORLD}/tw_chain_orm.png", np.stack([0 * m + 1, .45 + .3 * ru, .9 - .8 * ru], -1)); S.INFO["sets"]["tw_chain"] = dict(tile=[tile, tile], depth=0.0, alpha=True)


def curtain():
    """Unitised glass facade, 4 panes x 2 storeys = 6 x 8 m: coated glass over dim rooms, spandrels, aluminium mullions. The panes are slightly out of plane, so reflections break."""
    px = 2048; W, H = 6.0, 8.0; rng = np.random.default_rng(621); yy, xx = np.mgrid[0:px, 0:px].astype(np.float32); X = xx / px * W; Y = yy / px * H; p = np.floor(X / 1.5).astype(int); fl = np.floor(Y / 4).astype(int); fx = X % 1.5; fy = Y % 4; k = fl * 4 + p; r = rnd(8, 6, 622); span = fy > 3.0; mx = np.minimum(fx, 1.5 - fx); my = np.minimum(np.abs(fy - 3.0), np.minimum(fy, 4 - fy)); mull = np.maximum(1 - ss(.030, .034, mx), 1 - ss(.026, .030, my))
    col = (.10 + .05 * (1 - fy / 3) + .05 * r[k, 0])[..., None] * rgb(.80, .98, 1.12); ceil = np.exp(-((fy - .55) / .10) ** 2) * (np.abs(fx - .75) < .45) * (r[k, 1] > .55); col += .30 * ceil[..., None] * rgb(1, .94, .82); low = (r[k, 2] > .45) * (.5 + 2.2 * r[k, 3]); s = (fy * 22) % 1; col = np.where(((fy < low) & ~span)[..., None], lerp(col, (.36 + .05 * np.cos(s * 6.28))[..., None] * rgb(1, 1, .97), .72), col)
    col = np.where(span[..., None], (.20 + .01 * r[k, 4])[..., None] * rgb(.86, .98, 1.08), col); f = fbm(px, 623, 1.8, lo=6, hi=300); col *= 1 + .03 * f[..., None]; col = lerp(col, rgb(.56, .575, .59) * (1 + .02 * f[..., None]), mull[..., None]); n = np.zeros((px, px, 3), np.float32); pil = 2 * (fx / 1.5 - .5), np.where(span, 2 * (fy - 3.5), 2 * (fy / 3 - .5)); n[..., 0] = (r[k, 0] - .5) * .022 + .010 * pil[0]; n[..., 1] = (r[k, 5] - .5) * .018 + .010 * pil[1]
    n[..., 0] -= .5 * (np.roll(mull, -2, 1) - np.roll(mull, 2, 1)); n[..., 1] += .5 * (np.roll(mull, -2, 0) - np.roll(mull, 2, 0)); n += rng.normal(0, .0018, n.shape); n[..., 2] = np.sqrt(1 - np.clip(n[..., 0] ** 2 + n[..., 1] ** 2, 0, .9)); S.png(f"{S.WORLD}/tw_curtain_color.png", col); S.png(f"{S.WORLD}/tw_curtain_normal.png", n * .5 + .5)
    S.png(f"{S.WORLD}/tw_curtain_orm.png", np.stack([1 - .3 * np.exp(-(np.minimum(mx, my) / .05) ** 2) * (1 - mull), np.where(mull > .5, .42, .07 + .02 * np.clip(f, 0, 2)), np.where(mull > .5, .55, .50)], -1)); S.INFO["sets"]["tw_curtain"] = dict(tile=[W, H], depth=0.0)


def art():
    """Two sprayed wall paintings (own abstract design) as alpha colour maps for decals."""
    D = f"{S.ROOT}/assets/textures/decals"; os.makedirs(D, exist_ok=True)
    def spray(px, py, layers, seed, name):
        col = np.zeros((py, px, 3), np.float32); al = np.zeros((py, px), np.float32); rng = np.random.default_rng(seed); sp = fbm(px, seed, .5, lo=120, py=py)
        for poly, c, soft, op in layers:
            im = Image.new("L", (px, py), 0); d = ImageDraw.Draw(im)
            for kind, pts, *w in poly:
                P = [(x * px, y * py) for x, y in pts]
                if kind == "p": d.polygon(P, fill=255)
                elif kind == "l":
                    d.line(P, fill=255, width=int(w[0] * py), joint="curve"); rr = w[0] * py / 2
                    for q in P: d.ellipse([q[0] - rr, q[1] - rr, q[0] + rr, q[1] + rr], fill=255)
                else: x, y = P[0]; rr = w[0] * py; d.ellipse([x - rr, y - rr, x + rr, y + rr], fill=255)
            a = np.asarray(im.filter(ImageFilter.GaussianBlur(soft * py)), np.float32) / 255; a = ss(.32, .68, a + .035 * sp * (a > .02)) * op if soft < .012 else np.clip(a * (1 + .14 * sp), 0, 1) * op
            g = np.linspace(0, 1, py, dtype=np.float32)[:, None, None]; cc = lerp(rgb(*c[0]), rgb(*c[1]), g) if isinstance(c[0], tuple) else rgb(*c); col = col * (1 - a[..., None]) + cc * a[..., None]; al = al + a * (1 - al)
        for i in range(26):                                                                # drips
            x = int(rng.random() * px); ys = np.where(al[:, x] > .8)[0]
            if len(ys): y0 = ys[-1]; w = int(rng.uniform(2, 5)); y1 = min(py - 1, y0 + int(rng.uniform(.03, .16) * py)); al[y0:y1, x:x + w] = .9; col[y0:y1, x:x + w] = col[y0 - 2, x]
        al *= 1 - .75 * ss(1.25, 1.9, fbm(px, seed + 3, 1.8, lo=8, hi=400, py=py)); col *= (1 + .03 * sp)[..., None]; bleed = np.asarray(Image.fromarray(np.uint8(np.clip(col, 0, 1) * 255)).filter(ImageFilter.GaussianBlur(6)), np.float32) / 255; safe = np.where((al > .05)[..., None], col, bleed / np.maximum(blur(al, 6), .08)[..., None]); S.png(f"{D}/{name}.png", np.concatenate([np.clip(safe, 0, 1), np.clip(al, 0, 1)[..., None]], -1)); print(name)
    wave = lambda y, a, f, p, n=60: [(i / n, y + a * math.sin(i / n * 6.283 * f + p) + a * .4 * math.sin(i / n * 6.283 * f * 2.3 + p * 2)) for i in range(n + 1)]; T, O, N, W, M, Y = (.06, .52, .55), (.95, .42, .12), (.07, .09, .17), (.93, .91, .85), (.90, .22, .33), (.97, .72, .18)
    band = lambda y0, y1, a, f, p: [("p", wave(y0, a, f, p) + wave(y1, a * .8, f, p + .5)[::-1])]; bird = [("p", [(.30, .62), (.44, .40), (.52, .47), (.66, .16), (.63, .50), (.80, .44), (.60, .66), (.56, .84), (.49, .68)])]
    spray(2048, 1024, [(band(.16, .92, .03, .8, .3), (N, (.10, .20, .30)), .010, .97), (band(.30, .44, .05, 1.1, .2), T, .006, .95), (band(.50, .58, .06, 1.1, .8), M, .006, .95), (band(.66, .86, .05, 1.1, 1.2), (O, Y), .006, .96), ([("o", [(.72, .40)], .23)], (Y, O), .008, .97), (bird, N, .020, .55), (bird, W, .004, .98), ([("p", [(.44, .40), (.52, .47), (.66, .16), (.55, .52)])], T, .004, .95),
                       ([("l", [(.05 + .03 * i, .30 + .05 * math.sin(i)), (.10 + .03 * i, .80)], .010) for i in range(5)], W, .004, .85), ([("o", [(.90 - .035 * i, .24 + .02 * (i % 3))], .012 + .006 * (i % 3)) for i in range(6)], W, .004, .9), ([("o", [(.10, .26)], .07)], M, .030, .7)], 521, "wallart_bird")
    tri = lambda x, y, s, a: ("p", [(x + s * .5 * math.cos(a + k * 2.094), y + s * math.sin(a + k * 2.094)) for k in range(3)])
    spray(1024, 1024, [([tri(.5, .5, .46, .5)], (T, N), .008, .96), ([tri(.42, .58, .34, 1.6)], (M, O), .006, .93), ([tri(.60, .42, .24, .2)], Y, .005, .95), ([("l", [(.08, .72), (.30, .60), (.52, .70), (.74, .50), (.93, .56)], .05)], W, .005, .95), ([("l", [(.10, .80), (.32, .69), (.52, .79), (.76, .59), (.92, .65)], .018)], N, .004, .95), ([("o", [(.63, .41)], .075)], N, .005, .95), ([("o", [(.63, .41)], .035)], W, .004, .95)], 541, "wallart_prism")


def decals():
    """Puddle (wet darkening + mirror-smooth ORM), run-off streak, dirt: alpha maps for Decal nodes."""
    D = f"{S.ROOT}/assets/textures/decals"; os.makedirs(D, exist_ok=True); px = 512; yy, xx = np.mgrid[-1:1:px * 1j, -1:1:px * 1j].astype(np.float32); rr = np.hypot(xx, yy); n = fbm(px, 561, 2.4, hi=14); f = ss(.05, .30, .62 - rr + .16 * n); rim = np.exp(-((.60 - rr + .16 * n) / .05) ** 2) * ss(1, .8, rr); z = np.zeros_like(f); end = ss(1, .85, rr)
    S.png(f"{D}/puddle_color.png", np.stack([.08 + .25 * rim * (1 - f), .08 + .24 * rim * (1 - f), .08 + .22 * rim * (1 - f), np.clip(.62 * f + .30 * rim, 0, 1) * end], -1)); S.png(f"{D}/puddle_orm.png", np.stack([z + 1, .05 + .5 * (1 - f), z, f * end], -1)); S.png(f"{D}/puddle_normal.png", np.stack([z + .5, z + .5, z + 1, f * end], -1))
    st = fbm(px, 562, 1.4, lo=4, aniso=(1, 14)); u = (yy + 1) / 2; a = np.clip(ss(.1, 1.8, st + .6) * (1 - u) ** 1.2 * ss(1, .55, np.abs(xx)) * ss(0, .02, u), 0, 1); S.png(f"{D}/streak.png", np.stack([.16 + z, .135 + z, .11 + z, .75 * a], -1)); g = ss(.95, .1, rr + .22 * fbm(px, 563, 2.0, hi=40)) * np.clip(.55 + .30 * fbm(px, 564, 1.2, lo=8), 0, 1); S.png(f"{D}/dirt.png", np.stack([.13 + z, .12 + z, .10 + z, .60 * np.clip(g, 0, 1)], -1))


SETS = [chain, gravel, bitumen, panel, paver, deck, sheet, render, louver, cassette, grating, curtain, art, decals]
if __name__ == "__main__":
    S.INFO["sets"].clear(); S.INFO["details"].clear()
    for g in SETS:
        if len(sys.argv) > 1 and g.__name__ not in sys.argv[1:]: continue
        t = time.time(); g(); print(f"   {g.__name__} {time.time() - t:.0f} s", flush=True); old = json.load(open(LIST)) if os.path.exists(LIST) else {"sets": {}}; old["sets"].update(S.INFO["sets"]); json.dump(old, open(LIST, "w"), indent=1)
