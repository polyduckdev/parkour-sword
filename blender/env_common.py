"""Shared helpers for the environment model scripts (env_*.py).

Everything is built from CLOSED solids (boxes, prisms, cylinders, lathes) collected in a MeshBuilder,
so nothing is see-through with backface culling.  The builder keeps a part id per face so we can
self-check: closed + outward-facing parts, coplanar same-facing overlaps (z-fighting) and floating parts.
"""
import bpy, bmesh, math, os, random
import numpy as np
from mathutils import Vector
from mathutils.geometry import tessellate_polygon

BASE = "/home/claude/game"
BL = BASE + "/blender"
OUT = BL + "/out_env"
REN = BL + "/renders/env"
MODELS = BASE + "/assets/models"
TEX = OUT + "/tex"
for _d in (OUT, REN, MODELS, TEX):
    os.makedirs(_d, exist_ok=True)

COL_SUFFIX = "-convcolonly"


# ----------------------------------------------------------------------------- transforms
def T(x=0.0, y=0.0, z=0.0):
    m = np.eye(4)
    m[:3, 3] = (x, y, z)
    return m


def R(axis, deg):
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    m = np.eye(4)
    if axis == 'x':
        m[1, 1], m[1, 2], m[2, 1], m[2, 2] = c, -s, s, c
    elif axis == 'y':
        m[0, 0], m[0, 2], m[2, 0], m[2, 2] = c, s, -s, c
    else:
        m[0, 0], m[0, 1], m[1, 0], m[1, 1] = c, -s, s, c
    return m


def S(x=1.0, y=1.0, z=1.0):
    m = np.eye(4)
    m[0, 0], m[1, 1], m[2, 2] = x, y, z
    return m


def xform(M, V):
    V = np.asarray(V, dtype=float).reshape(-1, 3)
    if M is None:
        return V.copy()
    return V @ M[:3, :3].T + M[:3, 3]


def frame(origin, xaxis, yaxis, zaxis):
    """4x4 from an origin and three axis vectors (columns)."""
    m = np.eye(4)
    m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3] = xaxis, yaxis, zaxis, origin
    return m


# ----------------------------------------------------------------------------- textures
# ----------------------------------------------------------------------------- materials
MAT_UV = {}   # material name -> ('world', metres) | ('local', metres)


_IMG = {}


def load_img(path, non_color=False):
    if path in _IMG:
        return _IMG[path]
    img = bpy.data.images.load(path)
    img.name = os.path.splitext(os.path.basename(path))[0]
    if non_color:
        img.colorspace_settings.name = 'Non-Color'
    img.pack()
    _IMG[path] = img
    return img


def _gltf_output_group():
    ng = bpy.data.node_groups.get("glTF Material Output")
    if ng is None:
        ng = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
        ng.interface.new_socket(name="Occlusion", in_out='INPUT', socket_type='NodeSocketFloat')
        ng.nodes.new("NodeGroupInput")
    return ng


MAT_SET = {}   # material name -> texture set name (for height_maps.json)


def make_mat(name, color, rough=0.8, metal=0.0, pbr=None, uv=None, alpha=1.0, emit=None, emit_strength=1.0,
             color_key="color", use_color=True):
    """Principled material. pbr = texture set name (env_tex): base colour texture * color factor,
    normal map, ORM (occlusion/roughness/metallic) -> exported by glTF."""
    m = bpy.data.materials.get(name)
    if m is not None:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.use_backface_culling = True          # -> glTF doubleSided = false (game culls back faces)
    nt = m.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    col = (color[0], color[1], color[2], 1.0)
    bsdf.inputs["Base Color"].default_value = col
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    m.diffuse_color = col
    if alpha < 1.0:
        bsdf.inputs["Alpha"].default_value = alpha
        try:
            m.surface_render_method = 'BLENDED'
        except Exception:
            pass
    if emit is not None:
        bsdf.inputs["Emission Color"].default_value = (emit[0], emit[1], emit[2], 1.0)
        bsdf.inputs["Emission Strength"].default_value = emit_strength
    if pbr is not None:
        import env_tex
        st = env_tex.SETS[pbr]
        f = st["files"]
        if use_color:
            tn = nt.nodes.new("ShaderNodeTexImage")
            tn.image = load_img(f[color_key])
            tn.location = (-700, 400)
            mix = nt.nodes.new("ShaderNodeMix")
            mix.data_type = 'RGBA'
            mix.blend_type = 'MULTIPLY'
            mix.location = (-350, 400)
            mix.inputs[0].default_value = 1.0
            nt.links.new(tn.outputs["Color"], mix.inputs[6])
            mix.inputs[7].default_value = col
            nt.links.new(mix.outputs[2], bsdf.inputs["Base Color"])
        nn = nt.nodes.new("ShaderNodeTexImage")
        nn.image = load_img(f["normal"], True)
        nn.location = (-700, -300)
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.location = (-350, -300)
        nt.links.new(nn.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
        on = nt.nodes.new("ShaderNodeTexImage")
        on.image = load_img(f["orm"], True)
        on.location = (-700, 50)
        sep = nt.nodes.new("ShaderNodeSeparateColor")
        sep.location = (-350, 50)
        nt.links.new(on.outputs["Color"], sep.inputs[0])
        nt.links.new(sep.outputs[1], bsdf.inputs["Roughness"])
        nt.links.new(sep.outputs[2], bsdf.inputs["Metallic"])
        grp = nt.nodes.new("ShaderNodeGroup")
        grp.node_tree = _gltf_output_group()
        grp.location = (0, -400)
        nt.links.new(sep.outputs[0], grp.inputs["Occlusion"])
        MAT_UV[name] = uv or ('local', st["uv_m"])
        MAT_SET[name] = pbr
    return m


def lerp3(a, b, t):
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))


