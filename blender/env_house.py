"""Medieval timber-frame cottage (enterable, climbable). python3 env_house.py [norender]

Blender coords: X = long axis (ridge direction), door on the -Y long side, Z up, origin = footprint centre on the ground.
"""
import bpy, sys, math
sys.path.insert(0, "/home/claude/game/blender")
import numpy as np
from env_common import *
from env_walls import face_frame

PITCH = 35.0
TAN, COS, SIN = math.tan(math.radians(PITCH)), math.cos(math.radians(PITCH)), math.sin(math.radians(PITCH))
VK = 1.0 / COS                 # vertical offset per unit of perpendicular offset
HX, HY = 4.5, 3.5              # outer half footprint
WT = 0.30                      # wall thickness
EAVE_Y, EAVE_Z = 3.9, 3.0      # eave edge (top of tiles) : overhang 0.4
ROOF_X = 4.9                   # gable overhang 0.4
RIDGE_Z = EAVE_Z + EAVE_Y * TAN
SLOPE = EAVE_Y / COS           # slope length eave->ridge
# perpendicular layer offsets below the roof top plane (n = 0 is the plane through the tile tops = collision plane)
TILE_T, TILE_L, NROWS = 0.022, 0.44, 14
TILE_E = (SLOPE - 0.34) / (NROWS - 1)
TILE_D = TILE_T * TILE_L / TILE_E
N_DECK_TOP = -(TILE_D + TILE_T)
N_DECK_BOT = N_DECK_TOP - 0.035
N_BOARD_TOP = N_DECK_BOT + 0.005
N_BOARD_BOT = N_DECK_BOT - 0.012
N_RAFT_TOP = N_BOARD_BOT + 0.004
N_RAFT_BOT = N_RAFT_TOP - 0.14
# depth classes (half depth) so that coplanar faces never overlap where timbers join
D_POST, D_GRAFT, D_RAIL, D_COLLAR, D_BRACE, D_BRACE2, D_PLASTER = 0.150, 0.147, 0.145, 0.143, 0.140, 0.137, 0.120
# chimney
CH_X0, CH_X1, CH_Y = 3.30, 4.20, 0.45
CH_TOP = 6.70
# porch
P_TAN, P_COS, P_SIN = math.tan(math.radians(12)), math.cos(math.radians(12)), math.sin(math.radians(12))
P_Z0, P_DEPTH, P_HX = 2.60, 1.5, 1.5
DOOR_HW, DOOR_H = 0.6, 2.24    # clear half width, lintel underside (2.20 above the 0.04 floor)
FLOOR_Z = 0.04


def zT(y):
    return EAVE_Z + (EAVE_Y - abs(y)) * TAN


def zP(d):
    return P_Z0 - d * P_TAN


def roof_frame(side):
    """local (x', s', n): s' = distance up the slope from the eave edge, n = perpendicular (up/out)."""
    if side > 0:
        return frame((0, EAVE_Y, EAVE_Z), (-1, 0, 0), (0, -COS, SIN), (0, SIN, COS))
    return frame((0, -EAVE_Y, EAVE_Z), (1, 0, 0), (0, COS, SIN), (0, -SIN, COS))


def porch_frame():
    return frame((0, -HY - P_DEPTH, zP(P_DEPTH)), (1, 0, 0), (0, P_COS, P_SIN), (0, -P_SIN, P_COS))


STONES = ("stone_a", "stone_b", "stone_c")
TILES = ("roof_tile_a", "roof_tile_b", "roof_tile_c")


# ----------------------------------------------------------------------------- walls
def stone_run(mb, W, u0, u1, v0, v1, w_in, w_out, rng, courses=2, jitter=0.02, name="foundation_stone"):
    """courses of chamfered stones along u; depth from w_in to w_out(+jitter)."""
    ch = (v1 - v0) / courses
    for c in range(courses):
        u = u0
        first = True
        while u < u1 - 1e-6:
            ln = rng.uniform(0.28, 0.55)
            if first and c % 2 == 1:
                ln *= 0.55
            first = False
            if u1 - (u + ln) < 0.2:
                ln = u1 - u
            wo = w_out + (rng.uniform(0, jitter) if w_out > w_in else -rng.uniform(0, jitter))
            lo = (u + 0.006, v0 + c * ch + 0.006, min(w_in, wo))
            hi = (u + ln - 0.006, v0 + (c + 1) * ch - 0.006, max(w_in, wo))
            mb.box(lo, hi, rng.choice(STONES), bevel=0.014, M=W, name=name)
            u += ln


def brace_poly(a, v0, b, v1, bw=0.12, ext=0.05):
    """parallelogram strip from (a,v0) to (b,v1)."""
    d = np.array((b - a, v1 - v0), float)
    L = np.linalg.norm(d); d /= L
    n = np.array((-d[1], d[0])) * bw / 2
    p = np.array((a, v0)) - d * ext
    q = np.array((b, v1)) + d * ext
    return [tuple(p - n), tuple(q - n), tuple(q + n), tuple(p + n)]


_PEGS = set()


def peg(mb, W, u, v, side):
    """wooden peg head on the outer (side=+1) or inner (side=-1) face"""
    M = W @ T(u, v, side * (D_POST - 0.008))
    key = tuple(np.round(M[:3, 3], 3)) + (side,)
    if key in _PEGS:
        return
    _PEGS.add(key)
    if side < 0:
        M = M @ R('x', 180)
    mb.cyl(0.013, 0.011, 0.018, "wood_light", n=6, M=M, name="peg", smooth=False)


def build_wall(mb, face, dist, half, posts, bays, rng, windows_out):
    W = face_frame(face, dist)
    edges = []
    prev = -half
    for p in posts:
        c, w = p[0], p[1]
        edges.append((prev, c - w / 2))
        prev = c + w / 2
    edges.append((prev, half))
    door_bay = None
    for p in posts:
        c, w = p[0], p[1]
        ground = len(p) > 2
        mb.box((c - w / 2, 0.0 if ground else 0.64, -D_POST), (c + w / 2, 2.97, D_POST), "wood_beam", bevel=0.010, M=W, name="post")
    for (a, b), spec in zip(edges, bays):
        kind, _, opt = spec.partition(':')
        c_l = a - 0.08; c_r = b + 0.08

        def rail(v0, v1, name="rail"):
            mb.box((a - 0.012, v0, -D_RAIL), (b + 0.012, v1, D_RAIL), "wood_beam", bevel=0.008, M=W, name=name)
            for cu in (c_l, c_r):
                if abs(cu) < half + 0.2:
                    peg(mb, W, cu, (v0 + v1) / 2, 1); peg(mb, W, cu, (v0 + v1) / 2, -1)

        def plaster(v0, v1):
            mb.box((a - 0.015, v0 - 0.015, -D_PLASTER), (b + 0.015, v1 + 0.015, D_PLASTER), "plaster", M=W, name="plaster")
        if kind == 'plain':
            rail(1.58, 1.70)
            plaster(0.66, 1.58); plaster(1.70, 2.95)
            if opt == '/':
                mb.prism(brace_poly(a, 0.66, b, 1.58), -D_BRACE, D_BRACE, "wood_beam", M=W, name="brace")
            elif opt == '\\':
                mb.prism(brace_poly(a, 1.58, b, 0.66), -D_BRACE, D_BRACE, "wood_beam", M=W, name="brace")
            elif opt == 'x':
                mb.prism(brace_poly(a, 0.66, b, 1.58), -D_BRACE, D_BRACE, "wood_beam", M=W, name="brace")
                mb.prism(brace_poly(a, 1.58, b, 0.66), -D_BRACE2, D_BRACE2, "wood_beam", M=W, name="brace")
        elif kind == 'window':
            rail(0.88, 1.00, "window_sill_rail"); rail(2.10, 2.22, "window_head_rail")
            plaster(0.66, 0.88); plaster(2.22, 2.95)
            mb.box(((a + b) / 2 - 0.05, 0.65, -D_BRACE), ((a + b) / 2 + 0.05, 0.89, D_BRACE), "wood_beam", bevel=0.006, M=W, name="stud")
            mb.box(((a + b) / 2 - 0.05, 2.21, -D_BRACE), ((a + b) / 2 + 0.05, 2.96, D_BRACE), "wood_beam", bevel=0.006, M=W, name="stud")
            windows_out.append((W, a, b, 1.0, 2.1))
        elif kind == 'door':
            rail(DOOR_H, DOOR_H + 0.17, "door_lintel")
            plaster(DOOR_H + 0.17, 2.95)
            mb.box((-0.05, DOOR_H + 0.16, -D_BRACE), (0.05, 2.96, D_BRACE), "wood_beam", bevel=0.006, M=W, name="stud")
            door_bay = (a, b)
    # sill beam + stone foundation (interrupted by the door bay)
    runs = [(-half, half)]
    if door_bay:
        a, b = door_bay
        runs = [(-half, a - 0.18), (b + 0.18, half)]
    for (r0, r1) in runs:
        e0 = r0 - 0.012 if r0 == -half else r0 - 0.01
        e1 = r1 + 0.012 if r1 == half else r1 + 0.01
        mb.box((e0, 0.495, -D_RAIL), (e1, 0.66, D_RAIL), "wood_beam", bevel=0.008, M=W, name="sill_beam")
        lw = face in ('-y', '+y')
        c0 = (r0 - 0.28 if lw else r0 - 0.02) if r0 == -half else r0 - 0.01
        c1 = (r1 + 0.28 if lw else r1 + 0.02) if r1 == half else r1 + 0.01
        zc = 0.003 if lw else 0.005
        mb.box((c0, zc, -0.135), (c1, 0.487 - zc, 0.165), "mortar", M=W, name="foundation_core")
        s0 = r0 + 0.03 if r0 == -half else r0
        s1 = r1 - 0.03 if r1 == half else r1
        stone_run(mb, W, s0, s1, 0.0, 0.5, 0.13, 0.195, rng)
        stone_run(mb, W, s0, s1, 0.0, 0.5, -0.13, -0.152, rng, jitter=0.012, name="foundation_stone_in")
    return W


