"""Textures of the hang-out props: rt_fabric (upholstery, 0.5 m, 1024 px) and the atlas rt_hang (2 x 2 m, 2048 px, alpha):
chain link, boombox front, spray can labels, canvas shoe, tyre tread and sidewall, mattress ticking, stickers.  python3 roof_tex3.py [fabric|hang]"""
import sys; sys.path.insert(0, "/home/claude/game/blender")
from roof_tex import *
from PIL import Image, ImageDraw, ImageFont
def _font(s, mono=False): return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans" + ("Mono" if mono else "") + "-Bold.ttf", int(s))
def fabric():
    n = 1024; y, x = np.mgrid[0:n, 0:n].astype(np.float32); F = lambda s, b=2., **k: fb(s, b, px=n, **k)
    u = (x + .8 * F(301, 1.8, lo=6, hi=90)) / n * 224; v = (y + .8 * F(302, 1.8, lo=6, hi=90)) / n * 224
    chk = (np.floor(u / 2) + np.floor(v)) % 2; a = np.abs(np.sin(np.pi * u)); b = np.abs(np.sin(np.pi * v)); wv = np.where(chk > .5, a ** .7 * (.75 + .25 * b), b ** .7 * (.75 + .25 * a))
    mel = F(303, .8, ax=14, lo=10) * (chk < .5) + F(304, .8, ay=14, lo=10) * (chk > .5); big = F(305, 2.4); mid = F(306, 1.7, lo=8)
    worn = st(F(307, 2.2, lo=2) + .5 * mid, .6, 2.0); dirt = st(F(308, 2.3) + .35 * mid, .1, 2.3); pill = st(F(309, .9, lo=60, hi=200), 2.9, 3.6)
    c = full(rgb(206, 204, 198), n) * (.72 + .30 * wv + .07 * mel + .03 * big)[..., None]; c = mixc(c, rgb(226, 220, 206), .30 * worn); c = mixc(c, rgb(112, 98, 80), .40 * dirt); c = mixc(c, rgb(214, 210, 202), .5 * pill)
    save("rt_fabric", c, .20 * wv * (1 - .6 * worn) + .03 * mel + .9 * F(310, 2.4, lo=2, hi=30) + .20 * pill, .93 - .06 * worn, 0, .5)
