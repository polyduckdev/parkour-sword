"""Greybox parkour pieces: floor tile, walls, blocks, wall-run wall, pillar, ramp, beam.
Run standalone (python3 env_walls.py [names...]) or through env_build.py."""
import bpy, sys, math
sys.path.insert(0, "/home/claude/game/blender")
import numpy as np
from env_common import *

PT = 0.03      # panel thickness
GAP = 0.018    # seam width
COLW = 0.09    # corner column size
BEV = 0.008

FACES = {
    '-y': ((1, 0, 0), (0, -1, 0)),
    '+y': ((-1, 0, 0), (0, 1, 0)),
    '+x': ((0, 1, 0), (1, 0, 0)),
    '-x': ((0, -1, 0), (-1, 0, 0)),
}


def face_frame(face, dist):
    """local (u, v, w): u along the face (to the viewer's right), v up, w outward from the face plane."""
    u, w = FACES[face]
    return frame(np.array(w, float) * dist, u, (0, 0, 1), w)


def cap_geo(hx, hy, hz, b, inset):
    """chamfered box whose +z face is split into a border ring + inner rectangle (all coplanar)."""
    V, F, K = cbox_geo(hx, hy, hz, b)
    V = V.tolist()
    F2, K2 = [], []
    for f, k in zip(F, K):
        if k != '+z':
            F2.append(f); K2.append(k); continue
        inner = []
        for i in f:
            x, y, z = V[i]
            inner.append(len(V))
            V.append((x - math.copysign(inset, x), y - math.copysign(inset, y), z))
        n = len(f)
        for i in range(n):
            j = (i + 1) % n
            F2.append((f[i], f[j], inner[j], inner[i])); K2.append('ring')
        F2.append(tuple(inner)); K2.append('top')
    return np.array(V, float), F2, K2


def add_bolt(mb, M, u, v, r=0.016, out=0.007, mat="proto_metal", n=8):
    mb.cyl(r, r * 0.85, 0.012 + out, mat, n=n, M=M @ T(u, v, -0.012), name="bolt", smooth=False)


def add_label(mb, M, text, uc, vc, size, plate=True):
    """embossed label: dark plate (4 mm proud) + white text (12 mm proud)."""
    V, F = text_geo(text, size, 0.02)
    w = V[:, 0].max() - V[:, 0].min()
    h = V[:, 1].max() - V[:, 1].min()
    cx = (V[:, 0].max() + V[:, 0].min()) / 2
    cy = (V[:, 1].max() + V[:, 1].min()) / 2
    V = V - np.array((cx, cy, 0))
    mx, my = size * 0.45, size * 0.38
    if plate:
        mb.box((uc - w / 2 - mx, vc - h / 2 - my, -0.012), (uc + w / 2 + mx, vc + h / 2 + my, 0.004),
               "proto_label_plate", bevel=0.003, M=M, name="label_plate")
    mb.add(V, F, "proto_label_text", M @ T(uc, vc, 0.002), name="label_text")   # z: -0.008 .. 0.012
    return w + 2 * mx, h + 2 * my


def face_panels(mb, face, half_len, half_depth, z0, z1, nx, nz, bolts=True, margin=COLW + GAP, mat="proto_grid"):
    """grid of flush panels on a vertical face. returns list of (u0,u1,v0,v1)."""
    M = face_frame(face, half_depth)
    u0, u1 = -half_len + margin, half_len - margin
    out = []
    pw = (u1 - u0 - (nx - 1) * GAP) / nx
    ph = (z1 - z0 - (nz - 1) * GAP) / nz
    for i in range(nx):
        for j in range(nz):
            a = u0 + i * (pw + GAP); b = z0 + j * (ph + GAP)
            mb.box((a, b, -PT), (a + pw, b + ph, 0.0), mat, bevel=BEV, M=M, name=f"panel{face}")
            out.append((a, a + pw, b, b + ph))
            if bolts and pw > 0.3 and ph > 0.25:
                d = 0.07 if ph > 0.5 else 0.055
                for (bu, bv) in ((a + d, b + d), (a + pw - d, b + d), (a + d, b + ph - d), (a + pw - d, b + ph - d)):
                    add_bolt(mb, M, bu, bv)
    return out