def build_window(mb, W, a, b, v0, v1, rng):
    c = (a + b) / 2
    mb.box((a - 0.004, v0 - 0.004, -0.10), (a + 0.045, v1 + 0.004, 0.10), "wood_dark", bevel=0.005, M=W, name="window_casing")
    mb.box((b - 0.045, v0 - 0.004, -0.10), (b + 0.004, v1 + 0.004, 0.10), "wood_dark", bevel=0.005, M=W, name="window_casing")
    mb.box((a + 0.04, v0 - 0.004, -0.096), (b - 0.04, v0 + 0.045, 0.096), "wood_dark", bevel=0.005, M=W, name="window_casing")
    mb.box((a + 0.04, v1 - 0.045, -0.096), (b - 0.04, v1 + 0.004, 0.096), "wood_dark", bevel=0.005, M=W, name="window_casing")
    for (u0, u1) in ((a + 0.04, a + 0.075), (b - 0.075, b - 0.04)):
        mb.box((u0, v0 + 0.04, -0.033), (u1, v1 - 0.04, 0.033), "wood_light", bevel=0.004, M=W, name="window_sash")
    for (q0, q1) in ((v0 + 0.04, v0 + 0.075), (v1 - 0.075, v1 - 0.04)):
        mb.box((a + 0.07, q0, -0.031), (b - 0.07, q1, 0.031), "wood_light", bevel=0.004, M=W, name="window_sash")
    mb.box((c - 0.016, v0 + 0.07, -0.027), (c + 0.016, v1 - 0.07, 0.027), "wood_light", bevel=0.004, M=W, name="window_mullion")
    for vm in (v0 + (v1 - v0) / 3, v0 + 2 * (v1 - v0) / 3):
        mb.box((a + 0.07, vm - 0.014, -0.024), (b - 0.07, vm + 0.014, 0.024), "wood_light", bevel=0.004, M=W, name="window_mullion")
    mb.box((a + 0.06, v0 + 0.06, -0.005), (b - 0.06, v1 - 0.06, 0.005), "glass", M=W, name="window_glass")
    mb.box((a - 0.07, v0 - 0.012, 0.03), (b + 0.07, v0 + 0.028, 0.225), "wood_dark", bevel=0.008, M=W, name="window_sill_out")
    mb.box((a - 0.05, v0 - 0.012, -0.215), (b + 0.05, v0 + 0.026, -0.03), "wood_dark", bevel=0.008, M=W, name="window_sill_in")
    # shutters, opened flat against the outside wall
    for side in (-1, 1):
        he = a - 0.012 if side < 0 else b + 0.012          # hinge edge
        fe = he + side * 0.45                               # free edge
        u0, u1 = sorted((he, fe))
        s0, s1 = v0 + 0.045, v1 - 0.02
        mb.box((u0, s0, D_POST - 0.004), (u1, s1, 0.1585), "wood_dark", M=W, name="shutter_back")
        pw = (u1 - u0) / 3
        for k in range(3):
            mb.box((u0 + k * pw + 0.002, s0 + 0.003, 0.155), (u0 + (k + 1) * pw - 0.002, s1 - 0.003, 0.174 + rng.uniform(0, 0.002)),
                   "wood_old", bevel=0.004, M=W, name="shutter_plank")
        bl, bh = s0 + 0.12, s1 - 0.12
        for vb in (bl, bh):
            mb.box((u0 + 0.012, vb - 0.04, 0.170), (u1 - 0.012, vb + 0.04, 0.190), "wood_dark", bevel=0.004, M=W, name="shutter_batten")
            h0, h1 = sorted((he - side * 0.02, he + side * 0.30))
            mb.box((h0, vb - 0.016, 0.186), (h1, vb + 0.016, 0.196), "iron_dark", bevel=0.002, M=W, name="shutter_hinge")
            for k in range(3):
                mb.cyl(0.007, 0.005, 0.008, "iron_dark", n=6, M=W @ T(he + side * (0.06 + k * 0.1), vb, 0.194), name="hinge_nail", smooth=False)
            mb.cyl(0.011, 0.011, 0.075, "iron_dark", n=8, M=W @ T(he - side * 0.014, vb - 0.0375, 0.178) @ R('x', -90), name="shutter_pintle")
            b0, b1 = sorted((he - side * 0.030, he - side * 0.002))
            mb.box((b0, vb - 0.022, 0.085), (b1, vb + 0.022, 0.184), "iron_dark", bevel=0.002, M=W, name="pintle_bracket")
        pa = (u0 + 0.03, bl + 0.045) if side > 0 else (u1 - 0.03, bl + 0.045)
        pb = (u1 - 0.03, bh - 0.045) if side > 0 else (u0 + 0.03, bh - 0.045)
        mb.prism(brace_poly(pa[0], pa[1], pb[0], pb[1], bw=0.07, ext=0.03), 0.173, 0.186, "wood_dark", M=W, name="shutter_brace")
        mb.box((fe - side * 0.06 - 0.012, s0 - 0.06, D_PLASTER - 0.005), (fe - side * 0.06 + 0.012, s0 + 0.03, 0.200), "iron_dark", bevel=0.003, M=W, name="shutter_dog")


# ----------------------------------------------------------------------------- roof
def tile_geo(xc, hw, s_low, s_up, s_up_nom, cut_left=False, cut_right=False, rad=0.085, t=TILE_T, dlt=TILE_D, L=TILE_L):
    """beaver-tail tile in roof-frame coords. top surface reaches n = 0 at its lower end."""
    pts = [(xc - hw, s_up), (xc - hw, s_low + (0 if cut_left else rad))]
    if not cut_left:
        for k in range(1, 4):
            a = math.pi * (1 - k / 8.0)
            pts.append((xc + hw * math.cos(a), s_low + rad * (1 - math.sin(a))))
    pts.append((xc, s_low))
    if not cut_right:
        for k in range(1, 4):
            a = math.pi * (0.5 - k / 8.0)
            pts.append((xc + hw * math.cos(a), s_low + rad * (1 - math.sin(a))))
        pts.append((xc + hw, s_low + rad))
    else:
        pts.append((xc + hw, s_low))
    pts.append((xc + hw, s_up))
    clean = []
    for p in pts:
        if not clean or (abs(p[0] - clean[-1][0]) > 1e-9 or abs(p[1] - clean[-1][1]) > 1e-9):
            clean.append(p)
    pts = clean
    if poly_area2(pts) < 0:
        pts = pts[::-1]
    n = len(pts)

    def nb(s):
        return N_DECK_TOP + dlt * (s_up_nom - s) / L
    V = [(x, s, nb(s)) for x, s in pts] + [(x, s, nb(s) + t) for x, s in pts]
    F = [tuple(range(n - 1, -1, -1)), tuple(range(n, 2 * n))]
    for i in range(n):
        j = (i + 1) % n
        F.append((i, j, n + j, n + i))
    return np.array(V, float), F


def in_chimney(x, y, margin=0.0):
    return (CH_X0 + margin) < x < (CH_X1 - margin) and abs(y) < CH_Y - margin