def srgb(r, g, b):
    """0-255 sRGB -> linear tuple"""
    def f(c):
        c /= 255.0
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    return (f(r), f(g), f(b))


# ----------------------------------------------------------------------------- geometry primitives
def newell(P):
    n = np.zeros(3)
    k = len(P)
    for i in range(k):
        a, b = P[i], P[(i + 1) % k]
        n[0] += (a[1] - b[1]) * (a[2] + b[2])
        n[1] += (a[2] - b[2]) * (a[0] + b[0])
        n[2] += (a[0] - b[0]) * (a[1] + b[1])
    return n


def orient_convex(V, F):
    c = V.mean(0)
    out = []
    for f in F:
        P = V[list(f)]
        if np.dot(newell(P), P.mean(0) - c) < 0:
            f = list(f)[::-1]
        out.append(tuple(f))
    return out


def cbox_geo(hx, hy, hz, b=0.0):
    """chamfered box centred at origin. returns V, F, kinds"""
    b = min(b, hx * 0.49, hy * 0.49, hz * 0.49)
    V = []; idx = {}
    for sx in (-1, 1):
        for sy in (-1, 1):
            for sz in (-1, 1):
                if b > 0:
                    idx[(sx, sy, sz, 'x')] = len(V); V.append((sx * hx, sy * (hy - b), sz * (hz - b)))
                    idx[(sx, sy, sz, 'y')] = len(V); V.append((sx * (hx - b), sy * hy, sz * (hz - b)))
                    idx[(sx, sy, sz, 'z')] = len(V); V.append((sx * (hx - b), sy * (hy - b), sz * hz))
                else:
                    i = len(V); V.append((sx * hx, sy * hy, sz * hz))
                    for a in 'xyz':
                        idx[(sx, sy, sz, a)] = i
    ring = ((-1, -1), (1, -1), (1, 1), (-1, 1))
    F = []; K = []
    for s in (-1, 1):
        sg = '+' if s > 0 else '-'
        F.append([idx[(s, a, c, 'x')] for a, c in ring]); K.append(sg + 'x')
        F.append([idx[(a, s, c, 'y')] for a, c in ring]); K.append(sg + 'y')
        F.append([idx[(a, c, s, 'z')] for a, c in ring]); K.append(sg + 'z')
    if b > 0:
        for p, q in ring:
            F.append([idx[(p, q, -1, 'x')], idx[(p, q, 1, 'x')], idx[(p, q, 1, 'y')], idx[(p, q, -1, 'y')]]); K.append('bev')
            F.append([idx[(p, -1, q, 'x')], idx[(p, 1, q, 'x')], idx[(p, 1, q, 'z')], idx[(p, -1, q, 'z')]]); K.append('bev')
            F.append([idx[(-1, p, q, 'y')], idx[(1, p, q, 'y')], idx[(1, p, q, 'z')], idx[(-1, p, q, 'z')]]); K.append('bev')
        for sx in (-1, 1):
            for sy in (-1, 1):
                for sz in (-1, 1):
                    F.append([idx[(sx, sy, sz, 'x')], idx[(sx, sy, sz, 'y')], idx[(sx, sy, sz, 'z')]]); K.append('bev')
    V = np.array(V, float)
    F = orient_convex(V, F)
    return V, F, K


def poly_area2(poly):
    a = 0.0
    n = len(poly)
    for i in range(n):
        x0, y0 = poly[i]; x1, y1 = poly[(i + 1) % n]
        a += x0 * y1 - x1 * y0
    return a


def prism_geo(poly, h0, h1):
    """extrude 2D polygon (x,y) from z=h0 to z=h1 (may be concave). kinds: 'cap0','cap1','side'"""
    poly = [tuple(p) for p in poly]
    if poly_area2(poly) < 0:
        poly = poly[::-1]
    if h1 < h0:
        h0, h1 = h1, h0
    n = len(poly)
    V = [(x, y, h0) for x, y in poly] + [(x, y, h1) for x, y in poly]
    F = [tuple(range(n - 1, -1, -1)), tuple(range(n, 2 * n))]
    K = ['cap0', 'cap1']
    for i in range(n):
        j = (i + 1) % n
        F.append((i, j, n + j, n + i)); K.append('side')
    return np.array(V, float), F, K


