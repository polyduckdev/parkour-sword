#!/usr/bin/env python3
"""Measures every sound file of a folder: length, loudness, peak, clipping, flatness, tonality, attack, decay.

    python3 tools/measure_sounds.py assets/audio [--compare OLD_DIR] [--check] [--sheet out.png name1 name2 ...]

tone dB  how far the strongest narrow line of the time-averaged spectrum stands above its neighbourhood (+-1/3 octave).
         Noise-like foley: about 5-12. A bell, a chime, a struck bar: 20 and more.
ring ms  how long that strongest line needs to fall by 20 dB (Schroeder integral of a narrow band). Chimes ring, feet do not.
steady   longest time in ms that one narrow line above 120 Hz stays more than 12 dB over the median of its neighbourhood
         (spectrum followed over time). More than 80 ms = a note can be heard; feet, cloth, air and straw stay below.
flat     spectral flatness 100 Hz - 10 kHz (1 = white noise, 0 = a pure tone).
Needs numpy, scipy and ffmpeg (for ogg).
"""
import glob
import os
import subprocess
import sys

import numpy as np
from scipy.ndimage import median_filter
from scipy.signal import butter, sosfilt, stft

SR = 44100


def read(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).astype(np.float64)


def kweight(x):
    """short-term loudness weighting (approximation of ITU-R BS.1770: 38 Hz high-pass, +4 dB shelf above 1.5 kHz)"""
    y = sosfilt(butter(2, 38, "high", fs=SR, output="sos"), x)
    return y + 0.585 * sosfilt(butter(1, 1680, "high", fs=SR, output="sos"), y)


def loud(x, win=0.05):
    """loudest window, dB (K-weighted)"""
    n = max(int(win * SR), 1)
    e = np.convolve(kweight(x) ** 2, np.ones(n) / n, "valid") if len(x) > n else np.array([np.mean(x ** 2)])
    return 10 * np.log10(e.max() + 1e-12)


def lines(x, over=12.0, n=2048, hop=256):
    """spectrum over time: (dB, neighbourhood median, mask of audible bins that stand `over` dB out of it)"""
    f, _, Z = stft(np.concatenate([x, np.zeros(n)]), SR, nperseg=n, noverlap=n - hop)
    c = 20 * np.log10(np.abs(Z) + 1e-7)
    ref = np.empty_like(c)
    grid = np.unique(np.round(np.geomspace(4, len(f) - 1, 160)).astype(int))
    med = np.array([np.median(c[max(b - max(int(b * 0.35), 10), 1):b + max(int(b * 0.35), 10) + 1], axis=0) for b in grid])
    for t in range(c.shape[1]):
        ref[:, t] = np.interp(np.arange(len(f)), grid, med[:, t])
    top = c.max(0)
    loudest = top > top.max() - 35                       # quieter moments are masked by the sound itself
    m = (c - ref > over) & (c > top - 20) & loudest & (f > 120)[:, None]
    return c, ref, m, hop


def steady(x):
    """(ms, Hz) of the longest line"""
    _, _, m, hop = lines(x)
    near = m | np.roll(m, 1, 0) | np.roll(m, -1, 0)      # a line may waver by one bin
    run = np.zeros(m.shape[0], int)
    best, at = 0, 0
    for t in range(m.shape[1]):
        run = np.where(near[:, t], run + 1, 0)
        k = int(np.argmax(run))
        if run[k] > best:
            best, at = int(run[k]), k
    # one window of 46 ms sees every event for about its own half length longer
    return max(best * hop / SR * 1000 - 23, 0.0), at * SR / 2048