def proto_block(mb, L, W, H, stripe, label=None, label_faces=('-y', '+y'), nx=None, ny=None, nz=None, bolts=True):
    hx, hy = L / 2, W / 2
    cap = 0.10 if H >= 1.0 else 0.07
    base = 0.08 if H >= 1.0 else 0.05
    # dark core (visible only in the seams)
    mb.box((-hx + 0.012, -hy + 0.012, 0.006), (hx - 0.012, hy - 0.012, H - cap + 0.01), "proto_dark", name="core")
    # base trim
    mb.box((-hx, -hy, 0), (hx, hy, base), "proto_trim", bevel=0.01, name="base_trim")
    # cap with coloured stripe + border ring, flat top exactly at H
    V, F, K = cap_geo(hx, hy, cap / 2, 0.012, 0.07)
    mb.add(V, F, {'default': stripe, 'top': "proto_grid"}, T(0, 0, H - cap / 2), K, name="cap")
    # corner columns
    for sx in (-1, 1):
        for sy in (-1, 1):
            x0, x1 = sorted((sx * hx, sx * (hx - COLW)))
            y0, y1 = sorted((sy * hy, sy * (hy - COLW)))
            mb.box((x0, y0, base), (x1, y1, H - cap), "proto_trim", bevel=BEV, name="corner_col")
    z0, z1 = base + GAP, H - cap - GAP
    nx = nx or max(1, int(round(L / 2.0)) | 1)
    ny = ny or max(1, int(round(W / 2.0)) | 1)
    nz = nz or max(1, int(round((z1 - z0) / 2.0)))
    for face in ('-y', '+y'):
        face_panels(mb, face, hx, hy, z0, z1, nx, nz, bolts)
    for face in ('-x', '+x'):
        face_panels(mb, face, hy, hx, z0, z1, ny, nz, bolts)
    if label:
        ph = (z1 - z0 - (nz - 1) * GAP) / nz
        size = min(0.26, ph * 0.42)
        zc = min((z0 + z0 + ph) / 2, 1.5)
        for face in label_faces:
            half_depth = hy if face in ('-y', '+y') else hx
            M = face_frame(face, half_depth)
            add_label(mb, M, label, 0.0, zc, size)
            if H >= 4.0:
                add_label(mb, M, label, 0.0, H - cap - GAP - 0.55, 0.36)
    return dict(cap=cap, base=base, z0=z0, z1=z1)


PIECES = {}


def finish(name, mb, cols, checks=True, **kw):
    coll = new_collection(name)
    if checks:
        check_all(mb, **kw)
    ob = mb.to_object(name, coll)
    for c in cols:
        for uc in list(c.users_collection):
            uc.objects.unlink(c)
        coll.objects.link(c)
    objs = [ob] + cols
    path = export_glb(name, objs)
    PIECES[name] = dict(objs=objs, coll=coll, tris=mb.tri_count())
    print(f"EXPORTED {name}: {mb.tri_count()} tris -> {path}")
    return objs


# ----------------------------------------------------------------------------- pieces
def build_floor_tile():
    mb = MB("floor_tile")
    mb.box((-10, -10, -0.5), (10, 10, 0), {'default': "proto_dark", '+z': "proto_floor"}, name="slab")
    return finish("floor_tile", mb, [col_box("floor_tile_col", (-10, -10, -0.5), (10, 10, 0))])


def build_wall(name, L, W, H, **kw):
    mb = MB(name)
    proto_block(mb, L, W, H, stripe_name(H), label=f"{H:.1f} m", **kw)
    return finish(name, mb, [col_box(name + "_col", (-L / 2, -W / 2, 0), (L / 2, W / 2, H))])


def build_block(name, H):
    mb = MB(name)
    proto_block(mb, 4.0, 4.0, H, stripe_name(H), label=f"{H:.1f} m", label_faces=('-y', '+y', '-x', '+x'), nx=3, ny=3)
    return finish(name, mb, [col_box(name + "_col", (-2, -2, 0), (2, 2, H))])


