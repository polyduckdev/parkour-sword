"""Props: wooden crate and sword training dummy. Run standalone or through env_build.py."""
import bpy, sys, math
sys.path.insert(0, "/home/claude/game/blender")
import numpy as np
from env_common import *
import env_walls
from env_walls import finish, PIECES


# ----------------------------------------------------------------------------- crate
CRATE_FACES = {
    '+x': ((0, 1, 0), (0, 0, 1), (1, 0, 0)),
    '-x': ((0, -1, 0), (0, 0, 1), (-1, 0, 0)),
    '-y': ((1, 0, 0), (0, 0, 1), (0, -1, 0)),
    '+y': ((-1, 0, 0), (0, 0, 1), (0, 1, 0)),
    '+z': ((1, 0, 0), (0, 1, 0), (0, 0, 1)),
    '-z': ((1, 0, 0), (0, -1, 0), (0, 0, -1)),
}


def build_crate():
    mb = MB("crate", seed=3)
    rng = mb.rng
    bar, cs, IN = 0.09, 0.13, 0.414
    mb.box((-0.462, -0.462, 0.038), (0.462, 0.462, 0.962), "wood_dark", name="core")
    # 8 metal corner caps (6 mm proud sideways, flush top/bottom)
    for sx in (-1, 1):
        for sy in (-1, 1):
            for sz in (0, 1):
                x0, x1 = sorted((sx * (0.5 - cs + 0.006), sx * 0.506))
                y0, y1 = sorted((sy * (0.5 - cs + 0.006), sy * 0.506))
                z0, z1 = (0.0, cs - 0.006) if sz == 0 else (1.0 - cs + 0.006, 1.0)
                mb.box((x0, y0, z0), (x1, y1, z1), "iron_dark", bevel=0.007, name="corner_cap")
                zc = (z0 + z1) / 2
                for (dx, dy) in ((0.035, 0), (-0.035, 0)):
                    # rivets on the two outward side faces
                    mb.cyl(0.011, 0.008, 0.012, "steel", n=8, M=T(sx * 0.498, sy * (0.5 - cs / 2 + 0.003) + dx, zc) @ R('y', 90 * sx), name="rivet", smooth=False)
                    mb.cyl(0.011, 0.008, 0.012, "steel", n=8, M=T(sx * (0.5 - cs / 2 + 0.003) + dx, sy * 0.498, zc) @ R('x', -90 * sy), name="rivet", smooth=False)
    # 12 edge bars between the caps (exact contact, flush with the nominal cube)
    e = 0.5 - cs + 0.006
    for s1 in (-1, 1):
        for s2 in (-1, 1):
            a0, a1 = sorted((s1 * 0.5, s1 * (0.5 - bar)))
            b0, b1 = sorted((s2 * 0.5, s2 * (0.5 - bar)))
            mb.box((a0, b0, cs - 0.006), (a1, b1, 1 - cs + 0.006), "wood_dark", bevel=0.006, name="edge_bar_z")
            bz0, bz1 = (0.0, bar) if s2 < 0 else (1 - bar, 1.0)
            mb.box((-e, a0, bz0), (e, a1, bz1), "wood_dark", bevel=0.006, name="edge_bar_x")
            mb.box((a0, -e, bz0), (a1, e, bz1), "wood_dark", bevel=0.006, name="edge_bar_y")
    for face, (u, v, w) in CRATE_FACES.items():
        M = frame((0, 0, 0.5), u, v, w)
        npl = 5
        pw = 2 * IN / npl
        for k in range(npl):
            v0 = -IN + k * pw + 0.0015
            mat = "wood_plank" if rng.random() < 0.65 else "wood_light"
            mb.box((-IN, v0, 0.455), (IN, v0 + pw - 0.003, 0.472 + rng.uniform(-0.002, 0.002)), mat, bevel=0.003, M=M, name=f"plank{face}")
        if face in ('-y', '+y'):
            a, d = 0.412, 0.0636
            mb.prism([(-a, -a), (-a + d, -a), (a, a - d), (a, a), (a - d, a), (-a, -a + d)], 0.466, 0.489, "wood_dark", M=M, name="brace")
            for t in (-0.3, -0.1, 0.1, 0.3):
                mb.cyl(0.008, 0.007, 0.012, "iron_dark", n=6, M=M @ T(t, t, 0.481), name="nail", smooth=False)
        elif face in ('-x', '+x'):
            mb.box((-0.045, -IN + 0.002, 0.466), (0.045, IN - 0.002, 0.489), "wood_dark", bevel=0.004, M=M, name="batten")
            for t in (-0.32, -0.16, 0.16, 0.32):
                mb.cyl(0.008, 0.007, 0.012, "iron_dark", n=6, M=M @ T(0.0, t, 0.481), name="nail", smooth=False)
            # rope handle through two holes
            P = []
            for i in range(13):
                s = i / 12
                uu = -0.14 + 0.28 * s
                sag = math.sin(math.pi * s)
                P.append((uu, 0.11 - 0.09 * sag, 0.462 + 0.046 * sag))
            mb.tube(P, 0.011, "rope", ns=7, closed=False, M=M, name="rope_handle")
            for uu in (-0.14, 0.14):
                mb.ring([(0.013, 0.0), (0.024, 0.0), (0.024, 0.006), (0.013, 0.006)], "iron_dark", n=10, M=M @ T(uu, 0.11, 0.470), name="grommet")
        elif face == '+z':
            for vv in (-0.2, 0.2):
                mb.box((-IN + 0.002, vv - 0.045, 0.466), (IN - 0.002, vv + 0.045, 0.489), "wood_dark", bevel=0.004, M=M, name="lid_batten")
                for k in range(npl):
                    mb.cyl(0.008, 0.007, 0.012, "iron_dark", n=6, M=M @ T(-IN + (k + 0.5) * pw, vv, 0.481), name="nail", smooth=False)
        # nails in the frame bars (not on top/bottom faces: top must stay flat, bottom sits on the ground)
        if face in ('-y', '+y', '-x', '+x'):
            for k in range(npl):
                vv = -IN + (k + 0.5) * pw
                for uu in (-0.455, 0.455):
                    mb.cyl(0.008, 0.007, 0.013, "iron_dark", n=6, M=M @ T(uu, vv, 0.490), name="nail", smooth=False)
            for uu in (-0.28, 0.0, 0.28):
                for vv in (-0.455, 0.455):
                    mb.cyl(0.008, 0.007, 0.013, "iron_dark", n=6, M=M @ T(uu, vv, 0.490), name="nail", smooth=False)
    return finish("crate", mb, [col_box("crate_col", (-0.5, -0.5, 0), (0.5, 0.5, 1.0))])


