"""Graffiti of the skyscraper level: pieces, throw-ups, chrome, roller letters, tags, stencils, wheat-paste posters, stickers.
All letters are built here from own stroke skeletons the way a writer does it: fill, 3D block, black outline, highlights, keyline,
drips and overspray. Crew and writer names are invented. Output: assets/textures/graffiti/*.png (colour + alpha), sheets.json.

python3 blender/tower_art.py [names...]
"""
import json, math, os, sys, time
import numpy as np, cv2
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import surface_tex as S
from surface_tex import fbm, ss, lerp, rgb
from PIL import Image, ImageDraw, ImageFont
OUT = os.path.join(S.ROOT, "assets", "textures", "graffiti"); os.makedirs(OUT, exist_ok=True); cv2.setNumThreads(2)
FONT = lambda n, s: ImageFont.truetype({"anton": "/usr/share/fonts/truetype/google-fonts/ofl/anton/Anton-Regular.ttf", "pop": "/usr/share/fonts/truetype/google-fonts/Poppins-Bold.ttf", "text": "/usr/share/fonts/truetype/google-fonts/Poppins-Medium.ttf"}[n], int(s))


# ------------------------------------------------------------------------------------------------ skeleton letters
def arc(cx, cy, rx, ry, a0, a1, n=14): return [(cx + rx * math.cos(math.radians(a)), cy + ry * math.sin(math.radians(a))) for a in np.linspace(a0, a1, n)]


G = {"A": [[(0, 1), (.42, 0), (.58, 0), (1, 1)], [(.2, .64), (.8, .64)]], "B": [[(.08, 1), (.08, 0)], [(.08, 0), *arc(.5, .24, .38, .24, -90, 90, 9), (.08, .48)], [(.08, .48), *arc(.55, .74, .42, .26, -90, 90, 9), (.08, 1)]], "C": [arc(.55, .5, .52, .5, -48, -312, 18)], "D": [[(.06, 1), (.06, 0), *arc(.42, .5, .55, .5, -90, 90, 14), (.06, 1)]],
     "E": [[(.92, 0), (.08, 0), (.08, 1), (.96, 1)], [(.08, .48), (.74, .48)]], "F": [[(.95, 0), (.1, 0), (.1, 1)], [(.1, .46), (.76, .46)]], "G": [[*arc(.52, .5, .5, .5, -48, -360, 20), (.62, .52)]], "H": [[(.06, 0), (.06, 1)], [(.94, 0), (.94, 1)], [(.06, .5), (.94, .5)]], "I": [[(.5, 0), (.5, 1)]], "J": [[(.8, 0), (.8, .62), *arc(.45, .66, .36, .34, 0, 160, 10)]],
     "K": [[(.08, 0), (.08, 1)], [(.95, 0), (.14, .56)], [(.38, .40), (.98, 1)]], "L": [[(.1, 0), (.1, 1), (.95, 1)]], "M": [[(.02, 1), (.08, 0), (.5, .62), (.92, 0), (.98, 1)]], "N": [[(.06, 1), (.06, 0), (.94, 1), (.94, 0)]], "O": [arc(.5, .5, .5, .5, -90, 270, 26)], "P": [[(.08, 1), (.08, 0), *arc(.5, .29, .44, .29, -90, 90, 10), (.08, .58)]],
     "R": [[(.08, 1), (.08, 0), *arc(.5, .27, .42, .27, -90, 90, 10), (.08, .54)], [(.42, .54), (.96, 1)]], "S": [[*arc(.52, .25, .42, .25, -28, -250, 12), *arc(.48, .75, .46, .25, -80, 155, 12)]], "T": [[(0, 0), (1, 0)], [(.5, 0), (.5, 1)]], "U": [[(.06, 0), (.06, .55), *arc(.5, .6, .44, .4, 170, 10, 12), (.94, .55), (.94, 0)]], "V": [[(0, 0), (.5, 1), (1, 0)]],
     "W": [[(0, 0), (.22, 1), (.5, .3), (.78, 1), (1, 0)]], "X": [[(.02, 0), (.98, 1)], [(.98, 0), (.02, 1)]], "Y": [[(0, 0), (.5, .5), (1, 0)], [(.5, .5), (.5, 1)]], "Z": [[(.04, 0), (.94, 0), (.06, 1), (.98, 1)]], "7": [[(.04, 0), (.95, 0), (.4, 1)]], "4": [[(.72, 1), (.72, 0), (0, .68), (1, .68)]], "2": [[*arc(.48, .28, .42, .28, -160, 30, 12), (.05, 1), (.96, 1)]]}
G["Ö"] = [*G["O"], [(.3, -.24), (.32, -.24)], [(.68, -.24), (.70, -.24)]]
WID = {"I": .22, "M": 1.15, "W": 1.25, "L": .8, "E": .84, "F": .8, "J": .8, "T": .95}


def ribbon(P, w, sq=0.0):
    """polygon of a stroke with mitred corners and square ends (sq = how far the ends reach on)"""
    P = [np.array(p, float) for p in P]; Q = [P[0]]
    for p in P[1:]:
        if np.linalg.norm(p - Q[-1]) > 1e-6: Q.append(p)
    P = Q
    if len(P) < 2: P = [P[0] - (w * .2, 0), P[0] + (w * .2, 0)]
    closed = np.linalg.norm(P[0] - P[-1]) < 1e-6
    if not closed: d0 = P[0] - P[1]; P[0] = P[0] + d0 / np.linalg.norm(d0) * sq; d1 = P[-1] - P[-2]; P[-1] = P[-1] + d1 / np.linalg.norm(d1) * sq
    n = len(P); lt, rt = [], []
    for i in range(n):
        a = P[i - 1] if i > 0 else (P[-2] if closed else None); b = P[i + 1] if i < n - 1 else (P[1] if closed else None); ds = [v / np.linalg.norm(v) for v in ([P[i] - a] if a is not None else []) + ([b - P[i]] if b is not None else [])]; ns = [np.array((-d[1], d[0])) for d in ds]
        if len(ns) == 2: m = ns[0] + ns[1]; L = np.linalg.norm(m); m = m / L if L > .2 else ns[0]; k = min(1 / max(m @ ns[0], .3), 1.9); off = m * k
        else: off = ns[0]
        lt.append(P[i] + off * w / 2); rt.append(P[i] - off * w / 2)
    return [np.array(q) for q in ((lt + rt[::-1]),)] if not closed else [np.array([lt[i], lt[i + 1], rt[i + 1], rt[i]]) for i in range(n - 1)]


def fill(shape, polys, aa=4):
    m = np.zeros(shape, np.uint8)
    for p in polys: cv2.fillPoly(m, [np.round(p * 2 ** aa).astype(np.int32)], 255, cv2.LINE_AA, aa)
    return m