def build_roof(mb, rng):
    yE = EAVE_Y - 0.025
    a, b = N_DECK_TOP * VK, N_DECK_BOT * VK
    poly = [(-yE, zT(yE) + a), (0, RIDGE_Z + a), (yE, zT(yE) + a), (yE, zT(yE) + b), (0, RIDGE_Z + b), (-yE, zT(yE) + b)]
    mb.prism(poly, -(ROOF_X - 0.02), ROOF_X - 0.02, "wood_dark", plane='yz', name="roof_deck")
    bt, bb = N_BOARD_TOP * VK, N_BOARD_BOT * VK
    for side in (-1, 1):
        y = 0.075
        k = 0
        while y < yE - 0.02:
            y1 = min(y + 0.165, yE)
            ya, yb = sorted((side * (y + 0.003), side * (y1 - 0.003)))
            mb.prism([(ya, zT(ya) + bb), (yb, zT(yb) + bb), (yb, zT(yb) + bt), (ya, zT(ya) + bt)], -(ROOF_X - 0.03), ROOF_X - 0.03,
                     "wood_plank" if k % 3 else "wood_light", plane='yz', name="ceiling_board", grain=2)
            y = y1; k += 1
    rt, rb = N_RAFT_TOP * VK, N_RAFT_BOT * VK
    xs = [i * 0.725 for i in range(-5, 6)] + [-4.78, 4.78]
    for x in xs:
        for side in (-1, 1):
            y0 = 0.03
            if in_chimney(x, 0.0, -0.06):
                y0 = CH_Y - 0.03
            y1 = EAVE_Y - 0.03
            ya, yb = side * y0, side * y1
            poly = [(ya, zT(ya) + rb), (yb, zT(yb) + rb), (yb, zT(yb) + rt), (ya, zT(ya) + rt)]
            mb.prism(poly, x - 0.05, x + 0.05, "wood_beam", plane='yz', name="rafter", grain=0)
    zr1 = zT(0.06) + N_BOARD_BOT * VK + 0.005
    mb.box((-(ROOF_X - 0.045), -0.06, zr1 - 0.175), (CH_X0 + 0.02, 0.06, zr1), "wood_beam", bevel=0.008, name="ridge_beam")
    mb.box((CH_X1 - 0.02, -0.06, zr1 - 0.175), (ROOF_X - 0.045, 0.06, zr1), "wood_beam", bevel=0.008, name="ridge_beam")
    for side in (-1, 1):
        y0, y1 = sorted((side * (EAVE_Y - 0.035), side * (EAVE_Y - 0.005)))
        mb.box((-(ROOF_X - 0.038), y0, EAVE_Z - 0.30), (ROOF_X - 0.038, y1, EAVE_Z - 0.026), "wood_dark", bevel=0.005, name="fascia")
        for sx in (-1, 1):
            x0, x1 = sorted((sx * (ROOF_X - 0.04), sx * (ROOF_X + 0.005)))
            ya, yb = sorted((0.0, side * EAVE_Y))
            tp, bt2 = N_DECK_TOP * VK + 0.004, -0.31
            poly = [(ya, zT(ya) + bt2), (yb, zT(yb) + bt2), (yb, zT(yb) + tp), (ya, zT(ya) + tp)]
            mb.prism(poly, x0, x1, "wood_dark", plane='yz', name="barge_board", grain=0)
    for sx in (-1, 1):
        mb.box((sx * (ROOF_X + 0.002) - 0.02, -0.045, RIDGE_Z - 0.62), (sx * (ROOF_X + 0.002) + 0.02, 0.045, RIDGE_Z - 0.09), "wood_beam", bevel=0.008, name="finial")
        mb.lathe([(0, -0.07), (0.035, -0.045), (0.05, 0.0), (0.035, 0.04), (0, 0.06)], "wood_beam", n=8, M=T(sx * (ROOF_X + 0.002), 0, RIDGE_Z - 0.68), name="finial_knob")
    # tiles
    pitch_x = (2 * (ROOF_X + 0.03)) / 35
    hw = pitch_x / 2 - 0.003
    xmin = -(ROOF_X + 0.03)
    ntile = 0
    for side in (-1, 1):
        RF = roof_frame(side)
        for j in range(NROWS):
            s_low = -0.03 + j * TILE_E
            s_nom = s_low + TILE_L
            s_up = min(s_nom, SLOPE - 0.05)
            items = []
            if j % 2 == 0:
                for k in range(35):
                    items.append((xmin + (k + 0.5) * pitch_x, hw, False, False))
            else:
                items.append((xmin + pitch_x / 4 + 0.002, pitch_x / 4 - 0.005, True, False))
                for k in range(34):
                    items.append((xmin + (k + 1) * pitch_x, hw, False, False))
                items.append((-xmin - pitch_x / 4 - 0.002, pitch_x / 4 - 0.005, False, True))
            for (xc, h, cl, cr) in items:
                sl = s_low + rng.uniform(0.0, 0.006)
                V, F = tile_geo(xc, h, sl, s_up, s_nom, cut_left=cl, cut_right=cr)
                w0 = xform(RF, [(xc - h, s_low, 0), (xc + h, s_low, 0), (xc - h, s_up, 0), (xc + h, s_up, 0)])
                if all(in_chimney(p[0], p[1], 0.03) for p in w0):
                    continue
                mb.add(V, F, rng.choice(TILES), RF, None, name="roof_tile", grain=1)
                ntile += 1

    def cap_poly(sc=1.0):
        o = [(-0.17, zT(0.17) + 0.006), (-0.095, zT(0.095) + 0.03), (0.0, RIDGE_Z + 0.058), (0.095, zT(0.095) + 0.03), (0.17, zT(0.17) + 0.006)]
        i = [(0.17, zT(0.17) - 0.014), (0.0, RIDGE_Z - 0.014), (-0.17, zT(0.17) - 0.014)]
        c = (0.0, RIDGE_Z - 0.05)
        return [(c[0] + (p[0] - c[0]) * sc, c[1] + (p[1] - c[1]) * sc) for p in o + i]
    x = -(ROOF_X + 0.03)
    while x < ROOF_X + 0.03 - 0.05:
        x1 = min(x + 0.42, ROOF_X + 0.03)
        if not (x1 > CH_X0 - 0.22 and x < CH_X1 + 0.22):
            mb.prism(cap_poly(), x + 0.003, x1 - 0.003, rng.choice(TILES), plane='yz', name="ridge_cap", grain=2)
            mb.prism(cap_poly(1.13), x + 0.0005, x + 0.06, "roof_tile_b", plane='yz', name="ridge_cap_collar", grain=2)
        x = x1
    return ntile


