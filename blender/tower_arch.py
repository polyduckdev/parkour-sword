"""Architecture of the skyscraper level: one glb per tower in assets/models/towers/, from the table tools/rooftop_layout.py.

python3 blender/tower_arch.py [tower names...]

Everything is authored in Godot metres (Y up) and turned for Blender at export. Box edges that catch light are chamfered and the
chamfer shares the normals of the big faces beside it (weighted normals), so a 2-triangle bevel reads as a rounded edge.
UVs are metres (1 UV = 1 m) in world position, so neighbouring pieces continue the same surface; materials scale them
(assets/textures/surfaces_tower.json). Collision is not in the glbs: tools/build_rooftops.py makes boxes from the same table.
"""
import math, os, sys
import numpy as np
import bpy
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import rooftop_layout as L
OUT = os.path.join(ROOT, "assets", "models", "towers"); os.makedirs(OUT, exist_ok=True)
V3 = lambda *a: np.array(a, float)
AX = {"x": (0, -1), "X": (0, 1), "y": (1, -1), "Y": (1, 1), "z": (2, -1), "Z": (2, 1)}


class Geo:
    def __init__(s): s.P, s.N, s.U, s.M = [], [], [], []; s.C = None       # one entry per polygon; C = corner colours (tower_wear.py)

    def poly(s, pts, mat, normals=None, uv=None, rot=False):
        """pts counter-clockwise seen from outside."""
        pts = [np.asarray(p, float) for p in pts]; n = np.zeros(3)
        for i in range(len(pts)): n += np.cross(pts[i], pts[(i + 1) % len(pts)])
        ln = np.linalg.norm(n)
        if ln < 1e-7: return
        n /= ln
        if uv is None:
            a = int(np.argmax(np.abs(n) * (1, 1.001, 1))); sg = 1 if n[a] > 0 else -1
            if a == 1: uv = [(p[0], -p[2]) for p in pts]
            elif a == 0: uv = [(-p[2] * sg, p[1]) for p in pts]
            else: uv = [(p[0] * sg, p[1]) for p in pts]
            if abs(n[a]) < .98 and a == 1:                                            # slanted top: length along the slope
                k = 1 / abs(n[1]); ax = 0 if abs(n[0]) > abs(n[2]) else 1; uv = [(u * k, v) if ax == 0 else (u, v * k) for u, v in uv]
            if rot: uv = [(v, u) for u, v in uv]
        s.P.append(pts); s.N.append(normals or [n] * len(pts)); s.U.append(uv); s.M.append(mat)

    def quad_uv(s, pts, mat, uv): s.poly(pts, mat, uv=uv)

    def box(s, x0, x1, y0, y1, z0, z1, mat, faces="xXyYzZ", ch=0.0, rot=False, M=None):
        """Chamfered box; mat = name or dict per face letter ('*' = rest). Faces left out are open (they touch something)."""
        lo, hi = V3(x0, y0, z0), V3(x1, y1, z1); ch = min(ch, *(0.45 * (hi - lo))); m = lambda f: mat if isinstance(mat, str) else mat.get(f, mat.get("*"))
        here = {(AX[f][0], AX[f][1]): f for f in faces}; tf = (lambda p: p) if M is None else (lambda p: M[:3, :3] @ p + M[:3, 3]); tn = (lambda n: n) if M is None else (lambda n: M[:3, :3] @ n)
        def vert(c, a):                                                                  # corner c (signs), on the face of axis a
            p = np.where(np.array(c) > 0, hi, lo).astype(float)
            for b in range(3):
                if b != a and (b, c[b]) in here: p[b] -= c[b] * ch
            return p
        nrm = lambda a, sg: tn(np.eye(3)[a] * sg)
        for (a, sg), f in here.items():
            b, c = [(1, 2), (2, 0), (0, 1)][a]; ring = [(-1, -1), (1, -1), (1, 1), (-1, 1)]; ring = ring if sg > 0 else ring[::-1]; pts = []
            for i, j in ring: k = [0, 0, 0]; k[a] = sg; k[b] = i; k[c] = j; pts.append(vert(k, a))
            if M is None: s.poly(pts, m(f), rot=rot)
            else: q = s.P.__len__(); s.poly(pts, m(f), rot=rot); s.P[q] = [tf(p) for p in pts]; s.N[q] = [nrm(a, sg)] * 4
        if ch <= 0: return
        for a in range(3):                                                               # chamfer strips along axis a
            b, c = [(1, 2), (2, 0), (0, 1)][a]
            for i in (-1, 1):
                for j in (-1, 1):
                    if (b, i) not in here or (c, j) not in here: continue
                    k0 = [0, 0, 0]; k0[b] = i; k0[c] = j; k1 = list(k0); k0[a] = -1; k1[a] = 1
                    pts = [vert(k0, b), vert(k1, b), vert(k1, c), vert(k0, c)]; ns = [nrm(b, i), nrm(b, i), nrm(c, j), nrm(c, j)]
                    n = np.cross(pts[1] - pts[0], pts[2] - pts[0])
                    if n[b] * i + n[c] * j < 0: pts, ns = pts[::-1], ns[::-1]
                    s.poly([p for p in pts], m(here[(b, i)]), normals=ns); s.P[-1] = [tf(p) for p in pts]
        for i in (-1, 1):
            for j in (-1, 1):
                for k in (-1, 1):
                    if not ((0, i) in here and (1, j) in here and (2, k) in here): continue
                    c = (i, j, k); pts = [vert(c, a) for a in range(3)]; ns = [nrm(a, c[a]) for a in range(3)]
                    if i * j * k < 0: pts, ns = pts[::-1], ns[::-1]
                    s.poly(pts, m(here[(1, j)]), normals=ns); s.P[-1] = [tf(p) for p in pts]

    def beam(s, p0, p1, w, h, mat, ch=0.0, up=(0, 1, 0), faces="xXyYzZ"):
        """Box of section w x h from p0 to p1 (local Z along the beam)."""
        p0, p1 = V3(*p0), V3(*p1); z = p1 - p0; ln = np.linalg.norm(z); z /= ln; u = V3(*up)
        if abs(z @ u) > .99: u = V3(1, 0, 0)
        x = np.cross(u, z); x /= np.linalg.norm(x); y = np.cross(z, x); M = np.eye(4); M[:3, 0], M[:3, 1], M[:3, 2], M[:3, 3] = x, y, z, p0
        s.box(-w / 2, w / 2, -h / 2, h / 2, 0, ln, mat, faces, ch, M=M)

    def tube(s, pts, r, mat, n=8, closed=False, caps=True):
        pts = [V3(*p) for p in pts]; k = len(pts); R = [r] * k if np.isscalar(r) else r; rings = []; prev = None; run = 0.0; U = []
        for i, p in enumerate(pts):
            a = pts[(i + 1) % k] if closed or i < k - 1 else p; b = pts[i - 1] if closed or i > 0 else p; t = a - b; t /= np.linalg.norm(t)
            u = (V3(0, 1, 0) if abs(t[1]) < .9 else V3(1, 0, 0)) if prev is None else prev; x = np.cross(u, t); x /= np.linalg.norm(x); y = np.cross(t, x); prev = y
            rings.append([(p + R[i] * (math.cos(q) * x + math.sin(q) * y), math.cos(q) * x + math.sin(q) * y) for q in np.arange(n) / n * 2 * math.pi]); U.append(run); run += np.linalg.norm(pts[(i + 1) % k] - p)
        for i in range(k if closed else k - 1):
            A, B = rings[i], rings[(i + 1) % k]; u0 = U[i]; u1 = u0 + np.linalg.norm(pts[(i + 1) % k] - pts[i])
            for j in range(n):
                j2 = (j + 1) % n; w = 2 * math.pi * R[i] / n; s.poly([A[j][0], A[j2][0], B[j2][0], B[j][0]], mat, normals=[A[j][1], A[j2][1], B[j2][1], B[j][1]], uv=[(u0, j * w), (u0, (j + 1) * w), (u1, (j + 1) * w), (u1, j * w)])
        if caps and not closed: s.poly([q[0] for q in rings[0]][::-1], mat); s.poly([q[0] for q in rings[-1]], mat)

    def _mesh(s, part, ids=None):
        ids = range(len(s.P)) if ids is None else ids; me = bpy.data.meshes.new(part); mats = sorted({s.M[i] for i in ids}); verts, faces, nn, uu, mi = [], [], [], [], []
        for m in mats: b = bpy.data.materials.get(m) or bpy.data.materials.new(m); b.use_backface_culling = True; me.materials.append(b)
        for i in ids:
            P = [(p[0], -p[2], p[1]) for p in s.P[i]]; faces.append(list(range(len(verts), len(verts) + len(P)))); verts += P; nn += [(n[0], -n[2], n[1]) for n in s.N[i]]; uu += list(s.U[i]); mi.append(mats.index(s.M[i]))
        me.from_pydata(verts, [], faces); lay = me.uv_layers.new(name="UVMap"); lay.data.foreach_set("uv", np.array(uu, np.float32).ravel()); me.polygons.foreach_set("material_index", mi); me.polygons.foreach_set("use_smooth", [True] * len(faces)); me.normals_split_custom_set([tuple(np.array(n) / np.linalg.norm(n)) for n in nn]); 
        if s.C: ca = me.color_attributes.new("Color", "FLOAT_COLOR", "CORNER"); ca.data.foreach_set("color", np.array([(*c, 1) for i in ids for c in s.C[i]], np.float32).ravel()); me.color_attributes.active_color = ca; me.color_attributes.render_color_index = 0
        ob = bpy.data.objects.new(part, me); bpy.context.scene.collection.objects.link(ob); return ob

    def export(s, name, hulls=(), parts=()):
        """Two meshes: the solid one and <name>_glass (see-through balustrades, casts no shadow)."""
        bpy.ops.wm.read_factory_settings(use_empty=True); tris = 0; used = []; root = s.P, s.N, s.U, s.M
        for pn, pg, org in parts:
            ob = pg._mesh(pn); ob.location = (org[0], -org[2], org[1]); tris += len(ob.data.polygons) * 2
        for i, pts in enumerate(hulls):
            import bmesh; bm = bmesh.new(); [bm.verts.new((p[0], -p[2], p[1])) for p in pts]; bmesh.ops.convex_hull(bm, input=bm.verts); me = bpy.data.meshes.new(f"col{i}"); bm.to_mesh(me); bpy.context.scene.collection.objects.link(bpy.data.objects.new(f"col{i}-convcolonly", me))
        for part, ids in ((name, [i for i, m in enumerate(s.M) if m != "tw_glass"]), (name + "_glass", [i for i, m in enumerate(s.M) if m == "tw_glass"])):
            if not ids: continue
            ob = s._mesh(part, ids); tris += sum(len(s.P[i]) - 2 for i in ids); used += list(ob.data.materials)
        bpy.ops.export_scene.gltf(filepath=f"{OUT}/{name}.glb", export_format="GLB", export_yup=True, export_materials="EXPORT", export_tangents=False, export_apply=False, **(dict(export_vertex_color="ACTIVE", export_all_vertex_colors=True) if s.C else {})); print(f"{name}: {tris} triangles, {len(used)} materials", flush=True); return tris