def layout(word, W, H, box, over, rng, wob=.05, rot=5, shear=.0, hv=.08):
    """letter frames: list of (char, function unit -> px); box = (x0, x1, y0, y1) in parts of the canvas"""
    ws = [WID.get(c, 1.0) for c in word]; x0, x1, y0, y1 = box[0] * W, box[1] * W, box[2] * H, box[3] * H; tot = sum(ws) - over * (len(word) - 1); u = (x1 - x0) / tot; x = x0; out = []
    for i, c in enumerate(word):
        w = ws[i] * u; h = (y1 - y0) * (1 + rng.uniform(-hv, hv)); cy = (y0 + y1) / 2 + rng.uniform(-wob, wob) * (y1 - y0); a = math.radians(rng.uniform(-rot, rot)); cx = x + w / 2
        def f(P, cx=cx, cy=cy, w=w, h=h, a=a): P = np.asarray(P, float); X = (P[:, 0] - .5) * w; Y = (P[:, 1] - .5) * h; X = X - shear * Y; return np.stack([cx + X * math.cos(a) - Y * math.sin(a), cy + X * math.sin(a) + Y * math.cos(a)], 1)
        out.append((c, f, w, h)); x += w - over * u
    return out


def sdf(m): return cv2.distanceTransform((m > 127).astype(np.uint8), cv2.DIST_L2, 5) - cv2.distanceTransform((m <= 127).astype(np.uint8), cv2.DIST_L2, 5)
def shift(m, dx, dy): return cv2.warpAffine(m, np.float32([[1, 0, dx], [0, 1, dy]]), (m.shape[1], m.shape[0]))


class Wall:
    """transparent sheet that gets sprayed"""
    def __init__(s, W, H, seed): s.W, s.H = W, H; s.c = np.zeros((H, W, 3), np.float32); s.a = np.zeros((H, W), np.float32); s.rng = np.random.default_rng(seed); s.seed = seed; s.n = fbm(W, seed, 1.0, lo=30, hi=700, py=H); s.slow = fbm(W, seed + 1, 2.2, lo=2, hi=24, py=H); s.grain = s.rng.random((H, W)).astype(np.float32)

    def put(s, m, col, op=1.0): m = np.clip(m * op, 0, 1); col = np.broadcast_to(np.asarray(col, np.float32), s.c.shape); s.c += (col - s.c) * m[..., None]; s.a += (1 - s.a) * m

    def spray(s, d, col, soft=2.0, op=1.0, over=0.0):
        """d = signed distance in px (inside > 0). soft = edge of the cap, over = reach of the fog of droplets"""
        s.put(ss(-soft, soft, d + s.n * soft * .55), col, op)
        if over: f = np.clip(1 + d / over, 0, 1) ** 2.2 * (d < 0); s.put((s.grain < f * .55) * .9, col, op)

    def drips(s, d, col, n, lmax, w=(2, 6)):
        H, W = d.shape; m = np.zeros((H, W), np.uint8)
        for _ in range(n * 6):
            if n <= 0: break
            x = int(s.rng.uniform(.02, .98) * W); ys = np.where(d[:, x] > 1)[0]
            if len(ys) == 0: continue
            y = int(ys[-1]) if s.rng.random() < .75 else int(s.rng.choice(ys)); L = s.rng.uniform(.15, 1) ** 2 * lmax; r = s.rng.uniform(*w); pts = np.array([(x + .8 * math.sin(t * 7 + x), y + t * L) for t in np.linspace(0, 1, 12)]); cv2.polylines(m, [np.round(pts * 16).astype(np.int32)], False, 255, max(1, int(r)), cv2.LINE_AA, 4); cv2.circle(m, (x, int(y + L)), int(r * .8) + 1, 255, -1, cv2.LINE_AA); n -= 1
        s.put(m / 255.0, col, .95)

    def save(s, name, wear=.35):
        a = s.a * (1 - wear * ss(1.5, 2.1, fbm(s.W, s.seed + 9, 1.8, lo=6, hi=600, py=s.H))); c = s.c * (1 + .025 * s.n + .04 * s.slow)[..., None]; known = (s.a > .03).astype(np.float32); k = (31, 31); w = cv2.GaussianBlur(known, k, 9); bleed = cv2.GaussianBlur(c * known[..., None], k, 9) / np.maximum(w, 1e-3)[..., None]; c = np.where(known[..., None] > 0, c, bleed)
        S.png(f"{OUT}/{name}.png", np.concatenate([np.clip(c, 0, 1), np.clip(a, 0, 1)[..., None]], -1)); print(f"{name}: {s.W}x{s.H}", flush=True)


def grad(W, H, y0, y1, cols, warp): yy = (np.mgrid[0:H, 0:W][0].astype(np.float32) / H - y0) / (y1 - y0) + .05 * warp; t = np.clip(yy, 0, 1) * (len(cols) - 1); i = np.minimum(t.astype(int), len(cols) - 2); f = (t - i)[..., None]; C = rgb(*cols).reshape(-1, 3); return C[i] * (1 - f) + C[i + 1] * f


def star(w, x, y, r, col=(1, 1, 1)):
    yy, xx = np.mgrid[0:w.H, 0:w.W].astype(np.float32); dx, dy = np.abs(xx - x), np.abs(yy - y); w.put(np.clip(r * .05 / (dx + .5), 0, 1) * ss(r, 0, dy) + np.clip(r * .05 / (dy + .5), 0, 1) * ss(r, 0, dx) + np.exp(-((dx * dx + dy * dy) / (r * .14) ** 2)), col)