# ----------------------------------------------------------------------------- dummy helpers
def catmull(zs, rs):
    zs = np.array(zs, float); rs = np.array(rs, float)

    def f(z):
        z = min(max(z, zs[0]), zs[-1])
        i = int(np.searchsorted(zs, z, side='right') - 1)
        i = min(max(i, 0), len(zs) - 2)
        t = (z - zs[i]) / (zs[i + 1] - zs[i])
        p0 = rs[max(i - 1, 0)]; p1 = rs[i]; p2 = rs[i + 1]; p3 = rs[min(i + 2, len(rs) - 1)]
        return 0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3)
    return f


class Lumpy:
    """lathe-like sack with lumps; u = 0 at the back (+Y), 0.5 at the front (-Y)."""
    def __init__(self, rfun, z0, z1, squash=1.0, lump=0.05, phase=0.0):
        self.rfun, self.z0, self.z1, self.squash, self.lump, self.phase = rfun, z0, z1, squash, lump, phase

    def pos(self, u, z, off=0.0):
        th = 2 * math.pi * u + math.pi / 2
        p = self.phase
        l = (0.5 * math.sin(3 * th + 1.3 + p) * math.sin(9 * z + 0.5 + p) + 0.3 * math.sin(5 * th + 0.4 + 2 * p) * math.sin(14 * z + 2.1)
             + 0.2 * math.sin(2 * th + 2.0 + p) * math.sin(23 * z + 1.0))
        r = self.rfun(z) * (1 + self.lump * l) + off
        return np.array((r * math.cos(th), r * math.sin(th) * self.squash, z))

    def frame(self, u, z, off=0.0):
        """surface frame: x = along +u (horizontal), y = up, z = outward normal"""
        p = self.pos(u, z, off)
        du = self.pos(u + 1e-3, z, off) - self.pos(u - 1e-3, z, off)
        dz = self.pos(u, z + 1e-3, off) - self.pos(u, z - 1e-3, off)
        du /= np.linalg.norm(du); dz /= np.linalg.norm(dz)
        n = np.cross(du, dz); n /= np.linalg.norm(n)
        dz = np.cross(n, du)
        return frame(p, du, dz, n)

    def geo(self, n=40, nr=18, v0=0.0, v1=1.0):
        V = []; F = []; UV = []
        for k in range(nr + 1):
            z = self.z0 + (self.z1 - self.z0) * k / nr
            for i in range(n):
                V.append(self.pos(i / n, z))
        for k in range(nr):
            va = v0 + (v1 - v0) * k / nr; vb = v0 + (v1 - v0) * (k + 1) / nr
            for i in range(n):
                j = (i + 1) % n
                F.append((k * n + i, k * n + j, (k + 1) * n + j, (k + 1) * n + i))
                UV.append([(i / n, va), ((i + 1) / n, va), ((i + 1) / n, vb), (i / n, vb)])
        F.append(tuple(range(n - 1, -1, -1))); UV.append([(i / n, v0) for i in range(n - 1, -1, -1)])
        F.append(tuple(nr * n + i for i in range(n))); UV.append([(i / n, v1) for i in range(n)])
        sm = [True] * (nr * n) + [False, False]
        return np.array(V, float), F, UV, sm