# ------------------------------------------------------------------------------------------------------ roof pieces
def cells_of(rect, cut):
    """rect minus the (not overlapping) rects `cut`, as rectangles."""
    xs = sorted({rect[0], rect[1], *[min(max(v, rect[0]), rect[1]) for c in cut for v in c[:2]]}); zs = sorted({rect[2], rect[3], *[min(max(v, rect[2]), rect[3]) for c in cut for v in c[2:4]]}); out = []
    for z0, z1 in zip(zs, zs[1:]):
        row = None
        for x0, x1 in zip(xs, xs[1:]):
            cx, cz = (x0 + x1) / 2, (z0 + z1) / 2; free = not any(c[0] < cx < c[1] and c[2] < cz < c[3] for c in cut)
            if free and row: row[1] = x1
            elif free: row = [x0, x1, z0, z1]
            if not free and row: out.append(row); row = None
        if row: out.append(row)
    return out


def flat(g, r, y, mat): x0, x1, z0, z1 = r; g.poly([(x0, y, z1), (x1, y, z1), (x1, y, z0), (x0, y, z0)], mat)


def skirt(g, r, y, mat="tw_sheet", h=0.14, t=0.012, sides="NESW"):
    """Sheet metal flashing at the foot of a wall."""
    x0, x1, z0, z1 = r
    if "N" in sides: g.box(x0 - t, x1 + t, y, y + h, z0 - t, z0, mat, "xXYz", .004)
    if "S" in sides: g.box(x0 - t, x1 + t, y, y + h, z1, z1 + t, mat, "xXYZ", .004)
    if "W" in sides: g.box(x0 - t, x0, y, y + h, z0, z1, mat, "xY", .004)
    if "E" in sides: g.box(x1, x1 + t, y, y + h, z0, z1, mat, "XY", .004)


