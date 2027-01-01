#!/usr/bin/env python3
"""Synthesises every sound effect of the game into assets/audio/*.wav (44.1 kHz, 16 bit, mono).

    python3 tools/make_sounds.py            # writes <repo>/assets/audio/*.wav and prints a loudness table
    python3 tools/make_sounds.py --only footstep,land     # only names starting with one of these prefixes

Design notes are in docs/SOUND_DESIGN.md.  Nothing here is a recording: every sound is built from filtered noise bursts,
noise-excited resonators ("modal" knocks), pitch-dropping body thumps, granular friction and a short early-reflection
reverb, layered the way foley is layered (transient + body + friction + cloth).  numpy only, deterministic (fixed seeds).

Files named <base>_<n>.wav are takes of the same sound; Sfx.play(&"<base>") picks one at random.
Files named *_loop.wav are seamless loops (built with circular filters, so the end runs into the start).
"""
import os
import struct
import sys

import numpy as np

SR = 44100
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "assets", "audio")


# ======================================================================================================================
# building blocks
# ======================================================================================================================
def n_of(dur):
    return int(round(dur * SR))


def tt(n):
    return np.arange(n) / SR


def db(x):
    return 10.0 ** (x / 20.0)


def _skirt(f, lo, hi, width_oct):
    """smooth band response (raised cosine in log frequency), 0..1"""
    g = np.ones_like(f)
    lf = np.log2(np.maximum(f, 1e-3))
    if lo:
        x = np.clip((lf - (np.log2(lo) - width_oct)) / width_oct, 0, 1)
        g *= 0.5 - 0.5 * np.cos(np.pi * x)
    if hi:
        x = np.clip(((np.log2(hi) + width_oct) - lf) / width_oct, 0, 1)
        g *= 0.5 - 0.5 * np.cos(np.pi * x)
    return g


def band(x, lo=None, hi=None, width=0.5, tilt=0.0, circular=False):
    """Band-limit x between lo and hi Hz (None = open). tilt = dB per octave around 1 kHz (negative = darker).
    circular=True keeps the filter periodic (for loops); otherwise the signal is padded so nothing wraps around."""
    n = len(x)
    pad = 0 if circular else n_of(0.06)
    xp = np.concatenate([np.zeros(pad), x, np.zeros(pad)]) if pad else x
    X = np.fft.rfft(xp)
    f = np.fft.rfftfreq(len(xp), 1.0 / SR)
    g = _skirt(f, lo, hi, width)
    if tilt:
        g *= db(tilt * np.log2(np.maximum(f, 20.0) / 1000.0))
    y = np.fft.irfft(X * g, len(xp))
    return y[pad:pad + n] if pad else y


def peaks(x, formants, floor_db=-30.0, circular=False):
    """Shape noise with resonances: formants = [(freq, bandwidth_hz, gain_db), ...] on top of a quiet floor."""
    n = len(x)
    pad = 0 if circular else n_of(0.05)
    xp = np.concatenate([np.zeros(pad), x, np.zeros(pad)]) if pad else x
    X = np.fft.rfft(xp)
    f = np.fft.rfftfreq(len(xp), 1.0 / SR)
    g = np.full_like(f, db(floor_db))
    for fc, bw, gain in formants:
        g += db(gain) / (1.0 + ((f - fc) / (bw / 2.0)) ** 2)
    y = np.fft.irfft(X * g, len(xp))
    return y[pad:pad + n] if pad else y


def env_ad(n, attack, decay, hold=0.0):
    """smooth attack, optional hold, exponential decay (seconds)"""
    t = tt(n)
    a = np.clip(t / max(attack, 1e-5), 0, 1)
    a = 0.5 - 0.5 * np.cos(np.pi * a)
    d = np.exp(-np.maximum(t - attack - hold, 0.0) / max(decay, 1e-5))
    return a * d


def env_bell(n, centre, width, skew=1.0):
    """bell-shaped swell; centre and width in seconds, skew > 1 = slower tail"""
    t = tt(n)
    w = np.where(t < centre, width, width * skew)
    return np.exp(-0.5 * ((t - centre) / w) ** 2)