def add_sack(mb, L, mat, n, nr, M=None, name="sack", atlas=False):
    V, F, UV, sm = L.geo(n, nr)
    kinds = ['s'] * (len(F) - 2) + ['c', 'c']
    if atlas:
        return mb.add(V, F, mat, M, kinds, smooth={'s': True, 'c': False}, name=name, uvs=UV)
    return mb.add(V, F, mat, M, kinds, smooth={'s': True, 'c': False}, name=name, grain=2)


def tuft(mb, p, d, count, spread, length, rng, r=0.0045, name="straw"):
    d = np.array(d, float); d /= np.linalg.norm(d)
    p = np.array(p, float)
    for _ in range(count):
        v = d + np.array([rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1)]) * spread
        v /= np.linalg.norm(v)
        q = p + np.array([rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1)]) * 0.012 - v * 0.02
        mb.spike(q, v, length * rng.uniform(0.6, 1.1) + 0.02, r * rng.uniform(0.8, 1.3), "straw", name=name)


def stitch(mb, M, length=0.034, ang=0.0, w=0.005, mat="thread", name="stitch", lift=0.0):
    """a thread stitch lying on a surface frame M (x,y tangent; z normal)"""
    mb.add(*cbox_geo(length / 2, w / 2, w / 2, 0.0)[:2], mat, M @ R('z', ang) @ T(0, 0, 0.001 + lift), name=name)


def rope_loop(mb, L, z, r=0.011, n=48, off=0.006, name="rope", tilt=0.0):
    P = [L.pos(i / n, z + tilt * math.sin(2 * math.pi * i / n), off) for i in range(n)]
    mb.tube(P, r, "rope", ns=8, closed=True, name=name)


def rope_knot(mb, p, out, rng, name="rope_knot"):
    p = np.array(p, float); out = np.array(out, float)
    mb.lathe([(0, -0.02), (0.017, -0.012), (0.022, 0.0), (0.017, 0.012), (0, 0.02)], "rope", n=8, M=T(*(p + out * 0.012)), name=name)
    for s in (-1, 1):
        e = p + out * 0.03 + np.array((s * 0.03, 0, -0.10 - 0.03 * rng.random()))
        mb.rod(p + out * 0.008, e, 0.009, "rope", n=6, r1=0.007, name=name + "_end")
        tuft(mb, e, (0, 0, -1), 4, 0.35, 0.03, rng, r=0.003, name=name + "_fray")