def coping(g, r, y, mat="tw_sheet", over=.03, h=.05, faces="xXyYzZ"):
    """Folded metal cap; its top is y. Joint covers every 3 m."""
    x0, x1, z0, z1 = r; o = over; g.box(x0 - o, x1 + o, y - h, y, z0 - o, z1 + o, mat, faces, .008); lx, lz = x1 - x0, z1 - z0; n = int(max(lx, lz) // 3)
    for i in range(1, n + 1):
        if lx > lz: c = x0 + lx * i / (n + 1); g.box(c - .04, c + .04, y - h - .002, y + .004, z0 - o - .004, z1 + o + .004, mat, "xXYzZ")
        else: c = z0 + lz * i / (n + 1); g.box(x0 - o - .004, x1 + o + .004, y - h - .002, y + .004, c - .04, c + .04, mat, "xXYzZ")


def glass_rail(g, r, y, side):
    """Frameless balustrade: laminated panes in a base shoe with a steel handrail, 1.1 m."""
    x0, x1, z0, z1 = r; along_x = side in "NS"; a, b = (x0, x1) if along_x else (z0, z1); c = (z0 + z1) / 2 if along_x else (x0 + x1) / 2; n = max(1, round((b - a) / 1.5)); w = (b - a) / n
    bx = lambda a0, a1, y0, y1, t, mat, faces="xXyYzZ", ch=0: g.box(a0, a1, y0, y1, c - t, c + t, mat, faces, ch) if along_x else g.box(c - t, c + t, y0, y1, a0, a1, mat, faces, ch)
    bx(a, b, y, y + .12, .055, "tw_darksteel", "xXYzZ", .006); bx(a, b, y + 1.06, y + 1.10, .03, "tw_steel", "xXyYzZ", .008)
    for i in range(n): bx(a + i * w + .012, a + (i + 1) * w - .012, y + .12, y + 1.06, .009, "tw_glass", "xXzZ")


def lo_wall(g, r, y, h, wall):
    x0, x1, z0, z1 = r; g.box(x0, x1, y, y + h - .05, z0, z1, wall, "xXzZ"); coping(g, r, y + h)


def edge_trim(g, side, a, b, rect, y):
    """Open roof edge: aluminium edge profile with a worn safety-paint stripe; 6 mm high, so nothing to trip over."""
    x0, x1, z0, z1 = rect; e = .006
    def bar(d0, d1, mat, h=e, lo=0.0):
        if side == "N": g.box(a, b, y - lo, y + h, z0 + d0, z0 + d1, mat, "xXYzZ", .003)
        elif side == "S": g.box(a, b, y - lo, y + h, z1 - d1, z1 - d0, mat, "xXYzZ", .003)
        elif side == "W": g.box(x0 + d0, x0 + d1, y - lo, y + h, a, b, mat, "xXYzZ", .003)
        else: g.box(x1 - d1, x1 - d0, y - lo, y + h, a, b, mat, "xXYzZ", .003)
    bar(-.012, .16, "tw_sheet", lo=.16); bar(.16, .28, "tw_yellow", .004)


def solid(g, name, r, y, h0, h1, style):
    x0, x1, z0, z1 = r; yb, yt = y + h0, y + h1
    if style in ("core", "plant", "flue"):
        wall = {"core": "tw_concrete", "plant": "tw_louver", "flue": "tw_cassette"}[style]
        if style == "plant":                                                              # louvre fields between cladding bands
            g.box(x0, x1, yb, yb + .25, z0, z1, "tw_cassette", "xXzZ"); g.box(x0, x1, yb + .25, yt - .30, z0, z1, wall, "xXzZ"); g.box(x0, x1, yt - .30, yt - .05, z0, z1, "tw_cassette", "xXzZ")
            for cx, cz in ((x0, z0), (x1, z0), (x0, z1), (x1, z1)): g.box(cx - .06, cx + .06, yb, yt - .05, cz - .06, cz + .06, "tw_cassette", "xXzZ", .01)
        else: g.box(x0, x1, yb, yt - .05, z0, z1, wall, "xXzZ", .02)
        coping(g, r, yt, over=.03 if style != "flue" else .05); inner = (x0 + .22, x1 - .22, z0 + .22, z1 - .22)
        flat(g, inner, yt + .004, "tw_bitumen" if style != "flue" else "tw_darksteel"); skirt(g, r, yb)
    elif style in ("curb", "wall"): g.box(x0, x1, yb, yt - .05, z0, z1, "tw_concrete", "xXzZ", .015); coping(g, r, yt); skirt(g, r, yb, h=min(.14, h1 * .3))
    elif style == "plinth": g.box(x0, x1, yb, yt, z0, z1, "tw_concrete", "xXYzZ", .015)
    elif style == "deck":
        g.box(x0, x1, yb, yt - .03, z0, z1, "tw_darksteel", "xXzZ"); g.box(x0 - .02, x1 + .02, yt - .03, yt, z0 - .02, z1, "tw_deck", "xXyYzZ", .004)
    elif style == "grate":
        flat(g, r, yt, "tw_grating"); flat(g, r, yb + .02, "tw_darksteel")
        for x in (x0, x1): g.box(x - .03, x + .03, yb, yt + .004, z0, z1, "tw_steel", "xXYzZ", .006)
        for z in np.arange(z0, z1 + .01, 1.5): zz = min(max(z, z0 + .03), z1 - .03); g.box(x0 + .03, x1 - .03, yb, yt - .01, zz - .025, zz + .025, "tw_steel", "YzZ")
    elif style == "skylight":                                                             # insulated kerb, glass, mullions
        k = yt - .10; g.box(x0, x1, yb, k, z0, z1, "tw_sheet", "xXzZ"); skirt(g, r, yb, "tw_bitumen", .10); g.box(x0 - .03, x1 + .03, k, yt, z0 - .03, z1 + .03, "tw_darksteel", "xXyzZ", .01); nx, nz = max(1, round((x1 - x0) / 1.3)), max(1, round((z1 - z0) / 1.3)); m = .035
        flat(g, (x0, x1, z0, z1), yt - .008, "tw_roofglass")
        for i in range(nx + 1): c = x0 + (x1 - x0) * i / nx; g.box(c - m, c + m, yt - .01, yt, z0 - .03, z1 + .03, "tw_darksteel", "xXYzZ", .004)
        for i in range(nz + 1): c = z0 + (z1 - z0) * i / nz; g.box(x0, x1, yt - .01, yt - .001, c - m, c + m, "tw_darksteel", "YzZ", .004)


def ramp(g, name, r, y, h, to, style):
    x0, x1, z0, z1 = r; q = {"N": [(x0, z1), (x1, z1), (x1, z0), (x0, z0)], "W": [(x1, z1), (x1, z0), (x0, z0), (x0, z1)]}[to]      # low a, low b, high b, high a (ccw from above)
    a, b, c, d = [V3(p[0], y + (0 if i < 2 else h), p[1]) for i, p in enumerate(q)]; top = "tw_roofglass" if style == "shed" else "tw_grating" if name != "HelipadRamp" else "tw_panel"; g0 = lambda p: V3(p[0], y, p[2])
    side = "tw_cassette" if style == "shed" else "tw_sheet"; run = c - b; ln = np.linalg.norm(run); wd = np.linalg.norm(b - a); up = np.cross(b - a, run); up /= np.linalg.norm(up)
    g.poly([a, b, c, d], top, uv=[(0, 0), (wd, 0), (wd, ln), (0, ln)]); g.poly([b, g0(c), c], side); g.poly([a, d, g0(d)], side); g.poly([g0(c), g0(d), d, c], "tw_louver" if style == "shed" else side)
    if style != "shed" and top == "tw_grating": g.poly([a - up * .05, b - up * .05, c - up * .05, d - up * .05], "tw_darksteel")
    nb = round(wd / 1.5) if style == "shed" else 1
    for i in range(nb + 1): p = a + (b - a) * i / nb; w = .07 if 0 < i < nb else .10; g.beam(p - up * .02, p + run - up * .02, w, .052 if style == "shed" else .06, "tw_darksteel" if style == "shed" else "tw_steel", .006, up=up)
    if style == "shed":
        for t in (0.0, .33, .66, .985): p = run * t; g.beam(a + p - up * .02, b + p - up * .02, .07, .05, "tw_darksteel", .006, up=up)


# ------------------------------------------------------------------------------------------------------ facades
def facade(g, name, t):
    """160 m of facade: one textured pane plane per side, with real mullions/piers/bands as few long boxes."""
    x0, x1, z0, z1 = t["rect"]; y = t["y"]; kind = t["facade"]; bot = L.PODIUM[4]; party = {s: [(a, b) for a, b, k in t[s] if k == "xx"] for s in "NESW"}
    for s in "NESW":
        n, along, org, ln = {"N": (V3(0, 0, -1), V3(-1, 0, 0), V3(x1, 0, z0), x1 - x0), "S": (V3(0, 0, 1), V3(1, 0, 0), V3(x0, 0, z1), x1 - x0), "E": (V3(1, 0, 0), V3(0, 0, -1), V3(x1, 0, z1), z1 - z0), "W": (V3(-1, 0, 0), V3(0, 0, 1), V3(x0, 0, z0), z1 - z0)}[s]
        pt = lambda a, yy, o=0.0: org + along * a + n * o + V3(0, yy, 0)
        def plane(a0, a1, ya, yb, o, mat, uv=None): g.poly([pt(a0, ya, o), pt(a1, ya, o), pt(a1, yb, o), pt(a0, yb, o)], mat, uv=uv and [uv(a0, ya), uv(a1, ya), uv(a1, yb), uv(a0, yb)])
        def block(a0, a1, ya, yb, o0, o1, mat, faces="LRTBF", ch=0.0):                       # Left Right Top Bottom Front in the facade's frame
            p, q = pt(a0, ya, o0), pt(a1, yb, o1); lo, hi = np.minimum(p, q), np.maximum(p, q); ax = "x" if abs(along[0]) > .5 else "z"; pos = along[0] + along[2] > 0; fr = ("x" if abs(n[0]) > .5 else "z"); fr = fr.upper() if n.sum() > 0 else fr
            mp = {"L": ax if pos else ax.upper(), "R": ax.upper() if pos else ax, "T": "Y", "B": "y", "F": fr}; g.box(lo[0], hi[0], lo[1], hi[1], lo[2], hi[2], mat, "".join(mp[f] for f in faces), ch)
        cw = lambda a, yy: (a / 6.0, (yy - y + 1.0) / 8.0); top = y
        if kind == "curtain":
            plane(0, ln, bot, top, -.06, "tw_curtain", cw); block(0, ln, top - .30, top, -.06, 0, "tw_sheet", "BF"); m = int(ln / 1.5 + 1e-6)
            for i in range(m + 1): a = min(max(i * 1.5, .04), ln - .04); block(a - .035, a + .035, bot, top - .30, -.06, .06, "tw_steel", "LRF")
            for k in range(9):
                for yy in (top - 1 - 4 * k, top - 4 - 4 * k): block(0, ln, yy - .03, yy + .03, -.06, .015, "tw_steel", "TBF")
        elif kind in ("fins", "fins_dark"):
            mat = "tw_render" if kind == "fins" else "tw_cassette"; d = .55; plane(0, ln, bot, top - 1.3, -d, "tw_curtain", cw); block(0, ln, top - 1.3, top, -d, 0, mat, "BF"); m = max(1, round(ln / 3.0)); w = ln / m
            for i in range(m + 1): a = min(max(i * w, .28), ln - .28); block(a - .28, a + .28, bot, top - 1.3, -d, 0, mat, "LRF", 0)
            for k in range(1, 12): block(0, ln, top - 1.0 - 4 * k, top - 4 * k, -d, -d + .12, mat, "TBF")
        elif kind == "bands":
            d = .35; plane(0, ln, bot, top - 1.5, -d, "tw_curtain", cw); block(0, ln, top - 1.5, top, -d, 0, "tw_cassette", "BF")
            for k in range(1, 36): block(0, ln, max(bot, top - 4 * k - .9), top - 4 * k + .25, -d, 0 if k < 14 else -.02, "tw_cassette", "TBF")
            for c in (0, 1): a = c * (ln - .4); block(a, a + .4, bot, top - 1.5, -d, -.03, "tw_cassette", "LRF")
        else:
            plane(0, ln, bot, top, 0, "tw_concrete"); m = 0 if name[0] == "H" else int(ln // 7)
            wt = t.get("windows", {}).get(s, top - 2.2)                                       # where a lower roof adjoins, the wall above it stays whole
            if not party[s]:                                                                # slit windows with deep reveals
                for i in range(m): a = ln * (i + 1) / (m + 1); plane(a - .6, a + .6, bot, wt, .012, "tw_curtain", cw); block(a - .72, a - .6, bot, wt + .1, 0, .05, "tw_darksteel", "LRTF"); block(a + .6, a + .72, bot, wt + .1, 0, .05, "tw_darksteel", "LRTF"); block(a - .6, a + .6, wt, wt + .1, 0, .05, "tw_darksteel", "TBF")


def tower(name):
    g = Geo(); t = L.TOWERS[name]; y = t["y"]; rect = t["rect"]; x0, x1, z0, z1 = rect; flatcut = [p[:4] for p in t["patches"]]
    under = [s[2] for s in L.SOLIDS if s[1] == name and s[3][0] == 0 and s[4] not in ("grate",)] + [r[2] for r in L.RAMPS if r[1] == name]
    if name == "J": c, rr = L.HELIPAD["c"], L.HELIPAD["r"] * .70; under.append((c[0] - rr, c[0] + rr, c[1] - rr, c[1] + rr))
    for r in cells_of(rect, flatcut + under): flat(g, r, y, t["base"])
    for p in t["patches"]:
        for r in cells_of(p[:4], under): flat(g, r, y, p[4])
        a, b, c, d = p[:4]                                                                  # steel edging between two roof coverings
        for bx in ((a - .02, a + .02, c, d), (b - .02, b + .02, c, d), (a, b, c - .02, c + .02), (a, b, d - .02, d + .02)):
            if bx[0] > x0 + .25 and bx[1] < x1 - .25 or bx[2] > z0 + .25 and bx[3] < z1 - .25:
                if (bx[0] > x0 + .25 and bx[1] < x1 - .25) if bx[1] - bx[0] < .05 else (bx[2] > z0 + .25 and bx[3] < z1 - .25):
                    for q in cells_of(bx, under): g.box(q[0], q[1], y, y + .005, q[2], q[3], "tw_sheet", "xXYzZ", .002)
    wall = {"fins": "tw_render", "core": "tw_concrete"}.get(t["facade"], "tw_cassette")
    for _, side, a, b, kind, r, h in L.parapets(name):
        if kind == "lo": lo_wall(g, r, y, h, wall); skirt(g, r, y, "tw_bitumen", .12, .01, {"N": "S", "S": "N", "E": "W", "W": "E"}[side])
        else: glass_rail(g, r, y, side)
    for side in "NESW":
        for a, b, k in t[side]:
            if k == "--": edge_trim(g, side, a, b, rect, y)
    facade(g, name, t)
    for s in L.SOLIDS:
        if s[1] == name: solid(g, s[0], s[2], y, *s[3], s[4])
    for r in L.RAMPS:
        if r[1] == name: ramp(g, r[0], r[2], y, *r[3:])
    if name == "J": helipad(g)
    if name == L.HOOP["tower"]: hoop(g)
    if name == "G": spire(g)
    return g


def hoop(g):
    """Basketball hoop, home-made: board on two scaffold tubes, steel ring, chain net."""
    H = L.HOOP; x, zw, y = H["x"], H["wall"], L.TOWERS[H["tower"]]["y"]; yr, zb = y + H["roof"], zw - .62; rim = y + 3.05; zc = zb - .38
    g.box(x - .90, x + .90, y + 2.90, y + 3.95, zb, zb + .03, "tw_white", "xXyYzZ", .004); f = zb - .002
    for a, b, c, d in ((-.90, .90, 2.90, 2.95), (-.90, .90, 3.90, 3.95), (-.90, -.85, 2.95, 3.90), (.85, .90, 2.95, 3.90), (-.30, .30, 3.05, 3.09), (-.30, .30, 3.46, 3.50), (-.30, -.26, 3.09, 3.46), (.26, .30, 3.09, 3.46)): g.poly([(x + b, y + c, f), (x + a, y + c, f), (x + a, y + d, f), (x + b, y + d, f)], "tw_rust" if c > 2.96 and d < 3.8 else "tw_darksteel")
    for s in (-.6, .6):
        g.tube([(x + s, yr, zw + .5), (x + s, y + 3.85, zw + .5)], .024, "tw_steel", 7); g.box(x + s - .12, x + s + .12, yr, yr + .012, zw + .38, zw + .62, "tw_darksteel", "xXYzZ")
        for h in (3.05, 3.80): g.tube([(x + s, y + h, zw + .55), (x + s, y + h, zb + .03)], .024, "tw_steel", 7)
        g.tube([(x + s, yr + .02, zw + .45), (x + s, y + 3.8, zb + .3)], .018, "tw_steel", 6)
    ring = [(x + .228 * math.cos(a), rim, zc + .228 * math.sin(a)) for a in np.arange(18) / 18 * 2 * math.pi]; g.tube(ring, .010, "tw_rust", 6, closed=True); g.box(x - .07, x + .07, rim - .06, rim + .02, zc + .22, zb, "tw_rust", "xXyYz")
    for i in range(12):
        a, b = i / 12 * 2 * math.pi, (i + .5) / 12 * 2 * math.pi; q = lambda t, r_, h: (x + r_ * math.cos(t), rim - h, zc + r_ * math.sin(t))
        for t in (b, 2 * a - b): g.tube([q(a, .226, .01), q(t, .185, .16), q(a if t == b else a - (b - a) * 0, .150, .30), q(t, .135, .42)], .0035, "tw_steel", 4, caps=False)


def helipad(g):
    H = L.HELIPAD; c = H["c"]; y = L.TOWERS[H["tower"]]["y"]; yt = y + H["h"]; oct_ = lambda r, yy: [V3(c[0] + r / math.cos(math.pi / 8) * math.cos(math.pi / 8 + k * math.pi / 4), yy, c[1] - r / math.cos(math.pi / 8) * math.sin(math.pi / 8 + k * math.pi / 4)) for k in range(8)]
    top, rim, low = oct_(H["r"], yt), oct_(H["r"], yt - .25), oct_(H["r"] - .5, y); g.poly(top, "tw_helipad")
    for k in range(8):
        j = (k + 1) % 8; g.poly([rim[k], rim[j], top[j], top[k]], "tw_sheet"); g.poly([low[k], low[j], oct_(H["r"] - .5, yt - .25)[j], oct_(H["r"] - .5, yt - .25)[k]], "tw_louver"); g.poly([oct_(H["r"] - .5, yt - .25)[k], oct_(H["r"] - .5, yt - .25)[j], rim[j], rim[k]], "tw_darksteel")
        for f in (.25, .75): p = top[k] * (1 - f) + top[j] * f; q = p + (V3(c[0], yt, c[1]) - p) * .05; g.tube([q + V3(0, 0, 0), q + V3(0, .05, 0)], [.10, .07], "tw_green", 8)
    e = .003                                                                                # markings: thin painted sheets following the roof
    ring = lambda r0, r1, mat, n=48: [g.poly([(c[0] + r0 * math.cos(a), yt + e, c[1] - r0 * math.sin(a)), (c[0] + r1 * math.cos(a), yt + e, c[1] - r1 * math.sin(a)), (c[0] + r1 * math.cos(b), yt + e, c[1] - r1 * math.sin(b)), (c[0] + r0 * math.cos(b), yt + e, c[1] - r0 * math.sin(b))], mat) for a, b in [(k * 2 * math.pi / n, (k + 1) * 2 * math.pi / n) for k in range(n)]]
    ring(5.0, 5.4, "tw_yellow"); ring(7.75, 7.95, "tw_white")
    for r in ((-1.35, -.85, -1.9, 1.9), (.85, 1.35, -1.9, 1.9), (-.85, .85, -.25, .25)): flat(g, (c[0] + r[0], c[0] + r[1], c[1] + r[2], c[1] + r[3]), yt + e, "tw_white")


def spire(g):
    """Lattice mast on the core: three legs that draw together, bracing, a smooth tip and two warning lights."""
    bx, bz, y = -35.0, -33.0, 11.0; lv = [(0, 1.5), (4, 1.3), (8, 1.1), (12, .9), (16, .72), (20, .55), (24, .40)]; leg = lambda i, k: V3(bx + lv[i][1] * math.cos(k * 2.094 + .5), y + lv[i][0], bz + lv[i][1] * math.sin(k * 2.094 + .5))
    for k in range(3):
        g.tube([leg(0, k), leg(6, k)], [.09, .06], "tw_steel", 6); b = leg(0, k); g.box(b[0] - .2, b[0] + .2, y, y + .06, b[2] - .2, b[2] + .2, "tw_darksteel", "xXYzZ", .01)
        for i in range(6): g.tube([leg(i, k), leg(i + 1, (k + 1) % 3)], .03, "tw_steel", 5, caps=False); g.tube([leg(i + 1, k), leg(i + 1, (k + 1) % 3)], .03, "tw_steel", 5, caps=False)
    g.tube([(bx, y + 23, bz), (bx, y + 30, bz), (bx, y + 38, bz), (bx, y + 44, bz)], [.34, .26, .15, .04], "tw_render", 12)
    for h in (24.3, 44.05): g.tube([(bx, y + h, bz), (bx, y + h + .25, bz)], [.14, .10], "tw_red", 8)
    for a in range(4): g.box(bx - .06 + .5 * math.cos(a * 1.57), bx + .06 + .5 * math.cos(a * 1.57), y + 18, y + 20.2, bz - .14 + .5 * math.sin(a * 1.57), bz + .14 + .5 * math.sin(a * 1.57), "tw_render", "xXyYzZ", .02)


def extras():
    """Stair on the party wall, sky bridge, pipe beam, window-cleaning crane with its cradle, podium."""
    g = Geo(); S = L.STAIR; xa, xb = S["x"]; n = round((S["y1"] - S["y0"]) / .2); dz, dy = (S["z1"] - S["z0"]) / n, (S["y1"] - S["y0"]) / n
    for i in range(n - 1): z = S["z0"] + dz * i; yy = S["y0"] + dy * (i + 1); g.box(xa + .04, xb - .04, yy - .035, yy, z + dz - .03, z, "tw_grating_solid", "yYZ", .004)
    for x in (xa + .02, xb - .02): g.beam((x, S["y0"] + .02, S["z0"] + .05), (x, S["y1"] - .12, S["z1"] + .05), .05, .26, "tw_darksteel", .006)
    r = (xa, xb, S["landing"], S["z1"]); flat(g, r, S["y1"], "tw_grating"); g.box(r[0], r[1], S["y1"] - .16, S["y1"] - .01, r[2], r[3], "tw_darksteel", "xXzZ", .006); g.box(r[0], r[1], S["y1"] - .012, S["y1"] - .01, r[2], r[3], "tw_darksteel", "Y")
    for z in (S["landing"] + .1, S["z1"] - .1): g.beam((xb - .05, S["y1"] - .15, z), (xa, S["y1"] - 1.3, z), .07, .07, "tw_darksteel", .006)
    rail = lambda h: [(xb - .03, S["y0"] + h, S["z0"]), (xb - .03, S["y1"] + h, S["z1"]), (xb - .03, S["y1"] + h, S["landing"] + .03), (xa + .03, S["y1"] + h, S["landing"] + .03)]
    for h, rr in ((1.0, .024), (.5, .014)): g.tube(rail(h), rr, "tw_steel", 6)
    for i in range(0, 9): f = i / 8; p = V3(xb - .03, S["y0"] + (S["y1"] - S["y0"]) * f, S["z0"] + (S["z1"] - S["z0"]) * f); g.tube([p, p + V3(0, 1.0, 0)], .02, "tw_steel", 6, caps=False)
    g.tube([(xb - .03, S["y1"], S["landing"] + .03), (xb - .03, S["y1"] + 1.0, S["landing"] + .03)], .02, "tw_steel", 6, caps=False)
    # sky bridge: glazed corridor in a steel truss, walkable roof with an upstand edge beam
    B = L.BRIDGE; x0, x1 = B["x"]; z0, z1 = B["z"]; y = B["y"]; d = B["depth"]
    h = B["hatch"]; gx0, gx1 = B["gap"]; fl = y - d + B["floor"]; cl = y - B["roof"]; hole = [h]
    for r in cells_of((x0, x1, z0, z1), hole): flat(g, r, y, "tw_sheet"); g.poly([(r[0], cl, r[2]), (r[1], cl, r[2]), (r[1], cl, r[3]), (r[0], cl, r[3])], "tw_cassette")
    for (ax, az), (bx, bz) in (((h[0], h[3]), (h[0], h[2])), ((h[0], h[2]), (h[1], h[2])), ((h[1], h[2]), (h[1], h[3])), ((h[1], h[3]), (h[0], h[3]))): g.poly([(ax, cl, az), (bx, cl, bz), (bx, y, bz), (ax, y, az)][::-1], "tw_sheet")
    g.box(x0, x1, y - d, fl, z0, z1, {"Y": "tw_checker", "*": "tw_sheet"}, "yYzZ")
    for z in (z0, z1):
        s = -1 if z == z0 else 1; lo, hi = sorted((z - s * .12, z)); g.box(x0, x1, cl, y, lo, hi, "tw_cassette", "yzZ"); g.box(x0, x1, y - .002, y + .006, lo, hi, "tw_yellow", "YzZ", .002); zz = z - s * .03; zi = z - s * .10; xe = gx0 if s > 0 else x1
        q = [(x0, fl, zz), (xe, fl, zz), (xe, cl, zz), (x0, cl, zz)]; g.poly(q if s > 0 else q[::-1], "tw_curtain", uv=[((p[0] - x0) / 6, (p[1] - cl) / 8) for p in (q if s > 0 else q[::-1])])
        q = [(x0, fl, zi), (xe, fl, zi), (xe, cl, zi), (x0, cl, zi)]; g.poly(q[::-1] if s > 0 else q, "tw_concrete")                     # inside: lining the crew painted
        if s > 0: g.box(xe - .05, xe + .05, fl, cl, zi, z, "tw_steel", "xXzZ", .006); g.box(xe, x1, fl, fl + .02, zi, z, "tw_steel", "YzZ", .004)
        for i in range(9):
            x = x0 + 12 * i / 8
            if x < xe + .01 or x > x1 - .1: g.beam((x, fl - .05, z + s * .05), (x, cl + .02, z + s * .05), .10, .10, "tw_render", .012)
            if i < 8 and x + 1.5 <= xe + .01: a, b = ((fl, cl) if i % 2 == 0 else (cl, fl)); g.tube([(x, a, z + s * .05), (x + 1.5, b, z + s * .05)], .05, "tw_render", 6, caps=False)
    for x, s in ((x0 + .01, 1), (x1 - .01, -1)): q = [(x, fl, z1), (x, fl, z0), (x, cl, z0), (x, cl, z1)]; g.poly(q if s > 0 else q[::-1], "tw_concrete")
    for x in (x0 + 2.5, x0 + 6, x0 + 9.5): g.box(x - .6, x + .6, cl - .04, cl - .001, -23.06, -22.94, "tw_tubelight", "xXyzZ")
    for x in (x0, x1): g.box(x - .2, x + .2, y - .012, y + .005, z0, z1, "tw_steel", "xXYzZ", .003)                                       # movement joints
    # second bridge far below, only to look at
    for yy, zc, xa2, xb2 in ((-38, 6, 42, 57),): g.box(xa2, xb2, yy, yy + 4, zc - 2, zc + 2, {"Y": "tw_sheet", "y": "tw_sheet", "*": "tw_curtain"}, "yYzZ")
    for name, (a, b, c, e, f, h), st in L.BEAMS:
        if st == "ledge":                                                                    # narrow service ledge with brackets
            g.box(a, b, e - .04, e, f, h, {"Y": "tw_checker", "*": "tw_steel"}, "xyYzZ", .004)
            for z in np.arange(f + .4, h, 2.0): g.beam((a + .06, e - .06, z), (b, c - .45, z), .05, .05, "tw_darksteel", .005); g.box(a + .03, b, e - .09, e - .04, z - .025, z + .025, "tw_darksteel", "xyzZ")
            continue
        if st == "ibeam": g.box(a, b, e - .03, e, f, h, "tw_steel", "xXyYzZ", .005); g.box(a, b, c, c + .03, f, h, "tw_steel", "xXyYzZ", .005); m = (a + b) / 2; g.box(m - .02, m + .02, c + .03, e - .03, f, h, "tw_steel", "xX"); g.box(a + .02, b - .02, e, e + .002, f + .2, h - .2, "tw_yellow", "Y")
        else:
            g.box(a, b, c, e - .02, f, h, "tw_sheet", "xXyzZ", .01); flat(g, (a, b, f, h), e, "tw_checker")
            for z in (f, h):
                for hh, rr in ((1.0, .025), (.5, .018)): g.tube([(a + .05, e + hh, z), (b - .05, e + hh, z)], rr, "tw_steel", 6)
                for x in np.linspace(a + .05, b - .05, 5): g.tube([(x, e - .1, z), (x, e + 1.0, z)], .022, "tw_steel", 6, caps=False)
                g.box(a, b, e, e + .15, z - .012, z + .012, "tw_yellow", "xXYzZ")
            for x in (a + .7, b - .7):                                                       # stirrups and ropes up to the jib
                for z in (f, h): g.tube([(x, e + .2, z), (x, e + 2.3, 11.0)], .025, "tw_steel", 6, caps=False)
                g.tube([(x, e + 2.3, 11.0), (x, 4.9, 11.0)], .012, "tw_darksteel", 5, caps=False)
    yD = L.TOWERS["D"]["y"]; cx, cz = 38.0, 16.6                                               # crane (BMU) on the plant terrace
    g.box(cx - 1.5, cx + 1.5, yD + .30, yD + 1.9, cz - 1.0, cz + 1.0, "tw_render", "xXyYzZ", .05); g.box(cx - 1.52, cx + .2, yD + .9, yD + 1.5, cz - 1.02, cz + 1.02, "tw_louver", "xzZ")
    for z in (cz - .8, cz + .8):
        g.box(cx - 2.6, cx + 2.6, yD, yD + .12, z - .06, z + .06, "tw_steel", "xXYzZ", .01)
        for x in (cx - 1.1, cx + 1.1): g.tube([(x, yD + .28, z - .1), (x, yD + .28, z + .1)], .17, "tw_darksteel", 12)
    foot, tip = L.JIB; m = V3(*foot) * .88 + V3(*tip) * .12; g.tube([(m[0], yD + 1.9, m[2] + .0), (m[0], m[1] - .1, m[2])], .22, "tw_render", 12); g.beam(foot, tip, .32, .32, "tw_render", .03); g.box(foot[0] - 1.0, foot[0] + .1, foot[1] - .45, foot[1] + .15, foot[2] + .0, foot[2] + .9, "tw_darksteel", ch=.04); g.beam((46.2, tip[1] - .30, 11), (52.5, tip[1] - .30, 11), .18, .22, "tw_render", .02)
    d = V3(*tip) - V3(*foot); u = d / np.linalg.norm(d); w = np.cross((0, 1, 0), u); w /= np.linalg.norm(w); top = np.cross(u, w); [g.beam(V3(*foot) + d * f + top * .158 - w * .10, V3(*foot) + d * f + top * .158 + w * .10, .10, .008, "tw_yellow", up=top) for f in np.arange(.08, .97, .04)]
    # podium: the towers stand on one base block
    a, b, c, d, t = L.PODIUM; st = L.STREET
    flat(g, (a, b, c, d), t, "tw_gravel")
    for p, n_ in (([(a, d), (b, d)], 0), ([(b, d), (b, c)], 0), ([(b, c), (a, c)], 0), ([(a, c), (a, d)], 0)): (xa, za), (xb, zb) = p; w = math.hypot(xb - xa, zb - za); g.poly([(xa, st, za), (xb, st, zb), (xb, t, zb), (xa, t, za)], "tw_curtain", uv=[(0, 0), (w / 6, 0), (w / 6, (t - st) / 8), (0, (t - st) / 8)])
    return g


if __name__ == "__main__":
    names = sys.argv[1:] or [*L.TOWERS, "extras"]; total = 0
    import tower_wear
    for n in names:
        g = extras() if n == "extras" else tower(n)
        if n != "extras": tower_wear.apply(g, n)
        total += g.export("tw_" + n)
    print("total", total)