def cyl_geo(r0, r1, h, n=12, z0=0.0):
    """frustum along +Z from z0 to z0+h (r0 bottom, r1 top). kinds 'cap0','cap1','side'"""
    V = []
    for k in range(n):
        a = 2 * math.pi * k / n
        V.append((r0 * math.cos(a), r0 * math.sin(a), z0))
    for k in range(n):
        a = 2 * math.pi * k / n
        V.append((r1 * math.cos(a), r1 * math.sin(a), z0 + h))
    F = [tuple(range(n - 1, -1, -1)), tuple(range(n, 2 * n))]
    K = ['cap0', 'cap1']
    for i in range(n):
        j = (i + 1) % n
        F.append((i, j, n + j, n + i)); K.append('side')
    return np.array(V, float), F, K


def lathe_geo(profile, n=16):
    """revolve profile [(r,z),...] (bottom to top) around Z. r==0 ends become poles, otherwise capped."""
    V = []; rings = []
    for (r, z) in profile:
        if r <= 1e-9:
            rings.append([len(V)]); V.append((0, 0, z))
        else:
            ring = []
            for k in range(n):
                a = 2 * math.pi * k / n
                ring.append(len(V)); V.append((r * math.cos(a), r * math.sin(a), z))
            rings.append(ring)
    F = []; K = []
    for a, b in zip(rings[:-1], rings[1:]):
        for i in range(n):
            j = (i + 1) % n
            if len(a) == 1 and len(b) == 1:
                continue
            if len(a) == 1:
                F.append((a[0], b[j], b[i]))
            elif len(b) == 1:
                F.append((a[i], a[j], b[0]))
            else:
                F.append((a[i], a[j], b[j], b[i]))
            K.append('side')
    if len(rings[0]) > 1:
        F.append(tuple(rings[0][::-1])); K.append('cap0')
    if len(rings[-1]) > 1:
        F.append(tuple(rings[-1])); K.append('cap1')
    return np.array(V, float), F, K


def text_geo(body, size, depth):
    """Text as welded mesh in the XY plane (reads left-to-right along +X, up = +Y), z in [-depth/2, depth/2]."""
    cu = bpy.data.curves.new("tmp_txt", 'FONT')
    cu.body = body
    cu.size = size
    cu.extrude = depth / 2
    cu.align_x = 'CENTER'
    cu.align_y = 'CENTER'
    cu.resolution_u = 3
    ob = bpy.data.objects.new("tmp_txt", cu)
    bpy.context.scene.collection.objects.link(ob)
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=1e-6)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    V = np.array([v.co[:] for v in bm.verts], float)
    F = [tuple(v.index for v in f.verts) for f in bm.faces]
    bm.free()
    bpy.data.meshes.remove(me)
    bpy.data.objects.remove(ob, do_unlink=True)
    bpy.data.curves.remove(cu)
    return V, F



def aim(p0, p1):
    """matrix mapping local +Z onto p0->p1 (origin at p0); returns (M, length)"""
    p0 = np.array(p0, float); p1 = np.array(p1, float)
    d = p1 - p0
    L = float(np.linalg.norm(d))
    z = d / L
    ref = np.array((0, 0, 1.0)) if abs(z[2]) < 0.95 else np.array((1.0, 0, 0))
    x = np.cross(ref, z); x /= np.linalg.norm(x)
    y = np.cross(z, x)
    return frame(p0, x, y, z), L


def tube_geo(P, r, ns=8, closed=True):
    """tube along points P (parallel-transport frames). r: float or per-point list."""
    P = np.array(P, float)
    n = len(P)
    rr = np.full(n, r, float) if np.isscalar(r) else np.array(r, float)
    tang = []
    for i in range(n):
        if closed:
            t = P[(i + 1) % n] - P[(i - 1) % n]
        else:
            t = P[min(i + 1, n - 1)] - P[max(i - 1, 0)]
        tang.append(t / np.linalg.norm(t))
    t0 = tang[0]
    ref = np.array((0, 0, 1.0)) if abs(t0[2]) < 0.9 else np.array((1.0, 0, 0))
    nrm = np.cross(t0, ref); nrm /= np.linalg.norm(nrm)
    norms = [nrm]
    for i in range(1, n):
        v = norms[-1] - np.dot(norms[-1], tang[i]) * tang[i]
        norms.append(v / np.linalg.norm(v))
    twist = 0.0
    if closed:
        v = norms[-1] - np.dot(norms[-1], t0) * t0
        v /= np.linalg.norm(v)
        b0 = np.cross(t0, norms[0])
        twist = math.atan2(float(np.dot(v, b0)), float(np.dot(v, norms[0])))
    V = []
    for i in range(n):
        b = np.cross(tang[i], norms[i])
        a0 = -twist * i / n
        for k in range(ns):
            a = a0 + 2 * math.pi * k / ns
            V.append(P[i] + rr[i] * (math.cos(a) * norms[i] + math.sin(a) * b))
    F = []
    K = []
    segs = n if closed else n - 1
    for i in range(segs):
        i2 = (i + 1) % n
        for k in range(ns):
            k2 = (k + 1) % ns
            F.append((i * ns + k, i * ns + k2, i2 * ns + k2, i2 * ns + k)); K.append('side')
    if not closed:
        F.append(tuple(range(ns - 1, -1, -1))); K.append('cap0')
        F.append(tuple((n - 1) * ns + k for k in range(ns))); K.append('cap1')
    return np.array(V, float), F, K