def build_pillar():
    mb = MB("pillar")
    proto_block(mb, 1.5, 1.5, 8.0, stripe_name(8.0), label="8.0 m", label_faces=('-y', '+y', '-x', '+x'), nx=1, ny=1, nz=4)
    return finish("pillar", mb, [col_box("pillar_col", (-0.75, -0.75, 0), (0.75, 0.75, 8.0))])


def chevron_poly(w, h, t):
    return [(0, -h), (t, -h), (w, 0), (t, h), (0, h), (w - t, 0)]


def build_wallrun_wall():
    L, W, H = 14.0, 1.0, 6.0
    mb = MB("wallrun_wall")
    info = proto_block(mb, L, W, H, stripe_name(H), label=None, nx=1, ny=1, nz=1, bolts=False)
    for face in ('-y', '+y'):
        M = face_frame(face, W / 2)
        sgn = 1 if face == '-y' else -1          # chevrons point to world +X on both faces
        # horizontal guide rails
        for zc in (1.0, 2.4, 3.8):
            mb.box((-6.55, zc - 0.02, -0.006), (6.55, zc + 0.02, 0.008), "proto_accent", bevel=0.003, M=M, name="guide_rail")
        # chevron rows between the rails
        for zc, hh in ((1.7, 0.42), (3.1, 0.42)):
            for k in range(-6, 7):
                uc = k * 1.0
                poly = chevron_poly(0.5, hh, 0.17)
                poly = [(sgn * (px - 0.25) + uc, pz + zc) for px, pz in poly]
                mb.prism(poly, -0.006, 0.008, "proto_accent", M=M, name="chevron")
        # bolts along the big panel edge
        for k in range(-6, 7):
            for zc in (info['z0'] + 0.08, info['z1'] - 0.08):
                add_bolt(mb, M, k * 1.0 + 0.5 if k < 6 else 6.72, zc)
        add_bolt(mb, M, -6.72, info['z0'] + 0.08); add_bolt(mb, M, -6.72, info['z1'] - 0.08)
        add_label(mb, M, "6.0 m", -5.2, 4.9, 0.36)
        add_label(mb, M, "WALL RUN", 4.6, 4.9, 0.30)
    return finish("wallrun_wall", mb, [col_box("wallrun_wall_col", (-L / 2, -W / 2, 0), (L / 2, W / 2, H))])


