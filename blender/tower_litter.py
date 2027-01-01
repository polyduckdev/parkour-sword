"""Loose things and marks on the roofs: assets/textures/decals/litter.png, 4 x 2 cells of 512 px (colour + alpha).
0 leaves, 1 paper, 2 crack mended with tar, 3 bottle caps and butts, 4 spilled paint, 5 tyre marks, 6 rust, 7 chalk.   python3 blender/tower_litter.py"""
import math, os, sys
import numpy as np, cv2
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import surface_tex as S
from surface_tex import fbm, ss
C, K = 512, 3; rng = np.random.default_rng(41)


class Cell:
    def __init__(s): s.c = np.zeros((C * K, C * K, 3), np.float32); s.a = np.zeros((C * K, C * K), np.float32)
    def put(s, m, col, op=1.0): m = np.clip(m * op, 0, 1)[..., None]; s.c += (np.asarray(col, np.float32) - s.c) * m; s.a += (1 - s.a) * m[..., 0]
    def mask(s, polys): m = np.zeros(s.a.shape, np.uint8); [cv2.fillPoly(m, [np.round(np.array(p) * C * K * 16).astype(np.int32)], 255, cv2.LINE_AA, 4) for p in polys]; return m / 255.0
    def shadow(s, m, d=5, op=.45): w = np.float32([[1, 0, d * .8], [0, 1, d]]); q = cv2.GaussianBlur(cv2.warpAffine(m.astype(np.float32), w, m.shape[::-1]), (0, 0), d * .7); s.put(q * (1 - np.clip(m, 0, 1)), (.02, .02, .02), op)
    def thing(s, polys, col, d=5): m = s.mask(polys); s.shadow(m, d); s.put(m, col); return m
    def done(s):
        known = (s.a > .02).astype(np.float32); w = cv2.GaussianBlur(known, (0, 0), 12); bl = cv2.GaussianBlur(s.c * known[..., None], (0, 0), 12) / np.maximum(w, 1e-3)[..., None]; c = np.where(known[..., None] > 0, s.c, bl); y, x = np.mgrid[0:C * K, 0:C * K] / (C * K) * 2 - 1; s.a *= 1 - ss(.90, .99, np.maximum(abs(x), abs(y))); return cv2.resize(np.dstack([c, s.a]), (C, C), interpolation=cv2.INTER_AREA)


def spot(r=.40): a = rng.uniform(0, 6.283); q = r * math.sqrt(rng.random()); return .5 + q * math.cos(a), .5 + q * math.sin(a)
def rot(P, x, y, a, k=1.0): c, s = math.cos(a), math.sin(a); return [(x + k * (px * c - py * s), y + k * (px * s + py * c)) for px, py in P]


def leaves():
    s = Cell(); leaf = [(0, -1), (.25, -.55), (.62, -.5), (.45, -.15), (.75, .2), (.3, .3), (.1, .75), (0, 1), (-.1, .75), (-.3, .3), (-.75, .2), (-.45, -.15), (-.62, -.5), (-.25, -.55)]; oval = [(.42 * math.sin(t), -math.cos(t)) for t in np.linspace(0, 6.283, 14)]
    for _ in range(85):
        x, y = spot(.44); k = rng.uniform(.012, .026); a = rng.uniform(0, 6.283); col = np.array([(.36, .20, .07), (.45, .29, .08), (.22, .14, .07), (.30, .31, .10), (.42, .13, .05)][rng.integers(5)]) * rng.uniform(.5, 1.0); s.thing([rot(leaf if rng.random() < .6 else oval, x, y, a, k)], col, 4); s.put(s.mask([rot([(-.04, -.9), (.04, -.9), (.03, 1.3), (-.03, 1.3)], x, y, a, k)]), col * .55)
    for _ in range(40): x, y = spot(.45); a = rng.uniform(0, 3); s.thing([rot([(-.02, -.002), (.02, -.001), (.02, .001), (-.02, .002)], x, y, a, rng.uniform(.4, 1.2))], (.13, .10, .07), 2)
    return s.done()


