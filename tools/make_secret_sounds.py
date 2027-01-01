"""Own little tunes and noises of the skyscraper level (assets/secrets/*.wav), synthesised with numpy. python3 tools/make_secret_sounds.py"""
import os, wave
import numpy as np
R = 32000; OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "secrets"); os.makedirs(OUT, exist_ok=True); rng = np.random.default_rng(5)
def lp(x, fc): k = np.fft.rfft(x); f = np.fft.rfftfreq(len(x), 1 / R); return np.fft.irfft(k / (1 + (f / fc) ** 4) ** .5, len(x))
def hp(x, fc): return x - lp(x, fc)
def T(s): return np.arange(int(s * R)) / R
def hz(m): return 440 * 2 ** ((m - 69) / 12)
def save(n, x, peak=.8): x = np.asarray(x); x = x / np.abs(x).max() * peak; w = wave.open(f"{OUT}/{n}.wav", "wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(R); w.writeframes((x * 32767).astype("<i2").tobytes()); w.close(); print(n, round(len(x) / R, 2), "s")
def add(b, t, x, g=1.0):
    i = int(t * R) % len(b); n = len(x); e = min(n, len(b) - i); b[i:i + e] += x[:e] * g
    if e < n: b[:n - e] += x[e:] * g                                                       # tails run over the loop point
def kick(): t = T(.28); return np.sin(2 * np.pi * (48 * t + 9 * (1 - np.exp(-t * 32)))) * np.exp(-t * 15) + .25 * rng.normal(size=len(t)) * np.exp(-t * 400)
def snare(): t = T(.24); return .7 * hp(rng.normal(size=len(t)), 1400) * np.exp(-t * 19) + .5 * np.sin(2 * np.pi * 188 * t) * np.exp(-t * 26)
def hat(o=0): t = T(.05 + .22 * o); return hp(rng.normal(size=len(t)), 7000) * np.exp(-t * (80 - 64 * o))
def pluck(m, s, drive=0.0, br=.5):                                                         # string: delay line with damping
    n = int(R / hz(m)); b = lp(rng.uniform(-1, 1, n), 4200 * br + 900); N = int(s * R); o = np.zeros(N + n); o[:n] = b
    for i in range(n, N, n): seg = o[i - n:i]; o[i:i + n] = (.5 * seg + .5 * np.roll(seg, 1))[:len(o[i:i + n])] * .996
    o = o[:N] * np.minimum(1, (N - np.arange(N)) / (.03 * R)); return np.tanh(o * (1 + drive * 9)) / (1 + .6 * drive)
def gig():
    """a 4-piece on a windy roof: 8 bars, 118 bpm, own riff in A mixolydian"""
    b = 60 / 118; L = 32 * b; x = np.zeros(int(L * R)); K, Sn, H, O = kick(), snare(), hat(), hat(1)
    for bar in range(8):
        for q in range(4):
            t = (bar * 4 + q) * b; add(x, t, K, 1.0 if q in (0, 2) else .0); add(x, t, Sn, .75 if q in (1, 3) else 0); add(x, t, H, .22); add(x, t + b * .54, H, .16)
        add(x, (bar * 4 + 2.54) * b, K, .8); add(x, (bar * 4 + 3.54) * b, O, .16)
        if bar % 4 == 3: [add(x, (bar * 4 + 3 + k / 4) * b, Sn, .35 + .12 * k) for k in range(4)]
    roots = [45, 45, 43, 50, 45, 45, 52, 50]
    for bar, r in enumerate(roots):
        for s, d, l in ((0, 0, 1.3), (1.54, 0, .4), (2, 7, .5), (2.54, 10, .5), (3, 12, .4), (3.54, 7, .4)): add(x, (bar * 4 + s) * b, pluck(r - 12 + d, l * b, .1, .2), .85)
        for s in (0.02, .54, 1.5, 2.54, 3.0):
            for d in (0, 7, 12, 16): add(x, (bar * 4 + s) * b + d * .0007, pluck(r + d, .55 * b * (1.6 if s < .1 else 1), .55, .7), .20)
    for s, m, l in ((0, 76, .5), (.5, 73, .5), (1, 69, 1), (2.5, 71, .5), (3, 73, 1), (4, 76, 1.5), (5.5, 78, .5), (6, 76, 2), (8, 74, .5), (8.5, 71, .5), (9, 67, 1), (10.5, 69, .5), (11, 71, 1), (12, 74, 1), (13, 78, 1), (14, 81, 2)):
        for o in (0, 16): add(x, (s + o) * b, pluck(m, l * b + .25, .9, .9), .30)
    wind = lp(rng.normal(size=len(x)), 380); f = np.minimum(1, np.minimum(np.arange(len(x)), np.arange(len(x))[::-1]) / (.5 * R)); save("gig", np.tanh(hp(lp(x, 6500), 70) * .55) + .03 * wind * f)
def beat():
    """dusty boombox loop: 84 bpm, swung, own four chords"""
    b = 60 / 84; L = 16 * b; x = np.zeros(int(L * R)); K, Sn, H = kick(), snare(), hat()
    for bar in range(4):
        for s, g in ((0, 1), (1.62, .7), (2.5, .9)): add(x, (bar * 4 + s) * b, K, g)
        for s in (1, 3): add(x, (bar * 4 + s) * b + .012, lp(Sn, 5200), .8)
        for e in range(8): add(x, (bar * 4 + e / 2 + (.11 if e % 2 else 0)) * b, H, .16 + .05 * (e % 2))
    for bar, ch in enumerate(((57, 60, 64, 67, 71), (55, 59, 62, 65, 69), (53, 57, 60, 64, 67), (52, 56, 59, 62, 67))):
        for s, l in ((0, 1.7), (2.62, 1.0)):
            t = T(l * b + .5); e = np.exp(-t * 2.4) * np.minimum(1, t * 90); add(x, (bar * 4 + s) * b, sum(np.sin(2 * np.pi * hz(m) * t + 1.6 * np.exp(-t * 6) * np.sin(4 * np.pi * hz(m) * t)) for m in ch) * e, .13)
        r = ch[0] - 24; [add(x, (bar * 4 + s) * b, np.sin(2 * np.pi * hz(r + d) * T(.42)) * np.exp(-T(.42) * 4), .7) for s, d in ((0, 0), (1.62, 0), (2.5, 7), (3.5, 10))]
    for s, m in ((.5, 76), (1, 74), (1.5, 71), (4.5, 74), (5.5, 76), (8.5, 72), (9, 71), (9.5, 67), (12.5, 71), (13.5, 68)): t = T(.5); add(x, s * b, np.sin(2 * np.pi * hz(m) * t + .9 * np.sin(2 * np.pi * hz(m + 12) * t) * np.exp(-t * 9)) * np.exp(-t * 7), .22)
    crack = (rng.random(len(x)) > .99985) * rng.normal(size=len(x)); w = np.interp(np.arange(len(x)) + 26 * np.sin(2 * np.pi * np.arange(len(x)) / len(x) * 7), np.arange(len(x)), x); save("beat", np.tanh(hp(lp(w, 4200), 110) * .8) + .5 * lp(crack, 5000) + .006 * rng.normal(size=len(x)))
def small():
    t = T(.5); pop = np.exp(-t * 60) * rng.normal(size=len(t)) + .9 * np.sin(2 * np.pi * 50 * t) * np.exp(-t * 7); save("plug", lp(pop, 2600), .7)
    t = T(1.5); x = np.zeros(len(t)); [add(x, .05 + k * .085 * (1 + .03 * k), lp(hp(rng.normal(size=int(.07 * R)), 300), 1900) * np.hanning(int(.07 * R)), 1 - k * .055) for k in range(14)]; save("flap", x, .6)
    t = T(1.1); x = lp(rng.normal(size=len(t)), 900) * np.exp(-t * 7) + .5 * hp(rng.normal(size=len(t)), 2500) * np.exp(-t * 11) * (rng.random(len(t)) > .6); save("box_land", x, .8)
    t = T(.9); x = hp(rng.normal(size=len(t)), 2200) * (.6 + .4 * np.sin(2 * np.pi * 21 * t)) * np.minimum(1, t * 30) * np.minimum(1, (.9 - t) * 9); save("spray", x, .4)
    t = T(.55); save("glitch", np.sign(np.sin(2 * np.pi * (90 + 700 * (np.floor(t * 34) % 5)) * t)) * np.exp(-t * 4) * (np.floor(t * 46) % 3 > 0), .22)
    t = T(.75); f = 620 + 240 * np.sin(np.pi * np.minimum(t / .55, 1)) ; ph = 2 * np.pi * np.cumsum(f) / R; save("meow", (np.sin(ph) + .6 * np.sin(2 * ph) + .35 * np.sin(3 * ph) + .15 * np.sin(5 * ph)) * np.sin(np.pi * np.minimum(t / .72, 1)) ** .7, .35)
if __name__ == "__main__": gig(); beat(); small()