def fade(x, fin=0.002, fout=0.01):
    y = x.copy()
    a, b = min(n_of(fin), len(y) // 2), min(n_of(fout), len(y) // 2)
    if a:
        y[:a] *= 0.5 - 0.5 * np.cos(np.pi * np.arange(a) / a)
    if b:
        y[-b:] *= 0.5 + 0.5 * np.cos(np.pi * np.arange(b) / b)
    return y


def mix(dur, *layers):
    """layers = (signal, start_seconds, gain). Returns a buffer of `dur` seconds (grows if a layer is longer)."""
    n = n_of(dur)
    for s, at, _g in layers:
        n = max(n, max(0, n_of(at)) + len(s))
    out = np.zeros(n)
    for s, at, g in layers:
        i = max(0, n_of(at))
        out[i:i + len(s)] += s * g
    return out


def norm(x):
    m = np.max(np.abs(x))
    return x / m if m > 0 else x


def thump(rng, f=70.0, drop=2.0, glide=0.018, decay=0.06, dur=None, drive=1.6, air=0.25):
    """Resonant body thump: a tone that drops from f*drop to f within `glide` s and dies away, slightly overdriven and
    mixed with low band noise with the same envelope so it is a thud, not a beep."""
    dur = dur or decay * 7 + 0.02
    n = n_of(dur)
    t = tt(n)
    freq = f * (1.0 + (drop - 1.0) * np.exp(-t / glide))
    ph = 2 * np.pi * np.cumsum(freq) / SR
    e = env_ad(n, 0.0015, decay)
    tone = np.tanh(np.sin(ph) * drive) / np.tanh(drive)
    puff = norm(band(rng.standard_normal(n), f * 0.7, f * 4.5, width=0.8))
    return (tone * (1 - air) + puff * air) * e


def modal(rng, freqs, decays, amps, excite=0.004, dur=None, lo=200.0, hi=9000.0):
    """Struck object: a short noise burst (the hit) rings a set of resonances. No clean sine onset, every take differs."""
    dur = dur or max(decays) * 7 + 0.02
    n = n_of(dur)
    t = tt(n)
    ir = np.zeros(n)
    for f, d, a in zip(freqs, decays, amps):
        ir += a * np.sin(2 * np.pi * f * t + rng.uniform(0, 2 * np.pi)) * np.exp(-t / d)
    ne = max(8, n_of(excite))
    ex = band(rng.standard_normal(ne), lo, hi, width=1.0) * np.hanning(ne * 2)[ne:]
    y = np.convolve(ex, ir)[:n]
    return norm(y) * env_ad(n, 0.0005, max(decays) * 3, hold=max(decays))


def burst(rng, dur, lo, hi, attack=0.001, decay=0.01, tilt=0.0, width=0.6):
    """plain filtered noise burst"""
    n = n_of(dur)
    return norm(band(rng.standard_normal(n), lo, hi, width=width, tilt=tilt)) * env_ad(n, attack, decay)


def grain_env(rng, n, rate, glen=0.006, jitter=0.7, periodic=False):
    """random train of tiny windows = the stick-slip / crackle structure of friction, straw and grit"""
    e = np.zeros(n)
    count = max(1, int(rate * n / SR))
    g = max(8, n_of(glen))
    win = np.hanning(g)
    for _ in range(count):
        i = rng.integers(0, n if periodic else max(1, n - g))
        a = rng.uniform(1 - jitter, 1.0) ** 2
        if periodic:
            idx = (i + np.arange(g)) % n
            e[idx] += win * a
        else:
            e[i:i + g] += win[:len(e[i:i + g])] * a
    return e / max(np.max(e), 1e-9)


def scuff(rng, dur=0.1, lo=1300.0, hi=8000.0, attack=0.012, decay=0.04, rate=500.0, grit=0.6, tilt=-2.0):
    """shoe rubber dragging over concrete: band noise broken up by grains"""
    n = n_of(dur)
    x = norm(band(rng.standard_normal(n), lo, hi, width=0.7, tilt=tilt))
    g = grain_env(rng, n, rate, glen=0.004)
    return x * ((1 - grit) + grit * g) * env_ad(n, attack, decay)


def cloth(rng, dur=0.2, lo=1800.0, hi=9000.0, centre=None, width=None, flutter=0.35):
    """fabric swish: soft airy noise swell with a little flutter"""
    n = n_of(dur)
    centre = dur * 0.4 if centre is None else centre
    width = dur * 0.2 if width is None else width
    x = norm(band(rng.standard_normal(n), lo, hi, width=1.0, tilt=-3.0))
    fl = 1.0 - flutter + flutter * norm(np.abs(band(rng.standard_normal(n), 12, 45, width=0.5)))
    return x * fl * env_bell(n, centre, width, skew=1.6)


def slap(rng, bright=1.0, body=210.0):
    """open palm on a hard surface: sharp band-noise crack plus a short hollow 'pat'"""
    crack = burst(rng, 0.05, 700 * bright, 5200 * bright, attack=0.0006, decay=0.009, tilt=-1.0)
    pat = modal(rng, [body, body * 2.3, body * 3.9], [0.022, 0.012, 0.007], [1.0, 0.5, 0.3], excite=0.003, lo=120, hi=3000)
    return mix(0.09, (crack, 0.0, 1.0), (pat, 0.0005, 0.7))


def sweep_noise(rng, dur, f_of_t, bw_oct=0.55, lo=80.0, hi=12000.0, bands=26, circular=False):
    """noise whose centre frequency moves along f_of_t (array over time): a bank of bands cross-faded over time"""
    n = n_of(dur)
    white = rng.standard_normal(n)
    centres = np.geomspace(lo, hi, bands)
    step = np.log2(centres[1] / centres[0])
    lf = np.log2(np.asarray(f_of_t))
    out = np.zeros(n)
    for fc in centres:
        b = band(white, fc * 2 ** (-step / 2), fc * 2 ** (step / 2), width=step, circular=circular)
        out += b * np.exp(-0.5 * ((np.log2(fc) - lf) / bw_oct) ** 2)
    return norm(out)


def breath(rng, dur, formants, attack, release, air_db=-22.0, tremor=0.0, tremor_hz=17.0):
    """unvoiced breath: turbulent noise through a vocal-tract-like set of resonances"""
    n = n_of(dur)
    x = peaks(rng.standard_normal(n), formants, floor_db=air_db)
    x = norm(band(x, 250, 7500, width=1.0))
    turb = 0.8 + 0.2 * norm(np.abs(band(rng.standard_normal(n), 25, 90)))
    t = tt(n)
    a = np.clip(t / attack, 0, 1) ** 1.5
    r = np.clip((dur - t) / release, 0, 1) ** 1.5
    e = a * r
    if tremor:
        e *= 1.0 - tremor * (0.5 + 0.5 * np.sin(2 * np.pi * tremor_hz * t + rng.uniform(0, 6)))
    return x * turb * e


def room(x, rng, wet_db=-20.0, rt=0.22, tail=0.25, bright=5000.0):
    """a touch of outdoor slap: a few early reflections and a very short diffuse tail. Keeps the dry sound in front."""
    ir = np.zeros(n_of(tail))
    for delay, gain in ((0.0073, 0.50), (0.0117, -0.38), (0.0191, 0.30), (0.0263, -0.22), (0.0371, 0.16), (0.0523, 0.1)):
        ir[min(len(ir) - 1, n_of(delay * rng.uniform(0.92, 1.08)))] += gain
    t = tt(len(ir))
    diffuse = rng.standard_normal(len(ir)) * np.exp(-6.9 * t / rt) * np.clip(t / 0.03, 0, 1) * 0.05
    ir += diffuse
    wet = np.convolve(x, ir)
    wet = band(wet, 150, bright, width=1.0)
    dry = np.concatenate([x, np.zeros(len(wet) - len(x))])
    return dry + wet * db(wet_db + 12.0)


# ======================================================================================================================
# loudness + file writing
# ======================================================================================================================
def k_weight(x):
    """rough K-weighting (low cut + high shelf) so the loudness match follows the ear, not the meter"""
    pad = n_of(0.05)
    xp = np.concatenate([np.zeros(pad), x, np.zeros(pad)])
    X = np.fft.rfft(xp)
    f = np.fft.rfftfreq(len(xp), 1.0 / SR)
    hp = (f / 60.0) ** 2 / np.sqrt(1 + (f / 60.0) ** 4)
    shelf = 1.0 + (db(4.0) - 1.0) * (f ** 2 / (f ** 2 + 1500.0 ** 2))
    return np.fft.irfft(X * hp * shelf, len(xp))[pad:pad + len(x)]


def loudness(x, loop=False):
    """loops: weighted RMS of the whole file.  one-shots: loudest 50 ms window (what a short hit 'weighs')."""
    w = k_weight(x)
    if loop:
        return 20 * np.log10(np.sqrt(np.mean(w ** 2)) + 1e-12)
    win = n_of(0.05)
    if len(w) <= win:
        return 20 * np.log10(np.sqrt(np.mean(w ** 2)) + 1e-12)
    c = np.cumsum(np.concatenate([[0.0], w ** 2]))
    return 10 * np.log10(np.max(c[win:] - c[:-win]) / win + 1e-12)


def finish(x, loop=False, target=None, ceiling_db=-1.0):
    """DC/rumble removal, fades, loudness normalisation to a common target, soft limiting under the ceiling."""
    x = band(x, 28, 16000, width=0.5, circular=loop)
    if not loop:
        # cut the inaudible tail (below -58 dB of the peak), then fade both ends so nothing clicks
        loud = np.nonzero(np.abs(x) > np.max(np.abs(x)) * db(-58.0))[0]
        x = x[:min(len(x), loud[-1] + n_of(0.012))]
        x = fade(x, 0.0008, min(0.03, len(x) / SR * 0.25))
    target = target if target is not None else (-23.0 if loop else -15.0)
    x = x * db(target - loudness(x, loop))
    ceil = db(ceiling_db)
    peak = np.max(np.abs(x))
    if peak > ceil:
        # soft-knee limiter: transparent below ~60 % of the ceiling, squashes only the very top of the transient
        knee = 0.6 * ceil
        over = np.abs(x) > knee
        y = x.copy()
        y[over] = np.sign(x[over]) * (knee + (ceil - knee) * np.tanh((np.abs(x[over]) - knee) / (ceil - knee)))
        x = y
    return x


def write_wav(path, x, loop=False):
    pcm = np.clip(np.round(x * 32767.0), -32768, 32767).astype("<i2").tobytes()
    fmt = struct.pack("<HHIIHH", 1, 1, SR, SR * 2, 2, 16)
    chunks = b"fmt " + struct.pack("<I", len(fmt)) + fmt + b"data" + struct.pack("<I", len(pcm)) + pcm
    if loop:      # sampler chunk with one forward loop over the whole file (Godot's importer reads it)
        smpl = struct.pack("<9I", 0, 0, int(1e9 / SR), 60, 0, 0, 0, 1, 0) + struct.pack("<6I", 0, 0, 0, len(x) - 1, 0, 0)
        chunks += b"smpl" + struct.pack("<I", len(smpl)) + smpl
    with open(path, "wb") as f:
        f.write(b"RIFF" + struct.pack("<I", 4 + len(chunks)) + b"WAVE" + chunks)


# ======================================================================================================================
# the sounds
# ======================================================================================================================
def footstep_run(rng):
    """heel/midfoot strike (thump + sole knock + contact tick), then the toe rolls off with a gritty scuff; cloth on top"""
    heel = thump(rng, f=rng.uniform(100, 128), drop=2.1, decay=rng.uniform(0.02, 0.028), air=0.45)
    knock = modal(rng, [rng.uniform(170, 230), rng.uniform(330, 430), rng.uniform(640, 860)], [0.028, 0.017, 0.010],
                  [1.0, 0.6, 0.35], excite=0.005, lo=120, hi=5000)
    tick = burst(rng, 0.02, 1500, 7000, attack=0.0005, decay=0.0035)
    toe = scuff(rng, dur=0.11, lo=900, hi=5500, attack=0.012, decay=rng.uniform(0.02, 0.038), rate=600, tilt=-4.0)
    sw = cloth(rng, dur=0.18, lo=2000, hi=7000)
    x = mix(0.27, (heel, 0.0, 0.5), (knock, 0.001, 0.95), (tick, 0.0, 0.3),
            (toe, rng.uniform(0.018, 0.034), rng.uniform(0.16, 0.26)), (sw, 0.0, 0.035))
    return room(x, rng, wet_db=-24, rt=0.16, tail=0.16)


def footstep_sprint(rng):
    """forefoot strike: harder and shorter, brighter knock, a sharp push-off scrape right after"""
    ball = thump(rng, f=rng.uniform(120, 150), drop=1.9, decay=rng.uniform(0.015, 0.021), air=0.5)
    knock = modal(rng, [rng.uniform(210, 270), rng.uniform(420, 540), rng.uniform(850, 1100)], [0.02, 0.013, 0.008],
                  [1.0, 0.7, 0.45], excite=0.004, lo=150, hi=7000)
    tick = burst(rng, 0.02, 1800, 9000, attack=0.0004, decay=0.003)
    push = scuff(rng, dur=0.08, lo=1100, hi=6500, attack=0.005, decay=rng.uniform(0.014, 0.022), rate=800, grit=0.7,
                 tilt=-3.5)
    sw = cloth(rng, dur=0.14, lo=2200, hi=8000, flutter=0.5)
    x = mix(0.2, (ball, 0.0, 0.5), (knock, 0.0008, 1.0), (tick, 0.0, 0.42), (push, rng.uniform(0.012, 0.02), 0.32),
            (sw, 0.0, 0.05))
    return room(x, rng, wet_db=-23, rt=0.16, tail=0.16)


def footstep_walk(rng):
    """soft heel, a pause, then the ball of the foot settles"""
    heel = thump(rng, f=rng.uniform(90, 110), drop=1.7, decay=0.022, air=0.5)
    knock = modal(rng, [rng.uniform(160, 200), rng.uniform(300, 380)], [0.022, 0.014], [1.0, 0.5], excite=0.006, lo=100,
                  hi=3000)
    gap = rng.uniform(0.075, 0.105)
    pat = modal(rng, [rng.uniform(230, 290), rng.uniform(480, 600)], [0.016, 0.009], [1.0, 0.5], excite=0.005, lo=150,
                hi=4000)
    roll = scuff(rng, dur=0.09, lo=800, hi=4500, attack=0.02, decay=0.025, rate=350, grit=0.5, tilt=-4.0)
    x = mix(0.3, (heel, 0.0, 0.45), (knock, 0.001, 0.7), (pat, gap, 0.5), (roll, gap - 0.02, 0.12))
    return room(x, rng, wet_db=-24, rt=0.15, tail=0.15)


def scuff_take(rng):
    """foot dragging for direction changes / braking steps"""
    x = scuff(rng, dur=0.16, lo=1100, hi=8000, attack=0.02, decay=rng.uniform(0.04, 0.06), rate=700, grit=0.7)
    low = burst(rng, 0.12, 180, 700, attack=0.015, decay=0.03)
    return room(mix(0.18, (x, 0.0, 1.0), (low, 0.0, 0.25)), rng, wet_db=-24, tail=0.14)


def jump(rng):
    """push-off: both feet grind into the ground, cloth snaps upward (the effort exhale is a separate sound)"""
    push = scuff(rng, dur=0.1, lo=1300, hi=8500, attack=0.008, decay=0.03, rate=800, grit=0.7)
    low = thump(rng, f=85, drop=1.7, decay=0.03, air=0.5)
    n = n_of(0.2)
    up = sweep_noise(rng, 0.2, np.geomspace(700, 3200, n), bw_oct=0.8) * env_bell(n, 0.07, 0.04, skew=1.5)
    sw = cloth(rng, dur=0.18, lo=2200, hi=10000, centre=0.06, width=0.035)
    x = mix(0.24, (push, 0.0, 0.8), (low, 0.004, 0.7), (up, 0.02, 0.22), (sw, 0.03, 0.25))
    return room(x, rng, wet_db=-24, tail=0.16)


def land_soft(rng):
    """normal two-foot landing: feet a few ms apart, knees give, short scuff"""
    a = thump(rng, f=rng.uniform(82, 96), drop=2.2, decay=0.035, air=0.4)
    b = thump(rng, f=rng.uniform(90, 104), drop=2.2, decay=0.03, air=0.4)
    k1 = modal(rng, [190, 370, 720], [0.03, 0.018, 0.01], [1, 0.6, 0.3], excite=0.005, lo=120, hi=5000)
    k2 = modal(rng, [215, 410, 790], [0.03, 0.018, 0.01], [1, 0.6, 0.3], excite=0.005, lo=120, hi=5000)
    d = rng.uniform(0.012, 0.022)
    sc = scuff(rng, dur=0.12, attack=0.01, decay=0.04, rate=600)
    sw = cloth(rng, dur=0.25, lo=2000, hi=9000, centre=0.05, width=0.04)
    x = mix(0.3, (a, 0.0, 0.65), (k1, 0.001, 0.8), (b, d, 0.55), (k2, d + 0.001, 0.7), (sc, 0.02, 0.22), (sw, 0.0, 0.08))
    return room(x, rng, wet_db=-22, rt=0.2, tail=0.2)


def land_stick(rng):
    """precision landing: both feet hit together on the balls of the feet - tight, dry, almost no scrape"""
    a = thump(rng, f=122, drop=1.9, decay=0.02, air=0.45)
    k = modal(rng, [250, 520, 1040, 1900], [0.02, 0.013, 0.008, 0.005], [1, 0.75, 0.5, 0.25], excite=0.003, lo=160, hi=8000)
    tick = burst(rng, 0.015, 2000, 9000, attack=0.0004, decay=0.0028)
    grip = scuff(rng, dur=0.05, lo=2500, hi=9000, attack=0.003, decay=0.012, rate=900, grit=0.8)
    sw = cloth(rng, dur=0.14, lo=2500, hi=9000, centre=0.03, width=0.025)
    x = mix(0.2, (a, 0.0, 0.5), (k, 0.0005, 1.0), (tick, 0.0, 0.45), (a * 0.8, 0.004, 0.3), (grip, 0.008, 0.16),
            (sw, 0.0, 0.1))
    return room(x, rng, wet_db=-23, rt=0.15, tail=0.15)


def land_hard(rng):
    """heavy landing: big low body impact, both feet slapping down, grit, clothes and gear settling"""
    body = thump(rng, f=54, drop=2.6, glide=0.03, decay=0.085, drive=2.4, air=0.35)
    a = thump(rng, f=78, drop=2.4, decay=0.05, air=0.4)
    b = thump(rng, f=86, drop=2.4, decay=0.045, air=0.4)
    k1 = modal(rng, [180, 350, 690, 1300], [0.035, 0.02, 0.012, 0.007], [1, 0.7, 0.45, 0.25], excite=0.004, lo=110, hi=7000)
    k2 = modal(rng, [205, 400, 770, 1450], [0.035, 0.02, 0.012, 0.007], [1, 0.7, 0.45, 0.25], excite=0.004, lo=110, hi=7000)
    crack = burst(rng, 0.03, 1200, 8000, attack=0.0005, decay=0.006)
    grit = scuff(rng, dur=0.2, lo=1000, hi=7500, attack=0.012, decay=0.07, rate=700, grit=0.7)
    sw = cloth(rng, dur=0.35, lo=1500, hi=8000, centre=0.07, width=0.06)
    x = mix(0.5, (body, 0.0, 0.7), (a, 0.0, 0.6), (k1, 0.001, 0.9), (crack, 0.0, 0.5), (b, 0.016, 0.55), (k2, 0.017, 0.8),
            (grit, 0.025, 0.3), (sw, 0.0, 0.12))
    return room(x, rng, wet_db=-19, rt=0.28, tail=0.3)


def roll(rng):
    """parkour roll: hands, shoulder, back, hip, feet - a run of soft body thumps under a continuous cloth drag"""
    hits = [(0.00, 170, 0.02, 0.45), (0.07, 92, 0.045, 1.0), (0.17, 78, 0.05, 0.9), (0.28, 88, 0.04, 0.7),
            (0.40, 115, 0.028, 0.75)]
    layers = []
    for at, f, dec, g in hits:
        at += rng.uniform(-0.008, 0.008)
        layers.append((thump(rng, f=f * rng.uniform(0.93, 1.07), drop=1.7, decay=dec, air=0.55), at, g * 0.6))
        layers.append((burst(rng, 0.07, 220, 1600, attack=0.004, decay=0.022, tilt=-3), at, g * 0.9))
    n = n_of(0.52)
    drag = norm(band(rng.standard_normal(n), 900, 7000, width=1.0, tilt=-3)) * grain_env(rng, n, 300, glen=0.012)
    drag *= env_bell(n, 0.2, 0.13, skew=1.1)
    layers.append((drag, 0.0, 0.3))
    layers.append((scuff(rng, dur=0.1, attack=0.006, decay=0.03, rate=700), 0.41, 0.3))
    return room(mix(0.55, *layers), rng, wet_db=-21, rt=0.22, tail=0.22)


def slide_loop(rng):
    """sliding on concrete: steady gritty scrape + low cloth/body drag, seamless"""
    n = n_of(1.6)
    scrape = norm(band(rng.standard_normal(n), 500, 6500, width=0.8, tilt=-3.5, circular=True))
    g = grain_env(rng, n, 900, glen=0.005, periodic=True)
    slow = 0.75 + 0.25 * norm(np.abs(band(rng.standard_normal(n), 1.5, 7, width=0.5, circular=True)))
    drag = norm(band(rng.standard_normal(n), 90, 420, width=0.8, circular=True))
    drag *= 0.7 + 0.3 * norm(np.abs(band(rng.standard_normal(n), 3, 14, width=0.5, circular=True)))
    hiss = norm(band(rng.standard_normal(n), 4500, 11000, width=0.8, circular=True))
    return scrape * (0.45 + 0.55 * g) * slow + drag * 0.5 + hiss * 0.08 * slow


def skid(rng):
    """braking hard on rubber soles: scrape that loses energy, with a hint of rubber chatter"""
    n = n_of(0.36)
    x = norm(band(rng.standard_normal(n), 700, 7000, width=0.8, tilt=-2.5)) * (0.4 + 0.6 * grain_env(rng, n, 900, glen=0.004))
    chatter = 1.0 - 0.45 * (0.5 + 0.5 * np.sin(2 * np.pi * np.cumsum(np.linspace(95, 45, n)) / SR))
    rub = sweep_noise(rng, 0.36, np.linspace(2600, 1500, n), bw_oct=0.25) * 0.28
    e = env_ad(n, 0.012, 0.11)
    low = burst(rng, 0.2, 150, 600, attack=0.01, decay=0.06)
    return room(mix(0.38, ((x + rub) * chatter * e, 0.0, 1.0), (low, 0.0, 0.3)), rng, wet_db=-23, tail=0.16)


def whoosh(rng, dur, f0, f1, f2, peak, bw=0.6, sing=0.0, lowcut=150.0):
    """air displaced by a fast limb or blade: band noise whose pitch rises to the fastest point and falls again"""
    n = n_of(dur)
    k = int(n * peak)
    path = np.concatenate([np.geomspace(f0, f1, k), np.geomspace(f1, f2, n - k)])
    x = sweep_noise(rng, dur, path, bw_oct=bw)
    e = env_bell(n, dur * peak, dur * 0.16, skew=1.35)
    y = x * e
    if sing:      # thin airy edge of a blade
        s = norm(band(rng.standard_normal(n), 6000, 12000, width=0.5)) * env_bell(n, dur * peak, dur * 0.09) * sing
        y = y + s
    return band(y, lowcut, None)


def whoosh_light(rng):
    f = rng.uniform(0.9, 1.15)
    return whoosh(rng, rng.uniform(0.17, 0.21), 900 * f, 3800 * f, 1500 * f, 0.45, bw=0.55, sing=0.12)


def whoosh_heavy(rng):
    f = rng.uniform(0.9, 1.12)
    x = whoosh(rng, rng.uniform(0.3, 0.36), 320 * f, 2100 * f, 480 * f, 0.5, bw=0.75, sing=0.2, lowcut=110)
    low = whoosh(rng, 0.3, 140, 420, 160, 0.5, bw=0.7, lowcut=90) * 0.5
    return mix(0.36, (x, 0.0, 1.0), (low, 0.01, 1.0))


def cloth_whip(rng):
    """scarf / sash snapping round in a flip: low flappy 'fwup' with a fabric crack at the end"""
    dur = rng.uniform(0.24, 0.3)
    n = n_of(dur)
    x = norm(band(rng.standard_normal(n), 250, 5000, width=1.0, tilt=-4.0))
    flap = np.zeros(n)
    g = n_of(0.045)
    pulse = np.concatenate([np.linspace(0, 1, n_of(0.005)), np.exp(-np.arange(g - n_of(0.005)) / (SR * 0.013))])
    at = rng.uniform(0.01, 0.03)
    while at < dur - 0.05:
        i = int(at * SR)
        seg = flap[i:i + g]
        seg += pulse[:len(seg)] * rng.uniform(0.45, 1.0)
        at += rng.uniform(0.04, 0.075)
    flap = np.sqrt(flap / max(np.max(flap), 1e-9))
    e = env_bell(n, dur * 0.55, dur * 0.22, skew=0.8)
    snap = burst(rng, 0.03, 1500, 9000, attack=0.001, decay=0.006) * 0.35
    air = whoosh(rng, dur, 500, 1800, 700, 0.55, bw=0.8) * 0.5
    return mix(dur + 0.02, (x * flap ** 2 * e, 0.0, 1.0), (air, 0.0, 1.0), (snap, dur * 0.62, 1.0))


def straw(rng, dur=0.12, rate=900.0, lo=2200.0, hi=11000.0, decay=0.04):
    """dry straw / fibres breaking: dense high crackle"""
    n = n_of(dur)
    x = norm(band(rng.standard_normal(n), lo, hi, width=0.7))
    return x * grain_env(rng, n, rate, glen=0.0025) * env_ad(n, 0.002, decay)


def blade_hit(rng):
    """blade chopping into a straw-wrapped wooden post: crack + wood 'thock' + straw crunch + a low weight layer"""
    f = rng.uniform(0.92, 1.1)
    crack = burst(rng, 0.02, 1800, 10000, attack=0.0003, decay=0.0025)
    wood = modal(rng, [340 * f, 590 * f, 1130 * f, 1780 * f], [0.045, 0.03, 0.016, 0.01], [1, 0.8, 0.5, 0.3],
                 excite=0.003, lo=200, hi=6000)
    chop = burst(rng, 0.05, 500, 3500, attack=0.0008, decay=0.012, tilt=-2)
    crunch = straw(rng, dur=0.14, rate=1100, decay=0.045)
    weight = thump(rng, f=58, drop=2.2, glide=0.02, decay=0.055, drive=2.0, air=0.25)
    ring = modal(rng, [3150 * f, 4720 * f, 6900 * f], [0.07, 0.05, 0.03], [1, 0.6, 0.3], excite=0.002, lo=2000, hi=12000)
    x = mix(0.3, (crack, 0.0, 0.7), (wood, 0.0005, 1.0), (chop, 0.0, 0.8), (crunch, 0.004, 0.4), (weight, 0.0, 0.4),
            (ring, 0.001, 0.07))
    return room(x, rng, wet_db=-20, rt=0.24, tail=0.25)


def kick_hit(rng):
    """shoe driven into the padded dummy: deep thud, hollow post knock, packing crunch"""
    f = rng.uniform(0.92, 1.1)
    weight = thump(rng, f=62 * f, drop=2.5, glide=0.022, decay=0.075, drive=2.2, air=0.3)
    whump = burst(rng, 0.09, 140, 900, attack=0.0015, decay=0.028, tilt=-3)
    post = modal(rng, [230 * f, 410 * f, 860 * f], [0.05, 0.03, 0.015], [1, 0.6, 0.3], excite=0.005, lo=150, hi=4000)
    smack = burst(rng, 0.03, 900, 5500, attack=0.0006, decay=0.007)
    crunch = straw(rng, dur=0.12, rate=700, lo=1800, hi=9000, decay=0.035)
    x = mix(0.3, (weight, 0.0, 0.7), (whump, 0.0, 1.0), (post, 0.001, 0.85), (smack, 0.0, 0.6), (crunch, 0.006, 0.28))
    return room(x, rng, wet_db=-20, rt=0.24, tail=0.25)


def dummy_break(rng):
    """the post gives way: wood crack, a short creak, straw spilling"""
    c1 = modal(rng, [420, 910, 1650, 2700], [0.03, 0.02, 0.012, 0.008], [1, 0.8, 0.6, 0.4], excite=0.002, lo=300, hi=9000)
    c2 = modal(rng, [350, 760, 1400], [0.035, 0.02, 0.012], [1, 0.7, 0.5], excite=0.002, lo=250, hi=8000)
    snap = burst(rng, 0.02, 2000, 11000, attack=0.0003, decay=0.003)
    n = n_of(0.3)
    creak = sweep_noise(rng, 0.3, np.linspace(520, 330, n), bw_oct=0.12, lo=200, hi=2000, bands=30)
    creak *= (0.5 + 0.5 * np.sin(2 * np.pi * np.cumsum(np.linspace(70, 38, n)) / SR)) ** 3 * env_bell(n, 0.13, 0.07)
    spill = straw(rng, dur=0.45, rate=500, decay=0.16)
    low = thump(rng, f=55, drop=2.0, decay=0.07, air=0.3)
    x = mix(0.6, (snap, 0.0, 0.7), (c1, 0.0, 1.0), (low, 0.0, 0.6), (c2, 0.045, 0.7), (creak, 0.06, 0.35),
            (spill, 0.03, 0.3))
    return room(x, rng, wet_db=-20, rt=0.25, tail=0.25)


def grab(rng):
    """catching a ledge: two palms a few ms apart, fingers grinding on grit, the feet meeting the wall below"""
    d = rng.uniform(0.014, 0.03)
    grit = scuff(rng, dur=0.08, lo=1800, hi=9000, attack=0.004, decay=0.02, rate=900, grit=0.8)
    feet = thump(rng, f=95, drop=1.9, decay=0.03, air=0.45)
    toe = scuff(rng, dur=0.07, lo=1400, hi=7000, attack=0.004, decay=0.018, rate=700)
    sw = cloth(rng, dur=0.2, centre=0.05, width=0.04)
    x = mix(0.26, (slap(rng, 1.0, rng.uniform(190, 230)), 0.0, 0.9), (slap(rng, 1.1, rng.uniform(210, 250)), d, 0.8),
            (grit, d, 0.3), (feet, d + 0.05, 0.55), (toe, d + 0.052, 0.28), (sw, 0.0, 0.12))
    return room(x, rng, wet_db=-21, rt=0.2, tail=0.2)


def vault_slap(rng):
    """one hand planted on the obstacle at speed: bright slap, brief palm drag, clothes passing over"""
    drag = scuff(rng, dur=0.09, lo=1500, hi=8000, attack=0.008, decay=0.025, rate=600, grit=0.5)
    sw = cloth(rng, dur=0.24, lo=1800, hi=9500, centre=0.09, width=0.05)
    x = mix(0.26, (slap(rng, 1.2, rng.uniform(220, 270)), 0.0, 1.0), (drag, 0.006, 0.28), (sw, 0.0, 0.22))
    return room(x, rng, wet_db=-21, rt=0.2, tail=0.2)


def wall_step(rng):
    """shoe planted flat on a wall and pushed off: knock plus an upward rubber scrape"""
    f = rng.uniform(0.93, 1.08)
    t1 = thump(rng, f=105 * f, drop=2.0, decay=0.026, air=0.4)
    k = modal(rng, [240 * f, 470 * f, 930 * f], [0.024, 0.014, 0.008], [1, 0.7, 0.4], excite=0.004, lo=150, hi=6000)
    n = n_of(0.1)
    sc = sweep_noise(rng, 0.1, np.geomspace(1800, 4200, n), bw_oct=0.9) * grain_env(rng, n, 800, glen=0.004)
    sc = sc * env_ad(n, 0.01, 0.025)
    x = mix(0.18, (t1, 0.0, 0.55), (k, 0.0006, 0.95), (burst(rng, 0.015, 1800, 8000, 0.0004, 0.003), 0.0, 0.4), (sc, 0.012, 0.45))
    return room(x, rng, wet_db=-22, rt=0.18, tail=0.18)


def climb(rng):
    """pulling up over an edge: hands re-gripping, shoes scrabbling on the wall, clothes dragging over the edge"""
    s1 = scuff(rng, dur=0.16, lo=1200, hi=7500, attack=0.02, decay=0.05, rate=700, grit=0.7)
    s2 = scuff(rng, dur=0.12, lo=1500, hi=8000, attack=0.012, decay=0.035, rate=800, grit=0.7)
    k = thump(rng, f=100, drop=1.8, decay=0.028, air=0.5)
    n = n_of(0.45)
    drag = norm(band(rng.standard_normal(n), 700, 6500, width=1.0, tilt=-3)) * grain_env(rng, n, 350, glen=0.012)
    drag *= env_bell(n, 0.26, 0.09)
    x = mix(0.5, (slap(rng, 0.9, 200), 0.0, 0.5), (s1, 0.04, 0.5), (k, 0.05, 0.5), (s2, 0.2, 0.42), (k * 0.8, 0.21, 0.4),
            (drag, 0.0, 0.32), (slap(rng, 1.0, 230), 0.33, 0.35))
    return room(x, rng, wet_db=-22, rt=0.2, tail=0.2)


def bail(rng):
    """falling flat: one heavy body impact, limbs following, a short slide-out"""
    body = thump(rng, f=56, drop=2.8, glide=0.03, decay=0.085, drive=2.6, air=0.4)
    slapb = burst(rng, 0.08, 300, 3500, attack=0.0008, decay=0.02, tilt=-2)
    limbs = [(0.09, 85, 0.04, 0.6), (0.17, 110, 0.03, 0.5), (0.27, 72, 0.05, 0.45), (0.41, 95, 0.03, 0.3)]
    layers = [(body, 0.0, 0.6), (slapb, 0.0, 1.0)]
    for at, f, dec, g in limbs:
        layers.append((thump(rng, f=f * 1.25, drop=1.8, decay=dec * 0.8, air=0.55), at, g * 0.6))
        layers.append((burst(rng, 0.05, 300, 2600, attack=0.001, decay=0.014), at, g * 0.9))
    n = n_of(0.5)
    sl = norm(band(rng.standard_normal(n), 500, 6000, width=0.9, tilt=-3)) * (0.4 + 0.6 * grain_env(rng, n, 600, glen=0.006))
    layers.append((sl * env_ad(n, 0.05, 0.13), 0.1, 0.3))
    layers.append((cloth(rng, dur=0.5, lo=1500, hi=8000, centre=0.12, width=0.1), 0.0, 0.2))
    return room(mix(0.75, *layers), rng, wet_db=-19, rt=0.3, tail=0.3)


def stumble(rng):
    """feet catching: two uneven scuffed steps"""
    a = thump(rng, f=88, drop=2.0, decay=0.03, air=0.45)
    b = thump(rng, f=74, drop=2.0, decay=0.04, air=0.45)
    s1 = scuff(rng, dur=0.12, attack=0.006, decay=0.035, rate=800, grit=0.75)
    s2 = scuff(rng, dur=0.16, lo=1000, hi=7000, attack=0.015, decay=0.05, rate=700, grit=0.75)
    x = mix(0.38, (a, 0.0, 0.8), (s1, 0.004, 0.6), (b, 0.15, 0.9), (s2, 0.155, 0.55),
            (cloth(rng, dur=0.3, centre=0.12, width=0.08), 0.0, 0.15))
    return room(x, rng, wet_db=-22, rt=0.2, tail=0.2)


# ---- voice (breath only, no pitch: grunts cannot be faked convincingly) -------------------------------------------------
def effort_jump(rng):
    f = rng.uniform(0.92, 1.1)
    return breath(rng, rng.uniform(0.15, 0.19), [(820 * f, 260, 0), (1750 * f, 380, -5), (2950 * f, 500, -11)],
                  attack=0.014, release=0.11, air_db=-24)


def effort_climb(rng):
    f = rng.uniform(0.92, 1.08)
    return breath(rng, rng.uniform(0.38, 0.46), [(640 * f, 220, 0), (1350 * f, 320, -5), (2600 * f, 500, -12)],
                  attack=0.07, release=0.2, air_db=-26, tremor=0.35, tremor_hz=rng.uniform(15, 20))


def effort_land(rng):
    f = rng.uniform(0.92, 1.08)
    return breath(rng, rng.uniform(0.19, 0.23), [(540 * f, 220, 0), (1150 * f, 300, -4), (2500 * f, 500, -13)],
                  attack=0.008, release=0.15, air_db=-26)


def breath_in(rng):
    f = rng.uniform(0.94, 1.08)
    return breath(rng, rng.uniform(0.36, 0.44), [(1150 * f, 400, -3), (2450 * f, 550, 0), (3700 * f, 700, -4)],
                  attack=0.22, release=0.1, air_db=-18)


def breath_out(rng):
    f = rng.uniform(0.94, 1.08)
    return breath(rng, rng.uniform(0.4, 0.5), [(680 * f, 260, 0), (1500 * f, 380, -4), (2700 * f, 550, -10)],
                  attack=0.06, release=0.3, air_db=-24)


# ---- speed layers --------------------------------------------------------------------------------------------------
def wind_loop(rng):
    """air rushing past the ears: low roar + mid air with slow gusts + a little hiss. Sfx.set_wind() fades / pitches it."""
    n = n_of(4.0)

    def lfo(lo, hi):
        return norm(np.abs(band(rng.standard_normal(n), lo, hi, width=0.5, circular=True)))

    roar = norm(band(rng.standard_normal(n), 60, 450, width=1.0, tilt=-4.0, circular=True)) * (0.75 + 0.25 * lfo(0.3, 1.5))
    path = 520.0 * 2.0 ** (0.6 * (2.0 * lfo(0.25, 0.9) - 1.0))
    air = sweep_noise(rng, 4.0, path, bw_oct=0.7, lo=150, hi=3200, bands=20, circular=True) * (0.55 + 0.45 * lfo(0.4, 2.0))
    hiss = norm(band(rng.standard_normal(n), 1800, 5500, width=1.0, tilt=-4.0, circular=True)) * (0.4 + 0.6 * lfo(0.5, 3.0))
    return roar * 1.0 + air * 0.32 + hiss * 0.035


def cloth_loop(rng):
    """scarf and sash streaming in the wind: irregular fabric flaps over a soft rustle"""
    n = n_of(2.4)
    x = norm(band(rng.standard_normal(n), 500, 6500, width=1.0, tilt=-3.5, circular=True))
    flaps = np.zeros(n)
    g = n_of(0.05)
    shape = np.concatenate([np.linspace(0, 1, n_of(0.004)), np.exp(-np.arange(g - n_of(0.004)) / (SR * 0.014))])
    at = 0.0
    while at < 2.4:
        i = int(at * SR)
        idx = (i + np.arange(g)) % n
        flaps[idx] += shape * rng.uniform(0.35, 1.0)
        at += rng.uniform(0.035, 0.085)
    flaps /= np.max(flaps)
    rustle = norm(band(rng.standard_normal(n), 2500, 9000, width=0.8, circular=True))
    slow = 0.7 + 0.3 * norm(np.abs(band(rng.standard_normal(n), 0.5, 3, width=0.5, circular=True)))
    return (x * (0.15 + 0.85 * flaps) + rustle * 0.12) * slow


# ---- UI / feedback: soft struck-wood and struck-bar sounds, no bare beeps ------------------------------------------------
def bar(rng, f, decay, hard=1.0):
    """small struck bar (free-bar partials 1 : 2.76 : 5.4 : 8.93), felt-mallet noise onset"""
    ratios = [1.0, 2.756, 5.404, 8.933]
    amps = [1.0, 0.5 * hard, 0.24 * hard, 0.1 * hard]
    decs = [decay, decay * 0.5, decay * 0.25, decay * 0.13]
    tone = modal(rng, [f * r for r in ratios], decs, amps, excite=0.004 / hard, lo=f * 0.7, hi=9000)
    twin = modal(rng, [f * r * 1.0045 for r in ratios], decs, amps, excite=0.005 / hard, lo=f * 0.7, hi=9000)
    mallet = burst(rng, 0.02, 700, 4500, attack=0.0008, decay=0.004) * 0.16 * hard
    knock = modal(rng, [f * 0.31, f * 0.52], [0.014, 0.009], [1.0, 0.6], excite=0.004, lo=120, hi=2000) * 0.22 * hard
    return mix(0.0, (tone, 0.0, 1.0), (twin, 0.0007, 0.45), (mallet, 0.0, 1.0), (knock, 0.0, 1.0))


def ui_move(rng):
    x = modal(rng, [1250, 2600, 4100], [0.014, 0.009, 0.005], [1, 0.5, 0.25], excite=0.003, lo=700, hi=8000)
    return room(mix(0.08, (x, 0.0, 1.0), (burst(rng, 0.01, 1500, 6000, 0.0005, 0.002), 0.0, 0.2)), rng, wet_db=-26, tail=0.1)


def ui_accept(rng):
    return room(mix(0.3, (bar(rng, 880, 0.05), 0.0, 0.8), (bar(rng, 1318.5, 0.075), 0.065, 1.0)), rng, wet_db=-22, rt=0.25,
                tail=0.25, bright=7000)


def ui_back(rng):
    return room(mix(0.28, (bar(rng, 987.8, 0.045), 0.0, 0.9), (bar(rng, 659.3, 0.06, hard=0.8), 0.06, 0.9)), rng, wet_db=-22,
                rt=0.22, tail=0.22, bright=6000)


def trick_clean(rng):
    """clean trick: two soft bar notes a fifth apart with a little air - rewarding, not a beep"""
    x = mix(0.5, (bar(rng, 783.99, 0.11), 0.0, 0.85), (bar(rng, 1174.66, 0.14), 0.075, 1.0), (bar(rng, 1567.98, 0.1, 0.7), 0.15, 0.4))
    return room(x, rng, wet_db=-18, rt=0.3, tail=0.3, bright=8000)


def trick_sketchy(rng):
    """sketchy trick: a dull wooden clunk with a sour, damped pair of notes"""
    clunk = modal(rng, [390, 860, 1520], [0.04, 0.02, 0.012], [1, 0.6, 0.3], excite=0.006, lo=250, hi=4000)
    x = mix(0.3, (clunk, 0.0, 1.0), (bar(rng, 311.1, 0.07, 0.6), 0.0, 0.6), (bar(rng, 329.6, 0.06, 0.6), 0.012, 0.5))
    return room(band(x, None, 3200), rng, wet_db=-21, rt=0.22, tail=0.22, bright=3500)


# name -> (function, number of takes, loop?)
SOUNDS = {
    "footstep": (footstep_run, 6, False),
    "footstep_sprint": (footstep_sprint, 5, False),
    "footstep_walk": (footstep_walk, 4, False),
    "scuff": (scuff_take, 3, False),
    "jump": (jump, 3, False),
    "land_soft": (land_soft, 3, False),
    "land_stick": (land_stick, 3, False),
    "land_hard": (land_hard, 3, False),
    "roll": (roll, 2, False),
    "slide_loop": (slide_loop, 1, True),
    "skid": (skid, 2, False),
    "whoosh_light": (whoosh_light, 3, False),
    "whoosh_heavy": (whoosh_heavy, 3, False),
    "cloth_whip": (cloth_whip, 3, False),
    "blade_hit": (blade_hit, 4, False),
    "kick_hit": (kick_hit, 4, False),
    "dummy_break": (dummy_break, 1, False),
    "grab": (grab, 3, False),
    "vault_slap": (vault_slap, 3, False),
    "wall_step": (wall_step, 3, False),
    "climb": (climb, 2, False),
    "bail": (bail, 2, False),
    "stumble": (stumble, 2, False),
    "effort_jump": (effort_jump, 4, False),
    "effort_climb": (effort_climb, 3, False),
    "effort_land": (effort_land, 3, False),
    "breath_in": (breath_in, 4, False),
    "breath_out": (breath_out, 4, False),
    "wind_loop": (wind_loop, 1, True),
    "cloth_loop": (cloth_loop, 1, True),
    "ui_move": (ui_move, 1, False),
    "ui_accept": (ui_accept, 1, False),
    "ui_back": (ui_back, 1, False),
    "trick_clean": (trick_clean, 1, False),
    "trick_sketchy": (trick_sketchy, 1, False),
}


def main():
    only = None
    if "--only" in sys.argv:
        only = sys.argv[sys.argv.index("--only") + 1].split(",")
    os.makedirs(OUT, exist_ok=True)
    print(f"{'file':26s} {'len s':>6s} {'loud dB':>8s} {'peak dB':>8s} {'crest':>6s}  edges")
    for idx, (name, (fn, takes, loop)) in enumerate(SOUNDS.items()):
        if only and not any(name.startswith(p) for p in only):
            continue
        for k in range(takes):
            rng = np.random.default_rng(1000 + idx * 37 + k * 101)
            x = finish(fn(rng), loop)
            fname = f"{name}.wav" if takes == 1 else f"{name}_{k + 1}.wav"
            write_wav(os.path.join(OUT, fname), x, loop)
            peak = 20 * np.log10(np.max(np.abs(x)))
            rms = 20 * np.log10(np.sqrt(np.mean(x ** 2)))
            edge = f"{abs(x[0]):.4f}/{abs(x[-1]):.4f}" if not loop else f"loop jump {abs(x[0] - x[-1]):.4f}"
            print(f"{fname:26s} {len(x) / SR:6.2f} {loudness(x, loop):8.1f} {peak:8.1f} {peak - rms:6.1f}  {edge}")
    print("done ->", OUT)


if __name__ == "__main__":
    main()