def ring_geo(profile, n=24):
    """revolve a CLOSED profile polygon [(r,z),...] (counter-clockwise in the r-z plane) around Z -> torus-like solid."""
    if poly_area2(profile) < 0:
        profile = profile[::-1]
    m = len(profile)
    V = []
    for k in range(n):
        a = 2 * math.pi * k / n
        for (r, z) in profile:
            V.append((r * math.cos(a), r * math.sin(a), z))
    F = []
    for k in range(n):
        k2 = (k + 1) % n
        for j in range(m):
            j2 = (j + 1) % m
            F.append((k * m + j, k2 * m + j, k2 * m + j2, k * m + j2))
    return np.array(V, float), F


def spike_geo(r, L):
    V = np.array([(r, 0, 0), (-r * 0.5, r * 0.866, 0), (-r * 0.5, -r * 0.866, 0), (0, 0, L)], float)
    F = orient_convex(V, [(0, 1, 2), (0, 1, 3), (1, 2, 3), (2, 0, 3)])
    return V, F


# ----------------------------------------------------------------------------- mesh builder
class MB:
    def __init__(self, name, seed=0):
        self.name = name
        self.V = []          # list of np arrays (world)
        self.nv = 0
        self.F = []          # tuples of global indices
        self.FM = []         # material name per face
        self.FS = []         # smooth flag
        self.FUV = []        # list of uv tuples per face
        self.FP = []         # part id per face
        self.parts = []      # (name, v_start, v_end, f_start, f_end)
        self.rng = random.Random(seed)

    # -- core
    def add(self, V, F, mat, M=None, kinds=None, smooth=False, name="part", grain=None, recalc=False, uvfn=None, uvs=None):
        Vl = np.asarray(V, float).reshape(-1, 3)
        Vw = xform(M, Vl)
        if M is not None and np.linalg.det(M[:3, :3]) < 0:
            F = [tuple(f)[::-1] for f in F]
        if recalc:
            F = _recalc(Vw, F)
        pid = len(self.parts)
        f0 = len(self.F)
        ext = Vl.max(0) - Vl.min(0)
        if grain is None:
            grain = int(np.argmax(ext))
        uoff = (self.rng.random(), self.rng.random())
        for fi, f in enumerate(F):
            k = kinds[fi] if kinds else None
            if isinstance(mat, dict):
                mname = mat.get(k, mat.get('default'))
            else:
                mname = mat
            sm = smooth.get(k, smooth.get('default', False)) if isinstance(smooth, dict) else smooth
            mode = MAT_UV.get(mname)
            if uvs is not None:
                uv = list(uvs[fi])
            elif uvfn is not None:
                uv = [tuple(uvfn(Vl[i], Vw[i], k)) for i in f]
            elif mode is None:
                uv = [(0.0, 0.0)] * len(f)
            elif mode[0] == 'world':
                P = Vw[list(f)]
                nrm = newell(P)
                a = int(np.argmax(np.abs(nrm)))
                b, c = [(1, 2), (0, 2), (0, 1)][a]
                s = 1.0 / mode[1]
                uv = [(p[b] * s, p[c] * s) for p in P]
            else:
                P = Vl[list(f)]
                nrm = newell(P)
                a = int(np.argmax(np.abs(nrm)))
                oth = [i for i in range(3) if i != a]
                if grain in oth:
                    ua, va = grain, [i for i in oth if i != grain][0]
                else:
                    ua, va = oth
                s = 1.0 / mode[1]
                uv = [(p[ua] * s + uoff[0], p[va] * s + uoff[1]) for p in P]
            self.F.append(tuple(int(i) + self.nv for i in f))
            self.FM.append(mname)
            self.FS.append(bool(sm))
            self.FUV.append(uv)
            self.FP.append(pid)
        self.parts.append((name, self.nv, self.nv + len(Vw), f0, len(self.F)))
        self.V.append(Vw)
        self.nv += len(Vw)
        return pid

    # -- primitives
    def box(self, lo, hi, mat, bevel=0.0, M=None, name="box", **kw):
        lo = np.array(lo, float); hi = np.array(hi, float)
        c = (lo + hi) / 2; h = np.abs(hi - lo) / 2
        V, F, K = cbox_geo(h[0], h[1], h[2], bevel)
        M2 = T(*c) if M is None else M @ T(*c)
        return self.add(V, F, mat, M2, K, name=name, **kw)

    def obox(self, center, size, mat, bevel=0.0, rot=None, name="obox", **kw):
        """box by centre/size with optional rotation matrix (applied about the centre)."""
        V, F, K = cbox_geo(size[0] / 2, size[1] / 2, size[2] / 2, bevel)
        M = T(*center)
        if rot is not None:
            M = M @ rot
        return self.add(V, F, mat, M, K, name=name, **kw)

    def prism(self, poly, h0, h1, mat, plane='xy', M=None, name="prism", **kw):
        """plane 'xy': poly=(x,y) extruded along z. 'yz': poly=(y,z) along x. 'xz': poly=(x,z) along y."""
        V, F, K = prism_geo(poly, h0, h1)
        if plane == 'yz':      # local (x,y,z) -> world (z, x, y)
            P = np.array([[0, 0, 1, 0], [1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 0, 1]], float)
        elif plane == 'xz':    # local (x,y,z) -> world (x, -z, y)  (det +1)
            P = np.array([[1, 0, 0, 0], [0, 0, -1, 0], [0, 1, 0, 0], [0, 0, 0, 1]], float)
            V[:, 2] *= -1      # so that h values are world y
            F = [tuple(f)[::-1] for f in F]
        else:
            P = np.eye(4)
        M2 = P if M is None else M @ P
        return self.add(V, F, mat, M2, K, name=name, **kw)

    def cyl(self, r0, r1, h, mat, n=12, M=None, name="cyl", smooth=None, **kw):
        V, F, K = cyl_geo(r0, r1, h, n)
        if smooth is None:
            smooth = {'side': n >= 10, 'default': False}
        return self.add(V, F, mat, M, K, name=name, smooth=smooth, **kw)

    def lathe(self, profile, mat, n=16, M=None, name="lathe", smooth=None, **kw):
        V, F, K = lathe_geo(profile, n)
        if smooth is None:
            smooth = {'side': True, 'default': False}
        return self.add(V, F, mat, M, K, name=name, smooth=smooth, **kw)

    def text(self, body, size, depth, mat, M=None, name="text"):
        V, F = text_geo(body, size, depth)
        return self.add(V, F, mat, M, None, name=name)

    def tube(self, P, r, mat, ns=8, closed=True, M=None, name="tube", smooth=True, **kw):
        V, F, K = tube_geo(P, r, ns, closed)
        return self.add(V, F, mat, M, K, name=name, smooth={'side': smooth, 'default': False}, **kw)

    def ring(self, profile, mat, n=24, M=None, name="ring", smooth=True, **kw):
        V, F = ring_geo(profile, n)
        return self.add(V, F, mat, M, None, name=name, smooth=smooth, **kw)

    def spike(self, p0, direction, L, r, mat, name="straw"):
        d = np.array(direction, float)
        M, _ = aim(p0, np.array(p0, float) + d)
        V, F = spike_geo(r, L)
        return self.add(V, F, mat, M, None, name=name)

    def rod(self, p0, p1, r, mat, n=8, r1=None, name="rod", **kw):
        M, L = aim(p0, p1)
        return self.cyl(r, r if r1 is None else r1, L, mat, n=n, M=M, name=name, **kw)

    # -- output
    def verts(self):
        return np.concatenate(self.V, 0) if self.V else np.zeros((0, 3))

    def tri_count(self):
        return sum(len(f) - 2 for f in self.F)

    def to_object(self, objname=None, collection=None):
        objname = objname or self.name
        me = bpy.data.meshes.new(objname)
        V = self.verts()
        me.from_pydata(V.tolist(), [], self.F)
        names = []
        for m in self.FM:
            if m not in names:
                names.append(m)
        for n in names:
            mat = bpy.data.materials.get(n)
            if mat is None:
                raise RuntimeError(f"material {n} missing")
            me.materials.append(mat)
        mi = {n: i for i, n in enumerate(names)}
        me.polygons.foreach_set("material_index", [mi[m] for m in self.FM])
        me.polygons.foreach_set("use_smooth", self.FS)
        uvl = me.uv_layers.new(name="UVMap")
        flat = []
        for uv in self.FUV:
            for u, v in uv:
                flat.extend((u, v))
        uvl.data.foreach_set("uv", flat)
        me.update()
        me.validate()
        ob = bpy.data.objects.new(objname, me)
        (collection or bpy.context.scene.collection).objects.link(ob)
        return ob