def build_ramp():
    mb = MB("ramp")
    stripe = stripe_name(2.0)

    def sl(y):
        return (y + 4.0) * 0.25
    TS = 0.05   # slab vertical thickness

    def slab_poly(y0, y1):
        yb = -4.0 + TS / 0.25
        pts = [(y0, max(0.0, sl(y0) - TS))]
        if y0 < yb < y1:
            pts.append((yb, 0.0))
        pts += [(y1, max(0.0, sl(y1) - TS)), (y1, sl(y1))]
        if sl(y0) > pts[0][1] + 1e-9:
            pts.append((y0, sl(y0)))
        return pts
    # core
    mb.prism([(-3.88, 0.006), (3.988, 0.006), (3.988, sl(3.988) - 0.02)], -1.988, 1.988, "proto_dark", plane='yz', name="core")
    YE = 3.895
    # edge stripes + centre plates (top surface exactly on the nominal slope)
    for x0, x1 in ((-2.0, -1.87), (1.87, 2.0)):
        mb.prism(slab_poly(-4.0, YE), x0, x1, stripe, plane='yz', name="edge_stripe")
    for y0, y1 in ((-4.0, -2.0075), (-1.9925, -0.0075), (0.0075, 1.9925), (2.0075, YE)):
        mb.prism(slab_poly(y0, y1), -1.852, 1.852, "proto_grid", plane='yz', name="top_plate")
    # band at the high edge
    mb.prism([(3.91, 1.85), (4.0, 1.85), (4.0, 2.0), (3.91, sl(3.91))], -2.0, 2.0, stripe, plane='yz', name="top_band")
    # back face (+y)
    mb.box((-2, 3.9, 0), (2, 4.0, 0.08), "proto_trim", bevel=0.01, name="base_trim")
    for sx in (-1, 1):
        x0, x1 = sorted((sx * 2.0, sx * (2.0 - COLW)))
        mb.box((x0, 4.0 - COLW, 0.08), (x1, 4.0, 1.85), "proto_trim", bevel=BEV, name="corner_col")
    face_panels(mb, '+y', 2.0, 4.0, 0.08 + GAP, 1.85 - GAP, 3, 1)
    add_label(mb, face_frame('+y', 4.0), "2.0 m", 0.0, 0.95, 0.26)
    # side faces
    def top(y):
        return sl(y) - TS - 0.015
    for sx in (-1, 1):
        xa, xb = sorted((sx * 2.0, sx * (2.0 - PT)))
        mb.prism([(-3.74, 0.0), (3.9, 0.0), (3.9, 0.08), (-3.42, 0.08)], xa, xb, "proto_trim", plane='yz', name="side_trim")
        for ya, yb in ((-3.1, -0.9), (-0.882, 1.5), (1.518, 3.892)):
            mb.prism([(ya, 0.098), (yb, 0.098), (yb, top(yb)), (ya, top(ya))], xa, xb, "proto_grid", plane='yz', name="side_panel")
        M = face_frame('+x' if sx > 0 else '-x', 2.0)
        add_label(mb, M, "2.0 m", sx * 2.7, 0.78, 0.24)
        for (yy, zz) in ((1.62, 0.2), (3.79, 0.2), (3.79, 1.66), (-0.78, 0.2), (1.4, 0.2), (1.4, 1.14), (-1.0, 0.2), (-1.0, 0.56)):
            add_bolt(mb, M, sx * yy, zz)
    col = col_hull("ramp_col", [(-2, -4, 0), (2, -4, 0), (-2, 4, 0), (2, 4, 0), (-2, 4, 2), (2, 4, 2)])
    return finish("ramp", mb, [col])


def build_beam():
    L, W, H = 8.0, 0.4, 0.4
    mb = MB("beam")
    V, F, K = cap_geo(L / 2, W / 2, H / 2, 0.012, 0.05)
    mb.add(V, F, {'default': "proto_trim", 'ring': "proto_accent", 'top': "proto_grid", '+y': "proto_grid", '-y': "proto_grid"},
           T(0, 0, H / 2), K, name="beam_body")
    for face in ('-y', '+y'):
        M = face_frame(face, W / 2)
        for sx in (-1, 1):
            u0, u1 = sorted((sx * 3.99, sx * 3.68))
            mb.box((u0, 0.035, -0.006), (u1, H - 0.035, 0.012), "iron_dark", bevel=0.004, M=M, name="end_bracket")
            for bu in (u0 + 0.06, u1 - 0.06):
                for bv in (0.1, H - 0.1):
                    add_bolt(mb, M, bu, bv, r=0.02, mat="steel")
        for k in range(-3, 4):
            if k == 0:
                continue
            mb.box((k * 1.0 - 0.012, 0.03, -0.004), (k * 1.0 + 0.012, H - 0.03, 0.004), "proto_dark", M=M, name="seam_band")
        mb.box((-0.5, 0.17, -0.004), (0.5, 0.23, 0.005), "proto_accent", bevel=0.002, M=M, name="centre_mark")
    for face in ('-x', '+x'):
        M = face_frame(face, L / 2)
        mb.box((-0.165, 0.035, -0.006), (0.165, H - 0.035, 0.012), "iron_dark", bevel=0.004, M=M, name="end_plate")
        for bu in (-0.1, 0.1):
            for bv in (0.1, H - 0.1):
                add_bolt(mb, M, bu, bv, r=0.02, mat="steel")
    return finish("beam", mb, [col_box("beam_col", (-L / 2, -W / 2, 0), (L / 2, W / 2, H))])


