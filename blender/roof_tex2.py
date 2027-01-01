"""Detail atlas (alpha), tarpaulin and billboard print for the roof props."""
import sys; sys.path.insert(0, "/home/claude/game/blender")
from roof_tex import *
from PIL import Image, ImageDraw, ImageFont
def _font(s): return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", s)
def detail():
    """2 x 2 m atlas, 1024 px/m: fan guard, coil fins, grating, bolt strips, hazard stripes, labels, bird mesh"""
    P = N / 2.0; y, x = np.mgrid[0:N, 0:N].astype(np.float32); X = (x + .5) / P; Y = (y + .5) / P; aa = 1 / P
    C = full(rgb(176, 180, 182)); H = np.zeros((N, N), np.float32); Al = np.ones((N, N), np.float32); R_ = np.full((N, N), .42, np.float32); M_ = np.full((N, N), .9, np.float32); AO = np.ones((N, N), np.float32)
    mid = fb(201, 1.8, lo=5); gr = fb(202, 1.5, lo=20)
    cov = lambda d, w: np.clip((w - d) / aa + .5, 0, 1)                      # distance to centreline -> coverage
    # fan guard
    s = (X < 1) & (Y < 1); dx, dy = X - .5, Y - .5; rr = np.hypot(dx, dy); pit = .0335; k = np.round(rr / pit); ringd = np.where((k >= 3) & (k <= 14), np.abs(rr - k * pit), 9)
    an = np.arctan2(dy, dx); sp = np.abs((an / (np.pi / 6) + 100) % 1 - .5) * (np.pi / 6); sp = np.abs(np.pi / 12 - sp) ; sp = np.where(rr < .48, rr * np.sin(sp), 9); hub = rr - .085; rim = np.abs(rr - .478)
    a = np.maximum.reduce([cov(ringd, .0026), cov(sp, .0032), cov(hub, 0.), cov(rim, .009)]); Al[s] = a[s]
    hh = np.maximum.reduce([np.sqrt(np.clip(1 - (ringd / .0032) ** 2, 0, 1)) * 3, np.sqrt(np.clip(1 - (sp / .004) ** 2, 0, 1)) * 3.6, 5 * st(-hub, 0, .006), 4 * st(.009 - rim, 0, .003)]); H[s] = hh[s]
    c = mixc(full(rgb(196, 199, 200)), rgb(118, 92, 70), .5 * st(gr, .8, 2)); C[s] = c[s]
    # condenser coil
    s = (X >= 1) & (Y < .5); bend = .0011 * fb(203, 1.6, lo=10, hi=60); f = np.abs(((X + bend) % .00625) / .00625 - .5) * 2; t = np.abs((Y % .05) - .025); tube = st(.011 - t, 0, .006)
    c = full(rgb(150, 154, 156)) * (.30 + .70 * f)[..., None]; c = mixc(c, rgb(92, 84, 72), .35 * st(mid, .2, 2)); c = mixc(c, rgb(150, 112, 84), .28 * tube); C[s] = c[s]; H[s] = (2.2 * f + 1.0 * tube)[s]; AO[s] = (.35 + .65 * f)[s]; R_[s] = .5; M_[s] = .8
    # grating: bearing bars 1/32 m, cross rods 0.1 m
    s = (X >= 1) & (Y >= .5) & (Y < 1); b1 = np.abs((X % .03125) - .015625); b2 = np.abs((Y % .1) - .05); a = np.maximum(cov(b1, .0022), cov(b2, .003)); Al[s] = a[s]; H[s] = np.maximum(st(.0028 - b1, 0, .002) * 3, st(.0036 - b2, 0, .002) * 2.2)[s]; c = full(rgb(168, 172, 174)) * (1 + .05 * mid)[..., None]; c = mixc(c, rgb(120, 100, 82), .35 * st(gr, .4, 2)); C[s] = c[s]
    # bolt flange / rivet strip
    s = (Y >= 1) & (Y < 1.06); d = np.hypot((X % .125) - .0625, Y - 1.03); hexa = st(.011 - d, 0, .0015); wash = st(.016 - d, 0, .001); H[s] = (wash * 2 + hexa * 6)[s]; c = full(rgb(178, 182, 184)) * (1 + .03 * mid)[..., None]; c = mixc(c, rgb(112, 84, 62), .55 * st(d, .030, .012) * (1 - hexa)); C[s] = c[s]; AO[s] = (1 - .45 * st(d, .024, .016) * (1 - wash))[s]
    s = (Y >= 1.06) & (Y < 1.12); d = np.hypot((X % .0625) - .03125, Y - 1.09); H[s] = (1.8 * np.sqrt(np.clip(1 - (d / .007) ** 2, 0, 1)))[s]; c = full(rgb(182, 186, 188)) * (1 + .03 * mid)[..., None]; C[s] = c[s]; AO[s] = (1 - .35 * st(d, .013, .007) * (d > .007))[s]
    # hazard stripes, worn
    wear = st(gr + .7 * mid, 1.5, 2.1)
    for y0, ca, cb in ((1.12, rgb(196, 30, 28), rgb(238, 236, 230)), (1.22, rgb(236, 178, 24), rgb(30, 30, 32))):
        s = (Y >= y0) & (Y < y0 + .1); ph = ((X + (Y - y0)) % .25) / .25; w = np.clip((.25 - np.abs(ph - .5)) * .25 / aa + .5, 0, 1); c = mixc(full(ca), cb, w); c = mixc(c, rgb(128, 120, 108), .25 * st(mid, 0, 2)); c = mixc(c, rgb(120, 112, 104), wear * .9); C[s] = c[s]; R_[s] = (.35 + .2 * wear)[s]; M_[s] = (.3 * wear)[s]; H[s] = (-.15 * wear)[s]
    # bird mesh 1/64 m
    s = (X >= 1) & (Y >= 1.4) & (Y < 1.9); w1 = np.abs((X % .015625) - .0078125); w2 = np.abs((Y % .015625) - .0078125); Al[s] = np.maximum(cov(w1, .0010), cov(w2, .0010))[s]; C[s] = rgb(150, 152, 154)
    # labels
    im = Image.fromarray((np.clip(C, 0, 1) * 255).astype(np.uint8)); dr = ImageDraw.Draw(im); q = lambda *v: [int(a * P) for a in v]
    def tri(cx, cy, r, sym):
        pt = lambda s_: [(int((cx + s_ * r * math.sin(a)) * P), int((cy - s_ * r * math.cos(a) + r * .12) * P)) for a in (0, 2 * math.pi / 3, 4 * math.pi / 3)]
        dr.polygon(pt(1.0), fill=(28, 28, 28)); dr.polygon(pt(.80), fill=(240, 196, 28)); dr.text((int(cx * P), int((cy + r * .18) * P)), sym, font=_font(int(r * P * .78)), fill=(28, 28, 28), anchor="mm")
    dr.rectangle(q(.0, 1.34, .98, 1.99), fill=(206, 208, 206))
    dr.rectangle(q(.02, 1.36, .24, 1.58), fill=(238, 196, 32)); cx, cy = .13, 1.47
    tri(.13, 1.46, .10, ""); dr.polygon([(int((cx + a) * P), int((cy + b) * P)) for a, b in ((.012, -.055), (-.022, .012), (-.002, .012), (-.014, .058), (.026, -.008), (.006, -.008), (.03, -.055))], fill=(28, 28, 28))
    dr.rectangle(q(.26, 1.36, .48, 1.58), fill=(244, 244, 240)); tri(.37, 1.46, .09, "!")
    dr.rectangle(q(.50, 1.36, .94, 1.58), fill=(196, 199, 200)); dr.rectangle(q(.51, 1.37, .93, 1.57), outline=(50, 52, 54), width=2)
    dr.text((int(.53 * P), int(1.385 * P)), "ROOFTOP UNIT  TYPE R-40", font=_font(18), fill=(36, 38, 40))
    for i, t in enumerate(("SERIAL  004 118 27", "VOLTS  400 / 3 / 50 Hz", "POWER  11.5 kW", "AIR  9 200 m3/h", "MASS  640 kg")): dr.text((int(.53 * P), int((1.42 + .027 * i) * P)), t, font=_font(15), fill=(52, 54, 56))
    dr.rectangle(q(.02, 1.60, .48, 1.72), fill=(244, 244, 240)); dr.rectangle(q(.02, 1.60, .48, 1.635), fill=(214, 92, 28)); dr.text((int(.25 * P), int(1.618 * P)), "WARNING", font=_font(26), fill=(250, 250, 250), anchor="mm"); dr.text((int(.25 * P), int(1.662 * P)), "FAN STARTS AUTOMATICALLY", font=_font(22), fill=(36, 36, 36), anchor="mm"); dr.text((int(.25 * P), int(1.695 * P)), "SWITCH OFF BEFORE SERVICE", font=_font(20), fill=(36, 36, 36), anchor="mm")
    for i in range(4): x0 = .50 + .115 * i; dr.rectangle(q(x0, 1.60, x0 + .105, 1.70), fill=(34, 60, 104)); dr.text((int((x0 + .0525) * P), int(1.65 * P)), f"0{i + 1}", font=_font(58), fill=(242, 242, 242), anchor="mm")
    dr.ellipse(q(.02, 1.74, .24, 1.96), fill=(40, 42, 44)); dr.ellipse(q(.035, 1.755, .225, 1.945), fill=(240, 240, 234))
    for i in range(21): a = math.radians(-225 + i * 13.5); r0, r1 = .086, .070 if i % 5 else .060; dr.line([(int((.13 + math.cos(a) * r0) * P), int((1.85 + math.sin(a) * r0) * P)), (int((.13 + math.cos(a) * r1) * P), int((1.85 + math.sin(a) * r1) * P))], fill=(30, 30, 30), width=3)
    dr.line(q(.13, 1.85, .175, 1.80), fill=(190, 30, 24), width=5); dr.rectangle(q(.26, 1.74, .48, 1.96), fill=(20, 92, 52)); dr.rectangle(q(.50, 1.74, .96, 1.96), fill=(236, 236, 230))
    dr.text((int(.73 * P), int(1.80 * P)), "ROOF ACCESS", font=_font(44), fill=(30, 32, 34), anchor="mm"); dr.text((int(.73 * P), int(1.87 * P)), "AUTHORISED STAFF ONLY", font=_font(26), fill=(170, 30, 26), anchor="mm"); dr.polygon([(int(a * P), int(b * P)) for a, b in ((.30, 1.84), (.38, 1.84), (.38, 1.80), (.45, 1.85), (.38, 1.90), (.38, 1.86), (.30, 1.86))], fill=(240, 240, 236))
    L = np.asarray(im).astype(np.float32) / 255; s = (X < .98) & (Y >= 1.34) & (Y < 1.99); L = mixc(L, rgb(150, 142, 126), .30 * st(mid, -.5, 2.2)); L = mixc(L, rgb(178, 174, 164), .7 * st(gr + .5 * mid, 1.9, 2.5)); C[s] = L[s]; R_[s] = .38; M_[s] = 0
    # solid colour behind the cut-outs so mipmaps do not bleed
    save("rt_detail", C, H, R_ + .05 * st(mid, 0, 2), M_, 2.0, ao=AO, alpha=Al)
