"""Backdrop textures: rt_facade (2048 x 4096, eight bands of 8 floors x 32 bays, 1 cell = 3.6 m = 64 px, plus window light) and
rt_street (2048 x 1536, road strip, junction, paving, grass, leaves).  python3 roof_tex4.py [facade|street]"""
import sys; sys.path.insert(0, "/home/claude/game/blender")
from roof_tex import *
def facade():
    W, H1, c = 2048, 512, 64; y, x = np.mgrid[0:H1, 0:W].astype(np.float32); ix, iy = (x // c).astype(int), (y // c).astype(int); px, py = x % c, y % c           # py 0 = top of the storey
    F = lambda s, b=2., **k: fb(s, b, px=W, py=H1, **k); col, hgt, ro, me, em, tl = [], [], [], [], [], []
    def band(seed, mu, sp_, mull, wall, glass, lit, deep, gr=.07, gm=.75, wr=.8, wm=0., split=1, rib=False):
        """mu = mullion half width px, sp_ = (top, bottom) solid part of the storey in px"""
        r = np.random.default_rng(seed); k1, k2, k3, k4 = [r.random((8, 32)).astype(np.float32)[iy, ix] for _ in range(4)]; q = np.abs((px % (c / split)) - c / split / 2) if split > 1 else np.abs(px - c / 2)
        side = (c / split / 2 - q); win = ((side > mu) if not rib else np.ones_like(px, bool)) & (py > sp_[0]) & (py < c - sp_[1]); big = F(seed + 1, 2.4); mid = F(seed + 2, 1.7, lo=6); run = F(seed + 3, 1.6, ay=12, lo=4)
        cw = np.asarray(wall, np.float32) * (1 + .05 * mid + .03 * big)[..., None]; cw = mixc(cw, cw * .62, .45 * st(run, .3, 2.6)); cw = cw * np.where((py > c - sp_[1]) & (py < c - sp_[1] + 3), .72, 1)[..., None]
        cg = np.asarray(glass, np.float32) * (.88 + .26 * k1)[..., None]; blind = (k2 > .80) & (py < sp_[0] + (c - sum(sp_)) * (.25 + .7 * k3)); cg = mixc(cg, rgb(206, 200, 186), .62 * blind); sl = np.clip((py - sp_[0]) / 7, 0, 1); cg = cg * (.55 + .45 * sl)[..., None]
        fl = ((side < mu + 1.6) & (side > mu)) if not rib else (q > c / 2 - 1.2); cg = mixc(cg, rgb(*mull), .8 * fl)
        C = np.where(win[..., None], cg, cw); hh = np.where(win, -deep, 0.) * 1.; hh = bl(hh.astype(np.float32), .8); L = win & (k4 < lit) & ~blind; warm = np.where((k1 > .35)[..., None], rgb(255, 214, 156), rgb(226, 236, 255)); E = np.where(L[..., None], warm * (.35 + .5 * k3 + .35 * (py < sp_[0] + 9))[..., None], 0)
        col.append(C); hgt.append(hh); ro.append(np.where(win & ~blind, gr, np.where(win, .30, wr + .05 * mid))); me.append(np.where(win & ~blind, gm, wm)); em.append(E); tl.append((np.where(win, (k3 - .5), 0), np.where(win, (k1 - .5), 0))); return win, px, py
    G = lambda *v: rgb(*v)
    band(700, 1.5, (1, 9), (150, 156, 160), G(70, 84, 94), G(112, 138, 156), .05, 40, split=2, wr=.25, wm=.6)                                 # 0 blue curtain wall
    band(710, 3, (2, 12), (60, 54, 48), G(74, 66, 58), G(96, 88, 80), .06, 160, split=2, wr=.45, wm=.5)                                       # 1 bronze, fins
    band(720, 0, (10, 19), (120, 124, 126), G(206, 203, 196), G(80, 98, 110), .06, 220, rib=True)                                             # 2 white ribbons
    band(730, 11, (12, 13), (80, 82, 84), G(176, 170, 160), G(74, 88, 98), .07, 420)                                                          # 3 stone grid
    w, _, _ = band(740, 17, (14, 20), (226, 224, 216), G(150, 92, 72), G(70, 80, 88), .08, 240)                                               # 4 brick
    a = st(np.abs((y % 5.33) - 2.6), 2.0, 2.6) * (~w); col[4] = col[4] * (1 + .05 * F(745, 1., lo=60))[..., None] * (1 - .10 * a)[..., None]
    w, qx, qy = band(750, 5, (6, 4), (210, 210, 206), G(214, 211, 204), G(78, 92, 102), .09, 900)                                             # 5 balconies: white slab edge, glass rail
    rail = w & (qy > 38); col[5] = np.where(rail[..., None], col[5] * .55 + rgb(150, 172, 176) * .45, col[5]); hgt[5] = np.where(rail, 0, hgt[5])
    band(760, 6, (1, 5), (222, 224, 224), G(218, 220, 220), G(118, 150, 150), .05, 380, split=2, wr=.4, wm=.3)                                # 6 white fins, green glass
    # 7: gravel roof | bitumen roof | plant louvres | plain cladding, 512 px = 28.8 m each
    mid = F(771, 1.7, lo=6); fine = F(772, .8, lo=120); big = F(773, 2.3, lo=3); pud = st(big + .3 * mid, .5, 1.6); C = full(rgb(164, 158, 148), W, H1) * (1 + .09 * fine + .05 * mid)[..., None]; C = mixc(C, rgb(96, 92, 84), .5 * pud); h = .0 * mid; R_ = .92 - .1 * pud; M_ = 0 * mid
    s = (x >= 512) & (x < 1024); seam = np.abs((x % 32) - 16) < .8; b = full(rgb(104, 106, 108), W, H1) * (1 + .06 * mid + .03 * fine)[..., None]; b = mixc(b, rgb(60, 62, 64), .7 * seam); b = mixc(b, rgb(146, 142, 132), .45 * pud); C[s] = b[s]; R_[s] = (.72 + .15 * pud)[s]
    s = (x >= 1024) & (x < 1536); t = (y % 8) / 8; b = full(rgb(150, 154, 158), W, H1) * (.40 + .60 * t)[..., None] * (1 + .04 * mid)[..., None]; b = b * np.where(np.abs((x % 64) - 32) < 1.5, .6, 1)[..., None]; C[s] = b[s]; h[s] = (90 * t)[s]; R_[s] = .5; M_[s] = .5
    s = x >= 1536; sm = (np.abs((x % 32) - 16) < .7) | (np.abs((y % 64) - 32) < .7); b = full(rgb(190, 190, 186), W, H1) * (1 + .03 * mid)[..., None]; b = mixc(b, rgb(80, 82, 84), .7 * sm); C[s] = b[s]; R_[s] = .6
    col.append(C); hgt.append(h); ro.append(R_); me.append(M_); em.append(np.zeros((H1, W, 3), np.float32)); z = np.zeros((H1, W), np.float32); tl.append((z, z))
    S_ = lambda L: np.concatenate([np.asarray(v, np.float32) for v in L], 0); C, H, R_, M_, E = map(S_, (col, hgt, ro, me, em)); tx, ty = S_([t[0] for t in tl]), S_([t[1] for t in tl]); mm = 3600 / 64
    dx = (np.roll(H, -1, 1) - np.roll(H, 1, 1)) / (2 * mm); dy = (np.roll(H, -1, 0) - np.roll(H, 1, 0)) / (2 * mm); n = np.stack([np.clip(-dx, -1.5, 1.5) + tx * .018, np.clip(dy, -1.5, 1.5) + ty * .018, np.ones_like(dx)], -1); n /= np.linalg.norm(n, axis=-1, keepdims=True)
    ao = 1 - np.clip((bl(H, 5) - H) / 700, 0, .55); w = lambda f, a, sz, *o: cv2.imwrite(f"{OUT}/{f}", cv2.resize((np.clip(a, 0, 1) * 255 + .5).astype(np.uint8)[..., ::-1], sz, interpolation=cv2.INTER_AREA) if sz else (np.clip(a, 0, 1) * 255 + .5).astype(np.uint8)[..., ::-1], *o); J = [cv2.IMWRITE_JPEG_QUALITY, 93]
    w("rt_facade_color.jpg", C, None, J); w("rt_facade_normal.png", n * .5 + .5, None); w("rt_facade_orm.jpg", np.stack([ao, np.clip(R_, .05, 1), M_], -1), (1024, 2048), J); w("rt_facade_emit.jpg", E, (1024, 2048), J)
    m = json.load(open(META)); m["rt_facade"] = dict(color="rt_facade_color.jpg", normal="rt_facade_normal.png", orm="rt_facade_orm.jpg", uv_m=115.2, uv_y=230.4); json.dump(m, open(META, "w"), indent=1)
def street():
    W, H = 2048, 1536; y, x = np.mgrid[0:H, 0:W].astype(np.float32); F = lambda s, b=2., **k: fb(s, b, px=W, py=H, **k); mid, fine, big = F(801, 1.7, lo=8), F(802, .8, lo=150), F(803, 2.3, lo=3); C = np.zeros((H, W, 3), np.float32); h = np.zeros((H, W), np.float32); R_ = np.full((H, W), .88, np.float32)
    asp = full(rgb(84, 85, 88), W, H) * (1 + .05 * mid + .05 * fine + .04 * big)[..., None]; asp = mixc(asp, rgb(58, 59, 61), .55 * st(F(804, 2., lo=4), 1.3, 1.5)); white = rgb(206, 206, 200); wear = .85 - .35 * st(F(805, 1.2, lo=30), .5, 1.6)
    s = y < 512; X = x / W * 72; Y = y / 512 * 22; c = asp.copy(); lane = np.zeros_like(x)                                    # road: kerb parking 2.4 m, 2 lanes each way
    for a in (2.6, 19.4): lane = np.maximum(lane, (np.abs(Y - a) < .07) * (X > 9) * (X < 63))
    for a in (6.8, 15.2): lane = np.maximum(lane, (np.abs(Y - a) < .08) * ((X % 6) < 3) * (X > 8) * (X < 64))
    for a in (10.85, 11.15): lane = np.maximum(lane, (np.abs(Y - a) < .06) * (X > 7) * (X < 65))
    for a, lo, hi in ((6.0, 0., 11.), (65.6, 11., 22.)): lane = np.maximum(lane, (X > a) * (X < a + .45) * (Y > lo) * (Y < hi))
    for a in (1.6, 67.2): lane = np.maximum(lane, (X > a) * (X < a + 3.2) * ((Y % 1.1) < .55) * (Y > .5) * (Y < 21.5))
    for ly in (4.7, 9., 13., 17.3): c = mixc(c, rgb(64, 65, 67), .30 * np.exp(-((np.abs(Y - ly) - .8) / .35) ** 2))
    c = mixc(c, white, lane * wear); C[s] = c[s]; s = (y >= 512) & (y < 1024)
    def reg(x0, y0): return (x >= x0) & (x < x0 + 512) & (y >= y0) & (y < y0 + 512)
    q = reg(0, 512); C[q] = mixc(asp, rgb(66, 67, 69), .35 * st(big, 0, 1.5))[q]
    q = reg(512, 512); u, v = (x % 32), ((y + 16 * ((x // 32) % 2)) % 32); t = np.minimum(np.minimum(u, 32 - u), np.minimum(v, 32 - v)); c = full(rgb(168, 163, 154), W, H) * (1 + .05 * mid + .04 * fine)[..., None] * (.9 + .16 * ((np.sin((x // 32) * 12.9 + (y // 32) * 78.2) * 43758) % 1))[..., None]; c = mixc(c, rgb(96, 92, 86), .6 * (t < 1.2)); C[q] = c[q]
    q = reg(1024, 512); c = mixc(full(rgb(86, 108, 58), W, H), rgb(126, 128, 74), .6 * st(mid, -.6, 1.6)) * (1 + .12 * fine)[..., None]; C[q] = c[q]
    q = reg(1536, 512); i, e, r_ = voro(2600, 811, 512, 512); c = mixc(full(rgb(58, 84, 40), 512, 512), rgb(104, 130, 62), r_[i][..., 0]) * (.42 + .58 * st(e, 0, 7))[..., None]; C[512:1024, 1536:2048] = c; h[512:1024, 1536:2048] = st(e, 0, 8) * 120
    q = reg(0, 1024); C[q] = (full(rgb(226, 226, 224), W, H) * (1 + .01 * mid)[..., None])[q]; R_[q] = .32
    q = reg(512, 1024); lane = ((x % 64) < 2.2) * (((y - 1024) % 256) < 120); C[q] = mixc(asp * 1.06, white, lane * .8)[q]
    q = reg(1024, 1024); g = np.minimum(np.abs((x % 128) - 64), np.abs((y % 128) - 64)); c = full(rgb(182, 176, 166), W, H) * (1 + .04 * mid + .03 * fine)[..., None]; c = mixc(c, rgb(122, 116, 108), .8 * (g < 3)); c = mixc(c, rgb(104, 98, 90), .3 * st(big, .3, 2)); C[q] = c[q]
    q = reg(1536, 1024); C[q] = (full(rgb(28, 34, 38), W, H))[q]; R_[q] = .08
    save("rt_street", C, h + .0 * mid, R_, 0, 28.8, ao=np.ones_like(h), uv_y=21.6)
if __name__ == "__main__":
    cv2.setNumThreads(1)
    for k in sys.argv[1:] or ("facade", "street"): globals()[k](); print(k, flush=True)