def _recalc(V, F):
    bm = bmesh.new()
    vs = [bm.verts.new(v) for v in V]
    for f in F:
        try:
            bm.faces.new([vs[i] for i in f])
        except ValueError:
            pass
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    out = [tuple(v.index for v in f.verts) for f in bm.faces]
    bm.free()
    return out


# ----------------------------------------------------------------------------- collision helpers
def col_box(name, lo, hi, M=None, collection=None):
    lo = np.array(lo, float); hi = np.array(hi, float)
    c = (lo + hi) / 2; h = np.abs(hi - lo) / 2
    V, F, _ = cbox_geo(h[0], h[1], h[2], 0.0)
    M2 = T(*c) if M is None else M @ T(*c)
    return col_mesh(name, xform(M2, V), F, collection)


def col_hull(name, pts, collection=None):
    bm = bmesh.new()
    for p in pts:
        bm.verts.new(p)
    bmesh.ops.convex_hull(bm, input=bm.verts)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    V = [v.co[:] for v in bm.verts]
    F = [tuple(v.index for v in f.verts) for f in bm.faces]
    bm.free()
    return col_mesh(name, V, F, collection)


def col_mesh(name, V, F, collection=None):
    full = name + COL_SUFFIX
    me = bpy.data.meshes.new(full)
    me.from_pydata([tuple(map(float, v)) for v in V], [], [tuple(f) for f in F])
    me.update()
    ob = bpy.data.objects.new(full, me)
    (collection or bpy.context.scene.collection).objects.link(ob)
    ob.hide_render = True
    ob.display_type = 'WIRE'
    return ob


