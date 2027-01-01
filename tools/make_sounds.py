#!/usr/bin/env python3
"""Builds every sound effect in assets/audio from real recordings (all CC0, see docs/CREDITS.md and sound_sources.json).

    python3 tools/make_sounds.py --fetch --src /tmp/sound_src     # download the recordings once (about 60 MB)
    python3 tools/make_sounds.py --src /tmp/sound_src [--only footstep,land] [--listen /tmp/sfx]

Nothing but the key tones of the phone is synthesised: single events (one step, one slap, one swing) are cut out of the recordings, cleaned (background
noise, rumble, lines that ring), and layered the way foley is layered: contact + body + grit + cloth.  Every take uses other
events, so no two takes are the same recording.  Friction loops are woven from many short pieces of real friction.
numpy + scipy + ffmpeg, deterministic.  Result: 44.1 kHz, 16 bit, mono; loops and ambience as ogg.
"""
import json
import os
import subprocess
import sys

import numpy as np
from scipy.io import wavfile
from scipy.ndimage import median_filter, uniform_filter1d
from scipy.signal import butter, istft, resample_poly, sosfiltfilt, stft

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from measure_sounds import lines, loud, measure, read  # noqa: E402

SR = 44100
OUT = os.environ.get("SOUND_OUT") or os.path.join(os.path.dirname(HERE), "assets", "audio")
SOURCES = json.load(open(os.path.join(HERE, "sound_sources.json")))
SRC = "/tmp/sound_src"
USED = set()
_cache = {}


# ---------------------------------------------------------------------------------------------------------- tools
def db(x):
    return 10.0 ** (x / 20.0)


def hp(x, f, o=2):
    return sosfiltfilt(butter(o, f, "high", fs=SR, output="sos"), x, padlen=min(len(x) - 1, 2000))


def lp(x, f, o=2):
    return sosfiltfilt(butter(o, f, "low", fs=SR, output="sos"), x, padlen=min(len(x) - 1, 2000))


def shelf(x, f, gain):
    """high shelf: + = brighter, - = darker above f"""
    return x + (db(gain) - 1.0) * hp(x, f, 1)


def pitch(x, r):
    """speed change like a tape, r > 1 = higher and shorter"""
    return x if abs(r - 1) < 1e-3 else resample_poly(x, 200, int(round(200 * r)))