def build_dummy():
    mb = MB("dummy", seed=7)
    rng = mb.rng
    # ---------------- base: cross of beams, angle irons, braces, sandbags
    mb.box((-0.56, -0.06, 0), (0.56, 0.06, 0.10), "wood_dark", bevel=0.008, name="base_beam_x")
    mb.box((-0.058, -0.56, 0), (0.058, -0.06, 0.098), "wood_dark", bevel=0.008, name="base_beam_y_front")
    mb.box((-0.058, 0.06, 0), (0.058, 0.56, 0.098), "wood_dark", bevel=0.008, name="base_beam_y_back")
    mb.box((-0.06, -0.06, 0.10), (0.06, 0.06, 1.72), "wood_old", bevel=0.01, name="post")
    for k in range(4):
        Mr = R('z', 90 * k)
        top = 0.10 if k % 2 == 0 else 0.098
        # angle iron
        mb.box((0.058, -0.036, top - 0.002), (0.066, 0.036, 0.30), "iron_dark", bevel=0.002, M=Mr, name="angle_iron_v")
        mb.box((0.056, -0.040, top - 0.003), (0.22, 0.040, top + 0.007), "iron_dark", bevel=0.002, M=Mr, name="angle_iron_h")
        for (bx, bz, ax) in ((0.12, None, 'h'), (0.18, None, 'h'), (None, 0.16, 'v'), (None, 0.25, 'v')):
            if ax == 'h':
                mb.cyl(0.011, 0.009, 0.014, "steel", n=6, M=Mr @ T(bx, 0, top + 0.002), name="bolt", smooth=False)
            else:
                mb.cyl(0.011, 0.009, 0.014, "steel", n=6, M=Mr @ T(0.061, 0, bz) @ R('y', 90), name="bolt", smooth=False)
        # diagonal brace from beam to post
        Ma, Lb = aim((0.40, 0, 0.082), (0.04, 0, 0.56))
        mb.box((-0.028, -0.022, 0), (0.028, 0.022, Lb), "wood_old", bevel=0.005, M=Mr @ Ma, name="brace")
        mb.rod((0.352, 0.0, 0.10), (0.352 + 0.03, 0.0, 0.10 + 0.04), 0.008, "iron_dark", n=6, name="brace_peg") if False else None
        # sandbag weights on the beam ends
        rf = catmull([-0.17, -0.15, -0.08, 0.0, 0.08, 0.14, 0.17], [0.03, 0.075, 0.105, 0.11, 0.1, 0.07, 0.035])
        Ls = Lumpy(rf, -0.17, 0.17, squash=0.62, lump=0.08, phase=k * 1.7)
        Mb = Mr @ T(0.40, 0.0, top + 0.055) @ R('y', 90)
        add_sack(mb, Ls, "burlap_plain", 14, 10, M=Mb, name="sandbag")
        P = [Ls.pos(i / 14, 0.135, 0.004) for i in range(14)]
        mb.tube(P, 0.007, "rope", ns=6, closed=True, M=Mb, name="sandbag_tie")
    # ---------------- torso
    rt = catmull([0.80, 0.84, 0.90, 0.98, 1.08, 1.20, 1.32, 1.40, 1.46, 1.50, 1.53],
                 [0.095, 0.105, 0.185, 0.225, 0.240, 0.250, 0.240, 0.205, 0.140, 0.100, 0.092])
    torso = Lumpy(rt, 0.80, 1.53, squash=0.82, lump=0.035)
    V, F, UV, sm = torso.geo(48, 26)
    kinds = ['s'] * (len(F) - 2) + ['c', 'c']
    mb.add(V, F, {'s': "burlap", 'c': "burlap_plain"}, None, kinds, smooth={'s': True, 'c': False}, name="torso", uvs=UV)
    rope_loop(mb, torso, 0.845, r=0.012, name="rope_bottom")
    rope_loop(mb, torso, 0.985, r=0.012, name="rope_waist", tilt=0.012)
    rope_loop(mb, torso, 1.006, r=0.012, name="rope_waist2", tilt=-0.008)
    rope_loop(mb, torso, 1.478, r=0.011, name="rope_neck")
    rope_knot(mb, torso.pos(0.43, 0.995, 0.012), (-0.35, -0.93, 0), rng)
    rope_knot(mb, torso.pos(0.56, 1.478, 0.012), (0.3, -0.95, 0), rng, name="neck_knot")
    # stitched seam (front-right of the dummy) and a patch on the flank
    for k in range(13):
        z = 0.90 + k * 0.042
        Mf = torso.frame(0.655, z, 0.0)
        stitch(mb, Mf, 0.036, 33); stitch(mb, Mf, 0.036, -33, lift=0.0015)
    Mp = torso.frame(0.29, 1.10, -0.004)
    mb.box((-0.06, -0.07, -0.004), (0.06, 0.07, 0.008), "burlap_patch", bevel=0.002, M=Mp, name="patch")
    for i in range(5):
        t = -0.048 + i * 0.024
        for (px, py, a, lz) in ((t, 0.066, 90, 0.0), (t, -0.066, 90, 0.0), (0.056, t * 1.0, 0, 0.0012), (-0.056, t * 1.0, 0, 0.0012)):
            mb.add(*cbox_geo(0.011, 0.0025, 0.0025)[:2], "thread", Mp @ T(px, py, 0.009 + lz) @ R('z', a), name="patch_stitch")
    # straw: neck ruff, bottom skirt, slashes
    for i in range(12):
        u = i / 12
        p = torso.pos(u, 1.515, -0.03)
        d = torso.pos(u, 1.515) - np.array((0, 0, 1.515)); d[2] = 0.09
        tuft(mb, p, d, 5, 0.35, 0.09, rng, name="straw_neck")
        p = torso.pos(u, 0.815, -0.03)
        d = torso.pos(u, 0.815) - np.array((0, 0, 0.815)); d[2] = -0.16
        tuft(mb, p, d, 6, 0.3, 0.11, rng, name="straw_bottom")
    for (u, z) in ((0.44, 1.30), (0.585, 1.05), (0.36, 0.93)):
        Mf = torso.frame(u, z)
        tuft(mb, Mf[:3, 3], Mf[:3, 2] + np.array((0, 0, -0.3)), 9, 0.45, 0.07, rng, name="straw_slash")
    # ---------------- arms: crossbar, stuffed sleeves, ties, straw
    mb.rod((-0.63, 0, 1.38), (0.63, 0, 1.38), 0.03, "wood_old", n=12, name="crossbar")
    for sx in (-1, 1):
        rs = catmull([0.12, 0.2, 0.3, 0.4, 0.47, 0.5, 0.52], [0.085, 0.085, 0.078, 0.072, 0.056, 0.05, 0.047])
        Ls = Lumpy(rs, 0.12, 0.52, squash=1.0, lump=0.06, phase=sx * 0.9)
        Ms = T(0, 0, 1.38) @ R('y', 90 * sx)
        add_sack(mb, Ls, "burlap_plain", 18, 10, M=Ms, name="sleeve")
        P = [Ls.pos(i / 20, 0.478, 0.004) for i in range(20)]
        mb.tube(P, 0.009, "rope", ns=7, closed=True, M=Ms, name="wrist_tie")
        for i in range(7):
            a = 2 * math.pi * i / 7
            tuft(mb, (sx * 0.515, 0.03 * math.cos(a), 1.38 + 0.03 * math.sin(a)), (sx, 0.5 * math.cos(a), 0.5 * math.sin(a)), 5, 0.3, 0.08, rng, name="straw_wrist")
        mb.cyl(0.034, 0.034, 0.012, "iron_dark", n=12, M=T(sx * 0.632, 0, 1.38) @ R('y', 90 * sx) @ T(0, 0, -0.012), name="bar_cap")
    # ---------------- head
    rh = catmull([1.485, 1.51, 1.55, 1.60, 1.66, 1.72, 1.77, 1.80], [0.078, 0.098, 0.120, 0.130, 0.130, 0.118, 0.085, 0.04])
    head = Lumpy(rh, 1.485, 1.80, squash=0.95, lump=0.03, phase=0.6)
    add_sack(mb, head, "burlap_plain", 28, 14, name="head")
    for eu in (0.5 - 0.058, 0.5 + 0.058):                      # X eyes
        Mf = head.frame(eu, 1.635)
        stitch(mb, Mf, 0.040, 45, w=0.006); stitch(mb, Mf, 0.040, -45, w=0.006, lift=0.0015)
    for i in range(7):                                         # stitched mouth
        u = 0.5 + (i - 3) * 0.018
        Mf = head.frame(u, 1.565 - 0.006 * abs(i - 3) ** 1.3 * 0.0 + 0.004 * (abs(i - 3)))
        stitch(mb, Mf, 0.024, 90, w=0.005)
        if i < 6:
            Mf2 = head.frame(u + 0.009, 1.565 + 0.004 * (abs(i - 3) + abs(i - 2)) / 2)
            stitch(mb, Mf2, 0.03, 12 if i < 3 else -12, w=0.004, name="mouth_line", lift=-0.0012)
    # ---------------- helmet (dented steel, slightly askew)
    MH = T(0, 0, 1.70) @ R('x', -5) @ R('y', 6) @ T(0, 0, -1.70)
    prof = [(0.145, 1.695), (0.146, 1.72), (0.142, 1.75), (0.132, 1.785), (0.114, 1.82), (0.088, 1.85), (0.054, 1.872), (0.02, 1.884), (0, 1.887)]
    V, F, K = lathe_geo(prof, 32)
    dents = [((0.10, -0.09, 1.80), 0.045, 0.018), ((-0.11, -0.02, 1.83), 0.04, 0.014), ((0.02, 0.12, 1.79), 0.05, 0.016), ((-0.06, -0.10, 1.76), 0.03, 0.01)]
    for c, sig, dep in dents:
        c = np.array(c)
        dd = np.linalg.norm(V - c, axis=1)
        w = np.exp(-(dd / sig) ** 2) * dep
        ctr = np.array((0, 0, 1.74))
        dirn = V - ctr
        dirn /= np.maximum(np.linalg.norm(dirn, axis=1, keepdims=True), 1e-9)
        V = V - dirn * w[:, None]
    mb.add(V, F, {'side': "steel_worn", 'cap0': "leather"}, MH, K, smooth={'side': True, 'default': False}, name="helmet_dome")
    mb.ring([(0.138, 1.672), (0.156, 1.672), (0.158, 1.690), (0.152, 1.712), (0.138, 1.712)], "steel", n=32, M=MH, name="helmet_brim")
    for i in range(14):
        a = 2 * math.pi * (i + 0.5) / 14
        mb.cyl(0.008, 0.006, 0.012, "brass", n=6, M=MH @ R('z', math.degrees(a)) @ T(0.150, 0, 1.694) @ R('y', 90), name="helmet_rivet", smooth=False)
    # crest ridge front-to-back (concave prism in the YZ plane)
    outer = []; inner = []
    for i in range(15):
        a = math.pi * i / 14
        rr = catmull([0, 0.2, 0.4, 0.5, 0.6, 0.8, 1.0], [0.147, 0.142, 0.155, 0.163, 0.155, 0.142, 0.147])(i / 14)
        ry = 0.147 * math.cos(a)
        rz = 1.70 + (0.187) * math.sin(a)
        outer.append((ry * 1.045 if False else ry * (1 + 0.05), rz + 0.008 * math.sin(a) + 0.002))
        inner.append((ry * 0.93, rz - 0.022 * math.sin(a) - 0.004))
    mb.prism(outer + inner[::-1], -0.013, 0.013, "steel", plane='yz', M=MH, name="helmet_crest")
    # nasal bar
    mb.box((-0.016, -0.162, 1.585), (0.016, -0.150, 1.70), "steel", bevel=0.004, M=MH @ T(0, 0.004, 0) , name="helmet_nasal")
    mb.cyl(0.008, 0.006, 0.012, "brass", n=6, M=MH @ T(0, -0.152, 1.692) @ R('x', 90), name="helmet_rivet", smooth=False)
    # ---------------- shield on the left (+X) arm
    RS = 0.25
    SH = T(0.425, -0.166, 1.30) @ R('y', 8)
    circ = [(RS * math.cos(2 * math.pi * i / 40), RS * math.sin(2 * math.pi * i / 40)) for i in range(40)]
    mb.prism([(x * 0.972, z * 0.972) for x, z in circ], -0.010, 0.0, "wood_dark", plane='xz', M=SH, name="shield_back")

    def clip(poly, xa, xb):
        def cl(poly, x, keep_gt):
            out = []
            for i in range(len(poly)):
                p, q = poly[i], poly[(i + 1) % len(poly)]
                ip = (p[0] >= x) if keep_gt else (p[0] <= x)
                iq = (q[0] >= x) if keep_gt else (q[0] <= x)
                if ip:
                    out.append(p)
                if ip != iq:
                    t = (x - p[0]) / (q[0] - p[0])
                    out.append((x, p[1] + t * (q[1] - p[1])))
            return out
        return cl(cl(poly, xa, True), xb, False)

    def suv(Vl, Vw, k):
        return (Vl[0] / (2 * RS) + 0.5, Vl[1] / (2 * RS) + 0.5)
    for i in range(6):
        xa = -RS + i * (2 * RS / 6) + 0.002; xb = -RS + (i + 1) * (2 * RS / 6) - 0.002
        poly = clip(circ, xa, xb)
        mb.prism(poly, -0.030 - 0.002 * (i % 2), -0.006, "shield_paint", plane='xz', M=SH, name="shield_plank", uvfn=suv)
    MR = SH @ R('x', 90)
    mb.ring([(0.238, 0.004), (0.262, 0.004), (0.262, 0.036), (0.238, 0.036)], "iron_dark", n=40, M=MR, name="shield_rim")
    mb.lathe([(0.082, 0.024), (0.082, 0.038), (0.062, 0.040), (0.055, 0.058), (0.038, 0.072), (0.016, 0.080), (0, 0.082)], "steel_worn", n=20, M=MR, name="shield_boss")
    for i in range(6):
        a = 2 * math.pi * (i + 0.5) / 6
        mb.cyl(0.007, 0.005, 0.01, "brass", n=6, M=MR @ T(0.072 * math.cos(a), 0.072 * math.sin(a), 0.034), name="boss_rivet", smooth=False)
    for i in range(16):
        a = 2 * math.pi * i / 16
        mb.cyl(0.008, 0.006, 0.012, "steel", n=6, M=MR @ T(0.25 * math.cos(a), 0.25 * math.sin(a), 0.030), name="rim_rivet", smooth=False)
    # leather straps looping around the sleeve, ends sunk into the shield back
    for x, rr in ((0.30, 0.085), (0.44, 0.070)):
        zc = 1.38
        mb.box((x - 0.016, -0.172, zc + rr - 0.004), (x + 0.016, rr + 0.004, zc + rr + 0.004), "leather", bevel=0.001, name="strap_top")
        mb.box((x - 0.016, -0.172, zc - rr - 0.004), (x + 0.016, rr + 0.004, zc - rr + 0.004), "leather", bevel=0.001, name="strap_bottom")
        mb.box((x - 0.015, rr - 0.004, zc - rr - 0.002), (x + 0.015, rr + 0.003, zc + rr + 0.002), "leather", bevel=0.001, name="strap_back")
        mb.cyl(0.006, 0.005, 0.008, "brass", n=6, M=T(x, rr * 0.3, zc + rr + 0.002), name="strap_rivet", smooth=False)
    return finish("dummy", mb, [])


env_walls.BUILDERS["crate"] = build_crate
env_walls.BUILDERS["dummy"] = build_dummy
env_walls.VIEW["crate"] = ((0, 0, 0.5), 3.2)
env_walls.VIEW["dummy"] = ((0, 0, 0.95), 3.6)

if __name__ == "__main__":
    import render_util
    bpy.ops.wm.read_factory_settings(use_empty=True)
    setup_materials()
    names = sys.argv[1:] or ["crate", "dummy"]
    for n in names:
        env_walls.BUILDERS[n]()
        for o in PIECES[n]['objs']:
            o.hide_render = True
    bpy.ops.wm.save_as_mainfile(filepath=f"{OUT}/props_debug.blend")
    preview_backface_magenta()
    for n in names:
        objs = PIECES[n]['objs']
        objs[0].hide_render = False
        tgt, dist = env_walls.VIEW[n]
        render_util.render_views(f"{REN}/{n}", target=tgt, dist=dist, views=("front", "back", "left", "right", "top", "below", "iso"), samples=10)
        objs[0].hide_render = True