# ----------------------------------------------------------------------------- chimney + fireplace
def build_chimney(mb, rng):
    x0, x1, hy = CH_X0, CH_X1, CH_Y
    st = 0.09
    z_start = 1.95
    mb.box((x0 + 0.02, -hy + 0.02, 1.40), (x1 + 0.04, hy - 0.02, CH_TOP - 0.05), "mortar", name="chimney_core")
    z = z_start
    c = 0
    ztop = CH_TOP - 0.1
    while z < ztop - 1e-6:
        h = min(rng.uniform(0.18, 0.24), ztop - z)
        if ztop - (z + h) < 0.12:
            h = ztop - z

        def run(axis, fixed, lo, hi, sign):
            n = 2 if (hi - lo) < 0.8 else rng.choice((2, 3))
            cuts = [lo] + sorted(lo + (hi - lo) * (k / n + rng.uniform(-0.08, 0.08)) for k in range(1, n)) + [hi]
            for a, b in zip(cuts[:-1], cuts[1:]):
                out = fixed + sign * rng.uniform(0.0, 0.012)
                inn = fixed - sign * st
                p0, p1 = sorted((out, inn))
                if axis == 'y':
                    mb.box((a + 0.006, p0, z + 0.006), (b - 0.006, p1, z + h - 0.006), rng.choice(STONES), bevel=0.014, name="chimney_stone")
                else:
                    mb.box((p0, a + 0.006, z + 0.006), (p1, b - 0.006, z + h - 0.006), rng.choice(STONES), bevel=0.014, name="chimney_stone")
        above_wall = z + h > zT(0) - 0.4
        if c % 2 == 0:
            run('y', -hy, x0, x1, -1); run('y', hy, x0, x1, 1)
            run('x', x0, -hy + st, hy - st, -1)
            if above_wall:
                run('x', x1, -hy + st, hy - st, 1)
        else:
            run('x', x0, -hy, hy, -1)
            if above_wall:
                run('x', x1, -hy, hy, 1)
                run('y', -hy, x0 + st, x1 - st, -1); run('y', hy, x0 + st, x1 - st, 1)
            else:
                run('y', -hy, x0 + st, x1, -1); run('y', hy, x0 + st, x1, 1)
        z += h; c += 1
    mb.box((x0 - 0.07, -hy - 0.07, ztop), (x1 + 0.07, hy + 0.07, CH_TOP), "stone_b", bevel=0.02, name="chimney_cap")
    cx = (x0 + x1) / 2
    ro, ri = 0.36, 0.25
    rz0, rz1 = CH_TOP - 0.004, CH_TOP + 0.14
    mb.box((cx - ro, -ro, rz0), (cx + ri, -ri, rz1), "stone_c", bevel=0.012, name="flue_rim")
    mb.box((cx + ri, -ro, rz0), (cx + ro, ri, rz1 - 0.002), "stone_a", bevel=0.012, name="flue_rim")
    mb.box((cx - ri, ri, rz0), (cx + ro, ro, rz1), "stone_c", bevel=0.012, name="flue_rim")
    mb.box((cx - ro, -ri, rz0), (cx - ri, ro, rz1 - 0.002), "stone_a", bevel=0.012, name="flue_rim")
    mb.box((cx - ri - 0.02, -ri - 0.02, CH_TOP - 0.01), (cx + ri + 0.02, ri + 0.02, CH_TOP + 0.012), "soot", name="flue_inset")
    for side in (-1, 1):
        RF = roof_frame(side)
        s_ch = (EAVE_Y - hy) / COS
        xa, xb = sorted((-x0 + 0.1, -x1 - 0.1)) if side > 0 else sorted((x0 - 0.1, x1 + 0.1))
        mb.box((xa, s_ch - 0.22, -0.012), (xb, s_ch + 0.03, 0.012), "lead", M=RF, name="flashing_apron")
        ya, yb = sorted((side * (hy - 0.006), side * (hy + 0.022)))
        mb.box((x0 - 0.03, ya, zT(hy) - 0.05), (x1 + 0.03, yb, zT(hy) + 0.16), "lead", bevel=0.003, name="flashing_upstand")
    for (xa, xb, xu0, xu1) in ((x0 - 0.2, x0 + 0.01, x0 - 0.024, x0 + 0.006), (x1 - 0.01, x1 + 0.2, x1 - 0.006, x1 + 0.024)):
        ye = hy + 0.1
        poly = [(-ye, zT(ye) + 0.014), (0, RIDGE_Z + 0.075), (ye, zT(ye) + 0.014), (ye, zT(ye) - 0.014), (0, RIDGE_Z - 0.014), (-ye, zT(ye) - 0.014)]
        mb.prism(poly, xa, xb, "lead", plane='yz', name="flashing_saddle")
        mb.box((xu0, -hy - 0.02, zT(hy) - 0.044), (xu1, hy + 0.02, RIDGE_Z + 0.13), "lead", bevel=0.003, name="flashing_upstand")
    # fireplace
    mb.box((3.02, -0.98, 0.02), (4.225, 0.98, 0.10), "stone_b", bevel=0.015, name="hearth_slab")
    for sy in (-1, 1):
        z = 0.10
        k = 0
        while z < 1.25 - 1e-6:
            h = min(0.23, 1.25 - z)
            ya, yb = sorted((sy * (0.50 + rng.uniform(0, 0.01)), sy * (0.86 + rng.uniform(0, 0.015))))
            mb.box((3.30 - rng.uniform(0, 0.015), ya, z + 0.004), (4.23, yb, z + h - 0.004), STONES[k % 3], bevel=0.016, name="fireplace_jamb")
            z += h; k += 1
    mb.box((3.28, -0.89, 1.25), (4.232, 0.89, 1.43), "stone_c", bevel=0.018, name="fireplace_lintel")
    mb.box((3.14, -0.97, 1.425), (3.36, 0.97, 1.485), "wood_beam", bevel=0.01, name="mantel_shelf")
    mb.prism([(-0.87, 1.43), (0.87, 1.43), (0.47, 1.99), (-0.47, 1.99)], 3.285, 4.236, "stone_a", plane='yz', name="fireplace_hood")
    mb.box((3.93, -0.52, 0.09), (4.238, 0.52, 1.26), "soot", name="firebox_back")
    mb.box((3.34, -0.514, 0.095), (3.95, 0.514, 0.108), "soot", name="firebox_floor")
    for sy in (-1, 1):
        mb.box((3.42, sy * 0.24 - 0.012, 0.10), (3.86, sy * 0.24 + 0.012, 0.19), "iron_dark", bevel=0.003, name="andiron")
        mb.box((3.414, sy * 0.24 - 0.016, 0.098), (3.45, sy * 0.24 + 0.016, 0.42), "iron_dark", bevel=0.004, name="andiron_post")
        mb.lathe([(0, -0.03), (0.024, -0.015), (0.03, 0), (0.02, 0.02), (0, 0.03)], "iron_dark", n=8, M=T(3.435, sy * 0.24, 0.44), name="andiron_knob")
    for (xa, za, rr, ang) in ((3.62, 0.235, 0.055, 4), (3.74, 0.24, 0.06, -5), (3.68, 0.335, 0.05, 9)):
        M = T(xa, -0.36, za) @ R('z', ang) @ R('x', -90)
        mb.cyl(rr, rr * 0.92, 0.72, {'side': "bark", 'default': "wood_endgrain"}, n=8, M=M, name="fire_log")
    mb.box((3.50, -0.2, 0.105), (3.86, 0.2, 0.13), "ember", bevel=0.01, name="embers")
    mb.rod((3.60, -0.53, 1.0), (3.60, 0.53, 1.0), 0.012, "iron_dark", n=6, name="pot_bar")
    mb.rod((3.60, 0.0, 1.0), (3.60, 0.0, 0.80), 0.008, "iron_dark", n=6, name="pot_hook")
    pot = [(0, 0.0), (0.09, 0.008), (0.135, 0.06), (0.15, 0.13), (0.135, 0.2), (0.12, 0.225), (0.13, 0.245), (0.112, 0.245), (0.105, 0.225),
           (0.12, 0.2), (0.134, 0.13), (0.12, 0.07), (0.08, 0.025), (0, 0.02)]
    mb.lathe(pot, "iron_dark", n=14, M=T(3.60, 0, 0.50), name="cook_pot")
    P = [(3.60, 0.122 * math.cos(a), 0.74 + 0.085 * math.sin(a)) for a in [math.pi * i / 10 for i in range(11)]]
    mb.tube(P, 0.006, "iron_dark", ns=5, closed=False, name="pot_handle")


# ----------------------------------------------------------------------------- door, porch, props
def build_door(mb, rng):
    """leaf hinged on the interior face of the left door post, swung 115 deg into the room."""
    MD = T(-DOOR_HW - 0.02, -HY + WT + 0.03, 0.0) @ R('z', 115)
    W_, H0, H1, TH = 1.18, 0.055, 2.215, 0.05
    npl = 5
    pw = (W_ - 0.02) / npl
    for k in range(npl):
        mb.box((0.02 + k * pw + 0.0015, 0.0, H0), (0.02 + (k + 1) * pw - 0.0015, TH - rng.uniform(0, 0.003), H1), "wood_plank" if k % 2 else "wood_old",
               bevel=0.004, M=MD, name="door_plank")
    Pm = np.array([[1, 0, 0, 0], [0, 0, -1, 0], [0, 1, 0, 0], [0, 0, 0, 1]], float)   # (x,y,z)->(x,-z,y)
    for zc in (0.32, 1.13, 1.94):
        mb.box((0.05, TH - 0.008, zc - 0.07), (W_ - 0.03, TH + 0.028, zc + 0.07), "wood_dark", bevel=0.005, M=MD, name="door_ledge")
    for (za, zb) in ((0.39, 1.06), (1.20, 1.87)):
        poly = brace_poly(0.08, za, W_ - 0.06, zb, bw=0.11, ext=0.0)
        V, F, K = prism_geo(poly, -(TH + 0.024), -(TH - 0.005))
        mb.add(V, F, "wood_dark", MD @ Pm, K, name="door_brace")
    for zc in (0.45, 1.85):
        mb.box((-0.012, -0.010, zc - 0.028), (0.62, 0.004, zc + 0.028), "iron_dark", bevel=0.003, M=MD, name="door_hinge")
        V, F, K = prism_geo([(0.615, zc - 0.028), (0.70, zc), (0.615, zc + 0.028)], -0.003, 0.009)
        mb.add(V, F, "iron_dark", MD @ Pm, K, name="door_hinge_tip")
        for k in range(4):
            mb.cyl(0.009, 0.006, 0.008, "steel", n=6, M=MD @ T(0.08 + k * 0.16, -0.008, zc) @ R('x', 90), name="hinge_stud", smooth=False)
        mb.cyl(0.014, 0.014, 0.10, "iron_dark", n=8, M=MD @ T(-0.004, -0.004, zc - 0.05), name="door_pintle")
        mb.box((-DOOR_HW - 0.07, -HY + WT - 0.006, zc - 0.04), (-DOOR_HW - 0.008, -HY + WT + 0.024, zc + 0.04), "iron_dark", bevel=0.003, name="door_hinge_bracket")
    mb.box((W_ - 0.17, -0.008, 1.0), (W_ - 0.07, 0.003, 1.16), "iron_dark", bevel=0.003, M=MD, name="door_handle_plate")
    V, F = ring_geo([(0.038, -0.006), (0.05, -0.006), (0.05, 0.006), (0.038, 0.006)], 16)
    mb.add(V, F, "iron_dark", MD @ T(W_ - 0.12, -0.016, 1.06) @ R('x', 90), smooth=True, name="door_ring")
    mb.box((W_ - 0.128, -0.026, 1.095), (W_ - 0.112, -0.004, 1.12), "iron_dark", M=MD, name="door_ring_eye")
    mb.box((W_ - 0.32, TH - 0.004, 1.072), (W_ - 0.01, TH + 0.014, 1.108), "iron_dark", bevel=0.003, M=MD, name="door_latch")
    for k in range(5):
        for zc in (0.12, 2.12):
            mb.cyl(0.009, 0.006, 0.008, "steel", n=6, M=MD @ T(0.02 + (k + 0.5) * pw, -0.006, zc) @ R('x', 90), name="door_stud", smooth=False)
    # stone sill with a sloped lip: no step between ground and floor
    mb.prism([(-HY - 0.28, 0.0), (-HY + WT, 0.0), (-HY + WT, FLOOR_Z), (-HY, FLOOR_Z)], -DOOR_HW, DOOR_HW, "stone_b", plane='yz', name="door_sill")
    return MD, (W_, TH, H0, H1)