def measure(x):
    r = {"len": len(x) / SR, "peak": 20 * np.log10(np.abs(x).max() + 1e-9), "loud": loud(x),
         "clip": int(np.sum(np.abs(x) >= 0.999)), "edge": max(abs(x[0]), abs(x[-1])), "dc": float(np.mean(x))}
    N = 4096
    pad = np.concatenate([np.zeros(N // 2), x, np.zeros(N)])
    F = np.lib.stride_tricks.sliding_window_view(pad, N)[::N // 4] * np.hanning(N)
    P = np.abs(np.fft.rfft(F, axis=1)) ** 2
    e = P.sum(1)
    P = P[e > e.max() * 1e-3]
    f = np.fft.rfftfreq(N, 1 / SR)
    avg = P.mean(0)
    m = (f > 100) & (f < 10000)
    r["flat"] = float(np.exp(np.mean(np.log(avg[m] + 1e-15))) / (np.mean(avg[m]) + 1e-15))
    # constant-Q resampling so "neighbourhood" means the same at every pitch
    lf = np.geomspace(150, 9000, 700)
    c = 10 * np.log10(np.interp(lf, f, avg) + 1e-15)
    local = median_filter(c, 79)
    d = np.where(c > c.max() - 25, c - local, 0)
    i = int(np.argmax(d))
    r["tone"], r["tone_hz"] = float(d[i]), float(lf[i])
    r["steady"], r["steady_hz"] = steady(x)
    fc = lf[i]
    b = sosfilt(butter(2, [fc * 0.94, min(fc * 1.06, SR * 0.49)], "band", fs=SR, output="sos"), np.concatenate([x, np.zeros(SR // 10)]))
    s = np.cumsum(b[::-1] ** 2)[::-1]
    pk = int(np.argmax(np.convolve(b ** 2, np.ones(220) / 220, "same")))
    below = np.nonzero(s[pk:] < s[pk] * 0.01)[0]
    r["ring"] = 1000 * (below[0] if len(below) else len(b) - pk) / SR
    env = np.sqrt(np.convolve(x ** 2, np.ones(88) / 88, "same"))
    p = int(np.argmax(env))
    on = np.nonzero(env[:p + 1] > env[p] * 0.1)[0]
    r["att"] = 1000 * (p - on[0]) / SR if len(on) else 0.0
    s = np.cumsum(x[::-1] ** 2)[::-1]
    dn = np.nonzero(s[p:] < s[p] * 0.01)[0]
    r["dec"] = 1000 * (dn[0] if len(dn) else len(x) - p) / SR
    r["cen"] = float((f * avg).sum() / avg.sum())
    return r


def row(name, r):
    return "%-22s %6.2f %6.1f %6.1f %5d %6.3f %6.1f %6.0f %6.0f %6.0f %6.0f %6.0f %6.0f %6.0f" % (
        name, r["len"], r["peak"], r["loud"], r["clip"], r["flat"], r["tone"], r["tone_hz"], r["ring"], r["att"], r["dec"], r["cen"], r["steady"], r["steady_hz"])


HEAD = "%-22s %6s %6s %6s %5s %6s %6s %6s %6s %6s %6s %6s %6s %6s" % (
    "file", "s", "peak", "loud", "clip", "flat", "tone", "at Hz", "ring", "att", "dec", "centr", "steady", "at Hz")


PHONE = ("phone_move", "phone_tick", "phone_select", "phone_back", "phone_page", "phone_toggle", "phone_error", "phone_boot", "phone_off")


def group(name):
    b, _, n = name.rpartition("_")
    return b if n.isdigit() else name


def folder(d):
    out = {}
    for p in sorted(glob.glob(d + "/*.wav") + glob.glob(d + "/*.ogg")):
        out[os.path.splitext(os.path.basename(p))[0]] = measure(read(p))
    return out


def sheet(out, paths, cols=5):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    rows = (len(paths) + cols - 1) // cols
    fig, ax = plt.subplots(rows, cols, figsize=(cols * 3.6, rows * 2.0), squeeze=False)
    for a in ax.flat:
        a.axis("off")
    for a, p in zip(ax.flat, paths):
        x = read(p)
        a.axis("on")
        a.specgram(x + 1e-7 * np.random.randn(len(x)), NFFT=512, Fs=SR, noverlap=384, cmap="magma", vmin=-130, vmax=-45)
        a.set_ylim(0, 12000)
        t = np.arange(len(x)) / SR
        a.plot(t, 6000 + 5500 * x / (np.abs(x).max() + 1e-9), lw=0.3, color="cyan")
        a.set_title(os.path.basename(p)[:40], fontsize=7, pad=2)
        a.tick_params(labelsize=5)
    plt.tight_layout(pad=0.4)
    plt.savefig(out, dpi=100)


def main():
    a = sys.argv[1:]
    if "--sheet" in a:
        i = a.index("--sheet")
        sheet(a[i + 1], a[i + 2:])
        return
    new = folder(a[0])
    print(HEAD)
    for k, r in new.items():
        print(row(k, r))
    if "--compare" in a:
        old = folder(a[a.index("--compare") + 1])
        print("\n%-18s | %-34s | %-34s" % ("sound (median)", "before: takes flat tone dB ring ms", "after: takes flat tone dB ring ms"))
        for g in sorted({group(k) for k in old} | {group(k) for k in new}):
            s = []
            for src in (old, new):
                t = [v for k, v in src.items() if group(k) == g]
                s.append("%5d %6.3f %6.1f %6.0f" % (len(t), *(np.median([v[q] for v in t]) for q in ("flat", "tone", "ring"))) if t else "    -")
            print("%-18s | %-34s | %-34s" % (g, *s))
    if "--check" in a:
        bad = []
        for k, r in new.items():
            if r["peak"] > -0.95 or r["clip"]:
                bad.append("%s: peak %.1f clip %d" % (k, r["peak"], r["clip"]))
            if not k.endswith("_loop") and r["edge"] > 0.01:
                bad.append("%s: starts or ends with a step (%.3f)" % (k, r["edge"]))
            if abs(r["dc"]) > 0.005:
                bad.append("%s: DC %.4f" % (k, r["dc"]))
            if group(k) in PHONE:                           # the phone's speaker is the one thing that may play notes
                continue
            if r["steady"] > 80:
                bad.append("%s: steady tone at %.0f Hz for %.0f ms" % (k, r["steady_hz"], r["steady"]))
            if r["tone"] > 18 and r["ring"] > 120:
                bad.append("%s: rings like a chime (%.0f dB at %.0f Hz for %.0f ms)" % (k, r["tone"], r["tone_hz"], r["ring"]))
        print("\n".join(["CHECK"] + bad) if bad else "CHECK ok: %d files" % len(new))
        sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