def new_collection(name):
    c = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(c)
    return c


# ----------------------------------------------------------------------------- self checks
def _face_tris(V, f):
    if len(f) == 3:
        return [f]
    if len(f) == 4:
        return [(f[0], f[1], f[2]), (f[0], f[2], f[3])]
    tess = tessellate_polygon([[Vector(V[i]) for i in f]])
    return [(f[a], f[b], f[c]) for a, b, c in tess]


def check_closed(mb, verbose=True):
    """every part must be a closed, consistently oriented, outward-facing shell."""
    V = mb.verts()
    bad = []
    for (name, v0, v1, f0, f1) in mb.parts:
        edges = {}
        vol = 0.0
        for f in mb.F[f0:f1]:
            k = len(f)
            for i in range(k):
                a, b = f[i], f[(i + 1) % k]
                edges[(a, b)] = edges.get((a, b), 0) + 1
            for t in _face_tris(V, f):
                p0, p1, p2 = V[t[0]], V[t[1]], V[t[2]]
                vol += np.dot(p0, np.cross(p1, p2)) / 6.0
        ok = all(c == 1 for c in edges.values()) and all((b, a) in edges for (a, b) in edges)
        if not ok:
            bad.append((name, "open/non-manifold"))
        elif vol <= 0:
            bad.append((name, f"inverted (vol={vol:.5f})"))
    if verbose:
        print(f"[closed] {mb.name}: {len(mb.parts)} parts, bad={len(bad)}")
        for b in bad[:20]:
            print("   BAD", b)
    return bad


def _tri2d_overlap(A, B):
    """penetration depth of two 2D triangles (0 if separated)"""
    depth = 1e9
    for P in (A, B):
        for i in range(3):
            e = P[(i + 1) % 3] - P[i]
            n = np.array((-e[1], e[0]))
            ln = math.hypot(n[0], n[1])
            if ln < 1e-12:
                continue
            n /= ln
            a = A @ n; b = B @ n
            ov = min(a.max(), b.max()) - max(a.min(), b.min())
            if ov <= 0:
                return 0.0
            depth = min(depth, ov)
    return depth


def check_zfight(mb, tol_d=3e-4, min_depth=2e-3, verbose=True, max_report=40, skip_ground_down=False):
    """coplanar, same-facing, overlapping faces of DIFFERENT parts (z-fighting candidates)."""
    V = mb.verts()
    groups = {}
    for fi, f in enumerate(mb.F):
        pid = mb.FP[fi]
        for t in _face_tris(V, f):
            P = V[list(t)]
            n = np.cross(P[1] - P[0], P[2] - P[0])
            ln = np.linalg.norm(n)
            if ln < 1e-10:
                continue
            n /= ln
            d = float(n @ P[0])
            if skip_ground_down and n[2] < -0.999 and abs(d) < 1e-3:
                continue
            key = (round(float(n[0]), 3) + 0.0, round(float(n[1]), 3) + 0.0, round(float(n[2]), 3) + 0.0)
            groups.setdefault(key, []).append((d, pid, P, n))
    issues = {}
    for key, lst in groups.items():
        if len(lst) < 2:
            continue
        lst.sort(key=lambda x: x[0])
        i = 0
        while i < len(lst):
            j = i + 1
            while j < len(lst) and lst[j][0] - lst[j - 1][0] < tol_d:
                j += 1
            cl = lst[i:j]
            i = j
            if len(cl) < 2 or len({c[1] for c in cl}) < 2:
                continue
            n = cl[0][3]
            a = int(np.argmax(np.abs(n)))
            oth = [k for k in range(3) if k != a]
            P2 = np.array([c[2][:, oth] for c in cl])      # m x 3 x 2
            pids = np.array([c[1] for c in cl])
            lo = P2.min(1); hi = P2.max(1)
            m = len(cl)
            for p in range(m - 1):
                mask = (pids[p + 1:] != pids[p]) & (lo[p + 1:, 0] < hi[p, 0] - min_depth) & (hi[p + 1:, 0] > lo[p, 0] + min_depth) \
                       & (lo[p + 1:, 1] < hi[p, 1] - min_depth) & (hi[p + 1:, 1] > lo[p, 1] + min_depth)
                for q in np.nonzero(mask)[0] + p + 1:
                    dep = _tri2d_overlap(P2[p], P2[q])
                    if dep > min_depth:
                        k2 = (min(pids[p], pids[q]), max(pids[p], pids[q]))
                        if k2 not in issues or issues[k2][0] < dep:
                            issues[k2] = (dep, key, float(cl[0][0]))
    if verbose:
        print(f"[zfight] {mb.name}: {len(issues)} coplanar same-facing overlapping part pairs")
        grp = {}
        for (a, b), (dep, key, d) in issues.items():
            k = tuple(sorted((mb.parts[a][0], mb.parts[b][0])))
            g = grp.setdefault(k, [0, 0.0, key, d])
            g[0] += 1
            if dep > g[1]:
                g[1], g[2], g[3] = dep, key, d
        for k, g in sorted(grp.items(), key=lambda kv: -kv[1][1])[:max_report]:
            print(f"   ZFIGHT {k[0]} <-> {k[1]} x{g[0]} maxdepth={g[1]:.4f} n={g[2]} d={g[3]:.4f}")
    return issues