def piece(name, word, W, H, pal, seed, box=(.07, .93, .20, .80), blk=(-.045, .055), pattern="dots", over=.20):
    """semi-wildstyle: wedge-shaped bars, arrows, 3D block, two outlines, inner light, cloud behind"""
    w = Wall(W, H, seed); rng = np.random.default_rng(seed); fr = layout(word, W, H, box, over, rng, .05, 6, .16); th = .235 * min(f[2] for f in fr) * 1.1; letters = []
    for c, f, lw, lh in fr:
        pol = []
        for st in G[c]:
            P = f(st); pol += ribbon(P, th * rng.uniform(.92, 1.12), th * .28)
            if np.linalg.norm(np.array(st[0]) - st[-1]) > .05:                               # serif or arrow on the ends
                for e, q in ((P[0], P[1]), (P[-1], P[-2])):
                    d = (e - q) / (np.linalg.norm(e - q) + 1e-6); nrm = np.array((-d[1], d[0])); r = rng.random()
                    if r < .34: o = e + d * th * .25; pol.append(np.array([o + nrm * th * 1.0, o + d * th * 1.25, o - nrm * th * 1.0, o - nrm * th * .3 - d * th * .2, o + nrm * th * .3 - d * th * .2]))
                    elif r < .75: sgn = rng.choice((-1, 1)); pol.append(np.array([e + d * th * .3 + nrm * sgn * th * .95, e + d * th * .42 - nrm * sgn * th * .5, e - d * th * .45 - nrm * sgn * th * .5, e - d * th * .30 + nrm * sgn * th * .35]))
        letters.append(fill((H, W), pol))
    allm = np.maximum.reduce(letters); ol = max(3, .012 * H); d_all = sdf(allm); steps = 26; ext = allm.copy()
    for i in range(1, steps + 1): ext = np.maximum(ext, shift(allm, blk[0] * H * i / steps, blk[1] * H * i / steps))
    d_ext = sdf(ext); cloud = d_ext + .055 * H + .030 * H * w.slow + .012 * H * w.n; w.spray(cloud, grad(W, H, 0, 1, pal["cloud"], w.slow), .012 * H, .97, .06 * H); w.drips(cloud, pal["cloud"][-1], 12, .16 * H)
    for k in range(7): x, y, r = rng.uniform(.03, .97) * W, rng.choice((rng.uniform(.06, .2), rng.uniform(.8, .94))) * H, rng.uniform(.008, .035) * H; yy, xx = np.mgrid[0:H, 0:W].astype(np.float32); w.spray(r - np.hypot(xx - x, yy - y), pal["key"], 2, .9, r * .8)
    w.spray(d_ext + ol * 2.6, pal["key"], 2.5, 1, .02 * H); w.spray(d_ext + ol, pal["line"], 2)
    w.put((ext / 255.0) * (1 - allm / 255.0), lerp(rgb(*pal["block"][0]), rgb(*pal["block"][1]), ss(0, .09 * H, -d_all)[..., None]))
    g = grad(W, H, box[2] - .05, box[3] + .05, pal["fill"], w.slow)
    for i, m in enumerate(letters):                                                       # letters lie over each other like cards
        d = sdf(m); w.spray(d + ol, pal["line"], 1.6); mm = ss(-1, 1.5, d); w.put(mm, np.roll(g, int(rng.uniform(-.05, .05) * H), 0) * rng.uniform(.95, 1.05)); w.put(mm * ss(.05 * H, 0, d) * .38, rgb(*pal["fill"][-1]) * .45)
        if pattern == "dots": yy, xx = np.mgrid[0:H, 0:W].astype(np.float32); q = .034 * H; rr = q * (.12 + .40 * np.clip(yy / H * 1.5 - .5, 0, 1)); dd = np.hypot((xx + yy) % (q * 1.414) - q * .707, (xx - yy) % (q * 1.414) - q * .707); w.put(mm * ss(rr + 1, rr - 1, dd) * ss(ol * .5, ol * 1.5, d) * .55, pal["pat"])
        elif pattern == "crack": w.put(mm * ss(.055, .02, np.abs(w.slow * .6 + .25 * w.n)) * .8, pal["pat"])
        elif pattern == "drip": yy = np.mgrid[0:H, 0:W][0] / H; w.put(mm * ss(0, .012, yy - (.50 + .045 * np.sin(np.arange(W) / W * 46)[None] + .035 * np.sin(np.arange(W) / W * 101 + 1)[None])), pal["pat"], .85)
        gy, gx = np.gradient(cv2.GaussianBlur(d, (0, 0), 3)); lit = np.clip((-gx * .55 - gy * .83) * -1, 0, 1); w.put(mm * ss(.72, .9, lit) * np.exp(-((d - ol * 1.9) / (ol * .42)) ** 2), (1, 1, 1), .95)
    w.drips(d_ext, pal["line"], 9, .15 * H)
    for k in range(3): i = rng.integers(len(fr)); P = fr[i][1](G[fr[i][0]][0]); star(w, P[0][0] - th * .2, P[0][1] - th * .15, .07 * H)
    w.save(name)


def throwup(name, word, W, H, fillc, line, seed, sh=None, key=None, hollow=False, over=.30):
    """bubble letters in two or three colours, done in a minute: visible fat-cap lines, missed spots, one wobbly outline"""
    w = Wall(W, H, seed); rng = np.random.default_rng(seed); fr = layout(word, W, H, (.10, .90, .25, .76), over, rng, .06, 9, .05, .12); ol = .017 * H; L = []
    for c, f, lw, lh in fr:
        m = np.zeros((H, W), np.uint8); t = .30 * min(lw, lh * .75)
        for st in G[c]: P = f(np.clip(np.array(st), .06, .94) if c != "Ö" else st); cv2.polylines(m, [np.round(P * 16).astype(np.int32)], False, 255, int(t), cv2.LINE_AA, 4)
        d = sdf(m); d = cv2.GaussianBlur(d, (0, 0), t * .16) + t * .17; L.append(d + .0025 * H * w.slow)
    u = np.maximum.reduce(L); yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    if sh: us = np.maximum.reduce([cv2.warpAffine(u.astype(np.float32), np.float32([[1, 0, .010 * H * i], [0, 1, .010 * H * i]]), (W, H), borderMode=cv2.BORDER_REPLICATE) for i in range(1, 6)]); w.spray(np.maximum(us, u) + ol, sh, 2.5, 1, .02 * H)
    if key: w.spray(u + ol * 2.4, key, 3, 1, .03 * H)
    for d in L:
        w.spray(d + ol * .5, line, 2.2, 1, .010 * H)
        if not hollow: band = .5 + .5 * np.sin((xx * .35 + yy) / H * 6.283 * 15 + 1.5 * w.slow); cov = np.clip(1.15 - .55 * band ** 6 * ss(-.3, 1.2, w.slow), 0, 1); w.put(ss(-2, 2.5, d - ol * .5 + w.n * 1.3), fillc, 1); w.put(ss(-2, 2.5, d - ol * .5) * (1 - cov), rgb(*line) * .35 + rgb(*fillc) * .65)
        else: w.put(ss(-2, 2.5, d - ol * .5), (.66, .655, .64), .16)
        gy, gx = np.gradient(cv2.GaussianBlur(d, (0, 0), 6)); w.put(ss(.80, .93, gx * .6 + gy * .8) * np.exp(-((d - ol * 2.6) / (ol * .55)) ** 2) * ss(-.9, -.2, w.slow), (1, 1, 1), 0 if hollow else .95)
    w.drips(u + ol * .5, line, 13, .22 * H, (2, 5)); w.save(name)