def build_porch(mb, rng):
    PF = porch_frame()
    SP = P_DEPTH / P_COS
    t, L, rows = 0.016, 0.40, 5
    e = (SP - L + 0.01) / (rows - 1)
    dlt = t * L / e
    n_top = -(dlt + t)
    n_bot = n_top - 0.035
    pk = 1 / P_COS

    def zpy(y):
        return zP(-HY - y)
    ya, yb = -HY + 0.035, -HY - P_DEPTH + 0.01
    mb.prism([(ya, zpy(ya) + n_top * pk), (yb, zpy(yb) + n_top * pk), (yb, zpy(yb) + n_bot * pk), (ya, zpy(ya) + n_bot * pk)],
             -P_HX, P_HX, "wood_dark", plane='yz', name="porch_deck")
    mb.box((-1.45, -HY - 0.085, 2.37), (1.45, -HY + 0.005, 2.515), "wood_beam", bevel=0.008, name="porch_ledger")
    yf0, yf1 = -HY - 1.39, -HY - 1.25
    mb.box((-1.47, yf0, 2.115), (1.47, yf1, 2.25), "wood_beam", bevel=0.008, name="porch_beam")
    for sx in (-1, 1):
        xc = sx * 1.3
        mb.box((xc - 0.13, yf0 - 0.06, 0.0), (xc + 0.13, yf1 + 0.06, 0.16), "stone_b", bevel=0.02, name="porch_plinth")
        mb.box((xc - 0.07, yf0, 0.155), (xc + 0.07, yf1, 2.13), "wood_beam", bevel=0.012, name="porch_post")
        Ma, Lb = aim((xc - sx * 0.02, (yf0 + yf1) / 2, 1.68), (xc - sx * 0.47, (yf0 + yf1) / 2, 2.19))
        mb.box((-0.035, -0.035, 0), (0.035, 0.035, Lb), "wood_beam", bevel=0.006, M=Ma, name="porch_knee_brace")
        mb.cyl(0.012, 0.01, 0.016, "wood_light", n=6, M=T(xc, yf0 + 0.006, 1.72) @ R('x', 90), name="peg", smooth=False)
    for xr in (-1.3, -0.45, 0.45, 1.3):
        y0, y1 = -HY + 0.0, -HY - P_DEPTH + 0.03
        top, bot = (n_bot + 0.005) * pk, (n_bot - 0.09) * pk
        mb.prism([(y0, zpy(y0) + top), (y1, zpy(y1) + top), (y1, zpy(y1) + bot), (y0, zpy(y0) + bot)], xr - 0.04, xr + 0.04, "wood_beam", plane='yz', name="porch_rafter", grain=0)
    yq = -HY - P_DEPTH
    mb.box((-P_HX + 0.015, yq + 0.004, zP(P_DEPTH) - 0.19), (P_HX - 0.015, yq + 0.028, zP(P_DEPTH) - 0.022), "wood_dark", bevel=0.004, name="porch_fascia")
    for sx in (-1, 1):
        x0, x1 = sorted((sx * (P_HX - 0.02), sx * (P_HX + 0.01)))
        y0 = -HY + 0.0
        mb.prism([(y0, zpy(y0) + n_top * pk + 0.004), (yq, zpy(yq) + n_top * pk + 0.004), (yq, zpy(yq) - 0.2), (y0, zpy(y0) - 0.2)], x0, x1, "wood_dark", plane='yz', name="porch_barge", grain=0)
    for j in range(rows):
        s_low = -0.02 + j * e
        s_nom = s_low + L
        s_up = min(s_nom, SP - 0.005)
        x = -(P_HX + 0.02) + (0.0 if j % 2 == 0 else -0.09)
        while x < P_HX + 0.02 - 0.01:
            w = rng.uniform(0.15, 0.24)
            x1 = min(x + w, P_HX + 0.02)
            if P_HX + 0.02 - x1 < 0.08:
                x1 = P_HX + 0.02
            xa = max(x, -(P_HX + 0.02))
            sl = s_low + rng.uniform(0, 0.012)
            pts = [(xa + 0.003, sl), (x1 - 0.003, sl), (x1 - 0.003, s_up), (xa + 0.003, s_up)]

            def nb(s):
                return n_top + dlt * (s_nom - s) / L
            V = [(px, ps, nb(ps)) for px, ps in pts] + [(px, ps, nb(ps) + t) for px, ps in pts]
            F = [(3, 2, 1, 0), (4, 5, 6, 7)] + [(i, (i + 1) % 4, 4 + (i + 1) % 4, 4 + i) for i in range(4)]
            mb.add(np.array(V, float), F, rng.choice(("wood_old", "wood_old", "wood_plank")), PF, None, name="porch_shingle", grain=1)
            x = x1
    mb.box((-P_HX, -HY - 0.06, P_Z0 - 0.035), (P_HX, -HY + 0.005, P_Z0 + 0.075), "lead", bevel=0.004, name="porch_flashing")
    return PF, SP


def build_lantern(mb):
    """wrought-iron bracket on the right door post, lantern hanging beside the doorway (outside)."""
    x, y0 = 0.69, -HY
    mb.box((x - 0.035, y0 - 0.012, 1.80), (x + 0.035, y0 + 0.004, 2.08), "iron_dark", bevel=0.003, name="lantern_wallplate")
    for zc in (1.84, 2.04):
        mb.cyl(0.008, 0.006, 0.008, "steel", n=6, M=T(x, y0 - 0.010, zc) @ R('x', 90), name="lantern_nail", smooth=False)
    tip = (x, y0 - 0.36, 2.03)
    mb.rod((x, y0 - 0.004, 2.03), tip, 0.011, "iron_dark", n=6, name="lantern_arm")
    mb.rod((x, y0 - 0.004, 1.84), (x, y0 - 0.26, 2.025), 0.008, "iron_dark", n=6, name="lantern_stay")
    cy = y0 - 0.33
    V, F = ring_geo([(0.014, -0.004), (0.024, -0.004), (0.024, 0.004), (0.014, 0.004)], 10)
    mb.add(V, F, "iron_dark", T(x, cy, 2.008) @ R('y', 90), smooth=True, name="lantern_ring")
    mb.rod((x, cy, 1.992), (x, cy, 1.955), 0.006, "iron_dark", n=5, name="lantern_hanger")
    zt = 1.96
    mb.lathe([(0.0, -0.09), (0.085, -0.075), (0.06, -0.035), (0.02, -0.005), (0, 0.0)], "iron_dark", n=4, M=T(x, cy, zt) @ R('z', 45), name="lantern_roof", smooth=False)
    mb.box((x - 0.058, cy - 0.058, zt - 0.32), (x + 0.058, cy + 0.058, zt - 0.296), "iron_dark", bevel=0.004, name="lantern_base")
    for sx in (-1, 1):
        for sy in (-1, 1):
            mb.box((x + sx * 0.05 - 0.006, cy + sy * 0.05 - 0.006, zt - 0.30), (x + sx * 0.05 + 0.006, cy + sy * 0.05 + 0.006, zt - 0.078), "iron_dark", name="lantern_bar")
    mb.box((x - 0.046, cy - 0.046, zt - 0.298), (x + 0.046, cy + 0.046, zt - 0.082), "glass", name="lantern_glass")
    mb.cyl(0.018, 0.016, 0.09, "wax", n=8, M=T(x, cy, zt - 0.297), name="lantern_candle")
    mb.lathe([(0, 0), (0.011, 0.012), (0.008, 0.03), (0, 0.05)], "lantern_glow", n=6, M=T(x, cy, zt - 0.207), name="lantern_flame")