def hang():
    P = N / 2.0; y, x = np.mgrid[0:N, 0:N].astype(np.float32); X = (x + .5) / P; Y = (y + .5) / P; aa = 1 / P; cov = lambda d, w: np.clip((w - d) / aa + .5, 0, 1)
    mid = fb(321, 1.8, lo=5); gr = fb(322, 1.5, lo=20); fine = fb(323, .7, lo=200); big = fb(324, 2.4)
    S_ = 2; im = Image.new("RGB", (N * S_, N * S_), (150, 150, 150)); d = ImageDraw.Draw(im); hi = Image.new("L", im.size, 0); hd = ImageDraw.Draw(hi); q = lambda *v: [int(a * P * S_) for a in v]; f_ = lambda m, **k: _font(m * P * S_, **k)
    def ell(D, cx, cy, r, c): D.ellipse(q(cx - r, cy - r, cx + r, cy + r), fill=c)
    # ---- boombox front, scale 1.5 (0.66 x 0.30 m -> 1.0 x 0.455)
    bx = lambda a: 1 + a * 1.515; by = lambda b: b * 1.515; d.rectangle(q(1, 0, 2, .46), fill=(128, 131, 134)); hd.rectangle(q(1, 0, 2, .46), fill=90)
    d.rectangle(q(bx(.01), by(.010), bx(.65), by(.062)), fill=(26, 27, 29)); hd.rectangle(q(bx(.01), by(.010), bx(.65), by(.062)), fill=70)   # dial
    for i in range(41): a = bx(.12 + i * .0105); d.line(q(a, by(.020 if i % 5 else .016), a, by(.030)), fill=(222, 214, 180) if i % 5 else (240, 120, 50), width=3)
    for i, t in enumerate(("FM 88", "92", "96", "100", "104", "108 MHz")): d.text(q(bx(.125 + i * .083), by(.034)), t, font=f_(.012), fill=(214, 206, 176))
    for i, t in enumerate(("MW 530", "700", "900", "1100", "1400", "1600 kHz")): d.text(q(bx(.125 + i * .083), by(.047)), t, font=f_(.010), fill=(120, 190, 176))
    d.line(q(bx(.337), by(.013), bx(.337), by(.060)), fill=(232, 50, 36), width=7)
    for s in (0, 1):
        cx, cy = bx(.125 if s == 0 else .535), by(.182); ell(d, cx, cy, .165, (70, 72, 74)); ell(hd, cx, cy, .165, 110); ell(d, cx, cy, .153, (16, 16, 17)); ell(hd, cx, cy, .153, 40)
        for r in range(1, 13):
            for k in range(6 * r): a = k / (6 * r) * 2 * math.pi; rr = r * .0118; ell(d, cx + rr * math.cos(a), cy + rr * math.sin(a), .0043, (54, 55, 57) if rr > .05 else (92, 94, 96)); ell(hd, cx + rr * math.cos(a), cy + rr * math.sin(a), .0040, 84)
    d.rectangle(q(bx(.235), by(.085), bx(.425), by(.200)), fill=(44, 46, 48)); hd.rectangle(q(bx(.235), by(.085), bx(.425), by(.200)), fill=120)
    d.rectangle(q(bx(.252), by(.098), bx(.408), by(.180)), fill=(20, 21, 22)); d.rectangle(q(bx(.268), by(.108), bx(.392), by(.172)), fill=(214, 196, 150)); d.rectangle(q(bx(.268), by(.126), bx(.392), by(.136)), fill=(196, 60, 40)); d.text(q(bx(.276), by(.111)), "MIX 04 - ROOF", font=f_(.016), fill=(36, 36, 60))
    d.rectangle(q(bx(.292), by(.140), bx(.368), by(.162)), fill=(50, 50, 52))
    for a in (.305, .355): ell(d, bx(a), by(.151), .0135, (232, 228, 216)); ell(d, bx(a), by(.151), .007, (30, 30, 30))
    for i in range(6): a = .238 + i * .0315; d.rectangle(q(bx(a), by(.214), bx(a + .028), by(.236)), fill=(176, 178, 180)); hd.rectangle(q(bx(a), by(.214), bx(a + .028), by(.236)), fill=150)
    for i in range(5): a = .252 + i * .039; d.rectangle(q(bx(a), by(.250), bx(a + .006), by(.288)), fill=(18, 18, 19)); hd.rectangle(q(bx(a), by(.250), bx(a + .006), by(.288)), fill=50); z = (.262, .270, .258, .268, .275)[i]; d.rectangle(q(bx(a - .007), by(z - .004), bx(a + .013), by(z + .004)), fill=(196, 198, 200)); hd.rectangle(q(bx(a - .007), by(z - .004), bx(a + .013), by(z + .004)), fill=170)
    # ---- spray can labels 0.25 x 0.26 each (can r .033, h .19)
    for i, (a, b, t) in enumerate((((214, 44, 40), (250, 240, 230), "RED 03"), ((28, 120, 196), (236, 240, 244), "BLUE 21"), ((244, 186, 30), (34, 34, 36), "SUN 08"), ((30, 32, 34), (222, 224, 226), "BLACK 00"))):
        x0 = 1 + .25 * i; d.rectangle(q(x0, .46, x0 + .25, .72), fill=b); d.rectangle(q(x0, .46, x0 + .25, .545), fill=a); d.rectangle(q(x0, .700, x0 + .25, .72), fill=a); ic = (30, 30, 32) if sum(b) > 300 else (236, 236, 236)
        for k in range(5): ell(d, x0 + .03 + .048 * k, .545, .012 + .006 * ((k * 7) % 3), a); d.rectangle(q(x0 + .026 + .048 * k, .545, x0 + .034 + .048 * k, .562 + .012 * ((k * 5) % 4)), fill=a)
        d.text(q(x0 + .065, .60), t, font=f_(.027), fill=ic, anchor="mm"); d.text(q(x0 + .065, .625), "ACRYLIC SPRAY", font=f_(.0125), fill=ic, anchor="mm"); d.text(q(x0 + .065, .645), "400 ml", font=f_(.014), fill=ic, anchor="mm")
        for k in range(8): d.rectangle(q(x0 + .148, .585 + k * .0085, x0 + .148 + (.084, .078, .086, .070)[k % 4], .588 + k * .0085), fill=tuple(int(.5 * u + .5 * v) for u, v in zip(ic, b)))
        for k in range(3): cx, cy = x0 + .16 + .033 * k, .680; d.polygon([tuple(q(cx + dx, cy + dy)) for dx, dy in ((0, -.014), (.014, 0), (0, .014), (-.014, 0))], fill=(206, 40, 32)); d.polygon([tuple(q(cx + dx, cy + dy)) for dx, dy in ((0, -.010), (.010, 0), (0, .010), (-.010, 0))], fill=(250, 250, 250))
    hd.rectangle(q(1, .46, 2, .72), fill=90)
    # ---- canvas high-top, side view 0.5 x 0.28 (0.30 x 0.168 m); heel left, toe right, two colours
    for i, c in enumerate(((172, 34, 36), (30, 32, 38))):
        x0, y0 = 1 + .5 * i, .72; X_ = lambda a: x0 + a * .5 / .30; Y_ = lambda b: y0 + .28 - b * .5 / .30; d.rectangle(q(x0, y0, x0 + .5, y0 + .28), fill=c); hd.rectangle(q(x0, y0, x0 + .5, y0 + .28), fill=90); w = (232, 228, 216)
        for L in (((.005, .03), (.005, .16)), ((.03, .03), (.05, .16)), ((.10, .165), (.115, .09), (.20, .055)), ((.15, .03), (.155, .078)), ((.0, .034), (.22, .034))):
            for o in (0, .003):
                P_ = [(X_(a + o), Y_(b)) for a, b in L]
                for p0, p1 in zip(P_[:-1], P_[1:]):
                    m = int(math.hypot(p1[0] - p0[0], p1[1] - p0[1]) / .006)
                    for k in range(m): e0, e1 = k / m, (k + .6) / m; d.line(q(p0[0] + (p1[0] - p0[0]) * e0, p0[1] + (p1[1] - p0[1]) * e0, p0[0] + (p1[0] - p0[0]) * e1, p0[1] + (p1[1] - p0[1]) * e1), fill=w, width=4)
        for k in range(7): ell(d, X_(.118 + k * .0125), Y_(.150 - k * .0135), .0075, (186, 188, 190)); ell(d, X_(.118 + k * .0125), Y_(.150 - k * .0135), .0038, (20, 20, 20)); ell(hd, X_(.118 + k * .0125), Y_(.150 - k * .0135), .0075, 140)
        for k in range(2): ell(d, X_(.07 + .02 * k), Y_(.045), .004, (20, 20, 20))
    # ---- tyre tread (1 m, tiles) 0..1 x 1..1.25 ; sidewall disc centre .35,1.60 r .35 (tyre r .33)
    d.rectangle(q(0, 1, 1, 1.25), fill=(50, 50, 51)); hd.rectangle(q(0, 1, 1, 1.25), fill=30)
    for k in range(-1, 33):
        x0 = k / 32
        for r_, (a, b, sl) in enumerate(((1.004, 1.052, .012), (1.062, 1.098, -.010), (1.108, 1.142, .010), (1.152, 1.188, -.010), (1.198, 1.246, .012))):
            o = (r_ % 2) / 64; pts = [tuple(q(x0 + o, a)), tuple(q(x0 + o + .0255, a)), tuple(q(x0 + o + .0255 + sl, b)), tuple(q(x0 + o + sl, b))]; d.polygon(pts, fill=(62, 62, 62)); hd.polygon(pts, fill=230); m_ = [(pts[0][0] + pts[1][0]) // 2, (pts[2][0] + pts[3][0]) // 2]; d.line([m_[0], pts[0][1] + 20, m_[1], pts[2][1] - 20], fill=(44, 44, 45), width=4); hd.line([m_[0], pts[0][1] + 20, m_[1], pts[2][1] - 20], fill=140, width=4)
    d.rectangle(q(0, 1.25, .70, 1.95), fill=(54, 54, 55)); hd.rectangle(q(0, 1.25, .70, 1.95), fill=90); cx, cy = .35, 1.60
    for r, v in ((.318, 130), (.312, 90), (.300, 125), (.297, 90), (.232, 130), (.226, 90), (.216, 130), (.210, 90)): ell(hd, cx, cy, r, v)
    for a0, t in ((90, "ALL SEASON"), (210, "205/55 R16 91H"), (330, "TUBELESS RADIAL")):
        s_ = .030; n_ = len(t)
        for k, ch in enumerate(t):
            a = math.radians(a0 - (k - (n_ - 1) / 2) * 5.0); g = Image.new("L", (120, 120), 0); ImageDraw.Draw(g).text((60, 60), ch, font=_font(s_ * P * S_ * 1.15), fill=255, anchor="mm"); g = g.rotate(-math.degrees(a) - 90 + 180, resample=Image.BICUBIC); px_ = q(cx + math.cos(a) * .262, cy + math.sin(a) * .262); hi.paste(175, (px_[0] - 60, px_[1] - 60), g); im.paste((66, 66, 67), (px_[0] - 60, px_[1] - 60), g)
    # ---- mattress ticking 1..2 x 1..1.5 (tiles), stickers .7..2 x 1.5..2
    d.rectangle(q(1, 1, 2, 1.5), fill=(226, 220, 204)); hd.rectangle(q(1, 1, 2, 1.5), fill=90)
    for k in range(10):
        a = 1 + k * .05
        for o, w, c in ((.010, .009, (118, 138, 162)), (.023, .002, (118, 138, 162)), (.029, .002, (176, 120, 104))): d.rectangle(q(1, a + o, 2, a + o + w), fill=c)
    d.rectangle(q(.70, 1.5, 2, 2), fill=(150, 150, 150)); hd.rectangle(q(.70, 1.5, 2, 2), fill=90)
    d.ellipse(q(.72, 1.52, .94, 1.74), fill=(240, 196, 40)); d.ellipse(q(.735, 1.535, .925, 1.725), outline=(30, 30, 32), width=10); d.text(q(.83, 1.60), "HIGH", font=f_(.052), fill=(30, 30, 32), anchor="mm"); d.text(q(.83, 1.655), "LINES", font=f_(.046), fill=(30, 30, 32), anchor="mm")
    d.rectangle(q(.97, 1.53, 1.27, 1.67), fill=(236, 236, 230)); d.rectangle(q(.97, 1.53, 1.27, 1.565), fill=(198, 44, 40)); d.text(q(1.12, 1.548), "HELLO", font=f_(.026), fill=(250, 250, 250), anchor="mm"); d.text(q(1.12, 1.615), "don't look down", font=f_(.030), fill=(34, 40, 90), anchor="mm")
    d.rectangle(q(1.30, 1.53, 1.50, 1.73), fill=(36, 150, 128)); [d.line(q(1.30 + .02 * k, 1.73, 1.34 + .02 * k, 1.53), fill=(240, 236, 220), width=12) for k in range(0, 9, 3)]
    d.rectangle(q(1.53, 1.53, 1.97, 1.74), fill=(228, 226, 218)); d.rectangle(q(1.53, 1.53, 1.97, 1.58), fill=(214, 92, 28)); d.text(q(1.75, 1.556), "USED OIL", font=f_(.036), fill=(250, 250, 250), anchor="mm")
    for k, t in enumerate(("NET 200 L   GROSS 196 KG", "KEEP AWAY FROM FIRE", "RETURN EMPTY")): d.text(q(1.75, 1.61 + .042 * k), t, font=f_(.024), fill=(40, 40, 42), anchor="mm")
    d.rectangle(q(.72, 1.77, 1.97, 1.98), fill=(170, 172, 172))                                                    # silver tape
    C = np.asarray(im.resize((N, N), Image.BOX)).astype(np.float32) / 255; Hm = np.asarray(hi.resize((N, N), Image.BOX)).astype(np.float32) / 255
    R_ = np.full((N, N), .5, np.float32); M_ = np.zeros((N, N), np.float32); Al = np.ones((N, N), np.float32); H = np.zeros((N, N), np.float32)
    sel = lambda a, b, c, e: (X >= a) & (Y >= b) & (X < c) & (Y < e)
    s = sel(1, 0, 2, .46); c = mixc(C, rgb(84, 78, 68), .22 * st(mid, 0, 2.2)); c = mixc(c, rgb(214, 214, 212), .5 * st(fb(325, .6, ax=24, lo=30), 2.6, 3.4)); C[s] = c[s]; H[s] = (6 * Hm)[s]; R_[s] = (.38 + .12 * st(mid, 0, 2))[s]; M_[s] = (.5 * (C[..., 0] > .42) * (np.ptp(C, -1) < .05))[s]
    s = sel(1, .46, 2, .72); c = mixc(C, rgb(150, 146, 138), .55 * st(gr + .5 * mid, 1.5, 2.2)); C[s] = c[s]; R_[s] = .36; M_[s] = (.7 * st(gr + .5 * mid, 1.5, 2.2))[s]
    s = sel(1, .72, 2, 1); tw = np.sin(2 * np.pi * (X + Y) * 300) * .5 + .5; c = C * (.86 + .14 * tw)[..., None]; c = mixc(c, rgb(128, 116, 98), .30 * st(mid, -.2, 2)); C[s] = c[s]; H[s] = (2.2 * Hm + .10 * tw)[s]; R_[s] = .9
    s = sel(0, 1, 1, 1.25); c = mixc(C, rgb(128, 118, 102), (.45 * st(mid, -.6, 1.8) * (1 - .5 * (Hm > .5)))); C[s] = c[s]; H[s] = (7.5 * bl(Hm, .8))[s]; R_[s] = .88
    s = sel(0, 1.25, .70, 1.95); c = mixc(C, rgb(126, 118, 104), (.10 + .14 * st(big, -1.5, 1.5)) * np.ones_like(mid)); C[s] = c[s]; H[s] = (5.0 * bl(Hm, .7) + .05 * fine)[s]; R_[s] = (.74 + .12 * st(mid, -.4, 2))[s]
    sf_ = lambda cx, cy, r: r - np.hypot(X - cx, (Y - cy) * 1.2) + .016 * mid + .008 * gr; t_ = np.maximum.reduce([sf_(1.30, 1.22, .10), sf_(1.36, 1.28, .07), sf_(1.78, 1.36, .05), sf_(1.66, 1.10, .035)]); stain = st(t_, 0, .008) * (.30 + .38 * st(.018 - t_, 0, .016))
    s = sel(1, 1, 2, 1.5); tw = np.sin(2 * np.pi * (X * 2 + Y) * 220) * .5 + .5; c = C * (.92 + .08 * tw)[..., None]; c = mixc(c, rgb(176, 148, 104), stain); c = mixc(c, rgb(112, 102, 88), .35 * st(mid, .2, 2.2)); C[s] = c[s]; H[s] = (1.2 * fb(326, 2.2, lo=3, hi=40) + .08 * tw)[s]; R_[s] = .92
    s = sel(.70, 1.5, 2, 1.76); c = mixc(C, rgb(146, 138, 122), .30 * st(mid, -.5, 2.2)); c = mixc(c, rgb(176, 172, 162), .8 * st(gr + .5 * mid, 1.6, 2.1)); C[s] = c[s]; R_[s] = .5
    s = sel(.70, 1.76, 2, 2); c = C * (1 + .05 * np.sin(2 * np.pi * X * 400) + .04 * mid)[..., None]; C[s] = c[s]; H[s] = (.5 * -np.abs(fb(327, 1.8, lo=8, ay=3)))[s]; R_[s] = .42; M_[s] = .5
    # ---- chain link, 62.5 mm diamonds, wire 3.4 mm, woven
    s = sel(0, 0, 1, 1); g = 16.; a = (X + Y) * g; b = (X - Y) * g; da = np.abs(a - np.round(a)) / g / 1.4142; db = np.abs(b - np.round(b)) / g / 1.4142; w = .0026; al = np.maximum(cov(da, w), cov(db, w)); over = np.cos(np.pi * np.round(a)) * np.sin(np.pi * b) ; ha = np.sqrt(np.clip(1 - (da / .0030) ** 2, 0, 1)) * (da < .0030); hb = np.sqrt(np.clip(1 - (db / .0030) ** 2, 0, 1)) * (db < .0030)
    Al[s] = al[s]; H[s] = np.maximum(ha * (1.5 + .5 * np.sin(np.pi * b)), hb * (1.5 - .5 * np.sin(np.pi * a)))[s] * 1.2; c = full(rgb(172, 176, 178)) * (1 + .05 * mid)[..., None]; c = mixc(c, rgb(134, 84, 50), .75 * st(gr + .6 * mid, .9, 1.9)); C[s] = c[s]; R_[s] = (.42 + .4 * st(gr + .6 * mid, .9, 1.9))[s]; M_[s] = (.9 - .8 * st(gr + .6 * mid, .9, 1.9))[s]
    save("rt_hang", C, H, R_ + .03 * st(mid, 0, 2), M_, 2.0, alpha=Al)
if __name__ == "__main__":
    cv2.setNumThreads(1)
    for k in sys.argv[1:] or ("fabric", "hang"): globals()[k](); print(k, flush=True)