def chrome(name, word, W, H, glow, seed):
    """silver block letters with a horizon, black line and a coloured halo"""
    w = Wall(W, H, seed); rng = np.random.default_rng(seed); fr = layout(word, W, H, (.07, .93, .22, .78), .06, rng, .02, 2, .10, .04); th = .31 * min(f[2] for f in fr); m = fill((H, W), [q for c, f, lw, lh in fr for st in G[c] for q in ribbon(f(st), th, th * .46)]); ext = m.copy(); ol = .013 * H
    for i in range(1, 20): ext = np.maximum(ext, shift(m, .05 * H * i / 19, .06 * H * i / 19))
    d, e = sdf(m), sdf(ext); w.spray(e + .07 * H + .025 * H * w.slow, glow, .02 * H, .95, .07 * H); w.spray(e + ol, (.02, .02, .03), 2); w.put(ext / 255.0 * (1 - m / 255.0), rgb(.05, .05, .07)); w.spray(d + ol, (.02, .02, .03), 2)
    w.put(ss(-1, 1.5, d), grad(W, H, .2, .8, ((.93, .96, 1), (.60, .70, .82), (.30, .36, .46), (.96, .95, .92), (.72, .70, .68), (.46, .44, .44)), w.slow * .8)); gy, gx = np.gradient(cv2.GaussianBlur(d, (0, 0), 3)); w.put(ss(.6, .9, gx * .6 + gy * .8) * np.exp(-((d - ol) / (ol * .5)) ** 2), (1, 1, 1)); w.drips(e, (.02, .02, .03), 8, .14 * H)
    for i in (0, len(fr) - 2): P = fr[i][1](G[fr[i][0]][0]); star(w, P[0][0], P[0][1] - th * .3, .12 * H)
    w.save(name)


def roller(name, word, W, H, col, seed, sub=None, box=(.02, .98, .14, .88)):
    """tall letters from a paint roller on a pole: dry edges, lap marks, runs"""
    w = Wall(W, H, seed); rng = np.random.default_rng(seed); fr = layout(word, W, H, box, -.10, rng, .018, 1.4, 0, .03); th = .27 * np.median([f[2] for f in fr]); st_ = fbm(W, seed + 3, 1.0, lo=20, aniso=(1, 14), py=H); ends = fbm(W, seed + 4, 1.4, lo=40, aniso=(5, 1), py=H)
    m = np.zeros((H, W), np.float32); thin = np.zeros((H, W), np.float32)
    for c, f, lw, lh in fr:
        for s in G[c]:
            P = f(s); q = fill((H, W), ribbon(P, th, th * .42)) / 255.0; d = sdf((q * 255).astype(np.uint8)); cover = ss(-4, 3, d + 2.5 * st_ + 2 * ends); thin = np.maximum(thin * (1 - cover), cover * ss(th * .10, 0, d) * .0); m = np.maximum(m, cover); thin = np.maximum(thin, cover * np.exp(-((d - th * .07) / (th * .025)) ** 2) * .5)
    dry = ss(.9, 2.0, st_ + .5 * ends + .5 * w.slow); w.put(m * (1 - .55 * dry), rgb(*col)); w.put(m * thin, np.clip(rgb(*col) * 1.25, 0, 1), .35); w.drips(sdf((m * 255).astype(np.uint8)), col, 46, .13 * H, (3, 9))
    if sub: mm = np.zeros((H, W), np.uint8); P = np.array([(x * W, (.945 + .012 * math.sin(x * 19)) * H) for x in np.linspace(.03, .97, 40)]); cv2.polylines(mm, [np.round(P * 16).astype(np.int32)], False, 255, int(.05 * H), cv2.LINE_AA, 4); w.put(ss(-3, 4, sdf(mm) + 3 * st_) * (1 - .5 * dry), sub)
    w.save(name, .25)