def build_barrel(mb, cx, cy, rng, name="barrel"):
    prof = [(0, 0.0), (0.245, 0.0), (0.275, 0.12), (0.30, 0.30), (0.31, 0.45), (0.30, 0.60), (0.275, 0.78), (0.245, 0.90),
            (0.222, 0.90), (0.222, 0.865), (0, 0.865)]
    mb.lathe(prof, "wood_plank", n=18, M=T(cx, cy, 0), name=name, smooth=False, grain=2)
    for z, r in ((0.10, 0.272), (0.31, 0.302), (0.59, 0.302), (0.80, 0.272)):
        mb.ring([(r - 0.006, z - 0.022), (r + 0.007, z - 0.022), (r + 0.007, z + 0.022), (r - 0.006, z + 0.022)], "iron_dark", n=18,
                M=T(cx, cy, 0), name=name + "_hoop", smooth=False)
    mb.cyl(0.03, 0.03, 0.02, "wood_dark", n=8, M=T(cx + 0.1, cy, 0.86), name=name + "_bung")


def build_woodpile(mb, rng):
    """log store against the back wall (+Y), chopping block and axe."""
    x0, x1 = 1.15, 3.05
    ya, yb = HY + 0.09, HY + 0.66
    for xe in (x0, x1):
        for yy in (ya + 0.03, yb - 0.03):
            mb.box((xe - 0.04, yy - 0.04, 0.0), (xe + 0.04, yy + 0.04, 1.18), "wood_old", bevel=0.008, name="woodpile_post")
        mb.box((xe - 0.035, ya + 0.03, 1.04), (xe + 0.035, yb - 0.03, 1.12), "wood_old", bevel=0.006, name="woodpile_tie")
    for yy in (ya + 0.14, yb - 0.14):
        mb.box((x0 - 0.02, yy - 0.04, 0.0), (x1 + 0.02, yy + 0.04, 0.07), "wood_old", bevel=0.008, name="woodpile_rail")
    r = 0.085
    row = 0
    z = 0.07 + r - 0.004
    while z + r < 1.02:
        x = x0 + 0.045 + r + (r if row % 2 else 0.0)
        while x + r < x1 - 0.04:
            rr = r * rng.uniform(0.95, 1.0)
            ln = rng.uniform(0.50, 0.57)
            M = T(x, ya + rng.uniform(0.0, 0.03), z - (r - rr)) @ R('z', rng.uniform(-2, 2)) @ R('x', -90) @ R('z', rng.uniform(0, 360))
            mb.cyl(rr, rr * rng.uniform(0.9, 1.0), ln, {'side': "bark", 'default': "wood_endgrain"}, n=8, M=M, name="woodpile_log")
            x += 2 * r + 0.004
        z += r * 1.70
        row += 1
    bx, by = 0.35, HY + 0.62
    mb.cyl(0.26, 0.24, 0.48, {'side': "bark", 'default': "wood_endgrain"}, n=14, M=T(bx, by, 0), name="chopping_block")
    Ma, L = aim((bx + 0.02, by - 0.02, 0.44), (bx + 0.30, by + 0.16, 1.06))
    mb.box((-0.016, -0.011, 0.0), (0.016, 0.011, L), "wood_light", bevel=0.004, M=Ma, name="axe_handle")
    # axe head at the lower end of the handle, blade sunk into the block
    mb.box((-0.03, -0.014, -0.02), (0.03, 0.014, 0.10), "steel_worn", bevel=0.005, M=Ma, name="axe_head")
    mb.prism([(-0.03, 0.0), (-0.03, 0.09), (-0.13, 0.12), (-0.13, -0.03)], -0.012, 0.012, "steel_worn", plane='xz', M=Ma @ R('x', 90) @ T(0, 0, 0) if False else Ma @ np.array([[1, 0, 0, 0], [0, 0, 1, 0], [0, -1, 0, 0], [0, 0, 0, 1]], float), name="axe_blade")
    return (x0, x1, ya, yb), (bx, by)