def paper():
    s = Cell()
    for i, (x, y, w, h, a) in enumerate(((.38, .36, .15, .21, .3), (.64, .55, .15, .21, -.8), (.30, .70, .07, .10, 1.2), (.70, .25, .07, .10, .5), (.52, .82, .09, .05, 2.2))):
        base = [(.66, .64, .58), (.60, .58, .53), (.70, .46, .10), (.60, .58, .52), (.55, .10, .08)][i]; q = [(-w, -h), (0, -h * 1.03), (w, -h * .96), (w * 1.02, h), (0, h * .97), (-w, h)]; q = [(px / 2, py / 2) for px, py in q]; s.thing([rot(q, x, y, a)], base, 7); s.put(s.mask([rot([(w * .0, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (0, h / 2)], x, y, a)]), np.array(base) * .86)
        ink = (.10, .10, .11) if i != 2 else (.15, .05, .05); L = []
        if i < 2:
            L.append([(-w * .42, -h * .44), (w * .42, -h * .44), (w * .42, -h * .34), (-w * .42, -h * .34)]); L.append([(-w * .42, -h * .28), (-w * .04, -h * .28), (-w * .04, 0), (-w * .42, 0)])
            for c0 in (-.42, .04):
                for k in range(16): yy = -h * .28 + k * h * .045; L.append([(w * c0, yy), (w * (c0 + .38 * rng.uniform(.75, 1)), yy), (w * (c0 + .38), yy + h * .016), (w * c0, yy + h * .016)]) if c0 > 0 or yy > .02 * h else None
        else: L += [[(-w * .36, -h * .36), (w * .36, -h * .36), (w * .36, -h * .1), (-w * .36, -h * .1)], [(-w * .36, 0), (w * .2, 0), (w * .2, h * .08), (-w * .36, h * .08)], [(-w * .36, h * .18), (w * .3, h * .18), (w * .3, h * .26), (-w * .36, h * .26)]]
        s.put(s.mask([rot(q, x, y, a) for q in L]), ink, .8)
    n = fbm(C * K, 5, 1.6, lo=3, hi=90); s.c *= (1 + .12 * n)[..., None]; return s.done()


def crack():
    s = Cell(); P = [(.04, .5)]; x, y = .04, .5
    while x < .96: x += rng.uniform(.015, .04); y += rng.uniform(-.022, .022) + (.5 - y) * .1; P.append((x, y))
    def line(P, w, col, op, soft=0): m = np.zeros(s.a.shape, np.uint8); cv2.polylines(m, [np.round(np.array(P) * C * K * 16).astype(np.int32)], False, 255, int(w * C * K), cv2.LINE_AA, 4); m = m / 255.0; m = cv2.GaussianBlur(m, (0, 0), soft) if soft else m; s.put(m, col, op); return m
    n = fbm(C * K, 6, 1.8, lo=6, hi=200); d = np.zeros(s.a.shape, np.uint8); cv2.polylines(d, [np.round(np.array(P) * C * K).astype(np.int32)], False, 255, 1); dist = cv2.distanceTransform(255 - d, cv2.DIST_L2, 5) / (C * K); w = .028 + .008 * n; s.put(ss(0, .004, w - dist), (.022, .022, .025), .96); s.put(ss(0, .003, .004 + .002 * n - abs(dist - w * .55)) * ss(.3, 1.2, n), (.10, .10, .11), .5)
    for i in (5, 11, 18, 24):
        if i < len(P): x, y = P[i]; a = rng.choice((-1, 1)) * rng.uniform(.7, 1.3); Q = [(x, y)]; [Q.append((Q[-1][0] + .028 * math.cos(a) + rng.uniform(-.008, .008), Q[-1][1] + .028 * math.sin(a) + rng.uniform(-.008, .008))) for _ in range(rng.integers(3, 9))]; line(Q, .005, (.02, .02, .02), .85)
    return s.done()


def caps():
    s = Cell()
    for _ in range(26):
        x, y = spot(.42); a = rng.uniform(0, 6.283); k = rng.uniform(.010, .013); col = np.array([(.55, .52, .45), (.45, .05, .04), (.06, .14, .32), (.55, .38, .06), (.07, .22, .10)][rng.integers(5)]); s.thing([[(x + k * (1 + .10 * (i % 2)) * math.cos(i * math.pi / 16), y + k * (1 + .10 * (i % 2)) * math.sin(i * math.pi / 16)) for i in range(32)]], col * .55, 4); s.put(s.mask([[(x + .74 * k * math.cos(t), y + .74 * k * math.sin(t)) for t in np.linspace(0, 6.283, 20)]]), col)
    for _ in range(60): x, y = spot(.44); a = rng.uniform(0, 6.283); s.thing([rot([(-.014, -.004), (.014, -.004), (.014, .004), (-.014, .004)], x, y, a)], (.60, .58, .53), 3); s.put(s.mask([rot([(.004, -.0042), (.014, -.0042), (.014, .0042), (.004, .0042)], x, y, a)]), (.55, .32, .10)); s.put(s.mask([rot([(-.015, -.004), (-.011, -.004), (-.011, .004), (-.015, .004)], x, y, a)]), (.06, .05, .05))
    for _ in range(50): x, y = spot(.45); s.thing([rot([(-.006, -.004), (.005, -.006), (.007, .004), (-.003, .006)], x, y, rng.uniform(0, 6))], np.full(3, rng.uniform(.15, .45)), 2)
    for _ in range(14): x, y = spot(.35); k = rng.uniform(.01, .03); s.thing([rot([(-.5, -.4), (.6, -.2), (.1, .7)], x, y, rng.uniform(0, 6), k)], (.05, .12, .06), 3)
    return s.done()


def paint():
    s = Cell(); n = fbm(C * K, 8, 2.0, lo=2, hi=60); g = np.mgrid[0:C * K, 0:C * K].astype(np.float32) / (C * K); W = np.random.default_rng(3)
    for (x, y, r), col in (((.40, .46, .20), (.05, .42, .46)), ((.62, .62, .14), (.80, .12, .30)), ((.68, .32, .08), (.85, .55, .05))):
        d = np.hypot(g[1] - x, g[0] - y); a = np.arctan2(g[0] - y, g[1] - x); R = r * (1 + .16 * n + .12 * np.sin(a * 5 + x * 30) + .08 * np.sin(a * 9 + y * 20)); m = ss(0, .006, R - d); s.put(m, col, .94); s.put(ss(0, .004, .008 - abs(R - d - .010)), np.array(col) * .6, .5)
        for _ in range(46): q = W.uniform(0, 6.283); l = r * (1.1 + W.exponential(.5)); k = W.uniform(.002, .011) * max(.2, 1.6 - l / r * .5); e = [(k * (1 + 1.2 * W.random()) * math.cos(t), k * math.sin(t)) for t in np.linspace(0, 6.283, 14)]; s.put(s.mask([rot(e, x + l * math.cos(q), y + l * math.sin(q), q)]), col, .92)
    for i in range(7): f = i / 6; s.put(s.mask([rot([(-.022, -.009), (.006, -.010), (.022, -.006), (.022, .006), (.006, .010), (-.022, .009)], .18 + f * .66, .90 - f * .10 + .018 * (-1) ** i, -.15, 1.25)]) * ss(-1.2, .8, n), (.05, .42, .46), .8 - .1 * i)
    s.a *= 1 - .5 * ss(.9, 1.8, fbm(C * K, 9, 1.4, lo=20, hi=500)); return s.done()


def tyres():
    s = Cell(); n = fbm(C * K, 11, 1.2, lo=20, hi=500); y, x = np.mgrid[0:C * K, 0:C * K].astype(np.float32) / (C * K)
    for off, k, op in ((.40, .10, .75), (.56, .10, .75), (.47, -.22, .4)): c = off + k * (x - .5) ** 2 * 2 + .03 * np.sin(x * 5 + off * 9); d = np.abs(y - c); tread = .55 + .45 * (np.sin((x * 90 + d * 60) * 2 * np.pi) > -.2); m = ss(0, .006, .032 - d) * tread * ss(.03, .25, x) * (1 - ss(.75, .97, x)) * ss(-1.6, .6, n); s.put(m, (.015, .015, .017), op)
    return s.done()


def rust():
    s = Cell(); g = np.mgrid[0:C * K, 0:C * K].astype(np.float32) / (C * K); n = fbm(C * K, 12, 1.9, lo=3, hi=200)
    for x, y, r in ((.5, .5, .20), (.30, .66, .07), (.70, .34, .09)): d = np.hypot(g[1] - x, g[0] - y) * (1 + .18 * n); s.put(np.exp(-(d / r) ** 2) * (.5 + .3 * n), (.24, .10, .035), .8); s.put(np.exp(-((d - r * 1.05) / .012) ** 2), (.20, .09, .04), .45)
    return s.done()


def chalk():
    s = Cell(); m = np.zeros(s.a.shape, np.uint8); Q = lambda P: np.round(np.array(P) * C * K * 16).astype(np.int32); line = lambda P, w=.010, closed=False: cv2.polylines(m, [Q(P)], closed, 255, int(w * C * K), cv2.LINE_AA, 4); ell = lambda x, y, a, b, t0=0, t1=6.283: line([(x + a * math.cos(t), y + b * math.sin(t)) for t in np.linspace(t0, t1, 30)])
    ell(.5, .40, .26, .24, 2.45, 6.97); line([(.30, .55), (.34, .62), (.36, .74), (.64, .74), (.66, .62), (.70, .55)]); ell(.40, .44, .065, .07); ell(.60, .44, .065, .07); line([(.50, .53), (.47, .59), (.53, .59)], closed=True)                 # a skull with a crown
    for i in range(1, 5): line([(.36 + i * .056, .66), (.36 + i * .056, .74)], .007)
    line([(.30, .20), (.27, .05), (.40, .13), (.50, .03), (.60, .13), (.73, .05), (.70, .20)]); line([(.10, .90), (.30, .84), (.30, .94), (.52, .84), (.52, .93), (.90, .86)], .008)
    n = fbm(C * K, 14, .6, lo=60); big = fbm(C * K, 15, 1.8, lo=3, hi=60); s.put(m / 255.0 * ss(-1.0, .5, n + .3 * big), (.78, .77, .72), .85); s.put(cv2.GaussianBlur(m / 255.0, (0, 0), 14), (.7, .7, .66), .16); return s.done()


if __name__ == "__main__":
    t = [f() for f in (leaves, paper, crack, caps, paint, tyres, rust, chalk)]; im = np.vstack([np.hstack(t[:4]), np.hstack(t[4:])]); rgb_, a = im[..., :3], im[..., 3:]; srgb = np.where(rgb_ < .0031, rgb_ * 12.92, 1.055 * np.maximum(rgb_, 1e-6) ** (1 / 2.4) - .055); o = os.path.join(S.ROOT, "assets/textures/decals/litter.png"); cv2.imwrite(o, (np.clip(np.dstack([srgb[..., ::-1], a]), 0, 1) * 255 + .5).astype(np.uint8)); print(o, os.path.getsize(o))