def tags():
    """8 signatures in one sheet (4 x 2): one line each, cap pressure, runs, little extras"""
    C, N = 1024, 2; w = Wall(C * 4, C * N, 801); W = w.W; H = w.H; rng = np.random.default_rng(801)
    for k, (word, col, t, sl) in enumerate((("SNOZ", (.02, .02, .03), 15, .25), ("KRUX", (.95, .95, .93), 26, .1), ("FLYP", (.80, .06, .16), 12, .35), ("OBEN", (.10, .32, .78), 22, .0), ("MOKK", (.02, .02, .03), 30, .2), ("ZEPP", (.96, .74, .10), 18, .3), ("DS42", (.05, .55, .42), 14, .15), ("TIX", (.55, .12, .62), 24, .1))):
        ox, oy = (k % 4) * C, (k // 4) * C; M = np.zeros((C, C), np.uint8); hv = np.zeros((C, C), np.uint8)
        for c, f, lw, lh in layout(word, C, C, (.14, .86, .33, .68), .10, rng, .09, 9, sl, .22):
            for s in G[c]:
                P = f(s); P = np.vstack([P[:1] + (P[0] - P[1]) * .18, P, P[-1:] + (P[-1] - P[-2]) * rng.uniform(.1, .5)]); q = [P[0]]
                for i in range(1, len(P) - 1): a, b, c2 = P[i] * .7 + P[i - 1] * .3, P[i], P[i] * .7 + P[i + 1] * .3; q += [(1 - u) ** 2 * a + 2 * u * (1 - u) * b + u * u * c2 for u in np.linspace(0, 1, 7)]
                q.append(P[-1]); n = len(q)
                for i in range(n - 1): r = t * (.75 + .5 * math.sin(i / n * 3.1)); cv2.line(M, tuple(np.round(np.array(q[i]) * 16).astype(int)), tuple(np.round(np.array(q[i + 1]) * 16).astype(int)), 255, max(2, int(r)), cv2.LINE_AA, 4)
        x0, y = .14 * C, .78 * C; sw = np.array([(x0 + u * .74 * C, y - .05 * C * math.sin(u * 3.3) + .03 * C * u) for u in np.linspace(0, 1, 30)]); [cv2.line(M, tuple(np.round(sw[i] * 16).astype(int)), tuple(np.round(sw[i + 1] * 16).astype(int)), 255, max(2, int(t * (1.15 - i / 30))), cv2.LINE_AA, 4) for i in range(29)]
        if k % 3 == 0: cv2.ellipse(M, (int(.30 * C), int(.24 * C)), (int(.10 * C), int(.028 * C)), -8, 0, 360, 255, max(2, t // 2), cv2.LINE_AA)
        elif k % 3 == 1: [cv2.circle(M, (int((.78 + .045 * j) * C), int((.25 - .02 * j) * C)), t // 2 + 2, 255, -1, cv2.LINE_AA) for j in range(3)]
        else: P = [(.80 + .07 * math.cos(a * 2.513 - 1.57), .24 + .07 * math.sin(a * 2.513 - 1.57)) for a in range(6)]; cv2.polylines(M, [np.round(np.array(P) * C * 16).astype(np.int32)], False, 255, max(2, t // 2), cv2.LINE_AA, 4)
        full = np.full((H, W), -999.0, np.float32); full[oy:oy + C, ox:ox + C] = sdf(M); full[oy:oy + 4] = -999; w.spray(full, col, 2.4, .97, t * 1.6); before = w.a.copy(); w.drips(full, col, 7, .12 * C, (2, 4))
    w.save("tags", .2)


def extinguisher():
    """a scrawl from a paint-filled extinguisher: fat soft line, fog, long runs"""
    W, H = 2048, 2048; w = Wall(W, H, 821); m = np.zeros((H, W), np.uint8); P = [(x * W, y * H) for x, y in [(.10, .55), (.20, .25), (.30, .52), (.38, .28), (.46, .55), (.56, .34), (.50, .22), (.60, .20), (.66, .46), (.80, .18), (.74, .55), (.92, .30)]]; q = []
    for i in range(1, len(P) - 1): a, b, c = [np.array(v) for v in ((np.array(P[i - 1]) + P[i]) / 2, P[i], (np.array(P[i]) + P[i + 1]) / 2)]; q += [(1 - u) ** 2 * a + 2 * u * (1 - u) * b + u * u * c for u in np.linspace(0, 1, 16)]
    cv2.polylines(m, [np.round(np.array(q) * 16).astype(np.int32)], False, 255, int(.05 * H), cv2.LINE_AA, 4); d = sdf(m); w.spray(d + 14 * w.slow, (.86, .10, .45), 26, .92, .09 * H); w.drips(d, (.86, .10, .45), 46, .42 * H, (4, 12)); w.save("extinguisher", .1)


# ------------------------------------------------------------------------------------------------ characters, paper
def draw(W, H, ops, k=2):
    im = Image.new("RGBA", (W * k, H * k), (0, 0, 0, 0)); d = ImageDraw.Draw(im); z = lambda P: [(x * W * k, y * H * k) for x, y in P]
    for op, pts, col, *a in ops:
        c = tuple(int(255 * v) for v in col) + ((255,) if len(col) == 3 else ()); P = z(pts)
        if op == "poly": d.polygon(P, fill=c)
        elif op == "line": r = a[0] * H * k; d.line(P, fill=c, width=int(r), joint="curve"); [d.ellipse([x - r / 2, y - r / 2, x + r / 2, y + r / 2], fill=c) for x, y in P]
        elif op == "ell": (x, y), (rx, ry) = P[0], a[0]; d.ellipse([x - rx * W * k, y - ry * H * k, x + rx * W * k, y + ry * H * k], fill=c)
    return np.asarray(im.resize((W, H), Image.LANCZOS), np.float32) / 255


def raccoon():
    """own character: raccoon with headphones and a spray can"""
    W, H = 1536, 2048; K, Gy, Lt, Te, Or, Wh = (.05, .05, .07), (.44, .46, .52), (.72, .73, .76), (.05, .62, .62), (.98, .48, .10), (.97, .96, .92)
    ops = [("poly", [(.20, .98), (.24, .66), (.36, .56), (.64, .56), (.78, .66), (.84, .98)], K), ("poly", [(.23, .98), (.27, .68), (.38, .585), (.62, .585), (.75, .68), (.81, .98)], Te), ("poly", [(.44, .58), (.56, .58), (.53, .98), (.47, .98)], rgb(*Te) * .7), ("line", [(.45, .62), (.43, .78)], Wh, .010), ("line", [(.55, .62), (.57, .76)], Wh, .010),
           ("poly", [(.19, .20), (.13, .03), (.37, .11)], K), ("poly", [(.81, .20), (.87, .03), (.63, .11)], K), ("poly", [(.205, .185), (.16, .06), (.33, .12)], Lt), ("poly", [(.795, .185), (.84, .06), (.67, .12)], Lt), ("poly", [(.10, .36), (.17, .17), (.34, .09), (.66, .09), (.83, .17), (.90, .36), (.74, .52), (.56, .62), (.44, .62), (.26, .52)], K), ("poly", [(.13, .355), (.195, .185), (.35, .11), (.65, .11), (.805, .185), (.87, .355), (.72, .505), (.55, .60), (.45, .60), (.28, .505)], Gy),
           ("poly", [(.46, .11), (.54, .11), (.535, .36), (.465, .36)], rgb(*Gy) * .7), ("poly", [(.14, .36), (.30, .24), (.45, .31), (.42, .42), (.27, .47)], K), ("poly", [(.86, .36), (.70, .24), (.55, .31), (.58, .42), (.73, .47)], K), ("poly", [(.15, .345), (.19, .24), (.31, .19), (.44, .26), (.30, .225)], Wh), ("poly", [(.85, .345), (.81, .24), (.69, .19), (.56, .26), (.70, .225)], Wh), ("ell", [(.335, .345)], Or, (.062, .046)), ("ell", [(.665, .345)], Or, (.062, .046)), ("ell", [(.345, .35)], K, (.030, .030)), ("ell", [(.655, .35)], K, (.030, .030)), ("ell", [(.325, .33)], Wh, (.014, .0105)), ("ell", [(.645, .33)], Wh, (.014, .0105)), ("poly", [(.25, .285), (.43, .33), (.43, .30), (.27, .25)], K), ("poly", [(.75, .285), (.57, .33), (.57, .30), (.73, .25)], K),
           ("poly", [(.40, .44), (.50, .385), (.60, .44), (.57, .57), (.43, .57)], Wh), ("ell", [(.50, .435)], K, (.058, .032)), ("ell", [(.482, .425)], Lt, (.014, .007)), ("line", [(.50, .46), (.50, .50), (.455, .525), (.42, .51)], K, .008), ("line", [(.50, .50), (.56, .525), (.60, .495)], K, .008), ("poly", [(.535, .513), (.565, .517), (.553, .542)], Wh),
           ("line", [(.12, .36), (.13, .12), (.30, .025), (.70, .025), (.87, .12), (.88, .36)], K, .046), ("line", [(.12, .36), (.13, .12), (.30, .025), (.70, .025), (.87, .12), (.88, .36)], Or, .026), ("ell", [(.10, .37)], K, (.085, .082)), ("ell", [(.90, .37)], K, (.085, .082)), ("ell", [(.095, .37)], Or, (.060, .060)), ("ell", [(.905, .37)], Or, (.060, .060)), ("ell", [(.095, .37)], K, (.030, .030)), ("ell", [(.905, .37)], K, (.030, .030)),
           ("line", [(.74, .72), (.88, .80), (.84, .66)], K, .085), ("line", [(.74, .72), (.88, .80), (.84, .66)], Gy, .060), ("poly", [(.76, .44), (.92, .44), (.92, .70), (.76, .70)], K), ("poly", [(.775, .455), (.905, .455), (.905, .685), (.775, .685)], Lt), ("poly", [(.775, .53), (.905, .50), (.905, .61), (.775, .64)], Or), ("poly", [(.80, .44), (.88, .44), (.865, .41), (.815, .41)], K), ("poly", [(.82, .41), (.86, .41), (.86, .375), (.82, .375)], Wh), ("line", [(.77, .625), (.91, .625)], Gy, .030), ("line", [(.77, .665), (.91, .665)], Gy, .030)]
    a = draw(W, H, ops); w = Wall(W, H, 841); d = sdf((a[..., 3] * 255).astype(np.uint8)); w.spray(d + .035 * H + .012 * H * w.slow, (.98, .80, .16), .012 * H, .96, .05 * H); w.spray(d + .008 * H, (.97, .96, .92), 2); sh = cv2.GaussianBlur(a[..., 3], (0, 0), 60); w.put(a[..., 3], a[..., :3] * (1 + .05 * w.n[..., None]) * (.86 + .2 * ss(1, 0, np.mgrid[0:H, 0:W][0] / H)[..., None])); q = 16; yy, xx = np.mgrid[0:H, 0:W].astype(np.float32); dd = np.hypot((xx + yy) % 22.6 - 11.3, (xx - yy) % 22.6 - 11.3); w.put(a[..., 3] * ss(5, 3, dd) * ss(.45, .95, yy / H) * .30, (.03, .03, .05)); w.drips(d, (.98, .80, .16), 10, .1 * H); w.save("raccoon", .3)


def stencils():
    """2 x 1 sheet: pigeon with a cap, falling cat - cut stencil look with bridges and fog"""
    C = 1024; w = Wall(C * 2, C, 861); K = (1, 1, 1); pig = [("poly", [(.20, .62), (.30, .44), (.46, .36), (.60, .40), (.72, .52), (.95, .60), (.80, .66), (.66, .74), (.46, .78), (.30, .74)], K), ("ell", [(.33, .32)], K, (.105, .105)), ("poly", [(.24, .33), (.13, .375), (.25, .39)], K), ("poly", [(.21, .26), (.25, .16), (.40, .155), (.455, .26)], K), ("poly", [(.06, .285), (.25, .245), (.44, .265), (.25, .29)], K), ("line", [(.44, .77), (.43, .90), (.36, .92)], K, .018), ("line", [(.54, .76), (.55, .90), (.48, .92)], K, .018), ("line", [(.30, .46), (.44, .52), (.40, .60)], (0, 0, 0), .0)]
    a = draw(C, C, pig)[..., 3]; cut = draw(C, C, [("ell", [(.305, .315)], K, (.022, .022)), ("line", [(.46, .46), (.62, .52), (.78, .60)], K, .016), ("line", [(.42, .55), (.58, .61), (.72, .655)], K, .016), ("line", [(.38, .64), (.52, .69)], K, .016), ("line", [(.22, .262), (.45, .262)], K, .010)])[..., 3]
    cat = [("poly", [(.36, .44), (.46, .34), (.62, .36), (.74, .48), (.72, .60), (.56, .62), (.42, .58)], K), ("ell", [(.30, .40)], K, (.12, .10)), ("poly", [(.20, .35), (.17, .22), (.28, .31)], K), ("poly", [(.32, .31), (.40, .21), (.41, .35)], K), ("line", [(.42, .56), (.30, .68), (.22, .66)], K, .035), ("line", [(.50, .60), (.46, .76), (.37, .80)], K, .035), ("line", [(.64, .60), (.70, .74), (.63, .81)], K, .035), ("line", [(.72, .54), (.86, .64), (.90, .58)], K, .035), ("line", [(.73, .48), (.86, .36), (.84, .20), (.91, .14)], K, .030)]
    b = draw(C, C, cat)[..., 3]; cutb = draw(C, C, [("ell", [(.255, .385)], K, (.020, .024)), ("ell", [(.335, .385)], K, (.020, .024)), ("line", [(.27, .435), (.30, .45), (.33, .435)], K, .009), ("line", [(.50, .40), (.50, .50)], K, .011), ("line", [(.58, .40), (.58, .50)], K, .011)])[..., 3]
    for i, (m, c, col) in enumerate(((a, cut, (.04, .04, .05)), (b, cutb, (.80, .09, .10)))): d = np.full((C, 2 * C), -999.0, np.float32); d[:, i * C:(i + 1) * C] = sdf(((m * (1 - c)) * 255).astype(np.uint8)); w.spray(d, col, 1.6, .95, 26); w.drips(d, col, 4, .10 * C, (2, 4))
    w.save("stencils", .2)


def posters():
    """4 x 2 sheet of wheat-paste posters with torn edges, wrinkles and glue"""
    cw, ch = 1024, 1448; W, H = cw * 4, ch * 2; sheet = np.zeros((H, W, 4), np.float32); rng = np.random.default_rng(881)
    def page(bg): im = Image.new("RGB", (cw, ch), tuple(int(255 * v) for v in bg)); return im, ImageDraw.Draw(im)
    def mid(d, y, t, font, col, maxw=.88):
        f = font; s = f.size
        while d.textlength(t, font=f) > cw * maxw: s = int(s * .95); f = f.font_variant(size=s)
        d.text((cw / 2, y), t, font=f, fill=col, anchor="ma"); return y + s * 1.18
    K, Wt = (18, 18, 22), (240, 234, 220); P = []
    im, d = page((.93, .30, .12)); mid(d, 60, "DACHSCHADEN", FONT("anton", 210), K); [d.rectangle([90 + i * 72, 900 - h * 6, 150 + i * 72, 1100], fill=K) for i, h in enumerate([34, 60, 22, 80, 46, 95, 30, 70, 52, 26, 64, 40])]; d.ellipse([330, 420, 690, 780], fill=Wt); d.ellipse([385, 475, 635, 725], outline=K, width=18); mid(d, 1130, "LIVE IM 42. STOCK", FONT("anton", 110), Wt); mid(d, 1270, "Lift kaputt. Kein Einlass ohne Anlauf.", FONT("text", 44), K); P.append(im)
    im, d = page((.94, .91, .83)); mid(d, 50, "VERMISST", FONT("anton", 230), K); d.rectangle([180, 360, 844, 900], fill=(190, 186, 176)); d.line([(512, 400), (512, 860)], fill=K, width=14); d.line([(260, 690), (764, 560)], fill=K, width=22); d.ellipse([235, 560, 355, 680], outline=K, width=14); d.ellipse([670, 440, 790, 560], outline=K, width=14); mid(d, 930, "MEIN GLEICHGEWICHT", FONT("anton", 120), (190, 40, 30)); mid(d, 1090, "Zuletzt gesehen: auf einem Rohr", FONT("text", 42), K); mid(d, 1150, "zwischen zwei Hochhäusern.", FONT("text", 42), K); [d.line([(i * 128, 1260), (i * 128, ch)], fill=(140, 135, 125), width=3) for i in range(1, 8)]; P.append(im)
    im, d = page((.06, .10, .22)); d.ellipse([230, 240, 794, 804], fill=(250, 200, 60)); [d.rectangle([x, 1000 - h, x + w_, 1448], fill=(10, 14, 30)) for x, w_, h in ((0, 190, 330), (200, 130, 520), (345, 210, 260), (570, 120, 640), (700, 170, 410), (880, 150, 300))]; mid(d, 50, "NACHTFLUG", FONT("anton", 190), Wt); mid(d, 1190, "JAM / BEATS / BETON", FONT("anton", 104), (250, 200, 60)); mid(d, 1330, "Dach 7, Treppenhaus egal", FONT("text", 46), Wt); P.append(im)
    im, d = page((.10, .62, .58)); [d.polygon([(cw / 2 + math.cos(a) * 1300, 660 + math.sin(a) * 1300), (cw / 2 + math.cos(a + .13) * 1300, 660 + math.sin(a + .13) * 1300), (cw / 2, 660)], fill=(232, 222, 196)) for a in np.arange(0, 6.28, .262)]; d.ellipse([262, 410, 762, 910], fill=K); mid(d, 470, "42", FONT("anton", 330), (232, 222, 196)); d.rectangle([0, 1080, cw, 1330], fill=K); mid(d, 1090, "NICHT NACH UNTEN SEHEN", FONT("anton", 150), (232, 222, 196), .92); P.append(im)
    im, d = page((.95, .80, .15)); mid(d, 70, "WARNUNG", FONT("anton", 240), K); d.polygon([(512, 420), (850, 980), (174, 980)], fill=K); d.polygon([(512, 500), (785, 945), (239, 945)], fill=(242, 204, 38)); d.ellipse([470, 590, 554, 674], fill=K); d.line([(512, 670), (470, 790), (560, 860)], fill=K, width=40); d.line([(480, 720), (390, 700)], fill=K, width=28); d.line([(500, 720), (620, 660)], fill=K, width=28); d.line([(470, 790), (400, 890)], fill=K, width=34); mid(d, 1030, "BODEN ENDET", FONT("anton", 170), K); mid(d, 1230, "PLÖTZLICH", FONT("anton", 170), (190, 40, 30)); P.append(im)
    im, d = page((.90, .88, .84)); d.rectangle([60, 60, 964, 1388], outline=(200, 40, 50), width=26); mid(d, 120, "RUHE!", FONT("anton", 300), (200, 40, 50)); mid(d, 560, "Sehr geehrte Band,", FONT("text", 58), K); mid(d, 660, "es waren 42 schöne Minuten.", FONT("text", 54), K); mid(d, 750, "Trotzdem:", FONT("text", 54), K); mid(d, 860, "30 BESCHWERDEN", FONT("anton", 130), K); mid(d, 1060, "Die Nachbarn, 30 Etagen tiefer", FONT("text", 50), K); P.append(im)
    im, d = page((.96, .55, .68)); [d.rectangle([0, y, cw, y + 34], fill=(30, 26, 60)) for y in range(430, 1000, 68)]; d.ellipse([212, 400, 812, 1000], fill=(250, 240, 226)); d.polygon([(430, 560), (430, 840), (680, 700)], fill=(30, 26, 60)); mid(d, 60, "TAPE No. 7", FONT("anton", 260), (30, 26, 60)); mid(d, 1060, "SNOZ x FLYP x KRUX", FONT("anton", 130), (30, 26, 60)); mid(d, 1230, "nur auf Kassette, nur hier oben", FONT("text", 50), (30, 26, 60)); P.append(im)
    im, d = page((.16, .16, .18)); [d.text((60 + (i % 2) * 40, 40 + i * 200), "KEIN SCHLAF", font=FONT("anton", 190), fill=Wt if i % 3 else (230, 60, 50)) for i in range(7)]; P.append(im)
    for k, im in enumerate(P):
        a = np.asarray(im, np.float32) / 255; n = fbm(1024, 900 + k, 2.0, lo=3, hi=60, py=ch); f = fbm(1024, 920 + k, .5, lo=100, py=ch); cr = np.abs(fbm(1024, 940 + k, 2.2, lo=3, hi=30, py=ch)); yy, xx = np.mgrid[0:ch, 0:cw].astype(np.float32); e = np.minimum(np.minimum(xx, cw - xx), np.minimum(yy, ch - yy)); lum = a.mean(-1)
        a = lerp(a, rgb(.80, .78, .72), .16 + .08 * ss(0, 2, n)[..., None]); a *= (1 + .035 * f)[..., None]; a *= 1 - .24 * ss(.06, 0, cr)[..., None]; a = lerp(a, rgb(.88, .86, .80), .7 * (ss(.02, .0, cr) * ss(0, 1.5, n))[..., None])
        rag = e - 14 - 7 * f - 5 * n; cx, cy = (0 if k % 2 else cw), (0 if k % 3 else ch); tear = np.hypot((xx - cx) * (.9 + .2 * (k % 2)), yy - cy) - rng.uniform(120, 420) - 60 * n - 9 * f; al = ss(-1, 1.5, np.minimum(rag, tear)); white = ss(16, 4, tear) * (tear > -2); a = lerp(a, rgb(.92, .91, .88), white[..., None]); r, c = divmod(k, 4); sheet[r * ch:(r + 1) * ch, c * cw:(c + 1) * cw] = np.dstack([a, al])
    S.png(f"{OUT}/posters.png", sheet); print("posters", W, H)


def stickers():
    """4 x 4 sheet of stickers"""
    C = 256; sheet = np.zeros((4 * C, 4 * C, 4), np.float32); T = [("DS", (230, 60, 40)), ("42", (20, 20, 24)), ("OBEN", (20, 130, 128)), ("HI", (245, 190, 30)), ("SNOZ", (240, 120, 170)), ("KRUX", (30, 30, 36)), ("NO\nELEVATOR", (200, 40, 40)), ("SCHWINDEL\nFREI", (40, 70, 160)), ("FLYP", (250, 250, 245)), ("BITTE\nNICHT\nWINKEN", (245, 190, 30)), ("TAPE 7", (150, 60, 170)), ("LUFT", (110, 190, 230)), ("DACH\nSCHADEN", (20, 20, 24)), ("ZEPP", (60, 160, 80)), ("MOKK", (230, 110, 40)), ("HELLO\nI AM\nUP HERE", (210, 40, 60))]
    for k, (t, c) in enumerate(T):
        im = Image.new("RGBA", (C * 4, C * 4), (0, 0, 0, 0)); d = ImageDraw.Draw(im); m = 60; lum = sum(c) / 3; fg = (245, 240, 230) if lum < 170 else (20, 20, 24)
        if k % 3 == 0: d.ellipse([m, m, C * 4 - m, C * 4 - m], fill=(250, 248, 240)); d.ellipse([m + 36, m + 36, C * 4 - m - 36, C * 4 - m - 36], fill=c)
        else: y = 220 if k % 3 == 1 else 130; d.rounded_rectangle([m, y, C * 4 - m, C * 4 - y], 70, fill=(250, 248, 240)); d.rounded_rectangle([m + 34, y + 34, C * 4 - m - 34, C * 4 - y - 34], 44, fill=c)
        s = 420
        while max(d.textlength(q, font=FONT("anton", s)) for q in t.split("\n")) > 660 or s * 1.25 * len(t.split("\n")) > (560 if k % 3 == 1 else 640): s -= 12
        d.multiline_text((C * 2, C * 2 - s * .12), t, font=FONT("anton", s), fill=fg, anchor="mm", align="center", spacing=int(s * .05)); a = np.asarray(im.resize((C, C), Image.LANCZOS), np.float32) / 255; n = fbm(C, 960 + k, 1.8, lo=3, py=C); a[..., :3] *= (1 + .05 * n)[..., None]; a[..., 3] *= 1 - .9 * ss(1.35, 1.6, n); r, q = divmod(k, 4); sheet[r * C:(r + 1) * C, q * C:(q + 1) * C] = a
    S.png(f"{OUT}/stickers.png", sheet); print("stickers")


SUN = dict(cloud=((.07, .10, .22), (.10, .30, .42)), key=(.98, .95, .88), line=(.03, .03, .05), block=((.10, .42, .48), (.03, .14, .20)), fill=((1, .90, .30), (1, .50, .12), (.90, .12, .30)), pat=(1, .95, .70)); ICE = dict(cloud=((.98, .62, .16), (.88, .22, .30)), key=(.05, .05, .09), line=(.03, .03, .06), block=((.96, .94, .88), (.55, .52, .60)), fill=((.72, .98, .95), (.10, .62, .86), (.16, .16, .55)), pat=(.95, 1, 1))
ACID = dict(cloud=((.12, .10, .14), (.25, .12, .30)), key=(.95, .30, .62), line=(.03, .03, .05), block=((.55, .10, .42), (.18, .03, .18)), fill=((.95, 1, .45), (.45, .90, .22), (.03, .45, .32)), pat=(.05, .28, .22))
def court():
    """half a basketball court, 12.2 x 10.6 m, painted on the pavers years ago; the hoop is at the lower edge"""
    W, H = 2048, 1780; m = W / 12.2; w = Wall(W, H, 801); yy, xx = np.mgrid[0:H, 0:W].astype(np.float32); X, Y = (xx - W / 2) / m + .1, (H - yy) / m; q = .02 * w.n + .03 * w.slow
    box = lambda x0, x1, y0, y1: np.minimum(np.minimum(X - x0, x1 - X), np.minimum(Y - y0, y1 - Y)) + q; ln = lambda d, t=.05: ss(t + .012, t - .012, np.abs(d - q * .3))
    w.put(ss(0, .04, box(-5.7, 5.7, .15, 10.3)), (.155, .30, .29), .92); w.put(ss(0, .03, box(-2.45, 2.45, .15, 5.95)), (.47, .17, .11), .95)
    r = np.hypot(X, Y - 5.95); w.put(ss(0, .03, 1.8 - r) * (Y > 5.95), (.47, .17, .11), .95); rim = np.hypot(X, Y - 1.0); L_ = np.zeros_like(X)
    for d, k in ((box(-5.7, 5.7, .15, 10.3), 1), (box(-2.45, 2.45, .15, 5.95), 1), (r - 1.8, Y > 5.95), (r - 1.8, (Y <= 5.95) & (np.sin(np.arctan2(X, Y - 5.95) * 14) > 0)), (rim - 5.15, (Y > 1.0)), (rim - 1.25, Y > 1.0)): L_ = np.maximum(L_, ln(d) * k)
    w.put(L_, (.80, .78, .71), .95); c, f, lw, lh = None, None, 0, 0
    lay = layout("OBEN", W, H, (.33, .67, .16, .30), .02, np.random.default_rng(5), .02, 2, .05, .05); d = sdf(fill((H, W), [p for c, f, lw, lh in lay for st in G[c] for p in ribbon(f(st), .34 * m, .08 * m)])); w.spray(d, (.82, .70, .30), 3, .95)
    step = np.exp(-((X - 1.5) ** 2 / 9 + (Y - 4) ** 2 / 14)); s_ = fbm(W, 815, 1.3, lo=10, hi=500, py=H); w.a *= 1 - .78 * ss(.9 - .7 * step, 1.9 - .8 * step, s_); w.save("court", .45)


SETS = dict(court=court, piece_oben=lambda: piece("piece_oben", "OBEN", 4096, 2048, SUN, 701, box=(.06, .94, .24, .74), over=-.09), piece_mokk=lambda: piece("piece_mokk", "MOKK", 2048, 1024, ICE, 711, pattern="drip"), piece_zepp=lambda: piece("piece_zepp", "ZEPP", 2048, 1024, ACID, 721, pattern="crack"), throw_snoz=lambda: throwup("throw_snoz", "SNOZ", 2048, 1024, (.96, .95, .91), (.03, .03, .05), 731, sh=(.85, .12, .16)), throw_flyp=lambda: throwup("throw_flyp", "FLYP", 2048, 1024, (.98, .60, .76), (.10, .08, .30), 741, key=(.98, .96, .90)),
            throw_oben=lambda: throwup("throw_oben", "OBEN", 2048, 1024, (.74, .77, .80), (.02, .02, .03), 751, over=.10), chrome_krux=lambda: chrome("chrome_krux", "KRUX", 2048, 1024, (.10, .34, .86), 761), roller_dach=lambda: roller("roller_dach", "DACHSCHADEN", 4096, 1024, (.95, .94, .90), 771, sub=(.86, .11, .10)), roller_angst=lambda: roller("roller_angst", "HÖHENANGST", 4096, 1024, (.05, .05, .06), 781, box=(.02, .98, .26, .92)), tags=tags, extinguisher=extinguisher, raccoon=raccoon, stencils=stencils, posters=posters, stickers=stickers)
if __name__ == "__main__":
    for n in sys.argv[1:] or SETS: t = time.time(); SETS[n](); print(f"   {time.time() - t:.0f} s", flush=True)