def build_interior(mb, rng):
    cols = []
    mb.box((-HX + WT - 0.038, -HY + WT - 0.038, 0.0), (HX - WT + 0.038, HY - WT + 0.038, 0.03), "soot", name="subfloor")
    y = -HY + WT
    while y < HY - WT - 1e-6:
        y1 = min(y + 0.2, HY - WT)
        cuts = [-HX + WT] + sorted(rng.uniform(-3.3, 3.3) for _ in range(rng.choice((1, 2, 2, 3)))) + [HX - WT]
        for a, b in zip(cuts[:-1], cuts[1:]):
            if b - a < 0.02:
                continue
            mb.box((a + 0.002, y + 0.002, 0.012), (b - 0.002, y1 - 0.002, FLOOR_Z), rng.choice(("wood_plank", "wood_plank", "wood_light", "wood_old")),
                   bevel=0.003, name="floorboard")
        y = y1
    zr1 = zT(0.06) + N_BOARD_BOT * VK + 0.005
    for i, x in enumerate((-2.9, -1.45, 0.0, 1.45, 2.9)):
        mb.box((x - 0.09, -(HY - WT + 0.10), 2.84), (x + 0.09, HY - WT + 0.10, 3.02), "wood_beam", bevel=0.012, name="tie_beam")
        cols.append(("tie_beam_%d" % i, (x - 0.09, -(HY - WT), 2.84), (x + 0.09, HY - WT, 3.02), None))
        mb.box((x - 0.065, -0.065, 3.01), (x + 0.065, 0.065, zr1 - 0.165), "wood_beam", bevel=0.01, name="king_post")
        for sy in (-1, 1):
            ye = 1.62
            ze = zT(ye) + N_RAFT_BOT * VK + 0.03
            Ma, L = aim((x, sy * 0.04, 3.22), (x, sy * ye, ze))
            mb.box((-0.04, -0.045, 0), (0.04, 0.045, L), "wood_beam", bevel=0.007, M=Ma, name="truss_strut")
            mb.cyl(0.013, 0.011, 0.02, "wood_light", n=6, M=T(x + 0.082, sy * 2.6, 2.93) @ R('y', 90), name="peg", smooth=False)
    tx0, tx1, ty0, ty1 = -3.0, -1.4, 0.55, 1.40
    npl = 4
    pw = (ty1 - ty0) / npl
    for i in range(npl):
        mb.box((tx0, ty0 + i * pw + 0.002, 0.735), (tx1, ty0 + (i + 1) * pw - 0.002, 0.78), "wood_plank" if i % 2 else "wood_light", bevel=0.005, name="table_top")
    for xx in (tx0 + 0.16, tx1 - 0.16):
        mb.box((xx - 0.035, ty0 + 0.05, 0.69), (xx + 0.035, ty1 - 0.05, 0.74), "wood_dark", bevel=0.005, name="table_cleat")
        for yy in (ty0 + 0.12, ty1 - 0.12):
            mb.box((xx - 0.04, yy - 0.04, FLOOR_Z - 0.004), (xx + 0.04, yy + 0.04, 0.695), "wood_dark", bevel=0.008, name="table_leg")
        mb.box((xx - 0.025, ty0 + 0.15, 0.22), (xx + 0.025, ty1 - 0.15, 0.29), "wood_dark", bevel=0.005, name="table_foot_rail")
    mb.box((tx0 + 0.18, (ty0 + ty1) / 2 - 0.03, 0.225), (tx1 - 0.18, (ty0 + ty1) / 2 + 0.03, 0.285), "wood_dark", bevel=0.005, name="table_stretcher")
    cols.append(("table", (tx0, ty0, FLOOR_Z), (tx1, ty1, 0.78), None))
    for bi, by in enumerate((ty0 - 0.42, ty1 + 0.14)):
        mb.box((tx0 + 0.05, by, 0.42), (tx1 - 0.05, by + 0.28, 0.46), "wood_plank", bevel=0.006, name="bench_seat")
        for xx in (tx0 + 0.25, tx1 - 0.25):
            mb.box((xx - 0.025, by + 0.03, FLOOR_Z - 0.004), (xx + 0.025, by + 0.25, 0.425), "wood_dark", bevel=0.006, name="bench_leg")
        mb.box((tx0 + 0.26, by + 0.115, 0.2), (tx1 - 0.26, by + 0.165, 0.27), "wood_dark", bevel=0.005, name="bench_stretcher")
        cols.append(("bench_%d" % bi, (tx0 + 0.05, by, FLOOR_Z), (tx1 - 0.05, by + 0.28, 0.46), None))
    mb.lathe([(0, 0.0), (0.07, 0.0), (0.12, 0.018), (0.12, 0.024), (0.07, 0.012), (0, 0.01)], "ceramic", n=14, M=T(-2.55, 0.85, 0.779), name="plate")
    mug = [(0, 0), (0.04, 0.0), (0.043, 0.09), (0.036, 0.09), (0.034, 0.012), (0, 0.01)]
    mb.lathe(mug, "wood_light", n=10, M=T(-2.3, 0.78, 0.779), name="mug")
    mb.tube([(-2.262, 0.78, 0.80), (-2.232, 0.78, 0.808), (-2.222, 0.78, 0.825), (-2.232, 0.78, 0.845), (-2.262, 0.78, 0.855)], 0.006, "wood_light", ns=5, closed=False, name="mug_handle")
    jug = [(0, 0), (0.06, 0.0), (0.085, 0.06), (0.08, 0.14), (0.045, 0.21), (0.05, 0.25), (0.038, 0.25), (0.035, 0.21), (0.068, 0.14), (0.07, 0.06), (0.05, 0.015), (0, 0.012)]
    mb.lathe(jug, "ceramic", n=12, M=T(-1.85, 1.1, 0.779), name="jug")
    mb.tube([(-1.79, 1.1, 0.90), (-1.74, 1.1, 0.93), (-1.735, 1.1, 0.97), (-1.765, 1.1, 1.0), (-1.808, 1.1, 1.0)], 0.008, "ceramic", ns=5, closed=False, name="jug_handle")
    mb.lathe([(0, 0), (0.05, 0.0), (0.05, 0.008), (0.014, 0.014), (0.014, 0.03), (0, 0.03)], "brass", n=10, M=T(-2.2, 1.12, 0.779), name="candle_holder")
    mb.cyl(0.012, 0.011, 0.11, "wax", n=8, M=T(-2.2, 1.12, 0.805), name="candle")
    mb.lathe([(0, 0), (0.008, 0.01), (0.006, 0.022), (0, 0.036)], "lantern_glow", n=6, M=T(-2.2, 1.12, 0.913), name="candle_flame")
    mb.lathe([(0, 0), (0.06, 0.004), (0.085, 0.03), (0.07, 0.06), (0, 0.075)], "wood_endgrain", n=10, M=T(-2.72, 1.15, 0.778) @ S(1.5, 1.0, 1.0), name="bread")
    sx0, sx1, sy = 0.2, 1.25, HY - WT
    mb.box((sx0, sy - 0.24, 1.50), (sx1, sy + 0.037, 1.535), "wood_plank", bevel=0.005, name="shelf")
    for xx in (sx0 + 0.1, sx1 - 0.1):
        mb.prism([(sy - 0.22, 1.505), (sy + 0.035, 1.505), (sy + 0.035, 1.30), (sy + 0.02, 1.30)], xx - 0.015, xx + 0.015, "wood_dark", plane='yz', name="shelf_bracket")
    for i, (xx, sc) in enumerate(((0.38, 1.0), (0.62, 0.8), (0.86, 1.15), (1.08, 0.9))):
        jar = [(0, 0), (0.05, 0.0), (0.07, 0.05), (0.065, 0.11), (0.04, 0.14), (0.045, 0.155), (0, 0.155)]
        mb.lathe(jar, "ceramic" if i % 2 == 0 else "stone_c", n=10, M=T(xx, sy - 0.12, 1.534) @ S(sc, sc, sc), name="jar")
    cx0, cx1, cy0, cy1 = -4.12, -3.55, -2.6, -1.6
    mb.box((cx0, cy0, FLOOR_Z - 0.004), (cx1, cy1, 0.40), "wood_dark", bevel=0.01, name="chest_body")
    mb.prism([(cx0 - 0.01, 0.40), (cx1 + 0.01, 0.40), (cx1 + 0.01, 0.46), (cx1 - 0.10, 0.535), (cx0 + 0.10, 0.535), (cx0 - 0.01, 0.46)], cy0 - 0.01, cy1 + 0.01, "wood_plank", plane='xz', name="chest_lid")
    for yy in (cy0 + 0.14, cy1 - 0.14):
        mb.box((cx0 - 0.006, yy - 0.025, FLOOR_Z + 0.02), (cx1 + 0.008, yy + 0.025, 0.395), "iron_dark", bevel=0.002, name="chest_band")
        mb.prism([(cx0 - 0.016, 0.405), (cx1 + 0.016, 0.405), (cx1 + 0.016, 0.463), (cx1 - 0.098, 0.542), (cx0 + 0.098, 0.542), (cx0 - 0.016, 0.463)], yy - 0.024, yy + 0.024, "iron_dark", plane='xz', name="chest_band")
    mb.box((cx1 + 0.002, (cy0 + cy1) / 2 - 0.04, 0.30), (cx1 + 0.016, (cy0 + cy1) / 2 + 0.04, 0.43), "brass", bevel=0.003, name="chest_lock")
    cols.append(("chest", (cx0, cy0, FLOOR_Z), (cx1, cy1, 0.535), None))
    stx, sty = 2.55, -0.95
    mb.cyl(0.17, 0.17, 0.04, "wood_plank", n=12, M=T(stx, sty, 0.40), name="stool_seat")
    for k in range(3):
        a = 2 * math.pi * k / 3 + 0.3
        mb.rod((stx + 0.17 * math.cos(a), sty + 0.17 * math.sin(a), FLOOR_Z - 0.004), (stx + 0.09 * math.cos(a), sty + 0.09 * math.sin(a), 0.415), 0.02, "wood_dark", n=6, name="stool_leg")
    return cols