def tarp():
    y, x = np.mgrid[0:N, 0:N].astype(np.float32); u = x / N * 340; v = y / N * 340; wv = .5 + .25 * np.cos(2 * np.pi * u) + .25 * np.cos(2 * np.pi * v)
    cr = -np.abs(fb(211, 2.0, lo=3, hi=30)) - .6 * np.abs(fb(212, 1.9, lo=6, hi=60)); big = fb(213, 2.4); g = np.minimum(np.abs((x % (N / 4)) - N / 8), np.abs((y % (N / 4)) - N / 8)); fold = np.exp(-(g / 4.) ** 2)
    c = full(rgb(52, 92, 128)) * (.90 + .10 * wv + .03 * big)[..., None]; c = mixc(c, rgb(104, 136, 160), .30 * st(cr, -.35, 0)); c = mixc(c, rgb(112, 128, 140), .35 * fold); c = mixc(c, rgb(140, 134, 118), .34 * st(big + .4 * fb(214, 1.8, lo=6), .1, 2.2))
    save("rt_tarp", c, 2.4 * cr + .16 * wv + 1.3 * fold, .44 + .2 * st(big, 0, 2), 0, 2.0)
def art():
    """abstract landscape print, 6 x 3.5 m, 4096 x 2048"""
    px, py = 4096, 2048; y, x = np.mgrid[0:py, 0:px].astype(np.float32); u = x / px * 6; v = y / py * 3.5
    c = mixc(full(rgb(246, 214, 168), px, py), rgb(238, 150, 112), st(v, 0, 2.3)); n = fb(221, 2.2, px=px, py=py); g = fb(222, .3, lo=300, px=px, py=py)
    d = np.hypot(u - 4.1, v - 1.35); c = mixc(c, rgb(244, 92, 66), np.clip((.86 - d) / .003, 0, 1)); c = mixc(c, rgb(250, 232, 200), np.clip((.012 - np.abs(d - 1.06)) / .003, 0, 1))
    cols = [(232, 168, 92), (216, 104, 78), (120, 62, 84), (44, 92, 112), (24, 58, 82), (14, 34, 54)]
    for i, k in enumerate(cols):
        e = 1.55 + i * .30 + .24 * np.sin(u * (.9 + .17 * i) + i * 1.9) + .10 * np.sin(u * (2.1 + .3 * i) + i * 4.1); m = np.clip((v - e) / .003, 0, 1); dd = v - e
        cc = full(rgb(*k), px, py) * (1.10 - .20 * st(dd, 0, .9))[..., None]; ln = np.clip((.006 - np.abs(((dd + .02 * i) % .11) - .055)) / .003, 0, 1) * st(dd, .0, .05) * (i % 2); cc = mixc(cc, rgb(*[min(255, a + 46) for a in k]), .55 * ln); c = mixc(c, cc, m)
    for a, b, w in ((.7, .9, .32), (1.15, .62, .15), (1.5, 1.02, .07)): c = mixc(c, rgb(252, 240, 216), .9 * np.clip((w - np.hypot(u - a, v - b)) / .003, 0, 1))
    c = c * (1 + .025 * g)[..., None]; seam = np.abs((u % 1.5) - .75); sm = np.exp(-((.75 - seam) / .006) ** 2); c = mixc(c, rgb(120, 110, 100), .35 * sm)
    run = fb(223, 1.5, ay=30, lo=8, px=px, py=py); c = mixc(c, rgb(120, 112, 98), .30 * st(run, .3, 2.4) * (1 - st(v, 0, 2.6))); c = mixc(c, rgb(196, 190, 178), .16 * st(n, .2, 2)); cr = -np.abs(fb(224, 2.1, lo=4, hi=40, px=px, py=py))
    save("rt_art", c, 1.2 * cr + .8 * sm, .48 + .1 * st(n, 0, 2), 0, 6.0, uv_y=3.5)
if __name__ == "__main__":
    cv2.setNumThreads(1)
    for k in sys.argv[1:] or ("detail", "tarp", "art"): t = time.time(); globals()[k](); print(k, round(time.time() - t, 1), flush=True)