def check_floating(mb, eps=5e-4, verbose=True, ground=2e-3):
    """parts whose bounding box touches neither the ground nor (transitively) a grounded part."""
    V = mb.verts()
    n = len(mb.parts)
    lo = np.array([V[p[1]:p[2]].min(0) for p in mb.parts])
    hi = np.array([V[p[1]:p[2]].max(0) for p in mb.parts])
    parent = list(range(n))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a
    for i in range(n - 1):
        m = np.all((lo[i + 1:] <= hi[i] + eps) & (hi[i + 1:] >= lo[i] - eps), axis=1)
        for j in np.nonzero(m)[0] + i + 1:
            ra, rb = find(i), find(int(j))
            if ra != rb:
                parent[ra] = rb
    grounded = {find(i) for i in range(n) if lo[i][2] <= ground}
    fl = [mb.parts[i][0] for i in range(n) if find(i) not in grounded]
    if verbose:
        print(f"[floating] {mb.name}: {len(fl)} parts not connected to the ground (bbox test)")
        for f in fl[:20]:
            print("   FLOATING", f)
    return fl


def check_all(mb, **kw):
    a = check_closed(mb)
    b = check_zfight(mb, **kw)
    c = check_floating(mb)
    V = mb.verts()
    print(f"[stats] {mb.name}: tris={mb.tri_count()} bbox=({V.min(0).round(3).tolist()} .. {V.max(0).round(3).tolist()})")
    return a, b, c


# ----------------------------------------------------------------------------- export / preview
def export_glb(name, objs):
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs:
        o.hide_set(False)
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    final = f"{MODELS}/{name}.glb"
    path = f"{OUT}/{name}.glb"      # write aside, then move atomically (Godot may be importing)
    bpy.ops.export_scene.gltf(filepath=path, export_format='GLB', use_selection=True,
                              export_apply=True, export_yup=True,
                              export_image_format='JPEG', export_jpeg_quality=90)
    bpy.ops.object.select_all(action='DESELECT')
    import shutil
    shutil.copyfile(path, final + '.part')
    os.replace(final + '.part', final)
    return final