def build_swing_bar():
    """Scaffold bar, 2.7 m high, 3 m wide. Only the posts collide; the game handles the bar itself (swing_bar.gd)."""
    H = 2.7; X = 1.5
    mb = MB("swing_bar")
    bar = T(-X - 0.16, 0, H) @ R('y', 90)
    mb.cyl(0.024, 0.024, 2 * X + 0.32, "steel", n=20, M=bar, name="bar", smooth=True)
    for sx in (-1, 1):
        x = sx * X
        mb.box((x - 0.30, -0.45, 0.0), (x + 0.30, 0.45, 0.05), "proto_dark", bevel=0.012, name="foot_plate")
        mb.box((x - 0.07, -0.07, 0.05), (x + 0.07, 0.07, H - 0.06), "proto_trim", bevel=0.012, name="post")
        mb.box((x - 0.085, -0.085, H - 0.06), (x + 0.085, 0.085, H + 0.06), "iron_dark", bevel=0.012, name="clamp")
        mb.box((x - 0.074, -0.074, H - 0.30), (x + 0.074, 0.074, H - 0.18), "stripe_300", bevel=0.004, name="band")
        for sy in (-1, 1):
            mb.rod((x, sy * 0.40, 0.05), (x, sy * 0.055, 0.85), 0.022, "iron_dark", n=10, name="brace")
            for bx in (-0.22, 0.22):
                mb.cyl(0.018, 0.018, 0.016, "steel", n=6, M=T(x + bx, sy * 0.38, 0.05), name="bolt")
        mb.cyl(0.034, 0.034, 0.03, "iron_dark", n=16, M=T(x + (0.16 if sx > 0 else -0.19), 0, H) @ R('y', 90), name="end_cap", smooth=True)
    cols = [col_box(f"post_{i}", (sx * X - 0.085, -0.085, 0.0), (sx * X + 0.085, 0.085, H + 0.06)) for i, sx in enumerate((-1, 1))]
    return finish("swing_bar", mb, cols)


WALLS = [("wall_050", 0.5), ("wall_100", 1.0), ("wall_150", 1.5), ("wall_200", 2.0),
         ("wall_250", 2.5), ("wall_300", 3.0), ("wall_400", 4.0), ("wall_600", 6.0)]

BUILDERS = {"floor_tile": build_floor_tile, "wallrun_wall": build_wallrun_wall, "pillar": build_pillar,
            "ramp": build_ramp, "beam": build_beam, "swing_bar": build_swing_bar}
for _n, _h in WALLS:
    BUILDERS[_n] = (lambda n=_n, h=_h: build_wall(n, 6.0, 1.0, h))
for _i in (1, 2, 3, 4):
    BUILDERS[f"block_{_i}"] = (lambda i=_i: build_block(f"block_{i}", float(i)))

# camera distance / target per piece for previews
VIEW = {"floor_tile": ((0, 0, 0), 26), "wallrun_wall": ((0, 0, 3), 17), "pillar": ((0, 0, 4), 11),
        "ramp": ((0, 0, 1), 11), "beam": ((0, 0, 0.2), 7), "swing_bar": ((0, 0, 1.4), 6)}
for _n, _h in WALLS:
    VIEW[_n] = ((0, 0, _h / 2), 6.5 + _h * 1.1)
for _i in (1, 2, 3, 4):
    VIEW[f"block_{_i}"] = ((0, 0, _i / 2), 7 + _i)


if __name__ == "__main__":
    import render_util
    bpy.ops.wm.read_factory_settings(use_empty=True)
    setup_materials()
    names = sys.argv[1:] or list(BUILDERS)
    for n in names:
        BUILDERS[n]()
        for o in PIECES[n]['objs']:
            o.hide_render = True
    preview_backface_magenta()
    for n in names:
        objs = PIECES[n]['objs']
        objs[0].hide_render = False
        tgt, dist = VIEW[n]
        render_util.render_views(f"{REN}/{n}", target=tgt, dist=dist, views=("iso", "below", "front"), samples=8)
        objs[0].hide_render = True