# ----------------------------------------------------------------------------- assemble
def build_house():
    mb = MB("house", seed=11)
    rng = mb.rng
    windows = []
    for sx in (-1, 1):
        for sy in (-1, 1):
            x0, x1 = sorted((sx * (HX - WT), sx * HX)); y0, y1 = sorted((sy * (HY - WT), sy * HY))
            mb.box((x0, y0, 0.495), (x1, y1, 2.97), "wood_beam", bevel=0.012, name="corner_post")
            for c in range(2):
                p = 0.06 + rng.uniform(0, 0.02)
                qx0, qx1 = sorted((sx * (HX - WT - 0.03), sx * (HX + p))); qy0, qy1 = sorted((sy * (HY - WT - 0.03), sy * (HY + p)))
                mb.box((qx0, qy0, c * 0.25 + (0.0 if c == 0 else 0.006)), (qx1, qy1, (c + 1) * 0.25 - (0.006 if c == 0 else 0.0)), STONES[(c + (sx > 0) + (sy > 0)) % 3], bevel=0.018, name="quoin")
    d = HY - WT / 2
    Wf = build_wall(mb, '-y', d, HX - WT,
                    [(-3.28, .16), (-2.22, .16), (-0.69, .18, 1), (0.69, .18, 1), (2.22, .16), (3.28, .16)],
                    ['plain:/', 'window', 'plain:x', 'door', 'plain:x', 'window', 'plain:\\'], rng, windows)
    Wb = build_wall(mb, '+y', d, HX - WT,
                    [(-2.80, .16), (-1.40, .16), (0.0, .16), (1.27, .16), (2.33, .16), (3.30, .16)],
                    ['plain:/', 'plain', 'plain:x', 'plain', 'window', 'plain', 'plain:\\'], rng, windows)
    d = HX - WT / 2
    Wl = build_wall(mb, '-x', d, HY - WT, [(-1.90, .16), (-0.53, .16), (0.53, .16), (1.90, .16)],
                    ['plain:/', 'plain', 'window', 'plain', 'plain:\\'], rng, windows)
    Wr = build_wall(mb, '+x', d, HY - WT, [(-2.0, .16), (-0.8, .16), (0.8, .16), (2.0, .16)],
                    ['plain:/', 'plain', 'plain', 'plain', 'plain:\\'], rng, windows)
    for (W, a, b, v0, v1) in windows:
        build_window(mb, W, a, b, v0, v1, rng)
    emb = N_DECK_BOT * VK + 0.012
    for face, W in (('-y', Wf), ('+y', Wb)):
        mb.box((-HX + 0.005, 2.95, -D_RAIL), (HX - 0.005, 3.13, D_RAIL), "wood_beam", bevel=0.01, M=W, name="wall_plate")
        yc = HY - WT / 2
        pts = [(-D_PLASTER, 3.11), (D_PLASTER, 3.11), (D_PLASTER, zT(yc + D_PLASTER) + emb - 0.004), (-D_PLASTER, zT(yc - D_PLASTER) + emb - 0.004)]
        Pm = np.array([[0, 0, 1, 0], [0, 1, 0, 0], [1, 0, 0, 0], [0, 0, 0, 1]], float)   # (w,v,u)->(u,v,w), det -1: MB.add flips faces
        V, F, K = prism_geo(pts, -(HX - WT + 0.03), HX - WT + 0.03)
        mb.add(V, F, "plaster", W @ Pm, K, name="eave_blocking")
    for face, W in (('-x', Wl), ('+x', Wr)):
        mb.box((-(HY - WT) - 0.01, 2.955, -D_RAIL), (HY - WT + 0.01, 3.125, D_RAIL), "wood_beam", bevel=0.01, M=W, name="gable_tie")
        ue = HY - 0.03
        mb.prism([(-ue, 3.105), (ue, 3.105), (ue, zT(ue) + emb - 0.015), (0, RIDGE_Z + emb - 0.015), (-ue, zT(ue) + emb - 0.015)], -D_PLASTER, D_PLASTER, "plaster", M=W, name="gable_plaster")
        for s in (-1, 1):
            ua, ub = sorted((0.0, s * (HY - 0.01)))
            mb.prism([(ua, zT(ua) + emb - 0.2), (ub, zT(ub) + emb - 0.2), (ub, zT(ub) + emb), (ua, zT(ua) + emb)], -D_GRAFT, D_GRAFT, "wood_beam", M=W, name="gable_rafter", grain=0)
            mb.box((s * 1.55 - 0.07, 3.10, -D_POST), (s * 1.55 + 0.07, 4.27, D_POST), "wood_beam", bevel=0.008, M=W, name="queen_post")
            mb.prism(brace_poly(s * 0.07, 3.16, s * 1.47, 4.2, bw=0.10, ext=0.04), -D_BRACE, D_BRACE, "wood_beam", M=W, name="gable_brace")
            peg(mb, W, s * 1.55, 4.32, 1); peg(mb, W, s * 1.55, 4.32, -1)
        mb.box((-0.08, 3.10, -D_POST), (0.08, RIDGE_Z + emb - 0.16, D_POST), "wood_beam", bevel=0.008, M=W, name="gable_king_post")
        mb.box((-1.68, 4.25, -D_COLLAR), (1.68, 4.39, D_COLLAR), "wood_beam", bevel=0.008, M=W, name="gable_collar")
        peg(mb, W, 0, 4.32, 1); peg(mb, W, 0, 4.32, -1)
    ntile = build_roof(mb, rng)
    build_chimney(mb, rng)
    MD, door_dims = build_door(mb, rng)
    PF, SP = build_porch(mb, rng)
    build_lantern(mb)
    build_barrel(mb, -4.02, -HY - 0.42, rng)
    wp, stump = build_woodpile(mb, rng)
    furn = build_interior(mb, rng)
    print(f"roof tiles: {ntile}")

    cols = []
    cols.append(col_box("col_floor", (-HX, -HY, -0.2), (HX, HY, FLOOR_Z)))
    cols.append(col_hull("col_door_ramp", [(sx * DOOR_HW, yy, zz) for sx in (-1, 1) for (yy, zz) in ((-HY - 0.28, 0.0), (-HY, FLOOR_Z), (-HY, -0.2), (-HY - 0.28, -0.2))]))
    WH = 3.2
    cols.append(col_box("col_wall_front_left", (-HX, -HY, 0), (-DOOR_HW, -HY + WT, WH)))
    cols.append(col_box("col_wall_front_right", (DOOR_HW, -HY, 0), (HX, -HY + WT, WH)))
    cols.append(col_box("col_wall_front_lintel", (-DOOR_HW, -HY, DOOR_H), (DOOR_HW, -HY + WT, WH)))
    cols.append(col_box("col_wall_back", (-HX, HY - WT, 0), (HX, HY, WH)))
    cols.append(col_box("col_wall_left", (-HX, -HY, 0), (-HX + WT, HY, WH)))
    cols.append(col_box("col_wall_right", (HX - WT, -HY, 0), (HX, HY, WH)))
    for nm, sx in (("left", -1), ("right", 1)):
        xa, xb = sorted((sx * (HX - WT), sx * HX))
        cols.append(col_hull(f"col_gable_{nm}", [(x, y, z) for x in (xa, xb) for (y, z) in ((-HY, 3.0), (HY, 3.0), (HY, 3.15), (-HY, 3.15), (0, RIDGE_Z - 0.05))]))
    for nm, side in (("south", -1), ("north", 1)):
        cols.append(col_box(f"col_roof_{nm}", (-(ROOF_X + 0.03), -0.03, -0.24), (ROOF_X + 0.03, SLOPE, 0.0), M=roof_frame(side)))
    cols.append(col_hull("col_ridge", [(x, y, z) for x in (-(ROOF_X + 0.03), ROOF_X + 0.03) for (y, z) in ((-0.19, zT(0.19)), (0.19, zT(0.19)), (0, RIDGE_Z + 0.058), (0, RIDGE_Z - 0.1))]))
    cols.append(col_box("col_chimney", (CH_X0, -CH_Y, 0), (CH_X1, CH_Y, CH_TOP + 0.14)))
    cols.append(col_box("col_fireplace", (3.14, -0.98, 0), (HX - WT, 0.98, 1.485)))
    cols.append(col_hull("col_fireplace_hood", [(x, y, z) for x in (3.285, HX - WT) for (y, z) in ((-0.87, 1.43), (0.87, 1.43), (0.47, 1.99), (-0.47, 1.99))]))
    cols.append(col_box("col_porch_roof", (-(P_HX + 0.02), -0.02, -0.14), (P_HX + 0.02, SP, 0.0), M=PF))
    for nm, sx in (("left", -1), ("right", 1)):
        cols.append(col_box(f"col_porch_post_{nm}", (sx * 1.3 - 0.07, -HY - 1.39, 0), (sx * 1.3 + 0.07, -HY - 1.25, 2.2)))
    W_, TH, H0, H1 = door_dims
    cols.append(col_box("col_door_leaf", (0.0, 0.0, FLOOR_Z), (W_, TH, H1), M=MD))
    for (nm, lo, hi, M) in furn:
        cols.append(col_box("col_" + nm, lo, hi, M))
    x0, x1, ya, yb = wp
    cols.append(col_box("col_woodpile", (x0 - 0.04, HY, 0), (x1 + 0.04, yb + 0.02, 1.12)))
    cols.append(col_hull("col_chopping_block", [(stump[0] + 0.26 * math.cos(a), stump[1] + 0.26 * math.sin(a), z) for a in [math.pi * k / 4 for k in range(8)] for z in (0, 0.48)]))
    cols.append(col_hull("col_barrel", [(-4.02 + 0.31 * math.cos(a), -HY - 0.42 + 0.31 * math.sin(a), z) for a in [math.pi * k / 4 for k in range(8)] for z in (0, 0.9)]))
    return mb, cols


def roof_poke_check(mb):
    """no part may rise above the underside of the tiles (except chimney / flashing / roof covering)."""
    V = mb.verts()
    allowed = ("roof_tile", "ridge_cap", "chimney", "flue", "flashing", "barge", "finial", "fascia", "roof_deck", "porch")
    bad = []
    for (name, v0, v1, f0, f1) in mb.parts:
        if name.startswith(allowed):
            continue
        P = V[v0:v1]
        lim = np.array([zT(y) for y in P[:, 1]]) + N_DECK_TOP * VK - 0.002
        over = (np.abs(P[:, 1]) <= EAVE_Y) & (P[:, 2] > lim)
        if over.any():
            bad.append((name, "above deck top by %.3f" % float((P[:, 2] - lim)[over].max())))
    print(f"[roof poke] {len(bad)} parts above the roof deck")
    for b in bad[:20]:
        print("   POKE", b)
    return bad


if __name__ == "__main__":
    bpy.ops.wm.read_factory_settings(use_empty=True)
    setup_materials()
    mb, cols = build_house()
    check_all(mb, skip_ground_down=True)
    roof_poke_check(mb)
    coll = new_collection("house")
    ob = mb.to_object("house", coll)
    for c in cols:
        for uc in list(c.users_collection):
            uc.objects.unlink(c)
        coll.objects.link(c)
    export_glb("house", [ob] + cols)
    bpy.ops.wm.save_as_mainfile(filepath=f"{BL}/house.blend")
    print("EXPORTED house", mb.tri_count(), "tris")
    if "norender" not in sys.argv:
        import env_house_render
        env_house_render.render_all(ob, cols, [a for a in sys.argv[1:]])