def preview_backface_magenta():
    """PREVIEW ONLY (call after export/save): back faces glow magenta in Cycles, emulating what
    backface culling would reveal (a visible magenta patch = a surface seen from its culled side)."""
    for m in bpy.data.materials:
        if not m.use_nodes or m.get("_bf") or m.name in ("glass",):
            continue
        nt = m.node_tree
        out = next((n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL'), None)
        if out is None or not out.inputs[0].links:
            continue
        src = out.inputs[0].links[0].from_socket
        geo = nt.nodes.new("ShaderNodeNewGeometry")
        em = nt.nodes.new("ShaderNodeEmission")
        em.inputs[0].default_value = (1, 0, 1, 1)
        em.inputs[1].default_value = 3.0
        mix = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(geo.outputs["Backfacing"], mix.inputs[0])
        nt.links.new(src, mix.inputs[1])
        nt.links.new(em.outputs[0], mix.inputs[2])
        nt.links.new(mix.outputs[0], out.inputs[0])
        m["_bf"] = 1


# ----------------------------------------------------------------------------- shared material set
HEIGHTS = [0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 4.0, 6.0, 8.0]


def stripe_name(h):
    return f"stripe_{int(round(h * 100)):03d}"


def _stripe_color(t):
    stops = [(60, 190, 80), (240, 215, 50), (245, 140, 40), (220, 50, 45)]
    x = t * 3
    i = min(int(x), 2)
    f = x - i
    c = [stops[i][k] + (stops[i + 1][k] - stops[i][k]) * f for k in range(3)]
    return srgb(*c)


def setup_materials():
    """Create every shared material (same names in every glb)."""
    import env_tex
    env_tex.generate_all()
    W5 = ('world', 5.0)
    # --- prototype / greybox: one shared concrete set (grid baked into colour, grooves in normal/height)
    make_mat("proto_grid", (1, 1, 1), pbr="proto_concrete", uv=W5)
    make_mat("proto_floor", (1, 1, 1), pbr="proto_concrete", uv=W5, color_key="color_floor")
    make_mat("proto_dark", srgb(50, 54, 60), pbr="proto_concrete", uv=W5, use_color=False)
    make_mat("proto_trim", srgb(150, 154, 160), pbr="proto_concrete", uv=W5, use_color=False)
    make_mat("proto_metal", srgb(120, 126, 136), pbr="metal")
    make_mat("proto_label_plate", srgb(34, 38, 44), 0.6)
    make_mat("proto_label_text", srgb(246, 246, 246), 0.5)
    make_mat("proto_accent", srgb(40, 120, 235), pbr="proto_concrete", uv=W5, use_color=False)
    for i, h in enumerate(HEIGHTS):
        make_mat(stripe_name(h), _stripe_color(i / (len(HEIGHTS) - 1)), pbr="proto_concrete", uv=W5, use_color=False)
    # --- wood (one grain set, tinted)
    make_mat("wood_plank", srgb(214, 168, 112), pbr="wood")
    make_mat("wood_light", srgb(236, 200, 146), pbr="wood")
    make_mat("wood_dark", srgb(128, 88, 58), pbr="wood")
    make_mat("wood_beam", srgb(104, 72, 50), pbr="wood")
    make_mat("wood_old", srgb(160, 142, 120), pbr="wood")
    make_mat("wood_endgrain", srgb(190, 146, 96), pbr="stone", uv=('local', 0.6))
    make_mat("bark", srgb(96, 72, 52), pbr="stone", uv=('local', 0.5))
    # --- metal
    make_mat("iron_dark", srgb(62, 62, 68), pbr="metal")
    make_mat("steel", srgb(176, 180, 188), pbr="metal")
    make_mat("steel_worn", srgb(132, 134, 140), pbr="metal")
    make_mat("brass", srgb(206, 160, 76), pbr="metal")
    make_mat("lead", srgb(110, 116, 124), pbr="metal")
    # --- masonry / house
    make_mat("plaster", srgb(240, 228, 204), pbr="plaster", uv=('world', 2.5))
    make_mat("stone_a", srgb(176, 172, 162), pbr="stone")
    make_mat("stone_b", srgb(146, 142, 136), pbr="stone")
    make_mat("stone_c", srgb(198, 186, 166), pbr="stone")
    make_mat("mortar", srgb(112, 106, 98), pbr="plaster", uv=('world', 2.5))
    make_mat("soot", srgb(24, 22, 21), 0.95)
    make_mat("roof_tile_a", (1.0, 1.0, 1.0), pbr="roof_tile")
    make_mat("roof_tile_b", srgb(222, 214, 214), pbr="roof_tile")
    make_mat("roof_tile_c", srgb(255, 236, 220), pbr="roof_tile")
    make_mat("glass", srgb(70, 100, 120), 0.08, alpha=0.38)
    make_mat("lantern_glow", srgb(255, 196, 96), 0.3, emit=srgb(255, 170, 60), emit_strength=4.0)
    make_mat("ember", srgb(255, 110, 30), 0.5, emit=srgb(255, 80, 20), emit_strength=3.0)
    make_mat("ceramic", srgb(170, 120, 86), 0.45)
    make_mat("wax", srgb(232, 222, 196), 0.5)
    # --- dummy
    make_mat("burlap", (1, 1, 1), pbr="dummy_torso", uv=('world', 1.0))
    make_mat("burlap_plain", srgb(196, 168, 120), pbr="burlap")
    make_mat("burlap_patch", srgb(150, 124, 86), pbr="burlap")
    make_mat("shield_paint", (1, 1, 1), pbr="shield", uv=('world', 1.0))
    make_mat("rope", srgb(186, 160, 112), pbr="burlap", uv=('local', 0.08))
    make_mat("straw", srgb(206, 176, 88), 0.95)
    make_mat("thread", srgb(52, 40, 30), 0.9)
    make_mat("leather", srgb(84, 54, 36), 0.75)


def write_height_json(used_materials=None):
    """assets/textures/height_maps.json : glTF material name -> parallax height map info"""
    import env_tex, json
    skip_sets = ("metal",)
    out = {}
    for mname, sname in sorted(MAT_SET.items()):
        if sname in skip_sets:
            continue
        st = env_tex.SETS[sname]
        uvm = MAT_UV[mname][1]
        e = {"height": f"res://assets/textures/{sname}_height.png", "depth_m": round(st["depth_m"] * (1.0 if sname in ("dummy_torso", "shield") else uvm / st["uv_m"]), 6), "uv_metres": uvm}
        if sname in ("dummy_torso", "shield"):
            e["uv_metres"] = st["uv_m"]
            e["note"] = "unique (non tiling) unwrap, UV 0..1 covers the part once"
        out[mname] = e
    with open(f"{BASE}/assets/textures/height_maps.json", "w") as f:
        json.dump(out, f, indent=1)
    return out