def fade(x, a=0.002, b=0.02):
    x = x.copy()
    n, m = min(int(a * SR), len(x) // 2), min(int(b * SR), len(x) // 2)
    if n:
        x[:n] *= 0.5 - 0.5 * np.cos(np.pi * np.arange(n) / n)
    if m:
        x[-m:] *= 0.5 + 0.5 * np.cos(np.pi * np.arange(1, m + 1) / m)
    return x


def damp(x, hold, t20):
    """after `hold` s the sound dies away by 20 dB per t20 s: a hand or a body on the ringing thing"""
    t = np.maximum(np.arange(len(x)) / SR - hold, 0)
    return x * 10 ** (-t / t20)


def denoise(x, floor=0.12):
    """removes the steady background of a recording (profile = its quietest moments)"""
    f, t, Z = stft(x, SR, nperseg=1024, noverlap=768)
    m = np.abs(Z)
    prof = np.percentile(m, 20, axis=1, keepdims=True) * 1.8
    g = np.clip(1 - (prof / (m + 1e-9)) ** 1.5, floor, 1)
    g = uniform_filter1d(g, 3, axis=0)
    y = istft(Z * g, SR, nperseg=1024, noverlap=768)[1]
    return y[:len(x)] if len(y) >= len(x) else np.pad(y, (0, len(x) - len(y)))


def detone(x, over=6.0):
    """pulls lines that stand more than `over` dB out of their neighbourhood down to that level: steel stays steel, no bell"""
    N = len(x) + 4096
    X = np.fft.rfft(x, N)
    f = np.fft.rfftfreq(N, 1 / SR)
    lf = np.geomspace(90, 20000, 3000)
    p = np.maximum(uniform_filter1d(np.abs(X) ** 2, max(int(6 * N / SR), 1)), 0)
    c = 10 * np.log10(np.interp(lf, f, p) + 1e-15)
    ref = median_filter(c, 211)
    cut = np.minimum(0, over - (c - ref))
    g = db(np.interp(f, lf, cut, left=0, right=0))
    return np.fft.irfft(X * g, N)[:len(x)]


def untone(x, over=8.5, rounds=5):
    """where one narrow line stands out of the sound for longer than an instant, and only there, it is lowered into the noise
    around it (whistling air, a ringing blade, the microphone's own note). Short clicks and thumps are left alone."""
    for _ in range(rounds):
        y = np.concatenate([x, np.zeros(2048)])
        c, ref, m, hop = lines(x, over)
        near = m | np.roll(m, 1, 0) | np.roll(m, -1, 0)
        long = np.zeros_like(near)
        need = int(0.045 * SR / hop)
        for b in np.nonzero(near.sum(1) >= need)[0]:
            d = np.diff(np.concatenate([[0], near[b].astype(int), [0]]))
            for a, e in zip(np.nonzero(d == 1)[0], np.nonzero(d == -1)[0]):
                if e - a >= need:
                    long[b, a:e] = True
        if not long.any():
            break
        for k in (1, 2):
            long |= np.roll(long, k, 0) | np.roll(long, -k, 0)
        cut_db = np.where(long, np.minimum(0, over - 3 - (c - ref)), 0.0)
        cut_db = np.minimum(cut_db, uniform_filter1d(cut_db, 5, axis=1))
        Z = stft(y, SR, nperseg=2048, noverlap=2048 - hop)[2]
        x = istft(Z * db(cut_db), SR, nperseg=2048, noverlap=2048 - hop)[1][:len(x)]
    return x


def src(i, clean=True):
    k = (i, clean)
    if k not in _cache:
        USED.add(str(i))
        x = read(os.path.join(SRC, "%s.wav" % i))
        x = hp(x, 35)
        _cache[k] = denoise(x) if clean and len(x) > SR else x
    return _cache[k]


def env(x, w=0.004):
    return np.sqrt(np.maximum(uniform_filter1d(x ** 2, int(w * SR)), 0) + 1e-14)


def events(i, gap=0.18, thr=-26.0, clean=True, hpf=0.0):
    """onsets of separate events: [(start sample, level dB)]"""
    x = src(i, clean)
    e = env(hp(x, hpf) if hpf else x)
    lev = 20 * np.log10(e / e.max())
    out, k, n = [], 0, int(gap * SR)
    while k < len(x):
        above = np.nonzero(lev[k:] > thr)[0]
        if not len(above):
            break
        s = k + above[0]
        pk = s + int(np.argmax(e[s:s + n]))
        q = pk
        while q > max(k, pk - n) and lev[q] > lev[pk] - 20:
            q -= 1
        out.append((q, float(lev[pk])))
        k = pk + n
    return out


def cut(i, n, dur, which="loud", pre=0.004, tail=None, **kw):
    """n different events out of recording i; which: loud / mid / soft"""
    ev = [v for v in events(i, **kw) if v[0] + 0.5 * dur * SR < len(src(i, kw.get("clean", True)))]
    ev.sort(key=lambda v: -v[1])
    if which == "mid" and len(ev) > n:
        a = (len(ev) - n) // 2
        ev = ev[a:a + n]
    elif which == "soft" and len(ev) > n:
        ev = ev[max(len(ev) - n - 1, 0):][:n]
    x = src(i, kw.get("clean", True))
    out = []
    for s, _ in ev[:n]:
        a = max(s - int(pre * SR), 0)
        out.append(unit(fade(x[a:a + int(dur * SR)], min(pre, 0.004), tail or dur * 0.4)))
    if not out:
        raise SystemExit("no events in %s" % i)
    return out


def part(i, a, b, fa=0.01, fb=0.05, clean=True):
    return unit(fade(src(i, clean)[int(a * SR):int(b * SR)], fa, fb))


def unit(x):
    """same loudness for every piece before layering"""
    return x * db(-20 - loud(x))


def mix(*layers):
    """layers: (signal, gain dB, start s)"""
    n = max(int(t * SR) + len(s) for s, _, t in layers)
    y = np.zeros(n)
    for s, g, t in layers:
        a = int(t * SR)
        y[a:a + len(s)] += s * db(g)
    return y


def limit(x, top):
    """soft limiter without clicks: gain follows the peaks with a 3 ms window"""
    w = int(0.003 * SR) | 1
    from scipy.ndimage import maximum_filter1d
    need = np.minimum(1.0, top / (maximum_filter1d(np.abs(x), w) + 1e-9))
    return x * uniform_filter1d(need, w)


def pick(lst, k):
    return lst[k % len(lst)]


rng = np.random.default_rng(7)


def rnd(a, b):
    return float(rng.uniform(a, b))


def weave(pieces, seconds, grain=(0.10, 0.26), density=6.0, seed=1):
    """seamless loop: many short overlapping pieces of real friction, placed at random around a circle"""
    r = np.random.default_rng(seed)
    n = int(seconds * SR)
    y = np.zeros(n)
    for k in range(int(seconds * density / np.mean(grain))):
        p = pieces[r.integers(len(pieces))]
        g = int(r.uniform(*grain) * SR)
        if len(p) <= g:
            g = len(p) - 1
        a = r.integers(0, len(p) - g)
        s = p[a:a + g] * np.hanning(g) * db(r.uniform(-5, 2))
        idx = (r.integers(0, n) + np.arange(g)) % n
        y[idx] += s
    return y


def circle(x, cross=0.8):
    """makes a loop out of a stretch of recording by cross-fading its end into its start"""
    c = int(cross * SR)
    t = np.linspace(0, np.pi / 2, c)
    y = x[:-c].copy()
    y[:c] = x[:c] * np.sin(t) + x[-c:] * np.cos(t)
    return y


# ---------------------------------------------------------------------------------------------------------- recipes
S = {}


def sound(name):
    def deco(fn):
        S[name] = fn
        return fn
    return deco


PAVE, PAVE2, PAVE3 = "273115", "273113", "273108"     # sneakers, canvas shoes, gym shoes on paving slabs
WOOD, WOOD2, WOOD3 = "273406", "273407", "273401"     # the same on a wooden floor
SHUF, SAND, SAND2 = "273384", "420061", "420117"      # shuffling sneakers; sandpaper strokes
JACKET, FLAP, BAG = "381656", "280205", "264653"


def grit(n, dur, dark=-6):
    """short rasp of a sole on concrete"""
    return [shelf(hp(x, 300), 3500, dark) for x in cut(SAND, n, dur, "mid", pre=0.02, gap=0.15, thr=-14)]


def cloth(n, dur=0.30):
    # the jacket has a zipper: take the rustles in which it does not jingle, and flatten what is left of it
    key = ("cloth", round(dur, 2))
    if key not in _cache:
        a = cut(JACKET, 40, dur, pre=0.06, gap=0.3, thr=-34) + cut("208689", 8, dur, "mid", pre=0.06, gap=0.4, thr=-20)
        a = [shelf(hp(x, 150), 5000, -3) for x in a]

        def ticks(x):      # buttons and zipper teeth: peaks far above the rustle around them
            e = 20 * np.log10(env(hp(x, 800), 0.002))
            return np.percentile(e, 99.5) - np.percentile(e, 60)
        a.sort(key=lambda x: measure(x)["tone"] + 1.5 * max(ticks(x) - 9, 0))
        _cache[key] = [unit(detone(x, 5)) for x in a[:12]]
    return [pick(_cache[key], k) for k in range(max(n, 6))]


def single(x):
    """True for one clean contact: it starts at once and nothing comparable follows (no second foot in the same take)"""
    e = 20 * np.log10(env(x, 0.006))
    k = int(np.argmax(e))
    late = e[min(k + int(0.07 * SR), len(e) - 1):]
    return k < 0.03 * SR and (not len(late) or late.max() < e[k] - 13)


def contact(n, ids, which, dur=0.20, lo=55):
    per = -(-n // len(ids))
    lists = []
    for i in ids:
        a = [x for x in cut(i, 60, dur, gap=0.2, thr=-24) if single(x)]      # loudest first
        a = a if len(a) >= per else cut(i, per, dur, "mid", gap=0.2, thr=-24)
        if which == "soft":                     # no hissing odd ones among the quiet steps
            a = sorted(a, key=lambda x: measure(x)["cen"])[:max(per, int(len(a) * 0.7))]
            a.sort(key=lambda x: -np.abs(x).max())
        s = {"loud": 0, "mid": (len(a) - per) // 2, "soft": len(a) - per}[which]
        lists.append(a[s:s + per])
    if ids[0] in (PAVE, PAVE2, PAVE3):      # the slabs lay in a box: take the boxiness out, give the sole back its edge
        lists = [[unit(shelf(x - 0.35 * lp(hp(x, 160), 420), 1800, 4)) for x in l] for l in lists]
    return [hp(lists[k % len(ids)][(k // len(ids)) % len(lists[k % len(ids)])], lo) for k in range(n)]


def steps(n, ids, which, dur, bright, g, seed_dark=-8):
    c, r = contact(n, ids, which, dur), grit(n, 0.10, seed_dark)
    return [mix((shelf(pitch(c[k], rnd(0.97, 1.03)), 1500, bright), 0, 0), (pick(r, k), g, 0.018)) for k in range(n)]


S["footstep_walk"] = lambda: steps(6, [PAVE2, PAVE], "soft", 0.17, 0, -18)
S["footstep"] = lambda: steps(8, [PAVE, PAVE3], "mid", 0.14, 2, -14)
S["footstep_sprint"] = lambda: steps(8, [PAVE, PAVE3, PAVE2], "loud", 0.13, 3, -11)
S["footstep_walk_wood"] = lambda: steps(5, [WOOD2, WOOD], "soft", 0.18, 2, -30)
S["footstep_wood"] = lambda: steps(8, [WOOD, WOOD2], "mid", 0.16, 3, -26)
S["footstep_sprint_wood"] = lambda: steps(6, [WOOD3, WOOD], "loud", 0.15, 4, -24)


@sound("footstep_metal")
def _():
    a = [cut("421134", 1, 0.26, clean=False)[0], cut("421147", 1, 0.26, clean=False)[0], part("421141", 0.78, 1.10, 0.004, 0.15)]
    s = contact(6, [PAVE], "mid", 0.14)
    return [mix((damp(detone(pitch(pick(a, k), (1.0, 1.0, 1.06, 0.93, 1.08, 0.95)[k])), 0.03, 0.10), 0, 0), (s[k], -8, 0)) for k in range(6)]


GRAVEL = ("401346", "398778", "422743")               # running and walking on small stones


def gravel(n, which, dur, ids=GRAVEL):
    a = [x for i in ids for x in cut(i, 8, dur, which, pre=0.012, gap=0.24, thr=-20, clean=i != "401346")]
    a.sort(key=lambda x: measure(x)["steady"])
    return [hp(a[k % len(a)], 70) for k in range(n)]


S["footstep_gravel"] = lambda: gravel(8, "mid", 0.22, ("401346", "422743"))
S["footstep_sprint_gravel"] = lambda: [mix((a, 0, 0), (c, -7, 0.004)) for a, c in zip(gravel(6, "loud", 0.20, ("401346",)), contact(6, [PAVE], "loud", 0.14))]
S["footstep_walk_gravel"] = lambda: gravel(6, "mid", 0.30, ("398778",))


@sound("land_soft_gravel")
def _():
    a, g = landing(5, [PAVE, PAVE3], "mid", (0.018, 0.045), -8, -13, -14), gravel(10, "loud", 0.26, ("401346", "422743"))
    return [mix((a[k], -4, 0), (g[k], 0, 0.004), (pitch(g[k + 5], 0.94), -4, 0.05)) for k in range(5)]


@sound("land_hard_gravel")
def _():
    a, g = heavy(5, [PAVE, PAVE3], -12), gravel(10, "loud", 0.34, ("401346", "422743"))
    return [mix((a[k], 0, 0), (g[k], 0, 0.004), (pitch(g[k + 5], 0.9), -3, 0.06)) for k in range(5)]


def sheet(n):
    """thin steel casing under a hand or a foot: a dull bump that is over at once"""
    a = [cut("421141", 1, 0.3, clean=False)[0], cut("421134", 1, 0.26, clean=False)[0], cut("421147", 1, 0.26, clean=False)[0]] + cut("50724", 4, 0.26, "loud", gap=0.25)
    return [damp(detone(lp(hp(pick(a, k), 70), 3500), 5), 0.015, 0.09) for k in range(n)]


@sound("land_soft_metal")
def _():
    a, m = landing(5, [PAVE, PAVE3], "mid", (0.018, 0.045), -8, -13, -24), sheet(7)
    return [mix((a[k], -2, 0), (m[k], 0, 0), (pitch(m[k + 2], 0.95), -4, 0.035)) for k in range(5)]


@sound("land_hard_metal")
def _():
    a, m = heavy(5, [PAVE, PAVE3], -24), sheet(7)
    return [mix((a[k], 0, 0), (pitch(m[k], 0.88), 1, 0), (pitch(m[k + 2], 0.82), -2, 0.03)) for k in range(5)]


@sound("scuff")
def _():
    a = [hp(x, 260) for x in cut(SHUF, 6, 0.24, "mid", pre=0.02, gap=0.3)]
    return [mix((a[k], 0, 0), (x, -9, 0.01)) for k, x in enumerate(grit(6, 0.16))]


@sound("skid")
def _():
    a = [hp(x, 220) for x in cut(SHUF, 6, 0.50, "loud", pre=0.03, gap=0.5)]
    g = cut(SAND, 5, 0.42, "loud", pre=0.03, gap=0.5, thr=-12)
    return [mix((a[k + 1], 0, 0), (shelf(pick(g, k), 3000, -8), -5, 0.02), (pick(g, k + 2), -14, 0.14)) for k in range(5)]


@sound("jump")
def _():
    p, c, g = contact(6, [PAVE3, PAVE], "loud", 0.16), cloth(6), grit(6, 0.13)
    return [mix((p[k], 0, 0), (g[k % len(g)], -11, 0.02), (pick(c, k), -14, 0.03)) for k in range(6)]


def landing(n, ids, which, spread, weight, cl, gr):
    a, b = contact(n, ids, which, 0.22), contact(n, ids[::-1], which, 0.22)
    body = [lp(x, 420) for x in cut("400188", 8, 0.20, "mid", gap=0.5)]
    c, g = cloth(n), grit(n, 0.16)
    return [mix((a[k], 0, 0), (pick(b, k + 3), -1.5, rnd(*spread)), (pick(body, k), weight, 0.004),
                (pick(c, k), cl, 0.03), (g[k % len(g)], gr, 0.02)) for k in range(n)]


S["land_soft"] = lambda: landing(6, [PAVE, PAVE3], "mid", (0.018, 0.045), -10, -13, -14)
S["land_stick"] = lambda: landing(6, [PAVE3, PAVE], "loud", (0.003, 0.010), -7, -18, -18)
S["land_soft_wood"] = lambda: landing(5, [WOOD, WOOD2], "mid", (0.018, 0.045), -8, -13, -26)
S["land_stick_wood"] = lambda: landing(4, [WOOD3, WOOD], "loud", (0.003, 0.010), -6, -18, -28)


def heavy(n, ids, gr):
    a = contact(2 * n, ids, "loud", 0.24)
    f = [cut(i, 1, 0.42, pre=0.006, clean=False)[0] for i in ("346695", "346693", "346692", "346694")]
    c, g = cloth(n, 0.4), grit(n, 0.24)
    return [mix((a[k], 0, 0), (a[k + n], -1, rnd(0.012, 0.03)), (pitch(pick(f, k), (1, 0.95, 1.05, 1, 1.07, 0.93)[k]), 1, 0.008),
                (pick(c, k), -9, 0.05), (pick(g, k), gr, 0.04)) for k in range(n)]


S["land_hard"] = lambda: heavy(6, [PAVE, PAVE3], -8)
S["land_hard_wood"] = lambda: heavy(4, [WOOD3, WOOD], -20)


@sound("roll")
def _():
    # hands - shoulder - back - hip - feet over the cloth of a hoodie
    b = [lp(x, 900) for x in cut("400188", 11, 0.22, "mid", gap=0.5)]
    c, s, g = cloth(8, 0.55), contact(5, [PAVE], "soft", 0.2), grit(5, 0.3)
    out = []
    for k in range(5):
        t = [0.0, rnd(0.07, 0.10), rnd(0.17, 0.21), rnd(0.28, 0.33), rnd(0.43, 0.47)]
        out.append(mix((hp(pick(b, k), 90), -7, t[0]), (pick(b, k + 3), 0, t[1]), (pick(b, k + 5), -3, t[2]), (pick(b, k + 7), -5, t[3]),
                       (s[k], -3, t[4]), (pick(c, k), -3, 0.02), (pick(c, k + 3), -6, 0.22), (pick(g, k), -15, 0.1)))
    return out


@sound("stumble")
def _():
    s, g = contact(12, [PAVE, PAVE3, PAVE2], "mid", 0.2), cut(SHUF, 6, 0.26, "mid", pre=0.02, gap=0.3)
    return [mix((s[3 * k], 0, 0), (hp(g[k], 250), -4, 0.05), (s[3 * k + 1], -3, rnd(0.15, 0.20)), (s[3 * k + 2], -5, rnd(0.31, 0.38))) for k in range(4)]


def falls():
    f = [cut(i, 1, 0.62, pre=0.01, clean=False)[0] for i in ("346692", "346693", "346694", "346695")]
    return f + [detone(part("187136", 0.35, 0.90, 0.004, 0.2))]


@sound("bail")
def _():
    f, c, g = falls(), cloth(7, 0.5), cut(SAND, 6, 0.45, "mid", pre=0.02, gap=0.4, thr=-12)
    s = contact(6, [PAVE, PAVE3], "loud", 0.18)
    b = [lp(x, 1200) for x in cut("400188", 11, 0.2, "mid", gap=0.5)]
    return [mix((pick(f, k), 2, 0), (s[k], -5, rnd(0.0, 0.02)), (pick(b, k), -4, rnd(0.12, 0.2)), (pick(b, k + 4), -8, rnd(0.26, 0.36)),
                (pick(c, k), -5, 0.06), (shelf(pick(g, k), 3000, -9), -10, 0.14)) for k in range(6)]


@sound("body_thud")
def _():
    # one limb or the back hitting the ground (ragdoll)
    b = cut("400188", 11, 0.26, "loud", gap=0.5)
    d = cut("235929", 5, 0.3, "loud", gap=0.5)
    c = cloth(8, 0.25)
    return [mix((lp(pick(b, k), 1800), 0, 0), (hp(pick(d, k), 50), -5, 0.004), (pick(c, k), -9, 0.02)) for k in range(8)]


@sound("get_up")
def _():
    c, g, s = cloth(9, 0.5), cut(SHUF, 6, 0.28, "soft", pre=0.02, gap=0.3), contact(4, [PAVE2], "soft", 0.2)
    return [mix((pick(c, k), 0, 0), (pick(c, k + 4), -3, 0.34), (hp(g[k], 250), -5, 0.18), (s[k], -5, 0.58)) for k in range(4)]


# --- hands and walls
def palms(n, dur=0.16):
    """bare palm on a concrete wall; the close microphone makes the wall boom, so the low end is taken out"""
    ids = ("369117", "369116", "369114", "369115", "389990", "369079")
    a = [damp(hp(cut(i, 1, dur, clean=False, pre=0.002)[0], 170), 0.012, 0.085) for i in ids]
    return [shelf(detone(pitch(pick(a, k), rnd(0.96, 1.04) if k < len(a) else rnd(1.06, 1.1))), 4000, -2) for k in range(n)]


def skin(n):
    return [lp(hp(x, 250), 7000) for x in cut("413292", n, 0.10, "loud", pre=0.002, gap=0.4)]


def sole(n, which="mid"):
    """shoe against a vertical wall: step without the floor's weight, then rubber scraping"""
    a = [shelf(hp(x, 110), 1500, 2) for x in contact(n, [PAVE3, PAVE], which, 0.16)]
    r = [hp(x, 350) for x in cut(SHUF, 6, 0.16, "mid", pre=0.01, gap=0.3)]
    return [mix((a[k], 0, 0), (pick(r, k), -5, 0.02)) for k in range(n)]


@sound("grab")
def _():
    p, k2, w, r, c = palms(6), skin(6), sole(6, "soft"), grit(6, 0.14), cloth(6)
    return [mix((p[k], 0, 0), (pick(p, k + 2), -3, rnd(0.012, 0.04)), (pick(k2, k), -8, 0), (pick(r, k), -16, 0.03),
                (w[k], -6, rnd(0.07, 0.13)), (pick(c, k), -17, 0.03)) for k in range(6)]


@sound("vault_slap")
def _():
    p, k2, r, c = palms(8), skin(8), grit(8, 0.12), cloth(8)
    return [mix((p[k], 0, 0), (pick(k2, k), -6, 0.001), (pick(r, k), -18, 0.03), (pick(c, k), -15, 0.04)) for k in range(8)]


@sound("shimmy")
def _():
    # hanging on an edge: one hand lets go and sets down again, a sole rubs along the wall
    p, g, w, c = palms(8), grit(8, 0.16), sole(8, "soft"), cloth(8, 0.34)
    return [mix((pick(g, k), -7, 0), (lp(p[k], 5000), -3, rnd(0.10, 0.14)), (hp(w[k], 200), -6, rnd(0.17, 0.24)), (pick(c, k + 3), -10, 0.02)) for k in range(8)]


@sound("vault_slap_wood")
def _():
    w = [lp(hp(x, 90), 2500) for x in contact(5, [WOOD, WOOD2], "mid", 0.18)]
    k2, c = skin(6), cloth(6)
    return [mix((pick(k2, k), 0, 0), (w[k], -3, 0), (pick(c, k), -15, 0.04)) for k in range(5)]


@sound("vault_slap_metal")
def _():
    m, k2, c, p = sheet(6), skin(6), cloth(6), palms(6)
    return [mix((pick(k2, k), 0, 0), (m[k], -2, 0), (p[k], -6, 0), (pick(c, k), -15, 0.04)) for k in range(6)]


@sound("grab_metal")
def _():
    m, k2, w, c = sheet(6), skin(6), sole(6, "soft"), cloth(6)
    return [mix((pick(k2, k), 0, 0), (pick(k2, k + 2), -4, rnd(0.015, 0.04)), (m[k], -4, 0), (w[k], -7, rnd(0.07, 0.13)), (pick(c, k), -15, 0.03)) for k in range(6)]


@sound("climb")
def _():
    c, w, p = cloth(9, 0.45), sole(10, "soft"), palms(5)
    return [mix((pick(c, k), 0, 0), (w[k], -2, 0.08), (p[k], -8, 0.20), (w[k + 5], -4, rnd(0.26, 0.32)), (pick(c, k + 4), -5, 0.28)) for k in range(5)]


@sound("step_up")
def _():
    s, w, c = contact(5, [PAVE, PAVE3], "mid", 0.2), sole(5, "soft"), cloth(6)
    return [mix((w[k], -6, 0), (s[k], 0, 0.045), (pick(c, k), -11, 0.03)) for k in range(5)]


S["wall_step"] = lambda: sole(8)


@sound("wall_kick")
def _():
    w, c, g = sole(5, "loud"), cloth(6), grit(5, 0.2)
    b = [lp(x, 500) for x in cut("400188", 6, 0.16, "mid", gap=0.5)]
    return [mix((w[k], 0, 0), (b[k], -8, 0), (pick(g, k), -8, 0.03), (pick(c, k), -8, 0.05)) for k in range(5)]


@sound("bar_catch")
def _():
    # hands close around a pipe: the pipe only gets out a short clank before the palms damp it
    m = [damp(detone(hp(cut(i, 1, 0.34, clean=False, pre=0.002)[0], 110), 5), 0.02, 0.10) for i in ("369132", "369081", "369111", "369119", "369088")]
    k2, l, c = skin(6), cut("127555", 8, 0.2, "mid", pre=0.02, gap=0.3), cloth(6)
    return [mix((m[k], -2, 0), (pick(k2, k), 0, 0.002), (pick(l, k), -13, 0.05), (pick(c, k), -15, 0.05)) for k in range(5)]


@sound("bar_swing")
def _():
    # grip turning on the bar + clothes
    l = [hp(x, 120) for x in cut("127555", 8, 0.34, "loud", pre=0.05, gap=0.4)]
    c = cloth(8, 0.5)
    return [mix((pick(l, k), 0, 0.03), (pick(c, k), 1, 0)) for k in range(6)]


# --- sliding
@sound("slide_start")
def _():
    f = [lp(x, 1500) for x in cut("400188", 8, 0.2, "mid", gap=0.5)]
    g, c, s = cut(SAND, 5, 0.3, "mid", pre=0.02, gap=0.4, thr=-12), cloth(6, 0.35), cut(SHUF, 5, 0.25, "loud", pre=0.02, gap=0.3)
    return [mix((f[k], -2, 0.03), (shelf(pick(g, k), 3000, -7), -5, 0), (hp(s[k], 250), -4, 0), (pick(c, k), -5, 0.02)) for k in range(4)]


@sound("slide_loop")
def _():
    # jeans and rubber over concrete
    a = [x[int(0.02 * SR):-int(0.06 * SR)] for i in (SAND, SAND2) for x in cut(i, 9, 0.34, "loud", pre=0.0, gap=0.3, thr=-12)]
    b = [x for x in cut(SHUF, 8, 0.34, "loud", pre=0.0, gap=0.35)]
    c = [x for x in cloth(8, 0.4)]
    return [weave([shelf(hp(x, 120), 2500, -9) for x in a], 3.2, seed=3) + 0.8 * weave([hp(x, 120) for x in b], 3.2, seed=4) + 0.6 * weave(c, 3.2, seed=5)]


@sound("slide_box_loop")
def _():
    # trousers over the top of a block: softer, more cloth
    a = [x[int(0.02 * SR):-int(0.06 * SR)] for x in cut(SAND2, 9, 0.34, "mid", pre=0.0, gap=0.3, thr=-14)]
    c = cloth(9, 0.45)
    r = [part("94714", t, t + 0.5) for t in np.arange(1.0, 9.0, 0.9)]
    return [0.55 * weave([shelf(hp(x, 120), 1800, -12) for x in a], 3.0, seed=6) + 1.0 * weave(c, 3.0, seed=7) + 0.7 * weave([hp(x, 200) for x in r], 3.0, seed=8)]


@sound("slide_metal_loop")
def _():
    # trousers and hands over a steel duct: cloth, a soft scrape, the casing booming a little underneath
    c, r = cloth(9, 0.45), cut("14186", 6, 0.4, "loud", pre=0.0, gap=0.4, thr=-16)
    m = [lp(hp(x, 60), 420) for x in sheet(7)]
    s = [lp(hp(detone(x, 4), 500), 3200) for x in cut("340522", 8, 0.34, "mid", pre=0.0, gap=0.3, thr=-16)]
    return [1.0 * weave(c, 3.0, seed=21) + 0.8 * weave([hp(x, 140) for x in r], 3.0, seed=22) + 0.5 * weave(m, 3.0, grain=(0.08, 0.16), seed=23) + 0.22 * weave(s, 3.0, seed=24)]


@sound("slide_gravel_loop")
def _():
    g = [x[int(0.03 * SR):] for x in gravel(14, "loud", 0.30)]
    return [weave(g, 3.0, grain=(0.08, 0.2), density=7, seed=25) + 0.35 * weave(cloth(8, 0.4), 3.0, seed=26)]


# --- air and cloth
@sound("cloth_whip")
def _():
    a = cloth(6, 0.28) + [hp(part("389170", 0.10, 0.42), 120)] + [hp(x, 140) for x in cut(FLAP, 4, 0.22, "loud", pre=0.04, gap=0.5)]
    return a[:8]


def air(ids, n, p, dur=0.6):
    out = []
    for k in range(n):
        x = src(pick(ids, k), False)
        e = env(x, 0.02)
        pk = int(np.argmax(e))
        a = pk
        while a > 0 and e[a] > e[pk] * 0.04:
            a -= 1
        x = pitch(x[a:a + int(dur * SR)], p * rnd(0.97, 1.03))
        out.append(unit(hp(fade(x, 0.012, 0.12), 60)))
    return out


@sound("whoosh_flip")
def _():
    a, c = air(("60016", "60027", "60011", "60022", "60017", "60002"), 6, 0.86), cloth(8, 0.36)
    return [mix((detone(lp(a[k], 5000), 8), 0, 0), (pick(c, k), -5, 0.04)) for k in range(6)]


@sound("whoosh_twist")
def _():
    a, c = air(("395353", "60023", "60029", "395341", "59994"), 5, 0.95), cloth(8, 0.3)
    return [mix((detone(a[k], 8), 0, 0), (pick(c, k + 2), -4, 0.02)) for k in range(5)]


def edge(n):
    """the thin hiss a blade adds on top of the air it pushes"""
    return [hp(air(("336983", "75536", "75540", "75541", "75543"), n, 1.0, 0.35)[k], 2500) for k in range(n)]


@sound("swing_light")
def _():
    a, h = air(("395265", "59995", "60005", "395266", "60001", "60004", "394877", "395264"), 8, 1.05, 0.42), edge(8)
    return [mix((detone(a[k], 8), 0, 0), (h[k], -15, 0)) for k in range(8)]


@sound("swing_heavy")
def _():
    a, h, c = air(("60007", "60003", "60009", "60030", "60013", "59992"), 6, 0.84, 0.5), edge(6), cloth(7)
    return [mix((detone(a[k], 8), 0, 0), (h[k], -16, 0.02), (pick(c, k), -11, 0.05)) for k in range(6)]


@sound("swing_spin")
def _():
    a, b, h = air(("60022", "60016", "60011", "60017"), 4, 0.95, 0.8), air(("60007", "395336", "60003", "60030"), 4, 0.9), edge(4)
    return [mix((detone(a[k], 8), -2, 0), (detone(b[k], 8), 0, 0.14), (h[k], -16, 0.15)) for k in range(4)]


@sound("kick_whoosh")
def _():
    a, c = air(("395339", "395341", "60024", "395353", "60023"), 5, 0.9, 0.4), cloth(7, 0.24)
    return [mix((detone(lp(a[k], 4500), 8), 0, 0), (pick(c, k), -3, 0.01)) for k in range(5)]


# --- steel
def steel(i, a, b, hold, t20, over=5):
    return damp(detone(hp(part(i, a, b, 0.006, 0.06, False), 350), over), hold, t20)


@sound("sword_draw")
def _():
    t = [v[0] / SR for v in events("245204", 0.7, -18, False)][:5]
    a = [steel("245204", max(x - 0.05, 0), x + 0.42, 0.28, 0.10) for x in t]
    c = cloth(7)
    return [mix((a[k], 0, 0), (pick(c, k), -6, 0)) for k in range(len(a))]


@sound("sword_return")
def _():
    a = [steel("336982", 0.12, 0.40, 0.2, 0.08), steel("336983", 0.0, 0.2, 0.12, 0.08), steel("394338", 0.10, 0.62, 0.45, 0.08), steel("336982", 0.18, 0.40, 0.2, 0.08)]
    c, l = cloth(8, 0.34), cut("406233", 2, 0.16, clean=False, gap=0.5)
    return [mix((a[k], -4, 0), (pick(c, k), 0, 0.03), (pitch(pick(l, k), 1 + 0.05 * k), -5, len(a[k]) / SR * 0.8)) for k in range(4)]


def straw(n, dur=0.26):
    a = cut("250842", 9, dur, "loud", pre=0.01, gap=0.2, clean=False) + cut("259697", 6, dur, "mid", pre=0.01, gap=0.3, clean=False)
    return [shelf(hp(pick(a, k), 400), 6000, -5) for k in range(n)]


def chop(n):
    a = cut("386222", 6, 0.20, clean=False, gap=1.0) + cut("269484", 5, 0.16, clean=False, gap=0.5)
    return [detone(hp(pick(a, k), 90), 6) for k in range(n)]


def punch(n):
    a = [damp(hp(part(i, 0.0, 0.22, 0.002, 0.08, False), 65, 3), 0.025, 0.06) for i in ("348243", "348244")]      # no boom after the punch
    a += [cut("405705", 1, 0.22, clean=False)[0]] + [damp(hp(cut(i, 1, 0.22, clean=False, pre=0.002)[0], 60), 0.03, 0.10) for i in ("369084", "369104")]
    return [pitch(pick(a, k), (1, 1, 1, 1, 1, 0.92, 1.08, 1.1)[k % 8]) for k in range(n)]


def bite(n):
    """blade going into something soft and tough"""
    a = cut("411743", 6, 0.14, clean=False, gap=0.16) + cut("259559", 4, 0.14, clean=False, gap=0.4)
    return [detone(hp(pick(a, k), 200), 6) for k in range(n)]


@sound("blade_hit")
def _():
    b, s, c, p = bite(8), straw(8), chop(8), punch(8)
    return [mix((b[k], 0, 0), (c[k], -4, 0.002), (s[k], -2, 0.01), (lp(p[k], 300), -6, 0.002)) for k in range(8)]


@sound("plunge_hit")
def _():
    b, s, p = bite(8), straw(8, 0.4), punch(8)
    return [mix((b[k], 1, 0), (b[k + 4], -4, 0.05), (pick(s, k + 2), -1, 0.015), (p[k], 0, 0.004)) for k in range(4)]


@sound("kick_hit")
def _():
    p, c, s, k2 = punch(8), cloth(8, 0.22), straw(8), skin(8)
    return [mix((p[k], 0, 0), (pick(k2, k), -8, 0), (pick(c, k), -14, 0.01), (s[k], -13, 0.015)) for k in range(8)]


@sound("stomp_hit")
def _():
    p, s, f = punch(8), contact(5, [PAVE3], "loud", 0.16), straw(8)
    b = cut("400188", 5, 0.24, "loud", gap=0.5)
    return [mix((p[k], 0, 0), (s[k], -4, 0), (b[k], -3, 0.003), (pick(f, k + 1), -5, 0.02)) for k in range(5)]


@sound("drop_impact")
def _():
    a = heavy(4, [PAVE3, PAVE], -9)
    b = cut("400188", 4, 0.3, "loud", gap=0.5)
    return [mix((a[k], 0, 0), (pitch(b[k], 0.85), -2, 0.01)) for k in range(4)]


@sound("dummy_break")
def _():
    cr = [part("164472", 0.15, 0.45, 0.003, 0.15, False), part("144945", 0.0, 0.7, 0.003, 0.3, False), cut("144890", 1, 0.35, clean=False)[0], cut("320733", 1, 0.3, clean=False, gap=0.5)[0]]
    cl = [cut(i, 1, 0.55, clean=False)[0] for i in ("349265", "349263", "349266", "349264")]
    s, p = straw(8, 0.45), punch(4)
    return [mix((hp(cr[k], 120), 0, 0), (hp(cl[k], 90), -3, 0.05), (s[k], -2, 0.03), (s[k + 4], -4, 0.2), (p[k], -5, 0)) for k in range(4)]


@sound("blade_stone")
def _():
    # edge against concrete: dense steel, gone after a tenth of a second, with grit
    ids = ("326848", "326838", "326800", "326795", "326782")
    m = [damp(detone(hp(cut(i, 1, 0.30, clean=False, pre=0.002)[0], 700), 4), 0.012, 0.055) for i in ids]
    g = [damp(shelf(part("340510", 0.25 + 0.05 * k, 0.45 + 0.05 * k, 0.004, 0.12, False), 5000, -5), 0.01, 0.08) for k in range(5)]
    return [mix((detone(m[k], 4), 0, 0), (detone(g[k], 5), -5, 0.004)) for k in range(5)]


@sound("blade_wood")
def _():
    c, m = chop(5), [damp(detone(hp(cut(i, 1, 0.2, clean=False, pre=0.002)[0], 900), 4), 0.008, 0.04) for i in ("326848", "326800", "326782", "326795", "326838")]
    return [detone(mix((c[k], 0, 0), (m[k], -14, 0)), 7) for k in range(5)]


@sound("blade_metal")
def _():
    ids = ("326841", "326851", "326802", "326850")
    return [damp(detone(hp(cut(i, 1, 0.4, clean=False, pre=0.002)[0], 500), 4), 0.02, 0.10) for i in ids]


# --- voice: breath only, very low in the mix
# one man breathing through the mouth: bright (in) and dark (out) breaths take turns
IN_AT = [("345464", c) for c in (1.04, 1.93, 2.86, 3.74, 4.67)]
OUT_AT = [("345464", c) for c in (1.50, 2.42, 3.29, 4.24, 5.14)]


def breath(at, half):
    return [unit(detone(lp(hp(part(i, c - half, c + half, 0.05, 0.09), 200), 6500), 5)) for i, c in at]


S["breath_in"] = lambda: breath(IN_AT, 0.17)
S["breath_out"] = lambda: breath(OUT_AT, 0.18)


@sound("effort_jump")
def _():
    a = [part("390769", 0.04, 0.30, 0.01, 0.15, False)] + breath(OUT_AT, 0.12)
    return [detone(lp(hp(pitch(a[k], (1, 1.05, 1.0, 1.1, 0.96, 1.04)[k]), 220), 6000), 6) for k in range(6)]


def grunts(n, dur, which):
    return [detone(lp(hp(x, 130), 5000), 7) for x in cut("319104", n, dur, which, pre=0.03, gap=0.45, thr=-24)]


S["effort_climb"] = lambda: grunts(4, 0.42, "soft")
S["effort_land"] = lambda: grunts(4, 0.30, "mid")


# --- phone and menu
def shell(n):
    """hard plastic on hard plastic: the first 60 ms of handsets being put down"""
    a = [cut("422649", 1, 0.09, clean=False, pre=0.001)[0], cut("406233", 1, 0.09, clean=False, pre=0.001)[0], cut("422651", 1, 0.09, clean=False, pre=0.001)[0]]
    a = [damp(detone(hp(x, 180), 6), 0.010, 0.035) for x in a]
    return [pitch(pick(a, k), (1.0, 1.0, 1.0, 1.12)[k % 4]) for k in range(n)]


def snap(n, which="loud"):
    """the spring of a small switch"""
    return [hp(x, 700) for x in cut("366897", n, 0.05, which, clean=False, gap=0.25, pre=0.001)]


@sound("phone_hinge")
def _():
    # the lid leaves its catch
    return [mix((x, 0, 0), (y, -9, 0.022)) for x, y in zip(snap(4, "mid"), snap(4, "soft"))]


@sound("phone_lid_open")
def _():
    # starts with the stop: the menu plays it in the moment in which the lid gets there
    b, t, t2 = shell(4), snap(4), snap(4, "soft")
    return [mix((shelf(pitch(b[k], 1.22), 2500, 4), 0, 0), (t[k], 0, 0), (t2[k], -9, 0.028 + 0.004 * k)) for k in range(4)]


@sound("phone_lid_close")
def _():
    # both halves clap together: lower, firmer, one short after-knock
    b, t, k2 = shell(8), snap(4), [lp(x, 1400) for x in skin(4)]
    return [mix((pitch(b[k], 0.92), 1, 0), (k2[k], -3, 0), (t[k], -4, 0.001), (b[k + 1], -11, 0.034 + 0.004 * k)) for k in range(4)]


# The one place with notes: the little speaker of the phone.  Own note pairs, no known tune.
def beep(pair, dur, drive=2.2):
    """two tones at once, squeezed through a small loudspeaker: 450 - 3800 Hz, slightly overdriven"""
    t = np.arange(int(dur * SR)) / SR
    x = sum(np.sin(2 * np.pi * f * t) + 0.18 * np.sin(6 * np.pi * f * t) for f in pair) / len(pair)
    x = fade(x, 0.003, min(0.012, dur * 0.4)) * np.exp(-t * 2.5)
    x = np.concatenate([np.zeros(300), np.tanh(drive * x), np.zeros(700)])
    x = lp(hp(x, 450, 3), 3800, 3)
    return unit(fade(x, 0.001, 0.004))


def tune(notes):
    """[(start s, pair, length s, dB)] with a key click under the first one"""
    return mix(*[(beep(p, d), g, t) for t, p, d, g in notes])


def keys(n, which="mid"):
    return [hp(x, 300) for x in cut("202909", n, 0.06, which, clean=False, gap=0.06, pre=0.002)]


def menu(n, notes, click=-5, which="mid"):
    return [mix((c, click, 0), (tune(notes), 0, 0.004)) for c in keys(n, which)]


S["phone_move"] = lambda: [mix((c, -3, 0), (beep(p, 0.040), -2, 0.004)) for c, p in zip(keys(4), ((770, 1180), (770, 1240), (820, 1180), (820, 1240)))]
S["phone_tick"] = lambda: [mix((c, 0, 0), (beep((1480,), 0.016), -5, 0.003)) for c in keys(4, "soft")]
S["phone_select"] = lambda: menu(3, [(0, (880, 1320), 0.075, 0)], which="loud")
S["phone_back"] = lambda: menu(3, [(0, (940, 1250), 0.040, 0), (0.050, (700, 930), 0.055, 0)])
S["phone_page"] = lambda: menu(3, [(0, (740, 1110), 0.035, 0), (0.042, (990, 1480), 0.050, 0)])
S["phone_toggle"] = lambda: menu(3, [(0, (1050, 1570), 0.030, 0), (0.045, (1050, 1570), 0.022, -4)], click=-2)
S["phone_error"] = lambda: menu(3, [(0, (480, 515), 0.070, 0), (0.095, (480, 515), 0.090, 0)])
S["phone_boot"] = lambda: [tune([(0, (588,), 0.09, -3), (0.10, (784,), 0.09, -2), (0.20, (698,), 0.09, -1), (0.30, (1047, 1568), 0.26, 0)])]
S["phone_off"] = lambda: [tune([(0, (1047, 1568), 0.09, -1), (0.10, (784,), 0.09, -2), (0.20, (523,), 0.18, -3)])]
TONES = ("phone_move", "phone_tick", "phone_select", "phone_back", "phone_page", "phone_toggle", "phone_error", "phone_boot", "phone_off")

S["phone_pocket"] = lambda: [mix((a, 0, 0), (b, -3, 0.22)) for a, b in zip(cloth(8, 0.45)[:3], cloth(8, 0.4)[3:6])]

# --- loops in the air
@sound("wind_loop")
def _():
    x = hp(src("180328", False)[int(0.3 * SR):int(6.3 * SR)], 70)
    y = detone(shelf(x, 700, 9), 5)
    return [circle(y, 1.2)]


@sound("cloth_loop")
def _():
    f = cut(FLAP, 14, 0.3, "loud", pre=0.06, gap=0.3)
    return [weave([shelf(hp(x, 130), 1200, 4) for x in f], 3.0, grain=(0.12, 0.25), density=2.6, seed=11) + 0.5 * weave(cloth(9, 0.4), 3.0, density=3, seed=12)]


@sound("ambience_loop")
def _():
    # open place, far city, light wind
    a = detone(lp(hp(src("166171", False)[:int(7.4 * SR)], 90), 3800), 4)
    w = hp(src("180328", False)[int(0.2 * SR):int(6.8 * SR)], 80)
    return [tile(unit(circle(a, 1.4)), unit(circle(w, 1.4)) * 0.5)]


@sound("city_loop")
def _():
    # Manhattan at night from across the river: the hum of a big city without single cars
    x = hp(src("212146", False)[int(1.0 * SR):int(26.0 * SR)], 60)
    return [circle(detone(lp(x, 5000), 5), 3.0)]


@sound("roof_wind_loop")
def _():
    # light wind on top of a building
    x = hp(src("350578", False)[int(0.2 * SR):int(10.4 * SR)], 90)
    return [circle(detone(shelf(x, 600, 5), 5), 2.0)]


def tile(a, b):
    """two loops of different length on top of each other, trimmed to the longer one"""
    if len(b) < len(a):
        b = np.concatenate([b, b])
        n = len(a)
        c = int(0.8 * SR)
        t = np.linspace(0, np.pi / 2, c)
        b2 = b[:n].copy()
        b2[:c] = b[:c] * np.sin(t) + b[n:n + c] * np.cos(t)
        return a + b2
    return a + b[:len(a)]


# ---------------------------------------------------------------------------------------------------------- output


def finish(name, x):
    if name.endswith("_loop"):
        n = SR // 2                                     # around the circle, so that the seam stays seamless
        x = untone(np.concatenate([x[-n:], x, x[:n]]))[n:-n]
        x = x - x.mean()
        x = x * db(-23 - 10 * np.log10(np.mean(x ** 2) + 1e-12))
        return limit(x, db(-3))
    e = env(x, 0.01)
    on = np.nonzero(e > e.max() * 0.004)[0]
    x = x[max(on[0] - 40, 0):on[-1] + 1]
    if name not in TONES:
        x = untone(x)
    x = fade(x - x.mean(), 0.0015, min(0.05, len(x) / SR * 0.35))
    for _ in range(3):
        x = limit(x * db(-16 - loud(x)), db(-1.6))
    return fade(x, 0.0015, 0.01)


def write(name, x):
    p = os.path.join(OUT, name)
    i = (np.clip(x, -1, 1) * 32767 + rng.uniform(-0.5, 0.5, len(x))).astype(np.int16)
    if name.endswith("_loop"):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "s16le", "-ar", str(SR), "-ac", "1", "-i", "-", "-c:a", "libvorbis", "-q:a", "5",
                        "-map_metadata", "-1", p + ".ogg"], input=i.tobytes(), check=True)
    else:
        wavfile.write(p + ".wav", SR, i)


def fetch():
    import time
    os.makedirs(SRC, exist_ok=True)
    for i, s in SOURCES["files"].items():
        p = os.path.join(SRC, i + ".wav")
        if not os.path.exists(p):
            subprocess.run(["curl", "-sSL", "--fail", "--retry", "5", "-o", p, SOURCES["mirror"] % (s["split"], i)], check=True)
            time.sleep(0.3)


def main():
    global SRC, rng
    a = sys.argv[1:]
    if "--src" in a:
        SRC = a[a.index("--src") + 1]
    if "--fetch" in a:
        fetch()
        return
    only = a[a.index("--only") + 1].split(",") if "--only" in a else None
    os.makedirs(OUT, exist_ok=True)
    for name, fn in S.items():
        if only and not any(name.startswith(o) for o in only):
            continue
        rng = np.random.default_rng(sum(map(ord, name)))
        takes = fn()
        for k, x in enumerate(takes):
            write(name if name.endswith("_loop") else "%s_%d" % (name, k + 1), finish(name, x))
        print("%-22s %d" % (name, len(takes)))
    if "--used" in a:
        print("USED", json.dumps(sorted(USED)))


if __name__ == "__main__":
    main()
